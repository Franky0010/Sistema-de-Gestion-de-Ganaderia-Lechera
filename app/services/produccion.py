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
from app.services import calculos
from app.services.animales.consultas import obtener_animal
from app.services.puertos import UnidadDeTrabajo


def recalcular_dia(uow: UnidadDeTrabajo, animal_id: int, fecha: date) -> ProduccionDiaria | None:
    """Envía a la base el cambio pendiente del ordeño y recalcula el día. No confirma."""
    uow.flush()
    return uow.produccion.recalcular(animal_id, fecha)


def consultar_dia(uow: UnidadDeTrabajo, animal_id: int, fecha: date) -> dict:
    """PB-09: total de producción, descarte y disponible de un animal en un día (solo lectura).

    Lee el total derivado que recalcula `recalcular_dia`, es decir, la suma de los ordeños
    vigentes. Un día sin ordeños vigentes NO es cero: se responde `con_datos = False` y los
    litros en null ("Sin datos"), porque un turno ausente no equivale a cero litros."""
    obtener_animal(uow.animales, animal_id)  # 404 si el animal no existe
    total = uow.produccion.del_dia(animal_id, fecha)
    base = {"animal_id": animal_id, "fecha": fecha.isoformat()}
    if total is None:
        return {**base, "con_datos": False, "ordenos_vigentes": 0, "litros_producidos": None,
                "litros_descartados": None, "litros_disponibles": None}
    return {**base, "con_datos": True, "ordenos_vigentes": total.ordenos_vigentes,
            **calculos.litros_publicos(total.centilitros_producidos, total.centilitros_descartados)}
