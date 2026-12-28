r"""Arma la web pública con lo que hay en el programa (mismas fotos, mismo orden).

Lee   ..\datos\estado.json  y busca cada foto original en Imágenes (solo lectura).
Crea  sitio\                que es lo que se publica.
Uso:  python armar_web.py
"""
import hashlib, html, io, json, os, re, time, unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image, ImageOps, ImageChops, ImageStat
import lugar

AQUI = lugar.DATOS                    # lo propio de cada persona
DATOS = AQUI / "datos"
IMAGENES = lugar.IMAGENES
SITIO = AQUI / "sitio"
CONFIG = AQUI / "config.json"
CFG = {}
ORIGINALES = AQUI / "originales"      # fotos agregadas que no están en Imágenes
CACHE = AQUI / "cache_originales.json"  # qué archivo de Imágenes es cada foto (se rehace solo)
# carpeta, lado mayor en píxeles (nunca agranda) y calidad
TAMANOS = (("g", 1600, 84), ("m", 900, 78))  # si cambia, se rehacen todas al publicar
EDITAR = "PARA EDITAR"               # carpeta de Imágenes con las fotos que van a Lightroom
OMITIR = ("lightroom", "screenshots", "capturas de pantalla")


_indice = [0, {}]


def indice():
    # recorrer Imágenes una vez por minuto alcanza
    if time.time() - _indice[0] > 60:
        _indice[:] = [time.time(), recorrer()]
    return _indice[1]


def recorrer():
    d = {}
    for raiz, dirs, archivos in os.walk(IMAGENES):
        dirs[:] = [x for x in dirs if not any(o in x.lower() for o in OMITIR)]
        if Path(raiz).parent.name == EDITAR:  # ahí hay copias, no originales
            continue
        for a in archivos:
            if a.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                d.setdefault(a.lower(), []).append(Path(raiz) / a)
    return d


def firma(p):
    with Image.open(p) as im:
        im.draft("RGB", (256, 256))
        return ImageOps.exif_transpose(im).convert("RGB").resize((16, 16), Image.BOX)


def original(foto, idx):
    """El archivo de Imágenes que de verdad es esta foto; si no hay, la copia del planner."""
    copia = DATOS / foto["dataUrl"]
    base, mejor = firma(copia), (12, None)
    for c in idx.get((foto.get("filename") or "").lower(), []):
        try:
            dif = sum(ImageStat.Stat(ImageChops.difference(base, firma(c))).mean) / 3
            # a igual parecido, la de mayor tamaño
            if dif < mejor[0] - 0.5 or (mejor[1] and abs(dif - mejor[0]) <= 0.5
                                        and c.stat().st_size > mejor[1].stat().st_size):
                mejor = (dif, c)
        except OSError:
            pass
    return mejor[1]


def clasificar(ruta):
    if ruta:
        rel = str(ruta.relative_to(IMAGENES)).upper()
        for clave, rama, evento in CFG["trabajos"]:
            if clave.upper() in rel:
                return rama, evento
        if rel.startswith("DEPORTE"):
            return "DEPORTES", ""
    return "SHOWS", ""


def autoria():
    """Tu nombre y copyright, para guardar adentro de cada foto."""
    n = CFG["nombre"]
    derechos = f"{n}. Todos los derechos reservados."
    ascii_ = lambda s: unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    e = Image.Exif()
    e[0x13B], e[0x8298] = ascii_(n), "Copyright " + ascii_(derechos)
    x = html.escape
    xmp = ('<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description rdf:about="" '
           'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:xmpRights="http://ns.adobe.com/xap/1.0/rights/" xmpRights:Marked="True">'
           f'<dc:creator><rdf:Seq><rdf:li>{x(n)}</rdf:li></rdf:Seq></dc:creator><dc:rights><rdf:Alt><rdf:li xml:lang="x-default">© {x(derechos)}</rdf:li></rdf:Alt></dc:rights>'
           '</rdf:Description></rdf:RDF></x:xmpmeta>')
    return {"exif": e.tobytes(), "xmp": xmp.encode("utf-8")}


def exportar(origen, i, rehacer=0):
    for carpeta, lado, cal in TAMANOS:
        sal = SITIO / carpeta / f"{i}.webp"
        if sal.exists() and sal.stat().st_mtime >= rehacer:
            continue
        with Image.open(origen) as im:
            im.draft("RGB", (lado, lado))
            perfil = im.info.get("icc_profile")
            # sin_girar: fotos que la cámara marcó de costado y van como están en el archivo
            im = (im if i in CFG["sin_girar"] else ImageOps.exif_transpose(im)).convert("RGB")
            im.thumbnail((lado, lado), Image.LANCZOS)
            tmp = sal.with_suffix(".tmp")
            # del original no pasa nada: ni ubicación ni datos de cámara. Solo van tu nombre y copyright
            im.save(tmp, "WEBP", quality=cal, method=4, icc_profile=perfil, **autoria())
            tmp.replace(sal)


SIN_EDITAR = "Sin editar, tal como salió de la cámara."


def leer_config():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8")) if CONFIG.exists() else {}
    for k, v in (("nombre", "Tu nombre"), ("bio", "Fotografía"), ("usuario", ""), ("url", ""), ("trabajos", []), ("orden", []), ("nombres", {}), ("portadas", {}), ("ocultas", []), ("inicio", ""), ("asignadas", {}), ("album", []), ("extras", []),
                 ("orden_fotos", {}), ("nuevos", []), ("apagados", []), ("descartadas", []), ("encuadres", {}), ("sin_girar", []), ("reemplazos", {}), ("pies", {}), ("pausada", False)):
        cfg.setdefault(k, v)
    return cfg


def catalogar():
    """Todas las fotos del programa (también las ocultas), con su original y su trabajo."""
    global CFG
    CFG = leer_config()
    estado = {"highlights": [], "feedCells": []}
    pedidas, vistas, ramas = [], set(), {}
    for h in estado["highlights"]:
        for f in h["photos"]:
            if f and f.get("dataUrl"):
                ramas[f["dataUrl"]] = h["name"]
    for f in estado["feedCells"] + [f for h in estado["highlights"] for f in h["photos"]]:
        if f and (f.get("dataUrl") or "").startswith("fotos/") and f["dataUrl"] not in vistas:
            vistas.add(f["dataUrl"])
            pedidas.append(f)
    cache = leer_cache()
    faltan = [f for f in pedidas if not Path(cache.get(f["dataUrl"], "?")).exists()]
    if faltan:
        idx = indice()
        with ThreadPoolExecutor(8) as ex:
            for f, r in zip(faltan, ex.map(lambda f: original(f, idx), faltan)):
                cache.pop(f["dataUrl"], None)
                if r:
                    cache[f["dataUrl"]] = str(r)
        escribir(CACHE, cache)
    rutas = [Path(cache[f["dataUrl"]]) if f["dataUrl"] in cache else None for f in pedidas]
    fotos = []
    for f, r in zip(pedidas, rutas):
        rama, evento = clasificar(r)
        # sin trabajo asignado, va con el nombre de su rama (Personales, Comerciales...)
        fotos.append({"i": Path(f["dataUrl"]).stem, "src": f["dataUrl"], "original": r or DATOS / f["dataUrl"],
                      "k": CFG["asignadas"].get(Path(f["dataUrl"]).stem) or evento or ramas.get(f["dataUrl"], rama).capitalize()})
    # fotos que están en Imágenes y no en el planner: solo para "Ver álbum entero"
    del_planner = {Path(v).stem for v in vistas}
    for e in CFG["extras"]:
        r = AQUI / e["archivo"] if e.get("archivo") else IMAGENES / e["ruta"]
        if e["i"] not in del_planner and r.exists():
            fotos.append({"i": e["i"], "src": f"fotos/{e['i']}.jpg", "original": r,
                          "k": CFG["asignadas"].get(e["i"], e["trabajo"])})
    album = set(CFG["album"])
    # fotos que ahora van con una versión editada: mismo lugar en la web, otro archivo
    for f in fotos:
        r = IMAGENES / CFG["reemplazos"][f["i"]] if f["i"] in CFG["reemplazos"] else None
        if r and r.exists():
            f["original"], f["src"] = r, "grande/" + f["i"]
            CFG["sin_girar"] = [i for i in CFG["sin_girar"] if i != f["i"]]
    for f in fotos:
        if f["i"] in CFG["sin_girar"]:
            f["src"] = "grande/" + f["i"]
        f["album"] = f["i"] in album
        f["pie"] = CFG["pies"].get(f["i"], "")
        if f["i"] in CFG["reemplazos"]:  # ya va una versión editada
            f["pie"] = f["pie"].replace(SIN_EDITAR, "").replace("Sin editar.", "").strip()
    # el orden elegido en el panel, trabajo por trabajo
    for k, ids in CFG["orden_fotos"].items():
        lugar = {i: n for n, i in enumerate(ids)}
        huecos = [n for n, f in enumerate(fotos) if f["k"] == k]
        suyas = sorted((fotos[n] for n in huecos), key=lambda f: lugar.get(f["i"], -1))
        for n, f in zip(huecos, suyas):
            fotos[n] = f
    return fotos


def leer_cache():
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def escribir(p, d):
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def miniatura_web(crudo):
    """Nombre y miniatura de una foto, como las guarda el panel."""
    try:
        with Image.open(io.BytesIO(crudo)) as im:
            im.draft("RGB", (840, 840))
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((420, 420), Image.LANCZOS)
    except Exception:
        raise ValueError("No se pudo leer")
    b = io.BytesIO()
    im.save(b, "JPEG", quality=85)
    b = b.getvalue()
    return hashlib.sha1(b).hexdigest()[:20], b


def agregar(crudo, nombre, trabajo):
    """Suma una foto a la web. Usa el archivo de Imágenes si es el mismo; si no, guarda una copia."""
    i, b = miniatura_web(crudo)
    ruta = next((c for c in indice().get(nombre.lower(), [])
                 if c.stat().st_size == len(crudo) and c.read_bytes() == crudo), None)
    cfg = leer_config()
    for e in cfg["extras"]:
        if e["i"] == i or (ruta and e.get("ruta") and IMAGENES / e["ruta"] == ruta):
            return {"i": e["i"], "ya": True}
    if ruta:
        en_feed = {f["i"]: f for f in catalogar()}
        for f in en_feed.values():
            if Path(f["original"]) == ruta:
                return {"i": f["i"], "ya": True}
    extra = {"i": i, "trabajo": trabajo}
    if ruta:
        extra["ruta"] = str(ruta.relative_to(IMAGENES))
    else:
        ORIGINALES.mkdir(exist_ok=True)
        ext = Path(nombre).suffix.lower()
        destino = ORIGINALES / f"{i}{ext if ext in ('.jpg', '.jpeg', '.png', '.webp') else '.jpg'}"
        destino.write_bytes(crudo)
        extra["archivo"] = f"originales/{destino.name}"
    (DATOS / "fotos" / f"{i}.jpg").write_bytes(b)
    cfg["extras"].append(extra)
    escribir(CONFIG, cfg)
    return {"i": i, "src": f"fotos/{i}.jpg"}


def ordenar(fotos):
    orden = CFG["orden"] + [e for _, _, e in CFG["trabajos"]]
    return sorted({f["k"] for f in fotos}, key=lambda e: (orden.index(e) if e in orden else 999, e))


def marcar_pausa(si):
    cfg = leer_config()
    cfg["pausada"] = si
    escribir(CONFIG, cfg)


def para_panel(fotos=None):
    """Lo que necesita el botón "Mi web" del programa."""
    fotos = fotos or catalogar()
    ocultas = set(CFG["ocultas"])
    trabajos = []
    for k in ordenar(fotos + [{"k": k} for k in CFG["nuevos"]]):
        suyas = [f["i"] for f in fotos if f["k"] == k]
        p = CFG["portadas"].get(k)
        trabajos.append({"k": k, "n": CFG["nombres"].get(k, k), "off": k in CFG["apagados"],
                         "portada": p if p in suyas else suyas[0] if suyas else "", "enc": CFG["encuadres"].get(k)})
    return {"trabajos": trabajos, "inicio": CFG["inicio"], "pausada": CFG["pausada"],
            "datos": {c: CFG[c] for c in ("nombre", "bio", "usuario")},
            "fotos": [{"i": f["i"], "src": f["src"], "k": f["k"], "oculta": f["i"] in ocultas,
                       "album": f["album"], "pie": f["pie"]} for f in fotos]}


def encuadre(e):
    """Cómo se acomoda la foto de portada: i, la foto; pc y cel, [horizontal %, vertical %, zoom]."""
    lim = lambda v: [round(min(100, max(0, float(v[0]))), 1), round(min(100, max(0, float(v[1]))), 1), round(min(3, max(1, float(v[2]))), 2)]
    return {"i": str(e["i"]), "pc": lim(e["pc"]), "cel": lim(e["cel"])}


def guardar_panel(d):
    """Guarda lo elegido en el panel. No toca las fotos ni el planner."""
    nombres = {str(k): str(v).strip()[:60] for k, v in d["nombres"].items() if str(v).strip()}
    cfg = leer_config()
    cfg.update(orden=[str(k) for k in d["orden"]], nombres={k: v for k, v in nombres.items() if v != k},
               portadas={str(k): str(v) for k, v in d["portadas"].items()},
               ocultas=[str(i) for i in d["ocultas"]], inicio=str(d["inicio"]))
    if "album" in d:
        cfg["album"] = [str(i) for i in d["album"]]
    if "orden_fotos" in d:
        cfg["orden_fotos"] = {str(k): [str(i) for i in v] for k, v in d["orden_fotos"].items()}
    if "pies" in d:
        cfg["pies"] = {str(i): " ".join(str(v).split())[:300] for i, v in d["pies"].items() if str(v).strip()}
    if "encuadres" in d:
        cfg["encuadres"] = {str(k): encuadre(e) for k, e in d["encuadres"].items()}
    for c in ("nuevos", "apagados"):
        if c in d:
            cfg[c] = [str(k) for k in d[c]]
    cfg["asignadas"].update({str(i): str(k) for i, k in d.get("movidas", {}).items()})
    for c in ("nombre", "bio", "usuario"):
        if c in d.get("datos", {}) and (c == "usuario" or str(d["datos"][c]).strip()):
            cfg[c] = str(d["datos"][c]).strip()[:120]
    escribir(CONFIG, cfg)


def main():
    for c in ("g", "m"):
        (SITIO / c).mkdir(parents=True, exist_ok=True)
    todas = catalogar()
    ocultas, apagados = set(CFG["ocultas"]), set(CFG["apagados"])
    fotos = [f for f in todas if f["i"] not in ocultas and f["k"] not in apagados]
    if not fotos:
        raise ValueError("No queda ninguna foto visible para armar la web.")
    # un trabajo sin ninguna foto a la vista muestra directamente su álbum
    con_vista = {f["k"] for f in fotos if not f["album"]}
    for f in fotos:
        f["album"] = f["album"] and f["k"] in con_vista
    fotos.sort(key=lambda f: f["album"])
    ids = [f["i"] for f in fotos]
    # si cambiaron los tamaños, rehace las fotos anteriores a ese cambio
    marca = AQUI / "tamanos.json"
    try:
        v = json.loads(marca.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        v = {}
    if v.get("t") != str(TAMANOS):
        v = {"t": str(TAMANOS), "desde": time.time()}
        escribir(marca, v)
    # las que vienen de PARA EDITAR se rehacen si cambió el archivo (o si se deshizo el cambio)
    marca, antes = AQUI / "editadas.json", {}
    if marca.exists():
        antes = json.loads(marca.read_text(encoding="utf-8"))
    ahora = {f["i"]: f"{f['original']}|{(s := f['original'].stat()).st_mtime_ns}|{s.st_size}" for f in fotos
             if IMAGENES / EDITAR in Path(f["original"]).parents}
    ya = time.time()
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(lambda f: exportar(f["original"], f["i"], v["desde"] if antes.get(f["i"]) == ahora.get(f["i"]) else ya), fotos))
    if ahora != antes:
        escribir(marca, ahora)
    # las ocultas y las que sacaste del planner no quedan en la carpeta que se publica
    validos = set(ids)
    for c in ("g", "m"):
        for p in (SITIO / c).iterdir():
            if p.stem not in validos:
                p.unlink()
    claves = ordenar(fotos)
    trabajos = []
    for k in claves:
        suyas = [f["i"] for f in fotos if f["k"] == k and not f["album"]]
        p = CFG["portadas"].get(k)
        f, e = p if p in suyas else suyas[0], CFG["encuadres"].get(k)
        trabajos.append({"n": CFG["nombres"].get(k, k), "f": f, **({"e": [e["pc"], e["cel"]]} if e and e["i"] == f else {})})
    inicio = claves.index(CFG["inicio"]) if CFG["inicio"] in claves else 0
    with Image.open(SITIO / "g" / f"{trabajos[inicio]['f']}.webp") as im:
        ImageOps.fit(im.convert("RGB"), (320, 320)).save(SITIO / "perfil.jpg", quality=88)
    with Image.open(SITIO / "g" / f"{trabajos[inicio]['f']}.webp") as im:
        x, y, z = trabajos[inicio].get("e", [[50, 35, 1]])[0]
        w, h = im.width / z, im.height / z
        caja = [round(v) for v in ((im.width - w) * x / 100, (im.height - h) * y / 100)]
        ImageOps.fit(im.convert("RGB").crop((*caja, caja[0] + round(w), caja[1] + round(h))), (1200, 630), centering=(x / 100, y / 100)).save(SITIO / "portada.jpg", quality=85)
    datos = []
    for f in fotos:
        i = f["i"]
        with Image.open(SITIO / "g" / f"{i}.webp") as g, Image.open(SITIO / "m" / f"{i}.webp") as m:
            datos.append({"i": i, "t": claves.index(f["k"]), "p": round(g.width / g.height, 4), "g": g.width, "m": m.width,
                          **({"a": 1} if f["album"] else {}), **({"c": f["pie"]} if f["pie"] else {})})
    escribir(AQUI / "medidas.json", {d["i"]: [d["p"], d["g"], d["m"]] for d in datos})
    t = (lugar.RECURSOS / "web" / "plantilla.html").read_text(encoding="utf-8")
    if not CFG["usuario"]:  # sin Instagram, sin link
        t = re.sub(r'<a [^>]*instagram[^>]*>Instagram</a>', "", t)
    for k in ("nombre", "bio", "usuario", "url"):
        t = t.replace(f"__{k.upper()}__", html.escape(CFG[k]))
    a_js = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    t = t.replace("__FOTOS__", a_js(datos)).replace("__TRABAJOS__", a_js(trabajos)).replace("__INICIO__", str(inicio))
    (SITIO / "index.html").write_text(t, encoding="utf-8")
    peso = sum(p.stat().st_size for p in SITIO.rglob("*") if p.is_file()) / 1e6
    print(f"{len(fotos)} fotos, {len(todas) - len(fotos)} ocultas, {peso:.0f} MB")
    return len(fotos)


if __name__ == "__main__":
    main()
