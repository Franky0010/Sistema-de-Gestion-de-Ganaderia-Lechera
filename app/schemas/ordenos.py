"""Esquemas de /api/v1/ordenos. `extra="forbid"`: el cliente no puede enviar el responsable ni la
fecha de creación (los fija el servidor a partir de la sesión, PB-07 criterio 2)."""
from datetime import date
from decimal import Decimal
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictInt


class OrdenoNuevo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    animal_id: StrictInt
    fecha: date
    turno: Literal["mañana", "tarde"]
    litros_producidos: Decimal = Field(allow_inf_nan=False)
    litros_descartados: Decimal = Field(allow_inf_nan=False)
    observaciones: Optional[str] = None


class CorreccionOrdeno(BaseModel):
    model_config = ConfigDict(extra="forbid")
    litros_producidos: Decimal = Field(allow_inf_nan=False)
    litros_descartados: Decimal = Field(allow_inf_nan=False)
    observaciones: Optional[str] = None  # si no se envía, se conservan las actuales
    motivo: str
    version: StrictInt


class CambioOrdeno(BaseModel):
    """Anular o reactivar: solo el motivo y la versión que el cliente conoce."""
    model_config = ConfigDict(extra="forbid")
    motivo: str
    version: StrictInt
