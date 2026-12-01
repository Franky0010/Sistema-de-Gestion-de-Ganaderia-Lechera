"""Lógica de negocio del registro de ordeños.

Aquí está lo que la PoC pone a prueba y lo que HT-02 (Sprint 2) extiende: el ordeño, su
auditoría y el recálculo del total del día se guardan en UNA transacción, y los duplicados los
detiene la restricción única de la base de datos (no una consulta previa, que fallaría bajo
concurrencia).

- registrar_ordeno() sirve a las dos rutas: la antigua del PoC (X-Usuario, texto) y la
  versionada (/api/v1, con la cuenta autenticada en `actor`).
- Las correcciones, anulaciones y reactivaciones están en app/services/correcciones.py.
"""
from datetime import date
from decimal import Decimal, DecimalException, localcontext

from app.core.excepciones import BaseDeDatosOcupada, ErrorApi, ErrorIntegridad
from app.models import Animal, Ordeno, Usuario
from app.services import auditoria, produccion
from app.services.animales.fechas import hoy
from app.services.puertos import UnidadDeTrabajo


TURNOS = ("mañana", "tarde")
# Límite técnico del INTEGER de SQLite (64 bits con signo), expresado en litros.
MAX_LITROS = Decimal("92233720368547758.07")
MAX_OBSERVACIONES = 500


class ErrorDeValidacion(Exception):
    """Dato inválido (HTTP 422). `campo` indica qué campo falló, para mostrar el error junto a él."""

    def __init__(self, mensaje: str, campo: str | None = None):
        super().__init__(mensaje)
        self.campo = campo


class AnimalNoExiste(Exception):
    """Animal inexistente (HTTP 404)."""


class DuplicadoError(Exception):
    """Ya existe un ordeño para ese animal, fecha y turno (HTTP 409)."""


class AnimalNoProductivo(Exception):
    """El estado del animal en esa fecha no admite ordeños (HTTP 409)."""


class BloqueoTransitorio(Exception):
    """SQLite siguió bloqueada tras la espera acotada; el cliente puede reintentar (HTTP 503)."""


def a_centilitros(litros: Decimal, campo: str) -> int:
    """Convierte litros a centilitros enteros validando RN02 / RF05."""
    if not litros.is_finite():
        raise ErrorDeValidacion(f"{campo} debe ser un número finito", campo)
    if litros < 0:
        raise ErrorDeValidacion(f"{campo} no puede ser negativo", campo)
    if litros > MAX_LITROS:
        raise ErrorDeValidacion(f"{campo} supera el límite de almacenamiento", campo)
    try:
        with localcontext() as contexto:
            contexto.prec = 28
            if litros != litros.quantize(Decimal("0.01")):
                raise ErrorDeValidacion(f"{campo} admite máximo dos decimales", campo)
            return int(litros * 100)
    except DecimalException as exc:
        raise ErrorDeValidacion(f"{campo} no puede representarse en centilitros", campo) from exc


def validar_cantidades(litros_producidos: Decimal, litros_descartados: Decimal) -> tuple[int, int]:
    """Producción y descarte en centilitros; el descarte no puede superar la producción (RF05)."""
    producido = a_centilitros(litros_producidos, "litros_producidos")
    descartado = a_centilitros(litros_descartados, "litros_descartados")
    if descartado > producido:
        raise ErrorDeValidacion("el descarte no puede superar la producción", "litros_descartados")
    return producido, descartado


def validar_observaciones(observaciones: str | None) -> str | None:
    limpio = (observaciones or "").strip()
    if len(limpio) > MAX_OBSERVACIONES:
        raise ErrorDeValidacion(f"observaciones admite máximo {MAX_OBSERVACIONES} caracteres", "observaciones")
    return limpio or None


def validar_fecha_y_estado(uow: UnidadDeTrabajo, animal: Animal, fecha: date) -> None:
    """Fecha coherente con el animal: ni futura, ni anterior a su ingreso, y con el animal en
    producción ese día (un animal seco, no productivo o fuera del hato no se ordeña).

    Un animal creado por el PoC no tiene ingreso ni historial de estados: se deja pasar, porque
    no hay con qué contrastarlo."""
    if fecha > hoy():
        raise ErrorDeValidacion("la fecha no puede ser futura", "fecha")
    if animal.fecha_ingreso is not None and fecha < animal.fecha_ingreso:
        raise ErrorDeValidacion("la fecha no puede ser anterior al ingreso del animal", "fecha")
    vigente = uow.estados.vigente_en(animal.id, fecha)
    if vigente is None:
        if uow.estados.siguiente_a(animal.id, fecha) is not None:
            raise ErrorDeValidacion("el animal aún no estaba en el hato en esa fecha", "fecha")
        return  # sin historial de estados (PoC)
    if vigente.estado != "en_produccion":
        raise AnimalNoProductivo(f"el animal estaba en estado '{vigente.estado}' en esa fecha")


def snapshot_ordeno(o: Ordeno, version: int | None = None) -> dict:
    """Valores del ordeño para la auditoría (nunca datos de sesión)."""
    return {
        "animal_id": o.animal_id,
        "fecha": o.fecha.isoformat(),
        "turno": o.turno,
        "centilitros_producidos": o.centilitros_producidos,
        "centilitros_descartados": o.centilitros_descartados,
        "observaciones": o.observaciones,
        "anulado": bool(o.anulado),
        "version": o.version if version is None else version,
    }


def ordeno_publico(o: Ordeno) -> dict:
    producido, descartado = o.centilitros_producidos / 100, o.centilitros_descartados / 100
    return {
        "id": o.id, "animal_id": o.animal_id, "fecha": o.fecha.isoformat(), "turno": o.turno,
        "litros_producidos": producido, "litros_descartados": descartado,
        "litros_disponibles": round(producido - descartado, 2),
        "observaciones": o.observaciones, "anulado": bool(o.anulado), "version": o.version,
        "responsable": o.creado_por,
    }


def a_error_api(exc: ErrorDeValidacion) -> ErrorApi:
    """Mismo error de validación, en el formato del contrato /api/v1."""
    campos = {exc.campo: str(exc)} if exc.campo else {}
    return ErrorApi(422, "VALIDACION", "Revisa los campos indicados.", campos)


def _insertar_auditoria(uow: UnidadDeTrabajo, ordeno: Ordeno, usuario: str, actor: Usuario | None = None) -> None:
    """Auditoría de la creación, con la misma estructura compartida del Sprint 1."""
    auditoria.registrar(uow.auditoria, entidad="ordeno", entidad_id=ordeno.id, accion="crear",
                        actor=actor, usuario_texto=usuario, despues=snapshot_ordeno(ordeno))


def registrar_ordeno(
    uow: UnidadDeTrabajo,
    *,
    animal_id: int,
    fecha,
    turno: str,
    litros_producidos: Decimal,
    litros_descartados: Decimal,
    usuario: str,
    observaciones: str | None = None,
    actor: Usuario | None = None,
) -> Ordeno:
    # 1) Validaciones que no requieren base de datos.
    if turno not in TURNOS:
        raise ErrorDeValidacion("turno debe ser 'mañana' o 'tarde'", "turno")
    producido, descartado = validar_cantidades(litros_producidos, litros_descartados)
    observaciones = validar_observaciones(observaciones)

    # 2) Todo lo que escribe va en una sola transacción: ordeño + total del día + auditoría.
    try:
        animal = uow.animales.obtener(animal_id)
        if animal is None:
            raise AnimalNoExiste(f"el animal {animal_id} no existe")
        validar_fecha_y_estado(uow, animal, fecha)

        ordeno = Ordeno(
            animal_id=animal_id,
            fecha=fecha,
            turno=turno,
            centilitros_producidos=producido,
            centilitros_descartados=descartado,
            observaciones=observaciones,
            anulado=False,
            version=1,
            creado_por=actor.email if actor else usuario,
            creado_por_id=actor.id if actor else None,
        )
        uow.ordenos.agregar(ordeno)
        uow.flush()  # aquí salta la restricción única si hay duplicado
        produccion.recalcular_dia(uow, animal_id, fecha)
        _insertar_auditoria(uow, ordeno, usuario, actor)
        uow.commit()
        return ordeno
    except ErrorIntegridad as exc:
        uow.rollback()
        if "UNIQUE" in exc.detalle.upper():
            raise DuplicadoError("ya existe un ordeño para ese animal, fecha y turno") from exc
        raise
    except BaseDeDatosOcupada as exc:
        uow.rollback()
        raise BloqueoTransitorio("base de datos ocupada, intente de nuevo") from exc
    except Exception:
        uow.rollback()  # cualquier fallo antes del commit deja cero registros nuevos
        raise
