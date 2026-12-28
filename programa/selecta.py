"""Selecta: elegir, editar y publicar fotos. Programa libre y gratuito.

Es un servidor que solo atiende a esta computadora y se ve en su propia ventana.
"""
import json, os, sys, threading, time, socket
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, unquote, parse_qs

sys.path[:0] = [str(Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "web")]
import lugar

MARCO, PANEL = lugar.RECURSOS / "selecta.html", lugar.RECURSOS / "panel-web.html"
FOTOS = lugar.DATOS / "datos" / "fotos"
SITIO = lugar.DATOS / "sitio"
PUERTO = int(os.environ.get("SELECTA_PUERTO") or 8791)
URL = f"http://127.0.0.1:{PUERTO}/"

_lock_web = threading.Lock()
ultimo_ping = ultimo_pedido = time.time()
def armador():
    """El programa que arma la web (carpeta web); se carga recién cuando hace falta."""
    if sys.stdout is None:  # con pythonw no hay consola
        sys.stdout = open(os.devnull, "w")
    import armar_web
    return armar_web


def carpetas():
    armador()
    import carpetas as c
    return c


def editar():
    carpetas()
    import editar as e
    return e


def revelado():
    carpetas()
    import revelado as r
    return r


def adelantar_miniaturas():
    def esperar():
        while time.time() - ultimo_pedido < 1.5:
            time.sleep(.3)
    time.sleep(6)
    carpetas().preparar_miniaturas(esperar)


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def enviar(self, cuerpo, tipo="application/json; charset=utf-8", codigo=200, extra=None):
        if isinstance(cuerpo, (dict, list)) or cuerpo is None:
            cuerpo = json.dumps(cuerpo, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(cuerpo)

    def parse_request(self):
        # solo atiende si lo llaman por la dirección de esta computadora
        if not super().parse_request():
            return False
        if self.headers.get("Host") != f"127.0.0.1:{PUERTO}":
            self.send_error(403)
            return False
        return True

    def do_GET(self):
        global ultimo_ping, ultimo_pedido
        ultimo_ping = time.time()
        ruta = unquote(urlparse(self.path).path)
        if ruta not in ("/api/ping", "/api/web/rev"):
            ultimo_pedido = ultimo_ping
        if ruta in ("/", "/index.html", "/pagina"):
            return self.enviar({"/pagina": PANEL}.get(ruta, MARCO).read_bytes(), "text/html; charset=utf-8", extra={"Cache-Control": "no-store"})
        if ruta == "/api/web":
            try:
                with _lock_web:
                    return self.enviar({**armador().para_panel(), "rev": carpetas().rev()}, extra={"Cache-Control": "no-store"})
            except Exception as ex:
                return self.enviar({"error": str(ex)}, codigo=500)
        if ruta == "/carpetas":
            return self.enviar((lugar.RECURSOS / "carpetas.html").read_bytes(), "text/html; charset=utf-8", extra={"Cache-Control": "no-store"})
        if ruta == "/api/carpetas":
            try:
                if "ya" in urlparse(self.path).query and carpetas().LISTA.exists():
                    return self.enviar(carpetas().LISTA.read_bytes(), extra={"Cache-Control": "no-store"})
                with _lock_web:
                    return self.enviar(carpetas().listar(), extra={"Cache-Control": "no-store"})
            except Exception as ex:
                return self.enviar({"error": str(ex)}, codigo=500)
        if ruta in ("/mini", "/media"):
            try:
                r = parse_qs(urlparse(self.path).query)["r"][0]
                return self.enviar(carpetas().miniatura(r, 360 if ruta == "/mini" else 1800), "image/jpeg", extra={"Cache-Control": "max-age=86400"})
            except Exception:
                return self.enviar({"error": "no existe"}, codigo=404)
        if ruta == "/estilo":
            try:
                q = parse_qs(urlparse(self.path).query)
                return self.enviar(revelado().vista(q["r"][0], q.get("e", [""])[0], int(q["l"][0])), "image/jpeg", extra={"Cache-Control": "max-age=3600"})
            except Exception:
                return self.enviar({"error": "no existe"}, codigo=404)
        if ruta == "/api/web/rev":
            return self.enviar({"rev": carpetas().rev(), "sello": editar().sello()}, extra={"Cache-Control": "no-store"})
        if ruta == "/api/ping":
            return self.enviar({"ok": True})
        if ruta.startswith("/grande/"):
            p = SITIO / "g" / (Path(ruta).name + ".webp")
            if p.exists():
                return self.enviar(p.read_bytes(), "image/webp")
            ruta = f"/fotos/{Path(ruta).name}.jpg"
        if ruta.startswith("/fotos/"):
            p = FOTOS / Path(ruta).name
            if p.exists():
                tipo = {"png": "image/png", "webp": "image/webp", "gif": "image/gif"}.get(p.suffix[1:], "image/jpeg")
                return self.enviar(p.read_bytes(), tipo, extra={"Cache-Control": "max-age=31536000, immutable"})
        self.enviar({"error": "no existe"}, codigo=404)

    def do_POST(self):
        global ultimo_ping
        ultimo_ping = time.time()
        ruta = urlparse(self.path).path
        # solo este programa puede guardar o publicar, no otra página abierta en el navegador
        origen = self.headers.get("Origin")
        if origen and origen != URL.rstrip("/"):
            return self.enviar({"error": "no permitido"}, codigo=403)
        cuerpo = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        try:
            if ruta == "/api/web":
                d = json.loads(cuerpo)
                with _lock_web:
                    # otra ventana cambió la página: guardar esto pisaría esos cambios
                    if d.get("rev") and d["rev"] != carpetas().rev():
                        return self.enviar({"error": "La página cambió desde otra ventana.", "viejo": True}, codigo=409)
                    armador().guardar_panel(d)
                    return self.enviar({"ok": True, "rev": carpetas().rev()})
            if ruta == "/api/web/foto":
                q = parse_qs(urlparse(self.path).query)
                with _lock_web:
                    return self.enviar(armador().agregar(cuerpo, q["nombre"][0], q["trabajo"][0]))
            if ruta == "/api/web/ver":
                with _lock_web:
                    n = armador().main()
                    __import__("webbrowser").open((SITIO / "index.html").as_uri())
                    return self.enviar({"fotos": n})
            if ruta == "/api/carpetas/sumar":
                d = json.loads(cuerpo)
                with _lock_web:
                    return self.enviar(carpetas().con_deshacer(lambda: carpetas().sumar(d["rutas"], d["trabajo"])))
            if ruta in ("/api/carpetas/poner", "/api/carpetas/cambiar", "/api/carpetas/deshacer"):
                d, c = json.loads(cuerpo), carpetas()
                with _lock_web:
                    return self.enviar(c.poner(d) if ruta.endswith("poner") else c.deshacer() if ruta.endswith("deshacer") else c.con_deshacer(lambda: c.cambiar(d)))
            if ruta == "/api/editar/enviar":
                d = json.loads(cuerpo)
                return self.enviar(editar().enviar(d["nombre"], d["rutas"], d.get("estilos"), bool(d.get("listas"))))
            if ruta == "/api/editar/terminada":
                q = parse_qs(urlparse(self.path).query)
                return self.enviar(editar().terminada(q["nombre"][0], q["r"][0], cuerpo))
            if ruta == "/api/colores/editar":
                d = json.loads(cuerpo)
                return self.enviar(revelado().a_mano(d["r"], d.get("e") or ""))
            if ruta == "/api/colores/referencia":
                q = parse_qs(urlparse(self.path).query)
                if "r" in q:
                    p = carpetas().ruta_segura(q["r"][0], carpetas().FOTO + carpetas().RAW)
                    return self.enviar({"id": revelado().guardar_referencia(p.name, p.read_bytes())})
                return self.enviar({"id": revelado().guardar_referencia(q["nombre"][0], cuerpo)})
            if ruta == "/api/rafagas":
                carpetas()
                import rafagas
                return self.enviar(rafagas.buscar(json.loads(cuerpo)["rutas"]))
            if ruta == "/api/estilos":
                return self.enviar(revelado().para(json.loads(cuerpo)["rutas"][:40]))
            if ruta == "/api/editar/subir":
                d = json.loads(cuerpo)
                with _lock_web:
                    return self.enviar(carpetas().con_deshacer(lambda: editar().subir(d["fotos"])))
            if ruta == "/api/carpetas/mostrar":
                d = json.loads(cuerpo)
                return self.enviar(carpetas().mostrar(d["r"], bool(d.get("carpeta"))))
            if ruta == "/api/carpetas/descartar":
                d = json.loads(cuerpo)
                with _lock_web:
                    return self.enviar(carpetas().con_deshacer(lambda: carpetas().descartar(d["carpeta"], d["si"])))
            if ruta == "/api/web/publicar":
                with _lock_web:
                    return self.enviar({"fotos": armador().main(), "carpeta": str(SITIO)})
            if ruta == "/api/web/carpeta":
                lugar.abrir_carpeta(SITIO)
                return self.enviar({"ok": True})
        except Exception as ex:
            return self.enviar({"error": str(ex)}, codigo=500)
        self.enviar({"error": "no existe"}, codigo=404)


def ya_corriendo():
    try:
        with socket.create_connection(("127.0.0.1", PUERTO), timeout=0.5):
            return True
    except OSError:
        return False


def vigilar(srv):
    # Se apaga solo cuando la ventana lleva 90 s cerrada
    while True:
        time.sleep(15)
        if time.time() - ultimo_ping > 90:
            srv.shutdown()
            return


def abrir_ventana():
    lugar.abrir_ventana(URL, lugar.DATOS / "ventana")


if __name__ == "__main__":
    if "--guardar-como" in sys.argv:
        lugar.guardar_como(*sys.argv[-3:])
        sys.exit(0)
    if ya_corriendo():
        abrir_ventana()
        sys.exit(0)
    srv = ThreadingHTTPServer(("127.0.0.1", PUERTO), H)
    if "--sin-ventana" not in sys.argv:
        threading.Timer(0.3, abrir_ventana).start()
        threading.Thread(target=vigilar, args=(srv,), daemon=True).start()
        threading.Thread(target=adelantar_miniaturas, daemon=True).start()
    srv.serve_forever()
