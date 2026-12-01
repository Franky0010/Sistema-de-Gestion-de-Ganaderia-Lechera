# Contrato API — Sprint 2

Rutas del Sprint 2 tal como las implementa la rama `feature/s2-ht-02-ordenos` (Juan Manuel Alvarez: #57, #46, #48, #54, #56) y cómo las usa el frontend (#45, #47, #49, #51, #53, #55). Conserva las **decisiones comunes** del [contrato del Sprint 1](contrato-api-sprint1.md): base `/api/v1`, cookie de sesión, `X-CSRF-Token` en escrituras, listas paginadas, errores `{"error": {code, message, fields}}`, fechas `YYYY-MM-DD` en America/Bogota y una transacción por escritura.

**Estado (1 de diciembre de 2026):** el frontend se adaptó a estas rutas y se probó contra el backend real con `tests/browser/integracion.spec.js`. Falta el listado general de ordeños con totales (#52). Mientras no exista, la pantalla Ordeños lo indica y los totales se consultan en la ficha de cada animal.

## Responsables

| Historia                        | Frontend (@Juanloaiza25) | Backend                                                |
| ------------------------------- | ------------------------ | ------------------------------------------------------ |
| PB-06 Registrar la salida (#9)  | #45                      | #46 Juan Manuel Alvarez (@juanalvarez6)                 |
| PB-07 Registrar un ordeño (#10) | #47                      | #48 Franky Marin (@Franky0010)                          |
| PB-08 Validaciones (#11)        | #49                      | #50 Franky Marin (@Franky0010)                          |
| PB-09 Totales (#12)             | #51                      | #52 Juan Manuel Alvarez (@juanalvarez6) — **pendiente** |
| PB-10 Corregir y anular (#13)   | #53                      | #54 Franky Marin (@Franky0010)                          |
| PB-05 Ficha e historial (#8)    | #55                      | #56 Juan Manuel Alvarez (@juanalvarez6)                 |
| HT-02 Integridad (#22)          | —                        | #57 Juan Manuel Alvarez (@juanalvarez6)                 |

Las rutas de #48, #50 y #54 llegaron en la rama de Juan Manuel; el reparto de GitHub se conserva hasta que el equipo lo actualice.

## Permisos

| Operación                                      | Administrador | Operario | Propietario |
| ---------------------------------------------- | :-----------: | :------: | :---------: |
| Consultar animales, ficha, historial y ordeños |      Sí       |    Sí    |     Sí      |
| Registrar un ordeño                            |      Sí       |    Sí    |             |
| Corregir, anular o reactivar un ordeño         |      Sí       |          |             |
| Registrar la salida del rebaño                 |      Sí       |          |             |
| Auditoría completa del animal                  |      Sí       |          |             |

## Rutas implementadas

| Método/ruta                          | Uso en el frontend                                                                                                      |
| ------------------------------------ | ----------------------------------------------------------------------------------------------------------------------- |
| GET `/animales?q=&page=&page_size=`  | Listado y búsqueda por arete o id. El filtro por estado lo aplica el cliente recorriendo las páginas (`page_size=100`). |
| GET `/animales/{id}`                 | Ficha y formularios.                                                                                                    |
| GET `/animales/{id}/ficha`           | Totales vigentes del animal (`resumen_productivo`) y tipo de salida.                                                    |
| GET `/animales/{id}/historial`       | Línea de tiempo con `orden=desc`. Un solo `tipo` por consulta; los filtros de varios tipos se combinan en el cliente.    |
| GET `/animales/{id}/auditoria`       | Auditoría completa (animal, ordeños y salida), solo administrador. La UI muestra solo los campos que cambiaron.          |
| POST `/animales/{id}/salida`         | `{tipo, fecha, motivo, observaciones, version}`. El formulario usa `fecha_efectiva` y el cliente la renombra.            |
| POST `/ordenos`                      | `{animal_id, fecha, turno, litros_producidos, litros_descartados, observaciones}`.                                       |
| GET `/ordenos/{id}`                  | Corrección. El cliente completa `animal` (arete y nombre) con `GET /animales/{id}`.                                      |
| PATCH `/ordenos/{id}`                | Corrección: litros, observaciones, `motivo` y `version`.                                                                |
| POST `/ordenos/{id}/anular`          | `{motivo, version}`.                                                                                                    |
| POST `/ordenos/{id}/reactivar`       | `{motivo, version}`.                                                                                                    |

### Formatos que traduce el cliente

La traducción vive en `frontend/src/adaptador.js` (con pruebas en `frontend/tests/domain.test.js`), de modo que las vistas y la demo usan una sola forma de datos.

- **Litros:** el cliente envía texto con dos decimales (`"12.50"`), que el backend acepta como `Decimal`. El backend responde números (`12.5`) y el cliente los muestra como `12,50 L`.
- **Responsable:** el backend devuelve el correo (`responsable`); la UI lo muestra donde antes iba el nombre.
- **Ordeño:** el backend devuelve `animal_id`; el cliente añade `animal {id, arete, nombre}` con una consulta en caché.
- **Historial:** `momento` es el instante mostrado y `detalle` (objeto) se convierte en un título y un detalle legibles por tipo: estado, salida, ordeño, corrección, anulación o reactivación. Para el administrador, cada ordeño trae el enlace «Corregir o anular».

## Pendiente en el backend

1. **`GET /ordenos` con totales (#52).** Filtros `animal_id`, `desde`, `hasta`, `turno`, `incluir_anulados`, más `page` y `page_size`. Además de la lista paginada, debe devolver:

   ```json
   "totales": { "registros_vigentes": 40, "litros_producidos": 512.4, "litros_descartados": 6.2, "litros_disponibles": 506.2 }
   ```

   Los totales se calculan sobre todos los registros filtrados (no solo la página) y excluyen los anulados. Los ítems pueden tener la misma forma que `GET /ordenos/{id}`. El frontend ya está listo: la pantalla Ordeños y los «Pendientes del turno» del registro se activan solos cuando la ruta responda.
2. **Opcional, mejora la UI:** `estado` como filtro en `GET /animales` (evita recorrer páginas), búsqueda también por nombre, `existente_id` en el error `ORDENO_DUPLICADO` para enlazar el registro existente y `creado_en` en el ordeño público.

## Prueba de integración

Con la API en una base vacía, un administrador creado (`python -m app.cli.crear_admin`) y el frontend en `npm run dev`:

```bash
INTEGRACION_URL=http://127.0.0.1:5173/ui/ INTEGRACION_EMAIL=admin@finca.co INTEGRACION_PASSWORD=... npx playwright test integracion
```

La prueba crea dos animales y recorre estos flujos: búsqueda y filtro de estado; registro y duplicado; corrección, anulación y reactivación; historial con filtros y auditoría. También comprueba que la salida se bloquee si hay ordeños vigentes posteriores y que la del otro animal se registre. Sin `INTEGRACION_URL` la prueba se omite.
