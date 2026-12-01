"""Consulta de ficha e historial de un animal (PB-05 / RF03). Solo lectura.

- buscar_animales():      búsqueda por arete o identificador (los tres roles).
- consultar_ficha():      datos del animal + salida del hato (si la hubo) + resumen productivo.
- consultar_historial():  línea de tiempo consolidada: estados, salidas, ordeños, correcciones,
                          anulaciones y reactivaciones, cada evento con su responsable.
- auditoria_de_animal():  auditoría administrativa completa del animal (solo el administrador;
                          el control de rol lo aplica la ruta).

Qué NUNCA sale de aquí: contraseñas, hashes, tokens ni datos de sesión. El historial se arma con
diccionarios explícitos (solo los campos listados) y la auditoría pasa por
auditoria.limpiar_secretos(); no se serializan entidades completas.

Nota de diseño: los eventos se unen y se ordenan en memoria y luego se pagina. Es adecuado para el
tamaño de un hato lechero (unos cientos o pocos miles de eventos por animal); si creciera, habría
que paginar por fuente en la base de datos.
"""
from datetime import datetime, timezone

from app.core.excepciones import ErrorApi
from app.models import Animal
from app.services import auditoria
from app.services.animales.consultas import animal_publico, obtener_animal
from app.services.animales.serializadores import _iso
from app.services.puertos import UnidadDeTrabajo


TIPOS_EVENTO = ("estado", "salida", "ordeno", "correccion", "anulacion", "reactivacion")
ORDENES = ("asc", "desc")
MAX_BUSQUEDA = 50
# Acciones de auditoría de ordeños que alimentan el historial. "crear" aporta los valores ORIGINALES
# del ordeño (la fila de `ordeno` solo guarda los vigentes, ya corregidos).
_ACCION_A_TIPO = {"corregir": "correccion", "anular": "anulacion", "reactivar": "reactivacion"}
_ACCIONES_HISTORIAL = ("crear",) + tuple(_ACCION_A_TIPO)
_RANGO = {t: i for i, t in enumerate(TIPOS_EVENTO)}  # desempate estable si dos eventos comparten instante


# ---------------------------------------------------------------- búsqueda
def buscar_animales(uow: UnidadDeTrabajo, texto: str | None, *, page: int = 1, page_size: int = 20) -> dict:
    """Animales cuyo arete contiene `texto` (sin distinguir mayúsculas) o cuyo id es exactamente `texto`.

    Texto vacío = todos. Incluye a los animales fuera del hato: su ficha debe poder consultarse."""
    limpio = (texto or "").strip()
    if len(limpio) > MAX_BUSQUEDA:
        raise ErrorApi(422, "VALIDACION", "Revisa los campos indicados.",
                       {"q": f"Máximo {MAX_BUSQUEDA} caracteres."})
    filas, total = uow.animales.buscar(limpio, page, page_size)
    return {"items": [animal_publico(uow.estados, a) for a in filas], "total": total,
            "page": page, "page_size": page_size}


# ---------------------------------------------------------------- ficha
def _litros(centilitros: int | None) -> float | None:
    return None if centilitros is None else round(centilitros / 100, 2)


def _salida(s) -> dict:
    return {"id": s.id, "animal_id": s.animal_id, "tipo": s.tipo, "fecha": _iso(s.fecha), "motivo": s.motivo,
            "observaciones": s.observaciones, "responsable_id": s.responsable_id}


def _resumen_productivo(ordenos) -> dict:
    """Totales de los ordeños VIGENTES (los anulados no cuentan, igual que el total diario)."""
    vigentes = [o for o in ordenos if not o.anulado]
    producido = sum(o.centilitros_producidos for o in vigentes)
    descartado = sum(o.centilitros_descartados for o in vigentes)
    fechas = [o.fecha for o in vigentes]
    return {
        "ordenos_vigentes": len(vigentes), "ordenos_anulados": len(ordenos) - len(vigentes),
        "litros_producidos": _litros(producido), "litros_descartados": _litros(descartado),
        "litros_disponibles": _litros(producido - descartado),
        "primer_ordeno": _iso(min(fechas)) if fechas else None,
        "ultimo_ordeno": _iso(max(fechas)) if fechas else None,
    }


def consultar_ficha(uow: UnidadDeTrabajo, animal_id: int) -> dict:
    animal = obtener_animal(uow.animales, animal_id)
    salida = uow.salidas.de_animal(animal.id)
    return {
        "animal": animal_publico(uow.estados, animal),
        "fuera_del_hato": uow.estados.tiene_estado(animal.id, "fuera_del_hato"),
        "salida": _salida(salida) if salida is not None else None,
        "resumen_productivo": _resumen_productivo(uow.ordenos.de_animal(animal.id)),
    }


# ---------------------------------------------------------------- historial consolidado
def _utc(momento: datetime) -> datetime:
    """Instante en UTC sin zona (como lo guarda la base), para poder ordenar y comparar."""
    if momento.tzinfo is not None:
        return momento.astimezone(timezone.utc).replace(tzinfo=None)
    return momento


def _evento(tipo: str, momento: datetime, fecha, entidad: str, entidad_id: int, *, responsable,
            responsable_id, motivo, detalle: dict) -> dict:
    instante = _utc(momento)
    return {"tipo": tipo, "momento": instante.isoformat() + "Z", "fecha": _iso(fecha), "entidad": entidad,
            "entidad_id": entidad_id, "responsable": responsable, "responsable_id": responsable_id,
            "motivo": motivo, "detalle": detalle, "_clave": (instante, _RANGO[tipo], entidad_id)}


def _valores(snapshot: dict | None) -> dict | None:
    """Litros y observaciones de un snapshot de ordeño de la auditoría (centilitros -> litros)."""
    if snapshot is None:
        return None
    return {"litros_producidos": _litros(snapshot.get("centilitros_producidos")),
            "litros_descartados": _litros(snapshot.get("centilitros_descartados")),
            "observaciones": snapshot.get("observaciones"), "anulado": snapshot.get("anulado")}


def _correo_de(uow: UnidadDeTrabajo, cache: dict, usuario_id: int | None) -> str | None:
    """Correo del responsable (solo el correo: nunca el hash ni otros datos de la cuenta)."""
    if usuario_id is None:
        return None
    if usuario_id not in cache:
        usuario = uow.usuarios.obtener(usuario_id)
        cache[usuario_id] = usuario.email if usuario is not None else None
    return cache[usuario_id]


def _eventos_de_estados(uow, animal: Animal, cache: dict) -> list[dict]:
    return [_evento("estado", e.creado_en, e.fecha_desde, "estado_animal", e.id,
                    responsable=_correo_de(uow, cache, e.responsable_id), responsable_id=e.responsable_id,
                    motivo=e.motivo, detalle={"estado": e.estado})
            for e in uow.estados.de_animal(animal.id)]


def _eventos_de_salida(uow, animal: Animal, cache: dict) -> list[dict]:
    s = uow.salidas.de_animal(animal.id)
    if s is None:
        return []
    return [_evento("salida", s.creado_en, s.fecha, "salida", s.id,
                    responsable=_correo_de(uow, cache, s.responsable_id), responsable_id=s.responsable_id,
                    motivo=s.motivo, detalle={"tipo": s.tipo, "observaciones": s.observaciones})]


def _eventos_de_ordenos(uow, animal: Animal, tipos: set[str]) -> list[dict]:
    ordenos = uow.ordenos.de_animal(animal.id)
    filas, _ = uow.auditoria.de_animal(animal.id, acciones=_ACCIONES_HISTORIAL)
    de_ordeno = [a for a in filas if a.entidad == "ordeno"]
    creaciones = {a.entidad_id: auditoria.cargar_json(a.despues) for a in de_ordeno if a.accion == "crear"}
    por_id = {o.id: o for o in ordenos}
    eventos: list[dict] = []

    if "ordeno" in tipos:
        for o in ordenos:
            original = creaciones.get(o.id) or {
                "centilitros_producidos": o.centilitros_producidos,
                "centilitros_descartados": o.centilitros_descartados, "observaciones": o.observaciones}
            valores = _valores(original)
            eventos.append(_evento(
                "ordeno", o.creado_en, o.fecha, "ordeno", o.id, responsable=o.creado_por,
                responsable_id=o.creado_por_id, motivo=None,
                detalle={"turno": o.turno, "litros_producidos": valores["litros_producidos"],
                         "litros_descartados": valores["litros_descartados"],
                         "observaciones": valores["observaciones"],
                         # Estado de hoy del ordeño: lo registrado arriba pudo corregirse o anularse después.
                         "actual": {"litros_producidos": _litros(o.centilitros_producidos),
                                    "litros_descartados": _litros(o.centilitros_descartados),
                                    "anulado": bool(o.anulado), "version": o.version}}))

    for a in de_ordeno:
        tipo = _ACCION_A_TIPO.get(a.accion)
        if tipo is None or tipo not in tipos:
            continue
        antes, despues = auditoria.cargar_json(a.antes), auditoria.cargar_json(a.despues)
        ordeno = por_id.get(a.entidad_id)
        eventos.append(_evento(
            tipo, a.momento, ordeno.fecha if ordeno is not None else None, "ordeno", a.entidad_id,
            responsable=a.usuario, responsable_id=a.usuario_id, motivo=a.motivo,
            detalle={"turno": ordeno.turno if ordeno is not None else None,
                     "antes": _valores(antes), "despues": _valores(despues)}))
    return eventos


def consultar_historial(uow: UnidadDeTrabajo, animal_id: int, *, tipo: str | None = None, orden: str = "asc",
              page: int = 1, page_size: int = 20) -> dict:
    """Línea de tiempo del animal, ordenada por el instante en que se registró cada evento.

    `fecha` es el día de negocio al que se refiere el evento (fecha efectiva del estado, de la salida
    o del ordeño; para correcciones, anulaciones y reactivaciones, la fecha del ordeño afectado).
    Es la misma vista para los tres roles: no incluye el JSON crudo de auditoría."""
    errores = {}
    if tipo is not None and tipo not in TIPOS_EVENTO:
        errores["tipo"] = "Usa " + ", ".join(TIPOS_EVENTO) + "."
    if orden not in ORDENES:
        errores["orden"] = "Usa asc o desc."
    if errores:
        raise ErrorApi(422, "VALIDACION", "Revisa los campos indicados.", errores)

    animal = obtener_animal(uow.animales, animal_id)
    tipos = {tipo} if tipo else set(TIPOS_EVENTO)
    cache: dict = {}
    eventos: list[dict] = []
    if "estado" in tipos:
        eventos += _eventos_de_estados(uow, animal, cache)
    if "salida" in tipos:
        eventos += _eventos_de_salida(uow, animal, cache)
    if tipos & {"ordeno", "correccion", "anulacion", "reactivacion"}:
        eventos += _eventos_de_ordenos(uow, animal, tipos)

    eventos.sort(key=lambda e: e["_clave"], reverse=(orden == "desc"))
    pagina = eventos[(page - 1) * page_size: page * page_size]
    for e in pagina:
        del e["_clave"]
    return {"animal_id": animal.id, "arete": animal.arete, "items": pagina, "total": len(eventos),
            "page": page, "page_size": page_size}


# ---------------------------------------------------------------- auditoría administrativa
def auditoria_de_animal(uow: UnidadDeTrabajo, animal_id: int, *, page: int = 1, page_size: int = 20) -> dict:
    """Todas las entradas de auditoría que tocan al animal (él, sus ordeños y su salida), con los
    valores antes/después. Es la vista COMPLETA: la ruta la limita al administrador."""
    animal = obtener_animal(uow.animales, animal_id)
    filas, total = uow.auditoria.de_animal(animal.id, page=page, page_size=page_size)
    return {"animal_id": animal.id, "arete": animal.arete, "items": [auditoria.registro_publico(a) for a in filas],
            "total": total, "page": page, "page_size": page_size}
