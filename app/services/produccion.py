"""Recálculo de los totales de producción (HT-02 / RF06).

Cada alta, corrección, anulación o reactivación de un ordeño cambia el total de ese animal en
ese día. El recálculo es un EFECTO ASOCIADO del cambio, y HT-02 exige que dato, auditoría y
efectos se confirmen o se reviertan juntos: por eso esta función NUNCA hace commit; la llama el
servicio que ya tiene la transacción abierta y es ese servicio quien confirma o revierte todo.

El total se vuelve a calcular desde los ordeños vigentes (no se suma ni se resta un delta), así
que repetirlo siempre da el mismo resultado y no acumula errores.
"""
from datetime import date

from app.models import ProduccionDiaria
from app.services.puertos import UnidadDeTrabajo


def recalcular_dia(uow: UnidadDeTrabajo, animal_id: int, fecha: date) -> ProduccionDiaria | None:
    """Envía a la base el cambio pendiente del ordeño y recalcula el día. No confirma."""
    uow.flush()
    return uow.produccion.recalcular(animal_id, fecha)
