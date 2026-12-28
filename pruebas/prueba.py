"""Prueba el programa entero con fotos inventadas. Uso: python pruebas/prueba.py [programa ya armado]"""
import http.client, io, json, os, random, struct, subprocess, sys, tempfile, time
from pathlib import Path
from PIL import Image, ImageFilter

T = Path(tempfile.mkdtemp())
for c in ("Playa", "Boda"):
    (T / "img" / c).mkdir(parents=True)
    for i in range(3):
        im = Image.new("RGB", (6, 6)); im.putdata([tuple(random.randrange(20, 230) for _ in range(3)) for _ in range(36)])
        im.resize((1800, 1200) if i % 2 else (1200, 1800), Image.BICUBIC).save(T / "img" / c / f"{c}{i}.jpg", quality=90)


def dng(p, w=640, h=480):
    """Un RAW inventado, sin foto adentro: solo se puede ver si se revela."""
    luz = struct.pack("<%dH" % (w * h), *[4000 + 40000 * x // w for y in range(h) for x in range(w)])
    t = [(254, 4, [0]), (256, 4, [w]), (257, 4, [h]), (258, 3, [16]), (259, 3, [1]), (262, 3, [32803]), (271, 2, b"Prueba\0"), (272, 2, b"Prueba\0"), (273, 4, [0]),
         (274, 3, [1]), (277, 3, [1]), (278, 4, [h]), (279, 4, [len(luz)]), (33421, 3, [2, 2]), (33422, 1, bytes([0, 1, 1, 2])), (50706, 1, bytes([1, 4, 0, 0])),
         (50708, 2, b"Prueba\0"), (50714, 3, [0]), (50717, 4, [65535]), (50721, 10, [1, 1, 0, 1, 0, 1, 0, 1, 1, 1, 0, 1, 0, 1, 0, 1, 1, 1]), (50728, 5, [1, 1, 1, 1, 1, 1]), (50778, 3, [21])]
    fin, extra, filas = 8 + 2 + 12 * len(t) + 4, b"", b""
    datos = [v if isinstance(v, bytes) else struct.pack("<%d%s" % (len(v), {3: "H", 4: "I", 5: "I", 10: "i"}[k]), *v) for _, k, v in t]
    largo = sum(len(d) + len(d) % 2 for d in datos if len(d) > 4)
    for (n, k, v), d in zip(t, datos):
        cant = len(v) // (2 if k in (5, 10) else 1)
        if n == 273:
            d = struct.pack("<I", fin + largo)
        if len(d) > 4:
            filas += struct.pack("<HHII", n, k, cant, fin + len(extra))
            extra += d + b"\0" * (len(d) % 2)
        else:
            filas += struct.pack("<HHI", n, k, cant) + d.ljust(4, b"\0")
    p.write_bytes(b"II*\0" + struct.pack("<IH", 8, len(t)) + filas + struct.pack("<I", 0) + extra + luz)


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
    (T / "img" / "Rafaga").mkdir()
    im = Image.open(T / "img/Boda/Boda1.jpg").resize((900, 600))
    for n, borroso in (("a", 6), ("b", 0), ("c", 3)):
        x = Image.effect_noise((900, 600), 60).convert("RGB")
        Image.blend(im, x, .3).filter(ImageFilter.GaussianBlur(borroso)).save(T / "img/Rafaga" / f"{n}.jpg", quality=92)
    dng(T / "img/Rafaga/d.dng")
    r = pedir("/api/rafagas", {"rutas": [f"Rafaga/{n}.jpg" for n in "abc"]})
    ok("elegir la mejor de una ráfaga", [(g["mejor"], len(g["fotos"])) for g in r[1].get("rafagas", [])] == [("Rafaga/b.jpg", 3)], r)
    r = pedir("/media?r=Rafaga/d.dng")
    ok("revelar un RAW", r[0] == 200 and max(Image.open(io.BytesIO(r[1])).size) >= 600, r[0])
    ok("rechaza otra página", pedir("/api/web/publicar", {}, Origin="https://otra.example")[0] == 403)
    ok("rechaza otra dirección", pedir("/api/carpetas", Host="otra.example")[0] == 403)
    ok("no sale de Imágenes", pedir("/media?r=../datos/config.json")[0] == 404 and pedir("/media?r=../datos/sitio/perfil.jpg")[0] == 404)
finally:
    p.kill()
sys.exit(bool(mal))
