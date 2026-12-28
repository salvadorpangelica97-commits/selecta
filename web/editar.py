r"""Fotos para editar en Lightroom: junta copias en Imágenes\PARA EDITAR\<nombre>, y después reconoce las
exportadas para subirlas a la web. Los originales nunca se mueven ni se modifican."""
import filecmp, re, shutil, threading, unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path
import numpy as np
from PIL import Image
import armar_web as A
import carpetas as C
import lugar

EXPORTAR = "EXPORTADAS"
DATO = ".selecta.json"               # va escondido en cada carpeta: de dónde salió cada copia
HORAS = A.AQUI / "cache_horas.json"
_lock = threading.Lock()


def base():
    return A.IMAGENES / A.EDITAR


def rel(p):
    return Path(p).relative_to(A.IMAGENES).as_posix()


def leer(lote):
    try:
        d = A.json.loads((lote / DATO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    # fotos: copia -> original. subidas: exportada -> {i, m}. no: exportada -> fecha en que se dejó afuera
    return {"fotos": {}, "subidas": {}, "no": {}, **d}


def guardar(lote, d):
    A.escribir(lote / DATO, d)
    lugar.ocultar(lote / DATO)


def lotes():
    if not base().is_dir():
        return []
    # también las carpetas que quien lo usa crea a mano ahí para exportar
    return [p for p in sorted(base().iterdir()) if p.is_dir()]


def nombre_ok(n):
    n = re.sub(r"\s+", " ", str(n)).strip().rstrip(". ")[:60]
    if not n or re.search(r'[\\/:*?"<>|\x00-\x1f]', n) or n.startswith("."):
        raise ValueError('El nombre no puede estar vacío ni llevar \\ / : * ? " < > |')
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", n) or any(o in n.lower() for o in A.OMITIR):
        raise ValueError("Ese nombre no se puede usar. Probá con otro.")
    return n


def enviar(nombre, rutas, estilos=None, listas=False):
    """Copia las fotos marcadas a la carpeta. Si ya existe, se suman.
    estilos: foto -> estilo que se deja puesto en la copia. listas: además deja el JPG terminado en EXPORTADAS."""
    estilos = estilos or {}
    if estilos:
        import revelado
    lote = base() / nombre_ok(nombre)
    fuentes = [C.ruta_segura(r, C.FOTO + C.RAW) for r in rutas]
    fuentes = [p for p in fuentes if p.exists()]
    with _lock:
        if fuentes and shutil.disk_usage(A.IMAGENES).free < sum(p.stat().st_size for p in fuentes) + 1e9:
            raise ValueError("No hay lugar en el disco para copiar esas fotos.")
        (lote / EXPORTAR).mkdir(parents=True, exist_ok=True)
        d, copiadas, puestos = leer(lote), 0, 0
        try:
            for p in fuentes:
                r = rel(p)
                e = estilos.get(r)
                if r in d["fotos"].values():
                    if listas and e:
                        revelado.terminar(p, e, lote / EXPORTAR, Path(next(n for n, o in d["fotos"].items() if o == r)).stem)
                        puestos += 1
                    continue
                destino = lote / (nombre_libre(lote, d["fotos"], p) + p.suffix)
                tmp = destino.with_name(destino.name + ".parcial")
                shutil.copy2(p, tmp)
                tmp.replace(destino)
                xmp = p.with_suffix(".xmp")
                if p.suffix.lower() in C.RAW and xmp.exists() and not destino.with_suffix(".xmp").exists():
                    shutil.copy2(xmp, destino.with_suffix(".xmp"))
                d["fotos"][destino.name] = r
                copiadas += 1
                if e:
                    puestos += revelado.poner(destino, e)
                    if listas:
                        revelado.terminar(p, e, lote / EXPORTAR, destino.stem)
        finally:
            guardar(lote, d)
    return {"copiadas": copiadas, "estilos": puestos, "carpeta": rel(lote), "exportar": str(lote / EXPORTAR), "total": len(d["fotos"])}


def terminada(nombre, r, cuerpo):
    """Una foto retocada a mano: queda en EXPORTADAS, lista para subir."""
    import io
    try:
        with Image.open(io.BytesIO(cuerpo)) as im:
            im.load()
    except Exception:
        raise ValueError("Esa foto no llegó entera. Probá de nuevo.")
    d = enviar(nombre, [r])
    lote = A.IMAGENES / d["carpeta"]
    base_, k = Path(next(n for n, o in leer(lote)["fotos"].items() if o == r)).stem, 1
    n = base_
    while (lote / EXPORTAR / (n + ".jpg")).exists():
        k += 1
        n = f"{base_}-{k}"
    tmp = lote / EXPORTAR / (n + ".parcial")
    tmp.write_bytes(cuerpo)
    tmp.replace(lote / EXPORTAR / (n + ".jpg"))
    return {"ok": True}


def nombre_libre(lote, fotos, p):
    """El mismo nombre, salvo que ya haya otra foto distinta que se llame igual."""
    de_quien = {}
    for n, r in fotos.items():
        de_quien.setdefault(Path(n).stem.lower(), set()).add((A.IMAGENES / r).with_suffix("").as_posix().lower())
    yo, n, k = {p.with_suffix("").as_posix().lower()}, p.stem, 1
    while de_quien.get(n.lower(), yo) != yo or (lote / (n + p.suffix)).exists():
        k += 1
        n = f"{p.stem}_{k}"
    return n


def exportadas(lote, d):
    copias = {n.lower() for n in d["fotos"]}
    return [p for p in sorted(lote.rglob("*")) if p.suffix.lower() in C.FOTO and p.is_file()
            and not (p.parent == lote and p.name.lower() in copias)]


def sello():
    """Cambia cuando aparece o se vuelve a exportar una foto."""
    n = t = 0
    for lote in lotes():
        for p in exportadas(lote, leer(lote)):
            n, t = n + 1, t + int(p.stat().st_mtime * 10)
    return f"{n}-{t}"


def fuente(p, fotos):
    """De qué copia salió: DSC_1.jpg, DSC_1-2.jpg, DSC_1-Editar.jpg, DSC_1 - colores.jpg"""
    s, mejor = p.stem.lower(), ""
    for n in fotos:
        c = Path(n).stem.lower()
        if len(c) > len(mejor) and s.startswith(c) and not s[len(c):len(c) + 1].isalnum():
            mejor = c
    return [r for n, r in fotos.items() if mejor and Path(n).stem.lower() == mejor]


def hora(p):
    try:
        with Image.open(p) as im:
            e = im.getexif()
            return datetime.strptime(str(e.get_ifd(0x8769).get(0x9003) or e.get(0x132))[:19], "%Y:%m:%d %H:%M:%S").timestamp()
    except Exception:
        return 0


def es_sepia(p):
    try:
        with Image.open(p) as im:
            im.draft("RGB", (256, 256))
            a = np.asarray(im.convert("RGB").resize((64, 64)).convert("LAB"))[..., 1:].astype(np.int8).astype(float)
    except Exception:
        return False
    a, b = a[..., 0], a[..., 1]
    return bool(np.percentile(np.hypot(a, b), 95) < 12 and a.mean() >= .5 and b.mean() >= 0)


class Vinculos:
    """Relaciona cada copia y cada exportada con su original y con la foto que ya está en la página."""

    def __init__(self, fotos, todo, copia, hechas):
        self.fotos, self.todo, self.copia, self.hechas = fotos, todo, copia, hechas
        self.por_i = {f["i"]: f for f in fotos}
        self.en_web = {Path(f["original"]): f["i"] for f in fotos}
        self.lotes = [(l, leer(l)) for l in lotes()]
        todas = {n: r for _, d in self.lotes for n, r in d["fotos"].items()}
        self.exp = [(l, d, p, fuente(p, d["fotos"]) or fuente(p, todas)) for l, d in self.lotes for p in exportadas(l, d)]
        self.de_original, self.jpg, self.copias = {}, {}, {}
        for l, d, p, fs in self.exp:
            for r in fs:
                self.jpg[r] = rel(p)
                if p in self.en_web:
                    self.de_original[r] = self.en_web[p]
        for l, d in self.lotes:
            for n, r in d["fotos"].items():
                self.copias[rel(l / n)] = r

    def web_de(self, r):
        """La foto de la página que es esta misma toma, o vacío."""
        p = A.IMAGENES / r
        if r in self.de_original or p in self.en_web:
            return self.de_original.get(r) or self.en_web[p]
        if p.suffix.lower() in C.RAW:
            j = self.hechas.get(C.trabajo_de(Path(r).parent, self.todo), {}).get(C.nombre_base(p))
            q = A.IMAGENES / j if j else None
            return (self.en_web.get(q) or self.copia(q)) if q else ""
        return self.copia(p)

    def pendientes(self):
        """Las exportadas que faltan subir, con lo que se propone para cada una."""
        salida, tomas = [], {}
        for l, d, p, fs in sorted(self.exp, key=lambda x: -x[2].stat().st_mtime):
            r, m = rel(p), int(p.stat().st_mtime)
            ya = self.en_web.get(p)
            if ya and d["subidas"].get(r, {}).get("m", m) == m:
                continue
            i = ya or next((x for x in map(self.web_de, fs) if x), "") or self.copia(p)
            if i and not ya and filecmp.cmp(p, self.por_i[i]["original"], shallow=False):
                continue  # es exactamente la que ya está en la página
            toma = i or (fs[0] if fs else r)
            x = {"r": r, "i": i, "lote": l.name, "de": fs[0] if fs else "", "otra": toma in tomas, "no": d["no"].get(r) == m, "ya": bool(ya)}
            if not x["no"]:
                tomas[toma] = 1
            x["k"], x["por"] = self.adivinar(p, fs, i)
            salida.append(x)
        return sorted(salida, key=lambda x: (x["no"], x["otra"], bool(x["k"]), x["r"]))

    def adivinar(self, p, fs, i):
        """En qué trabajo va. Si no está claro, vacío: lo elige quien lo usa."""
        claves = {f["k"] for f in self.fotos} | set(A.CFG["orden"])
        if "Sepia" in claves and es_sepia(p):
            return "Sepia", "tiene tono sepia"
        if i:
            return self.por_i[i]["k"], "donde está ahora"
        return self.por_origen(A.IMAGENES / fs[0], p) if fs else ("", "")

    def por_origen(self, original, p=None):
        """Dónde va una foto nueva, según la carpeta y la hora en que se sacó."""
        r = original.relative_to(A.IMAGENES)
        if not hasattr(self, "grupos"):
            self.grupos, rutas = {}, [q for q in self.en_web if C.relativa(q)]
            H = C.recordar(HORAS, rutas, hora)
            for q in rutas:
                x = (H[q], self.por_i[self.en_web[q]]["k"])
                for g in q.relative_to(A.IMAGENES).parents:
                    self.grupos.setdefault(g, []).append(x)
            self.nombres = {llano(n): k for k in {f["k"] for f in self.fotos} for n in (k, A.CFG["nombres"].get(k, k))}
        for x in reversed(r.parent.parts[1:]):
            if llano(x) in self.nombres:
                return self.nombres[llano(x)], "por el nombre de la carpeta"
        g = C.trabajo_de(r.parent, self.todo)
        while g not in self.grupos and len(g.parts) > 2:
            g = g.parent
        suyas = self.grupos.get(g, []) if len(g.parts) > 1 else []
        if not suyas:
            return "", ""
        # un festival tiene varias bandas: ahí decide la hora
        padre = self.grupos.get(Path(*g.parts[:2]), suyas)
        h = (p and hora(p)) or hora(original)
        cerca = [x for x in sorted((abs(t - h), k) for t, k in padre if t)[:3] if x[0] <= 900] if h else []
        if len({k for _, k in cerca}) == 1:
            return cerca[0][1], "por la hora en que la sacaste"
        k, n = Counter(k for _, k in padre).most_common(1)[0]
        if n / len(padre) >= .9:
            return k, "las otras de esa carpeta están ahí"
        return "", ""


def llano(t):
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if c.isalnum())


def subir(fotos):
    """fotos = [{r, k, i}]: con i reemplaza a esa foto de la página, sin i es nueva. Con no, queda afuera."""
    n = {"nuevas": 0, "reemplazadas": 0, "no": 0}
    van = [x for x in fotos if not x.get("no")]
    if any(not str(x.get("k", "")).strip() for x in van):
        raise ValueError("Falta elegir dónde va alguna foto.")
    if len({x["i"] for x in van if x.get("i")}) < sum(1 for x in van if x.get("i")):
        raise ValueError("Hay dos fotos que reemplazan a la misma. Dejá una sola.")
    rutas = {x["r"]: C.ruta_segura(x["r"]) for x in fotos}
    for r, p in rutas.items():
        if not Path(r).parts[0] == A.EDITAR:
            raise ValueError("Esa foto no está en " + A.EDITAR)
    for x in van:
        try:
            with Image.open(rutas[x["r"]]) as im:
                im.draft("RGB", (64, 64))
                im.load()
        except Exception:
            raise ValueError(f"{Path(x['r']).name} no se puede leer. Quizás Lightroom todavía la está exportando.")
    hay = {f["i"] for f in A.catalogar()}
    for x in van:
        if x.get("i") in hay:
            cfg = A.leer_config()
            actual = next(f["original"] for f in A.catalogar() if f["i"] == x["i"])
            if Path(actual) != A.IMAGENES / x["r"]:
                cfg["reemplazos"][x["i"]] = str(Path(x["r"]))
            cfg["ocultas"] = [i for i in cfg["ocultas"] if i != x["i"]]
            A.escribir(A.CONFIG, cfg)
            C.cambiar({"ids": [x["i"]], "que": "trabajo", "valor": x["k"]})
            n["reemplazadas"] += 1
    nuevas = {}
    for x in van:
        if x.get("i") not in hay:
            nuevas.setdefault(str(x["k"]).strip(), []).append(x["r"])
    for k, rs in nuevas.items():
        s = C.sumar(rs, k)
        n["nuevas"] += s["sumadas"]
        n["no"] += s["no"]
    en_web = {Path(f["original"]): f["i"] for f in A.catalogar()}
    with _lock:
        for lote in lotes():
            d, toco = leer(lote), False
            for x in fotos:
                p = A.IMAGENES / x["r"]
                if lote in p.parents:
                    m, toco = int(p.stat().st_mtime), True
                    d["no"].pop(x["r"], None)
                    if x.get("no"):
                        d["no"][x["r"]] = m
                    elif p in en_web:
                        d["subidas"][x["r"]] = {"i": en_web[p], "m": m}
            if toco:
                guardar(lote, d)
    return n
