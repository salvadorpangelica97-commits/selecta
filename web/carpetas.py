r"""Qué carpetas de Imágenes están en la web y qué fotos faltan. Solo lee Imágenes: no mueve ni borra nada."""
import hashlib, io, os, re, struct
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import armar_web as A
import lugar
from PIL import Image, ImageOps

FOTO, RAW = (".jpg", ".jpeg", ".png", ".webp"), (".arw", ".nef", ".dng", ".cr2", ".cr3", ".raf", ".orf", ".rw2", ".pef", ".srw", ".nrw")
MINIS = A.AQUI / "cache_miniaturas"
HUELLAS = A.AQUI / "cache_huellas.json"
EDICION = A.AQUI / "cache_edicion.json"
LISTA = A.AQUI / "cache_lista.json"      # lo último que se vio, para abrir al instante
EDITORES = re.compile(r"lightroom|photoshop|camera raw|capture one|darktable|rawtherapee|dxo|photolab|snapseed|luminar|affinity|gimp|vsco|picsart", re.I)
# subcarpetas que son parte de un mismo trabajo
INTERNAS = re.compile(r"^(jpgs?|jpg editados|raw|otros|exportaciones|posta)$", re.I)
PERSONAL = re.compile(r"documentos personales|whatsapp", re.I)


def huella(p):
    try:
        with Image.open(p) as im:
            im.draft("L", (256, 256))
            g = ImageOps.exif_transpose(im).convert("L").resize((17, 16), Image.BOX).tobytes()
    except Exception:
        return None
    return sum((g[y * 17 + x] < g[y * 17 + x + 1]) << (y * 16 + x) for y in range(16) for x in range(16))


def edicion(p):
    """si: la guardó un programa de edición. no: salió así de la cámara. Vacío: el archivo no lo dice."""
    try:
        with Image.open(p) as im:
            e = im.getexif()
        programa, camara = str(e.get(0x131, "")), e.get(0x10F)
    except Exception:
        return ""
    return "si" if EDITORES.search(programa) else "no" if camara else ""


def recordar(archivo, rutas, calcular, guardar_todo=False):
    """Calcula algo de cada foto una sola vez, mientras el archivo no cambie."""
    try:
        cache = A.json.loads(archivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    clave = {p: f"{p}|{(s := p.stat()).st_size}|{int(s.st_mtime)}" for p in rutas}
    faltan = [p for p in rutas if clave[p] not in cache]
    if faltan:
        with ThreadPoolExecutor(8) as ex:
            for p, h in zip(faltan, ex.map(calcular, faltan)):
                cache[clave[p]] = h
        A.escribir(archivo, cache if guardar_todo else {k: cache[k] for k in clave.values()})
    return {p: cache[clave[p]] for p in rutas}


def huellas(rutas):
    """Un resumen de cada foto para reconocer copias."""
    h = recordar(HUELLAS, rutas, lambda p: (v := huella(p)) and format(v, "x"))
    return {p: int(v, 16) if v else None for p, v in h.items()}


def nombre_base(p):
    return re.sub(r"-\d$", "", p.stem.lower())


def archivos():
    """{carpeta: ([fotos], [RAW])}"""
    d = {}
    for raiz, dirs, nombres in os.walk(A.IMAGENES):
        dirs[:] = sorted(x for x in dirs if not any(o in x.lower() for o in A.OMITIR))
        fotos = sorted(Path(raiz) / n for n in nombres if n.lower().endswith(FOTO))
        raws = sorted(Path(raiz) / n for n in nombres if n.lower().endswith(RAW))
        if fotos or raws:
            d[Path(raiz).relative_to(A.IMAGENES)] = (fotos, raws)
    return d


def trabajo_de(rel, con_archivos):
    """La carpeta del trabajo: sin JPG EDITADOS, RAW y demás de adentro."""
    p = []
    for x in rel.parts:
        if INTERNAS.match(x) and p:
            break
        p.append(x)
        if len(p) > 1 and Path(*p) in con_archivos:
            break
    return Path(*p) if p else Path(".")


def relativa(p):
    try:
        r = Path(p).relative_to(A.IMAGENES)
    except ValueError:
        return ""
    return "" if any(o in x.lower() for x in r.parts[:-1] for o in A.OMITIR) else r.as_posix()


def rev():
    return str(A.CONFIG.stat().st_mtime_ns) if A.CONFIG.exists() else "nueva"


def web(fotos=None):
    """Cómo está armada la página: cada foto con su trabajo, si se ve, y su archivo."""
    fotos = fotos or A.catalogar()
    p = A.para_panel(fotos)
    ocultas = set(A.CFG["ocultas"])
    return {"rev": rev(), "pausada": p["pausada"], "deshacer": bool(PASOS and PASOS[-1][1] == A.leer_config()),
            "descartadas": A.CFG["descartadas"],
            "trabajos": [{"k": t["k"], "n": t["n"], "off": t["off"], "portada": t["portada"]} for t in p["trabajos"]],
            "fotos": [{"i": f["i"], "k": f["k"], "src": f["src"], "r": relativa(f["original"]),
                       "e": "no" if f["i"] in ocultas else "album" if f["album"] else "si"} for f in fotos]}


def listar():
    """Los archivos de Imágenes, con lo que cuesta averiguar: si están editados y si son copia de una de la web."""
    todo = archivos()
    de_web = A.catalogar()
    en_web = {Path(f["original"]): f["i"] for f in de_web}
    rutas = [p for fotos, _ in todo.values() for p in fotos]
    H, E = huellas(rutas), recordar(EDICION, rutas, edicion)
    usadas = [(p, H[p]) for p in en_web if H.get(p)]
    por_nombre = {}
    for p, h in usadas:
        por_nombre.setdefault(nombre_base(p), []).append((p, h))

    def copia(p):
        h = H[p]
        if h and p not in en_web:
            for lista, tope in ((por_nombre.get(nombre_base(p), []), 40), (usadas, 13)):
                for q, v in lista:
                    if (h ^ v).bit_count() <= tope:
                        return en_web[q]
        return ""

    hechas = {}  # de cada trabajo, qué RAW ya tiene su JPG editado
    for rel, (fotos, _) in todo.items():
        d = hechas.setdefault(trabajo_de(rel, todo), {})
        for p in fotos:
            if E[p] != "no":
                d.setdefault(nombre_base(p), p.relative_to(A.IMAGENES).as_posix())
    import editar
    global ULTIMOS
    ULTIMOS = v = editar.Vinculos(de_web, todo, copia, hechas)
    salida = []
    for rel, (fotos, raws) in todo.items():
        d = hechas[trabajo_de(rel, todo)]
        for p in fotos + raws:
            s, es_raw = p.stat(), p.suffix.lower() in RAW
            r = p.relative_to(A.IMAGENES).as_posix()
            jpg = (v.jpg.get(r) or d.get(nombre_base(p), "")) if es_raw else ""
            if r in v.copias:  # copia para editar: cuenta por su original
                o = v.copias[r]
                jpg = jpg and v.jpg.get(o, "")
                extra = {"edi": 1, "copia": v.web_de(o)}
            else:
                extra = {"copia": v.de_original[r]} if r in v.de_original and p not in en_web else {}
            salida.append({"r": r, "f": int(s.st_mtime), "b": s.st_size,
                           "ed": ("si" if jpg else "no") if es_raw else E[p], **({"raw": 1, "jpg": jpg} if es_raw else {"copia": copia(p)}), **extra})
    r = {"archivos": salida, "web": web(de_web), "editadas": v.pendientes(), "lotes": [l.name for l, _ in v.lotes], "sello": editar.sello()}
    try:
        tmp = LISTA.with_suffix(".tmp")
        tmp.write_text(A.json.dumps({**r, "vieja": True}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(LISTA)
    except OSError:
        pass
    return r


def preparar_miniaturas(esperar):
    """Deja hechas de a poco las miniaturas que faltan, sin molestar mientras se usa el programa."""
    rutas = [p for fotos, raws in archivos().values() for p in fotos + raws]
    rutas.sort(key=lambda p: -p.stat().st_mtime)

    def una(p):
        esperar()
        try:
            miniatura(p.relative_to(A.IMAGENES).as_posix(), 360)
        except Exception:
            pass  # un archivo dañado: se ve el aviso al abrir su carpeta
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(una, rutas))


ULTIMOS = None  # lo último que se relacionó: sirve para proponer pestaña sin releer todo
PASOS = []  # para deshacer: (cómo estaba, cómo quedó)


def con_deshacer(hacer):
    antes = A.leer_config()
    r = hacer() or {}
    ahora = A.leer_config()
    if ahora != antes:
        PASOS.append((antes, ahora))
        del PASOS[:-30]
    return {**r, "web": web()}


def deshacer():
    if not PASOS or PASOS[-1][1] != A.leer_config():
        PASOS.clear()
        raise ValueError("La página cambió desde otro lado y ya no se puede deshacer.")
    A.escribir(A.CONFIG, PASOS.pop()[0])
    return {"web": web()}


def cambiar(d):
    """Cambia fotos que ya están en la página: d = {ids, que: trabajo|estado|portada|primero, valor}"""
    fotos = A.catalogar()
    cfg, de = A.leer_config(), {f["i"]: f["k"] for f in fotos}
    ids = [i for i in d["ids"] if i in de]
    que, valor = d["que"], str(d.get("valor", "")).strip()[:60]
    if not ids:
        return
    filas = {}
    for f in fotos:
        filas.setdefault(f["k"], []).append(f["i"])
    ocultas, album, tocados = set(cfg["ocultas"]), set(cfg["album"]), set()
    if que == "trabajo":
        if not valor:
            raise ValueError("Falta elegir el trabajo.")
        van = [i for i in ids if de[i] != valor]
        for i in van:
            filas[de[i]].remove(i)
            tocados.add(de[i])
            cfg["asignadas"][i] = valor
        if valor not in filas and valor not in cfg["orden"]:
            cfg["orden"].insert(0, valor)
        filas[valor] = van + filas.get(valor, [])
        tocados.add(valor)
        ocultas -= set(van)
        cfg["nuevos"] = sorted((set(cfg["nuevos"]) | {k for k in tocados if not filas[k]}) - {valor})
    elif que == "estado":
        if valor not in ("si", "album", "no"):
            raise ValueError("No se entiende el cambio.")
        for grupo, nombre in ((ocultas, "no"), (album, "album")):
            (grupo.update if valor == nombre else grupo.difference_update)(ids)
    elif que == "portada":
        cfg["portadas"][de[ids[0]]] = ids[0]
        ocultas.discard(ids[0])
        album.discard(ids[0])
    elif que == "primero":
        for k in {de[i] for i in ids}:
            filas[k] = [i for i in filas[k] if i in ids] + [i for i in filas[k] if i not in ids]
            tocados.add(k)
    else:
        raise ValueError("No se entiende el cambio.")
    cfg["ocultas"], cfg["album"] = sorted(ocultas), sorted(album)
    for k in tocados:
        cfg["orden_fotos"][k] = filas[k]
    A.escribir(A.CONFIG, cfg)


def poner(d):
    """Pone fotos en un trabajo: suma las que no están y pasa las que ya estaban en otro."""
    def hacer():
        r = sumar(d["rutas"], d["trabajo"]) if d.get("rutas") else {"sumadas": 0, "no": 0}
        if d.get("ids"):
            cambiar({"ids": d["ids"], "que": "trabajo", "valor": d["trabajo"]})
        return r
    return con_deshacer(hacer)


def mostrar(r, carpeta=False):
    """Abre el Explorador de Windows en esa carpeta, con el archivo marcado."""
    if carpeta:
        p = (A.IMAGENES / r).resolve()
        dentro = p.relative_to(A.IMAGENES.resolve())
        if not p.is_dir() or any(o in x.lower() for x in dentro.parts for o in A.OMITIR):
            raise ValueError("Esa carpeta no se puede abrir")
        lugar.abrir_carpeta(p)
    else:
        p = ruta_segura(r, FOTO + RAW)
        if not p.exists():
            raise ValueError("El archivo ya no está ahí")
        lugar.mostrar_archivo(p)
    return {"ok": True}


def ruta_segura(r, tipos=FOTO):
    p = (A.IMAGENES / r).resolve()
    dentro = p.relative_to(A.IMAGENES.resolve())  # da error si sale de Imágenes
    if p.suffix.lower() not in tipos or any(o in x.lower() for x in dentro.parts[:-1] for o in A.OMITIR):
        raise ValueError("Esa foto no se puede abrir")
    return p


GIROS = {2: [0], 3: [3], 4: [1], 5: [5], 6: [4], 7: [6], 8: [2]}  # orientación EXIF -> Image.transpose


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


def abrir(p, lado):
    if p.suffix.lower() in RAW:
        import revelado
        return revelado.crudo().abrir(p, lado, vista_raw)
    with Image.open(p) as im:
        im.draft("RGB", (lado * 2, lado * 2))
        return ImageOps.exif_transpose(im).convert("RGB")


def miniatura(r, lado):
    p = ruta_segura(r, FOTO + RAW)
    s = p.stat()
    MINIS.mkdir(exist_ok=True)
    destino = MINIS / (hashlib.sha1(f"{p}|{s.st_size}|{s.st_mtime}|{lado}".encode()).hexdigest() + ".jpg")
    if not destino.exists():
        im = abrir(p, lado)
        im.thumbnail((lado, lado), Image.LANCZOS)
        b = io.BytesIO()
        im.save(b, "JPEG", quality=82)
        if lado > 600:
            return b.getvalue()
        tmp = destino.with_suffix(f".{os.getpid()}.{id(b)}.tmp")
        tmp.write_bytes(b.getvalue())
        tmp.replace(destino)
    return destino.read_bytes()


def sumar(rutas, trabajo):
    """Suma a la web fotos de Imágenes, a la vista y al principio del trabajo."""
    trabajo = str(trabajo).strip()[:60]
    if not trabajo:
        raise ValueError("Falta elegir el trabajo.")
    cfg = A.leer_config()
    hay = {Path(f["original"]) for f in A.catalogar()}
    ids = {e["i"] for e in cfg["extras"]}
    nuevas = [p for p in map(ruta_segura, rutas) if p not in hay]
    n = 0
    with ThreadPoolExecutor(8) as ex:
        for p, r in zip(nuevas, ex.map(lambda p: _mini_web(p), nuevas)):
            if r and r[0] not in ids:
                (A.DATOS / "fotos" / f"{r[0]}.jpg").write_bytes(r[1])
                cfg["extras"].append({"i": r[0], "ruta": str(p.relative_to(A.IMAGENES.resolve())), "trabajo": trabajo})
                ids.add(r[0])
                n += 1
    if trabajo not in cfg["orden"] and trabajo not in {t["k"] for t in A.para_panel()["trabajos"]}:
        cfg["orden"].insert(0, trabajo)
    A.escribir(A.CONFIG, cfg)
    return {"sumadas": n, "no": len(rutas) - n}


def _mini_web(p):
    try:
        return A.miniatura_web(p.read_bytes())
    except ValueError:
        return None


def descartar(carpeta, si):
    cfg = A.leer_config()
    cfg["descartadas"] = sorted((set(cfg["descartadas"]) - {carpeta}) | ({carpeta} if si else set()))
    A.escribir(A.CONFIG, cfg)
    return {"ok": True}
