"""S2-PB-09-BE: pruebas del cálculo puro de producción, descarte y disponibilidad.

Solo prueban app/services/calculos.py, que no usa base de datos ni FastAPI. Cubren las tres
situaciones que pide la historia: redondeo, cero litros y ordeños anulados.
"""
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.services import calculos


def ordeno(prod_cl, desc_cl=0, anulado=False):
    return SimpleNamespace(centilitros_producidos=prod_cl, centilitros_descartados=desc_cl, anulado=anulado)


# ------------------------------------------------------------------ conversión y redondeo
@pytest.mark.parametrize("centilitros, litros", [
    (1250, 12.5), (7, 0.07), (1, 0.01), (99, 0.99), (100, 1.0), (1999, 19.99), (0, 0.0),
])
def test_los_centilitros_se_muestran_como_litros_con_hasta_dos_decimales(centilitros, litros):
    resultado = calculos.a_litros(centilitros)
    assert resultado == litros
    assert round(resultado, 2) == resultado  # nunca más de dos decimales


@pytest.mark.parametrize("centilitros, texto", [
    (1250, "12.50"), (7, "0.07"), (0, "0.00"), (9223372036854775807, "92233720368547758.07"),
])
def test_la_conversion_exacta_siempre_trae_dos_decimales(centilitros, texto):
    assert calculos.a_litros_decimal(centilitros) == Decimal(texto)
    assert str(calculos.a_litros_decimal(centilitros)) == texto


def test_sumar_en_centilitros_evita_el_error_de_coma_flotante():
    assert 0.1 + 0.2 != 0.3  # con floats la suma se desvía...
    producidos, _, _ = calculos.totales_vigentes([ordeno(10), ordeno(20)])
    assert producidos == 30 and calculos.a_litros(producidos) == 0.3  # ...con enteros no


def test_disponible_se_resta_en_enteros_y_luego_se_convierte():
    # 0.30 - 0.10 con floats da 0.19999999999999998; con centilitros 30 - 10 = 20 -> 0.2
    assert 0.30 - 0.10 != 0.20
    assert calculos.disponible_cl(30, 10) == 20
    assert calculos.litros_publicos(30, 10)["litros_disponibles"] == 0.2


# ------------------------------------------------------------------ disponible = producción - descarte
@pytest.mark.parametrize("producidos, descartados, disponible", [
    (1250, 50, 1200), (1250, 0, 1250), (1250, 1250, 0), (0, 0, 0), (1, 0, 1),
])
def test_disponible_es_produccion_menos_descarte(producidos, descartados, disponible):
    assert calculos.disponible_cl(producidos, descartados) == disponible


def test_el_descarte_mayor_que_la_produccion_no_se_calcula():
    with pytest.raises(ValueError):
        calculos.disponible_cl(100, 101)


def test_litros_publicos_trae_producidos_descartados_y_disponibles():
    assert calculos.litros_publicos(1250, 50) == {
        "litros_producidos": 12.5, "litros_descartados": 0.5, "litros_disponibles": 12.0}


# ------------------------------------------------------------------ cero litros
def test_cero_litros_es_un_valor_valido_y_distinto_de_no_tener_datos():
    assert calculos.litros_publicos(0, 0) == {
        "litros_producidos": 0.0, "litros_descartados": 0.0, "litros_disponibles": 0.0}
    assert calculos.totales_vigentes([ordeno(0, 0)]) == (0, 0, 1)  # un ordeño de cero litros SÍ cuenta
    assert calculos.totales_vigentes([]) == (0, 0, 0)               # ninguno vigente: cantidad 0


# ------------------------------------------------------------------ ordeños anulados
def test_los_anulados_no_suman_en_los_totales():
    ordenos = [ordeno(1000, 100), ordeno(600, 0, anulado=True), ordeno(250, 50)]
    assert calculos.totales_vigentes(ordenos) == (1250, 150, 2)


def test_si_todos_estan_anulados_no_hay_ordenos_vigentes():
    assert calculos.totales_vigentes([ordeno(1000, 100, anulado=True), ordeno(5, 0, anulado=True)]) == (0, 0, 0)


def test_los_anulados_no_alteran_el_disponible():
    producidos, descartados, _ = calculos.totales_vigentes([ordeno(1000, 100), ordeno(9999, 9999, anulado=True)])
    assert calculos.disponible_cl(producidos, descartados) == 900
