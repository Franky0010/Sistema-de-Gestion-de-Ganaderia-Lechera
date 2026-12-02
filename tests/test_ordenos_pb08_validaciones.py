"""S2-PB-08-BE (#50): validaciones de cantidades y unicidad de ordeños sobre /api/v1.

Cubre lo que antes solo probaba tests/test_poc.py (ruta antigua del PoC, que se retira):
  - cero litros es un registro válido (criterio 3),
  - un solo registro por animal, fecha y turno aunque el existente esté anulado (criterio 2),
  - solicitudes concurrentes con la misma clave: una gana y el resto recibe conflicto (criterio 2),
  - el error de duplicado no deja escrituras parciales.

Copiar a tests/test_ordenos_pb08_validaciones.py.
"""
import threading
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import Auditoria, Ordeno, ProduccionDiaria
from app.repositories import UnidadDeTrabajoSQL
from app.services import ordenos as servicio

from .conftest import cliente_con_sesion, escribir
from .test_ordenos_salidas_api import codigo, crear_animal, dia, registrar


@pytest.fixture
def mundo(api):
    admin, operario = cliente_con_sesion(api, "admin"), cliente_con_sesion(api, "operario")
    return admin, operario, crear_animal(admin)


def auditorias_de_ordeno(api):
    return api.contar(Auditoria, Auditoria.entidad == "ordeno")


# ---------------------------------------------------------------- cero litros
def test_cero_litros_es_un_registro_valido_y_cuenta_como_ordeno_vigente(api, mundo):
    _, operario, animal = mundo
    r = registrar(operario, animal["id"], prod="0", desc="0")
    assert r.status_code == 201, r.text
    o = r.json()
    assert (o["litros_producidos"], o["litros_descartados"], o["litros_disponibles"]) == (0, 0, 0)
    # Cero litros es un dato: el total del día existe con un ordeño vigente (no es "sin datos").
    assert api.filas(select(ProduccionDiaria.centilitros_producidos, ProduccionDiaria.ordenos_vigentes)) == [(0, 1)]


def test_descartar_toda_la_produccion_es_valido(api, mundo):
    _, operario, animal = mundo
    r = registrar(operario, animal["id"], prod="10", desc="10")
    assert r.status_code == 201, r.text
    assert r.json()["litros_disponibles"] == 0


# ---------------------------------------------------------------- unicidad
def test_el_duplicado_se_rechaza_con_409_y_no_deja_escrituras_parciales(api, mundo):
    _, operario, animal = mundo
    assert registrar(operario, animal["id"], fecha=dia(5)).status_code == 201
    antes = (api.contar(Ordeno), api.contar(ProduccionDiaria), auditorias_de_ordeno(api))
    r = registrar(operario, animal["id"], fecha=dia(5), prod="99")
    assert codigo(r) == (409, "ORDENO_DUPLICADO")
    assert (api.contar(Ordeno), api.contar(ProduccionDiaria), auditorias_de_ordeno(api)) == antes
    # El total del día sigue siendo el del primer ordeño.
    assert api.filas(select(ProduccionDiaria.centilitros_producidos)) == [(1250,)]


def test_no_se_puede_crear_otro_ordeno_si_el_existente_esta_anulado(api, mundo):
    admin, operario, animal = mundo
    creado = registrar(operario, animal["id"], fecha=dia(5)).json()
    anulado = escribir(admin, "POST", f"/api/v1/ordenos/{creado['id']}/anular",
                       {"motivo": "Captura equivocada", "version": creado["version"]})
    assert anulado.status_code == 200, anulado.text
    r = registrar(operario, animal["id"], fecha=dia(5))
    assert codigo(r) == (409, "ORDENO_DUPLICADO")
    assert api.contar(Ordeno) == 1
    # La salida correcta es reactivar o corregir el existente, no crear otro.


def test_el_otro_turno_del_mismo_dia_si_se_puede_registrar(api, mundo):
    _, operario, animal = mundo
    assert registrar(operario, animal["id"], fecha=dia(5), turno="mañana").status_code == 201
    assert registrar(operario, animal["id"], fecha=dia(5), turno="tarde").status_code == 201
    assert api.filas(select(ProduccionDiaria.ordenos_vigentes)) == [(2,)]


# ---------------------------------------------------------------- concurrencia
def test_ocho_hilos_con_la_misma_clave_solo_uno_gana_en_el_servicio(api, mundo):
    _, _, animal = mundo
    fecha = date.fromisoformat(dia(7))
    barrera = threading.Barrier(8)
    resultados = []

    def intento():
        with api.SessionLocal() as db:
            barrera.wait()  # todos arrancan a la vez
            try:
                servicio.registrar_ordeno(
                    UnidadDeTrabajoSQL(db), animal_id=animal["id"], fecha=fecha, turno="tarde",
                    litros_producidos=Decimal("10"), litros_descartados=Decimal("0"), usuario="operario01")
                resultados.append("ok")
            except servicio.DuplicadoError:
                resultados.append("duplicado")
            except servicio.BloqueoTransitorio:
                resultados.append("bloqueo")  # SQLite ocupada: el cliente puede reintentar

    hilos = [threading.Thread(target=intento) for _ in range(8)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()

    assert resultados.count("ok") == 1, resultados
    assert resultados.count("ok") + resultados.count("duplicado") + resultados.count("bloqueo") == 8
    assert api.contar(Ordeno) == 1
    assert api.filas(select(ProduccionDiaria.ordenos_vigentes)) == [(1,)]
    assert auditorias_de_ordeno(api) == 1  # nada de auditorías huérfanas de los intentos perdidos


def test_solicitudes_http_simultaneas_con_la_misma_clave_crean_un_solo_ordeno(api, mundo):
    _, _, animal = mundo
    clientes = [cliente_con_sesion(api, "operario") for _ in range(4)]
    barrera = threading.Barrier(len(clientes))
    estados = []

    def intento(cliente):
        barrera.wait()
        estados.append(registrar(cliente, animal["id"], fecha=dia(9), turno="mañana").status_code)

    hilos = [threading.Thread(target=intento, args=(c,)) for c in clientes]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()

    assert estados.count(201) == 1, estados
    assert all(e in (201, 409, 503) for e in estados), estados  # 503 = base ocupada, reintentable
    assert api.contar(Ordeno) == 1
    assert auditorias_de_ordeno(api) == 1
