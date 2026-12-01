#!/usr/bin/env python3
"""Saca fotogramas de un video en los segundos indicados (para ilustrar una decisión o lo que se mostró).

Uso:
    python capturar.py grabacion.mp4 -o capturas 754 "0:21:05" 1:02:10 [--recorte 0:68:1674:944] [--hoja]

Escribe capturas/c_<H-MM-SS>.png a resolución completa. --recorte x:y:ancho:alto quita el panel de participantes
de Teams (en 1920×1080 suele ser 0:68:1674:944). --hoja arma además hoja.png con todas en miniatura, para
mirarlas de una vez antes de elegir. Usa PyAV (viene con faster-whisper); no necesita ffmpeg.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from comun import a_segundos, hms


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Fotogramas de un video en segundos dados")
    ap.add_argument("video", type=Path)
    ap.add_argument("segundos", nargs="+")
    ap.add_argument("-o", "--salida", type=Path, default=Path("capturas"))
    ap.add_argument("--recorte", help="x:y:ancho:alto")
    ap.add_argument("--hoja", action="store_true")
    args = ap.parse_args()
    try:
        import av
        from PIL import Image
    except ImportError:
        sys.exit("Faltan av y Pillow:  python -m pip install av pillow")

    args.salida.mkdir(parents=True, exist_ok=True)
    caja = None
    if args.recorte:
        x, y, w, h = (int(v) for v in args.recorte.split(":"))
        caja = (x, y, x + w, y + h)
    hechas = []
    with av.open(str(args.video)) as contenedor:
        flujo = contenedor.streams.video[0]
        for valor in args.segundos:
            t = a_segundos(valor)
            contenedor.seek(int(t / flujo.time_base), stream=flujo, backward=True, any_frame=False)
            imagen = None
            for cuadro in contenedor.decode(flujo):
                if cuadro.time is not None and cuadro.time >= t:
                    imagen = cuadro.to_image()
                    break
            if imagen is None:
                print(f"  {valor}: no hay fotograma (¿pasado el final?)")
                continue
            if caja:
                imagen = imagen.crop(caja)
            destino = args.salida / f"c_{hms(t).replace(':', '-')}.png"
            imagen.save(destino)
            hechas.append((hms(t), destino))
            print(f"  {hms(t)} -> {destino}")
    if args.hoja and hechas:
        from PIL import ImageDraw
        ancho = 480
        miniaturas = []
        for marca, ruta in hechas:
            im = Image.open(ruta)
            im = im.resize((ancho, int(im.height * ancho / im.width)))
            ImageDraw.Draw(im).rectangle((0, 0, 90, 22), fill="black")
            ImageDraw.Draw(im).text((6, 4), marca, fill="white")
            miniaturas.append(im)
        cols = 3
        alto = max(m.height for m in miniaturas)
        filas = (len(miniaturas) + cols - 1) // cols
        hoja = Image.new("RGB", (cols * ancho, filas * alto), "white")
        for i, m in enumerate(miniaturas):
            hoja.paste(m, ((i % cols) * ancho, (i // cols) * alto))
        hoja.save(args.salida / "hoja.png")
        print(f"Hoja de control -> {args.salida / 'hoja.png'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
