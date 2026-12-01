"""Persistencia de ordeños con SQLAlchemy."""
from datetime import date

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Ordeno
from app.repositories.traduccion_errores import traducir_errores
from app.services.puertos import RepositorioOrdenos


class RepositorioOrdenosSQL(RepositorioOrdenos):
    def __init__(self, db: Session) -> None:
        self._db = db

    @traducir_errores
    def agregar(self, ordeno: Ordeno) -> None:
        self._db.add(ordeno)

    @traducir_errores
    def hay_vigentes(self, animal_id: int, desde: date, hasta: date | None = None) -> bool:
        consulta = select(Ordeno.id).where(Ordeno.animal_id == animal_id, Ordeno.anulado.is_(False),
                                           Ordeno.fecha >= desde)
        if hasta is not None:
            consulta = consulta.where(Ordeno.fecha < hasta)
        return bool(self._db.scalar(consulta.limit(1)))

    @traducir_errores
    def obtener(self, ordeno_id: int) -> Ordeno | None:
        return self._db.get(Ordeno, ordeno_id)

    @traducir_errores
    def incrementar_version(self, ordeno_id: int, version_esperada: int) -> bool:
        # Compara y actualiza en UNA sentencia: si dos peticiones llegan con la misma versión,
        # solo una ve rowcount == 1 (misma técnica que el repositorio de animales).
        resultado = self._db.execute(
            update(Ordeno).where(Ordeno.id == ordeno_id, Ordeno.version == version_esperada)
            .values(version=Ordeno.version + 1).execution_options(synchronize_session=False)
        )
        return resultado.rowcount == 1

    @traducir_errores
    def de_animal(self, animal_id: int):
        return self._db.scalars(
            select(Ordeno).where(Ordeno.animal_id == animal_id).order_by(Ordeno.fecha, Ordeno.id)
        ).all()
