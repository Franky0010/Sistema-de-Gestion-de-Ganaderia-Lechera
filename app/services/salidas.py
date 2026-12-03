"""Salida del hato (RF12 / PB-06 sobre la base de HT-02).

Registrar la salida de un animal toca cuatro cosas que deben quedar juntas o no quedar:
  1. la versión del animal (concurrencia optimista),
  2. el estado `fuera_del_hato` en el historial (EstadoAnimal),
  3. el detalle de la salida (SalidaAnimal: tipo, observaciones, claves foráneas),
  4. dos registros de auditoría: uno del animal (cambió de estado, para que su línea de tiempo
     esté completa) y uno de la salida.
Todo va en UNA transacción: si cualquiera falla, no queda nada (HT-02, criterio 2).

Las reglas de fecha y de ordeños vigentes no se reescriben aquí: se reutilizan las mismas de
cambiar_estado() (app/services/animales/comandos.py).
"""
from datetime import date

from app.core.excepciones import ErrorApi, ErrorIntegridad
from app.models import TIPOS_SALIDA, Animal, EstadoAnimal, SalidaAnimal, Usuario
from app.services import auditoria
from app.services.animales.comandos import escribir_cambio_estado, validar_cambio_estado
from app.services.puertos import UnidadDeTrabajo


MAX_OBSERVACIONES = 500
MENSAJE_TIPOS = "Usa venta, muerte, descarte, robo o traslado."


def snapshot_salida(s: SalidaAnimal) -> dict:
    return {"animal_id": s.animal_id, "estado_id": s.estado_id, "tipo": s.tipo, "fecha": s.fecha.isoformat(),
            "motivo": s.motivo, "observaciones": s.observaciones}


def salida_publica(s: SalidaAnimal) -> dict:
    return {"id": s.id, "animal_id": s.animal_id, "tipo": s.tipo, "fecha": s.fecha.isoformat(),
            "motivo": s.motivo, "observaciones": s.observaciones, "responsable_id": s.responsable_id}


def _validar_campos_propios(tipo: str, motivo: str | None, observaciones: str | None) -> tuple[str | None, dict]:
    """Campos que solo conoce la salida: tipo (obligatorio), motivo (obligatorio) y observaciones (opcional).

    Devuelve (observaciones normalizadas, errores por campo). No lanza: así el 422 puede reunir estos
    errores con los de la fecha en una sola respuesta y el usuario corrige todo de una vez."""
    errores = {}
    if tipo not in TIPOS_SALIDA:
        errores["tipo"] = MENSAJE_TIPOS
    try:
        auditoria.validar_motivo(motivo, obligatorio=True)
    except ErrorApi as exc:
        errores.update(exc.fields)
    limpio = (observaciones or "").strip()
    if len(limpio) > MAX_OBSERVACIONES:
        errores["observaciones"] = f"Máximo {MAX_OBSERVACIONES} caracteres."
    return (limpio or None), errores


def _error_de_validacion(errores: dict) -> ErrorApi:
    return ErrorApi(422, "VALIDACION", "Revisa los campos indicados.", errores)


def _con_campos_de_salida(exc: ErrorApi) -> ErrorApi:
    """El validador compartido habla de `fecha_desde` y `estado`; en la salida el campo que ve el
    usuario es `fecha`, así que el error se muestra junto a ese campo."""
    campos = {("fecha" if k in ("fecha_desde", "estado") else k): v for k, v in exc.fields.items()}
    return ErrorApi(exc.status, exc.code, exc.message, campos, exc.headers)


def registrar_salida(uow: UnidadDeTrabajo, actor: Usuario, animal_id: int, *, tipo: str, fecha: date,
                     motivo: str | None, observaciones: str | None, version: int
                     ) -> tuple[SalidaAnimal, EstadoAnimal, Animal]:
    observaciones, errores = _validar_campos_propios(tipo, motivo, observaciones)
    try:
        animal, motivo, vigente = validar_cambio_estado(uow, animal_id, estado="fuera_del_hato", fecha_desde=fecha,
                                                        motivo=motivo, version=version)
    except ErrorApi as exc:
        exc = _con_campos_de_salida(exc)
        if errores and exc.status == 422:  # fecha inválida + otros campos inválidos: todo en un solo 422
            raise _error_de_validacion({**exc.fields, **errores}) from exc
        if errores:  # los datos mal formados se corrigen antes que cualquier conflicto de estado
            raise _error_de_validacion(errores) from exc
        raise exc
    if errores:
        raise _error_de_validacion(errores)
    try:
        estado = escribir_cambio_estado(uow, actor, animal, vigente, estado="fuera_del_hato", fecha_desde=fecha,
                                        motivo=motivo, version=version)
        salida = SalidaAnimal(animal_id=animal.id, estado_id=estado.id, tipo=tipo, fecha=fecha, motivo=motivo,
                              observaciones=observaciones, responsable_id=actor.id)
        uow.salidas.agregar(salida)
        uow.flush()  # aquí saltan las restricciones de la salida (única por animal, claves foráneas)
        auditoria.registrar(uow.auditoria, entidad="salida", entidad_id=salida.id, accion="registrar_salida",
                            actor=actor, despues=snapshot_salida(salida), motivo=motivo)
        uow.commit()
    except ErrorIntegridad as exc:
        uow.rollback()
        texto = exc.detalle.upper()
        if "SALIDA_ANIMAL" in texto and "UNIQUE" in texto:  # otra petición sacó al animal primero
            raise ErrorApi(409, "ESTADO_INCOMPATIBLE", "El animal ya salió del hato.") from exc
        if "UNIQUE" in texto:
            raise ErrorApi(409, "CAMBIO_DIARIO_DUPLICADO", "El animal ya tiene un cambio de estado ese día.",
                           {"fecha": "Elige otra fecha."}) from exc
        raise
    except Exception:
        uow.rollback()
        raise
    uow.refrescar(animal)
    return salida, estado, animal
