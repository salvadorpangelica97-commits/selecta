"""Máscaras: dónde se aplica cada ajuste (pincel, lineal, radial o toda la foto) y qué ajuste es (tonos y curvas).

Las posiciones se guardan en píxeles de la foto original medidos desde su centro,
así la máscara queda pegada a la foto aunque después se recorte o se gire."""
import json
import math

from functools import lru_cache

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

import nucleo as N

X = np.linspace(0, 1, 256)
TONOS = {"exposicion": 4, "contraste": 100, "luces": 100, "sombras": 100, "blancos": 100, "negros": 100}
COLOR = ("calidez", "tinte", "saturacion", "intensidad")
CANALES = ("rgb", "r", "g", "b")


def num(m, k, d=0., a=-1e6, b=1e6):
    v = m.get(k, d)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError("Hay una máscara con datos que no entiendo.")
    return min(b, max(a, float(v)))


def _sombras(x, s):
    p = (1 - x) ** 1.5
    return x * (1 - p) + x ** (2 ** (-1.05 * s)) * p


def tabla(m):
    """Los 768 valores (rojo, verde, azul) del ajuste, o None si no cambia nada."""
    a = m.get("aj") or {}
    ev, co, lu, so, bl, ne = [num(a, k, 0, -t, t) / (1 if k == "exposicion" else 100) for k, t in TONOS.items()]
    curvas = {}
    for c in CANALES:
        t = (m.get("curvas") or {}).get(c)
        if t:
            if len(t) != 256:
                raise ValueError("Hay una curva que no entiendo.")
            curvas[c] = np.clip(np.array(t, float), 0, 255) / 255
            if not np.isfinite(curvas[c]).all():
                raise ValueError("Hay una curva que no entiendo.")
    if not (ev or co or lu or so or bl or ne or curvas):
        return None
    y = X
    if ev:
        l = np.where(y <= .04045, y / 12.92, ((y + .055) / 1.055) ** 2.4)
        g = 2 ** ev
        l = g * l / (1 + (g - 1) * l) if g > 1 else g * l   # al aclarar, los blancos no se queman de golpe
        y = np.where(l <= .0031308, l * 12.92, 1.055 * l ** (1 / 2.4) - .055)
    if co:
        y = y + .9 * co * y * (1 - y) * (2 * y - 1)
    if so:
        y = _sombras(y, so)
    if lu:
        y = 1 - _sombras(1 - y, -lu)
    y = np.clip(y + .25 * bl * y ** 3 + .2 * ne * (1 - y) ** 3, 0, 1)
    if "rgb" in curvas:
        y = np.interp(y, X, curvas["rgb"])
    r = [np.interp(y, X, curvas[c]) if c in curvas else y for c in "rgb"]
    return np.clip(np.round(np.concatenate(r) * 255), 0, 255).astype(int).tolist()


@lru_cache(8)
def _cubo(ca, ti, sa, vi, n=25):
    l = N.lab(N.malla(n))
    c = np.hypot(l[..., 1], l[..., 2])
    f = (1 + sa) * (1 + vi * np.clip(1 - c / 70, 0, 1))   # la intensidad mueve más a los colores apagados
    l[..., 1:] *= f[..., None]
    p = np.clip(np.minimum(l[..., 0], 100 - l[..., 0]) / 25, 0, 1)   # sin teñir el negro ni el blanco puros
    l[..., 1] += (6 * ca + 25 * ti) * p
    l[..., 2] += 25 * ca * p
    t = np.clip(N.rgb(l), 0, 255).transpose(2, 1, 0, 3) / 255
    return ImageFilter.Color3DLUT(n, t.astype("float32").ravel().tolist())


def ajustar(im, m):
    """La foto entera con los ajustes de esa máscara, o None si no cambia nada."""
    t, c = tabla(m), [num(m.get("aj") or {}, k, 0, -100, 100) / 100 for k in COLOR]
    if t:
        im = im.point(t)
    if any(c):
        im = im.filter(_cubo(*c))
    return im if t or any(c) else None


def _suave(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def forma(m, tam, marco, lado=1600):
    """La máscara en grises. marco = (coseno, seno, x, y): lleva cada píxel de la salida a la foto original."""
    n0, n1 = tam
    k = min(1, lado / max(tam))
    w, h = max(1, round(n0 * k)), max(1, round(n1 * k))
    c, s, x0, y0 = marco
    tipo = m.get("tipo")
    if tipo == "todo":
        r = Image.new("L", (w, h), 255)
    elif tipo in ("lineal", "radial"):
        u = (np.arange(w) + .5) * n0 / w + x0
        v = ((np.arange(h) + .5) * n1 / h + y0)[:, None]
        fx, fy = c * u + s * v, c * v - s * u
        if tipo == "lineal":
            x1, y1, x2, y2 = [num(m, q) for q in ("x1", "y1", "x2", "y2")]
            dx, dy = x2 - x1, y2 - y1
            a = _suave(1 - ((fx - x1) * dx + (fy - y1) * dy) / max(1, dx * dx + dy * dy))
        else:
            g = math.radians(num(m, "giro"))
            dx, dy = fx - num(m, "x"), fy - num(m, "y")
            e = np.hypot((dx * math.cos(g) + dy * math.sin(g)) / num(m, "rx", 1, 1), (dy * math.cos(g) - dx * math.sin(g)) / num(m, "ry", 1, 1))
            a = _suave((1 - e) / max(.01, num(m, "pluma", 50, 0, 100) / 100))
        r = Image.fromarray(np.round(a * 255).astype("uint8"))
    elif tipo == "pincel":
        r = Image.new("L", (w, h), 0)
        for t in (m.get("trazos") or [])[:2000]:
            p = np.array(t.get("p") or [], float)
            if len(p) < 2 or len(p) % 2 or len(p) > 40000 or not np.isfinite(p).all():
                continue
            p = np.clip(p.reshape(-1, 2), -1e5, 1e5)
            q = np.stack([(c * p[:, 0] - s * p[:, 1] - x0) * w / n0, (s * p[:, 0] + c * p[:, 1] - y0) * h / n1], 1)
            su = num(t, "s", 50, 0, 100) / 100
            rr = num(t, "r", 50, 1, 20000) * w / n0
            sig, ra = max(.6, rr * su * .32), max(.5, rr * (1 - su * .5))
            pad = ra + 3 * sig + 2
            a0, b0 = np.floor(np.maximum(q.min(0) - pad, 0)).astype(int).tolist()
            a1, b1 = np.ceil(np.minimum(q.max(0) + pad, (w, h))).astype(int).tolist()
            if a1 <= a0 or b1 <= b0:
                continue
            # con margen, para que el desenfoque no se corte contra el borde de la foto
            mg = int(3 * sig) + 2
            z = Image.new("L", (a1 - a0 + 2 * mg, b1 - b0 + 2 * mg), 0)
            d = ImageDraw.Draw(z)
            q = q - (a0 - mg, b0 - mg)
            if len(q) > 1:
                d.line([tuple(o) for o in q], fill=255, width=max(1, round(2 * ra)))
            for i, j in q:
                d.ellipse((i - ra, j - ra, i + ra, j + ra), fill=255)
            z = z.filter(ImageFilter.GaussianBlur(sig)).crop((mg, mg, mg + a1 - a0, mg + b1 - b0))
            caja = (a0, b0, a1, b1)
            zona = r.crop(caja)
            r.paste(ImageChops.multiply(zona, ImageChops.invert(z)) if t.get("b") else ImageChops.screen(zona, z), caja)
    else:
        raise ValueError("No conozco ese tipo de máscara.")
    return ImageChops.invert(r) if m.get("inv") else r


def aplicar(im, lista, marco, tam, guardadas, ver=None):
    """Aplica las máscaras en orden. guardadas: memoria para no redibujarlas al mover una barra. ver: cuál pintar de rojo."""
    if not isinstance(lista, list) or len(lista) > 40 or not all(isinstance(m, dict) for m in lista):
        raise ValueError("Hay una máscara con datos que no entiendo.")
    lado = 1600 if max(im.size) <= 1600 else 2400

    def silueta(m):
        """La forma principal más las que se le suman, restan o cruzan, en orden."""
        r = una(m)
        for p in (m.get("partes") or [])[:40]:
            z = una(p)
            if p.get("op") == "restar":
                r = ImageChops.multiply(r, ImageChops.invert(z))
            elif p.get("op") == "cruzar":
                r = ImageChops.multiply(r, z)
            else:
                r = ImageChops.screen(r, z)
        return r if r.size == im.size else r.resize(im.size, Image.Resampling.BILINEAR)

    def una(m):
        clave = json.dumps([{k: v for k, v in m.items() if k not in ("aj", "curvas", "activa", "nombre", "partes", "op")}, marco, tam, lado], sort_keys=True)
        if clave not in guardadas:
            while len(guardadas) > 60:
                guardadas.pop(next(iter(guardadas)))
            guardadas[clave] = forma(m, tam, marco, lado)
        return guardadas[clave]

    for m in lista:
        z = ajustar(im, m) if m.get("activa", True) else None
        if z:
            entera = m.get("tipo") == "todo" and not m.get("inv") and not m.get("partes")
            im = z if entera else Image.composite(z, im, silueta(m))
    if isinstance(ver, int) and 0 <= ver < len(lista):
        im = Image.composite(Image.blend(im, Image.new("RGB", im.size, "#ff2a2a"), .55), im, silueta(lista[ver]))
    return im
