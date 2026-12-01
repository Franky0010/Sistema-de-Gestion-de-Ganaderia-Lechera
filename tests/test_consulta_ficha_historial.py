"""S2-PB-05-BE: consulta de ficha e historial por rol (búsqueda, historial consolidado, auditoría).

Recorrido HTTP completo (sesión y rol reales) sobre SQLite temporal, como el resto del Sprint 2.
"""
import json
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import Animal, Auditoria, EstadoAnimal, Ordeno, Sesion, Usuario
from app.services.animales import hoy

from .conftest import cliente_con_sesion, escribir

HOY = hoy()
INGRESO = HOY - timedelta(days=60)
ROLES = ("admin", "operario", "propietario")
FRAGMENTOS_SECRETOS = ("password", "clave", "token", "hash", "sesion", "session", "cookie", "csrf", "secret")


def dia(n):
    return (HOY - timedelta(days=n)).isoformat()


def crear_animal(admin, arete="V-100"):
    r = escribir(admin, "POST", "/api/v1/animales", {
        "arete": arete, "nombre": "Luna", "raza": "Holstein", "procedencia": "Compra",
        "fecha_ingreso": INGRESO.isoformat(), "fecha_nacimiento": "2022-03-15", "edad_estimada_meses": None,
        "estado_inicial": "en_produccion"})
    assert r.status_code == 201, r.text
    return r.json()


def registrar(cliente, animal_id, fecha=None, turno="mañana", prod="12.50", desc="0.50"):
    r = escribir(cliente, "POST", "/api/v1/ordenos", {
        "animal_id": animal_id, "fecha": fecha or dia(5), "turno": turno,
        "litros_producidos": prod, "litros_descartados": desc})
    assert r.status_code == 201, r.text
    return r.json()


def codigo(r):
    return r.status_code, r.json()["error"]["code"]


def claves(valor):
    """Todas las claves de un JSON, en cualquier nivel."""
    if isinstance(valor, dict):
        for k, v in valor.items():
            yield str(k)
            yield from claves(v)
    elif isinstance(valor, list):
        for v in valor:
            yield from claves(v)


@pytest.fixture
def clientes(api):
    return {rol: cliente_con_sesion(api, rol) for rol in ROLES}


@pytest.fixture
def caso(api, clientes):
    """Un animal con la vida completa: alta, ordeño, corrección, anulación y reactivación."""
    admin, operario = clientes["admin"], clientes["operario"]
    animal = crear_animal(admin)
    o = registrar(operario, animal["id"])
    r = escribir(admin, "PATCH", f"/api/v1/ordenos/{o['id']}", {
        "litros_producidos": "14", "litros_descartados": "1", "motivo": "Error de báscula", "version": 1})
    assert r.status_code == 200, r.text
    r = escribir(admin, "POST", f"/api/v1/ordenos/{o['id']}/anular", {"motivo": "Registrado en el animal equivocado", "version": 2})
    assert r.status_code == 200, r.text
    r = escribir(admin, "POST", f"/api/v1/ordenos/{o['id']}/reactivar", {"motivo": "Era el animal correcto", "version": 3})
    assert r.status_code == 200, r.text
    return animal, o


# ---------------------------------------------------------------- criterio 1: búsqueda por arete o id
@pytest.mark.parametrize("rol", ROLES)
def test_los_tres_roles_buscan_por_arete_e_identificador(api, clientes, rol):
    a1 = crear_animal(clientes["admin"], "V-100")
    a2 = crear_animal(clientes["admin"], "V-101")
    a3 = crear_animal(clientes["admin"], "G-777")
    c = clientes[rol]

    r = c.get("/api/v1/animales", params={"q": "v-100"})  # el arete no distingue mayúsculas
    assert r.status_code == 200, r.text
    assert [i["id"] for i in r.json()["items"]] == [a1["id"]] and r.json()["total"] == 1
    assert r.json()["items"][0]["arete"] == "V-100" and r.json()["items"][0]["estado_actual"] == "en_produccion"

    r = c.get("/api/v1/animales", params={"q": "V-10"})  # parte del arete
    assert [i["id"] for i in r.json()["items"]] == [a1["id"], a2["id"]]

    r = c.get("/api/v1/animales", params={"q": str(a3["id"])})  # identificador numérico
    assert [i["id"] for i in r.json()["items"]] == [a3["id"]]

    r = c.get("/api/v1/animales", params={"q": "  V-101  "})  # espacios extremos se ignoran
    assert [i["id"] for i in r.json()["items"]] == [a2["id"]]

    r = c.get("/api/v1/animales", params={"q": "NO-EXISTE"})
    assert r.status_code == 200 and r.json()["items"] == [] and r.json()["total"] == 0


def test_busqueda_vacia_lista_todo_pagina_y_toma_los_comodines_como_texto(api, clientes):
    admin = clientes["admin"]
    for arete in ("V-100", "V-101", "G-777"):
        crear_animal(admin, arete)
    r = clientes["propietario"].get("/api/v1/animales")
    assert r.status_code == 200 and r.json()["total"] == 3 and len(r.json()["items"]) == 3
    r = clientes["propietario"].get("/api/v1/animales", params={"page_size": 2, "page": 2})
    assert r.json()["total"] == 3 and len(r.json()["items"]) == 1 and r.json()["page"] == 2
    for comodin in ("%", "_", "V-1_0"):  # no son comodines de LIKE: se buscan literalmente
        assert clientes["operario"].get("/api/v1/animales", params={"q": comodin}).json()["total"] == 0
    # Un número gigante no rompe la búsqueda: no cabe como id, pero sigue siendo texto de arete.
    r = clientes["operario"].get("/api/v1/animales", params={"q": "9" * 40})
    assert r.status_code == 200 and r.json()["total"] == 0


def test_busqueda_con_parametros_invalidos_responde_422(api, clientes):
    c = clientes["admin"]
    assert codigo(c.get("/api/v1/animales", params={"q": "x" * 51})) == (422, "VALIDACION")
    assert codigo(c.get("/api/v1/animales", params={"page": 0})) == (422, "VALIDACION")
    assert codigo(c.get("/api/v1/animales", params={"page_size": 101})) == (422, "VALIDACION")


@pytest.mark.parametrize("ruta", ["/api/v1/animales", "/api/v1/animales/1/ficha",
                                  "/api/v1/animales/1/historial", "/api/v1/animales/1/auditoria"])
def test_sin_sesion_todo_es_401(api, ruta):
    r = api.nuevo_cliente().get(ruta)
    assert codigo(r) == (401, "SESION_EXPIRADA")


# ---------------------------------------------------------------- ficha
@pytest.mark.parametrize("rol", ROLES)
def test_ficha_de_un_animal_en_el_hato(api, clientes, caso, rol):
    animal, _ = caso
    r = clientes[rol].get(f"/api/v1/animales/{animal['id']}/ficha")
    assert r.status_code == 200, r.text
    f = r.json()
    assert (f["animal"]["arete"], f["animal"]["estado_actual"], f["fuera_del_hato"], f["salida"]) == \
        ("V-100", "en_produccion", False, None)
    # Un ordeño vigente, ya corregido a 14 L con 1 L descartado.
    assert f["resumen_productivo"] == {
        "ordenos_vigentes": 1, "ordenos_anulados": 0, "litros_producidos": 14.0, "litros_descartados": 1.0,
        "litros_disponibles": 13.0, "primer_ordeno": dia(5), "ultimo_ordeno": dia(5)}


def test_el_resumen_productivo_excluye_los_ordenos_anulados(api, clientes):
    admin, operario = clientes["admin"], clientes["operario"]
    animal = crear_animal(admin)
    registrar(operario, animal["id"], fecha=dia(5), turno="mañana", prod="12.50", desc="0.50")
    o2 = registrar(operario, animal["id"], fecha=dia(5), turno="tarde", prod="10", desc="0")
    escribir(admin, "POST", f"/api/v1/ordenos/{o2['id']}/anular", {"motivo": "Duplicado", "version": 1})
    r = clientes["propietario"].get(f"/api/v1/animales/{animal['id']}/ficha").json()["resumen_productivo"]
    assert (r["ordenos_vigentes"], r["ordenos_anulados"], r["litros_producidos"], r["litros_disponibles"]) == (1, 1, 12.5, 12.0)


def test_animal_inexistente_o_id_invalido(api, clientes):
    for rol in ROLES:
        for sufijo in ("ficha", "historial"):
            assert codigo(clientes[rol].get(f"/api/v1/animales/999/{sufijo}")) == (404, "NO_ENCONTRADO")
            assert codigo(clientes[rol].get(f"/api/v1/animales/abc/{sufijo}")) == (422, "VALIDACION")
    assert codigo(clientes["admin"].get("/api/v1/animales/999/auditoria")) == (404, "NO_ENCONTRADO")


# ---------------------------------------------------------------- criterio 2: historial consolidado
@pytest.mark.parametrize("rol", ROLES)
def test_historial_consolida_estado_ordeno_correccion_anulacion_y_reactivacion(api, clientes, caso, rol):
    animal, o = caso
    r = clientes[rol].get(f"/api/v1/animales/{animal['id']}/historial")
    assert r.status_code == 200, r.text
    h = r.json()
    assert (h["animal_id"], h["arete"], h["total"]) == (animal["id"], "V-100", 5)
    assert [e["tipo"] for e in h["items"]] == ["estado", "ordeno", "correccion", "anulacion", "reactivacion"]
    estado, ordeno, correccion, anulacion, reactivacion = h["items"]

    assert (estado["detalle"], estado["responsable"], estado["fecha"]) == \
        ({"estado": "en_produccion"}, "admin@finca.co", INGRESO.isoformat())
    assert estado["motivo"] and estado["momento"].endswith("Z")

    # El ordeño aparece con lo que se registró (12,5 / 0,5) y por quién; "actual" muestra el estado de hoy.
    assert (ordeno["responsable"], ordeno["fecha"], ordeno["entidad_id"]) == ("operario@finca.co", dia(5), o["id"])
    assert (ordeno["detalle"]["turno"], ordeno["detalle"]["litros_producidos"], ordeno["detalle"]["litros_descartados"]) == ("mañana", 12.5, 0.5)
    assert ordeno["detalle"]["actual"] == {"litros_producidos": 14.0, "litros_descartados": 1.0, "anulado": False, "version": 4}

    assert (correccion["responsable"], correccion["motivo"], correccion["fecha"]) == ("admin@finca.co", "Error de báscula", dia(5))
    assert (correccion["detalle"]["antes"]["litros_producidos"], correccion["detalle"]["despues"]["litros_producidos"]) == (12.5, 14.0)
    assert (correccion["detalle"]["antes"]["litros_descartados"], correccion["detalle"]["despues"]["litros_descartados"]) == (0.5, 1.0)

    assert anulacion["motivo"] == "Registrado en el animal equivocado" and anulacion["responsable"] == "admin@finca.co"
    assert (anulacion["detalle"]["antes"]["anulado"], anulacion["detalle"]["despues"]["anulado"]) == (False, True)
    assert reactivacion["motivo"] == "Era el animal correcto"
    assert (reactivacion["detalle"]["antes"]["anulado"], reactivacion["detalle"]["despues"]["anulado"]) == (True, False)
    assert all(e["responsable_id"] is not None for e in h["items"])


def test_el_historial_es_el_mismo_para_los_tres_roles_y_no_trae_json_de_auditoria(api, clientes, caso):
    animal, _ = caso
    ruta = f"/api/v1/animales/{animal['id']}/historial"
    vistas = {rol: clientes[rol].get(ruta).json() for rol in ROLES}
    assert vistas["admin"] == vistas["operario"] == vistas["propietario"]
    for e in vistas["admin"]["items"]:
        assert "usuario" not in e and "antes" not in e and "despues" not in e  # eso es auditoría administrativa


def test_historial_filtra_por_tipo_ordena_y_pagina(api, clientes, caso):
    animal, _ = caso
    c, ruta = clientes["propietario"], f"/api/v1/animales/{animal['id']}/historial"
    por_tipo = c.get(ruta, params={"tipo": "correccion"}).json()
    assert por_tipo["total"] == 1 and por_tipo["items"][0]["tipo"] == "correccion"
    assert c.get(ruta, params={"tipo": "anulacion"}).json()["items"][0]["detalle"]["despues"]["anulado"] is True
    assert c.get(ruta, params={"tipo": "salida"}).json() == {
        "animal_id": animal["id"], "arete": "V-100", "items": [], "total": 0, "page": 1, "page_size": 20}

    desc = c.get(ruta, params={"orden": "desc"}).json()
    assert [e["tipo"] for e in desc["items"]] == ["reactivacion", "anulacion", "correccion", "ordeno", "estado"]

    p2 = c.get(ruta, params={"page": 2, "page_size": 2}).json()
    assert p2["total"] == 5 and [e["tipo"] for e in p2["items"]] == ["correccion", "anulacion"]
    p3 = c.get(ruta, params={"page": 3, "page_size": 2}).json()
    assert [e["tipo"] for e in p3["items"]] == ["reactivacion"]

    assert codigo(c.get(ruta, params={"tipo": "borrado"})) == (422, "VALIDACION")
    r = c.get(ruta, params={"orden": "al_azar"})
    assert codigo(r) == (422, "VALIDACION") and "orden" in r.json()["error"]["fields"]


# ---------------------------------------------------------------- animales fuera del hato
@pytest.fixture
def fuera(api, clientes):
    """Animal con un ordeño previo y su salida por venta."""
    admin, operario = clientes["admin"], clientes["operario"]
    animal = crear_animal(admin, "V-300")
    registrar(operario, animal["id"], fecha=dia(5))
    r = escribir(admin, "POST", f"/api/v1/animales/{animal['id']}/salida", {
        "tipo": "venta", "fecha": dia(1), "motivo": "Venta a la feria", "observaciones": "Comprador local", "version": 1})
    assert r.status_code == 201, r.text
    return animal


@pytest.mark.parametrize("rol", ROLES)
def test_un_animal_fuera_del_hato_se_encuentra_y_su_ficha_e_historial_siguen_disponibles(api, clientes, fuera, rol):
    c = clientes[rol]
    r = c.get("/api/v1/animales", params={"q": "V-300"})
    assert r.json()["total"] == 1 and r.json()["items"][0]["estado_actual"] == "fuera_del_hato"

    f = c.get(f"/api/v1/animales/{fuera['id']}/ficha").json()
    assert f["fuera_del_hato"] is True and f["animal"]["estado_actual"] == "fuera_del_hato"
    assert (f["salida"]["tipo"], f["salida"]["fecha"], f["salida"]["motivo"], f["salida"]["observaciones"]) == \
        ("venta", dia(1), "Venta a la feria", "Comprador local")
    assert f["resumen_productivo"]["ordenos_vigentes"] == 1  # la producción previa a la salida se conserva

    h = c.get(f"/api/v1/animales/{fuera['id']}/historial").json()
    assert [e["tipo"] for e in h["items"]].count("estado") == 2  # en_produccion y fuera_del_hato
    assert [e["detalle"] for e in h["items"] if e["tipo"] == "salida"] == [{"tipo": "venta", "observaciones": "Comprador local"}]
    assert {e["tipo"] for e in h["items"]} == {"estado", "ordeno", "salida"}
    salida = next(e for e in h["items"] if e["tipo"] == "salida")
    assert (salida["responsable"], salida["motivo"], salida["fecha"]) == ("admin@finca.co", "Venta a la feria", dia(1))


def test_animal_del_poc_sin_historial_de_estados_no_rompe_la_consulta(api, clientes):
    with api.SessionLocal() as db:
        db.add(Animal(arete="LEGADO-1"))
        db.commit()
    animal_id = api.consultar(select(Animal.id).where(Animal.arete == "LEGADO-1"))[0]
    for rol in ROLES:
        f = clientes[rol].get(f"/api/v1/animales/{animal_id}/ficha").json()
        assert f["animal"]["estado_actual"] is None and f["salida"] is None and f["fuera_del_hato"] is False
        h = clientes[rol].get(f"/api/v1/animales/{animal_id}/historial").json()
        assert h["items"] == [] and h["total"] == 0


# ---------------------------------------------------------------- criterio 3: auditoría solo del administrador
def test_auditoria_completa_del_animal_solo_para_el_administrador(api, clientes, caso):
    animal, o = caso
    ruta = f"/api/v1/animales/{animal['id']}/auditoria"
    for rol in ("operario", "propietario"):
        assert codigo(clientes[rol].get(ruta)) == (403, "SIN_PERMISO")
    # El 403 llega antes que el 404: un rol sin permiso no averigua si el animal existe.
    assert codigo(clientes["operario"].get("/api/v1/animales/999/auditoria")) == (403, "SIN_PERMISO")

    r = clientes["admin"].get(ruta)
    assert r.status_code == 200, r.text
    a = r.json()
    assert (a["animal_id"], a["arete"], a["total"]) == (animal["id"], "V-100", 5)
    # Más reciente primero: reactivar, anular, corregir, crear ordeño, crear animal.
    assert [(i["entidad"], i["accion"]) for i in a["items"]] == [
        ("ordeno", "reactivar"), ("ordeno", "anular"), ("ordeno", "corregir"), ("ordeno", "crear"), ("animal", "crear")]
    corregir = a["items"][2]
    assert (corregir["usuario"], corregir["motivo"], corregir["entidad_id"]) == ("admin@finca.co", "Error de báscula", o["id"])
    assert (corregir["antes"]["centilitros_producidos"], corregir["despues"]["centilitros_producidos"]) == (1250, 1400)
    assert a["items"][3]["usuario"] == "operario@finca.co"

    pag = clientes["admin"].get(ruta, params={"page": 2, "page_size": 2}).json()
    assert pag["total"] == 5 and [i["accion"] for i in pag["items"]] == ["corregir", "crear"]


def test_la_auditoria_del_animal_incluye_la_salida_y_no_mezcla_otros_animales(api, clientes, fuera):
    otro = crear_animal(clientes["admin"], "V-400")
    registrar(clientes["operario"], otro["id"])
    r = clientes["admin"].get(f"/api/v1/animales/{fuera['id']}/auditoria").json()
    assert sorted((i["entidad"], i["accion"]) for i in r["items"]) == sorted([
        ("animal", "crear"), ("ordeno", "crear"), ("animal", "cambiar_estado"), ("salida", "registrar_salida")])
    assert clientes["admin"].get(f"/api/v1/animales/{otro['id']}/auditoria").json()["total"] == 2


# ---------------------------------------------------------------- sin credenciales ni datos de sesión
def test_ninguna_respuesta_expone_credenciales_ni_datos_de_sesion(api, clientes, caso, fuera):
    # Se siembra una entrada de auditoría "contaminada" para comprobar la red de seguridad de lectura.
    with api.SessionLocal() as db:
        db.add(Auditoria(entidad="animal", entidad_id=caso[0]["id"], accion="nota", usuario="script",
                         despues=json.dumps({"arete": "V-100", "hash_clave": "SECRETO-CLAVE",
                                             "detalle": {"csrf_token": "SECRETO-CSRF", "ok": 1}, "lista": [{"token": "SECRETO-T"}]})))
        db.commit()
    secretos = [h for h in api.consultar(select(Usuario.hash_clave))] + [h for h in api.consultar(select(Sesion.hash_token))]
    assert secretos  # hay hashes reales contra los que comparar

    rutas = []
    for animal_id in (caso[0]["id"], fuera["id"]):
        base = f"/api/v1/animales/{animal_id}"
        rutas += ["/api/v1/animales", base, f"{base}/ficha", f"{base}/historial", f"{base}/auditoria"]
    for rol in ROLES:
        for ruta in rutas:
            r = clientes[rol].get(ruta)
            if rol != "admin" and ruta.endswith("/auditoria"):
                assert r.status_code == 403
                continue
            assert r.status_code == 200, (rol, ruta, r.text)
            assert not any(f in k.lower() for k in claves(r.json()) for f in FRAGMENTOS_SECRETOS), (rol, ruta)
            assert "SECRETO" not in r.text, (rol, ruta)
            assert not any(h in r.text for h in secretos), (rol, ruta)
            assert "set-cookie" not in {k.lower() for k in r.headers}


# ---------------------------------------------------------------- solo lectura
def test_las_consultas_no_escriben_nada(api, clientes, caso):
    animal, _ = caso

    def foto():
        return (api.contar(Auditoria), api.contar(Ordeno), api.contar(EstadoAnimal),
                api.filas(select(Animal.version)), api.filas(select(Ordeno.version, Ordeno.anulado)))

    antes = foto()
    for rol in ROLES:
        for sufijo in ("", "/ficha", "/historial", "/auditoria"):
            clientes[rol].get(f"/api/v1/animales/{animal['id']}{sufijo}")
        clientes[rol].get("/api/v1/animales", params={"q": "V-100"})
    assert foto() == antes


@pytest.mark.parametrize("metodo", ["POST", "PUT", "PATCH", "DELETE"])
def test_ficha_historial_y_auditoria_no_admiten_escritura(api, clientes, caso, metodo):
    animal, _ = caso
    for sufijo in ("ficha", "historial", "auditoria"):
        r = escribir(clientes["admin"], metodo, f"/api/v1/animales/{animal['id']}/{sufijo}", None)
        assert r.status_code == 405, (metodo, sufijo, r.status_code)
