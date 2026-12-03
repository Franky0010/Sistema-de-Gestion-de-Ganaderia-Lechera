# Sprint Planning y Sprint Review 2

IS873 - Laboratorio de Software | Sistema de Gestión de Ganadería Lechera

Corte de revisión: 2 de diciembre de 2026 (America/Bogota). Base revisada: `main` en `267abb0`, después de los PR #58, #59 y #60. Corte del Sprint 1 usado para comparar: `01d94b8` (PR #43, 5 de noviembre).

## 1. Planificación y alcance

**Sprint Goal propuesto para ratificación:** registrar y corregir ordeños validados por animal, fecha y turno, registrar la salida de animales del hato y consultar la ficha e historial trazable de cada animal.

El alcance sigue el apartado 5.2 del [product backlog](product-backlog.md): PB-05 a PB-10 y la continuación de HT-02. El 26 de noviembre se registraron en el [tablero](https://github.com/users/Franky0010/projects/2) 13 subtareas (#45 a #57), una de frontend y una de backend por historia, con responsable asignado. El reparto repite el del Sprint 1: Juan Diego en interfaz, Franky en sesión y ordeños, y Juan Manuel en ganado e integridad.

| Orden | Historia | Prioridad | Estimación | Subtareas (frontend / backend) |
|---|---|---|---|---|
| 1 | HT-02 Integridad y auditoría (continuación) | Must | Parte de los 8 SP del Sprint 1 | — / #57 Juan Manuel |
| 2 | PB-07 Registrar un ordeño | Must | 8 SP | #47 Juan Diego / #48 Franky |
| 3 | PB-08 Validar cantidades y duplicados | Must | 5 SP | #49 Juan Diego / #50 Franky |
| 4 | PB-09 Calcular producción, descarte y disponible | Must | 3 SP | #51 Juan Diego / #52 Juan Manuel |
| 5 | PB-10 Corregir, anular o reactivar ordeños | Must | 8 SP | #53 Juan Diego / #54 Franky |
| 6 | PB-06 Registrar la salida del rebaño | Must | 5 SP | #45 Juan Diego / #46 Juan Manuel |
| 7 | PB-05 Consultar ficha e historial | Must | 5 SP | #55 Juan Diego / #56 Juan Manuel |

Las seis historias suman 34 SP. El orden sigue las dependencias del backlog: integridad, luego registro y validación, luego cálculos y correcciones, y al final salida y ficha, que consumen todo lo anterior.

**Límite de esta planificación:** igual que en el Sprint 1, no se registró la disponibilidad en horas de cada integrante. Las subtareas se crearon a mitad del sprint, no al inicio. Para la Nota 3 hay que registrar la capacidad y el compromiso antes de empezar.

### Historias fuera de este corte

| Historias | Razón |
|---|---|
| PB-12 a PB-15 (consultas, comparaciones, indicadores, reportes) | Dependen de la producción persistida de este sprint. Planificadas para el Sprint 3. |
| PB-16, PB-17 (alertas y umbral) | Necesitan series de producción completas. Sprint 3. |
| HT-03, HT-04, HT-05 | Usabilidad multinavegador, rendimiento y despliegue. Sprints 3 y 4. |

## 2. Qué cambió respecto al Sprint 1

Entre `01d94b8` y `267abb0` cambiaron 134 archivos (+7 319 / −1 991 líneas). Se fusionaron cuatro PR: #44 (refactorización por capas, 17 de noviembre), #58 (backend de ordeños y salidas), #59 (frontend del Sprint 2) y #60 (salidas, cálculos y retiro del PoC).

### Producto

| Sprint 1 | Sprint 2 |
|---|---|
| Acceso, usuarios, alta de animales y cambio de estado productivo. | Además: registro de ordeños por turno, validaciones, corrección, anulación y reactivación con motivo, salida del hato y ficha del animal con totales, historial y auditoría. |
| Los ordeños solo existían en el PoC (`POST /ordenos`, sin sesión ni control de estado productivo). | Los ordeños viven en `/api/v1` con sesión, permisos por rol, versión y auditoría. Se retiraron las rutas del PoC. |
| El cambio a «fuera del hato» no tenía tipo ni reglas propias (recorte de PB-04). | La salida es una operación propia, con tipo (venta, muerte, descarte, robo o traslado), fecha efectiva, motivo y confirmación. |
| La interfaz tenía cuatro pantallas: acceso, animales, usuarios y estado. | Se suman Ordeños, Registrar ordeño, Corregir ordeño, Ficha del animal y Registrar salida, en escritorio y en celular. |

### Arquitectura y datos

- **Capas y repositorios (PR #44):** la API pasó de servicios con acceso directo a la base a capas (`api`, `services`, `repositories`) con una unidad de trabajo (`services/puertos.py`). Así las reglas de ordeños y salidas se prueban sin base de datos (`tests/test_servicios_sin_bd.py`).
- **Tablas nuevas:** `salida_animal` (una por animal, tipo restringido, motivo obligatorio) y `produccion_diaria`, un total derivado por animal y día que se recalcula al registrar, corregir o anular.
- **Restricciones nuevas en `ordeno`:** versión positiva, autor obligatorio y unicidad de animal, fecha y turno, aunque el ordeño esté anulado. Se añadieron disparadores y migraciones para bases existentes (`app/db/triggers.py`, `app/db/migraciones.py`).
- **Cálculos en un solo lugar:** `services/calculos.py` convierte litros a centilitros enteros y calcula el disponible (producción − descarte) solo con ordeños vigentes.
- **Frontend:** `adaptador.js` traduce las respuestas de la API a la forma que usan las vistas, y el modo demo comparte esa misma forma. El cliente envía los litros como texto (`"12.50"`) para no perder decimales.

### API

En el Sprint 1 había 13 rutas en `/api/v1`; ahora hay 24. Estas son las 11 nuevas:

| Ruta | Historia |
|---|---|
| `GET /animales`, `GET /animales/{id}/ficha`, `GET /animales/{id}/historial` | PB-03 y PB-05 |
| `GET /animales/{id}/auditoria` | PB-05 (solo administrador) |
| `POST /animales/{id}/salida` | PB-06 |
| `POST /ordenos`, `GET /ordenos/{id}` | PB-07 y PB-08 |
| `PATCH /ordenos/{id}`, `POST /ordenos/{id}/anular`, `POST /ordenos/{id}/reactivar` | PB-10 |
| `GET /produccion/diaria` | PB-09 |

El detalle y los formatos están en el [contrato API del Sprint 2](contrato-api-sprint2.md).

### Calidad

| Indicador | Sprint 1 (5 nov) | Sprint 2 (2 dic) |
|---|---|---|
| Pruebas de backend | 121 aprobadas + 1 fallo esperado | 335 aprobadas, sin fallos esperados |
| Fallo esperado del Sprint 1 (ordeño de un animal no productivo) | Abierto | Resuelto en S2-HT-02 (`test_el_registro_de_ordenos_rechaza_animales_no_productivos`) |
| Pruebas unitarias del frontend | 6 | 10 |
| Pruebas de navegador (demo y respuestas simuladas) | 7 | 13 |
| Pruebas del frontend contra la API real | Manuales | Automatizadas: `frontend/tests/browser/integracion.spec.js` |
| Demo reproducible por HTTP | `scripts/demo_sprint1.py` (7 secciones) | `scripts/demo_sprint2.py --verify` (17 comprobaciones) |

`scripts/demo_sprint1.py` dejó de funcionar con la refactorización #44, porque importa módulos que ya no existen. Para el Sprint 2 se usa `scripts/demo_sprint2.py`.

## 3. Criterios de aceptación y resultados

La Definition of Done es la misma del Sprint 1: criterios comprobados, código integrado, pruebas aprobadas, revisión de otro integrante, documentación actualizada, incremento demostrable y sin defectos críticos. El Product Owner acepta o rechaza cada historia en la demostración.

| Historia | Criterios de aceptación | Evidencia | Pendiente |
|---|---|---|---|
| PB-05 | Búsqueda por arete para los tres roles; historial con estados, salidas, ordeños, responsables, correcciones y anulaciones; auditoría completa solo para el administrador. | `test_consulta_ficha_historial.py`; demo: el propietario lee el historial y recibe 403 en la auditoría; prueba contra la API real. | La búsqueda es por arete o id, no por nombre. |
| PB-06 | Tipo, fecha efectiva y motivo obligatorios; se guarda en ESTADO_ANIMAL; se rechazan animales ya retirados y salidas incompatibles con ordeños vigentes. | `test_salidas_validaciones.py` (25 pruebas, incluido el rollback); demo: salida bloqueada y salida registrada. | — |
| PB-07 | Animal, fecha, turno, litros y observaciones; responsable y fecha tomados de la sesión y del servidor; ordeño y auditoría en una transacción. | `test_ordenos_salidas_api.py`; demo: el operario registra y el cliente no puede fijar el responsable (422). | «Actualizan alertas»: las alertas llegan en el Sprint 3 (PB-16). |
| PB-08 | Valores finitos, no negativos, con dos decimales y descarte ≤ producción; un registro por animal, fecha y turno, aun anulado y ante concurrencia; cero válido; un turno ausente no es cero. | `test_ordenos_pb08_validaciones.py`, `test_integridad_ordenos_salidas.py`; validación también en el formulario. | — |
| PB-09 | Disponible = producción − descarte; solo ordeños vigentes; almacenamiento en centilitros y presentación con dos decimales. | `test_calculos.py`, `test_produccion.py`; totales en la ficha; `GET /produccion/diaria` responde `con_datos = false` cuando no hay ordeños. | El listado general de ordeños con totales por filtro no existe en la API. La pantalla Ordeños lo avisa y remite a la ficha. Se propone llevarlo al Sprint 3 junto a PB-12 y PB-15. |
| PB-10 | Motivo, permisos y versión en cada cambio; auditoría con valores anteriores y nuevos sin cambiar creador ni fecha; cambio, auditoría y recálculo en una sola transacción. | `test_ordenos_salidas_servicios.py`; demo: versión obsoleta (409) y corrección y anulación auditadas. | — |
| HT-02 | Restricciones, claves foráneas, transacciones y auditoría, ahora también en ordeños y salidas. | `test_integridad_ordenos_salidas.py`, `test_migraciones.py`. | — |

Ejecución del 2 de diciembre, sobre una copia limpia de `main`:
- **Backend:** 335 pruebas aprobadas.
- **Frontend:** 10 pruebas unitarias y 13 de navegador aprobadas.
- **Frontend contra la API real:** la prueba de integración pasa.
- **Demo por HTTP:** `scripts/demo_sprint2.py --verify` cumple 17 de 17 comprobaciones.

### Estado del tablero

Están cerradas PB-05 (#8), PB-06 (#9), HT-02 (#22) y las subtareas #45, #46, #47, #49, #52, #53, #55, #56 y #57. Siguen abiertas PB-07 (#10), PB-08 (#11), PB-09 (#12) y PB-10 (#13), porque esperan el cierre de #48, #50, #54 (Franky) y #51 (Juan Diego). El código de #48, #50 y #54 ya está en `main` y pasa las pruebas, así que su responsable puede cerrarlas con la evidencia de la tabla anterior. Para #51, hay que decidir en la revisión si se acepta con los totales en la ficha o si queda abierta hasta que exista el listado general.

## 4. Trazabilidad y reparto

| Integrante | Subtareas | Evidencia de código |
|---|---|---|
| Juan Manuel Alvarez (@juanalvarez6) | #46, #52, #56 y #57; además, las rutas de ordeños y correcciones planificadas en #48 y #54. | PR #58: c9fda13, d718278, 5f4a30b, c2ef204. PR #60: c982708, 4e0665b, d7d50fd, 12b1f8c, 51c52b3, d111c10, f56df71. Refactor #44. |
| Juan Diego (@Juanloaiza25) | #45, #47, #49, #51, #53 y #55; planificación del tablero, contrato e integración. | PR #59: 6ef5685, 6c14053. |
| Franky Marin (@Franky0010) | #48, #50 y #54. | c3776ba (pruebas de PB-08, `test_ordenos_pb08_validaciones.py`, dentro del PR #60). |

**Puntos que el equipo debe explicar en la sustentación:**
- **Autoría distinta a la asignación:** las rutas de #48 y #54, asignadas a Franky, llegaron en commits de Juan Manuel. El equipo debe explicar el cambio de reparto y quién revisó qué.
- **Mensajes sin ID de historia:** varios commits no llevan el ID en el mensaje, como pide la consigna: a95c473 («replace httpx with httpx2»), c3776ba («Add files via upload»), c982708, 4e0665b, d7d50fd y f56df71. Los PR los asocian a sus historias, pero los mensajes no se pueden corregir retroactivamente.
- **Fusión sin revisión registrada:** los PR #58, #59 y #60 se fusionaron sin una revisión aprobada en GitHub. La revisión entre compañeros es parte de la Definition of Done.
- **Dependencia cambiada:** `requirements.txt` reemplazó `httpx` por `httpx2`, un fork publicado por Pydantic que usa el cliente de pruebas. Con él pasan todas las pruebas, pero el cambio no está explicado en ningún PR.

### Enlaces de evidencia

- Repositorio: https://github.com/Franky0010/Sistema-de-Gestion-de-Ganaderia-Lechera
- Tablero: https://github.com/users/Franky0010/projects/2
- Refactorización por capas: https://github.com/Franky0010/Sistema-de-Gestion-de-Ganaderia-Lechera/pull/44
- Backend de ordeños y salidas: https://github.com/Franky0010/Sistema-de-Gestion-de-Ganaderia-Lechera/pull/58
- Frontend del Sprint 2: https://github.com/Franky0010/Sistema-de-Gestion-de-Ganaderia-Lechera/pull/59
- Salidas, cálculos y retiro del PoC: https://github.com/Franky0010/Sistema-de-Gestion-de-Ganaderia-Lechera/pull/60

## 5. Decisiones, imprevistos y cuellos de botella

**Decisiones técnicas:**
- **Centilitros enteros:** se guardan centilitros y no litros decimales, para que los totales no acumulen errores de redondeo.
- **Unicidad que incluye anulados:** un ordeño equivocado se anula y se registra el correcto; animal, fecha y turno no se editan. Así el historial nunca pierde un registro.
- **Salida como operación propia:** no es un estado más, y exige tipo y confirmación porque es definitiva.
- **Total diario derivado:** el total por animal y día se recalcula en la misma transacción que cada cambio, y un día sin ordeños responde «sin datos» en lugar de cero.

**Imprevisto principal:** el frontend se construyó sobre una propuesta de contrato, igual que en el Sprint 1, y el backend implementó rutas y formatos distintos: `/salida` en vez de `/salidas`, `/anular` en vez de `/anulacion`, litros como número, responsable como correo e historial con otra forma. Se detectó al fusionar las ramas en una copia de prueba, antes de llegar a `main`. Se resolvió adaptando el cliente con `adaptador.js`, sin cambiar la API, y se añadió una prueba automatizada del frontend contra la API real para que no se repita.

**Cuellos de botella:**
- **Contrato desalineado:** el contrato se acordó por documento y no con una prueba compartida, el mismo problema que el Sprint 1 identificó con el motivo de desactivación.
- **Subtareas tardías:** las subtareas se crearon a mitad del sprint.
- **Integración el último día:** los PR llegaron casi todos el 1 de diciembre, lo que dejó poco margen para revisión.
- **Demo del Sprint 1 rota:** la refactorización #44 rompió el script de demo del Sprint 1 sin que nadie lo notara, porque no está en la suite de pruebas.

## 6. Sustentación

### Orden de la demostración en vivo

Preparar en una consola: `python scripts/demo_sprint2.py --serve`. En otra: `cd frontend && npm run dev`. Abrir `http://127.0.0.1:5173/ui/`. La contraseña de las tres cuentas es `Demo12345`.

1. **Incremento probado (1 min).** Ejecutar `python scripts/demo_sprint2.py --verify` y mostrar las 17 comprobaciones en verde. Esto respalda que lo que se va a ver funciona contra la API real.
2. **PB-07 y PB-08, como operario (`operario@demo.local`).** Registrar un ordeño de V-004 en la tarde de hoy y mostrar el disponible calculado en vivo. Intentar el mismo turno otra vez y señalar el rechazo junto al campo Turno. Escribir `1,234` litros y señalar el error de decimales.
3. **PB-11.** Mostrar que el operario no ve acciones de corrección ni de salida.
4. **PB-05, PB-09 y PB-10, como administrador (`admin@demo.local`).** Abrir la ficha de V-001 y mostrar los totales vigentes y el historial con la corrección sembrada. Usar «Corregir o anular» en un ordeño: corregir con motivo y luego anular. Mostrar cómo cambian los totales y el historial. Abrir «Auditoría administrativa» y mostrar el antes y el después.
5. **PB-06.** Intentar la salida de V-001 con una fecha anterior a sus ordeños y mostrar el rechazo. Registrar la salida de V-006 con su confirmación, y mostrar que queda fuera del hato con el historial conservado. Abrir V-007 (vendida) como ejemplo de un animal ya retirado.
6. **PB-05, como propietario (`propietario@demo.local`).** Consultar fichas e historial sin acciones ni auditoría.
7. **Pendiente.** Abrir Ordeños y explicar el aviso del listado general, y que se propone para el Sprint 3.

Si no hay tiempo para instalar, la versión de demostración del frontend (`npm run demo`) muestra las mismas pantallas con datos simulados, pero no sustituye la demo contra la API.

### Cómo explicar los cambios

- **Qué se entregó:** seis historias Must del Sprint 2 (34 SP planificados), cinco de ellas completas y PB-09 con su visualización parcial. El incremento se demuestra contra la API real.
- **Por qué cambió la arquitectura:** la refactorización por capas permitió probar las reglas de ordeños sin base de datos y concentrar la integridad en una unidad de trabajo. Ese es el motivo del salto de 121 a 335 pruebas.
- **Qué se corrigió del Sprint 1:** el fallo esperado de ordeños en animales no productivos, el recorte de la salida en PB-04 y el PoC sin sesión, que se retiró.
- **Qué se aprendió:** un contrato en documento no basta. Ahora hay una prueba automatizada del frontend contra la API real y un script de demo que verifica los flujos.

### Preguntas probables y respuesta corta

| Pregunta | Respuesta |
|---|---|
| ¿Por qué no se puede editar la fecha o el turno de un ordeño? | Cambiarlos rompería la unicidad y el historial. Se anula el equivocado y se registra el correcto, y ambos quedan auditados. |
| ¿Cómo evitan duplicados con dos operarios a la vez? | Con la restricción única en la base de datos (animal, fecha y turno). `test_ordenos_pb08_validaciones.py` lo prueba con ocho hilos y con solicitudes HTTP simultáneas: solo se crea un ordeño. |
| ¿Por qué centilitros? | Son enteros, así que la suma es exacta. Se muestran con dos decimales. |
| ¿Qué pasa con un turno que no se ordeñó? | No se registra. El total del día responde «sin datos», no cero (PB-08 y PB-09). |
| ¿Quién puede ver la auditoría? | Solo el administrador. El servidor responde 403 a los demás, no solo la interfaz. |
| ¿Qué falta? | El listado general de ordeños con totales por filtro, las alertas (Sprint 3), la evidencia de despliegue HTTPS y la documentación interna del código en inglés. |

### Antes de sustentar

- Confirmar el Sprint Goal y los nombres académicos.
- Cerrar o justificar #48, #50, #54 y #51 en el tablero.
- Guardar un corte del tablero con fecha real en `docs/evidencia/`.
- Instalar desde una copia limpia, ejecutar `--verify` y probar los tres roles en el navegador.
- Asegurar la asistencia de todo el equipo. La aceptación del Product Owner se registra durante la sesión.

### Para la Nota 3

- **Sprint 3:** PB-12 a PB-17 y HT-03, más el listado general de ordeños con totales.
- **Capacidad:** registrar la capacidad individual antes de empezar.
- **Contrato:** acordarlo con una prueba compartida antes de implementar.
- **Revisión:** exigir una revisión aprobada en cada PR.
- **Trazabilidad:** incluir el ID de historia en cada commit.
- **Demo:** llevar `demo_sprint2.py --verify` a la integración continua o a la suite.
- **Pendientes del Sprint 1 que siguen abiertos:** la evidencia de HTTPS y la documentación interna en inglés.
