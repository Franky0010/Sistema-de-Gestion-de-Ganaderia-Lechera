"""Registro y consulta de auditoría (HT-02 / RNF07).

- registrar() solo inserta dentro de la transacción de quien la llama: si esa transacción
  se revierte, la auditoría también.
- Nunca guarda contraseñas, hashes ni tokens: se rechazan por nombre de campo.
- Exige motivo en las acciones que lo requieren (RNF07).
- Los triggers que impiden UPDATE y DELETE sobre la tabla están en app/db/triggers.py.
"""
import json
from typing import Optional

from app.core.excepciones import ErrorApi
from app.models import Auditoria, Usuario
from app.services.puertos import RepositorioAuditoria


# RNF07: motivo obligatorio en correcciones, anulaciones, reactivaciones y cambios de estado.
# La salida del hato (S2) también lo exige: es un cambio de estado definitivo.
ACCIONES_CON_MOTIVO = {"corregir", "anular", "reactivar", "desactivar", "cambiar_estado", "registrar_salida"}
CAMPOS_PROHIBIDOS = {"password", "clave", "hash_clave", "hash_token", "token", "csrf_token"}
# PB-05: red de seguridad al LEER. Además de los nombres exactos de arriba, se oculta cualquier clave
# que contenga uno de estos fragmentos, en cualquier nivel del JSON guardado.
FRAGMENTOS_SECRETOS = ("password", "clave", "token", "hash", "sesion", "session", "cookie", "csrf", "secret")
MAX_MOTIVO = 500


def validar_motivo(motivo: Optional[str], obligatorio: bool) -> Optional[str]:
    """Normaliza el motivo; si es obligatorio y falta, responde 422 ANTES de escribir nada."""
    limpio = (motivo or "").strip()
    if obligatorio and not limpio:
        raise ErrorApi(422, "VALIDACION", "Revisa los campos indicados.",
                       {"motivo": "El motivo es obligatorio para este cambio."})
    if len(limpio) > MAX_MOTIVO:
        raise ErrorApi(422, "VALIDACION", "Revisa los campos indicados.",
                       {"motivo": f"Máximo {MAX_MOTIVO} caracteres."})
    return limpio or None


def _sin_secretos(datos: Optional[dict]) -> Optional[dict]:
    if datos is not None and CAMPOS_PROHIBIDOS & {str(k).lower() for k in datos}:
        raise ValueError("La auditoría no puede contener contraseñas, hashes ni tokens.")
    return datos


def registrar(
    repo: RepositorioAuditoria, *, entidad: str, entidad_id: int, accion: str,
    actor: Usuario | None, antes: dict | None = None, despues: dict | None = None,
    motivo: str | None = None, usuario_texto: str | None = None,
) -> None:
    """`actor` es la cuenta autenticada. `usuario_texto` solo existe para las rutas antiguas del
    PoC (encabezado X-Usuario, sin cuenta): se usa únicamente cuando no hay actor."""
    if accion in ACCIONES_CON_MOTIVO and not (motivo or "").strip():
        raise ValueError(f"La acción '{accion}' exige motivo.")
    antes, despues = _sin_secretos(antes), _sin_secretos(despues)
    repo.agregar(
        Auditoria(
            entidad=entidad,
            entidad_id=entidad_id,
            accion=accion,
            usuario=actor.email if actor else ((usuario_texto or "").strip() or "sistema"),
            usuario_id=actor.id if actor else None,
            antes=json.dumps(antes, ensure_ascii=False) if antes is not None else None,
            despues=json.dumps(despues, ensure_ascii=False) if despues is not None else None,
            motivo=motivo,
        )
    )


def limpiar_secretos(valor):
    """Copia del JSON sin claves que parezcan credenciales o datos de sesión (en todos los niveles).

    registrar() ya rechaza esos nombres al ESCRIBIR; esto cubre además lo que un script o una
    versión anterior hubiera dejado en la tabla, porque la API nunca debe devolverlo."""
    if isinstance(valor, dict):
        return {k: limpiar_secretos(v) for k, v in valor.items()
                if not any(f in str(k).lower() for f in FRAGMENTOS_SECRETOS)}
    if isinstance(valor, list):
        return [limpiar_secretos(v) for v in valor]
    return valor


def cargar_json(texto: Optional[str]):
    """JSON guardado de una entrada de auditoría, ya sin secretos; None si no hay."""
    return limpiar_secretos(json.loads(texto)) if texto else None


def _publica(a: Auditoria) -> dict:
    return {
        "id": a.id, "entidad": a.entidad, "entidad_id": a.entidad_id, "accion": a.accion,
        "usuario": a.usuario, "usuario_id": a.usuario_id,
        "momento": a.momento.isoformat() + "Z",  # se guarda en UTC sin zona
        "antes": cargar_json(a.antes),
        "despues": cargar_json(a.despues),
        "motivo": a.motivo,
    }


registro_publico = _publica  # nombre público para otros servicios (PB-05)


def listar(repo: RepositorioAuditoria, *, entidad=None, entidad_id=None, accion=None, usuario_id=None,
           page: int = 1, page_size: int = 20) -> dict:
    filas, total = repo.buscar(entidad=entidad, entidad_id=entidad_id, accion=accion,
                               usuario_id=usuario_id, page=page, page_size=page_size)
    return {"items": [_publica(a) for a in filas], "total": total,
            "page": page, "page_size": page_size}
