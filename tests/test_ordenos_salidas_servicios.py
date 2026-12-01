"""S2-HT-02-ORDENOS: integridad y auditoría de ordeños, correcciones, anulaciones y salidas.

Reglas de negocio probadas SIN base de datos, con la unidad de trabajo en memoria
(tests/memoria.py). Cubren tres tareas de la historia:
  - validaciones de fechas y cantidades,
  - transacción única (ordeño/salida + recálculo + auditoría) y su rollback,
  - registro de entidad, acción, usuario, valores anteriores y nuevos y motivo.
Las restricciones reales de SQLite están en test_integridad_ordenos_salidas.py y el recorrido
HTTP completo en test_ordenos_salidas_api.py.
"""
import datetime as dt
import json
from decimal import Decimal

import pytest

from app.core.excepciones import ErrorApi
from app.services import animales as servicio_animales
from app.services import auditoria, correcciones, ordenos, produccion, salidas
from app.services import usuarios as servicio_usuarios

from .memoria import UnidadDeTrabajoMemoria

INGRESO = dt.date(2020, 1, 1)
DIA = dt.date(2020, 3, 1)


# ------------------------------------------------------------------ ayudas
def escenario():
    uow = UnidadDeTrabajoMemoria()
    admin = servicio_usuarios.crear_usuario(uow, None, nombre="Ana Admin", email="ana@finca.co",
                                            password="Clave-segura-1", rol="administrador")
    animal = servicio_animales.crear_animal(uow, admin, {
        "arete": "A-100", "nombre": "Estrella", "raza": "Holstein", "procedencia": "Finca La Esperanza",
        "fecha_ingreso": INGRESO, "fecha_nacimiento": dt.date(2018, 1, 1), "edad_estimada_meses": None,
        "estado_inicial": "en_produccion"})
    return uow, admin, animal


def ordeno(uow, actor, fecha=DIA, turno="mañana", prod="12.50", desc="0.50"):
    return ordenos.registrar_ordeno(uow, animal_id=1, fecha=fecha, turno=turno, litros_producidos=Decimal(prod),
                                    litros_descartados=Decimal(desc), usuario=actor.email, actor=actor)


def conteos(uow):
    return {t: len(uow.confirmados(t)) for t in ("ordenos", "produccion", "auditoria", "estados", "salidas")}


def ultima(uow):
    return uow.confirmados("auditoria")[-1]


def falla(*_a, **_k):
    raise RuntimeError("fallo simulado antes del commit")


# ------------------------------------------------------------------ alta de ordeño
def test_el_ordeno_guarda_total_del_dia_y_auditoria_con_entidad_accion_usuario_y_valores():
    uow, admin, _ = escenario()
    o = ordeno(uow, admin)
    assert (o.creado_por, o.creado_por_id, o.version, o.anulado) == ("ana@finca.co", admin.id, 1, False)
    total = uow.produccion.del_dia(1, DIA)
    assert (total.centilitros_producidos, total.centilitros_descartados, total.ordenos_vigentes) == (1250, 50, 1)
    fila = ultima(uow)
    assert (fila.entidad, fila.entidad_id, fila.accion, fila.usuario, fila.usuario_id) == \
        ("ordeno", o.id, "crear", "ana@finca.co", admin.id)
    assert fila.antes is None and fila.motivo is None
    assert json.loads(fila.despues) == {
        "animal_id": 1, "fecha": "2020-03-01", "turno": "mañana", "centilitros_producidos": 1250,
        "centilitros_descartados": 50, "observaciones": None, "anulado": False, "version": 1}


def test_los_dos_turnos_del_dia_se_suman_en_el_total():
    uow, admin, _ = escenario()
    ordeno(uow, admin, turno="mañana", prod="10", desc="1")
    ordeno(uow, admin, turno="tarde", prod="8.25", desc="0")
    total = uow.produccion.del_dia(1, DIA)
    assert (total.centilitros_producidos, total.centilitros_descartados, total.ordenos_vigentes) == (1825, 100, 2)
    assert len(uow.confirmados("produccion")) == 1  # una fila por animal y día


def test_ruta_antigua_del_poc_sigue_funcionando_con_usuario_en_texto():
    uow, _, _ = escenario()
    o = ordenos.registrar_ordeno(uow, animal_id=1, fecha=DIA, turno="tarde", litros_producidos=Decimal("5"),
                                 litros_descartados=Decimal("0"), usuario="operario01")
    assert (o.creado_por, o.creado_por_id) == ("operario01", None)
    fila = ultima(uow)
    assert (fila.usuario, fila.usuario_id) == ("operario01", None)


@pytest.mark.parametrize("fecha, texto", [
    (dt.date(2999, 1, 1), "futura"),            # futura
    (dt.date(2019, 12, 31), "ingreso"),         # anterior al ingreso del animal
])
def test_fechas_incoherentes_se_rechazan_sin_escribir_nada(fecha, texto):
    uow, admin, _ = escenario()
    antes = conteos(uow)
    with pytest.raises(ordenos.ErrorDeValidacion) as error:
        ordeno(uow, admin, fecha=fecha)
    assert error.value.campo == "fecha" and texto in str(error.value)  # la regla esperada, no otra
    assert conteos(uow) == antes


@pytest.mark.parametrize("prod, desc, campo", [
    ("-1", "0", "litros_producidos"), ("10", "-0.5", "litros_descartados"),
    ("10", "10.01", "litros_descartados"), ("12.505", "0", "litros_producidos"),
])
def test_cantidades_invalidas_se_rechazan_sin_escribir_nada(prod, desc, campo):
    uow, admin, _ = escenario()
    antes = conteos(uow)
    with pytest.raises(ordenos.ErrorDeValidacion) as error:
        ordeno(uow, admin, prod=prod, desc=desc)
    assert error.value.campo == campo
    assert conteos(uow) == antes


def test_un_animal_seco_o_fuera_del_hato_no_se_ordena_en_esas_fechas():
    uow, admin, animal = escenario()
    servicio_animales.cambiar_estado(uow, admin, animal.id, estado="seco", fecha_desde=dt.date(2020, 6, 1),
                                     motivo="Fin de lactancia", version=1)
    antes = conteos(uow)
    with pytest.raises(ordenos.AnimalNoProductivo):
        ordeno(uow, admin, fecha=dt.date(2020, 7, 1))
    assert conteos(uow) == antes
    ordeno(uow, admin, fecha=dt.date(2020, 5, 1))  # antes del cambio estaba en producción


def test_un_ordeno_no_puede_registrarse_despues_de_la_salida_del_hato():
    uow, admin, animal = escenario()
    salidas.registrar_salida(uow, admin, animal.id, tipo="venta", fecha=dt.date(2020, 6, 1), motivo="Vendida",
                             observaciones=None, version=1)
    with pytest.raises(ordenos.AnimalNoProductivo):
        ordeno(uow, admin, fecha=dt.date(2020, 6, 10))


def test_si_falla_el_recalculo_se_revierte_el_ordeno_y_no_queda_auditoria(monkeypatch):
    uow, admin, _ = escenario()
    antes = conteos(uow)
    monkeypatch.setattr(produccion, "recalcular_dia", falla)
    with pytest.raises(RuntimeError):
        ordeno(uow, admin)
    assert conteos(uow) == antes


def test_si_falla_la_auditoria_se_revierte_el_ordeno_y_su_total(monkeypatch):
    uow, admin, _ = escenario()
    antes = conteos(uow)
    monkeypatch.setattr(auditoria, "registrar", falla)  # el total ya se había recalculado
    with pytest.raises(RuntimeError):
        ordeno(uow, admin)
    assert conteos(uow) == antes


# ------------------------------------------------------------------ corregir
def test_corregir_audita_antes_despues_motivo_y_usuario_y_recalcula():
    uow, admin, _ = escenario()
    o = ordeno(uow, admin)
    creado_en = o.creado_en
    corregido = correcciones.corregir_ordeno(uow, admin, o.id, litros_producidos=Decimal("14"),
                                             litros_descartados=Decimal("1"), motivo="Error de báscula", version=1)
    assert (corregido.centilitros_producidos, corregido.centilitros_descartados, corregido.version) == (1400, 100, 2)
    assert (corregido.creado_por, corregido.creado_por_id, corregido.creado_en) == ("ana@finca.co", admin.id, creado_en)
    assert uow.produccion.del_dia(1, DIA).centilitros_producidos == 1400
    fila = ultima(uow)
    assert (fila.entidad, fila.accion, fila.usuario, fila.motivo) == ("ordeno", "corregir", "ana@finca.co", "Error de báscula")
    antes, despues = json.loads(fila.antes), json.loads(fila.despues)
    assert (antes["centilitros_producidos"], antes["version"]) == (1250, 1)
    assert (despues["centilitros_producidos"], despues["centilitros_descartados"], despues["version"]) == (1400, 100, 2)


def test_corregir_sin_motivo_responde_422_y_no_cambia_nada():
    uow, admin, _ = escenario()
    o = ordeno(uow, admin)
    antes = conteos(uow)
    for motivo in (None, "", "   "):
        with pytest.raises(ErrorApi) as error:
            correcciones.corregir_ordeno(uow, admin, o.id, litros_producidos=Decimal("14"),
                                         litros_descartados=Decimal("0"), motivo=motivo, version=1)
        assert (error.value.status, list(error.value.fields)) == (422, ["motivo"])
    assert conteos(uow) == antes and (o.centilitros_producidos, o.version) == (1250, 1)


def test_corregir_con_cantidades_invalidas_indica_el_campo():
    uow, admin, _ = escenario()
    o = ordeno(uow, admin)
    with pytest.raises(ErrorApi) as error:
        correcciones.corregir_ordeno(uow, admin, o.id, litros_producidos=Decimal("5"),
                                     litros_descartados=Decimal("6"), motivo="x", version=1)
    assert (error.value.status, list(error.value.fields)) == (422, ["litros_descartados"])
    assert o.centilitros_producidos == 1250


def test_corregir_con_version_vieja_responde_409_y_no_cambia_nada():
    uow, admin, _ = escenario()
    o = ordeno(uow, admin)
    antes = conteos(uow)
    with pytest.raises(ErrorApi) as error:
        correcciones.corregir_ordeno(uow, admin, o.id, litros_producidos=Decimal("14"),
                                     litros_descartados=Decimal("0"), motivo="x", version=7)
    assert error.value.code == "VERSION_OBSOLETA"
    assert conteos(uow) == antes and o.version == 1


def test_corregir_sin_cambios_no_escribe_ni_audita():
    uow, admin, _ = escenario()
    o = ordeno(uow, admin)
    antes = conteos(uow)
    correcciones.corregir_ordeno(uow, admin, o.id, litros_producidos=Decimal("12.50"),
                                 litros_descartados=Decimal("0.50"), motivo="Revisión", version=1)
    assert conteos(uow) == antes and o.version == 1


def test_corregir_conserva_las_observaciones_si_no_se_envian():
    uow, admin, _ = escenario()
    o = ordenos.registrar_ordeno(uow, animal_id=1, fecha=DIA, turno="mañana", litros_producidos=Decimal("10"),
                                 litros_descartados=Decimal("0"), usuario=admin.email, actor=admin,
                                 observaciones="Vaca inquieta")
    correcciones.corregir_ordeno(uow, admin, o.id, litros_producidos=Decimal("11"), litros_descartados=Decimal("0"),
                                 motivo="x", version=1)
    assert o.observaciones == "Vaca inquieta"
    correcciones.corregir_ordeno(uow, admin, o.id, litros_producidos=Decimal("11"), litros_descartados=Decimal("0"),
                                 observaciones=None, motivo="Se quita la nota", version=2)
    assert o.observaciones is None


def test_ordeno_inexistente_responde_404():
    uow, admin, _ = escenario()
    with pytest.raises(ErrorApi) as error:
        correcciones.anular_ordeno(uow, admin, 99, motivo="x", version=1)
    assert (error.value.status, error.value.code) == (404, "NO_ENCONTRADO")


def test_si_falla_la_auditoria_la_correccion_se_revierte_completa(monkeypatch):
    uow, admin, _ = escenario()
    o = ordeno(uow, admin)
    antes = conteos(uow)
    monkeypatch.setattr(auditoria, "registrar", falla)
    with pytest.raises(RuntimeError):
        correcciones.corregir_ordeno(uow, admin, o.id, litros_producidos=Decimal("14"),
                                     litros_descartados=Decimal("0"), motivo="x", version=1)
    assert (o.centilitros_producidos, o.centilitros_descartados, o.version) == (1250, 50, 1)
    assert uow.produccion.del_dia(1, DIA).centilitros_producidos == 1250  # el total tampoco cambió
    assert conteos(uow) == antes


def test_si_falla_el_recalculo_la_correccion_se_revierte_completa(monkeypatch):
    uow, admin, _ = escenario()
    o = ordeno(uow, admin)
    antes = conteos(uow)
    monkeypatch.setattr(produccion, "recalcular_dia", falla)
    with pytest.raises(RuntimeError):
        correcciones.corregir_ordeno(uow, admin, o.id, litros_producidos=Decimal("14"),
                                     litros_descartados=Decimal("0"), motivo="x", version=1)
    assert (o.centilitros_producidos, o.version) == (1250, 1) and conteos(uow) == antes


# ------------------------------------------------------------------ anular y reactivar
def test_anular_excluye_el_ordeno_del_total_y_audita_el_motivo():
    uow, admin, _ = escenario()
    manana, tarde = ordeno(uow, admin, turno="mañana", prod="10", desc="0"), ordeno(uow, admin, turno="tarde", prod="6", desc="1")
    correcciones.anular_ordeno(uow, admin, tarde.id, motivo="Registrado en la vaca equivocada", version=1)
    assert tarde.anulado is True and tarde.version == 2
    total = uow.produccion.del_dia(1, DIA)
    assert (total.centilitros_producidos, total.centilitros_descartados, total.ordenos_vigentes) == (1000, 0, 1)
    fila = ultima(uow)
    assert (fila.entidad, fila.entidad_id, fila.accion, fila.motivo) == ("ordeno", tarde.id, "anular", "Registrado en la vaca equivocada")
    assert (json.loads(fila.antes)["anulado"], json.loads(fila.despues)["anulado"]) == (False, True)
    assert manana.anulado is False


def test_si_todos_los_ordenos_del_dia_se_anulan_el_total_desaparece_y_no_es_cero():
    uow, admin, _ = escenario()
    o = ordeno(uow, admin)
    correcciones.anular_ordeno(uow, admin, o.id, motivo="Duplicado", version=1)
    assert uow.produccion.del_dia(1, DIA) is None and conteos(uow)["produccion"] == 0
    assert conteos(uow)["ordenos"] == 1  # el ordeño se conserva: anular no borra


def test_reactivar_devuelve_el_ordeno_al_total_y_audita():
    uow, admin, _ = escenario()
    o = ordeno(uow, admin)
    correcciones.anular_ordeno(uow, admin, o.id, motivo="Duplicado", version=1)
    correcciones.reactivar_ordeno(uow, admin, o.id, motivo="No era duplicado", version=2)
    assert (o.anulado, o.version) == (False, 3)
    assert uow.produccion.del_dia(1, DIA).centilitros_producidos == 1250
    assert (ultima(uow).accion, ultima(uow).motivo) == ("reactivar", "No era duplicado")


def test_anular_o_reactivar_sin_motivo_responde_422():
    uow, admin, _ = escenario()
    o = ordeno(uow, admin)
    antes = conteos(uow)
    with pytest.raises(ErrorApi) as error:
        correcciones.anular_ordeno(uow, admin, o.id, motivo=" ", version=1)
    assert error.value.status == 422
    with pytest.raises(ErrorApi) as error:
        correcciones.reactivar_ordeno(uow, admin, o.id, motivo=None, version=1)
    assert error.value.status == 422 and conteos(uow) == antes and o.anulado is False


def test_estados_incompatibles_de_anulacion_y_reactivacion():
    uow, admin, _ = escenario()
    o = ordeno(uow, admin)
    with pytest.raises(ErrorApi) as error:
        correcciones.reactivar_ordeno(uow, admin, o.id, motivo="x", version=1)
    assert error.value.code == "ORDENO_NO_ANULADO"
    correcciones.anular_ordeno(uow, admin, o.id, motivo="x", version=1)
    with pytest.raises(ErrorApi) as error:
        correcciones.anular_ordeno(uow, admin, o.id, motivo="x", version=2)
    assert error.value.code == "ORDENO_YA_ANULADO"
    with pytest.raises(ErrorApi) as error:  # un ordeño anulado no se corrige
        correcciones.corregir_ordeno(uow, admin, o.id, litros_producidos=Decimal("1"), litros_descartados=Decimal("0"),
                                     motivo="x", version=2)
    assert error.value.code == "ORDENO_ANULADO"


def test_no_se_reactiva_un_ordeno_si_el_animal_ya_no_estaba_en_produccion_ese_dia():
    uow, admin, animal = escenario()
    o = ordeno(uow, admin, fecha=dt.date(2020, 7, 1))
    correcciones.anular_ordeno(uow, admin, o.id, motivo="Error", version=1)  # anular libera el cambio de estado
    servicio_animales.cambiar_estado(uow, admin, animal.id, estado="seco", fecha_desde=dt.date(2020, 6, 1),
                                     motivo="Fin de lactancia", version=1)
    antes = conteos(uow)
    with pytest.raises(ErrorApi) as error:
        correcciones.reactivar_ordeno(uow, admin, o.id, motivo="Revisión", version=2)
    assert error.value.code == "ESTADO_INCOMPATIBLE" and o.anulado is True and conteos(uow) == antes


def test_si_falla_la_auditoria_la_anulacion_se_revierte_incluido_el_total(monkeypatch):
    uow, admin, _ = escenario()
    o = ordeno(uow, admin)
    antes = conteos(uow)
    monkeypatch.setattr(auditoria, "registrar", falla)
    with pytest.raises(RuntimeError):
        correcciones.anular_ordeno(uow, admin, o.id, motivo="x", version=1)
    assert (o.anulado, o.version) == (False, 1)
    assert uow.produccion.del_dia(1, DIA).centilitros_producidos == 1250  # la fila borrada se conserva
    assert conteos(uow) == antes


# ------------------------------------------------------------------ salidas
SALIDA = dict(tipo="venta", fecha=dt.date(2020, 6, 1), motivo="Vendida a Finca Los Pinos", observaciones="  Pago contado ", version=1)


def test_la_salida_guarda_estado_detalle_version_y_dos_auditorias_en_una_transaccion():
    uow, admin, animal = escenario()
    salida, estado, animal = salidas.registrar_salida(uow, admin, animal.id, **SALIDA)
    assert (estado.estado, estado.fecha_desde, estado.responsable_id) == ("fuera_del_hato", dt.date(2020, 6, 1), admin.id)
    assert (salida.tipo, salida.fecha, salida.estado_id, salida.animal_id, salida.responsable_id, salida.observaciones) == \
        ("venta", dt.date(2020, 6, 1), estado.id, 1, admin.id, "Pago contado")
    assert animal.version == 2
    assert servicio_animales.animal_publico(uow.estados, animal)["estado_actual"] == "fuera_del_hato"
    del_animal, de_salida = uow.confirmados("auditoria")[-2:]
    assert (del_animal.entidad, del_animal.accion, del_animal.usuario, del_animal.motivo) == \
        ("animal", "cambiar_estado", "ana@finca.co", "Vendida a Finca Los Pinos")
    assert json.loads(del_animal.antes)["estado"] == "en_produccion"
    assert (de_salida.entidad, de_salida.entidad_id, de_salida.accion, de_salida.usuario, de_salida.motivo) == \
        ("salida", salida.id, "registrar_salida", "ana@finca.co", "Vendida a Finca Los Pinos")
    assert de_salida.antes is None and json.loads(de_salida.despues)["tipo"] == "venta"


@pytest.mark.parametrize("cambios, campo", [
    ({"tipo": "regalo"}, "tipo"),
    ({"motivo": "  "}, "motivo"),
    ({"fecha": dt.date(2999, 1, 1)}, "fecha"),
    ({"fecha": dt.date(2019, 12, 31)}, "fecha"),
    ({"observaciones": "x" * 501}, "observaciones"),
])
def test_salidas_invalidas_responden_422_y_no_escriben_nada(cambios, campo):
    uow, admin, animal = escenario()
    antes = conteos(uow)
    with pytest.raises(ErrorApi) as error:
        salidas.registrar_salida(uow, admin, animal.id, **{**SALIDA, **cambios})
    assert (error.value.status, campo in error.value.fields) == (422, True)
    assert conteos(uow) == antes and animal.version == 1


def test_salida_retroactiva_con_ordenos_vigentes_se_rechaza_hasta_resolverlos():
    uow, admin, animal = escenario()
    o = ordeno(uow, admin, fecha=dt.date(2020, 7, 1))
    antes = conteos(uow)
    with pytest.raises(ErrorApi) as error:
        salidas.registrar_salida(uow, admin, animal.id, **{**SALIDA, "fecha": dt.date(2020, 6, 1)})
    assert error.value.code == "ESTADO_INCOMPATIBLE" and conteos(uow) == antes
    correcciones.anular_ordeno(uow, admin, o.id, motivo="Error de fecha", version=1)
    salidas.registrar_salida(uow, admin, animal.id, **{**SALIDA, "fecha": dt.date(2020, 6, 1)})
    assert conteos(uow)["salidas"] == 1


def test_un_animal_solo_sale_una_vez_y_con_la_version_vigente():
    uow, admin, animal = escenario()
    with pytest.raises(ErrorApi) as error:
        salidas.registrar_salida(uow, admin, animal.id, **{**SALIDA, "version": 9})
    assert error.value.code == "VERSION_OBSOLETA"
    salidas.registrar_salida(uow, admin, animal.id, **SALIDA)
    with pytest.raises(ErrorApi) as error:
        salidas.registrar_salida(uow, admin, animal.id, **{**SALIDA, "fecha": dt.date(2020, 7, 1), "version": 2})
    assert (error.value.status, error.value.code) == (409, "ESTADO_INCOMPATIBLE")
    assert conteos(uow)["salidas"] == 1


def test_animal_inexistente_en_salida_responde_404():
    uow, admin, _ = escenario()
    with pytest.raises(ErrorApi) as error:
        salidas.registrar_salida(uow, admin, 99, **SALIDA)
    assert error.value.status == 404


def test_si_falla_la_auditoria_de_la_salida_se_revierte_todo_incluidos_estado_y_version(monkeypatch):
    uow, admin, animal = escenario()
    antes = conteos(uow)
    original = auditoria.registrar

    def falla_solo_en_la_salida(repo, **kwargs):  # la del animal ya se escribió: debe deshacerse también
        if kwargs["entidad"] == "salida":
            raise RuntimeError("fallo simulado antes del commit")
        return original(repo, **kwargs)

    monkeypatch.setattr(auditoria, "registrar", falla_solo_en_la_salida)
    with pytest.raises(RuntimeError):
        salidas.registrar_salida(uow, admin, animal.id, **SALIDA)
    assert conteos(uow) == antes and animal.version == 1
    assert uow.estados.vigente_en(1, dt.date(2020, 12, 1)).estado == "en_produccion"
    assert uow.salidas.de_animal(1) is None


def test_la_auditoria_de_ordenos_y_salidas_rechaza_secretos_y_exige_motivo():
    uow, admin, _ = escenario()
    with pytest.raises(ValueError):
        auditoria.registrar(uow.auditoria, entidad="salida", entidad_id=1, accion="registrar_salida", actor=admin,
                            despues={"token": "x"}, motivo="x")
    with pytest.raises(ValueError):
        auditoria.registrar(uow.auditoria, entidad="salida", entidad_id=1, accion="registrar_salida", actor=admin,
                            despues={"tipo": "venta"}, motivo=" ")
