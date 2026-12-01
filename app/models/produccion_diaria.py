"""Totales de producción por animal y día: efecto derivado que se recalcula con cada ordeño."""
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, _ahora_utc


class ProduccionDiaria(Base):
    """Suma de los ordeños VIGENTES (no anulados) de un animal en un día.

    Es un dato derivado: nunca se edita a mano, solo lo escribe `services/produccion.py` dentro
    de la MISMA transacción que el ordeño y su auditoría (HT-02, RF06). Un día sin ordeños
    vigentes no tiene fila (un turno ausente no equivale a cero).
    """
    __tablename__ = "produccion_diaria"
    __table_args__ = (
        UniqueConstraint("animal_id", "fecha", name="uq_produccion_diaria"),
        CheckConstraint("centilitros_producidos >= 0", name="ck_pd_produccion_no_negativa"),
        CheckConstraint("centilitros_descartados >= 0", name="ck_pd_descarte_no_negativo"),
        CheckConstraint("centilitros_descartados <= centilitros_producidos", name="ck_pd_descarte_le_produccion"),
        CheckConstraint("ordenos_vigentes > 0", name="ck_pd_con_ordenos"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animal.id"), nullable=False)
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    centilitros_producidos: Mapped[int] = mapped_column(Integer, nullable=False)
    centilitros_descartados: Mapped[int] = mapped_column(Integer, nullable=False)
    ordenos_vigentes: Mapped[int] = mapped_column(Integer, nullable=False)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime, default=_ahora_utc, nullable=False)
