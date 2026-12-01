"""Migración del esquema de SQLite (S1-PB-03-BE y S2-HT-02-ORDENOS).

`Base.metadata.create_all` solo crea tablas que NO existen: nunca modifica una tabla vieja.
migrar() cubre ese hueco para `animal` y `ordeno`: si la tabla existe pero no tiene todas las
columnas o restricciones del modelo actual, la reconstruye (receta oficial de SQLite: crear
tabla nueva, copiar filas, borrar la vieja y renombrar) conservando los datos y las referencias.

- `animal` (Sprint 1): columnas de la ficha y restricciones de arete, edad y nacimiento.
- `ordeno` (Sprint 2, HT-02): clave foránea `creado_por_id` y restricciones de versión y autoría.
  Solo se reconstruye si ya tiene las columnas propias del PoC de ordeños; el esqueleto de tres
  columnas que usan algunas pruebas antiguas no es un ordeño real y se deja como está.
- Es idempotente: sobre una base al día, o sin la tabla, no hace nada.
- Se ejecuta sola al arrancar la API y en app.cli.crear_admin; también a mano:
      python -m app.db.migraciones
- Las tablas nuevas (estado_animal, salida_animal, produccion_diaria) las crea create_all justo
  después, y los triggers los (re)crea app/db/inicializacion.py: al reconstruir una tabla SQLite
  descarta sus triggers.
"""
import sys

from sqlalchemy import inspect
from sqlalchemy.engine import Engine
from sqlalchemy.schema import CreateTable

from app.models import Animal, Ordeno


# Columnas que ya tenía el ordeño del PoC: sin ellas no hay datos reales que preservar.
_COLUMNAS_ORDENO_POC = {
    "animal_id", "fecha", "turno", "centilitros_producidos", "centilitros_descartados",
    "observaciones", "anulado", "version", "creado_por", "creado_en",
}

# (modelo, restricción más reciente, columnas que la tabla vieja debe tener para poder copiarla).
# Si la restricción más reciente no está en la tabla, hay que reconstruirla.
_TABLAS = (
    (Animal, "ck_animal_arete_normalizado", set()),
    (Ordeno, "ck_ordeno_version_positiva", _COLUMNAS_ORDENO_POC),
)


def _sql_de(engine: Engine, tabla: str) -> str:
    with engine.connect() as con:
        # `tabla` viene de los modelos (constante interna), nunca de una entrada externa.
        sql = con.exec_driver_sql(f"SELECT sql FROM sqlite_master WHERE type='table' AND name='{tabla}'").scalar()
    return sql or ""


def _necesita_reconstruccion(engine: Engine, modelo, marca: str, requeridas: set) -> bool:
    tabla = modelo.__tablename__
    if tabla not in inspect(engine).get_table_names():
        return False
    columnas = {c["name"] for c in inspect(engine).get_columns(tabla)}
    if not requeridas <= columnas:
        return False  # no es la tabla real (p. ej. el esqueleto de pruebas antiguas)
    if not {c.name for c in modelo.__table__.columns} <= columnas:
        return True
    return marca not in _sql_de(engine, tabla)


def _reconstruir(engine: Engine, modelo) -> None:
    tabla = modelo.__tablename__
    viejas = {c["name"] for c in inspect(engine).get_columns(tabla)}
    comunes = ", ".join(c.name for c in modelo.__table__.columns if c.name in viejas)
    ddl = str(CreateTable(modelo.__table__).compile(dialect=engine.dialect))
    ddl = ddl.replace(f"CREATE TABLE {tabla} (", f"CREATE TABLE {tabla}_nuevo (", 1)

    con = engine.raw_connection()
    try:
        con.execute("PRAGMA foreign_keys=OFF")  # debe ir fuera de la transacción
        con.execute("BEGIN")
        con.execute(f"DROP TABLE IF EXISTS {tabla}_nuevo")
        con.execute(ddl)
        con.execute(f"INSERT INTO {tabla}_nuevo ({comunes}) SELECT {comunes} FROM {tabla}")
        con.execute(f"DROP TABLE {tabla}")
        con.execute(f"ALTER TABLE {tabla}_nuevo RENAME TO {tabla}")
        if con.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("La migración dejaría referencias rotas; no se aplicó.")
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.execute("PRAGMA foreign_keys=ON")  # esta conexión vuelve al pool
        con.close()


def migrar(engine: Engine) -> bool:
    """Devuelve True si reconstruyó alguna tabla (`animal` u `ordeno`)."""
    reconstruyo = False
    for modelo, marca, requeridas in _TABLAS:
        if _necesita_reconstruccion(engine, modelo, marca, requeridas):
            _reconstruir(engine, modelo)
            reconstruyo = True
    return reconstruyo


if __name__ == "__main__":
    from app.db.session import engine

    print("Tablas migradas." if migrar(engine) else "La base ya estaba al día.")
    sys.exit(0)
