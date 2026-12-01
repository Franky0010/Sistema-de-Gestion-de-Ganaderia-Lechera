"""S2-HT-02-ORDENOS: restricciones, claves foráneas y triggers REALES de SQLite para ordeños,
totales diarios y salidas, y migración de la tabla `ordeno` de una base creada en el PoC."""
import sqlite3

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.db import migraciones, triggers
from app.db.database import crear_engine
from app.models import Animal, Base, Usuario

ORDENO = ("INSERT INTO ordeno (animal_id, fecha, turno, centilitros_producidos, centilitros_descartados, anulado, "
          "version, creado_por, creado_por_id, creado_en) VALUES ({animal}, '{fecha}', '{turno}', {prod}, {desc}, 0, "
          "{version}, '{autor}', {usuario}, '2026-02-01')")
SALIDA = ("INSERT INTO salida_animal (animal_id, estado_id, tipo, fecha, motivo, responsable_id, creado_en) "
          "VALUES ({animal}, {estado}, '{tipo}', '{fecha}', '{motivo}', {usuario}, '2026-06-01')")


def ordeno(animal=1, fecha="2026-02-01", turno="mañana", prod=1000, desc=0, version=1, autor="ana", usuario=1):
    return ORDENO.format(animal=animal, fecha=fecha, turno=turno, prod=prod, desc=desc, version=version,
                         autor=autor, usuario=usuario)


def salida(animal=1, estado=2, tipo="venta", fecha="2026-06-01", motivo="Vendida", usuario=1):
    return SALIDA.format(animal=animal, estado=estado, tipo=tipo, fecha=fecha, motivo=motivo, usuario=usuario)


@pytest.fixture
def bd(tmp_path):
    engine = crear_engine(f"sqlite:///{tmp_path / 'ht02.db'}")
    Base.metadata.create_all(engine)
    for proteger in (triggers.proteger_auditoria, triggers.proteger_historial,
                     triggers.proteger_ordenos, triggers.proteger_salidas):
        proteger(engine)
    with engine.begin() as con:
        con.execute(text("INSERT INTO usuario (id, nombre, email, hash_clave, rol, activo, creado_en, actualizado_en) "
                         "VALUES (1, 'Ana', 'ana@finca.co', 'x', 'administrador', 1, '2026-01-01', '2026-01-01')"))
        con.execute(text("INSERT INTO animal (id, arete, fecha_ingreso, version) VALUES (1, 'A1', '2026-01-10', 1)"))
        con.execute(text("INSERT INTO estado_animal (id, animal_id, estado, fecha_desde, motivo, responsable_id, creado_en) "
                         "VALUES (1, 1, 'en_produccion', '2026-01-10', 'alta', 1, '2026-01-10'), "
                         "(2, 1, 'fuera_del_hato', '2026-06-01', 'venta', 1, '2026-06-01')"))
    yield engine
    engine.dispose()


def debe_fallar(engine, sql, excepcion=IntegrityError):
    with pytest.raises(excepcion):
        with engine.begin() as con:
            con.execute(text(sql))


def ejecutar(engine, sql):
    with engine.begin() as con:
        con.execute(text(sql))


# ---------------------------------------------------------------- ordeños: FK, CHECK, UNIQUE
def test_ordeno_valido_y_animal_del_poc_sin_usuario_ni_ingreso(bd):
    ejecutar(bd, ordeno())
    ejecutar(bd, "INSERT INTO animal (id, arete, version) VALUES (2, 'POC1', 1)")
    ejecutar(bd, ordeno(animal=2, fecha="2020-01-01", usuario="NULL", autor="operario01"))  # compatibilidad PoC


@pytest.mark.parametrize("sql", [
    ordeno(animal=99),                      # FK animal
    ordeno(usuario=99),                     # FK usuario (nueva)
    ordeno(prod=-1),                        # producción negativa
    ordeno(prod=100, desc=200),             # descarte > producción
    ordeno(version=0),                      # versión no positiva
    ordeno(autor="   "),                    # autoría vacía
    ordeno(turno="noche"),                  # turno inválido
])
def test_la_base_rechaza_ordenos_incoherentes(bd, sql):
    debe_fallar(bd, sql)


def test_la_base_rechaza_ordeno_duplicado_aunque_este_anulado(bd):
    ejecutar(bd, ordeno())
    ejecutar(bd, "UPDATE ordeno SET anulado = 1")
    debe_fallar(bd, ordeno())


def test_un_ordeno_no_puede_ser_anterior_al_ingreso_del_animal(bd):
    debe_fallar(bd, ordeno(fecha="2026-01-09"), DBAPIError)
    ejecutar(bd, ordeno(fecha="2026-01-10"))  # el día del ingreso sí


# ---------------------------------------------------------------- ordeños: inmutabilidad
def test_corregir_y_anular_solo_tocan_campos_permitidos(bd):
    ejecutar(bd, ordeno())
    ejecutar(bd, "UPDATE ordeno SET centilitros_producidos = 1100, observaciones = 'x', anulado = 1, version = 2")


@pytest.mark.parametrize("cambio", ["fecha = '2026-02-09'", "turno = 'tarde'", "animal_id = 2", "creado_por = 'otro'",
                                    "creado_por_id = NULL", "creado_en = '2030-01-01'"])
def test_identidad_y_autoria_del_ordeno_no_cambian(bd, cambio):
    ejecutar(bd, "INSERT INTO animal (id, arete, version) VALUES (2, 'A2', 1)")
    ejecutar(bd, ordeno())
    debe_fallar(bd, f"UPDATE ordeno SET {cambio}", DBAPIError)


def test_un_ordeno_no_se_borra(bd):
    ejecutar(bd, ordeno())
    debe_fallar(bd, "DELETE FROM ordeno", DBAPIError)


# ---------------------------------------------------------------- total diario
def test_total_diario_exige_unicidad_cantidades_coherentes_y_claves(bd):
    base = ("INSERT INTO produccion_diaria (animal_id, fecha, centilitros_producidos, centilitros_descartados, "
            "ordenos_vigentes, actualizado_en) VALUES ({a}, '2026-02-01', {p}, {d}, {n}, '2026-02-01')")
    ejecutar(bd, base.format(a=1, p=1000, d=0, n=1))
    for sql in (base.format(a=1, p=1, d=0, n=1),      # un total por animal y día
                base.format(a=99, p=1, d=0, n=1),     # FK
                base.replace("2026-02-01', {p}", "2026-02-02', {p}").format(a=1, p=5, d=9, n=1),   # descarte > producción
                base.replace("2026-02-01', {p}", "2026-02-03', {p}").format(a=1, p=5, d=0, n=0)):  # sin ordeños no hay fila
        debe_fallar(bd, sql)


# ---------------------------------------------------------------- salidas
def test_salida_coherente_con_el_historial_de_estados(bd):
    ejecutar(bd, salida())


@pytest.mark.parametrize("sql", [
    salida(animal=99),                  # FK animal
    salida(estado=99),                  # FK estado
    salida(usuario=99),                 # FK responsable
    salida(tipo="regalo"),              # tipo inválido
    salida(motivo="  "),                # motivo vacío
])
def test_la_base_rechaza_salidas_incoherentes(bd, sql):
    debe_fallar(bd, sql)


@pytest.mark.parametrize("sql", [
    salida(estado=1),                   # apunta a un estado que no es fuera_del_hato
    salida(fecha="2026-06-02"),         # fecha distinta a la fecha efectiva del estado
])
def test_la_salida_debe_coincidir_con_el_estado_fuera_del_hato(bd, sql):
    debe_fallar(bd, sql, DBAPIError)


def test_un_animal_sale_una_sola_vez_y_la_salida_no_se_edita_ni_se_borra(bd):
    ejecutar(bd, salida())
    debe_fallar(bd, salida(tipo="muerte"))
    debe_fallar(bd, "UPDATE salida_animal SET tipo = 'muerte'", DBAPIError)
    debe_fallar(bd, "DELETE FROM salida_animal", DBAPIError)


def test_los_triggers_nuevos_son_idempotentes(bd):
    triggers.proteger_ordenos(bd)
    triggers.proteger_salidas(bd)
    with bd.connect() as con:
        nombres = {f[0] for f in con.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='trigger'")}
    assert {"ordeno_sin_delete", "ordeno_identidad_inmutable", "ordeno_fecha_desde_ingreso",
            "salida_animal_sin_update", "salida_animal_sin_delete", "salida_animal_coherente"} <= nombres


# ---------------------------------------------------------------- migración de `ordeno`
ORDENO_POC = """CREATE TABLE ordeno (
    id INTEGER NOT NULL PRIMARY KEY, animal_id INTEGER NOT NULL REFERENCES animal (id), fecha DATE NOT NULL,
    turno VARCHAR(10) NOT NULL, centilitros_producidos INTEGER NOT NULL, centilitros_descartados INTEGER NOT NULL,
    observaciones TEXT, anulado BOOLEAN NOT NULL, version INTEGER NOT NULL, creado_por VARCHAR(100) NOT NULL,
    creado_en DATETIME NOT NULL, CONSTRAINT uq_ordeno_animal_fecha_turno UNIQUE (animal_id, fecha, turno))"""


@pytest.fixture
def base_poc(tmp_path):
    ruta = tmp_path / "poc_viejo.db"
    engine = crear_engine(f"sqlite:///{ruta}")
    Base.metadata.create_all(engine, tables=[Usuario.__table__, Animal.__table__])
    with engine.begin() as con:
        con.execute(text("INSERT INTO animal (id, arete, version) VALUES (1, 'V-001', 1)"))
        con.exec_driver_sql(ORDENO_POC)
        con.execute(text("INSERT INTO ordeno VALUES (1, 1, '2026-10-06', 'mañana', 1250, 50, NULL, 0, 1, 'operario01', '2026-10-06')"))
    yield engine
    engine.dispose()


def test_migra_ordeno_conservando_datos_y_agrega_la_clave_foranea_y_restricciones(base_poc):
    assert migraciones.migrar(base_poc) is True
    assert "creado_por_id" in {c["name"] for c in inspect(base_poc).get_columns("ordeno")}
    with base_poc.connect() as con:
        assert con.execute(text("SELECT id, animal_id, centilitros_producidos, creado_por, creado_por_id FROM ordeno")).all() \
            == [(1, 1, 1250, "operario01", None)]
        assert con.exec_driver_sql("PRAGMA foreign_key_check").fetchall() == []
    debe_fallar(base_poc, ordeno(fecha="2026-10-07", version=0, usuario="NULL"))  # falla por el CHECK nuevo, no por la FK
    debe_fallar(base_poc, ordeno(fecha="2026-10-08", usuario=99))


def test_migrar_ordeno_es_idempotente_y_los_triggers_se_recrean_despues(base_poc):
    assert migraciones.migrar(base_poc) is True
    assert migraciones.migrar(base_poc) is False
    with base_poc.connect() as con:  # SQLite descarta los triggers al reconstruir la tabla
        assert con.exec_driver_sql("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND tbl_name='ordeno'").scalar() == 0
    Base.metadata.create_all(base_poc)
    triggers.proteger_ordenos(base_poc)
    debe_fallar(base_poc, "DELETE FROM ordeno", DBAPIError)


def test_una_base_nueva_no_se_migra(tmp_path):
    engine = crear_engine(f"sqlite:///{tmp_path / 'nueva.db'}")
    Base.metadata.create_all(engine)
    assert migraciones.migrar(engine) is False
    engine.dispose()
