"""Cálculo de producción, descarte y disponibilidad (PB-09 / RF06).

Reglas, todas en UN solo lugar para que ningún endpoint ni consulta las reimplemente:

1. Los litros se almacenan como CENTILITROS ENTEROS (12,50 L -> 1250 cL). Toda suma y resta se
   hace con enteros; solo al mostrar se convierte a litros (hasta dos decimales). Así no hay
   errores de coma flotante: 0,1 + 0,2 con floats da 0,30000000000000004, con centilitros 10 + 20 = 30.
2. Volumen disponible = producción - descarte (en centilitros, antes de convertir).
3. Solo cuentan los ordeños VIGENTES (no anulados).

Este módulo no importa la base de datos ni FastAPI: son funciones puras, fáciles de probar.
"""
from decimal import Decimal
from typing import Iterable, Protocol

CENTILITROS_POR_LITRO = 100


class _OrdenoCalculable(Protocol):
    anulado: bool
    centilitros_producidos: int
    centilitros_descartados: int


def a_litros(centilitros: int) -> float:
    """Centilitros enteros -> litros (hasta dos decimales). 1250 -> 12.5; 7 -> 0.07."""
    return centilitros / CENTILITROS_POR_LITRO


def a_litros_decimal(centilitros: int) -> Decimal:
    """Igual que a_litros pero exacto, con siempre dos decimales: 1250 -> Decimal('12.50')."""
    return (Decimal(centilitros) / CENTILITROS_POR_LITRO).quantize(Decimal("0.01"))


def disponible_cl(producidos_cl: int, descartados_cl: int) -> int:
    """Volumen disponible en centilitros: producción menos descarte."""
    if descartados_cl > producidos_cl:
        raise ValueError("el descarte no puede superar la producción")
    return producidos_cl - descartados_cl


def litros_publicos(producidos_cl: int, descartados_cl: int) -> dict:
    """Los tres valores que muestra la API, en litros: producidos, descartados y disponibles."""
    return {
        "litros_producidos": a_litros(producidos_cl),
        "litros_descartados": a_litros(descartados_cl),
        "litros_disponibles": a_litros(disponible_cl(producidos_cl, descartados_cl)),
    }


def totales_vigentes(ordenos: Iterable[_OrdenoCalculable]) -> tuple[int, int, int]:
    """(producción cL, descarte cL, cantidad de ordeños vigentes) ignorando los anulados."""
    producidos = descartados = vigentes = 0
    for o in ordenos:
        if o.anulado:
            continue
        producidos += o.centilitros_producidos
        descartados += o.centilitros_descartados
        vigentes += 1
    return producidos, descartados, vigentes
