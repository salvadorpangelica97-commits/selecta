<img src="movil/icono-192.png" width="96" alt="">

# Selecta

Programa gratis para organizar tus fotos y presentarlas en una página propia, en el orden y con el formato que quieras.

Está pensado para quienes quieren mostrar su trabajo fotográfico y estar presentes en Instagram, pero sin sus normas de visualización.

**Descargas y explicación:** https://salvadorangelica-portfolio.pages.dev/selecta/

## Qué hace

- **Editor:** sugiere un estilo de color para cada foto, muestra el antes y el después, y exporta o deja los ajustes listos para Lightroom.
- **Archivos:** recorre tus carpetas y marca qué fotos ya usaste. Lee JPG, PNG, WebP y RAW (ARW, NEF, DNG, CR2, CR3, RAF, ORF, RW2 y otros). Junta las ráfagas y elige la foto más nítida de cada una.
- **Página:** pestañas, orden, portadas y vista previa. Arma una carpeta que se puede subir gratis a cualquier servicio de páginas.

En Android y iPhone se arma la misma página desde el teléfono.

## Privacidad y seguridad

- No pide cuenta, no junta datos y no manda tus fotos a ningún lado. La página se publica cuando vos subís la carpeta.
- En la computadora, el programa solo atiende pedidos hechos desde su propia ventana, y solo puede abrir fotos de tu carpeta Imágenes.
- Los originales no se modifican: trabaja sobre copias.
- La app de Android no tiene permiso de internet.
- Los instaladores los arma GitHub a partir de este código. Con cada versión se publica la huella SHA-256 de cada archivo.

Si encontrás una falla de seguridad, avisá desde la pestaña Security, con "Report a vulnerability".

## Usarlo desde el código

Hace falta Python 3.12 y Chrome o Edge.

```
python -m pip install -r requirements.txt
python programa/selecta.py
python pruebas/prueba.py
```

## Programas libres que usa

- [rawpy](https://github.com/letmaik/rawpy) (MIT) con [LibRaw](https://www.libraw.org) (LGPL 2.1 o CDDL 1.0), para revelar RAW.
- [imagehash](https://github.com/JohannesBuchner/imagehash) (BSD), para reconocer fotos parecidas.
- [Pillow](https://github.com/python-pillow/Pillow) y [NumPy](https://github.com/numpy/numpy), para trabajar con las imágenes.

## Licencia

MIT con Commons Clause. El texto completo está en `LICENSE`. En pocas palabras:

- Podés usar Selecta gratis, también para tu trabajo como fotógrafo aunque cobres por él.
- Podés copiarla, modificarla y compartirla gratis, conservando el aviso con el nombre del autor.
- No podés vender Selecta, ni una versión modificada, ni cobrar por un servicio basado en ella. Ese derecho es solo del autor.

Lightroom es una marca de Adobe e Instagram es una marca de Meta; Selecta no tiene relación con ninguna de las dos.
