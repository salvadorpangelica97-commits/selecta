"""Encuentra las ráfagas, fotos casi iguales sacadas seguidas, y dice cuál salió más nítida. Compara con imagehash."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import imagehash
import numpy as np
from PIL import Image
import carpetas as C

MEDIDAS = C.A.AQUI / "cache_rafagas.json"


def momento(p):
    """Cuándo se sacó, en segundos. Si el archivo no lo dice, cuándo se guardó."""
    try:
        e = Image.Exif()
        if p.suffix.lower() in C.RAW:
            with open(p, "rb") as f:
                e.load_from_fp(f)
                e = e.get_ifd(0x8769)
        else:
            with Image.open(p) as im:
                e = im.getexif().get_ifd(0x8769)
        s = str(e.get(0x9291, "")).strip("\x00 ")
        return datetime.strptime(str(e[0x9003]).strip("\x00 "), "%Y:%m:%d %H:%M:%S").timestamp() + (float("0." + s) if s.isdigit() else 0)
    except Exception:
        return p.stat().st_mtime


def nitidez(im):
    """Mira las zonas con más detalle: así cuenta el foco en el motivo y no el fondo desenfocado."""
    g = im.convert("L")
    g.thumbnail((1600, 1600), Image.LANCZOS)
    a = np.asarray(g, np.float32)
    b = a[1:-1, 1:-1] * 4 - a[:-2, 1:-1] - a[2:, 1:-1] - a[1:-1, :-2] - a[1:-1, 2:]
    h, w = b.shape[0] // 40, b.shape[1] // 40
    z = b[:h * 40, :w * 40].reshape(h, 40, w, 40).std(axis=(1, 3)).ravel()
    z.sort()
    return round(float(z[-max(1, len(z) // 20):].mean()), 2)


def medir(p):
    try:
        im = C.abrir(p, 1600)
        return [str(imagehash.dhash(im)), nitidez(im), momento(p)]
    except Exception:
        return None


def buscar(rutas):
    """[{mejor, fotos}] con las rutas de cada ráfaga. El RAW y el JPG de la misma toma cuentan como una."""
    ps = [C.ruta_segura(r, C.FOTO + C.RAW) for r in rutas[:3000]]
    m = C.recordar(MEDIDAS, ps, medir, guardar_todo=True)
    tomas = {}
    for p in ps:
        if m[p]:
            tomas.setdefault((p.parent, p.stem.lower()), []).append(p)
    # de cada toma se mide un solo archivo, siempre del mismo tipo que el resto
    datos = []
    for (carpeta, _), l in tomas.items():
        p = min(l, key=lambda x: (x.suffix.lower() not in C.RAW, x.name))
        h, n, t = m[p]
        datos.append((str(carpeta), t, p.name, p, l, imagehash.hex_to_hash(h), n))
    datos.sort(key=lambda d: d[:3])
    grupos = []
    for d in datos:
        a = grupos[-1][-1] if grupos else None
        if a and a[0] == d[0]:
            seg, dif = d[1] - a[1], a[5] - d[5]
            if (seg <= 2 and dif <= 22) or (seg <= 8 and dif <= 14) or (seg <= 60 and dif <= 7):
                grupos[-1].append(d)
                continue
        grupos.append([d])
    rel = lambda p: p.relative_to(C.A.IMAGENES.resolve()).as_posix()
    return {"rafagas": [{"mejor": rel(max(g, key=lambda d: d[6])[3]), "fotos": [rel(p) for d in g for p in d[4]]} for g in grupos if len(g) > 1]}
