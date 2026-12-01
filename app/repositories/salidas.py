"""Persistencia de las salidas del hato con SQLAlchemy (solo inserción y lectura)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SalidaAnimal
from app.repositories.traduccion_errores import traducir_errores
from app.services.puertos import RepositorioSalidas


class RepositorioSalidasSQL(RepositorioSalidas):
    def __init__(self, db: Session) -> None:
        self._db = db

    @traducir_errores
    def agregar(self, salida: SalidaAnimal) -> None:
        self._db.add(salida)

    @traducir_errores
    def de_animal(self, animal_id: int) -> SalidaAnimal | None:
        return self._db.scalar(select(SalidaAnimal).where(SalidaAnimal.animal_id == animal_id))
