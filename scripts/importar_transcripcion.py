#!/usr/bin/env python3
"""Convierte una transcripción ya hecha (Teams .vtt o .docx, o un .txt con [H:MM:SS]) al formato de la skill.

Uso:
    python importar_transcripcion.py transcript.vtt -o <carpeta> [--parte P1] [--cliente "Cliente X"]

La transcripción de Teams trae el nombre de quien habla, cosa que Whisper no da: si existe, conviene usarla
(sola o junto con la de Whisper). Escribe <nombre>.transcripcion.json y .txt como transcribir.py, con "hablante".
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from comun import a_segundos, corregir_con_glosario, hms, leer_perfil, perfil_para_cliente

FLECHA = re.compile(r"^\s*(\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d+)?)\s*-->\s*(\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d+)?)")
VOZ = re.compile(r"<v\s+([^>]+)>(.*?)(?:</v>|$)", re.S)
CABECERA_DOCX = re.compile(r"^(?P<quien>.+?)\s{1,}(?P<t>\d{1,2}:\d{2}(?::\d{2})?)\s*$")
LINEA_TXT = re.compile(r"^\[(?:(?P<parte>P\d+)\s+)?(?P<t>\d{1,2}:\d{2}(?::\d{2})?)\]\s*(?:(?P<quien>[^:]{2,40}):\s)?(?P<texto>.*)$")


def lineas_de(archivo: Path) -> list[str]:
    if archivo.suffix.lower() == ".docx":
        try:
            from docx import Document
        except ImportError:
            sys.exit("Falta python-docx:  python -m pip install python-docx")
        return [p.text for p in Document(str(archivo)).paragraphs]
    return archivo.read_text(encoding="utf-8-sig", errors="replace").splitlines()


def desde_vtt(lineas: list[str]) -> list[dict]:
    out, i = [], 0
    while i < len(lineas):
        m = FLECHA.match(lineas[i])
        if not m:
            i += 1
            continue
        inicio, fin = a_segundos(m.group(1)), a_segundos(m.group(2))
        bloque = []
        i += 1
        while i < len(lineas) and lineas[i].strip() and not FLECHA.match(lineas[i]):
            bloque.append(lineas[i].strip())
            i += 1
        texto = " ".join(bloque)
        quien = ""
        v = VOZ.search(texto)
        if v:
            quien, texto = v.group(1).strip(), VOZ.sub(lambda x: x.group(2), texto)
        texto = re.sub(r"<[^>]+>", "", texto).strip()
        if texto:
            out.append({"inicio": inicio, "fin": fin, "hablante": quien, "texto": texto})
    return out


def desde_cabeceras(lineas: list[str]) -> list[dict]:
    out, actual = [], None
    for linea in lineas:
        linea = linea.strip()
        if not linea:
            continue
        m = CABECERA_DOCX.match(linea)
        if m and len(m.group("quien")) <= 60:
            if actual and actual["texto"]:
                out.append(actual)
            actual = {"inicio": a_segundos(m.group("t")), "fin": None, "hablante": m.group("quien").strip(), "texto": ""}
        elif actual is not None:
            actual["texto"] = (actual["texto"] + " " + linea).strip()
    if actual and actual["texto"]:
        out.append(actual)
    for a, b in zip(out, out[1:]):
        a["fin"] = b["inicio"]
    if out:
        out[-1]["fin"] = out[-1]["inicio"]
    return out


def desde_txt(lineas: list[str]) -> list[dict]:
    out = []
    for linea in lineas:
        m = LINEA_TXT.match(linea.strip())
        if m:
            t = a_segundos(m.group("t"))
            out.append({"inicio": t, "fin": t, "hablante": (m.group("quien") or "").strip(), "texto": m.group("texto")})
    return out


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Importa una transcripción de Teams (.vtt/.docx) o .txt con marcas")
    ap.add_argument("archivo", type=Path)
    ap.add_argument("-o", "--salida", type=Path, required=True)
    ap.add_argument("--parte", default="", help="P1, P2... si la reunión tiene varias grabaciones")
    ap.add_argument("--cliente")
    args = ap.parse_args()

    perfil = perfil_para_cliente(leer_perfil(exigir=False), args.cliente)
    lineas = lineas_de(args.archivo)
    segmentos = []
    for lector in (desde_vtt, desde_cabeceras, desde_txt):
        segmentos = lector(lineas)
        if segmentos:
            break
    if not segmentos:
        sys.exit("No se reconoció el formato: se esperaban marcas 00:00:00.000 --> ..., «Nombre 0:03» o [H:MM:SS].")

    args.salida.mkdir(parents=True, exist_ok=True)
    base = args.salida / (args.archivo.stem + ".transcripcion")
    ruta_txt, ruta_json = base.parent / (base.name + ".txt"), base.parent / (base.name + ".json")
    salida = []
    with open(ruta_txt, "w", encoding="utf-8") as txt:
        for s in segmentos:
            texto = corregir_con_glosario(s["texto"], perfil)
            salida.append({"parte": args.parte, "inicio": round(s["inicio"], 1), "fin": round(s["fin"] or s["inicio"], 1),
                           "hablante": s["hablante"], "texto": texto, "texto_original": s["texto"]})
            quien = f"{s['hablante']}: " if s["hablante"] else ""
            txt.write(f"[{(args.parte + ' ') if args.parte else ''}{hms(s['inicio'])}] {quien}{texto}\n")
    ruta_json.write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
    hablantes = sorted({s["hablante"] for s in salida if s["hablante"]})
    print(f"{len(salida)} segmentos, {len(hablantes)} hablantes ({', '.join(hablantes) or 'sin nombres'}) -> {ruta_txt}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
