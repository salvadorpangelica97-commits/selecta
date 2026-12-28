"""Abrir fotos y RAW, y emparejar una editada con su original."""
import io
import os
import re
import struct
from pathlib import Path

import crudo
import numpy as np
from PIL import Image, ImageOps
import lugar

RAW = crudo.EXT
GIROS = {2: [0], 3: [3], 4: [1], 5: [5], 6: [4], 7: [6], 8: [2]}  # orientación EXIF -> Image.transpose
IMAGENES = lugar.IMAGENES
OMITIR = ("lightroom", "screenshots", "capturas de pantalla")


def vista_raw(p, lado):
    """La foto JPG que la cámara guarda adentro del RAW: la más chica que alcance para ese tamaño."""
    with open(p, "rb") as f:
        cab = f.read(8)
        o = {b"II": "<", b"MM": ">"}.get(cab[:2])
        if not o:
            raise ValueError("RAW desconocido")
        giro, jpgs, vistos, pend = 1, set(), set(), [struct.unpack(o + "I", cab[4:])[0]]
        primero = True
        while pend and len(vistos) < 30:
            pos = pend.pop(0)
            if not pos or pos in vistos:
                continue
            vistos.add(pos)
            f.seek(pos)
            n = struct.unpack(o + "H", f.read(2))[0]
            datos = f.read(n * 12 + 4)
            t = {}
            for i in range(min(n, len(datos) // 12)):
                tag, tipo, cant = struct.unpack_from(o + "HHI", datos, i * 12)
                if tag not in (0x111, 0x112, 0x117, 0x14A, 0x201, 0x202) or tipo not in (3, 4, 13) or cant > 64:
                    continue
                letra, ancho = ("H", 2) if tipo == 3 else ("I", 4)
                if cant * ancho <= 4:
                    b = datos[i * 12 + 8:i * 12 + 8 + cant * ancho]
                else:
                    f.seek(struct.unpack_from(o + "I", datos, i * 12 + 8)[0])
                    b = f.read(cant * ancho)
                t[tag] = struct.unpack(f"{o}{cant}{letra}", b)
            if primero:
                giro, primero = t.get(0x112, (1,))[0], False
            for a, b in ((0x201, 0x202), (0x111, 0x117)):
                if len(t.get(a, ())) == len(t.get(b, ())) == 1:
                    jpgs.add((t[a][0], t[b][0]))
            pend += t.get(0x14A, ())
            if len(datos) >= n * 12 + 4:
                pend.append(struct.unpack_from(o + "I", datos, n * 12)[0])
        mejor = None
        for pos, largo in sorted(jpgs, key=lambda x: x[1]):
            f.seek(pos)
            if f.read(2) != b"\xff\xd8":
                continue
            f.seek(pos)
            try:
                im = Image.open(io.BytesIO(f.read(largo)))
                im.draft("RGB", (lado * 2, lado * 2))
                im.load()
            except Exception:
                continue  # es el RAW en sí, no una vista previa
            if not mejor or max(im.size) > max(mejor.size):
                mejor = im
            if max(mejor.size) >= lado:
                break
    if not mejor:
        raise ValueError("Este RAW no trae vista previa")
    mejor = mejor.convert("RGB")
    for g in GIROS.get(giro, []):
        mejor = mejor.transpose(Image.Transpose(g))
    return mejor


def abrir(p, lado=20000):
    p = Path(p)
    if p.suffix.lower() in RAW:
        return crudo.abrir(p, lado, vista_raw)
    with Image.open(p) as im:
        if lado < 5000:
            im.draft("RGB", (lado * 2, lado * 2))
        im = ImageOps.exif_transpose(im)
        icc = im.info.get("icc_profile")
        if icc and b"sRGB" not in icc:
            from PIL import ImageCms
            try:
                return ImageCms.profileToProfile(im.convert("RGB"), ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"))
            except Exception:
                pass
        return im.convert("RGB")


def fecha(p):
    p = Path(p)
    if p.suffix.lower() in RAW:
        with open(p, "rb") as f:
            m = re.search(rb"20\d\d:\d\d:\d\d \d\d:\d\d:\d\d", f.read(300000))
        return m and m.group().decode()
    try:
        with Image.open(p) as im:
            return im.getexif().get_ifd(0x8769).get(36867)
    except Exception:
        return None


def raws():
    """Todos los RAW de Imágenes por nombre. Solo mira, no toca nada."""
    d = {}
    for r, ds, fs in os.walk(IMAGENES):
        ds[:] = [x for x in ds if not any(o in x.lower() for o in OMITIR)]
        for f in fs:
            if f.lower().endswith(RAW):
                d.setdefault(Path(f).stem.upper(), []).append(Path(r) / f)
    return d


def emparejar(o, e, c):
    """Recorta el original como la editada. Devuelve qué tan bien coinciden y las dos en chico."""
    e = e.copy()
    e.thumbnail((300, 300))
    l, t, r, b = [float(c.get("Crop" + k, d)) for k, d in (("Left", 0), ("Top", 0), ("Right", 1), ("Bottom", 1))]
    w, h = o.size
    mejor = (0, None)
    for x0, y0, x1, y1 in ((l, t, r, b), (1 - b, l, 1 - t, r), (t, 1 - r, b, 1 - l)):
        x = o.crop((round(x0 * w), round(y0 * h), round(x1 * w), round(y1 * h)))
        if min(x.size) < 20 or abs(np.log(x.width / x.height / (e.width / e.height))) > .04:
            continue
        x = x.resize(e.size, Image.LANCZOS)
        a, z = [np.asarray(q.convert("L").resize((48, 48)), float).ravel().argsort().argsort() for q in (x, e)]
        s = np.corrcoef(a, z)[0, 1]
        if s > mejor[0]:
            mejor = (s, np.asarray(x))
    return mejor[0], mejor[1], np.asarray(e)
