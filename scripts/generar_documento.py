#!/usr/bin/env python3
"""Genera un documento Word (.docx) con la plantilla corporativa de Assertiva a partir de un JSON de contenido.

Uso:
    python generar_documento.py contenido.json                 # escribe <titulo>-v<version>.docx junto al JSON
    python generar_documento.py contenido.json -o salida.docx
    python generar_documento.py contenido.json --validar       # solo revisa el JSON, no escribe nada

El formato del JSON está en resources/esquema-contenido.md. El aspecto (colores, fuentes, márgenes, logos y marca
de agua) sale de resources/plantilla.json. Después, exportar a PDF con scripts/exportar_pdf.ps1 (actualiza el índice).

Requisito: python-docx (pip install python-docx).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from xml.sax.saxutils import quoteattr

SKILL = Path(__file__).resolve().parent.parent
RESOURCES = SKILL / "resources"

try:
    from docx import Document
    from docx.enum.section import WD_ORIENT, WD_SECTION
    from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
    from docx.oxml import OxmlElement, parse_xml
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor
except ImportError:  # pragma: no cover
    sys.exit("Falta python-docx. Instalarlo con:  python -m pip install python-docx")

INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*\s][^*]*\*|`[^`]+`)")
SHORT_TABLE_ROWS = 12
VERSION_HEADER = ["Fecha actualización documento (dd/mm/yyyy)",
                  "Nombre completo de la persona que efectúa el ajuste", "Descripción detallada del cambio"]
BLOCK_TYPES = {"parrafo", "lista", "numerada", "subtitulo", "subtitulo3", "tabla", "imagen", "codigo", "nota",
               "salto_de_pagina"}
WATERMARK_SHAPETYPE = (
    '<v:shapetype id="_x0000_t136" coordsize="21600,21600" o:spt="136" adj="10800" '
    'path="m@7,l@8,m@5,21600l@6,21600e"><v:formulas><v:f eqn="sum #0 0 10800"/><v:f eqn="prod #0 2 1"/>'
    '<v:f eqn="sum 21600 0 @1"/><v:f eqn="sum 0 0 @2"/><v:f eqn="sum 21600 0 @3"/><v:f eqn="if @0 @3 0"/>'
    '<v:f eqn="if @0 21600 @1"/><v:f eqn="if @0 0 @2"/><v:f eqn="if @0 @4 21600"/><v:f eqn="mid @5 @6"/>'
    '<v:f eqn="mid @8 @5"/><v:f eqn="mid @7 @8"/><v:f eqn="mid @6 @7"/><v:f eqn="sum @6 0 @5"/></v:formulas>'
    '<v:path textpathok="t" o:connecttype="custom" o:connectlocs="@9,0;@10,10800;@11,21600;@12,10800" '
    'o:connectangles="270,180,90,0"/><v:textpath on="t" fitshape="t"/><v:handles>'
    '<v:h position="#0,bottomRight" xrange="6629,14971"/></v:handles><o:lock v:ext="edit" text="t" '
    'shapetype="t"/></v:shapetype>')


# --- validación del contenido ------------------------------------------------------------------------------------
def ddmmyyyy(value: str) -> str:
    try:
        return date.fromisoformat(str(value)[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return str(value)


def validate(doc: dict) -> list[str]:
    errors: list[str] = []
    for key in ("titulo", "version", "fecha"):
        if not isinstance(doc.get(key), str) or not doc[key].strip():
            errors.append(f"falta '{key}' (texto)")
    if isinstance(doc.get("fecha"), str):
        try:
            date.fromisoformat(doc["fecha"])
        except ValueError:
            errors.append("'fecha' debe ser AAAA-MM-DD")
    if not isinstance(doc.get("autores"), list) or not doc["autores"]:
        errors.append("falta 'autores' (lista con al menos un nombre)")
    versions = doc.get("versiones")
    if not isinstance(versions, list) or not versions:
        errors.append("falta 'versiones' (lista con al menos una versión)")
    else:
        for i, v in enumerate(versions):
            for key in ("fecha", "version", "cambios"):
                if not v.get(key):
                    errors.append(f"versiones[{i}]: falta '{key}'")
    sections = doc.get("secciones")
    if not isinstance(sections, list) or not sections:
        errors.append("falta 'secciones' (lista)")
    for group in ("secciones", "anexos"):
        for i, s in enumerate(doc.get(group) or []):
            where = f"{group}[{i}]"
            if not s.get("titulo"):
                errors.append(f"{where}: falta 'titulo'")
            for j, b in enumerate(s.get("bloques") or []):
                kind = b.get("tipo")
                bw = f"{where}.bloques[{j}]"
                if kind not in BLOCK_TYPES:
                    errors.append(f"{bw}: tipo '{kind}' desconocido (válidos: {', '.join(sorted(BLOCK_TYPES))})")
                elif kind in ("parrafo", "subtitulo", "subtitulo3", "codigo", "nota") and not b.get("texto"):
                    errors.append(f"{bw}: falta 'texto'")
                elif kind in ("lista", "numerada") and not b.get("items"):
                    errors.append(f"{bw}: falta 'items'")
                elif kind == "tabla":
                    head, rows = b.get("cabecera") or [], b.get("filas") or []
                    if not head:
                        errors.append(f"{bw}: falta 'cabecera'")
                    for k, row in enumerate(rows):
                        if len(row) != len(head):
                            errors.append(f"{bw}: la fila {k} tiene {len(row)} celdas y la cabecera {len(head)}")
                    widths = b.get("anchos_cm")
                    if widths is not None and len(widths) != len(head):
                        errors.append(f"{bw}: 'anchos_cm' debe tener {len(head)} valores (null = el resto)")
                elif kind == "imagen" and not b.get("archivo"):
                    errors.append(f"{bw}: falta 'archivo'")
    return errors


# --- escritor -----------------------------------------------------------------------------------------------------
class AssertivaWriter:
    def __init__(self, doc: dict, template: dict, base: Path):
        self.d, self.t, self.base = doc, template, base
        self.docx = Document()
        self.table_n = self.figure_n = 0
        self.h1 = self.h2 = self.h3 = 0
        self._styles()

    # colores, tamaños y estilos
    def rgb(self, key: str) -> RGBColor:
        return RGBColor.from_string(self.t["colores"][key])

    def size(self, key: str) -> float:
        return self.t["tamanos_pt"][key]

    @property
    def text_width(self) -> float:
        m = self.t["margenes_cm"]
        return self.t["papel_cm"]["ancho"] - m["izquierdo"] - m["derecho"]

    def _rfonts(self, rpr, font: str) -> None:
        fonts = rpr.find(qn("w:rFonts"))
        if fonts is None:
            fonts = OxmlElement("w:rFonts")
            rpr.insert(0, fonts)
        for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{attr}"), None)
        for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
            fonts.set(qn(f"w:{attr}"), font)

    def _style_font(self, style, size=None, bold=None, color=None) -> None:
        style.font.name = self.t["fuente"]
        if size is not None:
            style.font.size = Pt(size)
        if bold is not None:
            style.font.bold = bold
        if color:
            style.font.color.rgb = self.rgb(color)
        self._rfonts(style.element.get_or_add_rPr(), self.t["fuente"])

    def _styles(self) -> None:
        st = self.docx.styles
        defaults = st.element.find(qn("w:docDefaults"))
        if defaults is not None:
            rpr = defaults.find(f"{qn('w:rPrDefault')}/{qn('w:rPr')}")
            if rpr is not None:
                self._rfonts(rpr, self.t["fuente"])
        normal = st["Normal"]
        self._style_font(normal, self.size("normal"))
        normal.paragraph_format.space_after = Pt(6)
        normal.paragraph_format.line_spacing = 1.15
        for level, before in ((1, 14), (2, 10), (3, 8)):
            h = st[f"Heading {level}"]
            self._style_font(h, self.size(f"h{level}"), True, "titulo_oscuro")
            h.font.italic = False
            h.paragraph_format.space_before = Pt(before)
            h.paragraph_format.space_after = Pt(6)
            h.paragraph_format.keep_with_next = True
        self._style_font(st["Caption"], self.size("tabla"), False, "titulo")
        st["Caption"].font.italic = False
        for name in ("List Bullet", "List Bullet 2", "List Number"):
            self._style_font(st[name])
        sec = self.docx.sections[0]
        sec.page_width, sec.page_height = Cm(self.t["papel_cm"]["ancho"]), Cm(self.t["papel_cm"]["alto"])
        m = self.t["margenes_cm"]
        sec.left_margin, sec.right_margin = Cm(m["izquierdo"]), Cm(m["derecho"])
        sec.top_margin, sec.bottom_margin = Cm(m["superior"]), Cm(m["inferior"])
        sec.header_distance, sec.footer_distance = Cm(m["encabezado"]), Cm(m["pie"])

    # texto
    def rich(self, paragraph, text: str, size: float | None = None) -> None:
        for part in INLINE.split(str(text)):
            if not part:
                continue
            if part.startswith("**"):
                run = paragraph.add_run(part[2:-2])
                run.bold = True
            elif part.startswith("`"):
                run = paragraph.add_run(part[1:-1])
                run.font.name = self.t["fuente_codigo"]
                run.font.size = Pt((size or self.size("normal")) - 1)
                continue
            elif part.startswith("*"):
                run = paragraph.add_run(part[1:-1])
                run.italic = True
            else:
                run = paragraph.add_run(part)
            if size:
                run.font.size = Pt(size)

    def p(self, text: str, style: str | None = None, size: float | None = None, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
        par = self.docx.add_paragraph(style=style) if style else self.docx.add_paragraph()
        self.rich(par, text, size)
        par.alignment = align
        return par

    def run(self, paragraph, text: str, size=None, bold=False, italic=False, color=None, font=None):
        run = paragraph.add_run(text)
        run.bold, run.italic = bold or None, italic or None
        if size:
            run.font.size = Pt(size)
        if color:
            run.font.color.rgb = self.rgb(color)
        if font:
            run.font.name = font
        return run

    def field(self, paragraph, instr: str, placeholder: str, size=None, color=None) -> None:
        def fld(kind: str):
            r = paragraph.add_run()
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
            r._r.append(el)
            if size:
                r.font.size = Pt(size)
            if color:
                r.font.color.rgb = self.rgb(color)
        fld("begin")
        r = paragraph.add_run()
        code = OxmlElement("w:instrText")
        code.set(qn("xml:space"), "preserve")
        code.text = instr
        r._r.append(code)
        fld("separate")
        self.run(paragraph, placeholder, size, color=color)
        fld("end")

    def shade(self, cell, color: str) -> None:
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), color)
        cell._tc.get_or_add_tcPr().append(shd)

    def borders(self, table, color: str | None, size: int) -> None:
        el = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            b = OxmlElement(f"w:{edge}")
            if color is None:
                b.set(qn("w:val"), "nil")
            else:
                for k, v in (("val", "single"), ("sz", str(size)), ("space", "0"), ("color", color)):
                    b.set(qn(f"w:{k}"), v)
            el.append(b)
        table._tbl.tblPr.append(el)

    def picture(self, run, name: str, height_cm: float, label: str = "Logo") -> None:
        shape = run.add_picture(str(RESOURCES / name), height=Cm(height_cm))
        shape._inline.docPr.set("name", label)
        shape._inline.docPr.set("descr", label)

    def page_break(self) -> None:
        self.docx.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def heading(self, text: str, level: int = 1, page_break: bool = False):
        h = self.docx.add_heading(text, level=level)
        h.paragraph_format.page_break_before = page_break
        return h

    # encabezado, pie y marca de agua
    def watermark(self, paragraph) -> None:
        opacity = f"{round(self.t['marca_de_agua_opacidad'] * 65536)}f"
        font = f'font-family:"{self.t["fuente"]}";font-weight:bold'
        style = (f"position:absolute;margin-left:0;margin-top:0;width:600pt;height:120pt;"
                 f"rotation:{self.t['marca_de_agua_rotacion']:g};z-index:-251657216;mso-position-horizontal:center;"
                 "mso-position-horizontal-relative:page;mso-position-vertical:center;"
                 "mso-position-vertical-relative:page")
        xml = ('<w:r xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
               'xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">'
               '<w:rPr><w:noProof/></w:rPr><w:pict>' + WATERMARK_SHAPETYPE +
               f'<v:shape id="MarcaDeAgua" o:spid="_x0000_s2049" type="#_x0000_t136" style={quoteattr(style)} '
               f'o:allowincell="f" fillcolor="#{self.t["colores"]["titulo"]}" stroked="f">'
               f'<v:fill opacity="{opacity}"/>'
               f'<v:textpath style={quoteattr(font)} fitshape="t" string={quoteattr(self.t["marca_de_agua"])}/>'
               '</v:shape></w:pict></w:r>')
        paragraph._p.append(parse_xml(xml))

    def header_footer(self) -> None:
        sec = self.docx.sections[0]
        first = sec.header.paragraphs[0]
        if self.t.get("marca_de_agua"):
            self.watermark(first)
        first.paragraph_format.space_after = Pt(0)
        widths = (3.0, self.text_width - 3.0 - 4.39, 4.39)
        t = sec.header.add_table(1, 3, Cm(self.text_width))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        self.borders(t, self.t["colores"]["borde_encabezado"], 8)
        cells = t.rows[0].cells
        for cell, width in zip(cells, widths):
            cell.width = Cm(width)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            cell.paragraphs[0].paragraph_format.space_after = Pt(0)
        cells[0].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        self.picture(cells[0].paragraphs[0].add_run(), self.t["logo_empresa"], 1.15)
        self.run(cells[1].paragraphs[0], self.d["titulo"], 8)
        self.run(cells[2].paragraphs[0], f"Versión: {self.d['version']}", 8)
        dp = cells[2].add_paragraph()
        dp.paragraph_format.space_after = Pt(0)
        self.run(dp, "Fecha: ", 8, bold=True)
        self.run(dp, ddmmyyyy(self.d["fecha"]), 8)
        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        label = self.run(fp, "Página ", 10, color="titulo")
        spacing = OxmlElement("w:spacing")
        spacing.set(qn("w:val"), "40")
        label._r.get_or_add_rPr().append(spacing)
        self.field(fp, "PAGE", "1", 10, "numero_pagina")
        self.run(fp, " | ", 10, color="numero_pagina")
        self.field(fp, "NUMPAGES", "1", 10, "numero_pagina")

    # portada, versiones e índice
    def authors(self, sep: str) -> str:
        names = list(self.d["autores"])
        if sep == " y " and len(names) > 1:
            return ", ".join(names[:-1]) + " y " + names[-1]
        return sep.join(names)

    def cover(self) -> None:
        par = self.docx.add_paragraph()
        self.run(par, self.t["linea_de_servicio"], self.size("linea_servicio"))
        par.paragraph_format.space_before = par.paragraph_format.space_after = Pt(18)
        pbdr, bottom = OxmlElement("w:pBdr"), OxmlElement("w:bottom")
        for k, v in (("val", "single"), ("sz", "12"), ("space", "6"), ("color", "000000")):
            bottom.set(qn(f"w:{k}"), v)
        pbdr.append(bottom)
        par._p.get_or_add_pPr().append(pbdr)
        par = self.docx.add_paragraph()
        self.run(par, self.d["titulo"], self.size("titulo_portada"), bold=True, color="titulo")
        par.paragraph_format.line_spacing = 1.0
        par.paragraph_format.space_after = Pt(30)
        if self.d.get("descripcion"):
            self.run(self.docx.add_paragraph(), self.d["descripcion"], 12)
        rows = []
        if self.d.get("generado_para"):
            rows.append(("Generado para:", self.d["generado_para"], 14, True))
        rows += [(r["etiqueta"], r["valor"], 12, bool(r.get("destacado"))) for r in self.d.get("portada_extra") or []]
        rows += [("Elaborado por:", self.authors(" y "), 12, False),
                 ("Revisión del documento:", self.d["version"], 12, False),
                 ("Fecha del documento:", ddmmyyyy(self.d["fecha"]), 12, False)]
        t = self.docx.add_table(rows=0, cols=2)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        self.borders(t, None, 0)
        for label, value, size, bold in rows:
            cells = t.add_row().cells
            for cell, width in zip(cells, (5.8, 9.0)):
                cell.width = Cm(width)
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                cell.paragraphs[0].paragraph_format.space_before = Pt(6)
                cell.paragraphs[0].paragraph_format.space_after = Pt(6)
            self.shade(cells[0], self.t["colores"]["etiqueta_portada"])
            self.run(cells[0].paragraphs[0], label, size)
            self.run(cells[1].paragraphs[0], value, size, bold=bold)
        if self.d.get("clasificacion"):
            par = self.docx.add_paragraph()
            self.run(par, f"Clasificación: {self.d['clasificacion']}", 10, italic=True)
            par.paragraph_format.space_before = Pt(10)
        self.docx.add_paragraph()
        logos = self.docx.add_table(rows=1, cols=2)
        self.borders(logos, None, 0)
        left, right = logos.rows[0].cells
        self.picture(left.paragraphs[0].add_run(), self.t["logo_empresa"], 3.0)
        if self.t.get("logo_producto") and self.d.get("logo_producto", True):
            right.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
            right.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            self.picture(right.paragraphs[0].add_run(), self.t["logo_producto"], 1.1)
        self.page_break()

    def versions(self) -> None:
        self.heading("CONTROL DE VERSIONES")
        default = "; ".join(self.d["autores"])
        rows = [[f"Elaboró: {ddmmyyyy(v['fecha'])}", v.get("autor") or default,
                 f"Versión {v['version']}: {v['cambios']}"] for v in self.d["versiones"]]
        rows += [["Revisó:", self.d.get("reviso", ""), ""], ["Aprobó:", self.d.get("aprobo", ""), ""]]
        self.table(VERSION_HEADER, rows, [5.0, 6.0, self.text_width - 11.0], size=10, bold_first=True, source=None)
        self.page_break()

    def contents(self) -> None:
        par = self.docx.add_paragraph()
        self.run(par, "Contenido", 18, bold=True, color="titulo_oscuro")
        self.field(self.docx.add_paragraph(), 'TOC \\o "1-3" \\h \\z \\u', "Actualizar el índice (F9).")

    # tablas, figuras y listas
    def caption(self, kind: str, number: int, title: str) -> None:
        par = self.docx.add_paragraph(style="Caption")
        self.run(par, f"{kind} ", bold=True)
        self.field(par, f"SEQ {kind} \\* ARABIC", str(number))
        self.run(par, ". ", bold=True)
        self.rich(par, title)
        par.paragraph_format.space_before, par.paragraph_format.space_after = Pt(4), Pt(2)
        par.paragraph_format.keep_with_next = kind == "Tabla"

    def source_note(self, text: str) -> None:
        par = self.docx.add_paragraph()
        self.rich(par, "Fuente: " + text, 8.5)
        for r in par.runs:
            r.italic = True
        par.paragraph_format.space_after = Pt(10)

    def table(self, header, rows, widths=None, size=None, title=None, source="elaboración propia.",
              bold_rows=(), bold_first=False) -> None:
        size = size or (self.size("tabla_ancha") if len(header) > 3 else self.size("tabla"))
        if title:
            self.table_n += 1
            self.caption("Tabla", self.table_n, title)
        t = self.docx.add_table(rows=1, cols=len(header))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        self.borders(t, self.t["colores"]["borde_tabla"], 6)
        for j, text in enumerate(header):
            cell = t.rows[0].cells[j]
            self.run(cell.paragraphs[0], str(text), size, bold=True)
            cell.paragraphs[0].paragraph_format.space_after = Pt(0)
            self.shade(cell, self.t["colores"]["cabecera_tabla"])
        highlighted = set(bold_rows or ())
        for r, row in enumerate(rows):
            cells = t.add_row().cells
            for j, text in enumerate(row):
                par = cells[j].paragraphs[0]
                self.rich(par, "" if text is None else str(text), size)
                par.paragraph_format.space_after = Pt(0)
                if r in highlighted or (bold_first and j == 0):
                    for run in par.runs:
                        run.bold = True
                if r in highlighted:
                    self.shade(cells[j], self.t["colores"]["fila_destacada"])
        if widths:
            fixed = sum(w for w in widths if w)
            free = [w for w in widths if not w]
            rest = (self.text_width - fixed) / len(free) if free else 0
            widths = [w or rest for w in widths]
        else:
            widths = [self.text_width / len(header)] * len(header)
        for row in t.rows:
            row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))   # ninguna fila se parte entre páginas
            for j, width in enumerate(widths):
                row.cells[j].width = Cm(width)
        repeat = OxmlElement("w:tblHeader")
        repeat.set(qn("w:val"), "true")
        t.rows[0]._tr.get_or_add_trPr().append(repeat)
        if len(rows) <= SHORT_TABLE_ROWS:
            for row in t.rows[:-1]:
                for cell in row.cells:
                    for par in cell.paragraphs:
                        par.paragraph_format.keep_with_next = True
        if source:
            self.source_note(source)
        else:
            self.docx.add_paragraph().paragraph_format.space_after = Pt(4)

    def image(self, block: dict) -> None:
        path = (self.base / block["archivo"]).resolve()
        if not path.is_file():
            raise SystemExit(f"No existe la imagen {path}")
        self.figure_n += 1
        width = min(float(block.get("ancho_cm") or self.text_width), self.text_width)
        shape = self.docx.add_picture(str(path), width=Cm(width))
        shape._inline.docPr.set("name", f"Figura {self.figure_n}")
        self.docx.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        self.docx.paragraphs[-1].paragraph_format.keep_with_next = True
        self.caption("Figura", self.figure_n, block.get("titulo", ""))
        self.source_note(block.get("fuente") or "elaboración propia.")

    def new_numbering(self) -> str:
        """Una lista numerada nueva que vuelve a empezar en 1 (si no, Word sigue la numeración anterior)."""
        style = self.docx.styles["List Number"]
        num_id = style.element.pPr.numPr.numId.val
        numbering = self.docx.part.numbering_part.element
        abstract = next(n for n in numbering.findall(qn("w:num")) if n.get(qn("w:numId")) == str(num_id))
        abstract_id = abstract.find(qn("w:abstractNumId")).get(qn("w:val"))
        new_id = str(max(int(n.get(qn("w:numId"))) for n in numbering.findall(qn("w:num"))) + 1)
        num = parse_xml(
            f'<w:num xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" w:numId="{new_id}">'
            f'<w:abstractNumId w:val="{abstract_id}"/><w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/>'
            '</w:lvlOverride></w:num>')
        numbering.append(num)
        return new_id

    def items(self, items, numbered=False) -> None:
        num_id = self.new_numbering() if numbered else None
        for item in items:
            text, subs = (item, []) if isinstance(item, str) else (item.get("texto", ""), item.get("items") or [])
            par = self.p(text, style="List Number" if numbered else "List Bullet")
            if num_id:
                num_pr = par._p.get_or_add_pPr().get_or_add_numPr()
                num_pr.get_or_add_ilvl().val = 0
                num_pr.get_or_add_numId().val = int(num_id)
            for sub in subs:
                self.p(sub, style="List Bullet 2")

    # cuerpo
    def blocks(self, blocks, numbered: bool) -> None:
        for b in blocks:
            kind = b["tipo"]
            if kind == "parrafo":
                self.p(b["texto"])
            elif kind in ("lista", "numerada"):
                self.items(b["items"], numbered=kind == "numerada")
            elif kind == "subtitulo":
                self.h2, self.h3 = self.h2 + 1, 0
                prefix = f"{self.h1}.{self.h2}. " if numbered and self.h1 else ""
                self.heading(prefix + b["texto"], level=2)
            elif kind == "subtitulo3":
                self.h3 += 1
                prefix = f"{self.h1}.{self.h2}.{self.h3}. " if numbered and self.h1 and self.h2 else ""
                self.heading(prefix + b["texto"], level=3)
            elif kind == "tabla":
                self.table(b["cabecera"], b.get("filas") or [], b.get("anchos_cm"), b.get("tamano"),
                           b.get("titulo"), b.get("fuente", "elaboración propia."), b.get("destacadas") or ())
            elif kind == "imagen":
                self.image(b)
            elif kind == "codigo":
                for line in b["texto"].splitlines() or [""]:
                    par = self.docx.add_paragraph()
                    self.run(par, line, self.size("normal") - 1.5, font=self.t["fuente_codigo"])
                    par.paragraph_format.space_after = Pt(0)
                    par.paragraph_format.left_indent = Cm(0.6)
                self.docx.add_paragraph().paragraph_format.space_after = Pt(4)
            elif kind == "nota":
                t = self.docx.add_table(rows=1, cols=1)
                self.borders(t, self.t["colores"]["borde_tabla"], 6)
                cell = t.rows[0].cells[0]
                self.shade(cell, self.t["colores"]["fila_destacada"])
                self.rich(cell.paragraphs[0], b["texto"])
                self.docx.add_paragraph().paragraph_format.space_after = Pt(4)
            elif kind == "salto_de_pagina":
                self.page_break()

    def body(self) -> None:
        first = True
        for s in self.d["secciones"]:
            numbered = s.get("numerar", True)
            if numbered:
                self.h1, self.h2 = self.h1 + 1, 0
            title = f"{self.h1}. {s['titulo']}" if numbered else s["titulo"]
            self.heading(title, page_break=first or bool(s.get("pagina_nueva")))
            first = False
            self.blocks(s.get("bloques") or [], numbered)
        for i, a in enumerate(self.d.get("anexos") or []):
            self.h1, self.h2 = 0, 0
            self.heading(f"Anexo {chr(65 + i)}. {a['titulo']}", page_break=True)
            self.blocks(a.get("bloques") or [], False)

    def properties(self) -> None:
        props = self.docx.core_properties
        props.title = self.d["titulo"]
        props.author = props.last_modified_by = "; ".join(self.d["autores"])
        props.subject = self.d.get("generado_para", "")
        props.comments = props.keywords = props.category = ""
        props.revision = 1
        now = datetime.now(timezone.utc).replace(microsecond=0, tzinfo=None)
        props.created = props.modified = now

    def build(self, target: Path) -> Path:
        self.header_footer()
        self.cover()
        self.versions()
        self.contents()
        self.body()
        self.properties()
        target.parent.mkdir(parents=True, exist_ok=True)
        self.docx.save(str(target))
        return target


def slug(text: str) -> str:
    text = re.sub(r'[<>:"/\\|?*]+', "", text).strip()
    return re.sub(r"\s+", " ", text)[:120]


def main() -> int:
    ap = argparse.ArgumentParser(description="Genera un .docx con la plantilla corporativa de Assertiva desde un JSON "
                                             "de contenido (ver resources/esquema-contenido.md).")
    ap.add_argument("contenido", type=Path, help="JSON con el contenido del documento")
    ap.add_argument("-o", "--salida", type=Path, help="ruta del .docx (por defecto, junto al JSON)")
    ap.add_argument("--plantilla", type=Path, default=RESOURCES / "plantilla.json",
                    help="plantilla de formato (por defecto resources/plantilla.json)")
    ap.add_argument("--validar", action="store_true", help="solo valida el JSON")
    args = ap.parse_args()

    try:
        doc = json.loads(args.contenido.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"No se pudo leer {args.contenido}: {exc}", file=sys.stderr)
        return 1
    errors = validate(doc)
    if errors:
        print("El contenido tiene errores:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    if args.validar:
        print("Contenido válido.")
        return 0
    template = json.loads(args.plantilla.read_text(encoding="utf-8"))
    target = args.salida or args.contenido.parent / f"{slug(doc['titulo'])} v{doc['version']}.docx"
    try:
        out = AssertivaWriter(doc, template, args.contenido.resolve().parent).build(target.resolve())
    except PermissionError:
        print(f"No se pudo escribir {target}: ¿está abierto en Word? Cerrarlo y repetir.", file=sys.stderr)
        return 1
    print(f"Documento generado: {out}")
    print("Siguiente paso: exportar a PDF con scripts/exportar_pdf.ps1 (actualiza el índice y los números de página).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
