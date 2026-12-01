#!/usr/bin/env python3
"""Agrupa una o varias transcripciones en bloques de N segundos y, si es larga, la parte en tramos para leerla.

Uso:
    python compactar.py <carpeta o *.transcripcion.json ...> -o compacta.txt [--bloque 30] [--tramo-min 20]

Cada línea queda como «[P1 0:12:30] Ana: texto...». Con --tramo-min, además escribe compacta_tramo01.txt,
compacta_tramo02.txt... de esa duración cada uno, para leerlos por partes (o repartirlos entre subagentes).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from comun import hms


def cargar(entradas: list[Path]) -> list[dict]:
    archivos: list[Path] = []
    for e in entradas:
        archivos += sorted(e.glob("*.transcripcion.json")) if e.is_dir() else [e]
    segmentos = []
    for a in archivos:
        segmentos += json.loads(a.read_text(encoding="utf-8"))
    orden = {p: i for i, p in enumerate(dict.fromkeys(s.get("parte", "") for s in segmentos))}
    return sorted(segmentos, key=lambda s: (orden[s.get("parte", "")], s["inicio"]))


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Transcripción compacta en bloques, y tramos para leerla por partes")
    ap.add_argument("entradas", nargs="+", type=Path)
    ap.add_argument("-o", "--salida", type=Path, required=True)
    ap.add_argument("--bloque", type=int, default=30, help="segundos por bloque (por defecto 30)")
    ap.add_argument("--tramo-min", type=int, default=0, help="minutos por tramo (0 = sin tramos)")
    args = ap.parse_args()

    bloques: list[tuple[str, float, str]] = []  # (parte, inicio, línea)
    actual = None
    for s in cargar(args.entradas):
        parte, quien = s.get("parte", ""), s.get("hablante", "")
        clave = (parte, int(s["inicio"] // args.bloque), quien)
        if actual and actual[0] == clave:
            actual[2].append(s["texto"])
        else:
            if actual:
                bloques.append(actual)
            actual = [clave, s["inicio"], [s["texto"]]]
    if actual:
        bloques.append(actual)

    lineas = []
    for (parte, _, quien), inicio, textos in bloques:
        marca = f"[{(parte + ' ') if parte else ''}{hms(inicio)}]"
        lineas.append((parte, inicio, f"{marca} {(quien + ': ') if quien else ''}{' '.join(textos)}"))
    args.salida.write_text("\n".join(l for _, _, l in lineas) + "\n", encoding="utf-8")
    palabras = sum(len(l.split()) for _, _, l in lineas)
    print(f"{len(lineas)} bloques, ~{palabras} palabras -> {args.salida}")

    if args.tramo_min:
        tramos: list[list[str]] = []
        limite, parte_previa = None, None
        for parte, inicio, linea in lineas:
            if limite is None or parte != parte_previa or inicio >= limite:
                tramos.append([])
                limite = (inicio // (args.tramo_min * 60) + 1) * args.tramo_min * 60
                parte_previa = parte
            tramos[-1].append(linea)
        for i, t in enumerate(tramos, 1):
            destino = args.salida.with_name(f"{args.salida.stem}_tramo{i:02d}.txt")
            destino.write_text("\n".join(t) + "\n", encoding="utf-8")
        print(f"{len(tramos)} tramos de hasta {args.tramo_min} min -> {args.salida.stem}_tramoNN.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
