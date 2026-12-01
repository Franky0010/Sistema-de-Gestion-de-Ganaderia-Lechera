"""S2-HT-02-ORDENOS: recorrido HTTP completo (sesión, rol, CSRF) de ordeños, correcciones,
anulaciones y salidas, con su auditoría consultable y las pruebas de rollback sobre SQLite."""
import json
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import Animal, Auditoria, EstadoAnimal, Ordeno, ProduccionDiaria, SalidaAnimal
from app.services import auditoria, produccion
from app.services.animales import hoy

from .conftest import cliente_con_sesion, escribir

HOY = hoy()
INGRESO = HOY - timedelta(days=60)


def dia(n):
    return (HOY - timedelta(days=n)).isoformat()


def crear_animal(admin, arete="V-100"):
    r = escribir(admin, "POST", "/api/v1/animales", {
        "arete": arete, "nombre": "Luna", "raza": "Holstein", "procedencia": "Compra",
        "fecha_ingreso": INGRESO.isoformat(), "fecha_nacimiento": "2022-03-15", "edad_estimada_meses": None,
        "estado_inicial": "en_produccion"})
    assert r.status_code == 201, r.text
    return r.json()


def cuerpo_ordeno(animal_id, fecha=None, turno="mañana", prod="12.50", desc="0.50", **extra):
    return {"animal_id": animal_id, "fecha": fecha or dia(5), "turno": turno, "litros_producidos": prod,
            "litros_descartados": desc, **extra}


def registrar(cliente, animal_id, **kw):
    return escribir(cliente, "POST", "/api/v1/ordenos", cuerpo_ordeno(animal_id, **kw))


def totales(api):
    return {m.__tablename__: api.contar(m) for m in (Ordeno, ProduccionDiaria, Auditoria, EstadoAnimal, SalidaAnimal)}


def codigo(r):
    return r.status_code, r.json()["error"]["code"]


def falla(*_a, **_k):
    raise RuntimeError("fallo simulado antes del commit")


@pytest.fixture
def mundo(api):
    admin, operario = cliente_con_sesion(api, "admin"), cliente_con_sesion(api, "operario")
    return admin, operario, crear_animal(admin)


# ---------------------------------------------------------------- alta
def test_el_ordeno_queda_con_responsable_de_la_sesion_total_y_auditoria_consultable(api, mundo):
    admin, operario, animal = mundo
    r = registrar(operario, animal["id"])
    assert r.status_code == 201, r.text
    o = r.json()
    assert (o["responsable"], o["litros_disponibles"], o["version"], o["anulado"]) == ("operario@finca.co", 12.0, 1, False)
    fila = api.filas(select(Ordeno.creado_por, Ordeno.creado_por_id))
    assert fila == [("operario@finca.co", 2)]  # el usuario 2 es el operario del fixture
    assert api.filas(select(ProduccionDiaria.centilitros_producidos, ProduccionDiaria.ordenos_vigentes)) == [(1250, 1)]
    auditoria_api = admin.get("/api/v1/auditoria?entidad=ordeno").json()
    assert auditoria_api["total"] == 1
    a = auditoria_api["items"][0]
    assert (a["accion"], a["usuario"], a["entidad_id"], a["antes"], a["motivo"]) == ("crear", "operario@finca.co", o["id"], None, None)
    assert a["despues"]["centilitros_producidos"] == 1250 and a["momento"].endswith("Z")


def test_el_cliente_no_puede_fijar_responsable_ni_fecha_de_creacion(api, mundo):
    _, operario, animal = mundo
    antes = totales(api)
    r = registrar(operario, animal["id"], creado_por="otro@finca.co", creado_en="2020-01-01")
    assert r.status_code == 422 and totales(api) == antes


def test_validaciones_de_fecha_cantidad_y_estado_no_escriben_nada(api, mundo):
    admin, operario, animal = mundo
    antes = totales(api)
    casos = [({"fecha": (HOY + timedelta(days=1)).isoformat()}, "fecha"),
             ({"fecha": (INGRESO - timedelta(days=1)).isoformat()}, "fecha"),
             ({"prod": "-1"}, "litros_producidos"), ({"prod": "1", "desc": "2"}, "litros_descartados"),
             ({"prod": "1.234"}, "litros_producidos")]
    for extra, campo in casos:
        r = registrar(operario, animal["id"], **extra)
        assert codigo(r) == (422, "VALIDACION") and campo in r.json()["error"]["fields"], extra
    assert totales(api) == antes


def test_no_se_ordena_a_un_animal_seco_en_esa_fecha_ni_con_duplicado(api, mundo):
    admin, operario, animal = mundo
    escribir(admin, "POST", f"/api/v1/animales/{animal['id']}/estados",
             {"estado": "seco", "fecha_desde": dia(10), "motivo": "Fin de lactancia", "version": 1})
    assert codigo(registrar(operario, animal["id"], fecha=dia(5))) == (409, "ESTADO_INCOMPATIBLE")
    assert registrar(operario, animal["id"], fecha=dia(20)).status_code == 201
    assert codigo(registrar(operario, animal["id"], fecha=dia(20))) == (409, "ORDENO_DUPLICADO")
    assert api.contar(Ordeno) == 1 and api.contar(ProduccionDiaria) == 1


def test_roles_el_propietario_no_registra_ni_el_operario_corrige(api, mundo):
    admin, operario, animal = mundo
    propietario = cliente_con_sesion(api, "propietario")
    assert registrar(propietario, animal["id"]).status_code == 403
    o = registrar(operario, animal["id"]).json()
    r = escribir(operario, "PATCH", f"/api/v1/ordenos/{o['id']}",
                 {"litros_producidos": "13", "litros_descartados": "0", "motivo": "x", "version": 1})
    assert r.status_code == 403
    assert propietario.get(f"/api/v1/ordenos/{o['id']}").status_code == 200  # leer sí


# ---------------------------------------------------------------- corregir / anular / reactivar
def test_corregir_audita_antes_y_despues_con_motivo_y_actualiza_el_total(api, mundo):
    admin, operario, animal = mundo
    o = registrar(operario, animal["id"]).json()
    r = escribir(admin, "PATCH", f"/api/v1/ordenos/{o['id']}",
                 {"litros_producidos": "14", "litros_descartados": "1", "motivo": "Error de báscula", "version": 1})
    assert r.status_code == 200, r.text
    assert (r.json()["litros_producidos"], r.json()["version"], r.json()["responsable"]) == (14, 2, "operario@finca.co")
    assert api.filas(select(ProduccionDiaria.centilitros_producidos, ProduccionDiaria.centilitros_descartados)) == [(1400, 100)]
    a = admin.get(f"/api/v1/auditoria?entidad=ordeno&entidad_id={o['id']}&accion=corregir").json()["items"][0]
    assert (a["usuario"], a["motivo"]) == ("admin@finca.co", "Error de báscula")
    assert (a["antes"]["centilitros_producidos"], a["despues"]["centilitros_producidos"]) == (1250, 1400)
    assert (a["antes"]["version"], a["despues"]["version"]) == (1, 2)


def test_corregir_sin_motivo_o_con_version_vieja_no_cambia_nada(api, mundo):
    admin, operario, animal = mundo
    o = registrar(operario, animal["id"]).json()
    antes = totales(api)
    base = {"litros_producidos": "14", "litros_descartados": "0"}
    r = escribir(admin, "PATCH", f"/api/v1/ordenos/{o['id']}", {**base, "motivo": "  ", "version": 1})
    assert codigo(r) == (422, "VALIDACION") and "motivo" in r.json()["error"]["fields"]
    r = escribir(admin, "PATCH", f"/api/v1/ordenos/{o['id']}", {**base, "motivo": "x", "version": 5})
    assert codigo(r) == (409, "VERSION_OBSOLETA")
    assert totales(api) == antes and api.filas(select(Ordeno.centilitros_producidos, Ordeno.version)) == [(1250, 1)]


def test_anular_y_reactivar_recalculan_y_conservan_autoria_original(api, mundo):
    admin, operario, animal = mundo
    o = registrar(operario, animal["id"]).json()
    original = api.filas(select(Ordeno.creado_por, Ordeno.creado_por_id, Ordeno.creado_en, Ordeno.fecha))
    r = escribir(admin, "POST", f"/api/v1/ordenos/{o['id']}/anular", {"motivo": "Vaca equivocada", "version": 1})
    assert r.status_code == 200 and r.json()["anulado"] is True
    assert api.contar(ProduccionDiaria) == 0 and api.contar(Ordeno) == 1  # sin total, pero el ordeño se conserva
    r = escribir(admin, "POST", f"/api/v1/ordenos/{o['id']}/reactivar", {"motivo": "Sí era ella", "version": 2})
    assert r.status_code == 200 and r.json()["anulado"] is False and r.json()["version"] == 3
    assert api.filas(select(ProduccionDiaria.centilitros_producidos)) == [(1250,)]
    assert api.filas(select(Ordeno.creado_por, Ordeno.creado_por_id, Ordeno.creado_en, Ordeno.fecha)) == original
    acciones = api.filas(select(Auditoria.accion, Auditoria.motivo).where(Auditoria.entidad == "ordeno").order_by(Auditoria.id))
    assert acciones == [("crear", None), ("anular", "Vaca equivocada"), ("reactivar", "Sí era ella")]


def test_anular_sin_motivo_responde_422(api, mundo):
    admin, operario, animal = mundo
    o = registrar(operario, animal["id"]).json()
    r = escribir(admin, "POST", f"/api/v1/ordenos/{o['id']}/anular", {"motivo": "", "version": 1})
    assert codigo(r) == (422, "VALIDACION") and api.filas(select(Ordeno.anulado)) == [(False,)]


def test_ordeno_inexistente_es_404(api, mundo):
    admin, _, _ = mundo
    assert codigo(admin.get("/api/v1/ordenos/999")) == (404, "NO_ENCONTRADO")


# ---------------------------------------------------------------- rollback (HT-02, criterio 2)
@pytest.mark.parametrize("donde, objeto", [("recalculo", produccion), ("auditoria", auditoria)])
def test_si_falla_el_recalculo_o_la_auditoria_el_alta_no_deja_nada(api, mundo, monkeypatch, donde, objeto):
    _, operario, animal = mundo
    antes = totales(api)
    monkeypatch.setattr(objeto, "recalcular_dia" if donde == "recalculo" else "registrar", falla)
    with pytest.raises(RuntimeError):
        registrar(operario, animal["id"])
    assert totales(api) == antes


@pytest.mark.parametrize("donde, objeto", [("recalculo", produccion), ("auditoria", auditoria)])
def test_si_falla_la_correccion_se_revierte_ordeno_version_y_total(api, mundo, monkeypatch, donde, objeto):
    admin, operario, animal = mundo
    o = registrar(operario, animal["id"]).json()
    antes = totales(api)
    monkeypatch.setattr(objeto, "recalcular_dia" if donde == "recalculo" else "registrar", falla)
    with pytest.raises(RuntimeError):
        escribir(admin, "PATCH", f"/api/v1/ordenos/{o['id']}",
                 {"litros_producidos": "14", "litros_descartados": "0", "motivo": "x", "version": 1})
    assert totales(api) == antes
    assert api.filas(select(Ordeno.centilitros_producidos, Ordeno.version)) == [(1250, 1)]
    assert api.filas(select(ProduccionDiaria.centilitros_producidos)) == [(1250,)]


def test_si_falla_la_auditoria_la_anulacion_se_revierte_y_el_total_sigue(api, mundo, monkeypatch):
    admin, operario, animal = mundo
    o = registrar(operario, animal["id"]).json()
    antes = totales(api)
    monkeypatch.setattr(auditoria, "registrar", falla)
    with pytest.raises(RuntimeError):
        escribir(admin, "POST", f"/api/v1/ordenos/{o['id']}/anular", {"motivo": "x", "version": 1})
    assert totales(api) == antes and api.filas(select(Ordeno.anulado)) == [(False,)]


# ---------------------------------------------------------------- salidas
def cuerpo_salida(**cambios):
    return {"tipo": "venta", "fecha": dia(2), "motivo": "Vendida a Finca Los Pinos", "observaciones": "Pago contado",
            "version": 1, **cambios}


def test_la_salida_deja_estado_detalle_version_y_dos_auditorias(api, mundo):
    admin, _, animal = mundo
    r = escribir(admin, "POST", f"/api/v1/animales/{animal['id']}/salida", cuerpo_salida())
    assert r.status_code == 201, r.text
    c = r.json()
    assert (c["salida"]["tipo"], c["estado"]["estado"], c["animal"]["estado_actual"], c["animal"]["version"]) == \
        ("venta", "fuera_del_hato", "fuera_del_hato", 2)
    assert api.filas(select(SalidaAnimal.tipo, SalidaAnimal.fecha, SalidaAnimal.responsable_id)) == [("venta", HOY - timedelta(days=2), 1)]
    historial = admin.get(f"/api/v1/animales/{animal['id']}/estados").json()["items"]
    assert [e["estado"] for e in historial] == ["en_produccion", "fuera_del_hato"]
    items = admin.get("/api/v1/auditoria?page_size=100").json()["items"]
    sal = [a for a in items if a["entidad"] == "salida"][0]
    assert (sal["accion"], sal["usuario"], sal["motivo"], sal["antes"]) == ("registrar_salida", "admin@finca.co", "Vendida a Finca Los Pinos", None)
    assert sal["despues"]["tipo"] == "venta"
    est = [a for a in items if a["entidad"] == "animal" and a["accion"] == "cambiar_estado"][0]
    assert (est["antes"]["estado"], est["despues"]["estado"]) == ("en_produccion", "fuera_del_hato")


def test_salida_solo_el_administrador_y_con_datos_validos(api, mundo):
    admin, operario, animal = mundo
    assert escribir(operario, "POST", f"/api/v1/animales/{animal['id']}/salida", cuerpo_salida()).status_code == 403
    antes = totales(api)
    for cambios, campo in [({"tipo": "regalo"}, "tipo"), ({"motivo": " "}, "motivo"),
                           ({"fecha": (HOY + timedelta(days=1)).isoformat()}, "fecha"),
                           ({"fecha": (INGRESO - timedelta(days=1)).isoformat()}, "fecha")]:
        r = escribir(admin, "POST", f"/api/v1/animales/{animal['id']}/salida", cuerpo_salida(**cambios))
        assert codigo(r) == (422, "VALIDACION") and campo in r.json()["error"]["fields"], cambios
    assert totales(api) == antes and api.filas(select(Animal.version)) == [(1,)]


def test_salida_retroactiva_con_ordenos_vigentes_se_rechaza_hasta_anularlos(api, mundo):
    admin, operario, animal = mundo
    o = registrar(operario, animal["id"], fecha=dia(5)).json()
    antes = totales(api)
    r = escribir(admin, "POST", f"/api/v1/animales/{animal['id']}/salida", cuerpo_salida(fecha=dia(10)))
    assert codigo(r) == (409, "ESTADO_INCOMPATIBLE") and totales(api) == antes
    escribir(admin, "POST", f"/api/v1/ordenos/{o['id']}/anular", {"motivo": "Error de fecha", "version": 1})
    assert escribir(admin, "POST", f"/api/v1/animales/{animal['id']}/salida", cuerpo_salida(fecha=dia(10))).status_code == 201


def test_tras_la_salida_no_hay_mas_salidas_ni_ordenos(api, mundo):
    admin, operario, animal = mundo
    assert escribir(admin, "POST", f"/api/v1/animales/{animal['id']}/salida", cuerpo_salida()).status_code == 201
    assert codigo(escribir(admin, "POST", f"/api/v1/animales/{animal['id']}/salida", cuerpo_salida(version=2))) == (409, "ESTADO_INCOMPATIBLE")
    assert codigo(registrar(operario, animal["id"], fecha=dia(1))) == (409, "ESTADO_INCOMPATIBLE")
    assert api.contar(SalidaAnimal) == 1


def test_si_falla_la_auditoria_de_la_salida_no_queda_nada_ni_sube_la_version(api, mundo, monkeypatch):
    admin, _, animal = mundo
    antes = totales(api)
    original = auditoria.registrar

    def falla_en_salida(repo, **kw):  # la auditoría del animal ya se había escrito: debe deshacerse
        if kw["entidad"] == "salida":
            raise RuntimeError("fallo simulado antes del commit")
        return original(repo, **kw)

    monkeypatch.setattr(auditoria, "registrar", falla_en_salida)
    with pytest.raises(RuntimeError):
        escribir(admin, "POST", f"/api/v1/animales/{animal['id']}/salida", cuerpo_salida())
    assert totales(api) == antes and api.filas(select(Animal.version)) == [(1,)]
    assert admin.get(f"/api/v1/animales/{animal['id']}").json()["estado_actual"] == "en_produccion"
