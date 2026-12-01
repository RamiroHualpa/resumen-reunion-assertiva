---
name: resumen-reunion-assertiva
description: Convierte la grabación completa de una reunión (Teams, Zoom, Meet; .mp4, .m4a, .mp3, .wav, o la transcripción .vtt/.docx de Teams) en una síntesis de todo lo conversado —resumen, temas, decisiones, tareas con responsable y fecha, pendientes, riesgos y próximos pasos, cada punto con el minuto de la grabación— y la entrega como minuta en Word y PDF con el formato corporativo de Assertiva, más un texto corto para pegar en un correo o chat. Se adapta al usuario que la usa con un perfil propio (autor, firma, audiencia cliente o interna, nivel de detalle, secciones, glosario de términos y ajustes por cliente). Usala siempre que se pida resumir, sintetizar o hacer la minuta de una reunión grabada, sacar las decisiones, acuerdos o tareas de una grabación o transcripción, o pasar lo que se habló en una reunión al formato Assertiva, aunque no se nombre la skill.
---

# Síntesis de una reunión grabada en formato Assertiva

Entrada: una o varias grabaciones de la misma reunión (o su transcripción de Teams). Salida, en una carpeta de trabajo:

1. **Minuta** `.docx` y `.pdf` con la plantilla Assertiva (portada, control de versiones, índice, Noto Sans, marca de agua).
2. **Texto para pegar** (`texto_para_pegar.txt`) con lo esencial, para mandar por correo o chat.
3. Los intermedios: transcripción con marcas de tiempo y `sintesis.json` (la fuente de verdad del documento).

Todo corre en la PC: la grabación no se sube a ningún servicio. Los scripts se usan como cajas negras (`--help`).

## Reglas que no se negocian

- **Solo lo que se dijo.** Cada decisión, tarea, pendiente o riesgo sale de la transcripción y lleva el **minuto**
  donde se dijo (`0:14:32`, o `P2 0:14:32` si hay varias grabaciones). No se inventan responsables, fechas ni acuerdos:
  si no quedó claro, va `"a_confirmar": true` o se pregunta al usuario. Nada de «se acordó» si fue solo una propuesta.
- **Decisión ≠ tarea ≠ pendiente ≠ riesgo.** Decisión: algo que quedó resuelto. Tarea: alguien se comprometió a hacer
  algo (responsable y, si se dijo, fecha). Pendiente: pregunta o tema que quedó abierto. Riesgo: alerta, bloqueo o
  dependencia que se mencionó.
- **Audiencia.** Con audiencia `cliente`, la minuta no lleva notas internas, ni ítems marcados `"interno": true`, ni
  comentarios sobre personas, precios, márgenes o problemas internos de Assertiva. Tercera persona impersonal. No se
  mencionan herramientas internas (ni esta skill, ni Whisper, ni alias o servidores).
- **Datos personales.** No se copian correos, teléfonos, RUT/DNI, contraseñas ni códigos que aparezcan en la
  conversación. Nombres de participantes, sí.
- **Términos técnicos exactos.** Whisper cambia nombres de productos y siglas: se corrigen con el glosario del perfil y
  se pregunta al usuario por los dudosos antes de escribir la síntesis.

## Paso 0 — Perfil del usuario (la primera vez)

```bash
python scripts/perfil.py ruta
```

Si no existe, preguntar al usuario (en Claude Code, con AskUserQuestion, de a 2-4 preguntas) y crearlo:

- nombre completo y cargo (autor de la minuta y firma del texto para pegar);
- audiencia habitual: `cliente` (para enviar) o `interna` (con notas internas y «Tareas de <nombre>»);
- nivel de detalle: `ejecutivo` (resumen, decisiones, tareas, pendientes, próximos pasos), `estandar` o `detallado`
  (todo, con citas textuales y anexo con la línea de tiempo);
- si van los minutos de la grabación en el documento; quién revisa y aprueba; carpeta de salida;
- términos propios de sus proyectos que Whisper suele escribir mal.

```bash
python scripts/perfil.py crear --nombre "Nombre Apellido" --cargo "Consultor IAM" --audiencia cliente --nivel estandar
python scripts/perfil.py set documento.incluir_minutos=true documento.reviso="Nombre" salida.carpeta="C:/Minutas"
python scripts/perfil.py glosario "ServiceNow" --variantes "service now,servis nao"
python scripts/perfil.py cliente "Cliente X" --generado-para "Cliente X S.A." --proyecto "Gobierno de identidades"
```

Los ajustes por cliente (`clientes.<nombre>`) pisan los del documento cuando la síntesis tiene ese `cliente`: glosario
propio, `generado_para`, proyecto, revisor, logo de SailPoint (`--sin-logo-producto` para proyectos que no son de
SailPoint). Todas las claves están en `resources/perfil-ejemplo.json`. Si el usuario pide cambiar algo de cómo sale
la minuta («siempre en detallado», «firmá como…», «agregá este término»), se guarda en el perfil con `perfil.py set`
o `perfil.py glosario`, no solo para esta vez.

## Paso 1 — Carpeta de trabajo y transcripción

Crear una carpeta por reunión (`<salida.carpeta>/AAAA-MM-DD <tema>/`); no trabajar en Descargas ni `%TEMP%` (Word abre
esos archivos en vista protegida). Preguntar cliente, proyecto y fecha si no se deducen del nombre del archivo.

- **Si hay transcripción de Teams** (.vtt o .docx), usarla: trae quién habla.
  `python scripts/importar_transcripcion.py transcript.vtt -o <carpeta> --cliente "Cliente X"`
- **Si solo hay grabación**, transcribir en segundo plano (tarda ~0,5 × la duración en CPU con `large-v3-turbo`; la
  primera vez descarga el modelo, ~1,5 GB):
  `python scripts/transcribir.py parte1.mp4 [parte2.mp4] -o <carpeta> --cliente "Cliente X" --prompt "tema y nombres propios"`
  Whisper no separa hablantes: deducirlos por el contexto («Gracias, Ana») y, si no se puede, no atribuir.
- Varias grabaciones de la misma reunión se pasan juntas, en orden: quedan como P1, P2…

## Paso 2 — Leer TODO y corregir términos

```bash
python scripts/compactar.py <carpeta> -o <carpeta>/compacta.txt --bloque 30 --tramo-min 20
```

- Leer la transcripción completa (bloques de 30 s). Si es larga (más de ~60 min), leer por tramos; en Claude Code se
  puede repartir cada tramo a un subagente que devuelva sus decisiones, tareas, pendientes y riesgos con minuto, y
  consolidarlos después. La lectura final y la numeración son del agente principal.
- Anotar los términos dudosos (siglas, productos, nombres propios) y preguntarlos al usuario **en tandas de hasta 4**.
  Lo confirmado se agrega al glosario (`perfil.py glosario ... --cliente ...`) para que la próxima vez salga bien.

## Paso 3 — Escribir `sintesis.json`

Formato en `resources/esquema-sintesis.md`; ejemplo completo en `examples/sintesis-ejemplo.json`. Claves:
`titulo`, `cliente`, `proyecto`, `fecha_reunion`, `duracion`, `participantes`, `objetivo`, `resumen` (2-4 párrafos:
para qué fue la reunión, qué se resolvió, qué queda abierto), `temas`, `decisiones` (D-01…), `tareas` (T-01…),
`pendientes` (P-01…), `riesgos` (R-01…), `proximos_pasos`, `proxima_reunion`, `notas_internas`, `linea_de_tiempo`.

- Una entrada por cosa distinta; la descripción se entiende sin haber estado en la reunión.
- Fechas de compromiso en `AAAA-MM-DD` solo si se dijeron; «el viernes» se convierte con la fecha de la reunión y se
  marca `a_confirmar` si hay duda.
- `cita`: frase textual breve (opcional) que respalda el ítem; sale en el documento con nivel `detallado` o
  `incluir_citas`.
- Lo que solo sirve al equipo (tensiones, estimaciones internas, «ojo con…») va en `notas_internas` o con
  `"interno": true`.

## Paso 4 — Armar, generar y exportar

```bash
python scripts/armar_minuta.py <carpeta>/sintesis.json            # --audiencia / --nivel pisan el perfil
python scripts/generar_documento.py <carpeta>/contenido.json -o "<carpeta>/<nombre sugerido>.docx"
powershell -ExecutionPolicy Bypass -File scripts/exportar_pdf.ps1 -Docx "<ruta absoluta del .docx>"
python scripts/revisar_pdf.py "<carpeta>/<nombre>.pdf"
```

- `armar_minuta.py` avisa lo que falta (ítems sin minuto, tareas sin responsable, id repetidos): corregir la síntesis
  y repetir. Imprime el nombre de archivo sugerido (plantilla `salida.nombre_archivo` del perfil) y las tareas del
  usuario.
- `exportar_pdf.ps1` necesita Microsoft Word en Windows (actualiza el índice e incrusta Noto Sans). Sin Word, el
  entregable es el `.docx` (actualizar el índice con F9) o exportar con LibreOffice:
  `soffice --headless --convert-to pdf <docx>`.
- Revisar las hojas PNG de `revisar_pdf.py`: portada en una página, índice con números, tablas sin filas sueltas,
  encabezado con título, versión y fecha.
- Si piden las dos versiones (cliente e interna), correr `armar_minuta.py` dos veces con `--audiencia` y `-o` distintos.

## Opcional — Capturas de lo que se mostró

Si una decisión se tomó sobre algo que se compartió en pantalla y el usuario quiere ilustrarla:
`python scripts/capturar.py grabacion.mp4 -o <carpeta>/capturas 0:21:05 0:43:10 --recorte 0:68:1674:944 --hoja`
(el recorte quita el panel de participantes de Teams en 1920×1080). Mirar la hoja antes de elegir; descartar las que
muestren datos personales, notificaciones o la pantalla cargando. Se agregan a la síntesis en `temas[].imagenes`
(`archivo` relativo a `sintesis.json`, `titulo`).

## Versiones nuevas

Si el cliente o el equipo corrige la minuta: editar `sintesis.json`, agregar una entrada en `versiones`
(`{"fecha", "version": "1.1", "cambios"}`, de la más vieja a la más nueva) y regenerar. El documento anterior no se pisa:
el nombre lleva la versión.

## Entrega

En el mensaje final: rutas del Word, el PDF y el texto para pegar; cuántas decisiones, tareas, pendientes y riesgos
salieron; las tareas del usuario del perfil; y lo que quedó «a confirmar» o sin responsable.

## Requisitos (una sola vez)

- Python 3.10+ con `python -m pip install faster-whisper python-docx pymupdf pillow` (faster-whisper trae PyAV:
  no hace falta ffmpeg).
- Fuentes Noto Sans instaladas (`resources/fuentes/`, doble clic → Instalar) y Microsoft Word para el PDF.
- En equipos con antivirus que bloquea scripts fuera de ciertas carpetas, copiar la skill completa a una carpeta
  permitida y correr los scripts desde ahí (los scripts buscan `resources/` relativo a sí mismos).

## Archivos

- `scripts/perfil.py` — perfil del usuario (crear, mostrar, set, glosario, cliente).
- `scripts/transcribir.py` — transcripción local con faster-whisper y glosario.
- `scripts/importar_transcripcion.py` — Teams .vtt/.docx o .txt con marcas → mismo formato, con hablantes.
- `scripts/compactar.py` — transcripción en bloques y tramos para leerla completa.
- `scripts/armar_minuta.py` — `sintesis.json` + perfil → `contenido.json` y texto para pegar.
- `scripts/generar_documento.py`, `scripts/exportar_pdf.ps1`, `scripts/revisar_pdf.py` — plantilla Assertiva (docx,
  PDF y revisión visual). Formato del contenido: `resources/esquema-contenido.md`.
- `scripts/capturar.py` — fotogramas de la grabación (opcional).
- `resources/esquema-sintesis.md`, `resources/perfil-ejemplo.json`, `examples/sintesis-ejemplo.json`.
