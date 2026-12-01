#!/usr/bin/env python3
"""Transcribe una o varias grabaciones (mp4, m4a, mp3, wav, webm...) en la PC, con marcas de tiempo.

Uso:
    python transcribir.py grabacion.mp4 [parte2.mp4 ...] -o <carpeta> [--cliente "Cliente X"] [--prompt "..."]

Por cada grabación escribe en la carpeta:
    <nombre>.transcripcion.json   [{"parte", "inicio", "fin", "texto", "texto_original"}]
    <nombre>.transcripcion.txt    una línea por segmento: [H:MM:SS] texto   (se escribe a medida que avanza)

Usa faster-whisper (sin ffmpeg: decodifica con PyAV). El modelo, el idioma y los hilos salen del perfil
(transcripcion.*). El glosario del perfil (y el del cliente) orienta a Whisper y corrige las variantes mal
transcriptas; el texto sin corregir queda en "texto_original". Nada sale de la PC: el modelo se descarga una sola vez.
"""

from __future__ import annotations

import argparse
import inspect
import json
import os
import sys
import time
from pathlib import Path

from comun import corregir_con_glosario, glosario_terminos, hms, leer_perfil, perfil_para_cliente


def decodificar(ruta: Path):
    """Audio de cualquier contenedor (mp4, m4a, wav...) a mono 16 kHz float32 con PyAV.

    Se hace acá y no dentro de faster-whisper porque algunas combinaciones de versiones de PyAV y faster-whisper
    fallan al abrir el archivo (p. ej. «unexpected keyword argument 'metadata_errors'»).
    """
    import av
    import numpy as np
    from av.audio.resampler import AudioResampler

    partes = []
    with av.open(str(ruta)) as contenedor:
        if not contenedor.streams.audio:
            raise SystemExit(f"{ruta.name} no tiene pista de audio")
        flujo = contenedor.streams.audio[0]
        remuestreo = AudioResampler(format="s16", layout="mono", rate=16000)
        for cuadro in contenedor.decode(flujo):
            for c in remuestreo.resample(cuadro):
                partes.append(c.to_ndarray().reshape(-1))
        for c in remuestreo.resample(None):
            partes.append(c.to_ndarray().reshape(-1))
    if not partes:
        raise SystemExit(f"{ruta.name}: no se pudo leer audio")
    return np.concatenate(partes).astype(np.float32) / 32768.0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    ap = argparse.ArgumentParser(description="Transcripción local con marcas de tiempo (faster-whisper)")
    ap.add_argument("grabaciones", nargs="+", type=Path)
    ap.add_argument("-o", "--salida", type=Path, required=True, help="carpeta de trabajo")
    ap.add_argument("--cliente", help="aplica el glosario del cliente del perfil")
    ap.add_argument("--prompt", default="", help="contexto extra para Whisper (tema, nombres propios)")
    ap.add_argument("--modelo", help="pisa transcripcion.modelo del perfil (p. ej. small para probar rápido)")
    args = ap.parse_args()

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit("Falta faster-whisper. Instalarlo con:  python -m pip install faster-whisper")

    perfil = perfil_para_cliente(leer_perfil(exigir=False), args.cliente)
    cfg = perfil["transcripcion"]
    terminos = glosario_terminos(perfil)
    prompt = (args.prompt + " " if args.prompt else "") + "Reunión de trabajo. " + ", ".join(terminos)
    hilos = int(cfg.get("hilos") or 0) or max(1, (os.cpu_count() or 4) - 2)
    args.salida.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    modelo = WhisperModel(args.modelo or cfg["modelo"], device=cfg.get("dispositivo", "cpu"),
                          compute_type=cfg.get("precision", "int8"), cpu_threads=hilos,
                          download_root=cfg.get("carpeta_modelos") or None)
    print(f"Modelo {args.modelo or cfg['modelo']} cargado en {time.time() - t0:.0f} s ({hilos} hilos)")

    varias = len(args.grabaciones) > 1
    for n, grabacion in enumerate(args.grabaciones, 1):
        if not grabacion.exists():
            sys.exit(f"No existe {grabacion}")
        parte = f"P{n}" if varias else ""
        base = args.salida / (grabacion.stem + ".transcripcion")
        ruta_txt, ruta_json = base.parent / (base.name + ".txt"), base.parent / (base.name + ".json")
        t1 = time.time()
        opciones = dict(language=cfg.get("idioma", "es"), vad_filter=True, beam_size=1,
                        initial_prompt=prompt[:600], condition_on_previous_text=False)
        if "hotwords" in inspect.signature(modelo.transcribe).parameters:  # faster-whisper >= 1.1
            opciones["hotwords"] = ", ".join(terminos)[:600] or None
        segmentos, info = modelo.transcribe(decodificar(grabacion), **opciones)
        print(f"[{parte or 'grabación'}] {grabacion.name}: {hms(info.duration)} de audio")
        salida = []
        aviso = 300.0
        with open(ruta_txt, "w", encoding="utf-8") as txt:
            for s in segmentos:
                original = s.text.strip()
                if not original:
                    continue
                texto = corregir_con_glosario(original, perfil)
                salida.append({"parte": parte, "inicio": round(s.start, 1), "fin": round(s.end, 1),
                               "texto": texto, "texto_original": original})
                txt.write(f"[{(parte + ' ') if parte else ''}{hms(s.start)}] {texto}\n")
                txt.flush()
                if s.end >= aviso:
                    print(f"  ... {hms(s.end)} de {hms(info.duration)} ({time.time() - t1:.0f} s)")
                    aviso += 300.0
        ruta_json.write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  listo: {len(salida)} segmentos en {time.time() - t1:.0f} s -> {ruta_txt}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
