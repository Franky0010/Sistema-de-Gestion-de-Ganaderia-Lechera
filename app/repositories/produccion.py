"""Persistencia del total de producción por animal y día (efecto derivado de los ordeños)."""
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import seguridad
from app.models import Ordeno, ProduccionDiaria
from app.repositories.traduccion_errores import traducir_errores
from app.services.puertos import RepositorioProduccion


class RepositorioProduccionSQL(RepositorioProduccion):
    def __init__(self, db: Session) -> None:
        self._db = db

    @traducir_errores
    def del_dia(self, animal_id: int, fecha: date) -> ProduccionDiaria | None:
        return self._db.scalar(
            select(ProduccionDiaria).where(ProduccionDiaria.animal_id == animal_id, ProduccionDiaria.fecha == fecha))

    @traducir_errores
    def recalcular(self, animal_id: int, fecha: date) -> ProduccionDiaria | None:
        # La suma se hace en la base sobre los ordeños vigentes; la consulta ve los cambios aún
        # no confirmados de la misma transacción (la Session envía lo pendiente antes de leer).
        producido, descartado, vigentes = self._db.execute(
            select(func.coalesce(func.sum(Ordeno.centilitros_producidos), 0),
                   func.coalesce(func.sum(Ordeno.centilitros_descartados), 0),
                   func.count(Ordeno.id))
            .where(Ordeno.animal_id == animal_id, Ordeno.fecha == fecha, Ordeno.anulado.is_(False))
        ).one()
        fila = self.del_dia(animal_id, fecha)
        if vigentes == 0:  # sin ordeños vigentes no hay total: un turno ausente no equivale a cero
            if fila is not None:
                self._db.delete(fila)
                self._db.flush()
            return None
        if fila is None:
            fila = ProduccionDiaria(animal_id=animal_id, fecha=fecha)
            self._db.add(fila)
        fila.centilitros_producidos = int(producido)
        fila.centilitros_descartados = int(descartado)
        fila.ordenos_vigentes = int(vigentes)
        fila.actualizado_en = seguridad.ahora()
        self._db.flush()
        return fila
