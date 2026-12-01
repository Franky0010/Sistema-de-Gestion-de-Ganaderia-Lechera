"""Triggers de SQLite: inmutabilidad de la auditoría, del historial y de las salidas; reglas de ordeños.

Ambas funciones son idempotentes: se pueden llamar en cada arranque, también sobre una BD
ya existente. Se invocan después de create_all, porque las tablas deben existir.
"""
from sqlalchemy.engine import Engine


_TRIGGERS = (
    """CREATE TRIGGER IF NOT EXISTS auditoria_sin_update BEFORE UPDATE ON auditoria
       BEGIN SELECT RAISE(ABORT, 'La auditoría no se puede modificar'); END""",
    """CREATE TRIGGER IF NOT EXISTS auditoria_sin_delete BEFORE DELETE ON auditoria
       BEGIN SELECT RAISE(ABORT, 'La auditoría no se puede borrar'); END""",
)


def proteger_auditoria(engine: Engine) -> None:
    """Idempotente: se puede llamar en cada arranque, también sobre una BD ya existente."""
    with engine.begin() as conexion:
        for sentencia in _TRIGGERS:
            conexion.exec_driver_sql(sentencia)


_TRIGGERS_HISTORIAL = (
    """CREATE TRIGGER IF NOT EXISTS estado_animal_sin_update BEFORE UPDATE ON estado_animal
       BEGIN SELECT RAISE(ABORT, 'El historial de estados no se puede modificar'); END""",
    """CREATE TRIGGER IF NOT EXISTS estado_animal_sin_delete BEFORE DELETE ON estado_animal
       BEGIN SELECT RAISE(ABORT, 'El historial de estados no se puede borrar'); END""",
)


def proteger_historial(engine: Engine) -> None:
    """El historial de estados solo crece: la base impide UPDATE y DELETE (PB-04). Idempotente;
    se llama después de create_all, porque la tabla debe existir."""
    with engine.begin() as conexion:
        for sentencia in _TRIGGERS_HISTORIAL:
            conexion.exec_driver_sql(sentencia)


# --------------------------------------------------------------------------- HT-02 Sprint 2
# Reglas que un CHECK no puede expresar porque cruzan tablas (fecha del ordeño contra el ingreso
# del animal) o porque limitan QUÉ columnas pueden cambiar. Son la última barrera: los servicios
# ya validan antes de escribir y devuelven un error claro; estos triggers impiden que un script,
# una consola SQL o un bug salten esas reglas.
_TRIGGERS_ORDENO = (
    # Un ordeño no se borra: se anula (PB-10). Así la trazabilidad no depende de la aplicación.
    """CREATE TRIGGER IF NOT EXISTS ordeno_sin_delete BEFORE DELETE ON ordeno
       BEGIN SELECT RAISE(ABORT, 'Un ordeño no se borra: se anula'); END""",
    # Corregir/anular/reactivar solo tocan cantidades, observaciones, anulado y versión.
    # Animal, fecha, turno y autoría original no cambian nunca (PB-10, criterio 2).
    """CREATE TRIGGER IF NOT EXISTS ordeno_identidad_inmutable
       BEFORE UPDATE OF animal_id, fecha, turno, creado_por, creado_por_id, creado_en ON ordeno
       WHEN NEW.animal_id IS NOT OLD.animal_id OR NEW.fecha IS NOT OLD.fecha
         OR NEW.turno IS NOT OLD.turno OR NEW.creado_por IS NOT OLD.creado_por
         OR NEW.creado_por_id IS NOT OLD.creado_por_id OR NEW.creado_en IS NOT OLD.creado_en
       BEGIN SELECT RAISE(ABORT, 'Animal, fecha, turno y autoría del ordeño no se pueden modificar'); END""",
    # Fecha coherente: no antes del ingreso del animal (si el animal no tiene ingreso, la
    # subconsulta da NULL, la comparación no es cierta y no se bloquea: animales del PoC).
    """CREATE TRIGGER IF NOT EXISTS ordeno_fecha_desde_ingreso BEFORE INSERT ON ordeno
       WHEN NEW.fecha < (SELECT fecha_ingreso FROM animal WHERE id = NEW.animal_id)
       BEGIN SELECT RAISE(ABORT, 'El ordeño no puede ser anterior al ingreso del animal'); END""",
)


def proteger_ordenos(engine: Engine) -> None:
    """Idempotente; se llama después de create_all (y de migrar, que reconstruye `ordeno`)."""
    with engine.begin() as conexion:
        for sentencia in _TRIGGERS_ORDENO:
            conexion.exec_driver_sql(sentencia)


_TRIGGERS_SALIDA = (
    """CREATE TRIGGER IF NOT EXISTS salida_animal_sin_update BEFORE UPDATE ON salida_animal
       BEGIN SELECT RAISE(ABORT, 'Una salida del hato no se puede modificar'); END""",
    """CREATE TRIGGER IF NOT EXISTS salida_animal_sin_delete BEFORE DELETE ON salida_animal
       BEGIN SELECT RAISE(ABORT, 'Una salida del hato no se puede borrar'); END""",
    # La salida debe describir EXACTAMENTE el estado "fuera_del_hato" del mismo animal y con la
    # misma fecha efectiva, y no puede ser anterior al ingreso. Si una de estas tres cosas no
    # coincide, el dato quedaría contradiciendo al historial de estados.
    """CREATE TRIGGER IF NOT EXISTS salida_animal_coherente BEFORE INSERT ON salida_animal
       WHEN (SELECT estado FROM estado_animal WHERE id = NEW.estado_id) IS NOT 'fuera_del_hato'
         OR (SELECT animal_id FROM estado_animal WHERE id = NEW.estado_id) IS NOT NEW.animal_id
         OR (SELECT fecha_desde FROM estado_animal WHERE id = NEW.estado_id) IS NOT NEW.fecha
         OR NEW.fecha < (SELECT fecha_ingreso FROM animal WHERE id = NEW.animal_id)
       BEGIN SELECT RAISE(ABORT, 'La salida no coincide con el estado fuera del hato del animal'); END""",
)


def proteger_salidas(engine: Engine) -> None:
    """La salida del hato solo se inserta, y debe ser coherente con el historial de estados."""
    with engine.begin() as conexion:
        for sentencia in _TRIGGERS_SALIDA:
            conexion.exec_driver_sql(sentencia)
