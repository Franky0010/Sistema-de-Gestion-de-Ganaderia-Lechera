"""Salidas del hato (RF12 / PB-06): venta, muerte, descarte, robo o traslado."""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, _ahora_utc


TIPOS_SALIDA = ("venta", "muerte", "descarte", "robo", "traslado")


class SalidaAnimal(Base):
    """Detalle de la salida de un animal. El hecho "fuera del hato" vive en `estado_animal`
    (historial); esta tabla guarda el tipo, la observación y enlaza ambos con claves foráneas.

    Es de solo inserción (triggers en app/db/triggers.py) y un animal sale una única vez.
    """
    __tablename__ = "salida_animal"
    __table_args__ = (
        UniqueConstraint("animal_id", name="uq_salida_animal"),
        UniqueConstraint("estado_id", name="uq_salida_estado"),
        CheckConstraint("tipo IN ('venta', 'muerte', 'descarte', 'robo', 'traslado')", name="ck_salida_tipo"),
        CheckConstraint("length(trim(motivo)) > 0", name="ck_salida_motivo"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animal.id"), nullable=False)
    estado_id: Mapped[int] = mapped_column(ForeignKey("estado_animal.id"), nullable=False)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    fecha: Mapped[date] = mapped_column(Date, nullable=False)  # fecha efectiva (= fecha_desde del estado)
    motivo: Mapped[str] = mapped_column(String(500), nullable=False)
    observaciones: Mapped[Optional[str]] = mapped_column(Text)
    responsable_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=_ahora_utc, nullable=False)
