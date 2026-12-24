# Requisitos: pdf2epub

## Introducción

`pdf2epub` es una herramienta de línea de comandos (CLI) en Python que convierte PDFs a EPUB 3 para leerlos en Calibre y en Kindle. Es un proyecto personal que se ejecuta en WSL2 (Ubuntu 24.04).

Lectores de destino, confirmados por el usuario:

- **Kindle Paperwhite de última generación** (13.ª generación, 2026): pantalla de tinta electrónica en blanco y negro de 7", 1264×1680 píxeles, 300 ppi. Es el perfil por defecto (`kindle-pw`).
- **Calibre 4.23** instalado en Windows. El usuario **no** lo va a actualizar: todo EPUB debe abrirse en esa versión.
- **Envío al Kindle:** con Send to Kindle desde la web, que admite hasta 200 MB por archivo. Es el motivo del límite por defecto de `--max-part-mb`.

Un EPUB fijo de prueba con las 12 primeras páginas de `halo_escalationvolume1.pdf`, hecho con las plantillas de `design.md` §7, se abrió correctamente.

Las muestras reales están en `Halo/` (17 PDFs, unos 10 GB). Todas están generadas con InDesign y ninguna tiene cifrado, marcadores (índice del PDF) ni capa de OCR:

- 14 cómics (páginas de 477×734 pt), contando la novela gráfica. El arte ocupa la página completa; en 7 de ellos los globos de diálogo son texto real del PDF superpuesto al arte.
- 1 libro de arte (`theartofhaloinfinite.pdf`).
- 1 libro "making of" con mucha imagen y poco texto (`themakingofhalotheserieshopeheroismhumanity.pdf`).
- 1 enciclopedia con mucho texto a dos columnas, imágenes, encabezados y pies de página (`haloencyclopedia.pdf`, 496 páginas, 2 GB).

La herramienta produce dos tipos de EPUB:

- **Fijo** (fixed-layout): cada página del PDF se convierte en una imagen. Sirve para cómics, arte y maquetación compleja.
- **Fluido** (reflowable): el texto se extrae y se adapta a la pantalla. Sirve para libros donde domina el texto.

## Glosario

- **Página seleccionada**: página del PDF incluida en la conversión (todas, o las indicadas con `--pages`).
- **Perfil**: caja máxima en píxeles (ancho × alto) para las imágenes de página. Por defecto `kindle-pw` (1264×1680).
- **Parte**: cada uno de los EPUB en que se divide un libro fijo para no superar el tamaño máximo.
- **epubcheck**: validador oficial de EPUB del W3C (versión 5.4.0).

## Requisitos

### Requisito 1: Entradas y lotes

**Historia:** Como usuario, quiero convertir uno o varios PDFs, o carpetas completas, con un solo comando.

1. CUANDO el usuario pase rutas de archivos PDF o de carpetas, la CLI DEBE procesar cada PDF. En una carpeta procesa los archivos `*.pdf` (sin distinguir mayúsculas) del primer nivel en orden alfabético; con `--recursive`, también los de subcarpetas.
2. SI una ruta no existe o no es un PDF, ENTONCES la CLI DEBE informar el error y seguir con las demás.
3. SI un PDF está dañado, ENTONCES la CLI DEBE informar que "no es un PDF válido o está dañado" y seguir.
4. SI un PDF pide contraseña para abrirse, ENTONCES la CLI DEBE informar que "está protegido con contraseña" y seguir.
5. SI el EPUB de salida ya existe y no se pasó `--overwrite`, ENTONCES la CLI DEBE omitir ese PDF e informarlo. Omitir no cuenta como error.
6. La CLI DEBE terminar con código 0 si todos los PDFs se convirtieron u omitieron, 1 si alguno falló, 2 si los argumentos son inválidos y 130 si el usuario cancela con Ctrl+C.

### Requisito 2: Elección del modo

**Historia:** Como usuario, quiero que la herramienta elija sola entre EPUB fijo y fluido, y poder forzar uno de los dos.

1. CUANDO se use `--layout auto` (por defecto), el sistema DEBE calcular estadísticas sobre un máximo de 40 páginas repartidas uniformemente entre las seleccionadas y elegir el modo con la regla de `design.md` §6.1.
2. CUANDO se use `--layout fixed` o `--layout reflow`, el sistema DEBE usar ese modo.
3. CUANDO se use `--inspect`, la CLI DEBE mostrar las estadísticas, los metadatos deducidos y el modo elegido sin escribir archivos.
4. Con las muestras de `Halo/`, la regla DEBE elegir fluido para `haloencyclopedia.pdf` y fijo para los otros 16 PDFs.

### Requisito 3: EPUB fijo

**Historia:** Como lector de cómics, quiero que cada página se vea completa y nítida en Kindle y en Calibre.

1. Cada página seleccionada DEBE convertirse en un JPEG renderizado con MuPDF (incluye arte, texto y vectores) que quepa en la caja del perfil, conservando la proporción.
2. El EPUB DEBE ser EPUB 3 `pre-paginated` e incluir los metadatos de Kindle para cómics de `design.md` §7.3.
3. Cada página DEBE tener su propio XHTML con un `viewport` igual al tamaño de su imagen.
4. CUANDO el tamaño estimado supere el máximo (`--max-part-mb`, 200 por defecto; 0 desactiva la división), el sistema DEBE dividir el libro en partes de tamaño parecido, sin que ninguna supere el máximo.
5. La primera página seleccionada DEBE ser la portada (`cover-image`) de todas las partes.
6. SI el PDF tiene marcadores, ENTONCES el índice DEBE incluirlos (hasta 2 niveles). SI no los tiene, ENTONCES el índice DEBE tener "Portada" e "Inicio" en la parte 1, y "Parte N de M" en las demás.
7. El renderizado DEBE hacerse en paralelo con `--jobs` procesos.
8. `--grayscale` DEBE producir JPEG en escala de grises y `--quality` DEBE fijar la calidad JPEG (40–95, 85 por defecto).

### Requisito 4: EPUB fluido

**Historia:** Como lector de libros con mucho texto, quiero leerlos en Kindle con el tamaño de letra que elija.

1. El texto DEBE extraerse con PyMuPDF Layout (`pymupdf4llm.to_json`), sin OCR.
2. Los bloques clasificados como `page-header` y `page-footer` NO DEBEN aparecer en el EPUB.
3. El orden de lectura DEBE seguir las columnas (`design.md` §6.4). En la página 93 de la enciclopedia, el texto "Shortly after their return" DEBE aparecer antes que "all who had left the Covenant".
4. Las líneas DEBEN unirse en párrafos. Las palabras cortadas con guion al final de línea DEBEN repararse, las negritas y cursivas DEBEN conservarse y los párrafos partidos entre columnas o páginas DEBEN unirse.
5. Los títulos DEBEN clasificarse en niveles según el tamaño de letra en todo el documento. El libro DEBE dividirse en capítulos y el índice DEBE tener hasta 2 niveles.
6. Las imágenes DEBEN incluirse como JPEG (lado mayor ≤ ancho del perfil) dentro de `<figure>`, con su leyenda en `<figcaption>` cuando exista.
7. Las tablas DEBEN incluirse como tablas HTML y los elementos de lista como `<ul>`.
8. La primera página seleccionada DEBE incluirse como portada.
9. Ningún XHTML DEBE superar 250 000 bytes, salvo que un único bloque ya los supere.
10. SI el EPUB fluido supera el tamaño máximo, ENTONCES la CLI DEBE avisarlo (no se divide en v1).

### Requisito 5: Metadatos

1. Título: el de `--title`; si no hay, el de los metadatos del PDF cuando sea útil; si no, uno derivado del nombre del archivo.
2. Autores: los de `--author` (repetible); si no hay, el autor de los metadatos del PDF.
3. Idioma: el de `--language`; si no hay, el detectado (es/en) en el texto de muestra; si no, `en`.
4. El identificador DEBE ser un `urn:uuid` determinista derivado del contenido del PDF, distinto en cada parte.
5. En libros divididos, el título de cada parte DEBE terminar en " (parte N de M)".

### Requisito 6: Validación

1. CUANDO Java y epubcheck estén disponibles y no se pase `--no-validate`, el sistema DEBE validar cada EPUB y mostrar el número de errores y avisos.
2. SI epubcheck encuentra errores, ENTONCES ese PDF DEBE contar como fallido (código 1), pero el EPUB se conserva.
3. SI epubcheck no está disponible, ENTONCES la CLI DEBE avisarlo una sola vez y continuar sin validar.

### Requisito 7: Mensajes y progreso

1. Durante la conversión, la CLI DEBE mostrar en stderr el progreso por páginas.
2. Al final, la CLI DEBE mostrar en stdout un resumen por PDF: estado, modo, número de archivos, tamaño y tiempo.
3. Los mensajes de la herramienta y la descripción de cada opción DEBEN estar en español. Los rótulos automáticos de argparse (`usage:`, `options:`, `-h, --help`, `error:`) pueden quedar en inglés.

### Requisito 8: Calidad

1. Las pruebas unitarias NO DEBEN depender de `Halo/`; usan PDFs sintéticos generados durante las pruebas.
2. Las pruebas con muestras reales llevan el marcador `samples` y no se ejecutan por defecto.
3. Todo EPUB generado en las pruebas DEBE pasar epubcheck sin errores ni avisos cuando esté disponible (marcador `epubcheck`).
4. `uv run ruff check src tests` y `uv run ruff format --check src tests` DEBEN pasar.

## Fuera de alcance (v1)

- OCR y libros escaneados (ninguna muestra lo necesita).
- Manga de derecha a izquierda, Panel View de Kindle y separación de páginas dobles.
- Kobo (kepub), interfaz gráfica, fórmulas como MathML y enlaces de notas al pie.
- División en partes de los EPUB fluidos.
