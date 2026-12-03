"""/api/v1/produccion (PB-09). Lectura de los totales derivados de los ordeños vigentes; los tres
roles pueden consultar. Los rangos de fechas y las comparaciones llegan con PB-12 y PB-13."""
from datetime import date

from fastapi import APIRouter, Depends, Query

from app.api import dependencias
from app.services import produccion as servicio
from app.services.puertos import UnidadDeTrabajo


router = APIRouter(prefix="/produccion", tags=["produccion"])
todos_los_roles = dependencias.requiere("administrador", "operario", "propietario")


@router.get("/diaria")
def total_del_dia(animal_id: int = Query(..., ge=1, description="Identificador del animal."),
                  fecha: date = Query(..., description="Día a consultar (AAAA-MM-DD)."),
                  _ctx=Depends(todos_los_roles), uow: UnidadDeTrabajo = Depends(dependencias.get_uow)):
    """Producción, descarte y disponible del animal en ese día, sumando solo ordeños vigentes."""
    return servicio.consultar_dia(uow, animal_id, fecha)
