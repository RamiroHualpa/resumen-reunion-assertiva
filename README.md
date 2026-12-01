# resumen-reunion-assertiva

Skill para agentes de IA (Claude Code, Google Antigravity y otros que lean `SKILL.md`) que convierte la **grabación
completa de una reunión** en una **síntesis de todo lo conversado** —resumen, temas, decisiones, tareas con
responsable y fecha, pendientes, riesgos y próximos pasos, cada punto con el minuto de la grabación— y la entrega
como **minuta en Word y PDF con el formato corporativo de Assertiva**, más un texto corto para pegar en un correo o
chat.

- **Entrada:** `.mp4`, `.m4a`, `.mp3`, `.wav`, `.webm` (una o varias partes) o la transcripción de Teams (`.vtt`/`.docx`).
- **Transcripción local** con [faster-whisper](https://github.com/SYSTRAN/faster-whisper): la grabación no sale de la PC.
- **Personalizable por usuario:** cada persona tiene su perfil (autor, firma, audiencia cliente o interna, nivel de
  detalle, secciones, minutos y citas, glosario de términos técnicos y ajustes por cliente).
- **Dos versiones del mismo resumen:** para el cliente (sin notas ni riesgos internos) e interna (con notas internas,
  «Tareas de <usuario>» y, en nivel detallado, citas textuales y la línea de tiempo).

## Instalación

Requisitos: Python 3.10+, Microsoft Word en Windows (para el PDF) y las fuentes Noto Sans de `resources/fuentes/`
instaladas (doble clic → Instalar).

```powershell
python -m pip install faster-whisper python-docx pymupdf pillow
```

**Claude Code** (skill personal):

```powershell
git clone https://github.com/RamiroHualpa/resumen-reunion-assertiva "$HOME\.claude\skills\resumen-reunion-assertiva"
```

**Google Antigravity:** clonar en `<workspace>\.agents\skills\resumen-reunion-assertiva` o en la carpeta global de
skills.

La primera transcripción descarga el modelo `large-v3-turbo` (~1,5 GB). En CPU tarda alrededor de la mitad de la
duración de la grabación; para probar rápido, `--modelo small`.

## Uso

Pedirle al agente, por ejemplo: «Hacé la minuta de esta reunión: C:\Grabaciones\seguimiento.mp4, cliente X» o
«Sacá las decisiones y tareas de esta grabación». La primera vez pregunta los datos del perfil.

El perfil se guarda **fuera de la skill**, así una actualización no lo pisa:
`~/.resumen-reunion-assertiva/perfil.json` (o la ruta de la variable `RESUMEN_REUNION_PERFIL`).

```powershell
python scripts/perfil.py crear --nombre "Nombre Apellido" --cargo "Consultor IAM" --audiencia cliente --nivel estandar
python scripts/perfil.py set documento.nivel_detalle=detallado texto_para_pegar.firma="Nombre — Assertiva"
python scripts/perfil.py glosario "ServiceNow" --variantes "service now,servis nao" --cliente "Cliente X"
python scripts/perfil.py cliente "Cliente X" --generado-para "Cliente X S.A." --sin-logo-producto
```

Flujo completo (lo hace el agente siguiendo `SKILL.md`):

```powershell
python scripts/transcribir.py reunion.mp4 -o trabajo --cliente "Cliente X"          # o importar_transcripcion.py transcript.vtt
python scripts/compactar.py trabajo -o trabajo/compacta.txt --tramo-min 20
#   el agente lee todo, corrige términos con el usuario y escribe trabajo/sintesis.json
python scripts/armar_minuta.py trabajo/sintesis.json                                   # --audiencia interna --nivel detallado
python scripts/generar_documento.py trabajo/contenido.json -o "trabajo/Minuta v1.0.docx"
.\scripts\exportar_pdf.ps1 -Docx "C:\ruta\trabajo\Minuta v1.0.docx"
python scripts/revisar_pdf.py "trabajo/Minuta v1.0.pdf"
```

Ejemplo de síntesis (datos ficticios): `examples/sintesis-ejemplo.json`. Formatos: `resources/esquema-sintesis.md`
y `resources/esquema-contenido.md`. Perfil de ejemplo: `resources/perfil-ejemplo.json`.

## Privacidad

- La transcripción corre en la PC; no se usa ningún servicio externo de voz a texto.
- Las grabaciones, transcripciones y minutas no se suben a este repositorio (`.gitignore`). No subir perfiles con
  datos de clientes.
- La versión para el cliente excluye las notas internas y todo ítem marcado `"interno": true`.

## Licencias

- Código: MIT (ver `LICENSE`).
- Fuentes Noto Sans: SIL Open Font License 1.1 (`resources/fuentes/OFL.txt`).
- Los logos de Assertiva y SailPoint son marcas de sus respectivos dueños y se incluyen solo para generar documentos
  con la plantilla corporativa de Assertiva.
