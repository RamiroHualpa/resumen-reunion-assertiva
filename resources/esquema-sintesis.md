# Esquema de `sintesis.json`

Archivo UTF-8 que escribe el agente después de leer toda la transcripción. Es la fuente de verdad: el documento y el
texto para pegar salen de acá con `scripts/armar_minuta.py`. Ejemplo completo: `examples/sintesis-ejemplo.json`.

Dentro de los textos vale `**negrita**`, `*cursiva*` y `` `código` ``.

## Datos de la reunión

| Campo | Obligatorio | Qué es |
|---|---|---|
| `titulo` | sí | Tema de la reunión. El documento lo antepone con `documento.prefijo_titulo` del perfil («Minuta de reunión — …»). |
| `fecha_reunion` | sí | `AAAA-MM-DD`. |
| `cliente` | no | Cliente. Activa los ajustes de `clientes.<nombre>` del perfil y es el «Generado para» de la portada. |
| `proyecto` | no | Proyecto (fila de la portada y de los datos de la reunión). |
| `hora`, `duracion`, `modalidad` | no | Texto libre: «10:00 a 11:05», «1:05:12», «Teams». |
| `objetivo` | no | Para qué se convocó la reunión. |
| `descripcion` | no | Línea bajo el título en la portada (por defecto, una genérica). |
| `grabaciones` | no | `[{"id": "P1", "nombre": "archivo.mp4", "duracion": "0:48:10"}]` si hubo varias partes. |
| `participantes` | no | `[{"nombre", "organizacion", "rol", "interno": false}]`. |
| `autores_extra` | no | Coautores, además del nombre del perfil. |
| `version`, `versiones` | no | Por defecto 1.0 con la fecha de hoy. Para una versión nueva: lista `{"fecha", "version", "cambios"}`, de la más vieja a la más nueva. |

## Contenido

| Campo | Forma | Notas |
|---|---|---|
| `resumen` | lista de párrafos (o un texto) | 2-4 párrafos. El primero va también en el texto para pegar. |
| `temas` | `[{"titulo", "resumen", "puntos": [...], "minuto", "imagenes": [{"archivo", "titulo", "minuto"}], "interno"}]` | Con nivel distinto de `detallado`, se muestran hasta 6 puntos por tema. No sale con nivel `ejecutivo`. |
| `decisiones` | `[{"id": "D-01", "descripcion", "quien", "minuto", "cita", "a_confirmar", "interno"}]` | `quien`: quién la tomó o la confirmó. |
| `tareas` | `[{"id": "T-01", "descripcion", "responsable", "fecha", "minuto", "cita", "a_confirmar", "interno"}]` | `fecha` en `AAAA-MM-DD`, solo si se dijo. Sin responsable sale «Sin asignar». |
| `pendientes` | `[{"id": "P-01", "descripcion", "a_cargo", "minuto", "cita", "a_confirmar", "interno"}]` | Preguntas o temas abiertos. |
| `riesgos` | `[{"id": "R-01", "descripcion", "impacto", "minuto", "cita", "a_confirmar", "interno"}]` | Alertas, bloqueos y dependencias que se mencionaron. |
| `proximos_pasos` | lista de textos (o `{"texto", "interno"}`) | |
| `proxima_reunion` | texto | «08/12/2026, 10:00, mismo enlace». |
| `notas_internas` | lista de textos | Solo con audiencia `interna`. |
| `linea_de_tiempo` | `[{"minuto", "evento"}]` | Solo con nivel `detallado` (anexo). |

- `minuto`: `H:MM:SS` de la grabación; con varias partes, `P2 0:14:32`.
- `a_confirmar: true` agrega «(a confirmar)» al texto.
- `interno: true` oculta el ítem en la versión para el cliente.
- Los `id` no se repiten entre listas y se mantienen entre versiones (una tarea cerrada no se renumera).

## Qué aplica el perfil

| Perfil | Efecto |
|---|---|
| `nombre` | Autor (portada, control de versiones, propiedades) y «Tareas de <nombre>» en la versión interna. |
| `documento.audiencia` | `cliente`: sin notas internas ni ítems `interno`; `interna`: todo, clasificación «Uso interno». |
| `documento.nivel_detalle` | `ejecutivo`, `estandar` o `detallado` (citas y anexo con la línea de tiempo). |
| `documento.secciones` | Qué secciones salen (resumen, participantes, temas, decisiones, tareas, pendientes, riesgos, proximos_pasos). |
| `documento.incluir_minutos` / `incluir_citas` | Columna «Minuto» y citas textuales. |
| `documento.reviso` / `aprobo` / `clasificacion` / `logo_producto` / `prefijo_titulo` | Portada y control de versiones. |
| `texto_para_pegar.*` | Si se genera, saludo y firma. |
| `salida.nombre_archivo` | Plantilla del nombre: `{fecha}`, `{cliente}`, `{titulo}`, `{version}`, `{audiencia}`. |
| `clientes.<nombre>.*` | Pisa lo anterior para ese cliente (más `generado_para`, `proyecto` y su `glosario`). |
