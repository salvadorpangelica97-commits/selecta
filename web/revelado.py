r"""Estilos de edición: sugiere uno para cada foto, lo muestra aplicado y deja los ajustes puestos para Lightroom.
Se aprendió de las ediciones de quien lo usa (revelado.json). La vista previa es una aproximación; Lightroom usa los ajustes exactos.
Solo escribe en las copias de PARA EDITAR, nunca en los originales."""
import io, json, os, struct, sys, threading, zlib
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import quoteattr, escape
import numpy as np
from PIL import Image, ImageChops, ImageFilter
import armar_web as A
import lugar
import carpetas as C
import revelado_motor as Z

D = json.loads((lugar.RECURSOS / "web" / "revelado.json").read_text(encoding="utf-8"))
EST = {e["id"]: e for e in D["estilos"]}
_ap = D["aprendido"]
_F = np.array([x[3] for x in _ap])
_e, _t, _fam = (np.array([x[i] for x in _ap]) for i in range(3))
_peso = np.array([x[4] for x in _ap])
MINI, GRANDE = 300, 1400
COLORES = lugar.RECURSOS / "colores"
PUERTO_COLORES = int(os.environ.get("COLORES_PUERTO") or 8794)   # el programa suelto usa otro: no se molestan
_abre = threading.Lock()


def crudo():
    """Lo que revela los RAW, compartido con Copiar colores."""
    if "crudo" not in sys.modules and str(COLORES) not in sys.path:
        sys.path.append(str(COLORES))
    import crudo as c
    return c


def colores():
    """Copiar colores, funcionando adentro del programa. Se carga recién cuando hace falta."""
    with _abre:
        if "colores" not in sys.modules:
            if not (COLORES / "colores.py").exists():
                raise ValueError("No encuentro la carpeta de Copiar colores.")
            os.environ["COLORES_PUERTO"] = str(PUERTO_COLORES)
            sys.path.append(str(COLORES))
            import colores as c
            c.servidor = c.ThreadingHTTPServer(("127.0.0.1", PUERTO_COLORES), c.H)
            threading.Thread(target=c.servidor.serve_forever, daemon=True).start()
        return sys.modules["colores"]


def referencias():
    """Mis referencias, de la más nueva a la más vieja."""
    try:
        return {"r-" + x["id"]: x["nombre"] for x in colores().guardadas()}
    except (ValueError, OSError, ImportError):
        return {}


def guardar_referencia(nombre, cuerpo):
    c = colores()
    ext = Path(nombre).suffix.lower()
    if ext not in c.TIPOS:
        raise ValueError("Ese archivo no es una foto que pueda abrir.")
    p = c.TMP / f"nueva-{threading.get_ident()}{ext}"
    p.write_bytes(cuerpo)
    try:
        try:
            ref = c.leer_ref(nombre, cuerpo, p)
        except Exception:
            raise ValueError("No pude abrir esa foto.")
        with c.candado:
            if not any(x["id"] == ref["id"] for x in c.guardadas()):
                c.guardar(ref)
    finally:
        p.unlink(missing_ok=True)
    return "r-" + ref["id"]


@lru_cache(maxsize=300)
def _tabla_ref(e, p, m):
    c = colores()
    luts, _, sug = c.cubos(*c.guardada(e[2:]), _foto(p, m, MINI))
    return ImageFilter.Color3DLUT(c.N.N, (np.clip(luts[sug], 0, 255).transpose(2, 1, 0, 3) / 255).astype("f4").ravel())


def tabla_ref(e, p):
    return _tabla_ref(e, str(p), p.stat().st_mtime_ns)


def a_mano(r, e=""):
    """Abre una foto en el editor de Copiar colores, arrancando con el estilo elegido."""
    c, p = colores(), C.ruta_segura(r, C.FOTO + C.RAW)
    with c.candado:
        c.quitar("foto")
        if e[:2] == "r-":
            c.usar(e[2:])
        else:
            raw = p.suffix.lower() in C.RAW
            b = io.BytesIO()
            aplicar(foto(p, GRANDE), e, raw, p).save(b, "JPEG", quality=95, subsampling=0)
            c.recibir("ref", (EST[e]["n"] if e in EST else "Sin estilo") + ".jpg", b.getvalue())
            c.recibir("orig", p.name, p.read_bytes())
        c.recibir("foto", p.name, p.read_bytes())
    return {"url": f"http://127.0.0.1:{PUERTO_COLORES}/"}


def lab(x):
    x = Z.lin(np.clip(x, 0, 1)) @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]]) / np.array([.9505, 1, 1.089])
    f = np.where(x > .008856, np.cbrt(x), 7.787 * x + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


@lru_cache(maxsize=60)
def _foto(p, m, lado):
    im = C.abrir(Path(p), lado)
    im.thumbnail((lado, lado), Image.LANCZOS)
    return im


def foto(p, lado):
    return _foto(str(p), p.stat().st_mtime_ns, lado)


def rasgos(p):
    q = lab(np.asarray(foto(p, MINI).resize((48, 48), Image.BOX), float).reshape(-1, 3) / 255)
    L, c = q[:, 0], np.hypot(q[:, 1], q[:, 2])
    return np.array([L.mean() / 25, L.std() / 12, np.percentile(L, 5) / 20, np.percentile(L, 50) / 28, np.percentile(L, 95) / 20,
                     (L < 15).mean() * 3, q[:, 1].mean() / 12, q[:, 2].mean() / 14, c.mean() / 14, np.percentile(c, 95) / 30])


def _cielo(p):
    """Si arriba hay sobre todo cielo: azul o gris parejo, y más claro que lo de abajo."""
    q = lab(np.asarray(foto(p, MINI).resize((24, 24), Image.BOX), float) / 255)[:12]
    azul = (q[..., 2] < -7) & (q[..., 1] < 12) & (q[..., 0] > 18)
    return bool(azul.mean() > .7)


def tema(p, k, f):
    """Para ordenar los inspirados en otros: de qué es la foto."""
    r = p.relative_to(A.IMAGENES).as_posix().lower()
    s = set()
    for claves, n in ((("shows", "festival"), "show"), (("fauna", "pajaro"), "fauna"), (("nieve", "ski"), "nieve"), (("paisaje", "campo", "cañon"), "paisaje"),
                      (("deporte", "futsal", "turismo"), "deporte"), (("retrato", "familia"), "retrato"), (("gastronom", "panader", "restaurant"), "comida"), (("urbano",), "calle"), (("sepia",), "sepia")):
        if any(c in r or c in k.lower() for c in claves):
            s.add(n)
    if f[0] < .9:
        s.add("noche")
    if f[6] < -.4 and "show" not in s:   # más verde que otra cosa: plantas
        s.add("verde")
    if not s & {"show", "nieve"} and _cielo(p):
        s.add("cielo")
    return s


def sugerir(r, k=""):
    """Los estilos de quien lo usa ordenados por lo que haría él, y los de otros por el tema de la foto."""
    p = C.ruta_segura(r, C.FOTO + C.RAW)
    f = rasgos(p)
    w = np.exp(-((_F - f) ** 2).sum(1) / 4.5) * _peso
    w = w * (1 + 30 * ((_t == k) if k else 0) + 3 * (_fam == p.relative_to(A.IMAGENES).parts[0])) + 1e-9 * _peso
    pts = {i: float(w[_e == i].sum()) for i, e in EST.items() if e["mio"]}
    s = tema(p, k, f)
    if ("nieve" in s or "fauna" in s) and "noche" in s:
        s.discard("noche")
    otros = {i: len(s & set(e["va"].split())) - .01 * j for j, (i, e) in enumerate(EST.items()) if not e["mio"]}
    return {"mios": sorted(pts, key=lambda i: -pts[i]), "otros": sorted(otros, key=lambda i: -otros[i])}


@lru_cache(maxsize=64)
def tabla(e, raw):
    """El estilo entero en una tabla de colores: se calcula una vez y después aplicarlo es instantáneo."""
    n = 33
    g = np.linspace(0, 1, n)
    b, v, r = np.meshgrid(g, g, g, indexing="ij")
    s = {**EST[e]["s"], "_raw": raw}
    return ImageFilter.Color3DLUT(n, Z.aplicar(np.stack([r, v, b], -1).reshape(-1, 3), s, D["motor"]).astype("f4").ravel())


def aplicar(im, e, raw, p=None):
    if e[:2] == "r-":
        return im.filter(tabla_ref(e, p))
    if e not in EST:
        return im
    s = EST[e]["s"]
    im = im.filter(tabla(e, raw))
    c, lado = Z.num(s, "Clarity2012") * .5 + Z.num(s, "Dehaze") * .2, max(im.size)
    if abs(c) >= 3:
        chica = im.copy()
        chica.thumbnail((700, 700))
        suave = chica.filter(ImageFilter.GaussianBlur(max(chica.size) * .02)).resize(im.size, Image.BILINEAR)
        im = Image.blend(suave, im, 1 + c / 100)
    v = Z.num(s, "PostCropVignetteAmount") / 100
    if v < 0:
        x, y = np.meshgrid(np.linspace(-1, 1, 96), np.linspace(-1, 1, 96))
        q = np.clip((np.hypot(x, y) - .55) / .85, 0, 1)
        m = Image.fromarray(((1 + v * .55 * q * q * (3 - 2 * q)) * 255).astype("u1")).resize(im.size, Image.BICUBIC)
        im = ImageChops.multiply(im, Image.merge("RGB", (m, m, m)))
    a = Z.num(s, "GrainAmount")
    if a >= 10:
        rng = np.random.default_rng(7)
        t = max(1, lado // 1400)
        g = rng.normal(128, a * .3, (im.height // t + 1, im.width // t + 1)).clip(0, 255).astype("u1")
        g = Image.fromarray(g).resize(im.size, Image.BILINEAR)
        im = ImageChops.add(im, Image.merge("RGB", (g, g, g)), 1, -128)
    return im


def vista(r, e, lado):
    p = C.ruta_segura(r, C.FOTO + C.RAW)
    b = io.BytesIO()
    aplicar(foto(p, MINI if lado <= MINI else GRANDE), e, p.suffix.lower() in C.RAW, p).save(b, "JPEG", quality=80 if lado <= MINI else 88)
    return b.getvalue()


def para(rutas):
    """De cada foto: los estilos en orden y la pestaña donde iría."""
    if not C.ULTIMOS:
        C.listar()
    v, salida = C.ULTIMOS, []
    for r in rutas:
        try:
            p = C.ruta_segura(r, C.FOTO + C.RAW)
            k, por = v.adivinar(p, [r], v.web_de(r))
            salida.append({"r": r, "k": k, "por": por, **sugerir(r, k)})
        except Exception:
            salida.append({"r": r, "k": "", "por": "", "mal": 1, "mios": [], "otros": []})
    refs = referencias()
    return {"fotos": salida, "refs": list(refs), "estilos": {**{i: {"n": e["n"], "de": e["de"]} for i, e in EST.items()},
                                                             **{i: {"n": Path(n).stem, "de": "Copia los colores de " + n} for i, n in refs.items()}}}


# ---------- ajustes para Lightroom ----------
_X = (0, 64, 128, 192, 255)


def _armar(v):
    """16 números -> ajustes: curva general, curvas roja y azul, saturación y virado de sombras y luces."""
    s = {}
    for k, n, y in (("", _X, v[:5]), ("Red", (0, 128, 255), v[5:8]), ("Blue", (0, 128, 255), v[8:11])):
        y = np.maximum.accumulate(np.clip(np.array(n) + np.asarray(y) * 100, 0, 255))
        s["ToneCurvePV2012" + k] = [f"{a}, {b:.6g}" for a, b in zip(n, y)]
    s["Saturation"] = float(np.clip(v[11] * 100, -100, 60))
    for k, a, b in (("Shadow", *v[12:14]), ("Highlight", *v[14:16])):
        s[f"SplitToning{k}Hue"], s[f"SplitToning{k}Saturation"] = float(np.degrees(np.arctan2(b, a)) % 360), float(min(100, np.hypot(a, b) * 100))
    return s


def imitar(e, p, raw):
    """Los controles de Lightroom que más se acercan a los colores de una referencia."""
    im = foto(p, MINI)
    x = np.asarray(im.resize((24, 24), Image.BOX), float).reshape(-1, 3) / 255
    y = lab(np.asarray(im.filter(tabla_ref(e, p)).resize((24, 24), Image.BOX), float).reshape(-1, 3) / 255) / 10
    f = lambda v: (lab(Z.aplicar(x, {**_armar(v), "_raw": raw}, D["motor"])) / 10 - y).ravel()
    v, lam, r = np.zeros(16) + 1e-3, .5, None
    r = f(v)
    for _ in range(14):
        J = np.stack([(f(v + d) - r) / .01 for d in np.eye(16) * .01], 1)
        n = v - np.linalg.solve(J.T @ J + np.eye(16) * (lam + .3), J.T @ r + .3 * v)
        rn = f(n)
        if (rn ** 2).sum() < (r ** 2).sum():
            v, r, lam = n, rn, lam * .4
        else:
            lam *= 6
    s = _armar(v)
    return {k: [", ".join(str(round(float(q))) for q in a.split(",")) for a in w] if isinstance(w, list) else str(round(w)) for k, w in s.items()}


def ajustes_para(e, p, raw):
    if e in EST:
        return EST[e]["s"]
    return imitar(e, p, raw)


def xmp(s, raw):
    s = dict(s)
    a = {"Version": "18.0", "ProcessVersion": "15.4", "HasSettings": "True", "AlreadyApplied": "False"}
    if raw:
        a.update(WhiteBalance="As Shot", CameraProfile="Adobe Standard")
    listas = ""
    for k, v in s.items():
        if isinstance(v, list):
            listas += f"\n   <crs:{k}>\n    <rdf:Seq>" + "".join(f"\n     <rdf:li>{escape(x)}</rdf:li>" for x in v) + f"\n    </rdf:Seq>\n   </crs:{k}>"
        elif v not in (None, ""):
            a[k] = v
    if any(Z.puntos(s, "ToneCurvePV2012" + c) is not None for c in ("", "Red", "Green", "Blue")):
        a["ToneCurveName2012"] = "Custom"
    if raw and D["look"]:
        listas += "\n   " + D["look"]
    at = "".join(f"\n   crs:{k}={quoteattr(str(v))}" for k, v in a.items())
    return (f'<x:xmpmeta xmlns:x="adobe:ns:meta/">\n <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">\n  <rdf:Description rdf:about=""\n'
            f'   xmlns:crs="http://ns.adobe.com/camera-raw-settings/1.0/"{at}>{listas}\n  </rdf:Description>\n </rdf:RDF>\n</x:xmpmeta>').encode()


def con_xmp(datos, x):
    """El mismo archivo JPG o PNG con los ajustes adentro. La imagen no se vuelve a comprimir."""
    x = '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'.encode() + x + b'\n<?xpacket end="w"?>'
    if datos[:2] == b"\xff\xd8":
        ns, sale, i, puesto = b"http://ns.adobe.com/xap/1.0/\0", [b"\xff\xd8"], 2, False
        seg = b"\xff\xe1" + struct.pack(">H", len(ns) + len(x) + 2) + ns + x
        while datos[i] == 0xFF and datos[i + 1] != 0xDA:
            if datos[i + 1] == 0xFF:
                i += 1
                continue
            n = struct.unpack(">H", datos[i + 2:i + 4])[0] + 2
            s = datos[i:i + n]
            if not puesto and not (s[1] == 0xE0 or s[1] == 0xE1 and s[4:8] == b"Exif"):
                sale.append(seg)
                puesto = True
            if not (s[1] == 0xE1 and s[4:].startswith((ns, b"http://ns.adobe.com/xmp/extension/"))):
                sale.append(s)
            i += n
        return b"".join(sale + ([] if puesto else [seg]) + [datos[i:]])
    if datos[:8] == b"\x89PNG\r\n\x1a\n":
        cuerpo = b"iTXtXML:com.adobe.xmp\0\0\0\0\0" + x
        nuevo, sale, i = struct.pack(">I", len(cuerpo) - 4) + cuerpo + struct.pack(">I", zlib.crc32(cuerpo)), [datos[:8]], 8
        while i < len(datos):
            n = struct.unpack(">I", datos[i:i + 4])[0] + 12
            if not datos[i + 4:i + n].startswith(b"iTXtXML:com.adobe.xmp"):
                sale.append(datos[i:i + n])
            if datos[i + 4:i + 8] == b"IHDR":
                sale.append(nuevo)
            i += n
        return b"".join(sale)
    raise ValueError("A ese tipo de archivo no se le pueden poner ajustes.")


def poner(copia, e):
    """Deja el estilo puesto en una copia de PARA EDITAR: al importarla, Lightroom la muestra ya editada."""
    if e not in EST and e[:2] != "r-":
        return False
    if A.EDITAR not in copia.relative_to(A.IMAGENES).parts[:1]:
        raise ValueError("Solo se tocan las copias de " + A.EDITAR)
    raw = copia.suffix.lower() in C.RAW
    if not raw and copia.suffix.lower() not in (".jpg", ".jpeg", ".png"):
        return False
    destino = copia.with_suffix(".xmp") if raw else copia
    x = xmp(ajustes_para(e, copia, raw), raw)
    datos = x if raw else con_xmp(copia.read_bytes(), x)
    tmp = destino.with_name(destino.name + ".parcial")
    tmp.write_bytes(datos)
    tmp.replace(destino)
    return True


def terminar(copia, e, carpeta, nombre):
    """La foto lista para subir, sin pasar por Lightroom."""
    raw = copia.suffix.lower() in C.RAW
    im = aplicar(C.abrir(copia, 4000), e, raw, copia)
    im.thumbnail((4000, 4000), Image.LANCZOS)
    extra = {}
    try:
        with Image.open(copia) as q:
            ex = q.getexif()
            fecha = ex.get_ifd(0x8769).get(0x9003) or ex.get(0x132)
            if q.info.get("icc_profile") and not raw:
                extra["icc_profile"] = q.info["icc_profile"]
        if fecha:
            nuevo = Image.Exif()
            nuevo[0x132] = str(fecha)
            extra["exif"] = nuevo.tobytes()
    except Exception:
        pass
    n, k = nombre, 1
    while (carpeta / (n + ".jpg")).exists():
        k += 1
        n = f"{nombre}-{k}"
    tmp = carpeta / (n + ".parcial")
    im.save(tmp, "JPEG", quality=94, subsampling=0, **extra)
    tmp.replace(carpeta / (n + ".jpg"))
