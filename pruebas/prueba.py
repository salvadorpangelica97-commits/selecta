"""Prueba el programa entero con fotos inventadas. Uso: python pruebas/prueba.py [programa ya armado]"""
import http.client, json, os, random, subprocess, sys, tempfile, time
from pathlib import Path
from PIL import Image

T = Path(tempfile.mkdtemp())
for c in ("Playa", "Boda"):
    (T / "img" / c).mkdir(parents=True)
    for i in range(3):
        im = Image.new("RGB", (6, 6)); im.putdata([tuple(random.randrange(20, 230) for _ in range(3)) for _ in range(36)])
        im.resize((1800, 1200) if i % 2 else (1200, 1800), Image.BICUBIC).save(T / "img" / c / f"{c}{i}.jpg", quality=90)
env = {**os.environ, "SELECTA_DATOS": str(T / "datos"), "SELECTA_IMAGENES": str(T / "img"), "SELECTA_PUERTO": "8895", "COLORES_PUERTO": "8896", "PYTHONDONTWRITEBYTECODE": "1"}
orden = sys.argv[1:] or [sys.executable, str(Path(__file__).resolve().parent.parent / "programa" / "selecta.py")]


def pedir(ruta, d=None, puerto=8895, **cab):
    c = http.client.HTTPConnection("127.0.0.1", puerto, timeout=60)
    c.request("GET" if d is None else "POST", ruta, None if d is None else json.dumps(d), cab)
    r = c.getresponse()
    b = r.read()
    return r.status, json.loads(b) if "json" in r.getheader("Content-Type", "") else b


def ok(que, si, dice=""):
    print("OK " if si else "MAL", que, "" if si else dice, flush=True)
    global mal
    mal += not si


mal, p = 0, subprocess.Popen([*orden, "--sin-ventana"], env=env)
try:
    for _ in range(80):
        try:
            pedir("/api/ping"); break
        except OSError:
            time.sleep(.5)
    for r in ("/", "/pagina", "/carpetas"):
        ok("pantalla " + r, pedir(r)[0] == 200)
    ok("sin fotos todavía", pedir("/api/web")[1].get("fotos") == [])
    ok("explorador", len(pedir("/api/carpetas")[1].get("archivos", [])) == 6)
    r = pedir("/api/carpetas/sumar", {"rutas": ["Playa/Playa0.jpg", "Boda/Boda1.jpg"], "trabajo": "Playa"})
    ok("sumar fotos", r[1].get("sumadas") == 2, r)
    r = pedir("/api/estilos", {"rutas": ["Boda/Boda0.jpg"]})
    ok("sugerir estilos", len(r[1].get("estilos", {})) >= 23, r)
    ok("ver un estilo", pedir("/estilo?r=Boda/Boda0.jpg&e=s0&l=1400")[0] == 200)
    r = pedir("/api/editar/enviar", {"nombre": "Boda", "rutas": ["Boda/Boda0.jpg"], "estilos": {"Boda/Boda0.jpg": "s0"}, "listas": True})
    ok("exportar con estilo", r[1].get("copiadas") == 1 and (T / "img/PARA EDITAR/Boda/EXPORTADAS/Boda0.jpg").exists(), r)
    r = pedir("/api/colores/editar", {"r": "Boda/Boda0.jpg", "e": ""})
    ok("editor a mano", r[0] == 200 and pedir("/", puerto=8896)[0] == 200, r)
    r = pedir("/api/web/publicar", {})
    ok("armar la página", r[1].get("fotos") == 2 and (T / "datos/sitio/index.html").exists(), r)
    ok("rechaza otra página", pedir("/api/web/publicar", {}, Origin="https://otra.example")[0] == 403)
    ok("rechaza otra dirección", pedir("/api/carpetas", Host="otra.example")[0] == 403)
    ok("no sale de Imágenes", pedir("/media?r=../datos/config.json")[0] == 404 and pedir("/media?r=../datos/sitio/perfil.jpg")[0] == 404)
finally:
    p.kill()
sys.exit(bool(mal))
