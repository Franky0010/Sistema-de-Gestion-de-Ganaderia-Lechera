# Sistema de Gestión de Ganadería Lechera

Proyecto académico de **IS873 — Laboratorio de Software**, Universidad Tecnológica de Pereira.

Aplicación web propuesta para centralizar la información de los animales, registrar ordeños y facilitar el seguimiento de la producción de una finca lechera. Busca reemplazar la consolidación manual de cuadernos y hojas de cálculo por registros consistentes, permisos por rol, historial e indicadores verificables.

**Estado actual:** Sprint 2 integrado en `main` (2 de diciembre de 2026, PR #58, #59 y #60). Sobre el Sprint 1 (acceso, usuarios, animales y estados) se añadieron el registro de ordeños por turno con validaciones, la corrección, anulación y reactivación con motivo y versión, la salida del rebaño y la ficha del animal con totales, historial y auditoría. Todo funciona contra la API real: `scripts/demo_sprint2.py --verify` hace 17 comprobaciones por HTTP. **Falta el listado general de ordeños con totales por filtro**: hasta que exista, la pantalla Ordeños lo indica y los totales están en la ficha de cada animal. Ver [Sprint Review 2](docs/sprint-review-2.md).

El diseño combina acceso con paisaje y formulario, navegación lateral carbón y tablas compactas. Usa SVG locales de Google Material Symbols. Las pantallas del Sprint 2 se revisaron en anchos de 320, 390, 768 y 1440 px.

Para probar la interfaz: `cd frontend`, `npm ci`, `npm run demo`; abrir `http://127.0.0.1:5173/ui/`. Ver [guía del frontend](frontend/README.md) y los contratos API del [Sprint 1](docs/contrato-api-sprint1.md) y del [Sprint 2](docs/contrato-api-sprint2.md).

La revisión del Sprint 2 está en [docs/sprint-review-2.md](docs/sprint-review-2.md): planificación, cambios frente al Sprint 1, criterios de aceptación, trazabilidad y guion de sustentación. Su demo reproducible es [scripts/demo_sprint2.py](scripts/demo_sprint2.py).

La entrega de Nota 2 (Sprint 1) incluye el [informe consolidado](docs/sprint-review-1.md) ([PDF](docs/sprint-review-1.pdf)), el [guion de demostración](docs/demo-sprint1.md) y el [corte del tablero](docs/evidencia/tablero-2026-11-05.csv). Su script, `scripts/demo_sprint1.py`, dejó de funcionar con la refactorización por capas (#44) y se conserva solo como referencia.

## Índice

- [Documentación](#documentación)
- [Problema y objetivo](#problema-y-objetivo)
- [Alcance del MVP](#alcance-del-mvp)
- [Roles](#roles)
- [Reglas de negocio](#reglas-de-negocio)
- [Arquitectura y tecnologías](#arquitectura-y-tecnologías)
- [Estructura del repositorio](#estructura-del-repositorio)
- [Instalación y ejecución](#instalación-y-ejecución)
- [API disponible](#api-disponible)
- [Pruebas](#pruebas)
- [Plan de trabajo](#plan-de-trabajo)
- [Calidad y criterios de entrega](#calidad-y-criterios-de-entrega)
- [Trabajo en equipo](#trabajo-en-equipo)
- [Autores](#autores)

## Documentación

| Documento                                                | Contenido                                                                                                                                 |
| -------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| [Planteamiento y diseño](docs/planteamiento-y-diseno.md) | Problema, objetivos, RF01–RF13, RNF01–RNF10, casos de uso, arquitectura, modelo de datos y mockups.                                       |
| [Product Backlog](docs/product-backlog.md)               | 17 historias funcionales y 5 historias técnicas, criterios de aceptación, prioridades, estimaciones, dependencias y propuesta de sprints. |
| [Prueba de concepto](docs/POC.md)                        | Riesgo técnico evaluado, procedimiento, resultados y limitaciones de concurrencia y atomicidad.                                           |
| [Frontend](frontend/README.md)                           | Demo, rutas, pruebas y compilación.                                                                                                       |
| [Contrato de API](docs/contrato-api-sprint1.md)          | Endpoints y responsables de implementación.                                                                                               |
| [Contrato de API Sprint 2](docs/contrato-api-sprint2.md) | Rutas reales de ordeños, salidas, ficha e historial; formatos que traduce el cliente y pendientes.                                        |
| [Sprint Review 1](docs/sprint-review-1.md)               | Planificación, criterios, resultados y trazabilidad del Sprint 1.                                                                         |
| [Sprint Review 2](docs/sprint-review-2.md)               | Cambios frente al Sprint 1, criterios, evidencia, trazabilidad y guion de sustentación del Sprint 2.                                       |
| [Backend de acceso](docs/backend-acceso.md)              | Sesiones, usuarios y configuración.                                                                                                       |
| [Sistema visual](DESIGN.md)                              | Diseño aprobado, componentes y adaptación móvil.                                                                                          |

Las versiones Markdown se pueden leer directamente en GitHub e incluyen índices navegables y las imágenes del diseño. Los archivos Word se conservan tal como fueron entregados y están enlazados al inicio de cada documento para su descarga. El planteamiento todavía describe la ejecución del PoC como pendiente; el código y su informe reflejan el avance posterior. Las estimaciones y la distribución de sprints del backlog son propuestas sujetas a refinamiento.

## Problema y objetivo

Los registros dispersos dificultan consultar el historial de cada animal, consolidar producción por período, identificar errores de captura y saber quién modificó un dato. Las necesidades descritas se validarán con usuarios de la finca; no se presentan entrevistas ni pérdidas económicas verificadas como hechos.

El objetivo es desarrollar, probar y desplegar una aplicación que permita registrar, validar y consultar información productiva de una sola finca, con trazabilidad y alertas internas para apoyar la revisión de variaciones.

## Alcance del MVP

El MVP contempla captura manual en línea y dos turnos diarios: mañana y tarde. Todos los requisitos funcionales son **Must**; los requisitos no funcionales también forman parte de la aceptación.

| Requisito | Funcionalidad prevista                                                   | Estado actual                                                                                    |
| --------- | ------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------ |
| RF01      | Cuentas, acceso con correo y contraseña, cierre y expiración de sesión.  | Implementado e integrado con el frontend; revisión del equipo pendiente.                         |
| RF02      | Registro de animales, identificación única y estados con fecha efectiva. | Registro, listado, cambios de estado y salida del hato integrados (PB-03, PB-04, PB-06).          |
| RF03      | Consulta de ficha e historial del animal.                                | Integrado: ficha, historial filtrable y auditoría solo para el administrador (#55, #56).         |
| RF04      | Registro de producción y descarte por animal, fecha y turno.             | Integrado con `POST /api/v1/ordenos` (#47, #48).                                                 |
| RF05      | Validación de cantidades, fechas, estados y duplicados concurrentes.     | Validación en el cliente y en el servidor, incluidos duplicados y estado productivo (#49, #50).   |
| RF06      | Totales de producción, descarte y volumen disponible.                    | Implementado por animal (ficha y total diario). Falta el listado general con totales por filtro (Sprint 3). |
| RF07      | Consultas por animal y período y comparación entre períodos.             | Pendiente.                                                                                       |
| RF08      | Promedio diario y cobertura de turnos.                                   | Pendiente.                                                                                       |
| RF09      | Reportes filtrados dentro de la aplicación.                              | Pendiente.                                                                                       |
| RF10      | Corrección, anulación y reactivación con motivo y control de versión.    | Integrado, con motivo, versión y auditoría (#53, #54).                                           |
| RF11      | Autorización en el servidor según el rol vigente.                        | Aplicada en todas las rutas de `/api/v1`, incluidos ordeños, correcciones, salidas y auditoría.   |
| RF12      | Salidas del rebaño conservando el historial.                             | Integrado: tipo, fecha, motivo y confirmación; bloquea salidas con ordeños posteriores (#45, #46). |
| RF13      | Alertas internas por disminución de producción y umbral configurable.    | Pendiente.                                                                                       |

### Ampliaciones y exclusiones

Los filtros combinados por varios animales y estado son **Should**. Exportación PDF/CSV, sanidad, reproducción, alimentación, lotes y recordatorios son posibles ampliaciones **Could**, posteriores a los Must.

Quedan fuera de esta entrega sensores, funcionamiento sin conexión, múltiples fincas, contabilidad, facturación, predicciones y diagnósticos o prescripciones automáticas. El rol Veterinario se contempla para futuras ampliaciones.

## Roles

Estos permisos describen el objetivo del MVP. El servidor aplica los permisos en cada ruta de `/api/v1`; la interfaz solo oculta las acciones no permitidas.

| Rol           | Permisos previstos                                                                                                       |
| ------------- | ------------------------------------------------------------------------------------------------------------------------ |
| Administrador | Gestionar cuentas, animales, estados y salidas; registrar y corregir ordeños; configurar umbrales y consultar auditoría. |
| Operario      | Registrar ordeños y consultar información.                                                                               |
| Propietario   | Consultar información, reportes e indicadores.                                                                           |

La API debe verificar permisos en cada operación. La sesión se invalidará al cerrar sesión, desactivar la cuenta o superar 30 minutos de inactividad.

## Reglas de negocio

- **Identificación:** arete único normalizado sin espacios extremos y sin distinguir mayúsculas; no se reutiliza al salir un animal del hato.
- **Estados:** en producción, seco, no productivo y fuera del hato. Los cambios conservan fecha efectiva, motivo e historial.
- **Registro:** clave única por animal, fecha y turno, incluidos registros anulados. El responsable se obtendrá de la sesión autenticada en el MVP.
- **Cantidades:** producción y descarte finitos, no negativos y con hasta dos decimales; descarte no supera producción. Se almacenan como centilitros enteros.
- **Disponibilidad:** producción menos descarte. Los acumulados excluyen ordeños anulados.
- **Datos incompletos:** cero litros es válido; un turno ausente no equivale a cero.
- **Promedio diario:** producción del día dividida entre animales distintos con al menos un ordeño vigente; se informa la cobertura de ambos turnos.
- **Comparación:** períodos de igual duración y mismos filtros. Variación = (total actual − total previo) / total previo × 100; con referencia cero se muestra «No calculable».
- **Trazabilidad:** correcciones, anulaciones y reactivaciones exigen motivo y versión; no alteran creador ni fecha original. Datos, auditoría y efectos asociados deben confirmarse o revertirse juntos.
- **Salidas:** venta, muerte, descarte, robo o traslado, registradas en ESTADO_ANIMAL con fecha efectiva y motivo.
- **Tiempo:** fechas de negocio en America/Bogota e instantes de auditoría en UTC, según el diseño del MVP.

### Alertas de producción previstas

RF13 compara la producción diaria, sin restar descarte, con el promedio de los siete días calendario inmediatamente anteriores. Los ocho días deben tener ambos turnos y pertenecer a un intervalo continuo en producción.

Disminución = (promedio previo − producción del día) / promedio previo × 100. El umbral inicial es 20 %; solo el administrador podrá modificarlo, con vigencia desde el día siguiente y conservación de su historial.

Se prevé una alerta por animal y fecha si la disminución alcanza el umbral. Los turnos faltantes se informan como «Datos incompletos»; una referencia cero o cambio de estado, como «No evaluable». Los cambios de ordeños recalculan el día afectado y hasta siete fechas posteriores con el umbral histórico aplicable. Las alertas apoyan la revisión y no constituyen diagnósticos.

## Arquitectura y tecnologías

El diseño propone una aplicación cliente-servidor con API REST y persistencia en el servidor.

| Componente     | Tecnología                               | Situación                                                                      |
| -------------- | ---------------------------------------- | ------------------------------------------------------------------------------ |
| Interfaz       | HTML, Tailwind CSS y JavaScript con Vite | Sprints 1 y 2 integrados con la API; falta el listado general de ordeños.      |
| API            | Python y FastAPI                         | `/api/v1`: sesión, usuarios, animales, ordeños, salidas, producción diaria.     |
| Validación     | Pydantic y servicios de negocio          | Reglas de negocio en `services/`, probadas también sin base de datos.          |
| Persistencia   | SQLAlchemy y SQLite                      | Repositorios y unidad de trabajo; restricciones, triggers y migraciones.       |
| Servidor local | Uvicorn                                  | Disponible mediante las dependencias.                                          |
| Pruebas        | pytest, httpx2, Node y Playwright        | Backend, cliente, navegador e integración contra la API real.                  |

La API está organizada en capas desde la refactorización #44: rutas y esquemas (`api/`, `schemas/`), servicios de negocio (`services/`) que dependen de interfaces (`services/puertos.py`), y repositorios SQLAlchemy (`repositories/`) que comparten una transacción mediante una unidad de trabajo. Los servicios se prueban también con una unidad de trabajo en memoria (`tests/memoria.py`).

El modelo completo contempla usuarios, animales, estados, ordeños, auditoría e información para alertas y umbrales. El código actual define Usuario, Sesion, Animal, EstadoAnimal, Ordeno, SalidaAnimal, ProduccionDiaria y Auditoria. Los litros se guardan como centilitros enteros.

SQLite utiliza claves foráneas, WAL y espera acotada ante bloqueos. PostgreSQL se evaluará si las pruebas de carga evidencian limitaciones. El despliegue del MVP deberá incorporar HTTPS, secretos fuera del repositorio, almacenamiento persistente y respaldo/restauración documentados.

## Estructura del repositorio

```text
.
├── app/
│   ├── __init__.py
│   ├── main.py                        # Composición: crea FastAPI, errores, routers y arranque
│   ├── api/                           # Capa HTTP (no contiene reglas de negocio)
│   │   ├── cookies.py                 # Cookies de sesión y CSRF
│   │   ├── manejadores_errores.py     # Formato de error {"error": {code, message, fields}}
│   │   ├── dependencias/
│   │   │   ├── autorizacion.py        # Sesión requerida y permisos por rol
│   │   │   ├── unidad_de_trabajo.py   # Raíz de composición: elige la persistencia (get_uow)
│   │   │   └── verificacion_csrf.py   # Origen de la solicitud y token CSRF
│   │   ├── v1/                        # API versionada /api/v1
│   │   │   ├── router.py              # Agrupa los routers bajo /api/v1
│   │   │   ├── auth.py                # Login, logout, CSRF y sesión
│   │   │   ├── usuarios.py            # Administración de cuentas
│   │   │   ├── animales.py            # Animales, estados, salida, ficha, historial y auditoría del animal
│   │   │   ├── ordenos.py             # Registro, consulta, corrección, anulación y reactivación
│   │   │   ├── produccion.py          # Total diario por animal (PB-09)
│   │   │   └── auditoria.py           # Consulta de auditoría
│   ├── services/                      # Reglas de negocio (no conocen HTTP)
│   │   ├── puertos.py                 # Interfaces de persistencia que necesitan los servicios
│   │   ├── auth.py                    # Abrir, validar y revocar sesiones
│   │   ├── auditoria.py               # Registro y consulta de auditoría
│   │   ├── ordenos.py                 # Registro y validación de ordeños
│   │   ├── correcciones.py            # Corregir, anular y reactivar con motivo y versión
│   │   ├── salidas.py                 # Salida del hato (tipo, fecha efectiva, motivo)
│   │   ├── calculos.py                # Centilitros, litros y disponible (regla única)
│   │   ├── produccion.py              # Total diario derivado de los ordeños vigentes
│   │   ├── usuarios/
│   │   │   ├── comandos.py            # Crear y actualizar cuentas (+ auditoría, correo único)
│   │   │   ├── consultas.py           # Listado paginado y consulta por id
│   │   │   └── validaciones.py        # Validación y normalización de datos
│   │   └── animales/
│   │       ├── comandos.py            # Alta y cambio de estado
│   │       ├── consultas.py           # Listado e historial de estados
│   │       ├── historial.py           # Búsqueda, ficha, historial unificado y auditoría del animal
│   │       ├── fechas.py              # Fecha de negocio de la finca
│   │       ├── serializadores.py      # Representación pública y snapshots
│   │       └── validaciones.py        # Reglas del alta de un animal
│   ├── repositories/                  # Persistencia con SQLAlchemy (implementa los puertos)
│   │   ├── unidad_de_trabajo.py       # Una transacción compartida por todos los repositorios
│   │   ├── traduccion_errores.py      # Errores del driver -> excepciones de dominio
│   │   ├── usuarios.py
│   │   ├── sesiones.py
│   │   ├── animales.py
│   │   ├── estados.py
│   │   ├── ordenos.py
│   │   ├── salidas.py
│   │   ├── produccion.py
│   │   └── auditoria.py
│   ├── schemas/                       # Contratos de entrada/salida (Pydantic)
│   │   ├── auth.py
│   │   ├── usuarios.py
│   │   ├── animales.py
│   │   └── ordenos.py
│   ├── models/                        # Modelos de datos SQLAlchemy
│   │   ├── base.py
│   │   ├── usuario.py
│   │   ├── sesion.py
│   │   ├── animal.py
│   │   ├── estado_animal.py
│   │   ├── ordeno.py
│   │   ├── salida_animal.py
│   │   ├── produccion_diaria.py
│   │   └── auditoria.py
│   ├── db/                            # Acceso a datos
│   │   ├── database.py                # Engine SQLite, PRAGMA y fábrica de sesiones
│   │   ├── session.py                 # Engine global y get_session
│   │   ├── inicializacion.py          # Migración, tablas y triggers al arrancar
│   │   ├── migraciones.py             # Migración del esquema de `animal` y `ordeno`
│   │   ├── triggers.py                # Auditoría, historial, ordeños y salidas protegidos
│   │   └── respaldo.py                # Respaldo y restauración
│   ├── core/                          # Núcleo transversal (no depende de otras capas)
│   │   ├── excepciones.py             # ErrorApi, ErrorIntegridad, BaseDeDatosOcupada
│   │   ├── reloj.py
│   │   └── seguridad/                 # Contraseñas, tokens, CSRF y límite de intentos
│   │       ├── constantes.py
│   │       ├── contrasenas.py
│   │       ├── tokens.py
│   │       ├── csrf.py
│   │       └── limitador.py
│   └── cli/                           # Comandos: python -m app.cli.<comando>
│       ├── crear_admin.py             # Crea el primer administrador
│       └── respaldo.py                # Respaldo y restauración desde consola
├── frontend/                          # Vite, HTML, Tailwind CSS y JavaScript
│   ├── src/views.js                   # Pantallas y formularios del Sprint 1, navegación y componentes
│   ├── src/views-ordenos.js           # Ordeños: registro, corrección y listado (Sprint 2)
│   ├── src/views-ficha.js             # Ficha, historial, auditoría y salida del animal (Sprint 2)
│   ├── src/main.js                    # Rutas hash, formularios y diálogos
│   ├── src/domain.js                  # Validaciones del cliente, litros y formatos
│   ├── src/adaptador.js               # Traduce respuestas de la API del Sprint 2 a la forma de las vistas
│   ├── src/demo.js                    # API simulada en memoria (solo `npm run demo`)
│   ├── src/styles.css                 # Diseño adaptable
│   ├── src/api.js                     # Cliente de /api/v1
│   ├── src/assets/                    # Paisaje e iconos locales
│   └── tests/                         # Unitarias, navegador (demo) e integración con la API real
├── docs/
│   ├── contrato-api-sprint1.md
│   ├── contrato-api-sprint2.md        # Rutas del Sprint 2 y pendientes
│   ├── sprint-review-1.md
│   ├── sprint-review-2.md             # Revisión y sustentación del Sprint 2
│   ├── backend-acceso.md
│   ├── assets/planteamiento-y-diseno/ # Diagramas y mockups
│   ├── POC.md
│   ├── planteamiento-y-diseno.md
│   ├── planteamiento-y-diseno.docx
│   ├── product-backlog.md
│   └── product-backlog.docx
├── scripts/
│   ├── demo_sprint1.py                # Demo del Sprint 1 (no funciona desde la refactorización #44)
│   └── demo_sprint2.py                # Demo reproducible del Sprint 2: --verify y --serve
├── tests/
│   ├── __init__.py
│   ├── conftest.py                    # BD temporal, un usuario por rol, reloj y cliente HTTPS
│   ├── memoria.py                     # Unidad de trabajo en memoria (servicios sin BD)
│   ├── test_auth.py
│   ├── test_seguridad.py
│   ├── test_usuarios.py
│   ├── test_animales.py
│   ├── test_integridad.py
│   ├── test_migraciones.py
│   ├── test_servicios_sin_bd.py
│   ├── test_ordenos_salidas_api.py           # Rutas de ordeños y salida
│   ├── test_ordenos_salidas_servicios.py     # Reglas de ordeños, correcciones y salidas
│   ├── test_ordenos_pb08_validaciones.py     # Cantidades y duplicados, incluso concurrentes
│   ├── test_integridad_ordenos_salidas.py    # Restricciones y triggers nuevos
│   ├── test_salidas_validaciones.py          # Rechazos y rollback de la salida
│   ├── test_consulta_ficha_historial.py      # Ficha, historial y auditoría por rol
│   ├── test_calculos.py                      # Centilitros, redondeo y disponible
│   └── test_produccion.py                    # Total diario y ordeños anulados
├── DESIGN.md                          # Sistema visual
├── PRODUCT.md
├── .gitignore
├── pytest.ini
├── requirements.txt                   # Dependencias fijadas
└── README.md
```

## Instalación y ejecución

Estas instrucciones permiten ejecutar el frontend con la API y una base SQLite local.

### Requisitos

- Git.
- Python 3.11 o posterior; la integración se verificó en Windows con Python 3.11.
- Node.js 22.12 o posterior y npm.
- Acceso a Internet para instalar dependencias.

```bash
git clone https://github.com/Franky0010/Sistema-de-Gestion-de-Ganaderia-Lechera.git
cd Sistema-de-Gestion-de-Ganaderia-Lechera
python -m venv .venv
```

Windows PowerShell, sin necesidad de activar scripts:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:POC_DATABASE_URL = 'sqlite:///login-pruebas.db'
$env:POC_ORIGENES_PERMITIDOS = 'http://localhost:5187,http://127.0.0.1:5187,http://localhost:5173,http://127.0.0.1:5173'
.\.venv\Scripts\python.exe -m app.cli.crear_admin --email admin@finca.co --nombre 'Admin de prueba'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Linux o macOS:

```bash
.venv/bin/python -m pip install -r requirements.txt
export POC_DATABASE_URL=sqlite:///login-pruebas.db
export POC_ORIGENES_PERMITIDOS=http://localhost:5187,http://127.0.0.1:5187,http://localhost:5173,http://127.0.0.1:5173
.venv/bin/python -m app.cli.crear_admin --email admin@finca.co --nombre 'Admin de prueba'
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

La contraseña se solicita por consola (8 a 128 caracteres). Crear el administrador es un paso inicial; en arranques posteriores se reutiliza la cuenta. El entorno virtual dentro del repositorio evita la redirección de AppData de Python de Microsoft Store.

En otra terminal, desde la raíz del repositorio:

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev -- --host localhost --port 5187
```

En Linux/macOS usar `npm` en lugar de `npm.cmd`. Abrir [el frontend](http://localhost:5187/ui/) y entrar con la cuenta creada. Vite redirige `/api` a `http://127.0.0.1:8000`.

Si el login devuelve `403` con «Origen de la solicitud no permitido», comprobar que la dirección del navegador (protocolo, host y puerto) esté en `POC_ORIGENES_PERMITIDOS`. La configuración local anterior admite `localhost` y `127.0.0.1` en los puertos 5173 y 5187. Después de cambiarla, reiniciar Uvicorn desde esa misma terminal y recargar el frontend. No desactivar la validación CSRF. Un `401` de `/auth/session` antes de iniciar sesión es normal. En despliegues, configurar únicamente los orígenes reales autorizados.

Después del acceso se abre Animales con búsqueda por arete y filtro de estado. Cada arete abre la ficha del animal (totales, historial y, para el administrador, auditoría y «Corregir o anular»). Ordeños permite registrar ordeños; Usuarios permite crear, editar y desactivar cuentas.

**Demo con datos sembrados:** `python scripts/demo_sprint2.py --serve` crea una base temporal con los tres roles (`admin@demo.local`, `operario@demo.local`, `propietario@demo.local`, contraseña `Demo12345`), siete animales, ordeños de seis días, una corrección, una anulación y una salida, y sirve la API en el puerto 8000. Luego, en `frontend/`, ejecutar `npm run dev` y abrir `http://127.0.0.1:5173/ui/`. `--verify` hace las mismas comprobaciones por HTTP sin abrir el navegador.

También están disponibles [Swagger UI](http://127.0.0.1:8000/docs) y [OpenAPI JSON](http://127.0.0.1:8000/openapi.json).

### Base de datos

Al iniciar la API se crean las tablas si no existen. Por defecto usa `poc.db` en el directorio de ejecución. Configurar `POC_DATABASE_URL` antes de arrancar permite elegir otro archivo SQLite:

```powershell
$env:POC_DATABASE_URL = "sqlite:///poc-local.db"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

```bash
POC_DATABASE_URL=sqlite:///poc-local.db .venv/bin/python -m uvicorn app.main:app --reload
```

Los comandos de inicio anteriores utilizan `login-pruebas.db`, conservando las cuentas entre arranques. Cada integrante tiene su propia base local. Al arrancar, `app/db/migraciones.py` reconstruye `animal` y `ordeno` si les faltan las restricciones nuevas, y se crean las tablas que no existan. Antes de probar con una base valiosa, hacer un respaldo con `python -m app.cli.respaldo`. Git ignora las bases locales, los entornos virtuales y cualquier carpeta `.impeccable/`.

La configuración es específica de SQLite; cambiar la URL no implementa por sí solo compatibilidad con PostgreSQL.

## API disponible

| Método | Ruta                                  | Uso                                                                   |
| ------ | ------------------------------------- | --------------------------------------------------------------------- |
| GET    | /api/v1/auth/csrf                     | Obtener token CSRF para escrituras.                                   |
| GET    | /api/v1/auth/session                  | Consultar el usuario de la sesión vigente.                            |
| POST   | /api/v1/auth/login                    | Iniciar sesión mediante cookie.                                       |
| POST   | /api/v1/auth/logout                   | Revocar sesión y borrar cookie.                                       |
| GET    | /api/v1/usuarios                      | Lista paginada y búsqueda (Administrador).                            |
| GET    | /api/v1/usuarios/{id}                 | Consultar una cuenta (Administrador).                                 |
| POST   | /api/v1/usuarios                      | Crear una cuenta (Administrador).                                     |
| PATCH  | /api/v1/usuarios/{id}                 | Editar datos, rol o estado activo (Administrador).                    |
| GET    | /api/v1/animales                      | Lista paginada; búsqueda por arete o id (`q`).                        |
| POST   | /api/v1/animales                      | Registro completo (Administrador).                                    |
| GET    | /api/v1/animales/{id}                 | Consultar animal.                                                     |
| GET    | /api/v1/animales/{id}/estados         | Historial de estados paginado.                                        |
| POST   | /api/v1/animales/{id}/estados         | Cambiar estado con fecha, motivo y versión (Administrador).           |
| POST   | /api/v1/animales/{id}/salida          | Salida del hato con tipo, fecha, motivo y versión (Administrador).    |
| GET    | /api/v1/animales/{id}/ficha           | Datos, salida y totales vigentes del animal.                          |
| GET    | /api/v1/animales/{id}/historial       | Estados, salida, ordeños, correcciones y anulaciones; filtro `tipo`.  |
| GET    | /api/v1/animales/{id}/auditoria       | Auditoría completa del animal (Administrador).                        |
| POST   | /api/v1/ordenos                       | Registrar un ordeño (Administrador y Operario).                       |
| GET    | /api/v1/ordenos/{id}                  | Consultar un ordeño.                                                  |
| PATCH  | /api/v1/ordenos/{id}                  | Corregir cantidades con motivo y versión (Administrador).             |
| POST   | /api/v1/ordenos/{id}/anular           | Anular con motivo y versión (Administrador).                          |
| POST   | /api/v1/ordenos/{id}/reactivar        | Reactivar con motivo y versión (Administrador).                       |
| GET    | /api/v1/produccion/diaria             | Producción, descarte y disponible de un animal en un día.             |
| GET    | /api/v1/auditoria                     | Consultar auditoría (Administrador).                                  |
| GET    | /docs                                 | Documentación interactiva.                                            |
| GET    | /openapi.json                         | Esquema OpenAPI.                                                      |

Las escrituras requieren `X-CSRF-Token`; el frontend lo obtiene antes de cada envío. Los contratos del [Sprint 1](docs/contrato-api-sprint1.md) y del [Sprint 2](docs/contrato-api-sprint2.md) detallan entradas, respuestas y errores. Las rutas sin versionar del PoC (`POST /animales`, `POST /ordenos` con `X-Usuario`) se retiraron en el PR #60; su historia está en [docs/POC.md](docs/POC.md).

| Código | Significado                                                                                  |
| ------ | -------------------------------------------------------------------------------------------- |
| 401    | Sin sesión o sesión vencida.                                                                 |
| 403    | Rol sin permiso, cuenta inactiva u origen no permitido.                                      |
| 404    | Recurso inexistente.                                                                         |
| 409    | Duplicado (arete, ordeño por animal/fecha/turno), versión obsoleta o estado incompatible.     |
| 422    | Entrada inválida: cantidades, decimales, fechas, motivo o campos no permitidos.              |
| 503    | Bloqueo de SQLite que persiste tras la espera acotada.                                       |

## Pruebas

Resultados sobre `main` del 2 de diciembre de 2026, en una instalación limpia:

| Suite | Resultado |
|---|---|
| Backend (`pytest`) | 335 aprobadas |
| Frontend unitarias (`npm test`) | 10 aprobadas |
| Frontend en navegador con demo y respuestas simuladas (`npm run test:e2e`) | 13 aprobadas |
| Frontend contra la API real (`tests/browser/integracion.spec.js`) | Aprobada |
| Demo por HTTP (`python scripts/demo_sprint2.py --verify`) | 17 de 17 comprobaciones |

La prueba de integración del frontend se omite si no se define `INTEGRACION_URL`; el procedimiento está en el [contrato del Sprint 2](docs/contrato-api-sprint2.md#prueba-de-integración).

Desde `frontend/`:

```powershell
npm.cmd test
npm.cmd run test:e2e
npm.cmd run build
```

Playwright usa Chrome o Edge instalados en Windows y levanta servidores en 5173/5174. En Linux usa `/usr/bin/google-chrome` si existe; también se puede indicar otro navegador con la variable `CHROME_PATH`, o instalar Chromium con `npx playwright install chromium`. La suite del navegador usa demo y respuestas interceptadas; la integración con el backend real tiene su propia prueba.

Desde la raíz del repositorio, en Windows:

```powershell
.\.venv\Scripts\python.exe -m pytest -v -s
```

En Linux o macOS:

```bash
.venv/bin/python -m pytest -v -s
```

La suite utiliza archivos SQLite temporales y cubre:

- Sesión, contraseñas, CSRF, límite de intentos y permisos por rol.
- Usuarios: alta, edición, correo único, desactivación con motivo y último administrador.
- Animales: alta, normalización, unicidad del arete (también concurrente), estados con versión e historial.
- Ordeños: cantidades válidas e inválidas, cero litros, dos decimales, descarte ≤ producción, estado productivo y unicidad por animal, fecha y turno con ocho hilos y con solicitudes HTTP simultáneas.
- Correcciones, anulaciones y reactivaciones con motivo, versión, auditoría y recálculo en una sola transacción.
- Salidas: tipo, fecha, motivo, rechazos por ordeños vigentes posteriores y rollback.
- Cálculos en centilitros, redondeo, total diario y exclusión de anulados.
- Ficha, historial y auditoría por rol; integridad, triggers y migraciones.

Las 23 pruebas originales del PoC (PR #1) se describen en [docs/POC.md](docs/POC.md); sus casos de concurrencia y validación siguen cubiertos por la suite actual.

## Plan de trabajo

El backlog agrupa 22 elementos en seis épicas: acceso y usuarios, gestión del ganado, producción de leche, reportes e indicadores, alertas y calidad técnica.

| Sprint propuesto | Objetivo                                                     |
| ---------------- | ------------------------------------------------------------ |
| 1                | Acceso, usuarios, animales y base de seguridad e integridad. Revisado el 5 de noviembre ([review](docs/sprint-review-1.md)). |
| 2                | Ordeños, estados/salidas, correcciones e historial. Integrado el 2 de diciembre ([review](docs/sprint-review-2.md); tareas #45–#57 en el [tablero](https://github.com/users/Franky0010/projects/2)). |
| 3                | Consultas, comparaciones, indicadores, reportes y alertas; listado general de ordeños con totales. |
| 4                | Integración, rendimiento, validación y despliegue.           |

Se proponen ciclos de dos semanas, sujetos al calendario académico y la capacidad real del equipo. Los puntos de historia son estimaciones iniciales, no horas ni compromisos confirmados. Seguridad y pruebas se trabajan desde el inicio.

## Calidad y criterios de entrega

Los RNF01–RNF10 establecen seguridad, disponibilidad de ensayo, usabilidad, rendimiento, evolución de persistencia, integridad, auditoría, mantenibilidad, portabilidad y pruebas.

Entre las metas previstas están:

- Hash adaptativo de contraseñas, HTTPS, cookies de sesión protegidas y protección CSRF.
- Al menos 99 % de respuestas exitosas en una ventana de evaluación acordada de ocho horas; no equivale a un SLA de producción.
- Guardado de ordeños y listado de animales por debajo de 2 s en P95; reportes de hasta 90 días por debajo de 3 s, excluyendo latencia de Internet.
- Interfaz adaptable a computador y móvil, navegación por teclado y compatibilidad con Chrome, Firefox y Edge.
- Evidencia de integridad, concurrencia, permisos y trazabilidad mediante pruebas.

Un elemento está terminado cuando cumple sus criterios de aceptación, tiene pruebas aprobadas, revisión de código, documentación actualizada y demostración integrada. El MVP requiere todos los Must, validación de los RNF y ausencia de defectos críticos abiertos.

## Trabajo en equipo

1. Relacionar cada cambio con el requisito y elemento del backlog correspondiente.
2. Trabajar en una rama y abrir un pull request con el problema, la solución y la validación.
3. Ejecutar las pruebas afectadas y mantener las dependencias fijadas.
4. Actualizar este README cuando cambie el estado real de implementación.
5. Sincronizar diseño y backlog al aprobar cambios de alcance.

## Autores

- Juan Manuel Alvarez
- Franky Marin
- Juan Diego Loaiza
- Juan Diego Niño

Universidad Tecnológica de Pereira · Pereira, Risaralda · 2026.
