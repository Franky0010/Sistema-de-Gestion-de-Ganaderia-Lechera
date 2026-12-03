"""Demo reproducible del Sprint 2 contra la API real, en una base SQLite temporal.

    python scripts/demo_sprint2.py --verify   # comprueba por HTTP los flujos del Sprint 2
    python scripts/demo_sprint2.py --serve    # siembra datos y sirve la API en el puerto 8000

Con --serve, en otra consola: cd frontend && npm run dev, y abrir http://127.0.0.1:5173/ui/.
Cuentas (contraseña Demo12345): admin@demo.local, operario@demo.local, propietario@demo.local.
Las ventas, fechas y litros son datos de prueba, no de la finca.
"""
import argparse
import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

CLAVE = "Demo12345"
ORIGEN = "http://127.0.0.1:5173"
_tmp = Path(tempfile.mkdtemp(prefix="ganaderia-s2-"))
os.environ["POC_DATABASE_URL"] = f"sqlite:///{_tmp / 'demo.db'}"
os.environ.setdefault("POC_ORIGENES_PERMITIDOS", f"{ORIGEN},http://localhost:5173")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.db.inicializacion import inicializar_base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.repositories import UnidadDeTrabajoSQL  # noqa: E402
from app.services import usuarios as servicio_usuarios  # noqa: E402

HOY = date.today()
dia = lambda n: (HOY - timedelta(days=n)).isoformat()  # noqa: E731


class Cliente:
    """Cliente HTTP con sesión y CSRF, como el navegador."""

    def __init__(self, email: str):
        self.http = TestClient(app, headers={"Origin": ORIGEN})
        r = self.escribir("POST", "/api/v1/auth/login", {"email": email, "password": CLAVE})
        assert r.status_code == 200, r.text

    def leer(self, ruta):
        return self.http.get(ruta)

    def escribir(self, metodo, ruta, cuerpo=None):
        token = self.http.get("/api/v1/auth/csrf").json()["csrf_token"]
        return self.http.request(metodo, ruta, json=cuerpo, headers={"X-CSRF-Token": token})


def sembrar() -> dict:
    inicializar_base(engine)
    with SessionLocal() as db:
        servicio_usuarios.crear_usuario(UnidadDeTrabajoSQL(db), None, nombre="Ana Martínez",
                                        email="admin@demo.local", password=CLAVE, rol="administrador")
    admin = Cliente("admin@demo.local")
    for nombre, email, rol in [("Carlos Restrepo", "operario@demo.local", "operario"),
                               ("María López", "propietario@demo.local", "propietario")]:
        admin.escribir("POST", "/api/v1/usuarios", {"nombre": nombre, "email": email, "password": CLAVE, "rol": rol})
    ids = {}
    for arete, nombre, raza, estado in [("V-001", "Luna", "Holstein", "en_produccion"), ("V-002", "Estrella", "Jersey", "seco"),
                                        ("V-003", "Lucero", "Holstein", "en_produccion"), ("V-004", "Aurora", "Normando", "en_produccion"),
                                        ("V-005", "Almendra", "Jersey", "no_productivo"), ("V-006", "Brisa", "Holstein", "en_produccion"),
                                        ("V-007", "Oliva", "Normando", "en_produccion")]:
        r = admin.escribir("POST", "/api/v1/animales", {"arete": arete, "nombre": nombre, "raza": raza, "procedencia": "Nacimiento en finca",
                                                        "fecha_ingreso": dia(60), "fecha_nacimiento": "2022-03-10", "estado_inicial": estado})
        assert r.status_code == 201, r.text
        ids[arete] = r.json()["id"]
    operario = Cliente("operario@demo.local")
    base = {"V-001": (13.4, 10.1), "V-003": (11.85, 9.05), "V-004": (14.6, 11.2)}
    for n in range(6, 0, -1):
        for arete, (manana, tarde) in base.items():
            for turno, litros in (("mañana", manana), ("tarde", tarde)):
                if arete == "V-004" and n == 3 and turno == "tarde":
                    continue  # turno sin registrar: no equivale a cero
                descarte = "0.50" if (n + len(arete)) % 4 == 0 else "0"
                r = operario.escribir("POST", "/api/v1/ordenos", {"animal_id": ids[arete], "fecha": dia(n), "turno": turno,
                                                                   "litros_producidos": f"{litros + (n % 3) * 0.35:.2f}",
                                                                   "litros_descartados": descarte, "observaciones": None})
                assert r.status_code == 201, r.text
    # V-007 tuvo ordeños hace 10 días y salió por venta hace 5.
    operario.escribir("POST", "/api/v1/ordenos", {"animal_id": ids["V-007"], "fecha": dia(10), "turno": "mañana",
                                                   "litros_producidos": "9.80", "litros_descartados": "0", "observaciones": None})
    oliva = admin.leer(f"/api/v1/animales/{ids['V-007']}").json()
    r = admin.escribir("POST", f"/api/v1/animales/{ids['V-007']}/salida", {"tipo": "venta", "fecha": dia(5),
                       "motivo": "Venta a la finca vecina", "observaciones": None, "version": oliva["version"]})
    assert r.status_code == 201, r.text
    # Una corrección y una anulación para mostrar la trazabilidad.
    hist = admin.leer(f"/api/v1/animales/{ids['V-001']}/historial?tipo=ordeno&orden=desc&page_size=1").json()["items"][0]
    o = admin.leer(f"/api/v1/ordenos/{hist['entidad_id']}").json()
    admin.escribir("PATCH", f"/api/v1/ordenos/{o['id']}", {"litros_producidos": f"{o['litros_producidos'] + 1:.2f}",
                   "litros_descartados": f"{o['litros_descartados']:.2f}", "observaciones": None,
                   "motivo": "Se leyó mal el medidor del tanque", "version": o["version"]})
    hist = admin.leer(f"/api/v1/animales/{ids['V-003']}/historial?tipo=ordeno&orden=desc&page_size=1").json()["items"][0]
    o = admin.leer(f"/api/v1/ordenos/{hist['entidad_id']}").json()
    admin.escribir("POST", f"/api/v1/ordenos/{o['id']}/anular", {"motivo": "Registrado en Lucero, era de Aurora", "version": o["version"]})
    return ids


def verificar(ids: dict) -> int:
    admin, operario, propietario = (Cliente(f"{r}@demo.local") for r in ("admin", "operario", "propietario"))
    nuevo = {"animal_id": ids["V-006"], "fecha": dia(1), "turno": "mañana", "litros_producidos": "12.50",
             "litros_descartados": "0.50", "observaciones": None}
    resultados = []

    def caso(nombre, condicion):
        resultados.append(bool(condicion))
        print(f"[{'OK' if condicion else 'FALLA'}] {nombre}")

    r = operario.escribir("POST", "/api/v1/ordenos", nuevo)
    caso("PB-07 operario registra un ordeño (201) y queda como responsable", r.status_code == 201 and r.json()["responsable"] == "operario@demo.local")
    ordeno = r.json()
    caso("PB-08 duplicado animal/fecha/turno rechazado (409)", operario.escribir("POST", "/api/v1/ordenos", nuevo).status_code == 409)
    r = operario.escribir("POST", "/api/v1/ordenos", {**nuevo, "turno": "tarde", "litros_producidos": "1.234"})
    caso("PB-08 más de dos decimales rechazado (422)", r.status_code == 422)
    r = operario.escribir("POST", "/api/v1/ordenos", {**nuevo, "turno": "tarde", "litros_descartados": "13"})
    caso("PB-08 descarte mayor que producción rechazado (422)", r.status_code == 422)
    r = operario.escribir("POST", "/api/v1/ordenos", {**nuevo, "animal_id": ids["V-002"]})
    caso("PB-07 animal seco no admite ordeños (409)", r.status_code == 409)
    r = operario.escribir("POST", "/api/v1/ordenos", {**nuevo, "turno": "tarde", "creado_por": "otra@persona"})
    caso("PB-07 el cliente no puede fijar el responsable (422)", r.status_code == 422)
    caso("PB-11 operario no puede anular (403)",
         operario.escribir("POST", f"/api/v1/ordenos/{ordeno['id']}/anular", {"motivo": "x", "version": 1}).status_code == 403)
    r = admin.escribir("PATCH", f"/api/v1/ordenos/{ordeno['id']}", {"litros_producidos": "13.40", "litros_descartados": "0.50",
                       "observaciones": None, "motivo": "Lectura errada", "version": 1})
    caso("PB-10 corrección con motivo incrementa la versión", r.status_code == 200 and r.json()["version"] == 2)
    caso("PB-10 versión obsoleta rechazada (409)",
         admin.escribir("POST", f"/api/v1/ordenos/{ordeno['id']}/anular", {"motivo": "x", "version": 1}).status_code == 409)
    caso("PB-10 anulación con versión vigente (200)",
         admin.escribir("POST", f"/api/v1/ordenos/{ordeno['id']}/anular", {"motivo": "Prueba", "version": 2}).status_code == 200)
    ficha = propietario.leer(f"/api/v1/animales/{ids['V-006']}/ficha").json()
    caso("PB-09 los anulados no suman en la ficha", ficha["resumen_productivo"]["ordenos_vigentes"] == 0)
    diaria = propietario.leer(f"/api/v1/produccion/diaria?animal_id={ids['V-006']}&fecha={dia(1)}").json()
    caso("PB-09 día sin ordeños vigentes no es cero (con_datos = false)", diaria["con_datos"] is False)
    hist = propietario.leer(f"/api/v1/animales/{ids['V-006']}/historial?orden=desc").json()["items"]
    caso("PB-05 historial con registro, corrección y anulación", {"ordeno", "correccion", "anulacion"} <= {e["tipo"] for e in hist})
    caso("PB-05 auditoría completa solo para el administrador",
         propietario.leer(f"/api/v1/animales/{ids['V-006']}/auditoria").status_code == 403
         and admin.leer(f"/api/v1/animales/{ids['V-006']}/auditoria").status_code == 200)
    luna = admin.leer(f"/api/v1/animales/{ids['V-001']}").json()
    r = admin.escribir("POST", f"/api/v1/animales/{ids['V-001']}/salida", {"tipo": "venta", "fecha": dia(4), "motivo": "Venta",
                       "observaciones": None, "version": luna["version"]})
    caso("PB-06 salida con ordeños vigentes posteriores rechazada", r.status_code in (409, 422))
    brisa = admin.leer(f"/api/v1/animales/{ids['V-006']}").json()
    r = admin.escribir("POST", f"/api/v1/animales/{ids['V-006']}/salida", {"tipo": "traslado", "fecha": dia(0), "motivo": "Traslado",
                       "observaciones": None, "version": brisa["version"]})
    caso("PB-06 salida registrada y animal fuera del hato", r.status_code == 201
         and admin.leer(f"/api/v1/animales/{ids['V-006']}").json()["estado_actual"] == "fuera_del_hato")
    caso("PB-06 historial conservado tras la salida", len(propietario.leer(f"/api/v1/animales/{ids['V-006']}/historial").json()["items"]) > 0)
    print(f"\n{sum(resultados)} de {len(resultados)} comprobaciones correctas. Base temporal: {_tmp}")
    return 0 if all(resultados) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    grupo = parser.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--verify", action="store_true", help="Comprobar por HTTP los flujos del Sprint 2")
    grupo.add_argument("--serve", action="store_true", help="Sembrar datos y servir la API en el puerto 8000")
    args = parser.parse_args()
    ids = sembrar()
    if args.verify:
        return verificar(ids)
    import uvicorn
    print(f"Datos de demostración listos en {_tmp}. API en http://127.0.0.1:8000 · UI: cd frontend && npm run dev")
    uvicorn.run(app, host="127.0.0.1", port=8000)
    return 0


if __name__ == "__main__":
    sys.exit(main())
