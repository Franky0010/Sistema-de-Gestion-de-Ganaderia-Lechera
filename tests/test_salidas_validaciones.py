"""S2-PB-06-BE: registro de salidas en ESTADO_ANIMAL y sus validaciones (casos de rechazo).

Complementa a test_ordenos_salidas_servicios.py / _api.py / _integridad, que ya cubren el camino feliz,
el rollback por fallo de auditoría y los triggers. Aquí se prueba, una por una, cada regla de la tarea:

  1. la salida se guarda en ESTADO_ANIMAL con fecha_desde = fecha efectiva;
  2. tipo, fecha efectiva y motivo son obligatorios; observaciones es opcional;
  3. se rechaza al animal ya retirado y la salida retroactiva incompatible con ordeños vigentes;
  4. salida + estado + versión + auditoría van en UNA transacción: si algo falla, no queda nada.

Primera parte: servicios con la unidad de trabajo en memoria (sin BD). Segunda: HTTP real sobre SQLite.
"""
import datetime as dt
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.excepciones import ErrorApi
from app.models import TIPOS_SALIDA, Animal, Auditoria, EstadoAnimal, Ordeno, ProduccionDiaria, SalidaAnimal
from app.services import animales as servicio_animales
from app.services import correcciones, ordenos, salidas
from app.services import usuarios as servicio_usuarios
from app.services.animales import hoy

from .conftest import cliente_con_sesion, escribir
from .memoria import UnidadDeTrabajoMemoria

# ====================================================================== servicios (sin BD)
INGRESO = dt.date(2020, 1, 1)
DIA = dt.date(2020, 3, 1)
SALIDA = dict(tipo="venta", fecha=dt.date(2020, 6, 1), motivo="Vendida a Finca Los Pinos",
              observaciones="Pago contado", version=1)


def escenario():
    uow = UnidadDeTrabajoMemoria()
    admin = servicio_usuarios.crear_usuario(uow, None, nombre="Ana Admin", email="ana@finca.co",
                                            password="Clave-segura-1", rol="administrador")
    animal = servicio_animales.crear_animal(uow, admin, {
        "arete": "A-100", "nombre": "Estrella", "raza": "Holstein", "procedencia": "Finca La Esperanza",
        "fecha_ingreso": INGRESO, "fecha_nacimiento": dt.date(2018, 1, 1), "edad_estimada_meses": None,
        "estado_inicial": "en_produccion"})
    return uow, admin, animal


def ordeno(uow, actor, fecha=DIA):
    return ordenos.registrar_ordeno(uow, animal_id=1, fecha=fecha, turno="mañana", litros_producidos=Decimal("12.50"),
                                    litros_descartados=Decimal("0.50"), usuario=actor.email, actor=actor)


def conteos(uow):
    return {t: len(uow.confirmados(t)) for t in ("ordenos", "produccion", "auditoria", "estados", "salidas")}


def falla(*_a, **_k):
    raise RuntimeError("fallo simulado antes del commit")


def test_la_fecha_efectiva_es_la_fecha_desde_del_estado_y_del_detalle():
    uow, admin, animal = escenario()
    salida, estado, _ = salidas.registrar_salida(uow, admin, animal.id, **SALIDA)
    assert (estado.estado, estado.fecha_desde) == ("fuera_del_hato", SALIDA["fecha"])
    assert salida.fecha == estado.fecha_desde and salida.estado_id == estado.id
    assert uow.estados.vigente_en(1, SALIDA["fecha"]).estado == "fuera_del_hato"
    assert uow.estados.vigente_en(1, SALIDA["fecha"] - timedelta(days=1)).estado == "en_produccion"


@pytest.mark.parametrize("tipo", TIPOS_SALIDA)
def test_los_cinco_tipos_de_salida_son_validos(tipo):
    uow, admin, animal = escenario()
    salida, _, _ = salidas.registrar_salida(uow, admin, animal.id, **{**SALIDA, "tipo": tipo})
    assert salida.tipo == tipo


@pytest.mark.parametrize("observaciones", [None, "", "   "])
def test_las_observaciones_son_opcionales(observaciones):
    uow, admin, animal = escenario()
    salida, _, _ = salidas.registrar_salida(uow, admin, animal.id, **{**SALIDA, "observaciones": observaciones})
    assert salida.observaciones is None


def test_los_campos_invalidos_se_informan_todos_juntos_y_no_se_escribe_nada():
    uow, admin, animal = escenario()
    antes = conteos(uow)
    malo = {**SALIDA, "tipo": "regalo", "motivo": "  ", "fecha": dt.date(2999, 1, 1), "observaciones": "x" * 501}
    with pytest.raises(ErrorApi) as error:
        salidas.registrar_salida(uow, admin, animal.id, **malo)
    assert (error.value.status, error.value.code) == (422, "VALIDACION")
    assert set(error.value.fields) == {"tipo", "motivo", "fecha", "observaciones"}
    assert conteos(uow) == antes and animal.version == 1


def test_los_datos_mal_formados_se_corrigen_antes_que_un_conflicto_de_estado():
    uow, admin, animal = escenario()
    salidas.registrar_salida(uow, admin, animal.id, **SALIDA)
    antes = conteos(uow)
    with pytest.raises(ErrorApi) as error:  # el animal ya salió, pero además el tipo es inválido
        salidas.registrar_salida(uow, admin, animal.id, **{**SALIDA, "tipo": "regalo", "version": 2})
    assert (error.value.status, list(error.value.fields)) == (422, ["tipo"])
    assert conteos(uow) == antes


def test_un_animal_ya_retirado_se_rechaza_aunque_el_reintento_traiga_la_version_vieja():
    uow, admin, animal = escenario()
    salidas.registrar_salida(uow, admin, animal.id, **SALIDA)  # la versión del animal pasa de 1 a 2
    antes = conteos(uow)
    with pytest.raises(ErrorApi) as error:  # doble clic / reintento: mismo cuerpo, versión 1
        salidas.registrar_salida(uow, admin, animal.id, **SALIDA)
    assert (error.value.status, error.value.code) == (409, "ESTADO_INCOMPATIBLE")
    assert error.value.message == "El animal ya salió del hato."
    assert conteos(uow) == antes and animal.version == 2


def test_un_animal_retirado_por_cambio_de_estado_tampoco_admite_una_salida():
    uow, admin, animal = escenario()
    servicio_animales.cambiar_estado(uow, admin, animal.id, estado="fuera_del_hato", fecha_desde=dt.date(2020, 6, 1),
                                     motivo="Retiro registrado como cambio de estado", version=1)
    antes = conteos(uow)
    with pytest.raises(ErrorApi) as error:
        salidas.registrar_salida(uow, admin, animal.id, **{**SALIDA, "version": 2})
    assert error.value.code == "ESTADO_INCOMPATIBLE" and conteos(uow) == antes


def test_la_salida_debe_ser_el_ultimo_cambio_del_animal():
    uow, admin, animal = escenario()
    servicio_animales.cambiar_estado(uow, admin, animal.id, estado="seco", fecha_desde=DIA, motivo="Secado", version=1)
    antes = conteos(uow)
    with pytest.raises(ErrorApi) as error:  # retroactiva: hay un cambio posterior (seco, 2020-03-01)
        salidas.registrar_salida(uow, admin, animal.id, **{**SALIDA, "fecha": dt.date(2020, 2, 1), "version": 2})
    assert (error.value.status, error.value.code) == (409, "ESTADO_INCOMPATIBLE")
    assert "fecha" in error.value.fields and conteos(uow) == antes


def test_no_se_admite_otra_salida_el_mismo_dia_de_un_cambio_de_estado():
    uow, admin, animal = escenario()
    antes = conteos(uow)
    with pytest.raises(ErrorApi) as error:  # el estado inicial ya ocupa la fecha de ingreso
        salidas.registrar_salida(uow, admin, animal.id, **{**SALIDA, "fecha": INGRESO})
    assert (error.value.status, error.value.code) == (409, "CAMBIO_DIARIO_DUPLICADO")
    assert "fecha" in error.value.fields and conteos(uow) == antes


def test_un_ordeno_vigente_bloquea_la_salida_desde_el_mismo_dia_pero_no_desde_el_siguiente():
    uow, admin, animal = escenario()
    ordeno(uow, admin, fecha=DIA)
    antes = conteos(uow)
    with pytest.raises(ErrorApi) as error:  # frontera: el animal no puede estar fuera el día que se ordeñó
        salidas.registrar_salida(uow, admin, animal.id, **{**SALIDA, "fecha": DIA})
    assert (error.value.status, error.value.code) == (409, "ESTADO_INCOMPATIBLE") and conteos(uow) == antes
    salidas.registrar_salida(uow, admin, animal.id, **{**SALIDA, "fecha": DIA + timedelta(days=1)})
    assert conteos(uow)["salidas"] == 1


def test_un_ordeno_anulado_no_bloquea_la_salida_retroactiva():
    uow, admin, animal = escenario()
    o = ordeno(uow, admin, fecha=dt.date(2020, 7, 1))
    correcciones.anular_ordeno(uow, admin, o.id, motivo="Error de fecha", version=1)
    salidas.registrar_salida(uow, admin, animal.id, **{**SALIDA, "fecha": dt.date(2020, 6, 1)})
    assert conteos(uow)["salidas"] == 1


def test_si_falla_al_guardar_el_detalle_se_revierten_estado_version_y_auditoria_del_animal(monkeypatch):
    uow, admin, animal = escenario()
    antes = conteos(uow)
    monkeypatch.setattr(uow.salidas, "agregar", falla)
    with pytest.raises(RuntimeError):
        salidas.registrar_salida(uow, admin, animal.id, **SALIDA)
    assert conteos(uow) == antes and animal.version == 1
    assert uow.estados.vigente_en(1, dt.date(2020, 12, 1)).estado == "en_produccion"


# ====================================================================== HTTP sobre SQLite
HOY = hoy()
ING = HOY - timedelta(days=60)


def dia(n):
    return (HOY - timedelta(days=n)).isoformat()


def crear_animal(admin, arete="V-100"):
    r = escribir(admin, "POST", "/api/v1/animales", {
        "arete": arete, "nombre": "Luna", "raza": "Holstein", "procedencia": "Compra",
        "fecha_ingreso": ING.isoformat(), "fecha_nacimiento": "2022-03-15", "edad_estimada_meses": None,
        "estado_inicial": "en_produccion"})
    assert r.status_code == 201, r.text
    return r.json()


def cuerpo(**cambios):
    return {"tipo": "venta", "fecha": dia(2), "motivo": "Vendida a Finca Los Pinos", "observaciones": "Pago contado",
            "version": 1, **cambios}


def salida_de(cliente, animal_id, **cambios):
    return escribir(cliente, "POST", f"/api/v1/animales/{animal_id}/salida", cuerpo(**cambios))


def codigo(r):
    return r.status_code, r.json()["error"]["code"]


def totales(api):
    return {m.__tablename__: api.contar(m) for m in (Ordeno, ProduccionDiaria, Auditoria, EstadoAnimal, SalidaAnimal)}


@pytest.fixture
def mundo(api):
    admin, operario = cliente_con_sesion(api, "admin"), cliente_con_sesion(api, "operario")
    return admin, operario, crear_animal(admin)


def test_api_la_salida_se_guarda_en_estado_animal_con_fecha_desde_igual_a_la_fecha_efectiva(api, mundo):
    admin, _, animal = mundo
    r = salida_de(admin, animal["id"])
    assert r.status_code == 201, r.text
    assert api.filas(select(EstadoAnimal.estado, EstadoAnimal.fecha_desde, EstadoAnimal.motivo, EstadoAnimal.responsable_id)
                     .where(EstadoAnimal.estado == "fuera_del_hato")) == \
        [("fuera_del_hato", HOY - timedelta(days=2), "Vendida a Finca Los Pinos", 1)]
    estado_id = api.consultar(select(EstadoAnimal.id).where(EstadoAnimal.estado == "fuera_del_hato"))[0]
    assert api.filas(select(SalidaAnimal.estado_id, SalidaAnimal.fecha)) == [(estado_id, HOY - timedelta(days=2))]


@pytest.mark.parametrize("tipo", TIPOS_SALIDA)
def test_api_los_cinco_tipos_son_validos(api, mundo, tipo):
    admin, _, animal = mundo
    r = salida_de(admin, animal["id"], tipo=tipo)
    assert r.status_code == 201 and r.json()["salida"]["tipo"] == tipo


def test_api_las_observaciones_son_opcionales(api, mundo):
    admin, _, animal = mundo
    datos = cuerpo()
    del datos["observaciones"]
    r = escribir(admin, "POST", f"/api/v1/animales/{animal['id']}/salida", datos)
    assert r.status_code == 201 and r.json()["salida"]["observaciones"] is None


def test_api_tipo_fecha_motivo_y_version_son_obligatorios(api, mundo):
    admin, _, animal = mundo
    antes = totales(api)
    r = escribir(admin, "POST", f"/api/v1/animales/{animal['id']}/salida", {})
    assert codigo(r) == (422, "VALIDACION")
    assert {"tipo", "fecha", "motivo", "version"} <= set(r.json()["error"]["fields"])
    assert totales(api) == antes


def test_api_los_errores_de_varios_campos_llegan_juntos(api, mundo):
    admin, _, animal = mundo
    antes = totales(api)
    r = salida_de(admin, animal["id"], tipo="regalo", motivo=" ", fecha=(HOY + timedelta(days=1)).isoformat())
    assert codigo(r) == (422, "VALIDACION") and {"tipo", "motivo", "fecha"} <= set(r.json()["error"]["fields"])
    assert totales(api) == antes and api.filas(select(Animal.version)) == [(1,)]


def test_api_el_cliente_no_puede_enviar_campos_ajenos_como_el_responsable(api, mundo):
    admin, _, animal = mundo
    antes = totales(api)
    assert codigo(salida_de(admin, animal["id"], responsable_id=99)) == (422, "VALIDACION")
    assert totales(api) == antes


def test_api_sin_sesion_sin_csrf_o_sin_rol_de_administrador_no_se_registra_nada(api, mundo):
    admin, operario, animal = mundo
    ruta = f"/api/v1/animales/{animal['id']}/salida"
    propietario = cliente_con_sesion(api, "propietario")
    antes = totales(api)
    assert api.nuevo_cliente().post(ruta, json=cuerpo()).status_code == 401
    assert codigo(admin.post(ruta, json=cuerpo())) == (403, "CSRF_INVALIDO")
    assert codigo(salida_de(operario, animal["id"])) == (403, "SIN_PERMISO")
    assert codigo(salida_de(propietario, animal["id"])) == (403, "SIN_PERMISO")
    assert totales(api) == antes


def test_api_animal_inexistente_y_version_obsoleta(api, mundo):
    admin, _, animal = mundo
    antes = totales(api)
    assert codigo(salida_de(admin, 999)) == (404, "NO_ENCONTRADO")
    assert codigo(salida_de(admin, animal["id"], version=7)) == (409, "VERSION_OBSOLETA")
    assert totales(api) == antes and api.filas(select(Animal.version)) == [(1,)]


def test_api_un_animal_ya_retirado_se_rechaza_tambien_con_la_version_vieja(api, mundo):
    admin, _, animal = mundo
    assert salida_de(admin, animal["id"]).status_code == 201
    antes = totales(api)
    r = salida_de(admin, animal["id"], fecha=dia(1))  # reintento con la versión 1 (ya es la 2)
    assert codigo(r) == (409, "ESTADO_INCOMPATIBLE") and totales(api) == antes
    assert api.contar(SalidaAnimal) == 1


def test_api_un_animal_retirado_por_cambio_de_estado_tampoco_admite_salida(api, mundo):
    admin, _, animal = mundo
    r = escribir(admin, "POST", f"/api/v1/animales/{animal['id']}/estados",
                 {"estado": "fuera_del_hato", "fecha_desde": dia(5), "motivo": "Retiro", "version": 1})
    assert r.status_code == 201, r.text
    antes = totales(api)
    assert codigo(salida_de(admin, animal["id"], fecha=dia(2), version=2)) == (409, "ESTADO_INCOMPATIBLE")
    assert totales(api) == antes


def test_api_la_salida_retroactiva_respeta_la_frontera_de_los_ordenos_vigentes(api, mundo):
    admin, operario, animal = mundo
    r = escribir(operario, "POST", "/api/v1/ordenos", {"animal_id": animal["id"], "fecha": dia(5), "turno": "mañana",
                                                       "litros_producidos": "12.50", "litros_descartados": "0.50"})
    assert r.status_code == 201, r.text
    antes = totales(api)
    for fecha in (dia(5), dia(10)):  # el mismo día del ordeño y cualquier fecha anterior lo contradicen
        r = salida_de(admin, animal["id"], fecha=fecha)
        assert codigo(r) == (409, "ESTADO_INCOMPATIBLE"), fecha
        assert "fecha" in r.json()["error"]["fields"]
    assert totales(api) == antes and api.filas(select(Animal.version)) == [(1,)]
    assert salida_de(admin, animal["id"], fecha=dia(4)).status_code == 201  # el día siguiente ya no lo contradice


def test_api_la_salida_debe_ser_el_ultimo_cambio_y_no_repite_dia(api, mundo):
    admin, _, animal = mundo
    r = escribir(admin, "POST", f"/api/v1/animales/{animal['id']}/estados",
                 {"estado": "seco", "fecha_desde": dia(5), "motivo": "Secado", "version": 1})
    assert r.status_code == 201, r.text
    antes = totales(api)
    assert codigo(salida_de(admin, animal["id"], fecha=dia(10), version=2)) == (409, "ESTADO_INCOMPATIBLE")
    assert codigo(salida_de(admin, animal["id"], fecha=dia(5), version=2)) == (409, "CAMBIO_DIARIO_DUPLICADO")
    assert totales(api) == antes


def test_api_si_falla_el_guardado_del_detalle_no_queda_nada_ni_sube_la_version(api, mundo, monkeypatch):
    from app.repositories.salidas import RepositorioSalidasSQL

    admin, _, animal = mundo
    antes = totales(api)
    monkeypatch.setattr(RepositorioSalidasSQL, "agregar", falla)
    with pytest.raises(RuntimeError):
        salida_de(admin, animal["id"])
    assert totales(api) == antes and api.filas(select(Animal.version)) == [(1,)]
    assert admin.get(f"/api/v1/animales/{animal['id']}").json()["estado_actual"] == "en_produccion"
