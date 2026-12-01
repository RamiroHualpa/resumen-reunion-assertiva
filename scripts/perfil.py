#!/usr/bin/env python3
"""Perfil del usuario de la skill: quién firma, cómo quiere el documento y qué términos corrige el glosario.

Uso:
    python perfil.py ruta                                   # dónde está (o estaría) el perfil
    python perfil.py mostrar                                # perfil completo (con los valores por defecto)
    python perfil.py crear --nombre "Ana Pérez" --cargo "Consultora IAM" [--audiencia interna] [--forzar]
    python perfil.py set documento.nivel_detalle=detallado texto_para_pegar.firma="Ana Pérez — Assertiva"
    python perfil.py glosario "ServiceNow" --variantes "service now,servis nao" [--cliente "Cliente X"]
    python perfil.py cliente "Cliente X" --generado-para "Cliente X S.A." [--sin-logo-producto] [--reviso "..."]

El perfil se guarda fuera de la skill: ~/.resumen-reunion-assertiva/perfil.json, o la ruta de la variable
RESUMEN_REUNION_PERFIL. Los valores de `set` se interpretan como JSON si pueden (true, 3, ["a","b"]); si no, texto.
"""

from __future__ import annotations

import argparse
import json
import sys

from comun import PERFIL_BASE, leer_perfil, ruta_perfil

AUDIENCIAS = ("cliente", "interna")
NIVELES = ("ejecutivo", "estandar", "detallado")


def guardar(perfil: dict) -> None:
    ruta = ruta_perfil()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(perfil, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Perfil guardado en {ruta}")


def leer_crudo() -> dict:
    ruta = ruta_perfil()
    if not ruta.exists():
        sys.exit(f"No hay perfil en {ruta}. Crearlo con:  python perfil.py crear --nombre \"...\"")
    return json.loads(ruta.read_text(encoding="utf-8"))


def valor(texto: str):
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        return texto


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Perfil del usuario de resumen-reunion-assertiva")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ruta")
    sub.add_parser("mostrar")
    c = sub.add_parser("crear")
    c.add_argument("--nombre", required=True)
    c.add_argument("--cargo", default="")
    c.add_argument("--empresa", default="Assertiva")
    c.add_argument("--audiencia", choices=AUDIENCIAS, default="cliente")
    c.add_argument("--nivel", choices=NIVELES, default="estandar")
    c.add_argument("--firma", default="", help="firma del texto para pegar (por defecto: nombre — cargo, empresa)")
    c.add_argument("--carpeta-salida", default="")
    c.add_argument("--forzar", action="store_true", help="reemplaza un perfil existente")
    s = sub.add_parser("set")
    s.add_argument("asignaciones", nargs="+", help="clave.sub=valor")
    g = sub.add_parser("glosario")
    g.add_argument("termino")
    g.add_argument("--variantes", default="", help="separadas por coma")
    g.add_argument("--cliente")
    k = sub.add_parser("cliente")
    k.add_argument("nombre")
    k.add_argument("--generado-para")
    k.add_argument("--proyecto")
    k.add_argument("--sin-logo-producto", action="store_true")
    k.add_argument("--reviso")
    k.add_argument("--aprobo")
    k.add_argument("--audiencia", choices=AUDIENCIAS)
    args = ap.parse_args()

    if args.cmd == "ruta":
        ruta = ruta_perfil()
        print(f"{ruta} ({'existe' if ruta.exists() else 'todavía no existe'})")
    elif args.cmd == "mostrar":
        print(json.dumps(leer_perfil(exigir=False), ensure_ascii=False, indent=2))
        if not ruta_perfil().exists():
            print("\n(Sin perfil guardado: estos son los valores por defecto.)")
    elif args.cmd == "crear":
        if ruta_perfil().exists() and not args.forzar:
            sys.exit(f"Ya existe un perfil en {ruta_perfil()}. Usar `set` para cambiarlo o --forzar para reemplazarlo.")
        perfil = json.loads(json.dumps(PERFIL_BASE))
        perfil.update(nombre=args.nombre, cargo=args.cargo, empresa=args.empresa)
        perfil["documento"].update(audiencia=args.audiencia, nivel_detalle=args.nivel)
        firma = args.firma or " — ".join(x for x in (args.nombre, ", ".join(y for y in (args.cargo, args.empresa) if y)) if x)
        perfil["texto_para_pegar"]["firma"] = firma
        perfil["salida"]["carpeta"] = args.carpeta_salida
        guardar(perfil)
    elif args.cmd == "set":
        perfil = leer_crudo()
        for asignacion in args.asignaciones:
            if "=" not in asignacion:
                sys.exit(f"Falta '=' en {asignacion!r}")
            clave, texto = asignacion.split("=", 1)
            nodo = perfil
            partes = clave.strip().split(".")
            for p in partes[:-1]:
                nodo = nodo.setdefault(p, {})
            nodo[partes[-1]] = valor(texto)
            print(f"{clave} = {nodo[partes[-1]]!r}")
        guardar(perfil)
    elif args.cmd == "glosario":
        perfil = leer_crudo()
        destino = perfil.setdefault("glosario", list(PERFIL_BASE["glosario"]))
        if args.cliente:
            destino = perfil.setdefault("clientes", {}).setdefault(args.cliente, {}).setdefault("glosario", [])
        variantes = [v.strip() for v in args.variantes.split(",") if v.strip()]
        for item in destino:
            if item["termino"].casefold() == args.termino.casefold():
                item["variantes"] = sorted(set(item.get("variantes", [])) | set(variantes))
                break
        else:
            destino.append({"termino": args.termino, "variantes": variantes})
        print(f"Glosario{' de ' + args.cliente if args.cliente else ''}: {args.termino} <- {variantes or '(sin variantes)'}")
        guardar(perfil)
    elif args.cmd == "cliente":
        perfil = leer_crudo()
        datos = perfil.setdefault("clientes", {}).setdefault(args.nombre, {})
        if args.generado_para:
            datos["generado_para"] = args.generado_para
        if args.proyecto:
            datos["proyecto"] = args.proyecto
        if args.sin_logo_producto:
            datos["logo_producto"] = False
        for campo in ("reviso", "aprobo", "audiencia"):
            if getattr(args, campo):
                datos[campo] = getattr(args, campo)
        print(json.dumps({args.nombre: datos}, ensure_ascii=False, indent=2))
        guardar(perfil)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
