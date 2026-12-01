# Esquema del JSON de contenido

Archivo UTF-8. La skill lo genera con `scripts/armar_minuta.py`; no hace falta escribirlo a mano.

## Campos generales

| Campo | Obligatorio | Qué es |
|---|---|---|
| `titulo` | sí | Título del documento: portada, encabezado de cada página y propiedades. Ej.: «Minuta de reunión — Seguimiento semanal». |
| `version` | sí | Versión vigente, texto: `"1.1"`. |
| `fecha` | sí | Fecha de la versión vigente, `AAAA-MM-DD`. Se muestra como dd/mm/aaaa. |
| `autores` | sí | Lista de nombres completos: `["Nombre Apellido"]`. |
| `versiones` | sí | Lista de versiones, de la más vieja a la más nueva: `{"fecha": "AAAA-MM-DD", "version": "1.0", "cambios": "…", "autor": "opcional; por defecto, los autores"}`. |
| `secciones` | sí | Lista de secciones del cuerpo (ver abajo). |
| `descripcion` | no | Línea bajo el título de la portada (qué es el documento). |
| `generado_para` | no | Cliente; primera fila de la portada, destacada. |
| `portada_extra` | no | Filas extra de la portada después de «Generado para»: `[{"etiqueta": "Proyecto:", "valor": "…"}]`. |
| `reviso`, `aprobo` | no | Nombres para las filas Revisó y Aprobó del control de versiones. |
| `clasificacion` | no | Texto en la portada: «Clasificación: …». |
| `logo_producto` | no | `false` quita el logo de SailPoint de la portada (documentos que no son de SailPoint). |
| `anexos` | no | Lista de secciones que salen como «Anexo A. …», «Anexo B. …», cada una en página nueva. |

Las filas «Elaborado por», «Revisión del documento» y «Fecha del documento» de la portada salen solas.

## Sección

```json
{"titulo": "Alcance", "bloques": [ ... ], "numerar": true, "pagina_nueva": false}
```

- `numerar` (por defecto `true`): la sección sale «3. Alcance» y sus subtítulos «3.1.», «3.2.». Con `false`, sin número.
- `pagina_nueva`: fuerza un salto de página antes de la sección (la primera siempre empieza en página nueva).

## Bloques

| `tipo` | Campos | Resultado |
|---|---|---|
| `parrafo` | `texto` | Párrafo justificado. |
| `lista` | `items` | Viñetas. Un ítem es un texto o `{"texto": "…", "items": ["sub 1", "sub 2"]}` para un segundo nivel. |
| `numerada` | `items` | Lista 1., 2., 3. (cada lista empieza en 1). Mismo formato de ítems. |
| `subtitulo` | `texto` | Título de nivel 2, numerado «n.m.». |
| `subtitulo3` | `texto` | Título de nivel 3, numerado «n.m.k.». |
| `tabla` | `cabecera`, `filas`, `titulo`, `anchos_cm`, `fuente`, `destacadas`, `tamano` | Tabla con cabecera celeste repetida en cada página. `titulo` agrega «Tabla N. …» arriba; `fuente` (por defecto «elaboración propia.») va abajo; `anchos_cm` lista un ancho por columna y `null` reparte el resto (el ancho útil es 16,99 cm); `destacadas` son índices de filas sombreadas; `tamano` en pt (por defecto 9, u 8,5 con más de 3 columnas). |
| `imagen` | `archivo`, `titulo`, `ancho_cm`, `fuente` | Imagen centrada (ruta relativa al JSON) con «Figura N. …». |
| `codigo` | `texto` | Bloque en Consolas, una línea por renglón. |
| `nota` | `texto` | Recuadro sombreado para una aclaración. |
| `salto_de_pagina` | — | Salto de página. |

## Formato dentro del texto

- `**negrita**`, `*cursiva*` y `` `código` `` (Consolas).
- Un asterisco suelto (por ejemplo `password*`) conviene escribirlo como código: `` `password*` ``.
- Las comillas dobles dentro del JSON van escapadas: `\"`.
