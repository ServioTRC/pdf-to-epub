# pdf2epub

CLI en Python que convierte PDFs a EPUB 3, pensada para cómics, libros de arte y libros de texto,
y para leerlos en Calibre y en Kindle.

## Qué hace

`pdf2epub` convierte uno o varios PDFs (o carpetas enteras) en EPUB 3. Produce dos tipos de libro:

- **Fijo** (maquetación fija): cada página del PDF se renderiza como una imagen completa.
  Pensado para cómics, novelas gráficas y libros de arte, donde la composición de la página
  importa tanto como el texto.
- **Fluido** (reflowable): el texto se extrae, se reconstruye en párrafos y capítulos, y se
  adapta al tamaño de letra del lector. Pensado para libros de texto corrido.

La herramienta elige el modo sola a partir de cuánta imagen y cuánto texto tiene el PDF, pero se
puede forzar con `--layout`. El EPUB fijo incluye los metadatos que usa Kindle para cómics
(maquetación fija, resolución original, sin márgenes) y, si hace falta, se divide en varias partes
para no superar el límite de tamaño de Send to Kindle.

## Requisitos e instalación

- Python 3.12 y [`uv`](https://docs.astral.sh/uv/).
- Java, para validar los EPUB con epubcheck (opcional pero recomendable). Si no hay Java en el
  sistema, se puede instalar uno portátil junto con epubcheck; en Ubuntu/WSL2 también sirve:
  ```bash
  sudo apt install -y default-jre-headless
  ```

Instalación, desde la raíz del proyecto:

```bash
uv sync
bash scripts/install_epubcheck.sh   # instala epubcheck y, si falta Java, un JRE portátil
```

A partir de aquí, todos los comandos se ejecutan con `uv run`.

## Uso

Convertir un solo PDF (el EPUB se escribe junto al PDF, salvo que se indique `-o`):

```bash
uv run pdf2epub Halo/halo_escalationvolume1.pdf -o salida/
```

Convertir todos los PDF de una carpeta (no entra en subcarpetas salvo que se pida):

```bash
uv run pdf2epub Halo/ -o salida/
uv run pdf2epub Halo/ -o salida/ --recursive
```

Elegir el perfil del lector de destino (por defecto, `kindle-pw`, el Paperwhite):

```bash
uv run pdf2epub libro.pdf --profile kindle-scribe -o salida/
```

Convertir solo algunas páginas (útil para probar antes de convertir el libro completo):

```bash
uv run pdf2epub libro.pdf --pages "1-12" -o salida/
uv run pdf2epub libro.pdf --pages "1-10,15" -o salida/
```

Forzar el modo en vez de dejar que lo decida la herramienta:

```bash
uv run pdf2epub libro.pdf --layout fixed -o salida/
uv run pdf2epub libro.pdf --layout reflow -o salida/
```

Analizar un PDF sin convertirlo, para ver qué modo elegiría y con qué estadísticas:

```bash
uv run pdf2epub libro.pdf --inspect
```

El resto de las opciones (calidad JPEG, escala de grises, tamaño máximo por EPUB, título, autor,
idioma, número de procesos, sobrescritura, validación, etc.) están en `uv run pdf2epub --help`.

## Perfiles

| Perfil | Tamaño máximo | Pensado para |
|---|---|---|
| `kindle-basic` | 1072×1448 | Kindle básico |
| `kindle-pw` (por defecto) | 1264×1680 | Paperwhite 12.ª y 13.ª generación y Colorsoft |
| `kindle-scribe` | 1860×2480 | Kindle Scribe |
| `tablet` | 1600×2560 | tabletas y PC |

`--size ANCHOxALTO` sustituye al perfil si se necesita un tamaño concreto.

## Cómo elige el modo

Con `--layout auto` (el valor por defecto), `pdf2epub` toma una muestra de hasta 40 páginas
repartidas por todo el documento y mide, sobre esa muestra, qué fracción de páginas es
prácticamente una sola imagen a página completa, qué fracción tiene imágenes grandes y cuánto
texto hay por pulgada cuadrada. Con esos tres datos decide entre fijo y fluido. En la práctica:
un cómic o un libro de arte, donde casi toda página es una ilustración, sale como fijo; un libro
con mucho texto corrido sale como fluido. De las 17 muestras de prueba del proyecto, solo la
enciclopedia (texto a dos columnas con pocas imágenes) sale como fluido; los 16 cómics y libros
de arte e imagen salen como fijo.

`--inspect` muestra las estadísticas y el modo elegido sin escribir ningún archivo, para
comprobarlo antes de convertir un libro grande.

## Consejos para Kindle

- Send to Kindle admite hasta 200 MB por archivo desde la web o la app, y 50 MB por correo. Por
  eso el EPUB fijo se divide en partes (`--max-part-mb`, 200 MB por defecto; nombradas
  `libro_parte1de2.epub`, `libro_parte2de2.epub`...) cuando hace falta. El EPUB fluido no se
  divide: si queda por encima del límite, la herramienta solo lo avisa.
- Para cómics y novelas gráficas, mejor enviar el EPUB fijo directamente con Send to Kindle que
  convertirlo antes con otra herramienta: ya trae los metadatos de maquetación fija que Kindle
  necesita para mostrarlo a pantalla completa, sin márgenes y con las páginas pares e impares
  emparejadas como en el libro impreso.

Algunas medidas de referencia con el Paperwhite (perfil `kindle-pw`, calidad JPEG por defecto):
un cómic de 147 páginas tarda unos 35 s y pesa unos 60 MB; un libro de arte de 208 páginas, unos
3 min y 53 MB; un cómic de 420 páginas (que se divide en 2 partes), unos 161 MB en total. En modo
fluido, la enciclopedia completa (496 páginas) tarda unos 5,5 min y pesa unos 96 MB. El modo
fluido usa como mucho 3 procesos aunque `--jobs` pida más, porque cada uno carga el modelo de
análisis de páginas y con más procesos no va más rápido.

## Consejos para Calibre 4.23

Calibre 4.23 (la versión de destino de este proyecto) no distingue bien el EPUB de maquetación
fija: lo trata como un libro fluido normal. Aun así, el EPUB fijo que genera `pdf2epub` incluye
una hoja de estilos que ajusta cada página a la ventana del lector, así que se ve razonablemente
bien; ya se probó con cómics reales en esa versión de Calibre y en el Paperwhite del usuario, y
el resultado fue correcto en los dos. Para leer cómics en el Kindle, en todo caso, es mejor
enviar el EPUB directamente con Send to Kindle que convertirlo primero con Calibre a AZW3: Amazon
convierte el EPUB en sus servidores y no hace falta pasar por Calibre.

## Metadatos

Si el PDF no trae título útil en sus metadatos (o no trae ninguno), el título del libro se deriva
del nombre del archivo. Para fijarlo a mano, o para poner autor e idioma, están `--title`,
`--author` (se puede repetir) y `--language`.

## Limitaciones (fuera de alcance en esta versión)

- No hace OCR: si el PDF tiene páginas escaneadas sin texto, el modo fluido no encontrará texto
  que extraer.
- No soporta manga de derecha a izquierda, Panel View de Kindle ni separar páginas dobles en dos.
- No genera kepub para Kobo, no tiene interfaz gráfica, no convierte fórmulas a MathML y no crea
  enlaces de ida y vuelta para las notas al pie.
- El EPUB fluido no se divide en partes, aunque supere el tamaño máximo (solo se avisa).

## Más información

El contexto completo del proyecto (requisitos, diseño técnico y plan de implementación) está en
`.kiro/specs/pdf-to-epub/`.
