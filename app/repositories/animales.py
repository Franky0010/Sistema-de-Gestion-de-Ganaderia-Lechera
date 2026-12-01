"""Persistencia de animales con SQLAlchemy."""
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import Animal
from app.repositories.traduccion_errores import traducir_errores
from app.repositories.usuarios import _escapar_like
from app.services.puertos import RepositorioAnimales

# Un id de más de 18 dígitos no cabe en el INTEGER de SQLite: se ignora como id y solo se busca en el arete.
_MAX_DIGITOS_ID = 18


class RepositorioAnimalesSQL(RepositorioAnimales):
    def __init__(self, db: Session) -> None:
        self._db = db

    @traducir_errores
    def obtener(self, animal_id: int) -> Animal | None:
        return self._db.get(Animal, animal_id)

    @traducir_errores
    def agregar(self, animal: Animal) -> None:
        self._db.add(animal)

    @traducir_errores
    def incrementar_version(self, animal_id: int, version_esperada: int) -> bool:
        # Compara y actualiza en UNA sentencia: si dos peticiones llegan con la misma versión,
        # solo una ve rowcount == 1.
        resultado = self._db.execute(
            update(Animal).where(Animal.id == animal_id, Animal.version == version_esperada)
            .values(version=Animal.version + 1).execution_options(synchronize_session=False)
        )
        return resultado.rowcount == 1

    @traducir_errores
    def buscar(self, texto: str, page: int, page_size: int):
        # Arete: contiene el texto (literal, sin distinguir mayúsculas). Identificador: id exacto,
        # solo si el texto son dígitos. No se filtra por estado: los animales fuera del hato se encuentran.
        filtro = Animal.arete.ilike(f"%{_escapar_like(texto)}%", escape="\\")
        if texto.isascii() and texto.isdigit() and len(texto) <= _MAX_DIGITOS_ID:
            filtro = filtro | (Animal.id == int(texto))
        total = self._db.scalar(select(func.count(Animal.id)).where(filtro))
        filas = self._db.scalars(
            select(Animal).where(filtro).order_by(Animal.id).offset((page - 1) * page_size).limit(page_size)
        ).all()
        return filas, total
