# Frontend

Frontend de los sprints 1 y 2. HTML, Tailwind CSS compilado y JavaScript modular. Sin framework adicional. Vite se usa para desarrollo y compilación; Node 22.12+ recomendado.

## Ejecutar la demostración

Desde PowerShell:

```powershell
cd "C:\Users\juand\Documents\LabSoft\Sistema-de-Gestion-de-Ganaderia-Lechera\frontend"
npm ci
npm run demo
```

Abrir `http://127.0.0.1:5173/ui/`. En el acceso, seleccionar Administrador, Operario o Propietario para completar las credenciales; pulsar Iniciar sesión. La contraseña de todas las cuentas de muestra es `Demo12345`.

La demo incluye ordeños sintéticos de los últimos 14 días para V-001, V-003, V-004 y V-007, con un turno sin registrar a propósito (V-007), un ordeño corregido (V-001) y uno anulado (V-003). La tarde de hoy queda libre para probar el registro.

**Demo aislada:** registros ficticios en memoria, sin llamadas al backend y sin persistencia. Recargar reinicia los cambios y la sesión. No introducir contraseñas ni datos personales reales. La cuenta `inactivo@demo.local` permite probar el error de cuenta inactiva.

## Conectar el backend

```powershell
npm run dev
```

El cliente usa `/api/v1` y Vite redirige `/api` a `http://127.0.0.1:8000`. Sesión y usuarios están implementados e integrados según el [contrato](../docs/contrato-api-sprint1.md). También están disponibles el listado, registro y cambios de estado de animales. La desactivación de usuarios solicita un motivo conforme al contrato. Para crear el administrador y configurar el origen permitido, seguir las [instrucciones del README principal](../README.md#instalación-y-ejecución). El cliente conserva los errores de la API para que puedan corregirse.

### Sprint 2 con el backend real

El cliente usa las rutas de la rama `feature/s2-ht-02-ordenos`, descritas en el [contrato del Sprint 2](../docs/contrato-api-sprint2.md). `src/adaptador.js` traduce sus respuestas a la forma que usan las vistas y la demo: litros numéricos a texto con dos decimales, el correo del responsable, `animal_id` al arete y el nombre, y los eventos del historial a títulos legibles. El cliente envía los litros como texto (`"12.50"`).

Falta `GET /ordenos` con totales (#52). Hasta entonces, en `npm run dev` la pantalla Ordeños avisa que el listado no está disponible y remite a la ficha de cada animal; «Pendientes del turno» muestra el mismo aviso. Tras registrar o corregir un ordeño se abre la ficha del animal, donde están sus totales, el historial y el enlace «Corregir o anular» (administrador).

Para probar contra la API real: `INTEGRACION_URL=http://127.0.0.1:5173/ui/ INTEGRACION_EMAIL=... INTEGRACION_PASSWORD=... npx playwright test integracion`.

### Reparto para integrar (Sprint 1)

- Franky Marin (@Franky0010): CSRF/sesión/login/logout, listado/detalle/alta/edición de usuarios, autorización por rol.
- Juan Manuel Alvarez (@juanalvarez6): listado/detalle/registro de animales, cambios de estado, versión y auditoría transaccional.
- Juanloaiza25: las cinco pantallas, consumo de API, validaciones visuales, errores, adaptación móvil y pruebas del navegador.

Los permisos en el navegador solo controlan la experiencia. La protección real, expiración, auditoría y reglas de integridad pertenecen al servidor.

## Flujos y rutas del cliente

| Ruta hash | Uso |
|---|---|
| `#/login` | Acceso, errores y credenciales demo solo en modo demo |
| `#/animales` | Lista, búsqueda, filtro de estado y paginación |
| `#/animales/nuevo` | Registro, nacimiento o edad estimada en meses |
| `#/animales/{id}/estado` | Fecha, motivo, estado y control de versión |
| `#/animales/{id}` | Ficha: datos, totales vigentes, historial filtrable con «Corregir o anular» y auditoría (administrador) |
| `#/animales/{id}/salida` | Salida del hato: tipo, fecha efectiva, motivo y confirmación (administrador) |
| `#/ordenos` | Ordeños por fecha, animal y turno; totales sin anulados; anular y reactivar (administrador) |
| `#/ordenos/nuevo` | Registro con disponible en vivo, pendientes del turno y «Guardar y registrar otro» (operario y administrador) |
| `#/ordenos/{id}/corregir` | Corrección de cantidades con motivo y versión (administrador) |
| `#/usuarios` | Listado y desactivación con confirmación |
| `#/usuarios/nuevo` | Creación de cuenta con rol |
| `#/usuarios/{id}/editar` | Edición de datos y rol |

Cambiar estado, registrar salidas, crear animales, corregir o anular ordeños y administrar usuarios requiere Administrador. El Operario registra ordeños. Los tres roles consultan animales, fichas, historial y ordeños. No se muestran botones para módulos futuros que aún no funcionan (reportes y alertas).

Un ordeño duplicado (409 `ORDENO_DUPLICADO`) muestra un enlace al registro existente. Animal, fecha y turno no se corrigen: el registro equivocado se anula y se registra el correcto. La salida del hato pide confirmación porque es definitiva.

Un error 401 en una operación privada limpia la pantalla y vuelve al login. Los 403 se muestran como falta de permiso; errores por campo conservan los valores para corregirlos. No hay reintentos automáticos de escritura ni autenticación en localStorage.

## Validación

```powershell
npm test
npm run test:e2e
npm run build
```

Playwright usa Chrome o Edge instalados en Windows, `/usr/bin/google-chrome` en Linux o el navegador indicado en `CHROME_PATH`; si no hay ninguno, instalar Chromium con `npx playwright install chromium`. Los tests levantan una demo en 5173 y la variante API en 5174. Las pruebas API del navegador interceptan respuestas según el contrato: **no son pruebas del backend real**. Las capturas quedan en `.impeccable/review/` en la raíz del repositorio, ignoradas por Git.

El rediseño se comprobó con capturas en 320, 390, 768, 1280 y 1440 px; las pantallas del Sprint 2, en 320, 390, 768 y 1440 px. Se corrigieron el texto del selector de edad en móvil y la distribución de acciones en tablet. Los SVG oficiales de Google Material Symbols se sirven desde los assets locales.

## Producción

`npm run build` genera `dist/` con base `/ui/`. El modo demo no está incluido en esa compilación. Servir `dist` en `/ui/` junto con `/api/v1` bajo el mismo origen HTTPS. Las rutas del cliente usan hash y no requieren reescrituras por ruta.

Una vez implementadas las rutas API, el backend puede añadir, al final de su configuración, un montaje estático (no se modifica el PoC en esta entrega):

```python
from pathlib import Path
from fastapi.staticfiles import StaticFiles

ui = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if ui.exists():
    app.mount("/ui", StaticFiles(directory=ui, html=True), name="ui")
```

HTTPS, cookies seguras, protección CSRF, cabeceras de seguridad y almacenamiento persistente deben configurarse en el servidor. Esta entrega no prepara un despliegue público ni implementa el backend pendiente.

## Límites del avance

Las subtareas #26, #28, #32 y #34 tienen comprobaciones con la API real. Las del Sprint 2 #45, #47, #49, #53 y #55 se comprobaron contra el backend real de `feature/s2-ht-02-ordenos`. #51 queda abierta hasta que exista `GET /ordenos` con totales (#52). El informe de [Sprint Review 1](../docs/sprint-review-1.md) detalla límites, revisión pendiente y diferencias entre el estado del tablero y el cierre completo de las historias.
