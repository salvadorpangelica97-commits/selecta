"""Revela RAW con LibRaw (rawpy, licencia MIT): sirve para cámaras nuevas y para los que traen adentro una foto chica."""
import io

import numpy as np
from PIL import Image

EXT = (".arw", ".nef", ".dng", ".cr2", ".cr3", ".raf", ".orf", ".rw2", ".pef", ".srw", ".nrw")
VUELTA = {3: 180, 5: 90, 6: 270}   # cómo dice LibRaw que estaba la cámara -> giro de Pillow


def vista(p):
    """La foto que la cámara guardó adentro, en cualquier marca."""
    import rawpy
    with rawpy.imread(str(p)) as r:
        t, giro = r.extract_thumb(), VUELTA.get(r.sizes.flip, 0)
    im = Image.open(io.BytesIO(t.data)) if t.format == rawpy.ThumbFormat.JPEG else Image.fromarray(t.data)
    im = im.convert("RGB")
    return im.rotate(giro, expand=True) if giro and im.width > im.height else im


def igualar(im, como):
    """Le da los colores y la luz de la foto de la cámara, para que se vea igual pero con todo el detalle."""
    q = np.linspace(0, 1, 129)
    a, b = [np.asarray(x.convert("RGB").resize((384, 384), Image.BOX), float).reshape(-1, 3) for x in (im, como)]
    tabla = []
    for c in range(3):
        x, y = np.quantile(a[:, c], q), np.quantile(b[:, c], q)
        x, n = np.unique(x, return_index=True)
        tabla += np.interp(np.arange(256), np.r_[-1, x, 256], np.r_[min(y[0], 0), y[n], 255]).round().clip(0, 255).astype(int).tolist()
    return im.point(tabla)


def revelar(p, lado, como=None):
    import rawpy
    with rawpy.imread(str(p)) as r:
        media = lado <= max(r.sizes.width, r.sizes.height) / 2
        im = Image.fromarray(r.postprocess(use_camera_wb=True, half_size=media, output_bps=8))
    return igualar(im, como) if como else im


def _entero(p):
    import rawpy
    with rawpy.imread(str(p)) as r:
        return max(r.sizes.width, r.sizes.height)


def abrir(p, lado, leer):
    """leer: la forma rápida, que usa la foto de adentro. Si no alcanza para ese tamaño, se revela el RAW."""
    im = None
    for f in (lambda: leer(p, lado), lambda: vista(p)):
        try:
            im = f()
            break
        except Exception:
            pass
    if im and max(im.size) >= min(lado, 1500):
        try:
            if lado < 2000 or max(im.size) >= min(lado, _entero(p)) * .9:
                return im
        except Exception:
            return im
    try:
        return revelar(p, lado, im)
    except Exception:
        if im:
            return im
        raise ValueError("Este RAW no se puede abrir")
