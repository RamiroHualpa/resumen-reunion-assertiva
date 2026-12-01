#!/usr/bin/env python3
"""Convierte la síntesis de una reunión (sintesis.json) en el contenido del documento Assertiva, según el perfil.

Uso:
    python armar_minuta.py sintesis.json [-o contenido.json] [--audiencia cliente|interna]
                           [--nivel ejecutivo|estandar|detallado] [--cliente "Cliente X"] [--validar]

Escribe:
    contenido.json          entrada de generar_documento.py (plantilla Assertiva)
    texto_para_pegar.txt    versión corta para correo o chat (si texto_para_pegar.generar = true en el perfil)
y muestra en pantalla el nombre de archivo sugerido y las tareas del usuario del perfil.

El formato de sintesis.json está en resources/esquema-sintesis.md. El perfil decide la audiencia (cliente: sin notas
ni riesgos internos), el nivel de detalle, las secciones, si van los minutos y las citas, autor, revisor y firma.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

from comun import leer_perfil, perfil_para_cliente

ORDEN = ["resumen", "participantes", "temas", "decisiones", "tareas", "pendientes", "riesgos", "proximos_pasos",
         "notas_internas", "linea_de_tiempo"]
EJECUTIVO = {"resumen", "decisiones", "tareas", "pendientes", "proximos_pasos"}
SOLO_INTERNA = {"notas_internas"}
MARCAS = re.compile(r"\*\*([^*]+)\*\*|\*([^*\s][^*]*)\*|`([^`]+)`")


def fecha_txt(valor: str | None) -> str:
    if not valor:
        return ""
    try:
        return date.fromisoformat(str(valor)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return str(valor)


def nombre_archivo(plantilla: str, **datos) -> str:
    texto = plantilla.format_map({k: (v or "") for k, v in datos.items()})
    texto = re.sub(r'[<>:"/\\|?*]', "-", texto)
    return re.sub(r"\s{2,}", " ", texto).strip(" -")


class Armador:
    def __init__(self, s: dict, perfil: dict, audiencia: str, nivel: str, base: Path = Path(".")):
        self.s, self.p, self.audiencia, self.nivel, self.base = s, perfil, audiencia, nivel, base
        self.doc = perfil["documento"]
        self.minutos = bool(self.doc.get("incluir_minutos", True))
        self.citas = bool(self.doc.get("incluir_citas", False)) or nivel == "detallado"
        self.avisos: list[str] = []
        self.fuente = f"grabación de la reunión del {fecha_txt(s.get('fecha_reunion'))}."

    # utilidades -------------------------------------------------------------------------------------------------
    def visibles(self, items: list[dict]) -> list[dict]:
        if self.audiencia == "interna":
            return list(items or [])
        return [i for i in items or [] if not i.get("interno")]

    def texto_item(self, item: dict, campo: str) -> str:
        texto = str(item.get(campo, "")).strip()
        if item.get("a_confirmar"):
            texto += " *(a confirmar)*"
        if self.citas and item.get("cita"):
            texto += f" — «*{item['cita'].strip()}*»"
        return texto

    def secciones_activas(self) -> list[str]:
        pedidas = set(self.doc.get("secciones") or ORDEN)
        if self.nivel == "ejecutivo":
            pedidas &= EJECUTIVO
        if self.nivel == "detallado":
            pedidas |= {"linea_de_tiempo"}
        if self.audiencia == "interna":
            pedidas |= {"notas_internas"}
        else:
            pedidas -= SOLO_INTERNA
        return [k for k in ORDEN if k in pedidas]

    def tabla(self, cabecera, filas, anchos, titulo):
        if not self.minutos:
            cabecera, filas, anchos = cabecera[:-1], [f[:-1] for f in filas], anchos[:-1]
        return {"tipo": "tabla", "cabecera": cabecera, "filas": filas, "anchos_cm": anchos, "titulo": titulo,
                "fuente": self.fuente}

    def es_mio(self, responsable: str) -> bool:
        nombre = (self.p.get("nombre") or "").strip()
        if not nombre or not responsable:
            return False
        partes = [x for x in nombre.casefold().split() if len(x) > 2]
        resp = responsable.casefold()
        return nombre.casefold() in resp or (len(partes) >= 2 and partes[0] in resp and partes[-1] in resp)

    def validar(self) -> None:
        vistos = set()
        for clave in ("decisiones", "tareas", "pendientes", "riesgos"):
            for item in self.s.get(clave) or []:
                ident = item.get("id")
                if not ident:
                    self.avisos.append(f"{clave}: un ítem no tiene id")
                elif ident in vistos:
                    self.avisos.append(f"id repetido: {ident}")
                vistos.add(ident)
                if self.minutos and not item.get("minuto"):
                    self.avisos.append(f"{ident or clave}: sin minuto de la grabación")
        for t in self.s.get("tareas") or []:
            if not t.get("responsable"):
                self.avisos.append(f"{t.get('id')}: tarea sin responsable (sale «Sin asignar»)")
        if not self.s.get("resumen"):
            self.avisos.append("falta 'resumen'")

    # secciones --------------------------------------------------------------------------------------------------
    def datos_reunion(self) -> dict:
        s = self.s
        filas = [["Fecha", fecha_txt(s.get("fecha_reunion"))]]
        for etiqueta, clave in (("Hora", "hora"), ("Duración", "duracion"), ("Modalidad", "modalidad"),
                                ("Proyecto", "proyecto"), ("Objetivo", "objetivo")):
            if s.get(clave):
                filas.append([etiqueta, s[clave]])
        grabs = s.get("grabaciones") or []
        if len(grabs) > 1:
            filas.append(["Grabaciones", "; ".join(f"{g.get('id', '')}: {g.get('nombre', '')} ({g.get('duracion', '')})"
                                                   for g in grabs)])
        if self.minutos:
            filas.append(["Referencias", "Los minutos (H:MM:SS) indican el momento de la grabación donde se trató "
                                         "cada punto" + (" y P1, P2… la parte de la grabación." if len(grabs) > 1 else ".")])
        return {"titulo": "Datos de la reunión",
                "bloques": [{"tipo": "tabla", "cabecera": ["Dato", "Detalle"], "filas": filas, "anchos_cm": [4.0, None],
                             "fuente": None}]}

    def seccion(self, clave: str) -> dict | None:
        s = self.s
        if clave == "resumen":
            parrafos = s.get("resumen") or []
            if isinstance(parrafos, str):
                parrafos = [parrafos]
            return {"titulo": "Resumen", "bloques": [{"tipo": "parrafo", "texto": p} for p in parrafos]}
        if clave == "participantes":
            gente = self.visibles(s.get("participantes"))
            if not gente:
                return None
            filas = [[g.get("nombre", ""), g.get("organizacion", ""), g.get("rol", "")] for g in gente]
            return {"titulo": "Participantes", "bloques": [{"tipo": "tabla", "cabecera": ["Nombre", "Organización", "Rol"],
                                                            "filas": filas, "anchos_cm": [5.5, 4.5, None],
                                                            "titulo": "Participantes de la reunión",
                                                            "fuente": self.fuente}]}
        if clave == "temas":
            temas = self.visibles(s.get("temas"))
            if not temas:
                return None
            bloques = []
            for t in temas:
                titulo = t.get("titulo", "")
                bloques.append({"tipo": "subtitulo", "texto": titulo})
                if t.get("resumen"):
                    bloques.append({"tipo": "parrafo", "texto": t["resumen"]})
                puntos = list(t.get("puntos") or [])
                if self.nivel != "detallado":
                    puntos = puntos[:6]
                if puntos:
                    bloques.append({"tipo": "lista", "items": puntos})
                for img in t.get("imagenes") or []:
                    ruta = (self.base / img["archivo"]).resolve()
                    if not ruta.is_file():
                        self.avisos.append(f"no existe la imagen {ruta}")
                        continue
                    minuto = f", minuto {img['minuto']}" if self.minutos and img.get("minuto") else ""
                    bloques.append({"tipo": "imagen", "archivo": str(ruta), "titulo": img.get("titulo", ""),
                                    "fuente": f"captura de la grabación de la reunión{minuto}."})
                if self.minutos and t.get("minuto"):
                    bloques.append({"tipo": "parrafo", "texto": f"*Referencia en la grabación: {t['minuto']}.*"})
            return {"titulo": "Temas tratados", "bloques": bloques}
        if clave == "decisiones":
            items = self.visibles(s.get("decisiones"))
            if not items:
                return {"titulo": "Decisiones", "bloques": [{"tipo": "parrafo", "texto": "No se tomaron decisiones en la reunión."}]}
            filas = [[d.get("id", ""), self.texto_item(d, "descripcion"), d.get("quien", ""), d.get("minuto", "")] for d in items]
            return {"titulo": "Decisiones", "bloques": [self.tabla(["ID", "Decisión", "Quién la tomó o confirmó", "Minuto"],
                                                                 filas, [1.4, None, 4.0, 2.2], "Decisiones tomadas")]}
        if clave == "tareas":
            items = self.visibles(s.get("tareas"))
            if not items:
                return {"titulo": "Tareas y compromisos", "bloques": [{"tipo": "parrafo", "texto": "No quedaron tareas asignadas."}]}
            filas = [[t.get("id", ""), self.texto_item(t, "descripcion"), t.get("responsable") or "Sin asignar",
                      fecha_txt(t.get("fecha")) or "A definir", t.get("minuto", "")] for t in items]
            bloques = [self.tabla(["ID", "Tarea", "Responsable", "Fecha", "Minuto"], filas, [1.4, None, 3.6, 2.3, 2.2],
                                  "Tareas y compromisos")]
            mias = [t for t in items if self.es_mio(t.get("responsable", ""))]
            if self.audiencia == "interna" and self.doc.get("destacar_mis_tareas", True) and mias:
                bloques.append({"tipo": "subtitulo", "texto": f"Tareas de {self.p['nombre']}"})
                bloques.append({"tipo": "lista", "items": [
                    f"**{t['id']}** — {t.get('descripcion', '')} (fecha: {fecha_txt(t.get('fecha')) or 'a definir'})" for t in mias]})
            return {"titulo": "Tareas y compromisos", "bloques": bloques}
        if clave == "pendientes":
            items = self.visibles(s.get("pendientes"))
            if not items:
                return None
            filas = [[p.get("id", ""), self.texto_item(p, "descripcion"), p.get("a_cargo", ""), p.get("minuto", "")] for p in items]
            return {"titulo": "Pendientes y preguntas abiertas",
                    "bloques": [self.tabla(["ID", "Pendiente", "A cargo de", "Minuto"], filas, [1.4, None, 4.0, 2.2],
                                           "Pendientes y preguntas abiertas")]}
        if clave == "riesgos":
            items = self.visibles(s.get("riesgos"))
            if not items:
                return None
            filas = [[r.get("id", ""), self.texto_item(r, "descripcion"), r.get("impacto", ""), r.get("minuto", "")] for r in items]
            return {"titulo": "Riesgos y alertas",
                    "bloques": [self.tabla(["ID", "Riesgo o alerta", "Impacto", "Minuto"], filas, [1.4, None, 4.0, 2.2],
                                           "Riesgos y alertas mencionados")]}
        if clave == "proximos_pasos":
            pasos = self.visibles([p if isinstance(p, dict) else {"texto": p} for p in s.get("proximos_pasos") or []])
            bloques = [{"tipo": "lista", "items": [p["texto"] for p in pasos]}] if pasos else []
            if s.get("proxima_reunion"):
                bloques.append({"tipo": "parrafo", "texto": f"**Próxima reunión:** {s['proxima_reunion']}"})
            return {"titulo": "Próximos pasos", "bloques": bloques} if bloques else None
        if clave == "notas_internas":
            notas = s.get("notas_internas") or []
            if not notas:
                return None
            return {"titulo": "Notas internas",
                    "bloques": [{"tipo": "nota", "texto": "Sección de uso interno: no se comparte con el cliente."},
                                {"tipo": "lista", "items": notas}]}
        if clave == "linea_de_tiempo":
            eventos = self.visibles(s.get("linea_de_tiempo"))
            if not eventos:
                return None
            return {"titulo": "Línea de tiempo de la reunión", "anexo": True,
                    "bloques": [{"tipo": "tabla", "cabecera": ["Minuto", "Qué se trató"],
                                 "filas": [[e.get("minuto", ""), e.get("evento", "")] for e in eventos],
                                 "anchos_cm": [2.6, None], "titulo": "Línea de tiempo", "fuente": self.fuente}]}
        return None

    # documento --------------------------------------------------------------------------------------------------
    def contenido(self) -> dict:
        s, doc = self.s, self.doc
        cliente_datos = self.p.get("cliente_datos") or {}
        hoy = date.today().isoformat()
        version = str(s.get("version") or "1.0")
        versiones = s.get("versiones") or [{
            "fecha": hoy, "version": version,
            "cambios": f"Versión inicial: síntesis de la reunión del {fecha_txt(s.get('fecha_reunion'))} "
                       f"a partir de la grabación."}]
        autores = [a for a in [self.p.get("nombre")] + list(s.get("autores_extra") or []) if a]
        if not autores:
            autores = ["(completar el nombre en el perfil)"]
            self.avisos.append("el perfil no tiene nombre: el documento sale sin autor")
        secciones, anexos = [self.datos_reunion()], []
        for clave in self.secciones_activas():
            sec = self.seccion(clave)
            if sec:
                (anexos if sec.pop("anexo", False) else secciones).append(sec)
        portada = []
        proyecto = s.get("proyecto") or cliente_datos.get("proyecto")
        if proyecto:
            portada.append({"etiqueta": "Proyecto:", "valor": proyecto})
        portada.append({"etiqueta": "Fecha de la reunión:", "valor": fecha_txt(s.get("fecha_reunion"))})
        clasificacion = doc.get("clasificacion") or ("Uso interno" if self.audiencia == "interna" else "")
        titulo = s.get("titulo", "Reunión")
        prefijo = doc.get("prefijo_titulo") or ""
        out = {
            "titulo": f"{prefijo} — {titulo}" if prefijo and not titulo.lower().startswith(prefijo.lower()) else titulo,
            "version": versiones[-1]["version"],
            "fecha": versiones[-1]["fecha"],
            "descripcion": s.get("descripcion") or "Síntesis de lo conversado: decisiones, tareas, pendientes y próximos pasos",
            "generado_para": cliente_datos.get("generado_para") or s.get("cliente") or "",
            "portada_extra": portada,
            "autores": autores,
            "versiones": versiones,
            "reviso": doc.get("reviso", ""),
            "aprobo": doc.get("aprobo", ""),
            "logo_producto": bool(doc.get("logo_producto", True)),
            "secciones": secciones,
        }
        if clasificacion:
            out["clasificacion"] = clasificacion
        if anexos:
            out["anexos"] = anexos
        return out

    def texto_para_pegar(self) -> str:
        s, cfg = self.s, self.p.get("texto_para_pegar") or {}
        lineas = []
        if cfg.get("saludo"):
            lineas += [cfg["saludo"], ""]
        lineas.append(f"Compartimos la síntesis de la reunión «{s.get('titulo', '')}» del {fecha_txt(s.get('fecha_reunion'))}.")
        resumen = s.get("resumen") or []
        if isinstance(resumen, str):
            resumen = [resumen]
        if resumen:
            lineas += ["", resumen[0]]

        def bloque(titulo, items):
            if items:
                lineas.extend(["", titulo] + [f"• {i}" for i in items])

        bloque("Decisiones:", [f"{d.get('descripcion', '')}" + (" (a confirmar)" if d.get("a_confirmar") else "")
                               for d in self.visibles(s.get("decisiones"))])
        bloque("Tareas:", [f"{t.get('descripcion', '')} — {t.get('responsable') or 'sin asignar'}"
                           + (f", {fecha_txt(t['fecha'])}" if t.get("fecha") else "") for t in self.visibles(s.get("tareas"))])
        bloque("Pendientes:", [f"{p.get('descripcion', '')}" + (f" — {p['a_cargo']}" if p.get("a_cargo") else "")
                               for p in self.visibles(s.get("pendientes"))])
        pasos = [p if isinstance(p, str) else p.get("texto", "") for p in self.visibles(
            [p if isinstance(p, dict) else {"texto": p} for p in s.get("proximos_pasos") or []])]
        bloque("Próximos pasos:", pasos)
        if s.get("proxima_reunion"):
            lineas += ["", f"Próxima reunión: {s['proxima_reunion']}"]
        lineas += ["", "Quedamos atentos a cualquier comentario o corrección."]
        if cfg.get("firma"):
            lineas += ["", cfg["firma"]]
        texto = "\n".join(lineas) + "\n"
        return MARCAS.sub(lambda m: next(g for g in m.groups() if g), texto)  # texto plano: sin ** * `


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="sintesis.json + perfil -> contenido.json (plantilla Assertiva)")
    ap.add_argument("sintesis", type=Path)
    ap.add_argument("-o", "--salida", type=Path)
    ap.add_argument("--audiencia", choices=("cliente", "interna"))
    ap.add_argument("--nivel", choices=("ejecutivo", "estandar", "detallado"))
    ap.add_argument("--cliente", help="por defecto, el campo 'cliente' de la síntesis")
    ap.add_argument("--validar", action="store_true", help="solo revisa la síntesis")
    args = ap.parse_args()

    s = json.loads(args.sintesis.read_text(encoding="utf-8"))
    perfil = perfil_para_cliente(leer_perfil(exigir=False), args.cliente or s.get("cliente"))
    audiencia = args.audiencia or perfil["documento"].get("audiencia", "cliente")
    nivel = args.nivel or perfil["documento"].get("nivel_detalle", "estandar")
    armador = Armador(s, perfil, audiencia, nivel, args.sintesis.resolve().parent)
    armador.validar()
    contenido = armador.contenido()
    for aviso in armador.avisos:
        print(f"AVISO: {aviso}")
    if args.validar:
        print("Síntesis revisada." if not armador.avisos else f"{len(armador.avisos)} avisos.")
        return 0

    destino = args.salida or args.sintesis.with_name("contenido.json")
    destino.write_text(json.dumps(contenido, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Contenido ({audiencia}, {nivel}, {len(contenido['secciones'])} secciones) -> {destino}")
    sugerido = nombre_archivo(perfil["salida"].get("nombre_archivo") or "{titulo} v{version}",
                              fecha=s.get("fecha_reunion", ""), cliente=contenido["generado_para"],
                              titulo=s.get("titulo", "Reunión"), version=contenido["version"], audiencia=audiencia)
    if audiencia == "interna" and "{audiencia}" not in (perfil["salida"].get("nombre_archivo") or ""):
        sugerido += " (interna)"
    print(f"Nombre sugerido: {sugerido}.docx")
    if perfil["salida"].get("carpeta"):
        print(f"Carpeta de salida del perfil: {perfil['salida']['carpeta']}")
    if (perfil.get("texto_para_pegar") or {}).get("generar", True):
        texto = destino.with_name("texto_para_pegar.txt" if audiencia == "cliente" else "texto_para_pegar_interna.txt")
        texto.write_text(armador.texto_para_pegar(), encoding="utf-8")
        print(f"Texto para pegar -> {texto}")
    mias = [t for t in s.get("tareas") or [] if armador.es_mio(t.get("responsable", ""))]
    if mias:
        print(f"\nTareas de {perfil['nombre']}:")
        for t in mias:
            print(f"  {t.get('id')}: {t.get('descripcion')} (fecha: {fecha_txt(t.get('fecha')) or 'a definir'})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
