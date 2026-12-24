# Plan de implementación: pdf2epub

Cada tarea se puede ejecutar por separado con `design.md` como referencia. Las secciones se citan con §.

## Cómo se ejecuta este plan

**Quien implementa una tarea (sub-agente):**

1. Lee `design.md` §2 (reglas de trabajo) y las secciones que cita la tarea.
2. Crea o modifica solo los archivos que la tarea indica.
3. Escribe las pruebas que la tarea pide, con los casos exactos que lista. Puedes añadir más casos, pero no quitar ninguno.
4. Ejecuta la verificación de la tarea y corrige hasta que pase.
5. No hagas `git commit`. Al terminar, informa qué archivos tocaste, el resultado de las pruebas y cualquier duda o desviación del diseño.

**El coordinador:**

1. Lanza las tareas por tandas; las de una misma tanda no comparten archivos.
2. Revisa cada resultado (diff, pruebas completas y ruff) y hace un commit por tarea con el mensaje `Tarea N: <título>`.
3. Se detiene en los hitos para que el usuario pruebe.

| Tanda | Tareas | Requisito previo |
|---|---|---|
| A | 0 (la hace el coordinador en persona: crea cosas fuera del proyecto) | ninguno |
| B | 1, 2, 4, 8, 11, 12 | A |
| C | 3, 5, 7, 14 | B |
| D | 6, 13 | C |
| E | 9 | D |
| F | 10 → **Hito 1** (el usuario prueba cómics en Calibre y Kindle) | E |
| G | 15 | Hito 1 aprobado |
| H | 16 → **Hito 2** (el usuario revisa la enciclopedia y un lote completo) | G |

---

## Tareas

- [x] 0. Arranque del proyecto

  **Quién:** el coordinador, sin delegar. La tarea crea `~/.venvs/pdf-to-epub` y `~/.local/share/pdf2epub`, que están fuera del proyecto.

  **Objetivo:** dejar el repositorio, el entorno y el esqueleto del paquete listos.

  **Archivos:** `.gitignore`, `.python-version`, `pyproject.toml`, `README.md` (provisional), `scripts/install_epubcheck.sh`, `scripts/calibre_smoke.sh`, todos los `__init__.py` de §3, `src/pdf2epub/__main__.py`, `tests/conftest.py` (provisional), `tests/test_smoke.py`.

  **Pasos:**
  1. En la raíz: `git init -b main` y `git config core.fileMode false`.
  2. Crea `.gitignore`, `.python-version` y `pyproject.toml` exactamente como en §4.1–4.3.
  3. Crea el entorno fuera del disco de Windows y enlázalo:
     ```bash
     mkdir -p ~/.venvs
     uv venv ~/.venvs/pdf-to-epub --python 3.12
     ln -s ~/.venvs/pdf-to-epub .venv
     uv sync
     ```
  4. Crea `src/pdf2epub/__init__.py` y `__main__.py` como en §5.1, y los `__init__.py` vacíos de `epub/`, `fixed/` y `reflow/`.
  5. Crea un `src/pdf2epub/cli.py` provisional con `def main(argv=None) -> int:` que solo entienda `--version` (imprime `pdf2epub 0.1.0`) y devuelva 0. La tarea 10 lo reemplaza.
  6. Crea los scripts de §4.4 y §4.5, hazlos ejecutables (`chmod +x`) y ejecuta `bash scripts/install_epubcheck.sh`.
  7. Crea un `README.md` provisional de 3 líneas (título, una frase de descripción y "Ver .kiro/specs/pdf-to-epub/").
  8. Crea `tests/conftest.py` con el contenido de §10.3 y `tests/test_smoke.py` con una prueba que importa `pdf2epub`, comprueba que `__version__ == "0.1.0"` y que `import pymupdf, pymupdf4llm` funciona.

  **Verificación:**
  ```bash
  uv run pdf2epub --version          # imprime "pdf2epub 0.1.0"
  uv run python -m pdf2epub --version
  uv run pytest -q
  uv run ruff check src tests
  ls -la .venv                       # enlace a /home/servio/.venvs/pdf-to-epub
  test -f ~/.local/share/pdf2epub/epubcheck/epubcheck.jar && echo epubcheck OK
  git status --short                 # Halo/ y pruebas/ no aparecen
  ```

  **Hecho cuando** todos los comandos anteriores funcionan y `uv.lock` existe.

- [x] 1. Fábrica de PDFs de prueba y utilidades para inspeccionar EPUB

  **Depende de:** 0. **Referencias:** §10.1, §10.2.

  **Archivos:** `tests/pdf_factory.py`, `tests/epub_asserts.py`, `tests/test_pdf_factory.py`.

  **Pasos:**
  1. Implementa todos los constructores de §10.1 con las medidas indicadas.
  2. Implementa `tests/epub_asserts.py` según §10.2. Para probarlo crea, dentro de la propia prueba, un EPUB mínimo a mano con `zipfile`; el escritor real no existe todavía.

  **Pruebas (`tests/test_pdf_factory.py`):**
  - `make_comic_pdf(n_pages=6)`: 6 páginas de 477×734; `page.get_image_info()` de cada página tiene una imagen cuyo bbox cubre la página; `page.get_text()` contiene `"GLOBO 1"` en la página 1.
  - `make_comic_pdf(..., landscape_pages=(2,), outline=True)`: la página 3 mide 954×734 y `doc.get_toc()` tiene 3 entradas.
  - `make_text_pdf()`: más de 1 página; el texto contiene `"Capítulo 1"`, `"Sección 3.2"` y `"MI LIBRO DE PRUEBA"`; ninguna página tiene imágenes.
  - `make_text_pdf(with_figure=True, two_columns=True, outline=True)` se genera sin errores, tiene una imagen y 3 entradas de marcadores.
  - `make_hyphenated_pdf`: el texto de la página contiene `"conver-"`.
  - `make_encrypted_pdf`: `pymupdf.open(path).needs_pass` es verdadero.
  - `make_broken_pdf`: abrir con `pymupdf.open(path, filetype="pdf")` lanza `pymupdf.FileDataError`.
  - `epub_asserts`: con un EPUB mínimo hecho a mano (mimetype, container, un OPF con un item y un itemref, nav, ncx), `assert_epub_structure` pasa; si `mimetype` no es la primera entrada, falla con `AssertionError`.

  **Verificación:** `uv run pytest -q tests/test_pdf_factory.py` y `uv run ruff check tests/pdf_factory.py tests/epub_asserts.py tests/test_pdf_factory.py`.

- [x] 2. Opciones, errores y progreso

  **Depende de:** 0. **Referencias:** §5.2, §5.3, §5.4.

  **Archivos:** `src/pdf2epub/options.py`, `src/pdf2epub/errors.py`, `src/pdf2epub/progress.py`, `tests/test_options.py`, `tests/test_progress.py`.

  **Pruebas:**
  - `resolve_pages`: los 7 casos válidos y los 6 inválidos de la tabla de §5.2.
  - `parse_size`: `"1264x1680"` → `(1264, 1680)`; `" 800X600 "` → `(800, 600)`; `"100x100"`, `"abc"`, `"1264x"` y `"7000x100"` lanzan `ValueError`.
  - `Options()` tiene `box_width == 1264`, `box_height == 1680`, `max_part_bytes == 200_000_000` y `reflow_image_max_side == 1264`.
  - `PROFILES["kindle-scribe"] == (1860, 2480)` y `1 <= DEFAULT_JOBS <= 6`.
  - `InvalidPdfError`, `EncryptedPdfError` y `EmptyPdfError` son subclases de `Pdf2EpubError`.
  - `Progress` con un `io.StringIO` (que no es una terminal), `start("X", 20)` y 20 llamadas a `advance()`: la salida tiene una línea con `0%`, otra con `100%` y exactamente 11 líneas en total.
  - `Progress(enabled=False)` no escribe nada.
  - `advance(50)` con `total=10` muestra `10/10`.

  **Verificación:** `uv run pytest -q tests/test_options.py tests/test_progress.py`.

- [x] 3. Escritor de EPUB

  **Depende de:** 1, 4. **Referencias:** §5.8–5.11, §7.

  **Archivos:** `src/pdf2epub/epub/xmlutil.py`, `src/pdf2epub/epub/model.py`, `src/pdf2epub/epub/templates.py`, `src/pdf2epub/epub/writer.py`, `tests/epub_samples.py`, `tests/test_xmlutil.py`, `tests/test_epub_writer.py`.

  **Pasos:**
  1. Implementa `xmlutil.py` y `model.py` exactamente como en §5.8 y §5.9.
  2. Copia el código de §7.2 en `templates.py`.
  3. Implementa `writer.py` según §5.11 y §7.1.
  4. Crea `tests/epub_samples.py` con dos funciones que construyen paquetes de ejemplo; las usarán también otras tareas:
     - `sample_fixed_package(tmp_path) -> EpubPackage`: 3 páginas JPEG de 200×300 hechas con `pdf_factory.make_jpeg`, con ids y hrefs como en §5.14.
     - `sample_reflow_package(tmp_path) -> EpubPackage`: portada, 2 capítulos con títulos `h0001`–`h0004`, una figura, una tabla y una lista, con el índice anidado de 2 niveles.

  **Pruebas:**
  - `escape_text("a & b < c > d")` → `"a &amp; b &lt; c &gt; d"`.
  - `escape_attr('"x\'')` → `"&quot;x&#39;"`.
  - `strip_invalid_xml_chars("a\x00b\x0bc\ud800d")` → `"abcd"`; `"\t\n"` se conserva.
  - Con los dos paquetes de ejemplo:
    - `write_epub` devuelve el tamaño real del archivo;
    - `assert_epub_structure` pasa y el orden de las 5 primeras entradas es el de §7.1;
    - no queda ningún `.tmp`.
  - En el paquete fijo: la metadata tiene `property:rendition:layout == ["pre-paginated"]`, `name:book-type == ["comic"]` y `name:original-resolution == ["200x300"]`; el spine tiene `page-progression-direction="ltr"` y propiedades `page-spread-right`, `page-spread-left`, `page-spread-right`.
  - En el paquete fluido: no hay `rendition:layout`; `nav_links` devuelve 4 enlaces con profundidades `[1, 2, 1, 2]`; el NCX tiene `dtb:depth` = 2 y `playOrder` del 1 al 4.
  - Un título con `&` y comillas acaba correctamente escapado en el OPF, el nav y el NCX (se comprueba al parsear con ElementTree).
  - `check_package` lanza `ValueError` con: un id repetido, un `idref` inexistente, `cover_image_id` inexistente, `toc` vacío y un paquete fijo sin `original_resolution`.
  - Si `write_epub` falla a mitad (un `Resource` con `source_path` inexistente), no queda ni el `.tmp` ni el `.epub`.
  - Si `out_path` es una carpeta que ya existe, `write_epub` lanza y no queda el `.tmp`.
  - `@pytest.mark.epubcheck` (usa `run_epubcheck` de la tarea 4 a través de la fixture `epubcheck`):
    - los dos EPUB de ejemplo pasan epubcheck con 0 errores y 0 avisos;
    - una copia del EPUB fluido de ejemplo hecha con `zipfile`, copiando todas las entradas del zip válido salvo la imagen de la figura, da `errors >= 1` y algún mensaje con `RSC-001`.

  **Verificación:** `uv run pytest -q tests/test_xmlutil.py tests/test_epub_writer.py`. Las pruebas de epubcheck deben ejecutarse, no omitirse: la tarea 0 instaló epubcheck.

- [x] 4. Validación con epubcheck

  **Depende de:** 0. **Referencias:** §5.12.

  **Archivos:** `src/pdf2epub/validate.py`, `tests/test_validate.py`.

  **Pasos:**
  1. Implementa §5.12 con `import shutil` e `import subprocess` (llama a `shutil.which` y `subprocess.run` como atributos del módulo) y leyendo la global `DATA_DIR` en cada llamada, para que las pruebas puedan sustituirlos con `monkeypatch.setattr`.
  2. Estas pruebas no necesitan un EPUB real; las pruebas contra epubcheck real están en la tarea 3.

  **Pruebas:**
  - Con `monkeypatch`: si `PDF2EPUB_JAVA` apunta a un archivo existente, `find_java()` lo devuelve. Si `PDF2EPUB_EPUBCHECK_JAR` apunta a un archivo, `find_epubcheck_jar()` lo devuelve.
  - Si ninguno de los dos existe (variables de entorno apuntando a rutas inexistentes, `validate.shutil.which` devolviendo `None` y `validate.DATA_DIR` cambiado a un `tmp_path` vacío), `epubcheck_available()` es falso y `run_epubcheck(...)` devuelve `None`.
  - Analizador del JSON: con `find_java`/`find_epubcheck_jar` sustituidos por rutas falsas y `validate.subprocess.run` simulado que devuelve el JSON de ejemplo de §5.12, el resultado tiene `errors == 1` y `ok is False`, y `messages[0]` empieza por `"ERROR(RSC-001) OEBPS/images/i0001.jpg"`.
  - Con stdout `"no json"`, `fatals == 1`.
  - Con `subprocess.TimeoutExpired` simulado, `fatals == 1`.
  - El comando que se pasa a `subprocess.run` es `[java, "-jar", str(jar), str(epub_path), "-q", "--json", "-"]`.

  **Verificación:** `uv run pytest -q tests/test_validate.py`.

- [x] 5. Análisis del PDF y decisión de modo

  **Depende de:** 1, 2. **Referencias:** §5.5, §6.1, §6.2.

  **Archivos:** `src/pdf2epub/pdfinfo.py`, `tests/test_pdfinfo.py`.

  **Pruebas:**
  - `sample_indices`:
    - `(0)` → `[]`; `(5)` → `[0, 1, 2, 3, 4]`;
    - `(100)` → 40 elementos, ordenados, sin repetidos, empieza en 0 y termina en 99;
    - `(41, 40)` → 40 elementos que empiezan en 0 y terminan en 40.
  - `open_pdf`:
    - un PDF roto lanza `InvalidPdfError` y el mensaje contiene "no es un PDF válido";
    - uno cifrado lanza `EncryptedPdfError` y el mensaje contiene "contraseña";
    - un archivo `.pdf` que contiene texto plano lanza `InvalidPdfError`.
  - `analyze` + `decide_layout`:
    - cómic sintético → `full_image_ratio == 1.0` → `"fixed"`;
    - `make_text_pdf()` → `full_image_ratio == 0`, `median_text_density >= 12` → `"reflow"`;
    - `make_text_pdf(with_figure=True)` → `"reflow"`.
  - `decide_layout` con `DocStats` construidos a mano, un caso por cada regla de §6.1:
    - `(0.6, 0.6, 0)` → fixed;
    - `(0.1, 0.2, 20)` → reflow;
    - `(0.1, 0.8, 5)` → fixed;
    - `(0, 0, 0.5)` → fixed;
    - `(0, 0, 5)` → reflow.
  - `outline` de `make_comic_pdf(outline=True)` → `[(1, "Capítulo 1", 0), (1, "Capítulo 2", 2), (2, "Escena", 3)]`.
  - `sample_text(doc, [0, 1], max_chars=50)` devuelve exactamente 50 caracteres cuando el texto es más largo.

  **Verificación:** `uv run pytest -q tests/test_pdfinfo.py`.

- [x] 6. Metadatos

  **Depende de:** 2, 3. **Referencias:** §5.6, §6.13, §6.14.

  **Archivos:** `src/pdf2epub/metadata.py`, `tests/test_metadata.py`.

  **Pruebas:**
  - `title_from_filename`: los 4 ejemplos de §6.14.
  - `is_junk_title`: verdadero para `"Microsoft Word - libro.docx"`, `"untitled"`, `"x"` y `"libro.indd"`; falso para `"Halo: Escalation"`.
  - `detect_language`: un párrafo español de unas 60 palabras → `"es"`; un párrafo inglés de unas 60 palabras → `"en"`; `""` → `None`; un texto con 10 coincidencias de cada idioma → `None`.
  - `build_meta`:
    - con `options.title="Mi título"` se usa ese título;
    - con metadatos `{"title": "Libro Bueno", "author": "Ana; Luis"}` → título `"Libro Bueno"` y autores `("Ana", "Luis")`;
    - con `{"title": "Microsoft Word - x.docx"}` se usa el nombre del archivo;
    - `options.language="es"` tiene prioridad sobre la detección;
    - sin texto ni opción de idioma → `"en"`;
    - el identificador empieza por `urn:uuid:` y es el mismo en dos llamadas sobre el mismo archivo;
    - `modified` cumple `^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$`.
  - `part_meta(meta, 2, 3)`: el título termina en `" (parte 2 de 3)"` y el identificador es distinto del original y del de `part_meta(meta, 1, 3)`.

  **Verificación:** `uv run pytest -q tests/test_metadata.py`.

- [x] 7. Renderizado de imágenes

  **Depende de:** 1. **Referencias:** §5.7.

  **Archivos:** `src/pdf2epub/imaging.py`, `tests/test_imaging.py`.

  **Pruebas:**
  - Con una página de cómic sintético (477×734) y una caja de 1264×1680:
    - la imagen cabe en la caja y su alto vale 1680 ±1;
    - los bytes empiezan por `b"\xff\xd8"`;
    - Pillow la abre en modo `RGB`.
  - Con `grayscale=True`, Pillow la abre en modo `L`.
  - `quality=40` produce menos bytes que `quality=95`.
  - Una caja horizontal (1680×400) limita por el alto: alto = 400 ±1.
  - `render_clip` con `Rect(0, 0, 100, 50)` y `max_side=200` → 200×100 ±1.
  - `render_clip` con un clip fuera de la página o de 0,5 pt de ancho → `None`.
  - El límite de 300 DPI se respeta: `render_clip` con `Rect(0, 0, 10, 10)` y `max_side=2000` produce ≤ 42 px por lado (MuPDF redondea los bordes hacia fuera, así que en otra posición podría dar 43).
  - Con 40 recortes en posiciones fraccionarias (de unos 340×170 pt) y `max_side=1264`, el lado mayor nunca supera 1264 (antes daba 1265).

  **Verificación:** `uv run pytest -q tests/test_imaging.py`.

- [x] 8. División en partes

  **Depende de:** 0. **Referencias:** §5.13, §6.3.

  **Archivos:** `src/pdf2epub/fixed/split.py`, `tests/test_fixed_split.py`.

  **Pruebas:**
  - Los 5 casos de la tabla de §6.3.
  - Con `costs = [5, 50, 5, 5, 50, 5]` y `budget = 60`: ninguna parte supera 60, las partes son contiguas, cubren de 0 a 6 sin huecos y hay como mucho 3.
  - `budget = 0` lanza `ValueError`.
  - Propiedad: con 50 listas aleatorias (`random.Random(1)`, costes entre 1 y 20, longitudes entre 1 y 40, `budget` entre 20 y 100), el resultado siempre es contiguo, cubre todo y ninguna parte supera `budget`.

  **Verificación:** `uv run pytest -q tests/test_fixed_split.py`.

- [x] 9. Pipeline del EPUB fijo

  **Depende de:** 3, 5, 6, 7, 8. **Referencias:** §5.14, §7.3.

  **Archivos:** `src/pdf2epub/fixed/pipeline.py`, `tests/test_fixed_pipeline.py`.

  **Pruebas.** Usa `Options(box_width=300, box_height=460, jobs=1)` salvo que se indique otra cosa. `meta` sale de `build_meta` con el PDF sintético y `Progress(enabled=False)`.

  - `part_output_path(Path("/x/libro.epub"), 1, 1)` → `/x/libro.epub`; `(…, 2, 3)` → `/x/libro_parte2de3.epub`.
  - `build_fixed_package` con 4 `PageImage` falsos (índices 0–3, archivos JPEG reales en `tmp_path`), `part=1`, `parts=1`, sin marcadores:
    - ids `css`, `cover-image`, `page-p0001`, `img-p0002`, `page-p0002`…;
    - spine alternando derecha/izquierda desde la página 1;
    - índice `[Portada → text/p0001.xhtml, Inicio → text/p0002.xhtml]`;
    - `page_list` con las 4 etiquetas;
    - `original_resolution` igual al máximo.
  - `build_fixed_package` para la parte 2 de 2 con las páginas de índice 2–3 y `cover` = página 0:
    - existe el recurso `cover-image` → `images/p0001.jpg`, que no está en el spine;
    - el índice empieza por `"Parte 2 de 2"` → `text/p0003.xhtml`;
    - los landmarks solo tienen `bodymatter`.
  - Con los marcadores `[(1, "Capítulo 1", 0), (1, "Capítulo 2", 2), (2, "Escena", 3)]` y las páginas 0–5, el índice es `[Capítulo 1 → p0001, Capítulo 2 → p0003 [Escena → p0004]]` (sin "Portada").
  - `convert_fixed` con un cómic de 6 páginas (`jobs=1` y, en otra prueba, `jobs=2`):
    - devuelve una sola ruta;
    - `assert_epub_structure` pasa;
    - hay 6 XHTML de página;
    - el `viewport` de cada XHTML coincide con el tamaño real de su JPEG (leído con Pillow desde el zip);
    - todas las imágenes caben en 300×460.
  - `convert_fixed` con `pages_spec="2-4"`: 3 páginas y la portada es `images/p0002.jpg`.
  - `convert_fixed` con `grayscale=True`: los JPEG son de modo `L`.
  - Partes, en dos pasos:
    1. Convierte con `max_part_bytes=0` y guarda el tamaño `S`.
    2. Convierte otra vez en otra carpeta con `max_part_bytes = S // 2 + 20_000`.
    - Debe haber al menos 2 archivos, llamados `*_parte{i}de{n}.epub`, cada uno ≤ `max_part_bytes`.
    - Entre todos tienen las 6 páginas sin repetir.
    - Cada título termina en `(parte i de n)` y cada parte tiene un recurso `cover-image`.
  - Si la escritura de la parte 2 falla (`monkeypatch` sobre `pipeline.write_epub` para que lance en la segunda llamada), `convert_fixed` relanza y en la carpeta de salida no queda ningún `*_parte*de*.epub`.
  - Con `jobs=2`, si una página falla (`monkeypatch` sobre `render_page` no sirve en procesos `spawn`; usa un índice fuera de rango en `render_pages`), se lanza `Pdf2EpubError`.
  - `@pytest.mark.epubcheck`: el EPUB de 6 páginas y cada parte del caso anterior pasan epubcheck con 0 errores y 0 avisos.

  **Verificación:** `uv run pytest -q tests/test_fixed_pipeline.py`.

- [x] 10. CLI (modo fijo e `--inspect`)

  **Depende de:** 4, 9. **Referencias:** §5.22, §8, §9.

  **Archivos:** `src/pdf2epub/cli.py` (reemplaza el provisional), `tests/test_cli.py`.

  **Pasos:**
  1. Implementa §8 completo.
  2. Mientras no exista la tarea 15, si el modo resultante es `reflow`, `main` informa `ERROR: el modo fluido aún no está disponible` para ese PDF. La tarea 15 cambia esa rama para llamar a `convert_reflow`.

  **Pruebas.** Llama a `main([...])` y captura la salida con `capsys`. Usa `--size 300x460 --jobs 1 --no-validate` salvo que se indique otra cosa.

  - `main(["--version"])` lanza `SystemExit` con código 0 y stdout contiene `pdf2epub 0.1.0`.
  - Convertir un cómic con `-o out/` devuelve 0, crea `out/comic.epub` y stdout contiene `OK` y `fijo`.
  - Repetir la misma orden devuelve 0 y stdout contiene `OMITIDO`.
  - Con `--overwrite` devuelve 0 y el archivo se vuelve a escribir (cambia su `st_mtime_ns`).
  - Si ya existe `out/comic_parte1de2.epub`, sin `--overwrite` se omite; con `--overwrite` se borra y se escribe `out/comic.epub`.
  - Un PDF roto devuelve 1 y stdout contiene `ERROR` y `no es un PDF válido`.
  - Un PDF cifrado devuelve 1 y la salida contiene `contraseña`.
  - Una ruta inexistente devuelve 1 y la salida contiene `no existe`.
  - Una carpeta con 2 cómics (uno de ellos llamado `MAYUS.PDF`) y un `.txt` convierte los 2 y devuelve 0.
  - Con `--recursive`, encuentra un PDF en una subcarpeta.
  - `--inspect` devuelve 0, stdout contiene `modo: fijo` e `imagen a página completa: 100%`, y no se crea ningún EPUB.
  - `--inspect --layout reflow` contiene `(forzado)`.
  - `--quality 10`, `--max-part-mb 5`, `--jobs 0`, `--size abc` y `--language 123` lanzan `SystemExit` con código 2.
  - `--pages 99` sobre un cómic de 6 páginas devuelve 1 y la salida contiene el mensaje de `resolve_pages`.
  - Sin `--no-validate` y con epubcheck no disponible (con `monkeypatch` sobre `pdf2epub.cli.epubcheck_available`), el aviso aparece una sola vez para 2 PDFs.
  - `--overwrite --pages 99` sobre un cómic ya convertido devuelve 1 y `out/comic.epub` sigue existiendo (el EPUB anterior solo se borra tras una conversión correcta).
  - `existing_outputs(out, "historia")` con `historia.epub`, `historia_parte1de2.epub` y `historia_partes_de_la_guerra.epub` en `out` devuelve solo los dos primeros.
  - Si `out/dos.epub` es una carpeta, `main([dos.pdf, uno.pdf, "-o", out, "--overwrite", ...])` devuelve 1, convierte `uno.pdf` y escribe el resumen (un error de un PDF no detiene el lote).
  - Con `run_epubcheck` simulado (`monkeypatch` sobre `pdf2epub.cli.run_epubcheck`) que devuelve `ValidationResult(0, 0, 3, ("WARNING(X) a: b",))`, la salida contiene `epubcheck: 0 errores, 3 avisos` y el estado es `OK`; con `ValidationResult(1, 0, 0, ("FATAL(X) a: b",))`, contiene `1 errores` y el estado es `ERROR`.
  - Dos PDFs `a/comic.pdf` y `b/comic.pdf` con `--recursive -o out`: devuelve 1 y el segundo sale como `ERROR` con el texto `mismo EPUB`.
  - `--quality abc` lanza `SystemExit` con código 2 y stderr contiene `no es un número entero`.
  - `@pytest.mark.epubcheck`: sin `--no-validate`, la salida contiene `epubcheck: sin errores ni avisos`.

  **Verificación (quien implementa):**
  ```bash
  uv run pytest -q
  uv run ruff format --check src tests && uv run ruff check src tests
  ```

  **Verificación con muestras reales (solo el coordinador; es la excepción a la regla 5 de §2):**
  ```bash
  mkdir -p salida && uv run pdf2epub Halo/halo_escalationvolume1.pdf --pages 1-12 -o salida/
  uv run pdf2epub Halo/ --inspect
  ```
  La conversión debe terminar con `epubcheck: sin errores ni avisos`. `--inspect` debe mostrar `fluido` solo para `haloencyclopedia.pdf`.

  **Hito 1 (el coordinador con el usuario):**
  - Convertir completos `halo_escalationvolume1.pdf` y `theartofhaloinfinite.pdf` en `salida/`, y `halo_legacycollection.pdf` con `--max-part-mb 100` para comprobar la división (pesa unos 170 MB, así que debe salir en 2 partes; con el límite por defecto de 200 MB saldría en un solo archivo).
  - El usuario los prueba en Calibre 4.23 y en su Paperwhite, enviándolos con Send to Kindle desde la web (máximo 200 MB por archivo).
  - Ajustar el perfil, la calidad y el tamaño por parte según su respuesta antes de seguir.

- [x] 11. Modo fluido: estructuras y utilidades de texto

  **Depende de:** 0. **Referencias:** §5.15, §5.16, §6.5, §6.6.

  **Archivos:** `src/pdf2epub/reflow/ir.py`, `src/pdf2epub/reflow/text.py`, `tests/test_reflow_text.py`.

  **Pruebas.** Los spans se construyen a mano como dicts con las claves `text`, `size`, `flags`, `font` y `bbox`.

  - `normalize_text("ﬁn\tde\x0blínea")` → `"fin de línea"` (con un espacio en lugar de `\t` y otro en lugar de `\x0b`); U+00AD se conserva.
  - `span_is_bold`:
    - verdadero con `flags=20` y fuente `"Times-Bold"`;
    - verdadero con `flags=0` y fuente `"QTypePro-SeextBold"`;
    - falso con `flags=4` y fuente `"Times-Roman"`.
  - `span_is_italic`:
    - verdadero con `flags=6` y fuente `"Times-Italic"`;
    - verdadero con `flags=4` y fuente `"ITCFranklinGothicStd-BkCdIt"`;
    - falso con `flags=4` y fuente `"BlenderPro-Book"`;
    - falso con `flags=0` y fuente `"Item-Regular"`.
  - `line_from_spans`:
    - el ejemplo de §6.5 da `"Heavy Machinery ENTERED SERVICE"`;
    - dos spans contiguos (hueco 0) se unen sin espacio;
    - spans vacíos o solo con espacios dan `None`;
    - el bbox es la unión y `size` el máximo.
  - `join_lines`: los 6 casos de la tabla de §6.6.
  - `split_paragraphs`:
    - 4 líneas de 12 pt de alto separadas 2 pt → 1 párrafo;
    - si la tercera empieza 10 pt por debajo de la segunda → 2 párrafos;
    - si la segunda línea termina en `"."` y su `x1` queda 50 pt antes de `box_x1` (con `size` 10) → el párrafo se corta después de ella;
    - con `baseline` (tamaño 9,2): líneas base cada 15 pt y cajas de alturas 7,1, 5,6 y 9,2 pt (como en la enciclopedia) → 1 párrafo;
    - con `baseline`: líneas base 100, 114, 128, 150, 164 (tamaño 10) → 2 párrafos, cortando antes de la de 150;
    - con `baseline`: 2 líneas con líneas base 100 y 130 (tamaño 10) → 2 párrafos.
  - `line_from_spans` guarda en `baseline` la `y` del `origin` del span más grande, y `None` si los spans no traen `origin`.
  - `finalize_runs([Run("  a  "), Run(" b\u00ad", italic=True)])` → `[Run("a "), Run("b", italic=True)]`.
  - `strip_bullet([Run("• elemento")])` → `[Run("elemento")]`; `strip_bullet([Run("-5 grados")])` no cambia.
  - `merge_runs` une runs de igual estilo y descarta los vacíos.

  **Verificación:** `uv run pytest -q tests/test_reflow_text.py`.

- [x] 12. Orden de lectura

  **Depende de:** 0. **Referencias:** §5.17, §6.4.

  **Archivos:** `src/pdf2epub/reflow/order.py`, `tests/test_reflow_order.py`.

  **Pruebas:**
  - Los casos 1 y 2 de §6.4 con las coordenadas y los resultados exactos.
  - Una sola columna desordenada: 3 cajas con `y0` 300, 100 y 200 → `[1, 2, 0]`.
  - Lista vacía → `[]`.
  - Una sola caja → `[0]`.
  - Cajas de ancho 0 no lanzan excepción.
  - Propiedad: el resultado siempre es una permutación de `range(n)` (30 listas aleatorias con `random.Random(3)`).

  **Verificación:** `uv run pytest -q tests/test_reflow_order.py`.

- [x] 13. Extracción con PyMuPDF Layout

  **Depende de:** 7, 11, 12. **Referencias:** §5.18.

  **Archivos:** `src/pdf2epub/reflow/extract.py`, `tests/test_reflow_extract.py`.

  **Pruebas.**

  `page_to_blocks` con un `page_json` escrito a mano. Las cajas siguen el esquema real (claves `x0`, `y0`, `x1`, `y1`, `boxclass`, `textlines` → `spans`, `table` → `extract`) y el `page` es la primera página de `make_text_pdf(with_figure=True)`. Las cajas son:

  - `page-header` → no genera bloque.
  - `section-header` de 22 pt → bloque `heading` con `size == 22.0`.
  - `text` con 2 grupos de líneas separados por un hueco grande → 2 bloques `paragraph`.
  - `picture` de 340×170 pt → bloque `figure`; el archivo `i0001_01.jpg` existe en `img_dir`.
  - `picture` de 10×10 pt → se ignora.
  - `table` con `extract` `[["A", None], ["", ""], ["1", "x\ny"]]` → `rows == [["A", ""], ["1", "x\ny"]]`.
  - `list-item` con el texto `"• uno"` → bloque `list_item` con el texto `"uno"`.
  - `footnote` → bloque `note`.
  - Clase desconocida con texto → bloque `paragraph`.

  `extract_document` sobre `make_text_pdf(with_figure=True)`, con `jobs=1` y, en otra prueba, `jobs=2`. Ese PDF tiene unas 6 páginas, que caben en un solo bloque de `CHUNK_PAGES = 8`; para que la prueba con `jobs=2` use de verdad el `ProcessPoolExecutor`, haz `monkeypatch.setattr(extract, "CHUNK_PAGES", 2)` en ella. En ambas:

  - devuelve una lista por página;
  - ningún bloque contiene `"MI LIBRO DE PRUEBA"`;
  - hay un `heading` con el texto `"Capítulo 1"`;
  - el texto de los párrafos contiene `"La conversión de documentos requiere reconstruir párrafos completos"`;
  - hay al menos un bloque `figure`.

  `extract_document` sobre `make_hyphenated_pdf`: hay un solo bloque `paragraph` y su texto contiene `"conversión"` y `"electrónicos"`.

  **Verificación:** `uv run pytest -q tests/test_reflow_extract.py`. La primera ejecución puede tardar más porque carga el modelo de Layout.

- [x] 14. Estructura del libro fluido

  **Depende de:** 11. **Referencias:** §5.19, §6.7–6.9, §6.11, §6.12.

  **Archivos:** `src/pdf2epub/reflow/structure.py`, `tests/test_reflow_structure.py`.

  **Pruebas.** Los bloques se construyen a mano con un auxiliar `P(texto, page=0, kind="paragraph", size=10)`.

  `merge_paragraphs`:

  - `[P("termina sin punto"), P("y sigue aquí.")]` → 1 párrafo `"termina sin punto y sigue aquí."`.
  - `[P("Fin."), P("otra")]` → 2 párrafos.
  - `[P("conver-"), P("sión.")]` → `"conversión."`.
  - `[P("a mitad"), figura, P("continúa.")]` → `[P("a mitad continúa."), figura]`.
  - `[P("a mitad"), heading, P("continúa.")]` → no se une.
  - `[P("a mitad"), P("Mayúscula")]` → no se une.

  `attach_captions`:

  - `[figura, caption]` (misma página) → 1 figura con leyenda.
  - `[caption, figura]` → 1 figura con leyenda.
  - Si la `caption` está en otra página, se queda suelta.
  - Una figura que ya tiene leyenda no recibe otra.

  `assign_heading_levels`: los 4 casos de la tabla de §6.8. Construye los títulos con el tamaño y la cantidad indicados y párrafos de cuerpo con suficientes caracteres.

  `build_chapters`:

  - **Modo títulos**: `[P("intro"), H1("Uno"), P("a"), H2("Sub"), H1("Dos"), P("b")]` → capítulos `["Inicio", "Uno", "Dos"]`. "Inicio" tiene `generated_heading=True` y "Uno" tiene `False`.
  - **Modo marcadores**, tres casos:
    - Con `[(1, "Cap A", 0), (1, "Cap B", 2), (2, "x", 3)]` y los bloques `[H1("Cap A", p0), P(p0), H2("Sub", p1), P(p1), H1("Cap B", p2), P(p2), P(p3)]`: capítulos `"Cap A"` → `[P, H("Sub", nivel 2), P]` y `"Cap B"` → `[P, P]`. Los títulos duplicados `"Cap A"` y `"Cap B"` desaparecen.
    - Con `[(1, "Cap A", 0), (1, "Cap B", 1)]` y los bloques `[P(p0), H1("Otro título", p0), P(p1)]`: `"Otro título"` se conserva y pasa a nivel 2.
    - Con `[(1, "A", 0), (1, "B", 5), (1, "C", 6)]` y bloques solo en las páginas 0–4 y 6: el capítulo `"B"` existe, sin bloques.
    - Selección con `--pages` (bloques solo en las páginas 5–9): con `[(1, "A", 0), (1, "B", 7)]` los capítulos son `"A"` (páginas 5–6) y `"B"`; con `[(1, "A", 0), (1, "B", 5), (1, "C", 8)]` son `"B"` y `"C"`, sin ningún capítulo `"A"` vacío.
  - **Modo páginas**: 45 párrafos repartidos en las páginas 0–44, sin títulos → 3 capítulos: `"Páginas 1–20"`, `"Páginas 21–40"` y `"Páginas 41–45"`.
  - `[]` → `[]`.

  `assign_anchors`: anchors `h0001`, `h0002`… sin repetidos en todo el libro. `chapter.anchor` es correcto en los dos tipos de capítulo.

  `drop_decorative_figures`: escribe archivos JPEG en `tmp_path`.

  - Un mismo JPEG en 4 de 10 páginas se elimina.
  - Un JPEG repetido en 2 páginas se conserva, y las dos figuras apuntan al mismo `image`.
  - Las figuras únicas se conservan.

  **Verificación:** `uv run pytest -q tests/test_reflow_structure.py`.

- [x] 15. Renderizado y pipeline del EPUB fluido

  **Depende de:** 3, 10, 13, 14. **Referencias:** §5.20, §5.21, §6.10, §8.3.

  **Archivos:** `src/pdf2epub/reflow/render.py`, `src/pdf2epub/reflow/pipeline.py`, `src/pdf2epub/cli.py` (solo la rama del modo fluido), `tests/test_reflow_render.py`, `tests/test_reflow_pipeline.py`, `tests/test_cli.py` (añadir casos).

  **Pruebas.**

  `runs_to_html`:

  - `[Run("a<b"), Run("c", bold=True), Run("d", italic=True), Run("e", bold=True, italic=True)]` → `"a&lt;b<strong>c</strong><em>d</em><strong><em>e</em></strong>"`.

  `block_to_html` para cada tipo:

  - un `heading` de nivel 6 produce `<h4 id=...>`;
  - una figura con leyenda contiene `<figcaption>`;
  - una tabla con `"x\ny"` contiene `x<br/>y`.

  `render_blocks`:

  - 3 `list_item` seguidos generan un solo `<ul>` con 3 `<li>`.

  `chapter_files` con `max_bytes=2_000` y un capítulo de 30 párrafos de 100 caracteres:

  - más de 1 archivo, con nombres `c0001.xhtml`, `c0001-2.xhtml`…;
  - ninguno supera 2 000 bytes (cuerpo + 600);
  - los anchors aparecen en el archivo correcto.

  `build_toc`:

  - hrefs con `#anchor`;
  - con títulos de nivel 2 y 3, los hijos son solo los de nivel 2;
  - un capítulo sin nivel 2 lleva como hijos los títulos de nivel 3 (no los de 4);
  - un capítulo sin subtítulos no tiene hijos.

  `convert_reflow` sobre `make_text_pdf(with_figure=True)`, con `Options(jobs=1, box_width=600, box_height=800)`:

  - `assert_epub_structure` pasa;
  - `nav_links` tiene 3 capítulos (`"Capítulo 1"`, `"Capítulo 2"` y `"Capítulo 3"`), cada uno con 2 hijos `"Sección c.s"`;
  - `body_text` no contiene `"MI LIBRO DE PRUEBA"`;
  - hay exactamente 12 elementos `<p>` (3 capítulos × 2 secciones × 2 párrafos) cuyo texto, con los espacios normalizados, es igual a `" ".join(PARAGRAPH.split())`. Así se comprueba que no se cortaron ni se unieron párrafos;
  - hay una `<figure>` con un `<figcaption>` cuyo texto (`"".join(figcaption.itertext())`) es `"Figura 1: prueba"`. La leyenda está en Times-Italic, así que su contenido va dentro de `<em>`;
  - la portada es el primer elemento del spine.

  `convert_reflow` con `outline=True`:

  - los capítulos salen de los marcadores;
  - las secciones quedan como hijos;
  - con marcadores renombrados a `"Parte A"`, `"Parte B"` y `"Parte C"` (distintos del texto), los capítulos llevan esos títulos y sus hijos son `"Capítulo 1"`, `"Capítulo 2"` y `"Capítulo 3"`.

  `convert_reflow` con la misma imagen en 2 páginas (no es decorativa): el manifiesto tiene un solo recurso de figura y los dos `<img>` apuntan a él.

  `convert_reflow` sobre un PDF sin texto (una página vectorial: `page.draw_rect(...)`):

  - lanza `Pdf2EpubError` con el texto "--layout fixed".

  CLI:

  - `main([texto.pdf, "-o", out, "--no-validate", "--jobs", "1"])` devuelve 0 y stdout contiene `fluido`;
  - con `--layout fixed`, el mismo PDF produce un EPUB fijo.

  `@pytest.mark.epubcheck`:

  - el EPUB fluido de los casos anteriores pasa epubcheck con 0 errores y 0 avisos.

  **Verificación:** `uv run pytest -q` y `uv run ruff format --check src tests && uv run ruff check src tests`.

- [x] 16. Pruebas con muestras reales, README y rendimiento

  **Depende de:** 15. **Referencias:** §8, §11, `requirements.md` R2.4 y R4.3.

  **Archivos:** `tests/test_samples.py`, `README.md`, y ajustes de constantes en `reflow/extract.py` (`MAX_REFLOW_JOBS`) si la medición lo justifica.

  **Pruebas (`tests/test_samples.py`, todas con `pytestmark = pytest.mark.samples` y `skip` si no existe `SAMPLES_DIR`):**

  - Para cada uno de los 17 PDFs: `decide_layout(analyze(doc, muestra))` es `"reflow"` para `haloencyclopedia.pdf` y `"fixed"` para el resto.
  - `halo_escalationvolume1.pdf` con `--pages 1-8` y el perfil por defecto:
    - 8 páginas;
    - cada JPEG ≤ 1264×1680;
    - epubcheck OK (si está disponible).
  - `haloencyclopedia.pdf` con `pages_spec="93"`:
    - `body_text` contiene `"BATTLE FOR EARTH"` dentro de un `<h1>` o `<h2>`;
    - no contiene `"T H E D E F I N I T I V E"`;
    - `"Shortly after their return"` aparece antes que `"all who had left the Covenant"`;
    - epubcheck OK.
  - `haloencyclopedia.pdf` con `pages_spec="89-130"`:
    - al menos 2 capítulos en el nav;
    - epubcheck OK;
    - el tiempo de conversión se imprime (`print`) para el informe.

  **README.md** (en español):

  - Qué hace.
  - Requisitos e instalación (`uv sync` y `bash scripts/install_epubcheck.sh`; Java del sistema opcional con `sudo apt install -y default-jre-headless`).
  - Uso con ejemplos: un archivo, una carpeta, `--profile`, `--pages`, `--layout`, `--inspect`.
  - Tabla de perfiles.
  - Cómo elige el modo.
  - Consejos para Kindle: Send to Kindle admite 200 MB por la web o la app y 50 MB por correo; los cómics se ven mejor enviados como EPUB fijo.
  - Consejos para Calibre 4.23 (la versión del usuario): el visor trata el EPUB fijo como fluido, pero el CSS de §7.2 ajusta cada página a la ventana; para leer cómics en el Kindle, mejor enviar el EPUB directamente con Send to Kindle que convertirlo con Calibre.
  - Limitaciones (lo de "Fuera de alcance").

  **Medición** (el coordinador la anota en el informe):

  - `time uv run pdf2epub Halo/haloencyclopedia.pdf -o salida/ --overwrite` con `MAX_REFLOW_JOBS` en 2, 3 y 4; se elige el más rápido que no agote la memoria (vigilar con `free -h`).
  - Tiempo y tamaño de la conversión completa de `Halo/` en modo automático.

  **Verificación:** `uv run pytest -q` y `uv run pytest -q -m samples`.

  **Hito 2 (el coordinador con el usuario):**

  - Entregar la enciclopedia completa en modo fluido y el lote completo de `Halo/`.
  - El usuario revisa en Calibre y Kindle y se anotan los ajustes para una v2.
