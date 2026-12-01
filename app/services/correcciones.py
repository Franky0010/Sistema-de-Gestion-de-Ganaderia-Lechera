"""Correcciones, anulaciones y reactivaciones de ordeños (PB-10 sobre la base de HT-02).

Cada operación es UNA transacción: el cambio del ordeño, el incremento de su versión, el
recálculo del total del día y la auditoría se confirman juntos o se revierten por completo.

Reglas comunes:
- El motivo es obligatorio y se valida ANTES de leer o escribir nada.
- Hay que enviar la versión que el cliente conoce; si otro cambio llegó antes, 409.
- Animal, fecha, turno y autoría originales no se modifican (también lo impide un trigger).
- Un ordeño nunca se borra: anular es un cambio lógico y se puede reactivar.
"""
from decimal import Decimal

from app.core.excepciones import ErrorApi, ErrorIntegridad
from app.models import Ordeno, Usuario
from app.services import auditoria, produccion
from app.services.ordenos import (
    AnimalNoProductivo, ErrorDeValidacion, a_error_api, snapshot_ordeno, validar_cantidades,
    validar_fecha_y_estado, validar_observaciones,
)
from app.services.puertos import UnidadDeTrabajo


SIN_CAMBIO = object()  # "no enviaron observaciones": se conservan las actuales


def _version_obsoleta() -> ErrorApi:
    return ErrorApi(409, "VERSION_OBSOLETA", "El ordeño cambió desde que lo consultaste. Recarga e intenta de nuevo.")


def obtener_ordeno(uow: UnidadDeTrabajo, ordeno_id: int) -> Ordeno:
    ordeno = uow.ordenos.obtener(ordeno_id)
    if ordeno is None:
        raise ErrorApi(404, "NO_ENCONTRADO", "El ordeño no existe.")
    return ordeno


def _aplicar(uow: UnidadDeTrabajo, actor: Usuario, ordeno: Ordeno, *, accion: str, version: int,
             motivo: str, antes: dict, cambios: dict) -> Ordeno:
    """Escribe el cambio + versión + recálculo + auditoría y confirma, o revierte todo."""
    try:
        # Compara y actualiza la versión en una sola operación: si otro la cambió antes, no toca ninguna fila.
        if not uow.ordenos.incrementar_version(ordeno.id, version):
            raise _version_obsoleta()
        for campo, valor in cambios.items():
            setattr(ordeno, campo, valor)
        produccion.recalcular_dia(uow, ordeno.animal_id, ordeno.fecha)
        auditoria.registrar(uow.auditoria, entidad="ordeno", entidad_id=ordeno.id, accion=accion,
                            actor=actor, antes=antes, despues=snapshot_ordeno(ordeno, version + 1), motivo=motivo)
        uow.commit()
    except ErrorIntegridad as exc:
        uow.rollback()
        raise ErrorApi(422, "VALIDACION", "Los valores enviados no son coherentes.") from exc
    except Exception:
        uow.rollback()
        raise
    uow.refrescar(ordeno)
    return ordeno


def corregir_ordeno(uow: UnidadDeTrabajo, actor: Usuario, ordeno_id: int, *, litros_producidos: Decimal,
                    litros_descartados: Decimal, observaciones=SIN_CAMBIO, motivo: str | None,
                    version: int) -> Ordeno:
    motivo = auditoria.validar_motivo(motivo, obligatorio=True)
    try:
        producido, descartado = validar_cantidades(litros_producidos, litros_descartados)
        nuevas_obs = None if observaciones is SIN_CAMBIO else validar_observaciones(observaciones)
    except ErrorDeValidacion as exc:
        raise a_error_api(exc) from exc

    ordeno = obtener_ordeno(uow, ordeno_id)
    if version != ordeno.version:
        raise _version_obsoleta()
    if ordeno.anulado:
        raise ErrorApi(409, "ORDENO_ANULADO", "El ordeño está anulado: reactívalo antes de corregirlo.")

    cambios = {"centilitros_producidos": producido, "centilitros_descartados": descartado}
    if observaciones is not SIN_CAMBIO:
        cambios["observaciones"] = nuevas_obs
    if all(getattr(ordeno, k) == v for k, v in cambios.items()):
        return ordeno  # nada cambió: sin escritura ni auditoría
    return _aplicar(uow, actor, ordeno, accion="corregir", version=version, motivo=motivo,
                    antes=snapshot_ordeno(ordeno), cambios=cambios)


def anular_ordeno(uow: UnidadDeTrabajo, actor: Usuario, ordeno_id: int, *, motivo: str | None,
                  version: int) -> Ordeno:
    motivo = auditoria.validar_motivo(motivo, obligatorio=True)
    ordeno = obtener_ordeno(uow, ordeno_id)
    if version != ordeno.version:
        raise _version_obsoleta()
    if ordeno.anulado:
        raise ErrorApi(409, "ORDENO_YA_ANULADO", "El ordeño ya estaba anulado.")
    return _aplicar(uow, actor, ordeno, accion="anular", version=version, motivo=motivo,
                    antes=snapshot_ordeno(ordeno), cambios={"anulado": True})


def reactivar_ordeno(uow: UnidadDeTrabajo, actor: Usuario, ordeno_id: int, *, motivo: str | None,
                     version: int) -> Ordeno:
    motivo = auditoria.validar_motivo(motivo, obligatorio=True)
    ordeno = obtener_ordeno(uow, ordeno_id)
    if version != ordeno.version:
        raise _version_obsoleta()
    if not ordeno.anulado:
        raise ErrorApi(409, "ORDENO_NO_ANULADO", "El ordeño no está anulado.")
    # Mientras estuvo anulado, el animal pudo pasar a seco o salir del hato (anular libera ese
    # cambio). Reactivar el ordeño reabriría la contradicción que esa anulación permitió resolver.
    try:
        validar_fecha_y_estado(uow, uow.animales.obtener(ordeno.animal_id), ordeno.fecha)
    except AnimalNoProductivo as exc:
        raise ErrorApi(409, "ESTADO_INCOMPATIBLE", "No se puede reactivar: el animal no estaba en producción ese día.",
                       {"fecha": str(exc)}) from exc
    except ErrorDeValidacion as exc:
        raise a_error_api(exc) from exc
    return _aplicar(uow, actor, ordeno, accion="reactivar", version=version, motivo=motivo,
                    antes=snapshot_ordeno(ordeno), cambios={"anulado": False})
