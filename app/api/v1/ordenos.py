"""/api/v1/ordenos (PB-07 y PB-10 sobre HT-02). Registra operario o administrador; corrige, anula
y reactiva solo el administrador; leen los tres roles. El responsable sale de la sesión."""
from fastapi import APIRouter, Depends

from app.api import dependencias
from app.core.excepciones import ErrorApi
from app.schemas.ordenos import CambioOrdeno, CorreccionOrdeno, OrdenoNuevo
from app.services import correcciones
from app.services import ordenos as servicio
from app.services.puertos import UnidadDeTrabajo


router = APIRouter(prefix="/ordenos", tags=["ordenos"])
todos_los_roles = dependencias.requiere("administrador", "operario", "propietario")
registra = dependencias.requiere("administrador", "operario", escritura=True)
solo_admin_escribe = dependencias.requiere("administrador", escritura=True)


@router.post("", status_code=201)
def crear(datos: OrdenoNuevo, ctx=Depends(registra), uow: UnidadDeTrabajo = Depends(dependencias.get_uow)):
    try:
        ordeno = servicio.registrar_ordeno(
            uow, animal_id=datos.animal_id, fecha=datos.fecha, turno=datos.turno,
            litros_producidos=datos.litros_producidos, litros_descartados=datos.litros_descartados,
            observaciones=datos.observaciones, usuario=ctx.usuario.email, actor=ctx.usuario)
    except servicio.ErrorDeValidacion as exc:
        raise servicio.a_error_api(exc) from exc
    except servicio.AnimalNoExiste as exc:
        raise ErrorApi(404, "NO_ENCONTRADO", "El animal no existe.") from exc
    except servicio.DuplicadoError as exc:
        raise ErrorApi(409, "ORDENO_DUPLICADO", "Ya existe un ordeño para ese animal, fecha y turno.",
                       {"turno": "Corrige el registro existente en lugar de crear otro."}) from exc
    except servicio.AnimalNoProductivo as exc:
        raise ErrorApi(409, "ESTADO_INCOMPATIBLE", "El animal no está en producción en esa fecha.",
                       {"fecha": str(exc)}) from exc
    except servicio.BloqueoTransitorio as exc:
        raise ErrorApi(503, "BASE_OCUPADA", "La base de datos está ocupada. Intenta de nuevo.") from exc
    return servicio.ordeno_publico(ordeno)


@router.get("/{ordeno_id}")
def detalle(ordeno_id: int, _ctx=Depends(todos_los_roles), uow: UnidadDeTrabajo = Depends(dependencias.get_uow)):
    return servicio.ordeno_publico(correcciones.obtener_ordeno(uow, ordeno_id))


@router.patch("/{ordeno_id}")
def corregir(ordeno_id: int, datos: CorreccionOrdeno, ctx=Depends(solo_admin_escribe),
             uow: UnidadDeTrabajo = Depends(dependencias.get_uow)):
    observaciones = datos.observaciones if "observaciones" in datos.model_fields_set else correcciones.SIN_CAMBIO
    ordeno = correcciones.corregir_ordeno(
        uow, ctx.usuario, ordeno_id, litros_producidos=datos.litros_producidos,
        litros_descartados=datos.litros_descartados, observaciones=observaciones,
        motivo=datos.motivo, version=datos.version)
    return servicio.ordeno_publico(ordeno)


@router.post("/{ordeno_id}/anular")
def anular(ordeno_id: int, datos: CambioOrdeno, ctx=Depends(solo_admin_escribe),
           uow: UnidadDeTrabajo = Depends(dependencias.get_uow)):
    return servicio.ordeno_publico(
        correcciones.anular_ordeno(uow, ctx.usuario, ordeno_id, motivo=datos.motivo, version=datos.version))


@router.post("/{ordeno_id}/reactivar")
def reactivar(ordeno_id: int, datos: CambioOrdeno, ctx=Depends(solo_admin_escribe),
              uow: UnidadDeTrabajo = Depends(dependencias.get_uow)):
    return servicio.ordeno_publico(
        correcciones.reactivar_ordeno(uow, ctx.usuario, ordeno_id, motivo=datos.motivo, version=datos.version))
