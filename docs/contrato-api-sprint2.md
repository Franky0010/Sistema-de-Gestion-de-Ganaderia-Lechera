# Contrato API — Sprint 2 (propuesta)

Propuesta del frontend para ordeños, salidas del rebaño, ficha e historial del animal. Amplía el [contrato del Sprint 1](contrato-api-sprint1.md) y conserva sus **decisiones comunes**: base `/api/v1`, cookie de sesión, `X-CSRF-Token` en escrituras, listas paginadas, formato de error `{"error": {code, message, fields}}`, fechas de negocio `YYYY-MM-DD` en America/Bogota y una sola transacción por escritura.

**Estado:** propuesta para revisión. Ningún endpoint de este documento existe todavía en el backend. El frontend ya consume estas rutas en `npm run dev` y las simula en `npm run demo`. Cualquier cambio que acuerde el equipo se refleja en `frontend/src/api.js` y en `frontend/src/demo.js`.

## Responsables según las subtareas de GitHub

| Historia                          | Frontend (@Juanloaiza25) | Backend                                                               |
| --------------------------------- | ------------------------ | --------------------------------------------------------------------- |
| PB-06 Registrar la salida (#9)    | #45                      | #46 Juan Manuel Alvarez (@juanalvarez6)                                |
| PB-07 Registrar un ordeño (#10)   | #47                      | #48 Franky Marin (@Franky0010)                                         |
| PB-08 Validaciones (#11)          | #49                      | #50 Franky Marin (@Franky0010)                                         |
| PB-09 Totales (#12)               | #51                      | #52 Juan Manuel Alvarez (@juanalvarez6)                                |
| PB-10 Corregir y anular (#13)     | #53                      | #54 Franky Marin (@Franky0010)                                         |
| PB-05 Ficha e historial (#8)      | #55                      | #56 Juan Manuel Alvarez (@juanalvarez6)                                |
| HT-02 Integridad (#22)            | —                        | #57 Juan Manuel Alvarez (@juanalvarez6)                                |

## Permisos

| Operación                                   | Administrador | Operario | Propietario |
| ------------------------------------------- | :-----------: | :------: | :---------: |
| Consultar ordeños, totales, ficha e historial |       ✓       |    ✓     |      ✓      |
| Registrar un ordeño                         |       ✓       |    ✓     |             |
| Corregir, anular o reactivar un ordeño      |       ✓       |          |             |
| Registrar la salida del rebaño              |       ✓       |          |             |
| Auditoría administrativa completa           |       ✓       |          |             |

La UI oculta las acciones sin permiso, pero el servidor debe rechazarlas con 403 `SIN_PERMISO`.

## Cantidades

- La API recibe y devuelve litros como **texto decimal** con punto y dos decimales (`"12.50"`), nunca como número de coma flotante. Internamente se guardan centilitros enteros (`1250`).
- Producción y descarte: finitos, no negativos, máximo dos decimales; descarte ≤ producción. `"0"` y `"0.00"` son válidos.
- Disponible = producción − descarte. Lo calcula el servidor y lo devuelve como `litros_disponibles`.
- La UI acepta coma o punto al escribir (`12,5`) y envía siempre `"12.50"`.

## Ordeños — PB-07, PB-08, PB-09, PB-10

Ordeño público:

```json
{
  "id": 31,
  "animal": { "id": 3, "arete": "V-003", "nombre": "Lucero" },
  "fecha": "2026-11-26",
  "turno": "mañana",
  "litros_producidos": "12.50",
  "litros_descartados": "0.50",
  "litros_disponibles": "12.00",
  "observaciones": null,
  "anulado": false,
  "version": 1,
  "creado_por": { "id": 2, "nombre": "Carlos Restrepo" },
  "creado_en": "2026-11-26T11:40:12Z",
  "actualizado_en": null
}
```

| Método/ruta                       | Acceso                  | Entrada y resultado                                                                                                                                                                                                                                       |
| --------------------------------- | ----------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET `/ordenos`                    | Tres roles              | Filtros opcionales `animal_id`, `desde`, `hasta`, `turno`, `incluir_anulados` (`true`/`false`, por defecto `false`), más `page` y `page_size`. Orden: fecha descendente, luego turno (tarde antes que mañana) e id. Respuesta: lista paginada + `totales`. |
| GET `/ordenos/{id}`               | Tres roles              | 200 Ordeño.                                                                                                                                                                                                                                               |
| POST `/ordenos`                   | Administrador, Operario | OrdeñoNuevo → 201 Ordeño.                                                                                                                                                                                                                                 |
| PATCH `/ordenos/{id}`             | Administrador           | Corrección → 200 Ordeño con `version` incrementada.                                                                                                                                                                                                       |
| POST `/ordenos/{id}/anulacion`    | Administrador           | `{ "motivo": "...", "version": 2 }` → 200 Ordeño con `anulado: true`.                                                                                                                                                                                     |
| POST `/ordenos/{id}/reactivacion` | Administrador           | `{ "motivo": "...", "version": 3 }` → 200 Ordeño con `anulado: false`.                                                                                                                                                                                    |

Respuesta de `GET /ordenos`:

```json
{
  "items": [],
  "total": 42,
  "page": 1,
  "page_size": 20,
  "totales": {
    "registros_vigentes": 40,
    "litros_producidos": "512.40",
    "litros_descartados": "6.20",
    "litros_disponibles": "506.20"
  }
}
```

`totales` se calcula sobre **todos** los registros que cumplen los filtros (no solo la página) y **excluye siempre los anulados**, aunque `incluir_anulados=true` los muestre en la lista (PB-09).

OrdeñoNuevo:

```json
{
  "animal_id": 3,
  "fecha": "2026-11-26",
  "turno": "mañana",
  "litros_producidos": "12.50",
  "litros_descartados": "0.50",
  "observaciones": null
}
```

- Responsable y fecha de creación los asigna el servidor desde la sesión; si el cliente envía `creado_por` o `creado_en` → 422 (`extra="forbid"`).
- Ordeño, auditoría `crear` y efectos (indicadores, alertas futuras) en una sola transacción.
- Corrección (PATCH): solo `litros_producidos`, `litros_descartados`, `observaciones`, más `motivo` (obligatorio, máx. 500) y `version`. **No se editan animal, fecha ni turno:** un ordeño registrado en el turno o animal equivocado se anula y se registra el correcto. No cambia `creado_por` ni `creado_en`; la auditoría guarda valores anteriores y nuevos.

Errores de ordeños:

| Caso                                                                                    | Respuesta                                                       |
| --------------------------------------------------------------------------------------- | --------------------------------------------------------------- |
| Cantidades vacías, negativas, no finitas, con más de dos decimales o descarte > producción | 422 `VALIDACION`, por campo                                     |
| Fecha futura o anterior al ingreso del animal; turno distinto de `mañana`/`tarde`        | 422 `VALIDACION`, campo `fecha` o `turno`                       |
| Ya existe un ordeño para animal, fecha y turno, **incluido uno anulado**                | 409 `ORDENO_DUPLICADO`, campo `turno`, más `"existente_id": 31` |
| El animal no estaba `en_produccion` en esa fecha (incluye fuera del hato)               | 409 `ESTADO_INCOMPATIBLE`, campo `animal_id`                    |
| `version` desactualizada en corrección, anulación o reactivación                        | 409 `VERSION_OBSOLETA`                                          |
| Anular uno ya anulado o reactivar uno vigente                                           | 409 `ESTADO_INCOMPATIBLE`                                       |
| Reactivar un ordeño cuyo animal ya no estaba en producción esa fecha                    | 409 `ESTADO_INCOMPATIBLE`                                       |
| Motivo vacío o de más de 500 caracteres                                                 | 422 `VALIDACION`, campo `motivo`                                |

`existente_id` va dentro de `error` (junto a `code`, `message` y `fields`) para que la UI ofrezca abrir el registro existente. La unicidad debe resolverse en la base (restricción `uq_ordeno_animal_fecha_turno`), también ante solicitudes concurrentes.

## Salida del rebaño — PB-06

| Método/ruta                    | Acceso        | Entrada y resultado                                                     |
| ------------------------------ | ------------- | ----------------------------------------------------------------------- |
| POST `/animales/{id}/salidas`  | Administrador | Salida → 201 `{ "estado": Estado, "animal": Animal }`                   |

```json
{
  "tipo": "venta",
  "fecha_efectiva": "2026-11-20",
  "motivo": "Venta a la finca vecina",
  "observaciones": null,
  "version": 4
}
```

- Tipos: `venta`, `muerte`, `descarte`, `robo`, `traslado`. Tipo, fecha y motivo obligatorios; observaciones opcionales (máx. 500).
- Se guarda en `ESTADO_ANIMAL` con `estado = "fuera_del_hato"`, `fecha_desde = fecha_efectiva`, `tipo_salida` y `observaciones`. El Estado público añade `tipo_salida` y `observaciones` (null en los demás estados).
- Rechazos: animal ya retirado (409 `ESTADO_INCOMPATIBLE`), fecha anterior al ingreso o futura (422), cambios de estado posteriores a la fecha (409, campo `fecha_efectiva`), **ordeños vigentes en la fecha efectiva o después** (409 `ESTADO_INCOMPATIBLE`, campo `fecha_efectiva`), versión obsoleta (409).
- Se propone que `POST /animales/{id}/estados` deje de aceptar `fuera_del_hato` cuando exista esta ruta, para que toda salida tenga tipo.

## Ficha e historial — PB-05

`GET /animales?search=` ya sirve para buscar por arete o nombre. La ficha usa `GET /animales/{id}` y estas rutas:

| Método/ruta                                         | Acceso        | Resultado                                                                                     |
| --------------------------------------------------- | ------------- | --------------------------------------------------------------------------------------------- |
| GET `/animales/{id}/historial?tipo=&page=&page_size=` | Tres roles    | Lista paginada de eventos del animal, del más reciente al más antiguo.                       |
| GET `/ordenos?animal_id={id}`                       | Tres roles    | Totales y ordeños del animal (mismo contrato de arriba).                                      |
| GET `/auditoria?entidad=animal&entidad_id={id}`     | Administrador | Auditoría completa (ya implementada). La UI solo la pide para el administrador.               |

Evento del historial:

```json
{
  "id": "ordeno-31-anulacion",
  "tipo": "anulacion",
  "fecha": "2026-11-26",
  "instante": "2026-11-26T15:02:44Z",
  "responsable": { "id": 1, "nombre": "Ana Martínez" },
  "titulo": "Ordeño anulado",
  "detalle": "26 nov 2026 · mañana · 12,50 L",
  "motivo": "Registro duplicado por error",
  "ordeno_id": 31
}
```

- `tipo`: `estado`, `salida`, `ordeno`, `correccion`, `anulacion`, `reactivacion`. El filtro `tipo` es opcional y admite varios valores separados por coma (`tipo=estado,salida`).
- `fecha` es la fecha de negocio del hecho (fecha efectiva o del ordeño); `instante` el momento UTC en que se registró. Orden: `fecha` descendente, luego `instante` descendente.
- El historial se conserva después de la salida del hato. Nunca incluye credenciales, hashes ni datos de sesión; `responsable` solo lleva id y nombre.
- `titulo` y `detalle` pueden calcularse en el cliente si el equipo prefiere devolver solo datos; en ese caso, añadir `estado`, `tipo_salida`, `turno` y litros al evento.

## Orden de implementación sugerido

1. #57 (Juan Manuel): restricciones y auditoría reutilizable para ordeños y salidas; función `estado_en(animal_id, fecha)` compartida.
2. #48 y #50 (Franky): `POST /ordenos` y validaciones, retirando la marca `xfail` de la prueba de estado (contrato Sprint 1, «Ordeños y estados»).
3. #52 (Juan Manuel): `GET /ordenos` con `totales`.
4. #54 (Franky): corrección, anulación y reactivación.
5. #46 y #56 (Juan Manuel): salidas e historial.
6. Frontend: `npm run dev` contra la API real y revisión de cada flujo antes de cerrar historias.

Las pruebas del navegador con respuestas simuladas verifican el cliente, no el servidor.
