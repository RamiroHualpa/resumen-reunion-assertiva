"""Funciones compartidas: perfil del usuario, glosario y formato de tiempos.

El perfil vive FUERA de la skill (para que una actualización de la skill no lo pise):
    1. la ruta de la variable de entorno RESUMEN_REUNION_PERFIL, si está definida;
    2. si no, ~/.resumen-reunion-assertiva/perfil.json
"""

from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
RESOURCES = SKILL / "resources"

PERFIL_BASE: dict = {
    "version_perfil": 1,
    "nombre": "",
    "cargo": "",
    "empresa": "Assertiva",
    "documento": {
        "audiencia": "cliente",
        "nivel_detalle": "estandar",
        "secciones": ["resumen", "participantes", "temas", "decisiones", "tareas", "pendientes", "riesgos",
                      "proximos_pasos"],
        "incluir_minutos": True,
        "incluir_citas": False,
        "logo_producto": True,
        "prefijo_titulo": "Minuta de reunión",
        "reviso": "",
        "aprobo": "",
        "clasificacion": "",
        "destacar_mis_tareas": True,
    },
    "texto_para_pegar": {"generar": True, "saludo": "Hola a todos:", "firma": ""},
    "transcripcion": {"modelo": "large-v3-turbo", "idioma": "es", "dispositivo": "cpu", "precision": "int8",
                      "hilos": 0, "carpeta_modelos": ""},
    "salida": {"carpeta": "", "nombre_archivo": "{fecha} {cliente} - {titulo} v{version}"},
    "glosario": [
        {"termino": "SailPoint", "variantes": ["sail point", "seil point", "sailpoin"]},
        {"termino": "ISC", "variantes": ["I.S.C."]},
        {"termino": "Identity Security Cloud", "variantes": []},
        {"termino": "NERM", "variantes": ["nerd", "narm", "nerv", "nar m"]},
        {"termino": "Entra ID", "variantes": ["entry d", "entraid", "entra i d"]},
        {"termino": "Active Directory", "variantes": ["director activo"]},
        {"termino": "access profile", "variantes": ["access perfil"]},
        {"termino": "lifecycle state", "variantes": ["life cycle state"]},
        {"termino": "workflow", "variantes": ["work flow"]},
        {"termino": "transform", "variantes": []},
    ],
    "clientes": {},
}

DOC_KEYS_POR_CLIENTE = {"logo_producto", "reviso", "aprobo", "clasificacion", "audiencia", "nivel_detalle",
                        "secciones", "incluir_minutos", "incluir_citas", "prefijo_titulo"}


def ruta_perfil() -> Path:
    env = os.environ.get("RESUMEN_REUNION_PERFIL")
    return Path(env).expanduser() if env else Path.home() / ".resumen-reunion-assertiva" / "perfil.json"


def _fusionar(base: dict, extra: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k != "clientes":
            out[k] = _fusionar(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def leer_perfil(ruta: Path | None = None, exigir: bool = True) -> dict:
    """Perfil del usuario fusionado con los valores por defecto."""
    ruta = ruta or ruta_perfil()
    if not ruta.exists():
        if exigir:
            raise SystemExit(f"No hay perfil en {ruta}. Crearlo con:  python scripts/perfil.py crear --nombre \"...\"")
        return copy.deepcopy(PERFIL_BASE)
    return _fusionar(PERFIL_BASE, json.loads(ruta.read_text(encoding="utf-8")))


def perfil_para_cliente(perfil: dict, cliente: str | None) -> dict:
    """Aplica los ajustes del cliente (si existen) sobre el perfil: documento y glosario."""
    if not cliente:
        return perfil
    datos = None
    for nombre, valor in (perfil.get("clientes") or {}).items():
        if nombre.casefold() == cliente.casefold():
            datos = valor
            break
    if not datos:
        return perfil
    out = copy.deepcopy(perfil)
    for k, v in datos.items():
        if k in DOC_KEYS_POR_CLIENTE:
            out["documento"][k] = v
        elif k == "glosario":
            out["glosario"] = list(out.get("glosario") or []) + list(v or [])
        else:
            out.setdefault("cliente_datos", {})[k] = v
    return out


def glosario_terminos(perfil: dict) -> list[str]:
    return [g["termino"] for g in perfil.get("glosario") or [] if g.get("termino")]


def corregir_con_glosario(texto: str, perfil: dict) -> str:
    """Reemplaza las variantes mal transcriptas por el término correcto (palabra completa, sin distinguir mayúsculas)."""
    for g in perfil.get("glosario") or []:
        for variante in g.get("variantes") or []:
            if not variante.strip():
                continue
            patron = r"(?<![\w])" + re.escape(variante) + r"(?![\w])"
            texto = re.sub(patron, g["termino"], texto, flags=re.IGNORECASE)
    return texto


def hms(segundos: float) -> str:
    s = int(segundos)
    return f"{s // 3600:d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def a_segundos(valor: str | int | float) -> float:
    """'1:02:03', '02:03', '123' o '1:02:03.500' -> segundos."""
    if isinstance(valor, (int, float)):
        return float(valor)
    partes = [float(p.replace(",", ".")) for p in str(valor).strip().split(":")]
    total = 0.0
    for p in partes:
        total = total * 60 + p
    return total
