#!/usr/bin/env python3
"""Revisión visual de un PDF de Assertiva: arma hojas PNG con 4 páginas cada una y lista las fuentes usadas.

Uso:
    python revisar_pdf.py documento.pdf                 # escribe <documento>_revision/hoja1.png, hoja2.png, ...
    python revisar_pdf.py documento.pdf --dpi 70

Sirve para mirar las hojas (portada en una sola página, tablas sin filas cortadas, índice con números) sin abrir
el PDF. Requisito: pymupdf (pip install pymupdf).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    import pymupdf
except ImportError:  # pragma: no cover
    sys.exit("Falta pymupdf. Instalarlo con:  python -m pip install pymupdf")


def main() -> int:
    ap = argparse.ArgumentParser(description="Hojas PNG de 4 páginas y fuentes de un PDF, para revisarlo.")
    ap.add_argument("pdf", type=Path)
    ap.add_argument("--dpi", type=int, default=60)
    args = ap.parse_args()
    src = pymupdf.open(str(args.pdf))
    out = args.pdf.with_name(args.pdf.stem + "_revision")
    out.mkdir(exist_ok=True)
    w, h = src[0].rect.width, src[0].rect.height
    sheets = []
    for g in range(0, src.page_count, 4):
        sheet = pymupdf.open()
        page = sheet.new_page(width=w * 4, height=h)
        for k in range(4):
            if g + k < src.page_count:
                page.show_pdf_page(pymupdf.Rect(w * k, 0, w * (k + 1), h), src, g + k)
        path = out / f"hoja{g // 4 + 1}.png"
        page.get_pixmap(dpi=args.dpi).save(str(path))
        sheets.append(path)
    fonts = sorted({f[3].split("+")[-1] for p in src for f in p.get_fonts()})
    print(f"Páginas: {src.page_count}")
    print("Fuentes: " + ", ".join(fonts))
    if not any(f.startswith("NotoSans") for f in fonts):
        print("ATENCIÓN: el PDF no usa Noto Sans; instalar las fuentes de resources/fuentes y exportar de nuevo.")
    for s in sheets:
        print(s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
