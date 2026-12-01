"""Persistencia de la auditoría con SQLAlchemy (solo inserción y lectura)."""
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.models import Auditoria, Ordeno, SalidaAnimal
from app.repositories.traduccion_errores import traducir_errores
from app.services.puertos import RepositorioAuditoria


class RepositorioAuditoriaSQL(RepositorioAuditoria):
    def __init__(self, db: Session) -> None:
        self._db = db

    @traducir_errores
    def agregar(self, registro: Auditoria) -> None:
        self._db.add(registro)

    @traducir_errores
    def buscar(self, *, entidad, entidad_id, accion, usuario_id, page: int, page_size: int):
        filtros = []
        if entidad:
            filtros.append(Auditoria.entidad == entidad)
        if entidad_id is not None:
            filtros.append(Auditoria.entidad_id == entidad_id)
        if accion:
            filtros.append(Auditoria.accion == accion)
        if usuario_id is not None:
            filtros.append(Auditoria.usuario_id == usuario_id)
        consulta, conteo = select(Auditoria), select(func.count(Auditoria.id))
        for f in filtros:
            consulta, conteo = consulta.where(f), conteo.where(f)
        filas = self._db.scalars(
            consulta.order_by(Auditoria.id.desc()).offset((page - 1) * page_size).limit(page_size)
        ).all()
        return filas, self._db.scalar(conteo)

    @traducir_errores
    def de_animal(self, animal_id: int, *, acciones=None, page=None, page_size=None):
        # Tres orígenes en una sola consulta: el animal, sus ordeños y su salida. Los ids de ordeños
        # y salida se resuelven con subconsultas (no con listas de ids) para no chocar con el límite
        # de parámetros de SQLite en animales con muchos ordeños.
        filtro = or_(
            and_(Auditoria.entidad == "animal", Auditoria.entidad_id == animal_id),
            and_(Auditoria.entidad == "ordeno",
                 Auditoria.entidad_id.in_(select(Ordeno.id).where(Ordeno.animal_id == animal_id))),
            and_(Auditoria.entidad == "salida",
                 Auditoria.entidad_id.in_(select(SalidaAnimal.id).where(SalidaAnimal.animal_id == animal_id))),
        )
        if acciones is not None:
            filtro = and_(filtro, Auditoria.accion.in_(list(acciones)))
        total = self._db.scalar(select(func.count(Auditoria.id)).where(filtro))
        consulta = select(Auditoria).where(filtro).order_by(Auditoria.id.desc())
        if page is not None and page_size is not None:
            consulta = consulta.offset((page - 1) * page_size).limit(page_size)
        return self._db.scalars(consulta).all(), total
