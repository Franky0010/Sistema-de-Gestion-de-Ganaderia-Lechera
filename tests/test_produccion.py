"""S2-PB-09-BE: producción, descarte y disponibilidad sobre ordeños reales.

Parte 1 (servicios, sin base de datos): conversión a centilitros, redondeo, cero litros, ordeños
anulados y consulta del total del día, con la unidad de trabajo en memoria (tests/memoria.py).
Parte 2 (HTTP): el recorrido completo por /api/v1 con sesión, rol y CSRF sobre SQLite.
El cálculo puro está en test_calculos.py.
"""
import datetime as dt
from datetime import timedelta
from decimal import Decimal

import pytest

from app.core.excepciones import ErrorApi
from app.services import animales as servicio_animales
from app.services import correcciones, ordenos, produccion
from app.services import usuarios as servicio_usuarios
from app.services.animales import hoy

from .conftest import cliente_con_sesion, escribir
from .memoria import UnidadDeTrabajoMemoria

INGRESO = dt.date(2020, 1, 1)
DIA = dt.date(2020, 3, 1)


# ------------------------------------------------------------------ ayudas (servicios)
def escenario():
    uow = UnidadDeTrabajoMemoria()
    admin = servicio_usuarios.crear_usuario(uow, None, nombre="Ana Admin", email="ana@finca.co",
                                            password="Clave-segura-1", rol="administrador")
    servicio_animales.crear_animal(uow, admin, {
        "arete": "A-100", "nombre": "Estrella", "raza": "Holstein", "procedencia": "Finca La Esperanza",
        "fecha_ingreso": INGRESO, "fecha_nacimiento": dt.date(2018, 1, 1), "edad_estimada_meses": None,
        "estado_inicial": "en_produccion"})
    return uow, admin


def ordeno(uow, actor, turno="mañana", prod="12.50", desc="0.50", fecha=DIA):
    return ordenos.registrar_ordeno(uow, animal_id=1, fecha=fecha, turno=turno, litros_producidos=Decimal(prod),
                                    litros_descartados=Decimal(desc), usuario=actor.email, actor=actor)


# ------------------------------------------------------------------ almacenamiento y conversión
def test_los_litros_se_guardan_como_centilitros_enteros_y_se_muestran_con_dos_decimales():
    uow, admin = escenario()
    o = ordeno(uow, admin, prod="12.50", desc="0.50")
    assert (o.centilitros_producidos, o.centilitros_descartados) == (1250, 50)
    assert isinstance(o.centilitros_producidos, int) and isinstance(o.centilitros_descartados, int)
    publico = ordenos.ordeno_publico(o)
    assert (publico["litros_producidos"], publico["litros_descartados"], publico["litros_disponibles"]) == (12.5, 0.5, 12.0)


@pytest.mark.parametrize("litros, centilitros", [
    ("0.29", 29), ("1.15", 115), ("0.07", 7), ("4.35", 435), ("19.99", 1999), ("12.5", 1250), ("12.500", 1250),
])
def test_la_conversion_a_centilitros_no_pierde_un_centilitro(litros, centilitros):
    # Con floats, 0.29 * 100 = 28.999999999999996 y 1.15 * 100 = 114.99999999999999: truncarían un centilitro.
    assert ordenos.a_centilitros(Decimal(litros), "litros_producidos") == centilitros


@pytest.mark.parametrize("litros", ["12.505", "12.5049", "0.001", "3.333333"])
def test_mas_de_dos_decimales_se_rechaza_y_no_se_redondea_en_silencio(litros):
    uow, admin = escenario()
    with pytest.raises(ordenos.ErrorDeValidacion) as error:
        ordeno(uow, admin, prod=litros, desc="0")
    assert error.value.campo == "litros_producidos" and "dos decimales" in str(error.value)
    assert len(uow.confirmados("ordenos")) == 0


# ------------------------------------------------------------------ disponible = producción - descarte
def test_el_total_del_dia_suma_los_turnos_y_el_disponible_es_produccion_menos_descarte():
    uow, admin = escenario()
    ordeno(uow, admin, turno="mañana", prod="10.10", desc="0.30")
    ordeno(uow, admin, turno="tarde", prod="8.25", desc="0.20")
    dia = produccion.consultar_dia(uow, 1, DIA)
    assert dia == {"animal_id": 1, "fecha": "2020-03-01", "con_datos": True, "ordenos_vigentes": 2,
                   "litros_producidos": 18.35, "litros_descartados": 0.5, "litros_disponibles": 17.85}


def test_sumar_decimales_en_centilitros_no_acumula_error():
    uow, admin = escenario()
    ordeno(uow, admin, turno="mañana", prod="0.10", desc="0")
    ordeno(uow, admin, turno="tarde", prod="0.20", desc="0")
    total = uow.produccion.del_dia(1, DIA)
    assert total.centilitros_producidos == 30  # con floats sería 0.30000000000000004
    assert produccion.consultar_dia(uow, 1, DIA)["litros_disponibles"] == 0.3


# ------------------------------------------------------------------ cero litros
def test_un_ordeno_de_cero_litros_cuenta_y_no_es_lo_mismo_que_no_tener_datos():
    uow, admin = escenario()
    ordeno(uow, admin, prod="0", desc="0")
    dia = produccion.consultar_dia(uow, 1, DIA)
    assert dia["con_datos"] is True and dia["ordenos_vigentes"] == 1
    assert (dia["litros_producidos"], dia["litros_descartados"], dia["litros_disponibles"]) == (0.0, 0.0, 0.0)


def test_descartar_todo_deja_cero_disponible():
    uow, admin = escenario()
    ordeno(uow, admin, prod="7.35", desc="7.35")
    assert produccion.consultar_dia(uow, 1, DIA)["litros_disponibles"] == 0.0


def test_un_dia_sin_ordenos_vigentes_responde_sin_datos_y_no_cero():
    uow, admin = escenario()
    dia = produccion.consultar_dia(uow, 1, DIA)
    assert dia == {"animal_id": 1, "fecha": "2020-03-01", "con_datos": False, "ordenos_vigentes": 0,
                   "litros_producidos": None, "litros_descartados": None, "litros_disponibles": None}


# ------------------------------------------------------------------ ordeños anulados
def test_un_ordeno_anulado_se_excluye_del_total_y_reactivarlo_lo_devuelve():
    uow, admin = escenario()
    ordeno(uow, admin, turno="mañana", prod="10", desc="1")
    tarde = ordeno(uow, admin, turno="tarde", prod="6", desc="0.50")
    correcciones.anular_ordeno(uow, admin, tarde.id, motivo="Registrado en la vaca equivocada", version=1)
    dia = produccion.consultar_dia(uow, 1, DIA)
    assert (dia["ordenos_vigentes"], dia["litros_producidos"], dia["litros_descartados"], dia["litros_disponibles"]) \
        == (1, 10.0, 1.0, 9.0)
    correcciones.reactivar_ordeno(uow, admin, tarde.id, motivo="Sí era de esta vaca", version=2)
    dia = produccion.consultar_dia(uow, 1, DIA)
    assert (dia["ordenos_vigentes"], dia["litros_producidos"], dia["litros_descartados"], dia["litros_disponibles"]) \
        == (2, 16.0, 1.5, 14.5)


def test_si_se_anulan_todos_los_ordenos_del_dia_queda_sin_datos():
    uow, admin = escenario()
    a, b = ordeno(uow, admin, turno="mañana"), ordeno(uow, admin, turno="tarde")
    correcciones.anular_ordeno(uow, admin, a.id, motivo="Duplicado", version=1)
    correcciones.anular_ordeno(uow, admin, b.id, motivo="Duplicado", version=1)
    assert produccion.consultar_dia(uow, 1, DIA)["con_datos"] is False


def test_el_ordeno_anulado_conserva_sus_litros_pero_no_suma():
    uow, admin = escenario()
    o = ordeno(uow, admin, prod="9.99", desc="0.99")
    correcciones.anular_ordeno(uow, admin, o.id, motivo="Error de captura", version=1)
    assert (o.centilitros_producidos, o.centilitros_descartados, o.anulado) == (999, 99, True)
    assert produccion.consultar_dia(uow, 1, DIA)["litros_producidos"] is None


def test_corregir_recalcula_el_total_con_la_misma_aritmetica():
    uow, admin = escenario()
    o = ordeno(uow, admin, prod="12.50", desc="0.50")
    correcciones.corregir_ordeno(uow, admin, o.id, litros_producidos=Decimal("13.05"), litros_descartados=Decimal("0.05"),
                                 motivo="Se leyó mal el medidor", version=1)
    dia = produccion.consultar_dia(uow, 1, DIA)
    assert (dia["litros_producidos"], dia["litros_descartados"], dia["litros_disponibles"]) == (13.05, 0.05, 13.0)


def test_consultar_el_dia_de_un_animal_inexistente_responde_404():
    uow, _ = escenario()
    with pytest.raises(ErrorApi) as error:
        produccion.consultar_dia(uow, 999, DIA)
    assert (error.value.status, error.value.code) == (404, "NO_ENCONTRADO")


# ================================================================== HTTP (/api/v1)
HOY = hoy()
INGRESO_API = HOY - timedelta(days=60)


def _dia(n):
    return (HOY - timedelta(days=n)).isoformat()


def _crear_animal(admin, arete="V-900"):
    r = escribir(admin, "POST", "/api/v1/animales", {
        "arete": arete, "nombre": "Luna", "raza": "Holstein", "procedencia": "Compra",
        "fecha_ingreso": INGRESO_API.isoformat(), "fecha_nacimiento": "2022-03-15", "edad_estimada_meses": None,
        "estado_inicial": "en_produccion"})
    assert r.status_code == 201, r.text
    return r.json()


def _registrar(cliente, animal_id, turno="mañana", prod="12.50", desc="0.50", fecha=None):
    r = escribir(cliente, "POST", "/api/v1/ordenos", {
        "animal_id": animal_id, "fecha": fecha or _dia(5), "turno": turno,
        "litros_producidos": prod, "litros_descartados": desc})
    assert r.status_code == 201, r.text
    return r.json()


def _total(cliente, animal_id, fecha=None):
    return cliente.get("/api/v1/produccion/diaria", params={"animal_id": animal_id, "fecha": fecha or _dia(5)})


@pytest.fixture
def mundo(api):
    admin, operario = cliente_con_sesion(api, "admin"), cliente_con_sesion(api, "operario")
    return admin, operario, _crear_animal(admin)


def test_api_el_alta_devuelve_producidos_descartados_y_disponibles_en_litros(mundo):
    admin, _, animal = mundo
    o = _registrar(admin, animal["id"], prod="12.50", desc="0.50")
    assert (o["litros_producidos"], o["litros_descartados"], o["litros_disponibles"]) == (12.5, 0.5, 12.0)


def test_api_el_total_del_dia_suma_los_turnos_vigentes(mundo):
    admin, _, animal = mundo
    _registrar(admin, animal["id"], turno="mañana", prod="10.10", desc="0.30")
    _registrar(admin, animal["id"], turno="tarde", prod="8.25", desc="0.20")
    r = _total(admin, animal["id"])
    assert r.status_code == 200, r.text
    assert r.json() == {"animal_id": animal["id"], "fecha": _dia(5), "con_datos": True, "ordenos_vigentes": 2,
                        "litros_producidos": 18.35, "litros_descartados": 0.5, "litros_disponibles": 17.85}


def test_api_los_tres_roles_pueden_consultar_el_total(api, mundo):
    admin, _, animal = mundo
    _registrar(admin, animal["id"])
    for rol in ("admin", "operario", "propietario"):
        assert _total(cliente_con_sesion(api, rol), animal["id"]).status_code == 200


def test_api_anular_excluye_el_ordeno_y_reactivar_lo_devuelve(mundo):
    admin, _, animal = mundo
    manana = _registrar(admin, animal["id"], turno="mañana", prod="10", desc="1")
    tarde = _registrar(admin, animal["id"], turno="tarde", prod="6", desc="0.50")
    r = escribir(admin, "POST", f"/api/v1/ordenos/{tarde['id']}/anular", {"motivo": "Vaca equivocada", "version": 1})
    assert r.status_code == 200 and r.json()["anulado"] is True
    dia = _total(admin, animal["id"]).json()
    assert (dia["ordenos_vigentes"], dia["litros_producidos"], dia["litros_disponibles"]) == (1, 10.0, 9.0)
    r = escribir(admin, "POST", f"/api/v1/ordenos/{tarde['id']}/reactivar", {"motivo": "Sí era", "version": 2})
    assert r.status_code == 200
    dia = _total(admin, animal["id"]).json()
    assert (dia["ordenos_vigentes"], dia["litros_producidos"], dia["litros_disponibles"]) == (2, 16.0, 14.5)
    assert manana["id"] != tarde["id"]


def test_api_cero_litros_es_dato_y_un_dia_sin_ordenos_es_sin_datos(mundo):
    admin, _, animal = mundo
    _registrar(admin, animal["id"], prod="0", desc="0")
    cero = _total(admin, animal["id"]).json()
    assert cero["con_datos"] is True and cero["litros_disponibles"] == 0.0
    vacio = _total(admin, animal["id"], _dia(6)).json()
    assert vacio["con_datos"] is False and vacio["litros_producidos"] is None and vacio["litros_disponibles"] is None


def test_api_todos_anulados_deja_el_dia_sin_datos(mundo):
    admin, _, animal = mundo
    o = _registrar(admin, animal["id"])
    escribir(admin, "POST", f"/api/v1/ordenos/{o['id']}/anular", {"motivo": "Duplicado", "version": 1})
    assert _total(admin, animal["id"]).json()["con_datos"] is False


def test_api_los_litros_con_mas_de_dos_decimales_se_rechazan(mundo):
    admin, _, animal = mundo
    r = escribir(admin, "POST", "/api/v1/ordenos", {
        "animal_id": animal["id"], "fecha": _dia(5), "turno": "mañana",
        "litros_producidos": "12.505", "litros_descartados": "0"})
    assert r.status_code == 422 and "litros_producidos" in r.json()["error"]["fields"]
    assert _total(admin, animal["id"]).json()["con_datos"] is False  # no quedó nada


def test_api_la_ficha_suma_solo_ordenos_vigentes_y_coincide_con_el_total_del_dia(mundo):
    admin, _, animal = mundo
    _registrar(admin, animal["id"], turno="mañana", prod="10.10", desc="0.30")
    anulado = _registrar(admin, animal["id"], turno="tarde", prod="99", desc="9")
    escribir(admin, "POST", f"/api/v1/ordenos/{anulado['id']}/anular", {"motivo": "Error", "version": 1})
    resumen = admin.get(f"/api/v1/animales/{animal['id']}/ficha").json()["resumen_productivo"]
    assert (resumen["ordenos_vigentes"], resumen["ordenos_anulados"]) == (1, 1)
    assert (resumen["litros_producidos"], resumen["litros_descartados"], resumen["litros_disponibles"]) == (10.1, 0.3, 9.8)
    dia = _total(admin, animal["id"]).json()
    assert dia["litros_disponibles"] == resumen["litros_disponibles"]


def test_api_consulta_invalida_animal_inexistente_y_sin_sesion(api, mundo):
    admin, _, animal = mundo
    assert _total(admin, 99999).status_code == 404
    assert admin.get("/api/v1/produccion/diaria", params={"animal_id": animal["id"]}).status_code == 422  # falta fecha
    assert admin.get("/api/v1/produccion/diaria", params={"animal_id": animal["id"], "fecha": "no-es-fecha"}).status_code == 422
    assert admin.get("/api/v1/produccion/diaria", params={"fecha": _dia(5)}).status_code == 422  # falta animal_id
    assert api.nuevo_cliente().get("/api/v1/produccion/diaria",
                                   params={"animal_id": animal["id"], "fecha": _dia(5)}).status_code == 401
