"""Dónde está cada cosa y lo que cambia entre Windows y Mac."""
import os
import shutil
import subprocess
import sys
import tempfile
import webbrowser
from pathlib import Path

WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
# lo que viene con el programa: solo se lee
RECURSOS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def _datos():
    if os.environ.get("SELECTA_DATOS"):
        return Path(os.environ["SELECTA_DATOS"])
    if WINDOWS:
        return Path(os.environ["LOCALAPPDATA"]) / "Selecta" / "datos"
    return Path.home() / ("Library/Application Support/Selecta" if MAC else ".local/share/selecta")


def _imagenes():
    if os.environ.get("SELECTA_IMAGENES"):
        return Path(os.environ["SELECTA_IMAGENES"])
    if WINDOWS:  # la carpeta Imágenes puede estar en OneDrive o en otro disco
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                p = Path(os.path.expandvars(winreg.QueryValueEx(k, "My Pictures")[0]))
                if p.is_dir():
                    return p
        except OSError:
            pass
    return Path.home() / "Pictures"


# resueltas: Imágenes puede ser un acceso a otra carpeta o disco
DATOS, IMAGENES = _datos().resolve(), _imagenes().resolve()
for _d in ("datos/fotos", "sitio", "referencias"):
    (DATOS / _d).mkdir(parents=True, exist_ok=True)


def abrir_carpeta(p):
    subprocess.Popen(f'explorer "{p}"' if WINDOWS else ["open" if MAC else "xdg-open", str(p)])


def mostrar_archivo(p):
    if WINDOWS:
        subprocess.Popen(f'explorer /select,"{p}"')
    else:
        subprocess.Popen(["open", "-R", str(p)] if MAC else ["xdg-open", str(Path(p).parent)])


def ocultar(p):
    if WINDOWS:
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(str(p), 2)


def abrir_ventana(url, perfil, tam="1400,950"):
    """Como un programa, en su propia ventana. Usa Chrome o Edge, que vienen o ya están; si no, el navegador de siempre."""
    if WINDOWS:
        bases = [os.environ.get(v, "") for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
        cands = [Path(b) / r for r in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe") for b in bases if b]
    elif MAC:
        cands = [Path(f"/Applications/{n}.app/Contents/MacOS/{n}") for n in ("Google Chrome", "Microsoft Edge", "Brave Browser")]
    else:
        cands = [Path(shutil.which(n) or "/no") for n in ("google-chrome", "chromium", "microsoft-edge")]
    nav = next((c for c in cands if c.exists()), None)
    if not nav:
        return webbrowser.open(url)
    subprocess.Popen([str(nav), f"--app={url}", f"--user-data-dir={perfil}", "--no-first-run", "--no-default-browser-check", f"--window-size={tam}"])


def preguntar_donde(carpeta, nombre):
    """Ventana "Guardar como", en otro proceso. Devuelve la ruta elegida, o vacío si se cancela."""
    orden = [sys.executable] + ([] if getattr(sys, "frozen", False) else [str(RECURSOS / "programa" / "selecta.py")])
    f, sale = tempfile.mkstemp(prefix="selecta-")
    os.close(f)
    sale = Path(sale)
    try:
        r = subprocess.run(orden + ["--guardar-como", str(carpeta), nombre, str(sale)], capture_output=True, creationflags=0x08000000 if WINDOWS else 0)
        if r.returncode:
            raise ValueError("No pude abrir la ventana para guardar.")
        return sale.read_text(encoding="utf-8").strip()
    finally:
        sale.unlink(missing_ok=True)


def guardar_como(carpeta, nombre, sale):
    import tkinter
    from tkinter import filedialog
    if WINDOWS:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    v = tkinter.Tk()
    v.withdraw()
    v.attributes("-topmost", True)
    r = filedialog.asksaveasfilename(parent=v, title="Exportar foto", initialdir=carpeta, initialfile=nombre,
                                     defaultextension=".jpg", filetypes=[("Foto JPG", "*.jpg"), ("Foto PNG, sin pérdida", "*.png")])
    Path(sale).write_text(r or "", encoding="utf-8")
