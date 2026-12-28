"""Copiar colores: soltás una foto de referencia y otra para editar, y la segunda queda con los colores de la primera."""
import hashlib
import io
import json
import math
import os
import shutil
import sys
import tempfile
import threading
import time
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import numpy as np
from PIL import Image, ImageFilter

import fotos
import lugar
import mascaras
import nucleo as N

AQUI = Path(__file__).resolve().parent
PUERTO = int(os.environ.get("COLORES_PUERTO", 8792))
URL = f"http://127.0.0.1:{PUERTO}/"
GUARDADAS = lugar.DATOS / "referencias"   # copias de las referencias que quiso conservar
TMP = Path(tempfile.mkdtemp(prefix="colores-"))
TIPOS = (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff") + fotos.RAW
candado = threading.Lock()
E = {"ref": None, "orig": None, "foto": None, "luts": {}, "nota": "", "v": 0}
ping = [time.time()]
ultima = [None]   # la última foto exportada, para mostrarla en su carpeta


class Aprendido:
    """Los antes y después de las fotos que quien lo usa ya editó."""
    def __init__(self):
        self.hay = (AQUI / "aprendido.npz").exists()
        if not self.hay:  # sin ejemplos propios, manda la foto de referencia
            self.firma, self.fecha, self.estilo = np.array([]), np.array([]), np.zeros((N.N, N.N, N.N, 3))
            return
        d = np.load(AQUI / "aprendido.npz")
        self.firma, self.fecha, self.raw, self.n = d["firma"], d["fecha"], d["raw"], d["n"]
        self.o, self.e = d["o"], d["e"]
        self.estilo = N.aprender([self.par(i, 3) for i in range(0, len(self.firma), 3)], .1)

    def par(self, i, paso=1):
        s = slice(self.n[i], self.n[i + 1], paso)
        return self.o[s].astype(float), self.e[s].astype(float)


SABE = Aprendido()


def mezclar(o, er, propio=None, pares=()):
    """El cubo de color para la foto. Devuelve también cuánto pesó el estilo general."""
    r = N.por_tonos(o, er, .25)
    if len(pares) >= 2:
        return .85 * N.aprender(([propio] if propio else []) + list(pares)) + .15 * r, 0
    c = N.acuerdo(SABE.estilo, o, er) if SABE.hay else 0   # el estilo general solo ayuda si va para el mismo lado que la referencia
    if propio or pares:
        p = N.aprender([propio] if propio else list(pares))
        k = .25 + .25 * N.acuerdo(p, o, er)
        return k * p + .25 * c * SABE.estilo + (1 - k - .25 * c) * r, c
    return .5 * c * SABE.estilo + (1 - .5 * c) * r, c


_raws = {}


def indice():
    if not _raws:
        _raws.update(fotos.raws() or {"": []})
    return _raws


threading.Thread(target=indice, daemon=True).start()


def chica(im, lado):
    im = im.copy()
    im.thumbnail((lado, lado), Image.LANCZOS)
    return im


def recibir(que, nombre, cuerpo):
    ext = Path(nombre).suffix.lower()
    if ext not in TIPOS:
        raise ValueError("Ese archivo no es una foto que pueda abrir. Usá JPG, PNG, WebP, TIFF o RAW (NEF, ARW, DNG, CR2, CR3, RAF, ORF, RW2 y otros).")
    p = TMP / f"{que}-{time.time_ns()}{ext}"
    p.write_bytes(cuerpo)
    try:
        im = fotos.abrir(p)
    except Exception:
        p.unlink(missing_ok=True)
        raise ValueError("No pude abrir esa foto. Puede estar dañada o ser de un tipo que no conozco.")
    viejo = E[que]
    E[que] = {"p": p, "nombre": Path(nombre).name, "im": im if que == "foto" else chica(im, 1600), "tam": im.size}
    if que == "ref":
        E["orig"] = None
        E["ref"].update(id=hashlib.sha1(cuerpo).hexdigest()[:16], aj=N.ajustes(p), fecha=fotos.fecha(p))
    if viejo:
        viejo["p"].unlink(missing_ok=True)
    calcular()
    # si la referencia ya está guardada y ahora trae su original, se guarda también
    if que == "orig" and E["ref"] and any(x["id"] == E["ref"]["id"] and not x.get("orig") for x in guardadas()):
        guardar()


def quitar(que):
    # sin la referencia, su original tampoco sirve
    for q in (que, "orig") if que == "ref" else (que,):
        if E[q]:
            E[q]["p"].unlink(missing_ok=True)
            E[q] = None
    calcular()


def guardadas():
    r = []
    for d in GUARDADAS.glob("*/datos.json"):
        try:
            r.append({"id": d.parent.name, **json.loads(d.read_text(encoding="utf-8"))})
        except ValueError:
            pass
    return sorted(r, key=lambda x: -x["cuando"])


def carpeta(i):
    """La carpeta de una referencia guardada, solo si es una de las nuestras."""
    d = GUARDADAS / i
    if len(i) != 16 or not all(c in "0123456789abcdef" for c in i) or not (d / "datos.json").exists():
        raise ValueError("Esa referencia ya no está guardada.")
    return d


def guardar(ref=None, orig=None):
    if not ref:
        ref, orig = E["ref"], E["orig"]
    if not ref:
        raise ValueError("Primero poné una foto de referencia.")
    d = GUARDADAS / ref["id"]
    d.mkdir(parents=True, exist_ok=True)
    datos = {"nombre": ref["nombre"], "ref": "ref" + ref["p"].suffix, "cuando": time.time()}
    shutil.copyfile(ref["p"], d / datos["ref"])
    if orig:
        datos.update(orig="orig" + orig["p"].suffix, nombre_orig=orig["nombre"])
        shutil.copyfile(orig["p"], d / datos["orig"])
    (d / "mini.jpg").write_bytes(jpg(chica(ref["im"], 360), 85))
    (d / "datos.json").write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")   # al final: si algo falla antes, no aparece a medias


def leer_ref(nombre, cuerpo, p):
    """Una referencia suelta, sin ponerla en la ventana."""
    im = fotos.abrir(p)
    return {"p": p, "nombre": Path(nombre).name, "im": chica(im, 1600), "tam": im.size, "id": hashlib.sha1(cuerpo).hexdigest()[:16], "aj": N.ajustes(p), "fecha": fotos.fecha(p)}


@lru_cache(maxsize=12)
def _guardada(i, cuando):
    d = carpeta(i)
    x = json.loads((d / "datos.json").read_text(encoding="utf-8"))
    ref = leer_ref(x["nombre"], (d / x["ref"]).read_bytes(), d / x["ref"])
    return ref, {"im": fotos.abrir(d / x["orig"])} if x.get("orig") else None


def guardada(i):
    return _guardada(i, (carpeta(i) / "datos.json").stat().st_mtime_ns)


def usar(i):
    d = carpeta(i)
    x = json.loads((d / "datos.json").read_text(encoding="utf-8"))
    recibir("ref", x["nombre"], (d / x["ref"]).read_bytes())
    if x.get("orig"):
        recibir("orig", x["nombre_orig"], (d / x["orig"]).read_bytes())


def olvidar(i):
    shutil.rmtree(carpeta(i))


def original_de(ref):
    """Busca en Imágenes el RAW de la referencia: mismo nombre y misma fecha y hora."""
    if not ref["fecha"]:
        return None
    base = Path(ref["nombre"]).stem.upper()
    for k, ps in indice().items():
        if k and base.startswith(k):
            for p in ps:
                if fotos.fecha(p) == ref["fecha"]:
                    return p
    return None


def calcular():
    """Arma los cubos de color para la referencia y la foto que hay ahora."""
    E["luts"], E["nota"], E["v"] = {}, "", E["v"] + 1
    if E["ref"] and E["foto"]:
        E["luts"], E["nota"], E["sug"] = cubos(E["ref"], E["orig"], E["foto"]["im"])


def antes_y_despues(ref, orig):
    """Los ejemplos de la edición de la referencia: ella misma con su original, y otras suyas con los mismos ajustes."""
    pares, aj = [], ref["aj"]
    propio = None
    if orig:
        s, a, b = fotos.emparejar(orig["im"], ref["im"], aj[2] if aj else {})
        if s > .6:
            propio = (a.astype(float), b.astype(float))
    elif ref["fecha"]:
        q = original_de(ref)
        if q:
            try:
                s, a, b = fotos.emparejar(fotos.abrir(q, 900), ref["im"], aj[2] if aj else {})
                if s > .7:
                    propio = (a.astype(float), b.astype(float))
            except (ValueError, OSError):
                pass
    if aj:
        f = N.firma(aj)
        pares = [SABE.par(i) for i in np.flatnonzero(SABE.firma == f) if SABE.fecha[i] != ref["fecha"]][:12]
    return propio, pares


def cubos(ref, orig, im):
    """Los cubos de color para una foto, lo que se cuenta de ellos y cuál conviene."""
    er, o = np.asarray(chica(ref["im"], 300), float), np.asarray(chica(im, 300), float)
    mira = N.por_tonos(o, er, .25)
    k = id(orig) if orig else 0
    if ref.get("pares", (None,))[0] != k:
        ref["pares"] = (k, *antes_y_despues(ref, orig))
    propio, pares = ref["pares"][1:]
    l, c = mezclar(o, er, propio, pares)
    sug = "rec" if len(pares) >= 2 or c >= .5 else "mira"
    if len(pares) >= 2:
        nota = f"Aprendí de {len(pares) + bool(propio)} fotos tuyas con esta misma edición."
    elif propio or pares:
        nota = "Comparé la referencia con su original y aprendí qué cambiaste."
    else:
        nota = "No encontré el original de la referencia: " + ("me guié por sus colores y por cómo solés editar." if c > .3 else "me guié por sus colores.")
    if orig and not propio:
        nota = "Ese original no coincide con la referencia, así que no lo usé. " + nota
    return {"rec": np.clip(l, 0, 255), "mira": mira}, nota, sug


def cubo(q):
    num = lambda k, d, a, b: min(b, max(a, float(q.get(k, [d])[0])))
    base = E["luts"].get(q.get("modo", ["rec"])[0])
    if base is None:
        raise ValueError("Faltan fotos.")
    fuerza, luz, cal = num("fuerza", 100, 0, 100) / 100, num("luz", 0, -50, 50), num("calidez", 0, -50, 50)
    g = N.malla()
    l = N.lab(np.clip(g + (base - g) * fuerza, 0, 255))
    if luz:
        l[..., 0] = 100 * (np.clip(l[..., 0], 0, 100) / 100) ** (2 ** (-luz / 50))
    # la calidez no tiñe ni el negro ni el blanco puros
    peso = np.clip(np.minimum(l[..., 0], 100 - l[..., 0]) / 25, 0, 1)
    l[..., 2] += cal * .5 * peso
    l[..., 1] += cal * .12 * peso
    t = np.clip(N.rgb(l), 0, 255).transpose(2, 1, 0, 3) / 255   # Pillow recorre primero el rojo
    return ImageFilter.Color3DLUT(N.N, t.astype("float32").ravel().tolist())


def recortada(q):
    """La foto con el recorte y el giro pedidos. ang: grados; x, y: esquina medida desde el centro; w, h: tamaño."""
    f = E["foto"]
    if not f:
        raise ValueError("Faltan fotos.")
    im = f["im"]
    if "w" not in q:
        return im
    a, x, y, w, h = [float(q.get(k, ["nan"])[0]) for k in ("ang", "x", "y", "w", "h")]
    if not all(map(math.isfinite, (a, x, y, w, h))) or abs(a) > 45 or w < 16 or h < 16:
        raise ValueError("Ese recorte no es válido.")
    clave = (f["p"].name, a, x, y, w, h)
    if f.get("corte", (0,))[0] == clave:
        return f["corte"][1]
    W, H = im.size
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    for u, v in ((x, y), (x + w, y), (x, y + h), (x + w, y + h)):
        if abs(c * u + s * v) > W / 2 + 2 or abs(c * v - s * u) > H / 2 + 2:
            raise ValueError("El recorte se sale de la foto.")
    n = max(1, round(w)), max(1, round(h))
    if abs(a) < .001:
        x0, y0 = min(max(0, round(x + W / 2)), W - n[0]), min(max(0, round(y + H / 2)), H - n[1])
        r = im.crop((x0, y0, x0 + n[0], y0 + n[1]))
    else:
        r = im.transform(n, Image.Transform.AFFINE, (c, s, c * x + s * y + W / 2, -s, c, c * y - s * x + H / 2), Image.Resampling.BICUBIC)
    f["corte"] = (clave, r)
    return r


def terminada(q, lado=None):
    """La foto recortada, con los colores y las máscaras. Con lado, en chico para la pantalla."""
    f = E["foto"]
    im = base = recortada(q)
    if lado:
        k = (id(base), lado)
        if f.get("previa", (0,))[0] != k:
            f["previa"] = (k, chica(base, lado), base)   # base queda guardada para que su id no se repita
        im = f["previa"][1]
    im = im.filter(cubo(q))
    lista = q.get("mascaras")
    if lista:
        W, H = f["im"].size
        a = math.radians(float(q["ang"][0])) if "w" in q else 0
        x, y = (float(q["x"][0]), float(q["y"][0])) if "w" in q else (-W / 2, -H / 2)
        im = mascaras.aplicar(im, lista, (math.cos(a), math.sin(a), x, y), base.size, f.setdefault("siluetas", {}), q.get("ver") if lado else None)
    return im


def jpg(im, cal=88, **k):
    b = io.BytesIO()
    im.save(b, "JPEG", quality=cal, **k)
    return b.getvalue()


def exportar(q):
    f = E["foto"]
    im = terminada(q)
    ex = Image.Exif()
    if f["p"].suffix.lower() in (".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".png"):
        with Image.open(f["p"]) as a:
            v = a.getexif()
            for t in (0x10F, 0x110, 0x13B, 0x8298, 0x132):
                if v.get(t):
                    ex[t] = v[t]
            sub = {t: x for t, x in v.get_ifd(0x8769).items() if t in (33434, 33437, 34855, 36867, 36868, 37386, 41989, 42036)}
            if sub:
                ex.get_ifd(0x8769).update(sub)
    from PIL import ImageCms
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    if q.get("tipo", ["jpg"])[0] == "png":
        b = io.BytesIO()
        im.save(b, "PNG", icc_profile=icc)
        return b.getvalue(), "image/png"
    return jpg(im, 96, subsampling=0, exif=ex.tobytes(), icc_profile=icc, optimize=True), "image/jpeg"


def nombre_libre(d, base):
    n = f"{base} - colores.jpg"
    i = 2
    while (d / n).exists():
        n = f"{base} - colores {i}.jpg"
        i += 1
    return n


def exportar_a(q):
    """Pregunta dónde con la ventana de Windows y guarda ahí. Mientras pregunta, el programa sigue andando."""
    f = E["foto"]
    if not f:
        raise ValueError("Faltan fotos.")
    d = fotos.IMAGENES
    p = lugar.preguntar_donde(d, nombre_libre(d, Path(f["nombre"]).stem))
    if not p:
        return {"cancelado": True}
    p = Path(p)
    if p.suffix.lower() not in (".jpg", ".jpeg", ".png"):
        p = Path(f"{p}.jpg")
    with candado:
        if E["foto"] is not f:
            raise ValueError("Cambiaste la foto mientras elegías dónde guardar. Exportá de nuevo.")
        b = exportar({**q, "tipo": ["png" if p.suffix.lower() == ".png" else "jpg"]})[0]
        tam = recortada(q).size
    try:
        p.write_bytes(b)
    except OSError:
        raise ValueError("No pude guardar en esa carpeta. Probá con otra.")
    ultima[0] = p
    return {"nombre": p.name, "carpeta": p.parent.name, "tam": tam, "mb": len(b) / 1e6}


def estado():
    d = lambda x: x and {"nombre": x["nombre"], "tam": x["tam"]}
    return {"guardadas": [{"id": x["id"], "nombre": x["nombre"]} for x in guardadas()], "idref": E["ref"] and E["ref"]["id"], "v": E["v"], "ref": d(E["ref"]), "orig": d(E["orig"]), "foto": d(E["foto"]), "nota": E["nota"], "sug": E.get("sug", "rec"), "listo": bool(E["luts"])}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def dar(self, x, tipo="application/json", cod=200):
        b = x if isinstance(x, bytes) else json.dumps(x, ensure_ascii=False).encode()
        self.send_response(cod)
        self.send_header("Content-Type", tipo + ("; charset=utf-8" if "text" in tipo or "json" in tipo else ""))
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def mio(self):
        # solo contesta a su propia ventana, no a otras páginas web
        o = self.headers.get("Origin")
        return self.headers.get("Host") == f"127.0.0.1:{PUERTO}" and (not o or o + "/" == URL)

    def do_GET(self):
        if not self.mio():
            return self.dar({"error": "No permitido"}, cod=403)
        u = urlparse(self.path)
        q = parse_qs(u.query)
        try:
            if u.path == "/":
                return self.dar((AQUI / "ventana.html").read_bytes(), "text/html")
            if u.path == "/ping":
                ping[0] = time.time()
                return self.dar({"ok": True})
            with candado:
                if u.path == "/estado":
                    return self.dar(estado())
                if u.path.startswith("/mini/"):
                    return self.dar((carpeta(u.path[6:]) / "mini.jpg").read_bytes(), "image/jpeg")
                if u.path.startswith("/ver/") and E.get(u.path[5:]):
                    return self.dar(jpg(chica(recortada(q) if u.path == "/ver/foto" else E[u.path[5:]]["im"], 1600)), "image/jpeg")
                if u.path == "/resultado":
                    return self.dar(jpg(terminada(q, 1600)), "image/jpeg")
                if u.path == "/exportar":
                    return self.dar(*exportar(q))
        except (ValueError, TypeError) as e:
            return self.dar({"error": str(e) if isinstance(e, ValueError) else "Faltan fotos."}, cod=400)
        except ConnectionError:
            return
        self.dar({"error": "No existe"}, cod=404)

    def pedido(self, que, cuerpo):
        """Resultado o exportación con todos los ajustes, que con el pincel no entran en una dirección."""
        try:
            d = json.loads(cuerpo)
            q = {k: v if k in ("mascaras", "ver") else [str(v)] for k, v in d.items() if v is not None}
            if que == "exportar_a":
                return self.dar(exportar_a(q))
            with candado:
                if not E["foto"]:
                    raise ValueError("Faltan fotos.")
                r = (jpg(terminada(q, 1600)), "image/jpeg") if que == "resultado" else exportar(q)
            self.dar(*r)
        except (ValueError, TypeError, AttributeError, KeyError) as e:
            print(repr(e), file=sys.stderr)
            self.dar({"error": str(e) if type(e) is ValueError else "No entendí ese pedido."}, cod=400)

    def do_POST(self):
        largo = int(self.headers.get("Content-Length") or 0)
        accion, _, resto = self.path[1:].partition("/")
        if self.mio() and accion == "mostrar" and not largo:
            if ultima[0] and ultima[0].exists():
                lugar.mostrar_archivo(ultima[0])
                return self.dar({"ok": True})
            return self.dar({"error": "Esa foto ya no está en la carpeta."}, cod=400)
        if self.mio() and accion in ("guardar", "usar", "olvidar") and not largo:
            try:
                with candado:
                    guardar() if accion == "guardar" else usar(resto) if accion == "usar" else olvidar(resto)
                    return self.dar(estado())
            except ValueError as e:
                return self.dar({"error": str(e)}, cod=400)
            except OSError as e:
                print(repr(e), file=sys.stderr)
                return self.dar({"error": "No pude leer o guardar esa referencia en el disco."}, cod=500)
        que = resto if accion == "quitar" else self.path[1:]
        if self.mio() and que in ("resultado", "exportar", "exportar_a") and largo <= 20_000_000:
            return self.pedido(que, self.rfile.read(largo))
        if not self.mio() or que not in ("ref", "orig", "foto") or largo > 400_000_000:
            self.close_connection = True
            return self.dar({"error": "No permitido"}, cod=403)
        cuerpo = self.rfile.read(largo)
        ping[0] = time.time()
        try:
            with candado:
                if accion == "quitar":
                    quitar(que)
                else:
                    recibir(que, unquote(self.headers.get("X-Nombre", "")), cuerpo)
                self.dar(estado())
        except ValueError as e:
            self.dar({"error": str(e)}, cod=400)
        except Exception as e:
            print(repr(e), file=sys.stderr)
            self.dar({"error": "Algo falló con esa foto."}, cod=500)
