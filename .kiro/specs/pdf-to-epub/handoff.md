# Traspaso del proyecto pdf2epub

Este es el punto de entrada para cualquier agente que retome el proyecto sin el historial de la conversación. Léelo completo antes de tocar nada.

## 1. Orden de lectura

1. Este archivo: contexto, decisiones, estado y cómo trabajar.
2. `requirements.md`: qué debe hacer la herramienta.
3. `design.md`: cómo hacerlo (contratos, algoritmos y plantillas). Es la referencia obligatoria para implementar.
4. `tasks.md`: tareas, tandas, pruebas e hitos. Las casillas `[x]` marcan lo terminado.

Las reglas que valen para cualquier agente en este espacio de trabajo están además en `.kiro/steering/pdf2epub.md`, que Kiro carga solo.

## 2. Resumen

- `pdf2epub` es una CLI en Python 3.12 que convierte PDFs a EPUB 3.
- Tiene dos modos:
  - **Fijo:** cada página es una imagen JPEG renderizada con MuPDF. Sirve para cómics, arte y maquetación compleja.
  - **Fluido:** el texto se extrae con PyMuPDF Layout. Sirve para libros donde domina el texto.
- El modo se elige solo, con una regla calibrada sobre las muestras (`design.md` §6.1); `--layout` lo fuerza.
- Lectores de destino: Kindle Paperwhite de 13.ª generación y Calibre 4.23.
- Es un proyecto personal del usuario (Servio), que trabaja en Windows con WSL2.
- Con el usuario se habla en español.

## 3. Decisiones del usuario

| Tema | Respuesta del usuario | Consecuencia en el plan |
|---|---|---|
| Tipos de PDF | Solo texto, texto con imágenes y solo imágenes. Muestras reales en `Halo/` | Muestras analizadas en `design.md` §1 y §6.1 |
| PDFs de solo imágenes | Son cómics o arte | Modo fijo, sin OCR |
| Herramientas | Que funcionen en CPU | PyMuPDF y Pillow; nada de PyTorch (la GPU, una GTX 1060, ya no tiene soporte en las versiones recientes) |
| Idiomas | Español e inglés | Detección es/en para los metadatos |
| Lectores | Calibre y Kindle. Kindle: **Paperwhite de última generación**. Calibre: **se queda en la 4.23**, no lo va a actualizar | Perfil por defecto `kindle-pw` (1264×1680). Cada hito se prueba en Calibre 4.23 |
| Entorno | Solo WSL; `uv` permitido; si hace falta `sudo`, lo ejecuta él | Ya no hace falta `sudo` (sin OCR y con Java portátil) |
| Interfaz | Solo CLI | Sin interfaz gráfica |
| Uso | Proyecto personal | La licencia AGPL de PyMuPDF es aceptable |
| EPUB de prueba | "Sí pudo abrir el EPUB" (`pruebas/prueba_fijo_escalation_p1-12.epub`) | Las plantillas de `design.md` §7 son la base |
| Forma de trabajo | Un plan tan claro que lo pueda ejecutar un modelo del nivel de Claude Sonnet, implementado y coordinado por Opus | §6 y §7 de este archivo |
| Envío al Kindle | Send to Kindle desde la web | Máximo 200 MB por archivo: `--max-part-mb 200` por defecto |

**Envío al Kindle (confirmado):** el usuario pasa los libros con **Send to Kindle desde la web**, que admite hasta 200 MB por archivo. Por eso `--max-part-mb 200` es el valor por defecto y los libros fijos más grandes se dividen en partes. Amazon convierte el EPUB en sus servidores: no hace falta generar AZW3 ni pasar por Calibre para el Kindle.

## 4. Decisiones técnicas y alternativas descartadas

| Decisión | Motivo | Descartado |
|---|---|---|
| Sin OCR | Todas las muestras son digitales (InDesign) y ninguna tiene páginas escaneadas | Tesseract, OCRmyPDF |
| Modo fijo: se renderiza la página completa | En 7 cómics los globos son texto real del PDF; extraer la imagen de fondo los perdería | Extraer los JPEG incrustados |
| Metadatos de Kindle iguales a los de KCC y KDP | Para que el Kindle trate el EPUB como cómic a pantalla completa | — |
| CSS con `max-height: 100vh` en las páginas fijas | Calibre 4.23 trata el EPUB fijo como fluido; así cada página cabe en la ventana | — |
| Escritor EPUB propio con plantillas | Control total del formato fijo; plantillas validadas con epubcheck | EbookLib, pandoc |
| PyMuPDF Layout para el modo fluido, con orden de lectura propio | Layout clasifica bien las cajas, pero lee mal las dos columnas y sus niveles de título cambian de una página a otra | Modelos de IA (docling, marker): pesados y lentos en CPU |
| Niveles de título por tamaño de letra en todo el documento | `header_level` de Layout es relativo a cada página | — |
| epubcheck 5.4.0 + Java portátil en `~/.local/share/pdf2epub` | Validación oficial sin `sudo` | El paquete `epubcheck` de Ubuntu (4.2.6, antiguo) |
| `.venv` como enlace a `~/.venvs/pdf-to-epub` | El proyecto está en un disco de Windows (`/mnt/q`), lento con muchos archivos pequeños | Entorno dentro de `/mnt/q` |
| Procesos `spawn` para paralelizar | Es seguro con PyMuPDF y onnxruntime | `fork` |
| Partes de 200 MB como máximo en el modo fijo | Es el límite de Send to Kindle por la web o la app | — |

Sobre KCC (Kindle Comic Converter): ya hace la parte de cómics para Kindle y acepta PDFs. El usuario prefiere una herramienta propia; KCC solo sirvió de referencia para los metadatos.

## 5. Estado actual (23-12-2026)

**Hecho:**

- Análisis de las 17 muestras (§10 de este archivo y `design.md` §1 y §6.1).
- Plan completo (`requirements.md`, `design.md`, `tasks.md`), revisado por un agente independiente; se aplicaron los 16 hallazgos.
- Prototipos de la fase de análisis, fuera del repositorio:
  - las plantillas EPUB, validadas con epubcheck;
  - PyMuPDF Layout probado en la enciclopedia (página 93 real);
  - las tablas de los algoritmos ejecutadas.
- `pruebas/prueba_fijo_escalation_p1-12.epub` (y su `.azw3`, convertido con Calibre). El usuario lo abrió bien.
- `uv` 0.14.0 instalado en `~/.local/bin`; `kiro-cli` 3.14.0 en `~/.local/bin`.
- Configuración de Kiro del proyecto, todavía sin versionar porque no hay repositorio:
  - `.kiro/steering/pdf2epub.md`: reglas que se cargan siempre;
  - `.kiro/agents/pdf2epub-coordinador.json` y `pdf2epub-implementador.json`: validados y visibles con `kiro-cli agent list` (§7.2).

**Avance de la implementación (23-12-2026, tarde):**

- Tareas 0–14 hechas, cada una con su commit. La revisión independiente previa al Hito 1 está en `semantic-review/` y sus correcciones, aplicadas (§11).
- Libros del Hito 1 generados en `salida/` (todos pasan epubcheck): `halo_escalationvolume1.epub`, `theartofhaloinfinite.epub` y `halo_legacycollection_parte1de2.epub` / `parte2de2.epub` (con `--max-part-mb 100`). Calibre 4.23 convirtió la parte 2 a AZW3 sin errores.
- **Hito 1 aprobado** por el usuario sin ajustes: "todas se ven muy bien" (Calibre 4.23 y Paperwhite). Se mantienen perfil `kindle-pw`, calidad 85, color y partes de 200 MB.
- Tareas 15 y 16 hechas (24-12-2026). Revisión independiente previa al Hito 2 en `semantic-review/2026-12-24-133538-pr-hito2.md`, aprobada; sus correcciones, aplicadas (§11).
- Libros del Hito 2 en `salida/lote/`: los 17 PDFs de `Halo/` en modo automático (1,1 GB, todos pasan epubcheck). La enciclopedia (`haloencyclopedia.epub`, fluido, 95,5 MB, 225 capítulos) también se convirtió a AZW3 con Calibre 4.23 sin errores.
- **Siguiente paso:** el usuario revisa el Hito 2 en Calibre y Kindle; se anotan los ajustes para una v2. Pendientes ya conocidos para v2: títulos de migas con letras espaciadas y saltos de h1 a h4.
- Git usa la identidad local `Servio <servio@QUETZ.localdomain>`, solo en este repositorio.

**No hecho al empezar la implementación:**

- Ninguna tarea de `tasks.md`. Todavía no hay repositorio git; lo crea la tarea 0.
- `~/.local/share/pdf2epub` (epubcheck y Java portátil) no existe; también lo crea la tarea 0.

**No uses** `/tmp/tools` ni `/tmp/pdf_analysis`: son restos de la fase de análisis y pueden desaparecer al reiniciar WSL.

Para comprobar el estado al retomar:

```bash
cd /mnt/q/Documents/Programas/pdf-to-epub
git log --oneline 2>/dev/null | head -20            # un commit por tarea terminada
grep -n "^- \[x\]" .kiro/specs/pdf-to-epub/tasks.md  # tareas marcadas como hechas
ls -la .venv ~/.local/share/pdf2epub 2>&1           # entorno y epubcheck
```

Si `git log` y las casillas no coinciden, manda `git log`: una tarea solo está hecha si tiene su commit.

## 6. Cómo ejecutar el plan

### 6.1 Roles

- **Coordinador** (la sesión principal, con Opus):
  - hace la tarea 0 en persona;
  - delega las demás tareas;
  - revisa y confirma cada resultado;
  - es el único que hace commits, edita `.kiro/` y habla con el usuario.
- **Implementador** (un modelo del nivel de Sonnet): una tarea por invocación, como sub-agente. Lo define `.kiro/agents/pdf2epub-implementador.json` (ver §7.2). Si ese agente no está disponible, sirve el sub-agente `general-task-execution` con la misma plantilla.
- El ciclo de este plan es manual (revisión, commits e hitos). Kiro CLI tiene `/spec run`, que ejecuta las tareas de `tasks.md` por su cuenta: no lo uses para este plan, porque se saltaría la revisión y los hitos.

### 6.2 Ciclo de cada tanda

1. Toma la siguiente tanda de la tabla de `tasks.md` cuyo requisito previo esté cumplido.
2. Lanza un implementador por cada tarea de la tanda, en paralelo, con la plantilla de §7.3. Las tareas de una tanda no comparten archivos.
3. Cuando cada uno termine, revisa su trabajo con la lista de §8.
4. Si pasa la revisión:
   - marca la casilla `[x]` en `tasks.md`;
   - haz el commit de la tarea: `git add -A && git commit -m "Tarea N: <título>"`.
5. Si no pasa:
   - vuelve a invocar al implementador con los fallos concretos (salida de pytest o ruff, o la diferencia con el diseño);
   - si el fallo se repite dos veces, corrige tú mismo.
6. Al cerrar la tanda, informa al usuario en pocas líneas: tareas hechas, pruebas, problemas y siguiente paso.

### 6.3 Hitos (paradas obligatorias)

- **Hito 1**, tras la tarea 10: genera lo que indica `tasks.md`.
  - El usuario lo prueba en Calibre 4.23 y en su Paperwhite, al que lo envía con Send to Kindle desde la web.
  - Comprueba con él que las partes de 200 MB o menos se suben sin problema.
  - No sigas con la tanda G hasta que responda y se apliquen los ajustes.
- **Hito 2**, tras la tarea 16: entrega la enciclopedia en modo fluido y el lote completo. El usuario revisa y se anotan los ajustes para una v2.

### 6.4 Si el diseño está mal o incompleto

1. Comprueba el problema con una prueba o un experimento pequeño.
2. Corrige `design.md` y `tasks.md` de forma coherente: las firmas de §5, los casos de las tablas y las pruebas que los citan.
3. Anota el cambio en §11 de este archivo.
4. Si afecta a lo que verá el usuario (modos, nombres de archivo, opciones de la CLI), avísale en el siguiente informe.

### 6.5 Límites

- Pide confirmación al usuario antes de cualquier acción difícil de deshacer fuera del repositorio.
- No modifiques ni borres nada en `Halo/` ni en `pruebas/`.
- Las conversiones de prueba con muestras reales se escriben en `salida/` (ignorada por git).
- No hagas push ni crees repositorios remotos (no se pidió).

## 7. Instrucciones para los agentes

### 7.1 Para el usuario: cómo arrancar al coordinador

En una terminal de WSL:

```bash
cd /mnt/q/Documents/Programas/pdf-to-epub
kiro-cli chat --agent pdf2epub-coordinador
```

- El agente `pdf2epub-coordinador` ya trae el modelo (`claude-opus-5.5`), las instrucciones de coordinación y el plan cargado en su contexto.
- La primera vez, Kiro pregunta si confías en este espacio de trabajo. Responde que sí: sin eso no carga `.kiro/agents/` ni `.kiro/steering/`.
- Después escribe solo: **`Continúa el proyecto pdf2epub.`**

Para retomar otro día, hay dos opciones; el estado vive en git y en las casillas de `tasks.md`, no en la conversación:

- `kiro-cli chat --agent pdf2epub-coordinador --resume`: continúa la última conversación de esta carpeta;
- el mismo comando sin `--resume`, y otra vez "Continúa el proyecto pdf2epub.": empieza de cero.

**Sin el agente personalizado** (si no carga), usa `kiro-cli chat --model claude-opus-5.5` y pega este mensaje:

```text
Eres el coordinador del proyecto pdf2epub, en /mnt/q/Documents/Programas/pdf-to-epub.

1. Lee completos, en este orden: .kiro/specs/pdf-to-epub/handoff.md, requirements.md, design.md y tasks.md.
2. Comprueba el estado con los comandos de handoff.md §5 y dime en dos líneas desde dónde continúas.
3. Si la tarea 0 no está hecha, hazla tú mismo.
4. Ejecuta el plan por tandas como indica handoff.md §6. Delega cada tarea en el sub-agente
   pdf2epub-implementador (o general-task-execution, si aquel no existe) con la plantilla de
   handoff.md §7.3; las tareas de una misma tanda, en paralelo.
5. Revisa cada tarea con la lista de handoff.md §8. Si pasa, marca su casilla en tasks.md y
   haz un commit "Tarea N: <título>".
6. Detente en el Hito 1 y en el Hito 2 y pídeme que pruebe. No sigas hasta que responda.
7. Si el diseño está mal o incompleto, sigue handoff.md §6.4.
8. Al terminar cada tanda, dame un informe breve: tareas hechas, pruebas, problemas y
   siguiente paso.
```

### 7.2 Los agentes del proyecto

Los dos están en `.kiro/agents/`, en formato V3, y pasan `kiro-cli agent validate`. `kiro-cli agent list`, ejecutado desde la raíz del proyecto, los muestra.

| Agente | Modelo | Puede escribir en | Terminal sin preguntar | Prohibido |
|---|---|---|---|---|
| `pdf2epub-coordinador` | `claude-opus-5.5` | todo el proyecto salvo `Halo/` y `pruebas/` | `uv`, `git`, `bash scripts/*`, `ls`, `cat`, `grep`, `mkdir`, `ln -s`, `chmod +x`, etc. | `git push`, `git reset --hard`, `git clean`, `rm -rf` |
| `pdf2epub-implementador` | `claude-sonnet-5` | `src/`, `tests/`, `scripts/` y `README.md` | `uv run`, `uv sync`, `ls`, `cat`, `grep`, `git status`, `git diff` | `git commit`, `git push`, `git reset`, `git checkout`, `git clean`, `rm -rf` |

Notas:

- **Comandos y archivos no listados:** Kiro pide permiso al usuario.
- **Cómo se combinan los permisos:** cuando el coordinador delega, cada acción del implementador se comprueba contra sus propios permisos y contra los del coordinador, y gana el más estricto.
- **Modelo del sub-agente:** la documentación de Kiro no confirma qué modelo usa un sub-agente delegado. En la primera tanda, comprueba en el monitor de sub-agentes (`Ctrl+G`) que el implementador corre con `claude-sonnet-5`.
  - Si no es así y hace falta que sea Sonnet, ejecuta cada tarea como agente principal: `kiro-cli chat --agent pdf2epub-implementador` y pega la plantilla de §7.3.
  - El coordinador sigue revisando y haciendo los commits.
- **Paralelismo:** como máximo 10 sub-agentes en segundo plano por sesión; la tanda más grande tiene 6 tareas.
- **Si cambian los modelos disponibles:** `kiro-cli chat --list-models` los lista. Cambia el campo `model` del JSON y vuelve a validar con `kiro-cli agent validate --path .kiro/agents/<agente>.json`.

### 7.2.1 Si un agente no carga

`kiro-cli agent list` debe mostrarlo como `Workspace (v3 format)`. Si no aparece:

- comprueba que confiaste en el espacio de trabajo;
- comprueba que ejecutas Kiro desde la raíz del proyecto;
- valida el JSON.

### 7.3 Plantilla para cada tarea (del coordinador al implementador)

Rellena lo que va entre llaves con los datos de la tarea en `tasks.md`:

```text
Implementa la tarea {N} ("{título}") de .kiro/specs/pdf-to-epub/tasks.md, en el proyecto
/mnt/q/Documents/Programas/pdf-to-epub.

1. Lee design.md §2 (reglas de trabajo), el texto completo de la tarea {N} en tasks.md y todas
   las secciones de design.md que cita.
2. Lee el código ya existente del que depende: {módulos de las tareas previas}.
3. Crea o modifica solo estos archivos: {lista de "Archivos" de la tarea}.
4. Escribe todas las pruebas que pide la tarea, con los casos exactos que lista. Puedes añadir
   casos, pero no quitar ninguno.
5. Ejecuta {comando de verificación de la tarea}, más `uv run ruff format <tus archivos>` y
   `uv run ruff check <tus archivos>`. Corrige hasta que todo pase.
6. No hagas git commit, no edites nada en .kiro/ ni archivos de otras tareas, y no leas Halo/.
   Si el diseño te parece incorrecto o incompleto, no lo cambies: explícalo en el informe.

Informe final, breve:
- archivos creados o modificados;
- resultado de las pruebas (pasadas, omitidas, fallidas) y si las de epubcheck se ejecutaron;
- desviaciones del diseño, supuestos que hiciste y dudas.
```

### 7.4 Revisión independiente (antes de cada hito)

Antes de cada hito, el coordinador lanza el sub-agente `semantic_reviewer` sobre el diff acumulado desde el hito anterior (`git diff <commit>..HEAD`). Le pide que compare el comportamiento con `requirements.md` y `design.md` y que señale errores, casos no cubiertos y desviaciones. El coordinador corrige lo que haga falta antes de avisar al usuario.

## 8. Lista de revisión de cada tarea (coordinador)

1. `git status --short` solo muestra los archivos de la tarea (y `uv.lock` en la tarea 0).
2. `uv run pytest -q -rs` pasa sin fallos. Las pruebas `epubcheck` se ejecutan, no se omiten (la salida `-rs` lista las omitidas y el motivo).
3. `uv run ruff format --check src tests` y `uv run ruff check src tests` pasan.
4. Las firmas públicas, los nombres y las constantes coinciden con `design.md` §5. Si se desvían, se corrige el código o, con justificación, el diseño (§6.4).
5. Las pruebas de la tarea incluyen todos los casos que lista `tasks.md`.
6. No hay rutas absolutas a `/mnt/q` en `src/`, nadie lee `Halo/` fuera de las pruebas `samples` y los mensajes al usuario están en español.
7. En las tareas 10, 15 y 16, el coordinador ejecuta además las verificaciones con muestras reales que indica `tasks.md`.

## 9. Riesgos y preguntas abiertas

| Tema | Situación |
|---|---|
| Cómo trata Send to Kindle (web) los EPUB fijos | Confirmado que el usuario usa la web (máximo 200 MB). Falta ver un cómic completo en el Paperwhite: se comprueba en el Hito 1. |
| Cómo se ven los libros completos en Calibre 4.23 | El EPUB de prueba se abrió bien; los libros completos se comprueban en el Hito 1. |
| Calidad del modo fluido en maquetaciones de revista | Se revisa en el Hito 2; `--layout fixed` siempre está disponible. |
| PyMuPDF 2.3 es muy reciente (18-12-2026) | Versión fijada en `uv.lock`. |
| Rendimiento del modo fluido | Medido en la tarea 16: la enciclopedia completa tarda unos 5,5 min con 3 procesos (`MAX_REFLOW_JOBS = 3`). |

## 10. Datos de referencia

### 10.1 Muestras (`Halo/`, unos 10 GB, sin versionar)

| Archivo | Tipo | Páginas | Tamaño | Texto real en globos | Modo |
|---|---|---|---|---|---|
| `halo_collateraldamage.pdf` | cómic | 82 | 483 MB | no | fijo |
| `halo_escalationvolume1.pdf` | cómic | 147 | 221 MB | sí | fijo |
| `halo_escalationvolume3.pdf` | cómic | 146 | 211 MB | sí | fijo |
| `halo_escalationvolume4.pdf` | cómic | 145 | 624 MB | sí | fijo |
| `halo_fallofreach.pdf` | cómic | 289 | 266 MB | no | fijo |
| `halo_initiation.pdf` | cómic | 75 | 93 MB | sí | fijo |
| `halo_legacycollection.pdf` | cómic | 420 | 811 MB | no | fijo |
| `halo_lonewolf.pdf` | cómic | 98 | 345 MB | no | fijo |
| `halo_riseofatriox.pdf` | cómic | 122 | 236 MB | no | fijo |
| `halo_talesfromslipspace.pdf` | cómic | 130 | 326 MB | no | fijo |
| `haloencyclopedia.pdf` | enciclopedia | 496 | 2,0 GB | — | fluido |
| `haloescalationvolume2.pdf` | cómic | 146 | 203 MB | sí | fijo |
| `halographicnovelnewedition.pdf` | cómic | 129 | 315 MB | no | fijo |
| `haloomnibusvolume1.pdf` | cómic | 370 | 433 MB | sí | fijo |
| `haloomnibusvolume2.pdf` | cómic | 298 | 361 MB | sí | fijo |
| `theartofhaloinfinite.pdf` | libro de arte | 208 | 1,6 GB | — | fijo |
| `themakingofhalotheserieshopeheroismhumanity.pdf` | making of | 176 | 1,7 GB | — | fijo |

Ninguna tiene cifrado, marcadores ni texto invisible (OCR). Los cómics miden 477×734 pt y los otros tres libros, 648×864 pt.

### 10.2 Fuentes consultadas

- Metadatos de Kindle para cómics fijos: [KDP, libros fijos con viñetas](https://kdp.amazon.com/en_US/help/topic/G9GSTY4LTRT39D4Z) y el [código de KCC](https://github.com/ciromattia/kcc/blob/master/kindlecomicconverter/comic2ebook.py).
- Límites de Send to Kindle: [web y app, 200 MB](https://www.amazon.com/gp/help/customer/display.html?nodeId=G5WYD9SAF7PGXRNA) y [correo, 50 MB](https://us.amazon.com/gp/help/customer/display.html?nodeId=G7NECT4B4ZWHQ8WV).
- Paperwhite 2026, 1264×1680 a 300 ppi: [Good e-Reader](https://goodereader.com/blog/reviews/full-review-of-the-amazon-kindle-paperwhite-2026-e-reader/).
- Cambios de PyMuPDF 2.x (Layout incluido): [registro de cambios](https://pymupdf.readthedocs.io/en/latest/changes.html); esquema del JSON: [JSON Schema](https://pymupdf.readthedocs.io/en/latest/json-schema.html).
- epubcheck 5.4.0: [versiones de w3c/epubcheck](https://github.com/w3c/epubcheck/releases).
- Fin del soporte de PyTorch para la GTX 1060 (Pascal): [aviso de PyTorch](https://dev-discuss.pytorch.org/t/notice-cuda-12-6-wheels-will-no-longer-be-published-from-pytorch-2-15-drops-maxwell-pascal-volta/3432).

## 11. Registro de cambios del plan

| Fecha | Cambio |
|---|---|
| 2026-12-23 | Versión inicial de `requirements.md`, `design.md` y `tasks.md`. |
| 2026-12-23 | Revisión independiente: 16 hallazgos aplicados (orden de tareas, celdas de tabla con saltos de línea, claves del JSON de Layout, procesos de trabajo, marcadores con `--pages`, etc.). |
| 2026-12-23 | Plantillas de `design.md` §7.2 ajustadas para pasar ruff; revalidadas con epubcheck. |
| 2026-12-23 | Respuestas del usuario: Paperwhite de 13.ª generación (perfil `kindle-pw` confirmado), Calibre 4.23 sin actualizar y EPUB de prueba abierto bien. Se añaden este archivo, `.kiro/steering/pdf2epub.md` y los agentes `pdf2epub-coordinador` (Opus 5.5) y `pdf2epub-implementador` (Sonnet 5). La tarea 0 queda a cargo del coordinador. |
| 2026-12-23 | El usuario confirma que envía los libros con Send to Kindle desde la web: el límite de 200 MB por archivo queda confirmado y ya no hay preguntas abiertas para el Hito 1. |
| 2026-12-23 | Revisión de la tarea 14: en `design.md` §6.9 (modo marcadores), la entrada anterior a `first` solo se conserva si no hay ya una entrada en `first`; si no, creaba un capítulo vacío con el título del capítulo anterior. Se añaden los casos de prueba en la tarea 14. |
| 2026-12-23 | Revisión de la tarea 13: `split_paragraphs` (§6.6) partía cada línea de la enciclopedia en un párrafo, porque las cajas de línea de Layout se ajustan a los glifos. `Line` gana el campo opcional `baseline` (§5.15), `line_from_spans` lo rellena con el `origin` del span más grande y `split_paragraphs` compara distancias entre líneas base. Se añaden casos en las tareas 11 y 13. |
| 2026-12-23 | Revisión independiente previa al Hito 1 (`semantic-review/2026-12-23-221308-pr-hito1.md`). Cambios en `design.md`: §8.3, `--overwrite` borra las salidas anteriores solo tras una conversión correcta, todo el proceso de un PDF va en un `try`, `existing_outputs` filtra con `_parte\d+de\d+`, dos PDFs del lote con el mismo EPUB dan error y epubcheck muestra avisos y fatales; §8.1, mensajes de enteros en español; §5.11, el `.tmp` se borra también si falla el renombrado; §5.14 y §5.18, los procesos hijos ignoran Ctrl+C, el pool cancela las tareas pendientes ante un error y un libro dividido que falla no deja partes sueltas. Se añaden casos en las tareas 3, 9 y 10. |
| 2026-12-24 | Medición de la tarea 16 (enciclopedia completa, 496 páginas): 430 s con 2 procesos, 329 s con 3 y 333 s con 4, con una memoria libre mínima de 4,85, 4,0 y 3,45 GB. `MAX_REFLOW_JOBS` pasa de 4 a 3 en `design.md` §5.18 y §11. Lote completo de `Halo/` en modo automático: 17 de 17 convertidos en 1284 s, 1,1 GB y epubcheck sin errores ni avisos en todos. |
| 2026-12-24 | Revisión independiente previa al Hito 2 (`semantic-review/2026-12-24-133538-pr-hito2.md`, aprobada). Cambios: §5.20, `build_toc` toma como hijos el nivel de título más alto de cada capítulo, no solo el 2; §5.7, `render_clip` vuelve a renderizar si MuPDF se pasa 1 px de `max_side` (212 figuras de la enciclopedia medían 1265 px). Se añaden casos en las tareas 7 y 15 (también marcadores con títulos distintos del texto e imagen compartida). Quedan para v2: títulos de migas con letras espaciadas ("I N TRODUCTION TO H U M AN I TY //...") y saltos de h1 a h4 en el HTML. |
