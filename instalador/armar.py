"""Junta Selecta con lo que necesita para andar sin instalar Python. Uso: python instalador/armar.py <versión>"""
import os, subprocess, sys
from pathlib import Path
os.chdir(Path(__file__).resolve().parent.parent)
# web y colores viajan como archivos .py a la vista; acá se listan las piezas que usan
USA = """concurrent.futures ctypes filecmp hashlib html http.server io json math re secrets shutil struct tempfile tkinter tkinter.filedialog
unicodedata webbrowser xml.sax.saxutils zlib numpy PIL.Image PIL.ImageChops PIL.ImageDraw PIL.ImageFilter PIL.ImageOps PIL.ImageStat
PIL.JpegImagePlugin PIL.PngImagePlugin PIL.WebPImagePlugin PIL.TiffImagePlugin PIL.MpoImagePlugin imagehash""".split()
datos = ["selecta.html", "carpetas.html", "panel-web.html", "web", "colores"]
orden = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name", "Selecta", "--icon", "programa/selecta.ico"]
for d in datos:
    orden += ["--add-data", f"{d}{os.pathsep}{d if Path(d).is_dir() else '.'}"]
for m in USA + (["winreg"] if os.name == "nt" else []):
    orden += ["--hidden-import", m]
# rawpy trae LibRaw aparte; de imagehash solo se usa lo que no necesita scipy ni pywt, que pesan mucho
orden += ["--collect-all", "rawpy", "--exclude-module", "scipy", "--exclude-module", "pywt"]
if sys.platform == "darwin":
    orden += ["--osx-bundle-identifier", "libre.selecta"]
subprocess.run(orden + ["programa/selecta.py"], check=True)
