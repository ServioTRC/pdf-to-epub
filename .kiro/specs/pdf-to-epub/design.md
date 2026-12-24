# Diseño técnico: pdf2epub

Este documento es la referencia para implementar `pdf2epub`. Las tareas de `tasks.md` citan sus secciones con §. Si una tarea necesita algo que no está aquí, quien implementa debe preguntar al coordinador en lugar de inventarlo.

## 1. Hallazgos que justifican el diseño

Todos se comprobaron con PyMuPDF 2.3 sobre las muestras de `Halo/` antes de escribir este documento.

1. **No hace falta OCR.** Ningún PDF tiene páginas escaneadas ni texto invisible.
2. **Cómics: se renderiza la página completa.** Cada página tiene una imagen grande, decenas de imágenes pequeñas superpuestas, vectores y, en 7 volúmenes, texto real en los globos. Extraer solo la imagen de fondo perdería los globos.
3. **Coste del modo fijo.** Renderizar una página de cómic a 1264×1680 tarda de 0,1 a 2 s (algunas portadas, hasta 10 s). En JPEG calidad 85 ocupa de 350 a 480 KB en color; la escala de grises solo ahorra un 10–15 %. Un cómic de 150 páginas pesa unos 60 MB y la Legacy Collection (420 páginas), unos 170 MB.
4. **Límites de Send to Kindle:** 200 MB por archivo desde la web o la app; 50 MB por correo.
5. **PyMuPDF 2.3 incluye PyMuPDF Layout.** `pymupdf4llm.to_json()` clasifica cada caja de la página como `text`, `section-header`, `title`, `page-header`, `page-footer`, `picture`, `table`, `caption`, `list-item`, `footnote` o `formula`. En la enciclopedia detecta bien encabezados, pies y títulos, pero hay que corregir cuatro cosas:
   - **El orden de las cajas no respeta las columnas**: lee por bandas horizontales. El orden lo calculamos nosotros (§6.4).
   - **`header_level` es relativo a cada página**: el mismo título de 10 pt aparece como nivel 1 en una página y nivel 3 en otra. Los niveles se calculan por tamaño de letra en todo el documento (§6.8).
   - **`flags` de los spans**: 2 = cursiva, 16 = negrita, 4 = serif (constantes `pymupdf.TEXT_FONT_*`). La documentación del JSON de PyMuPDF dice otra cosa y está equivocada.
   - **Spans de una misma línea separados por un hueco se pegan sin espacio** ("Heavy MachineryENTERED SERVICE"). Hay que insertar un espacio según el hueco (§6.5).
6. **Velocidad del modo fluido:** de 0,6 a 2,7 s por página, así que se paraleliza por bloques de páginas.
7. **Metadatos para Kindle.** Se incluyen tal cual los metadatos de cómic fijo que usa KCC (Kindle Comic Converter) y que documenta KDP: `fixed-layout`, `original-resolution`, `book-type=comic`, etc. (§7.3).
8. **Plantillas validadas.** Las de §7 pasaron epubcheck 5.4.0 con 0 errores y 0 avisos. Calibre 4.23 (instalado en Windows) convirtió el EPUB fijo a AZW3 sin errores.
9. **Regla de decisión calibrada (§6.1).** Clasifica correctamente las 17 muestras; los valores medidos están en la tabla de §6.1.

## 2. Entorno y reglas de trabajo

| Elemento | Valor |
|---|---|
| Sistema | WSL2, Ubuntu 24.04, 12 núcleos, 7,7 GB de RAM |
| Raíz del proyecto | `/mnt/q/Documents/Programas/pdf-to-epub` (disco de Windows: lento con muchos archivos pequeños) |
| Python | 3.12 del sistema, gestionado con `uv` 0.14 (`~/.local/bin/uv`) |
| Entorno virtual | `~/.venvs/pdf-to-epub` (disco Linux), enlazado como `.venv` en la raíz |
| Temporales | módulo `tempfile` (crea en `/tmp`, disco Linux) |
| epubcheck | `~/.local/share/pdf2epub/epubcheck/epubcheck.jar` (5.4.0) |
| Java | `java` del PATH; si no hay, `~/.local/share/pdf2epub/jre/bin/java` (portátil) |
| Calibre (Windows) | `/mnt/c/Program Files/Calibre2/ebook-convert.exe` (4.23). Es la versión de destino: el usuario no la actualizará |
| Kindle del usuario | Paperwhite 13.ª generación (2026): 1264×1680, 300 ppi, tinta electrónica en blanco y negro |
| Envío al Kindle | Send to Kindle desde la web: máximo 200 MB por archivo (de ahí `DEFAULT_MAX_PART_MB = 200`) |

Comandos habituales (siempre desde la raíz del proyecto):

```bash
uv sync                                  # instala dependencias en .venv
uv run pytest -q                         # pruebas (excluye las de Halo/)
uv run pytest -q -m samples              # pruebas con Halo/ (lentas)
uv run ruff format src tests
uv run ruff check src tests
uv run pdf2epub --help
bash scripts/install_epubcheck.sh        # una vez: epubcheck y, si falta, Java portátil
```

Reglas para quien implementa:

1. Ejecuta todo con `uv run` desde la raíz. No uses `pip` ni crees otros entornos.
2. No modifiques `pyproject.toml` salvo que la tarea lo pida.
3. Formatea y revisa solo los archivos que tocaste: `uv run ruff format <archivos>` y `uv run ruff check <archivos>`. Puede haber otras tareas trabajando en paralelo.
4. No hagas `git commit`. El coordinador revisa y confirma los cambios.
5. No leas `Halo/` salvo en pruebas marcadas `samples`, y nunca lo añadas a git.
6. Los identificadores van en inglés; los docstrings, comentarios y mensajes al usuario, en español.
7. Cada módulo empieza con `from __future__ import annotations`. Todas las funciones públicas llevan anotaciones de tipo.
8. Usa `@dataclass` (con `frozen=True` donde este documento lo indique) para las estructuras de datos.
9. Importa PyMuPDF como `import pymupdf` (nunca `import fitz`).
10. No cambies firmas públicas de este documento. Si crees que hace falta, pregunta.

## 3. Estructura del proyecto

```
pdf-to-epub/
├── .gitignore
├── .python-version
├── pyproject.toml
├── uv.lock                     (lo genera uv; se versiona)
├── README.md
├── .kiro/specs/pdf-to-epub/    (requirements.md, design.md, tasks.md)
├── Halo/                       (muestras; ignorado por git)
├── scripts/
│   ├── install_epubcheck.sh
│   └── calibre_smoke.sh
├── src/pdf2epub/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py
│   ├── options.py
│   ├── errors.py
│   ├── progress.py
│   ├── pdfinfo.py
│   ├── metadata.py
│   ├── imaging.py
│   ├── validate.py
│   ├── epub/
│   │   ├── __init__.py
│   │   ├── xmlutil.py
│   │   ├── model.py
│   │   ├── templates.py
│   │   └── writer.py
│   ├── fixed/
│   │   ├── __init__.py
│   │   ├── split.py
│   │   └── pipeline.py
│   └── reflow/
│       ├── __init__.py
│       ├── ir.py
│       ├── text.py
│       ├── order.py
│       ├── extract.py
│       ├── structure.py
│       ├── render.py
│       └── pipeline.py
└── tests/
    ├── conftest.py
    ├── pdf_factory.py
    ├── epub_asserts.py
    ├── epub_samples.py
    └── test_*.py
```

Los `__init__.py` de `epub/`, `fixed/` y `reflow/` quedan vacíos. `tests/` no tiene `__init__.py`; las pruebas importan los auxiliares con `from pdf_factory import ...` y `from epub_asserts import ...` (pytest añade `tests/` a `sys.path`).

## 4. Archivos de configuración

### 4.1 `pyproject.toml`

```toml
[project]
name = "pdf2epub"
version = "0.1.0"
description = "Convierte PDFs (cómics, libros de arte y libros de texto) a EPUB 3 para Calibre y Kindle."
readme = "README.md"
requires-python = ">=3.12"
dependencies = [
    "pymupdf>=2.3,<2.4",
    "pillow>=12.0,<14",
]

[project.scripts]
pdf2epub = "pdf2epub.cli:main"

[dependency-groups]
dev = [
    "pytest>=9.0",
    "ruff>=0.17",
]

[build-system]
requires = ["uv_build>=0.14.0,<0.15.0"]
build-backend = "uv_build"

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-ra -m 'not samples'"
markers = [
    "epubcheck: necesita Java y epubcheck; se omite si no están",
    "samples: usa los PDFs reales de Halo/; lento; ejecutar con -m samples",
]

[tool.ruff]
line-length = 100
target-version = "py312"
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E", "F", "W", "I", "B", "UP", "SIM"]
```

`pymupdf` 2.3 instala también `pymupdf4llm`, `pymupdf_layout`, `onnxruntime` y `numpy`. `pymupdf4llm` exige la misma versión exacta que `pymupdf`; `uv.lock` lo garantiza.

### 4.2 `.gitignore`

```
# Muestras y salidas
/Halo/
/pruebas/
/salida/
*.epub
*.azw3
*.epub.tmp

# Python
__pycache__/
*.py[cod]
.venv
.pytest_cache/
.ruff_cache/
dist/
build/
*.egg-info/
```

### 4.3 `.python-version`

```
3.12
```

### 4.4 `scripts/install_epubcheck.sh`

```bash
#!/usr/bin/env bash
# Instala epubcheck 5.4.0 (y Java portátil si no hay `java`) en ~/.local/share/pdf2epub. No usa sudo.
set -euo pipefail
EPUBCHECK_VERSION="5.4.0"
DEST="${HOME}/.local/share/pdf2epub"
mkdir -p "${DEST}"
cd "${DEST}"

if [ ! -f "epubcheck-${EPUBCHECK_VERSION}/epubcheck.jar" ]; then
  echo "Descargando epubcheck ${EPUBCHECK_VERSION}..."
  curl -fsSL -o epubcheck.zip \
    "https://github.com/w3c/epubcheck/releases/download/v${EPUBCHECK_VERSION}/epubcheck-${EPUBCHECK_VERSION}.zip"
  unzip -q -o epubcheck.zip
  rm -f epubcheck.zip
fi
ln -sfn "epubcheck-${EPUBCHECK_VERSION}" epubcheck

if command -v java >/dev/null 2>&1; then
  echo "Java del sistema: $(command -v java)"
elif [ -x "${DEST}/jre/bin/java" ]; then
  echo "Java portátil ya instalado: ${DEST}/jre/bin/java"
else
  echo "Descargando Java 21 portátil (Temurin)..."
  curl -fsSL -o jre.tar.gz \
    "https://api.adoptium.net/v3/binary/latest/21/ga/linux/x64/jre/hotspot/normal/eclipse"
  mkdir -p jre
  tar -xzf jre.tar.gz -C jre --strip-components=1
  rm -f jre.tar.gz
fi
echo "epubcheck listo: ${DEST}/epubcheck/epubcheck.jar"
```

### 4.5 `scripts/calibre_smoke.sh`

```bash
#!/usr/bin/env bash
# Convierte un EPUB a AZW3 con el Calibre de Windows para comprobar que Calibre lo acepta.
# Uso: bash scripts/calibre_smoke.sh /mnt/q/ruta/libro.epub   (el EPUB debe estar en un disco de Windows)
set -euo pipefail
CALIBRE="/mnt/c/Program Files/Calibre2/ebook-convert.exe"
in="$1"
cd "$(dirname "$in")"
name="$(basename "$in")"
"$CALIBRE" "$name" "${name%.epub}.azw3"
echo "Calibre generó: $(dirname "$in")/${name%.epub}.azw3"
```

## 5. Módulos y contratos

Las firmas de esta sección son obligatorias. Los detalles de los algoritmos están en §6 y las plantillas en §7.

### 5.1 `__init__.py` y `__main__.py`

`src/pdf2epub/__init__.py`:

```python
"""pdf2epub: convierte PDFs a EPUB 3 para Calibre y Kindle."""

__version__ = "0.1.0"
```

`src/pdf2epub/__main__.py` (la guarda es obligatoria: los procesos `spawn` reimportan el módulo principal):

```python
from pdf2epub.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
```

### 5.2 `options.py`

```python
PROFILES: dict[str, tuple[int, int]] = {
    "kindle-basic": (1072, 1448),   # Kindle básico
    "kindle-pw": (1264, 1680),      # Paperwhite 12.ª y 13.ª gen. y Colorsoft (Kindle del usuario)
    "kindle-scribe": (1860, 2480),  # Scribe
    "tablet": (1600, 2560),         # tabletas y PC
}
DEFAULT_PROFILE = "kindle-pw"
DEFAULT_QUALITY = 85
DEFAULT_MAX_PART_MB = 200
DEFAULT_JOBS = max(1, min(6, (os.cpu_count() or 2) - 1))

LayoutChoice = Literal["auto", "fixed", "reflow"]


@dataclass(frozen=True)
class Options:
    layout: LayoutChoice = "auto"
    box_width: int = 1264
    box_height: int = 1680
    jpeg_quality: int = DEFAULT_QUALITY
    grayscale: bool = False
    max_part_bytes: int = DEFAULT_MAX_PART_MB * 1_000_000   # 0 = no dividir
    pages_spec: str | None = None
    title: str | None = None
    authors: tuple[str, ...] = ()
    language: str | None = None
    output_dir: Path | None = None
    overwrite: bool = False
    recursive: bool = False
    jobs: int = DEFAULT_JOBS
    validate: bool = True
    inspect: bool = False
    verbose: bool = False

    @property
    def reflow_image_max_side(self) -> int:
        """Lado mayor máximo de las imágenes del modo fluido."""
        return self.box_width


def parse_size(text: str) -> tuple[int, int]: ...
def resolve_pages(spec: str | None, page_count: int) -> list[int]: ...
```

`parse_size("1264x1680")` devuelve `(1264, 1680)`. Acepta `x` o `X` y espacios alrededor. Cada lado debe estar entre 200 y 6000. Si no, lanza `ValueError("Tamaño inválido: '<texto>'. Usa ANCHOxALTO, por ejemplo 1264x1680.")`.

`resolve_pages(spec, page_count)`:

- `spec is None` devuelve `list(range(page_count))`.
- `spec` es una lista separada por comas (los espacios se ignoran) de elementos con estas formas, en numeración desde 1 e inclusivos: `N`, `N-M`, `N-` (hasta la última) y `-M` (desde la primera).
- Devuelve índices desde 0, únicos y ordenados.
- En `N-M`, si `M > page_count` se recorta a `page_count`.
- Lanza `ValueError` con un mensaje en español que incluya el elemento problemático si: el elemento está mal formado, `N < 1`, `N > M`, `N > page_count`, `spec` vacío o el resultado queda vacío.

| Llamada | Resultado |
|---|---|
| `resolve_pages(None, 5)` | `[0, 1, 2, 3, 4]` |
| `resolve_pages("1-3", 10)` | `[0, 1, 2]` |
| `resolve_pages("2, 4-5", 10)` | `[1, 3, 4]` |
| `resolve_pages("8-", 10)` | `[7, 8, 9]` |
| `resolve_pages("-2", 10)` | `[0, 1]` |
| `resolve_pages("3,1-2,3", 10)` | `[0, 1, 2]` |
| `resolve_pages("5-20", 10)` | `[4, 5, 6, 7, 8, 9]` |
| `"0"`, `"a"`, `"3-1"`, `"11"` (con 10 páginas), `"1-2-3"`, `""` | `ValueError` |

### 5.3 `errors.py`

```python
class Pdf2EpubError(Exception):
    """Error esperado; el mensaje (en español) se muestra al usuario sin traza."""

class InvalidPdfError(Pdf2EpubError): ...
class EncryptedPdfError(Pdf2EpubError): ...
class EmptyPdfError(Pdf2EpubError): ...
```

### 5.4 `progress.py`

```python
class Progress:
    def __init__(self, stream: TextIO | None = None, enabled: bool = True) -> None: ...
    def start(self, label: str, total: int) -> None: ...
    def advance(self, n: int = 1) -> None: ...
    def finish(self) -> None: ...
```

- `stream` es `sys.stderr` por defecto. Con `enabled=False` no escribe nada (se usa en las pruebas).
- Formato de cada actualización: `  {label}: {done}/{total} ({pct}%)`, con `pct = done * 100 // total` (100 si `total == 0`).
- Si `stream.isatty()`: reescribe una sola línea con `\r`, como mucho cada 0,2 s y siempre al llegar a `total`. `finish()` termina la línea con `\n`.
- Si no es una terminal: `start()` escribe la línea de 0 %. Después, `advance()` escribe una línea cada vez que `pct // 10` supera el último valor escrito (es decir, al cruzar 10 %, 20 %... 100 %). `finish()` solo escribe la línea de 100 % si todavía no se escribió. Nunca se repite un porcentaje.
- `done` nunca supera `total`.

### 5.5 `pdfinfo.py`

```python
FULL_IMAGE_COVERAGE = 0.85
HEAVY_IMAGE_COVERAGE = 0.30
FULL_IMAGE_RATIO_FOR_FIXED = 0.5
TEXT_DENSITY_FOR_REFLOW = 12.0      # caracteres por pulgada cuadrada
HEAVY_RATIO_FOR_FIXED = 0.5
MIN_TEXT_DENSITY = 1.0
SAMPLE_SIZE = 40


@dataclass(frozen=True)
class PageStats:
    index: int              # índice desde 0 en el PDF
    width_pt: float
    height_pt: float
    text_chars: int         # len(page.get_text("text").strip())
    image_coverage: float   # 0..1: mayor fracción de la página cubierta por una sola imagen


@dataclass(frozen=True)
class DocStats:
    page_count: int
    sampled: tuple[PageStats, ...]
    full_image_ratio: float       # fracción de páginas con image_coverage >= 0.85
    image_heavy_ratio: float      # fracción de páginas con image_coverage >= 0.30
    median_text_density: float    # mediana de text_chars / (ancho_pt * alto_pt / 5184)
    has_outline: bool


def open_pdf(path: Path) -> pymupdf.Document: ...
def sample_indices(count: int, k: int = SAMPLE_SIZE) -> list[int]: ...
def page_stats(page: pymupdf.Page) -> PageStats: ...
def analyze(doc: pymupdf.Document, indices: Sequence[int] | None = None) -> DocStats: ...
def decide_layout(stats: DocStats) -> Literal["fixed", "reflow"]: ...
def sample_text(doc: pymupdf.Document, indices: Sequence[int], max_chars: int = 20_000) -> str: ...
def outline(doc: pymupdf.Document) -> list[tuple[int, str, int]]: ...
```

- `open_pdf`:
  - Abre con `pymupdf.open(path, filetype="pdf")`.
  - Si se lanza `pymupdf.FileDataError`, `pymupdf.EmptyFileError` o `RuntimeError`, relanza `InvalidPdfError(f"'{path.name}' no es un PDF válido o está dañado.")`.
  - Si `doc.needs_pass`, cierra y lanza `EncryptedPdfError(f"'{path.name}' está protegido con contraseña.")`.
  - Si `doc.page_count == 0`, cierra y lanza `EmptyPdfError(f"'{path.name}' no tiene páginas.")`.
- `sample_indices(count, k)`: devuelve `[]` si `count == 0` y `list(range(count))` si `count <= k`. En otro caso devuelve `sorted({round(i * (count - 1) / (k - 1)) for i in range(k)})`.
- `page_stats`:
  - `r = page.rect` y área = `r.width * r.height`.
  - Para cada `info` de `page.get_image_info()`: `b = pymupdf.Rect(info["bbox"]) & r`, ancho = `max(0, b.x1 - b.x0)`, alto = `max(0, b.y1 - b.y0)`. La cobertura es el máximo de ancho × alto / área, acotado a 1.
  - Si el área es 0, la cobertura es 0.
- `analyze`: si `indices is None`, usa `sample_indices(doc.page_count)`. Calcula las proporciones sobre las páginas analizadas (si no hay ninguna, todo vale 0). La densidad usa 5184 = 72² (puntos² por pulgada²). `has_outline = bool(doc.get_toc(simple=True))`.
- `decide_layout`: regla de §6.1.
- `sample_text`: concatena `doc[i].get_text("text")` en el orden de `indices`, separadas por `"\n"`, hasta superar `max_chars`, y recorta a `max_chars`.
- `outline`:
  - Convierte `doc.get_toc(simple=True)` (`[[nivel, título, página_desde_1], ...]`) en `[(nivel, título_limpio, índice_desde_0)]`.
  - El título limpio es `" ".join(título.split())`.
  - Descarta las entradas con título vacío o con página fuera de `1..page_count`.

### 5.6 `metadata.py`

```python
def now_utc_iso() -> str: ...                     # "2026-12-23T18:00:00Z"
def title_from_filename(stem: str) -> str: ...    # §6.14
def is_junk_title(title: str) -> bool: ...        # §6.14
def detect_language(text: str) -> str | None: ... # §6.13
def file_fingerprint(path: Path) -> str: ...
def build_meta(pdf_path: Path, pdf_metadata: dict[str, str], options: Options, sample: str) -> BookMeta: ...
def part_meta(meta: BookMeta, part: int, total: int) -> BookMeta: ...
```

`BookMeta` se define en `epub/model.py` (§5.9).

- `file_fingerprint`: SHA-256 del primer MiB del archivo más `str(tamaño_en_bytes)`, en hexadecimal.
- `build_meta`:
  - Título: `options.title.strip()` si no está vacío. Si no, el título del PDF (`pdf_metadata.get("title")` con los espacios normalizados) si no está vacío y `not is_junk_title(...)`. Si no, `title_from_filename(pdf_path.stem)`.
  - Autores: `options.authors` sin vacíos. Si no hay, `pdf_metadata.get("author")` dividido por `;`, sin espacios alrededor y sin vacíos.
  - Idioma: `options.language`; si no hay, `detect_language(sample)`; si no, `"en"`.
  - Identificador: `"urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, "pdf2epub:" + file_fingerprint(pdf_path)))`.
  - `modified = now_utc_iso()`.
- `part_meta`: devuelve `dataclasses.replace(meta, title=f"{meta.title} (parte {part} de {total})", identifier="urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, f"{meta.identifier}#parte{part}de{total}")))`.

### 5.7 `imaging.py`

```python
@dataclass(frozen=True)
class RenderedImage:
    data: bytes   # JPEG
    width: int
    height: int


def encode_jpeg(pix: pymupdf.Pixmap, quality: int) -> bytes: ...
def render_page(page: pymupdf.Page, box_w: int, box_h: int, *, grayscale: bool = False,
                quality: int = 85) -> RenderedImage: ...
def render_clip(page: pymupdf.Page, clip: pymupdf.Rect, max_side: int, *, grayscale: bool = False,
                quality: int = 85, max_dpi: int = 300) -> RenderedImage | None: ...
```

- `encode_jpeg`:
  - Usa el modo `"L"` si `pix.n == 1` y `"RGB"` si `pix.n == 3`; con otro valor lanza `ValueError`.
  - `Image.frombytes(modo, (pix.width, pix.height), pix.samples)`.
  - Guarda con `format="JPEG", quality=quality, optimize=True, progressive=False`.
- `render_page`:
  - `scale = min(box_w / page.rect.width, box_h / page.rect.height)` (también amplía páginas pequeñas).
  - `page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY if grayscale else pymupdf.csRGB, alpha=False)`.
  - El resultado cabe en la caja y un lado coincide con ella (±1 px por redondeo).
  - Lanza `ValueError` si la página tiene ancho o alto 0.
- `render_clip`:
  - Recorta `clip` con `& page.rect`. Si queda vacío o mide menos de 1 pt de ancho o de alto, devuelve `None`.
  - `zoom = min(max_side / max(clip.width, clip.height), max_dpi / 72)`.
  - `get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, colorspace=..., alpha=False)`.
  - MuPDF redondea los bordes del recorte hacia fuera y puede dar 1 px más que `max_side`. Si el lado mayor lo supera, se repite con `zoom *= (max_side - 0.5) / lado_mayor` (hasta 3 veces).
  - Si el resultado mide menos de 2 px de ancho o de alto, devuelve `None`.

### 5.8 `epub/xmlutil.py`

```python
def strip_invalid_xml_chars(text: str) -> str: ...
def escape_text(text: str) -> str: ...
def escape_attr(text: str) -> str: ...
```

- `strip_invalid_xml_chars` elimina los caracteres no permitidos en XML 1.0: todo lo que no esté en `\t \n \r`, `U+0020–U+D7FF`, `U+E000–U+FFFD` o `U+10000–U+10FFFF`.
- `escape_text` llama a `strip_invalid_xml_chars` y escapa `&`, `<` y `>`.
- `escape_attr` hace lo mismo y además escapa `"` (como `&quot;`) y `'` (como `&#39;`).

### 5.9 `epub/model.py`

```python
@dataclass(frozen=True)
class BookMeta:
    title: str
    authors: tuple[str, ...]
    language: str      # etiqueta BCP 47, p. ej. "es" o "en"
    identifier: str    # "urn:uuid:..."
    modified: str      # "AAAA-MM-DDTHH:MM:SSZ"


@dataclass(frozen=True)
class Resource:
    id: str                          # NCName: letra inicial; solo [A-Za-z0-9._-]
    href: str                        # relativo a OEBPS/, p. ej. "images/p0001.jpg"
    media_type: str
    properties: str | None = None    # p. ej. "cover-image"
    data: bytes | None = None        # contenido en memoria...
    source_path: Path | None = None  # ...o archivo en disco (exactamente uno de los dos)
    compress: bool = True            # False para JPEG


@dataclass(frozen=True)
class SpineItem:
    idref: str
    properties: str | None = None    # "page-spread-left" / "page-spread-right"
    linear: bool = True


@dataclass
class TocEntry:
    title: str
    href: str                        # p. ej. "text/c0001.xhtml#h0003"
    children: list[TocEntry] = field(default_factory=list)


@dataclass(frozen=True)
class Landmark:
    epub_type: str                   # "cover" o "bodymatter"
    title: str
    href: str


@dataclass
class EpubPackage:
    meta: BookMeta
    layout: Literal["fixed", "reflow"]
    resources: list[Resource]        # todo salvo nav.xhtml, toc.ncx y content.opf
    spine: list[SpineItem]
    toc: list[TocEntry]
    landmarks: list[Landmark]
    page_list: list[tuple[str, str]] = field(default_factory=list)   # (etiqueta, href); solo fijo
    original_resolution: tuple[int, int] | None = None               # solo fijo
    cover_image_id: str | None = None
```

Tipos MIME: `application/xhtml+xml` (XHTML), `text/css` (CSS) e `image/jpeg` (JPEG).

### 5.10 `epub/templates.py`

Contiene las plantillas de §7 como constantes y funciones:

```python
FIXED_CSS: str
REFLOW_CSS: str
def container_xml() -> str: ...
def package_opf(pkg: EpubPackage) -> str: ...
def nav_xhtml(pkg: EpubPackage) -> str: ...
def toc_ncx(pkg: EpubPackage) -> str: ...
def fixed_page_xhtml(*, title: str, lang: str, label: str, image_name: str, width: int,
                     height: int) -> str: ...
def reflow_doc_xhtml(*, title: str, lang: str, body: str) -> str: ...
def cover_body() -> str: ...
```

Todo texto variable pasa por `escape_text` y todo atributo variable por `escape_attr`. El parámetro `body` de `reflow_doc_xhtml` ya viene escapado (lo genera `reflow/render.py`).

### 5.11 `epub/writer.py`

```python
MIMETYPE = b"application/epub+zip"

def check_package(pkg: EpubPackage) -> None: ...
def write_epub(pkg: EpubPackage, out_path: Path) -> int: ...   # devuelve el tamaño en bytes
```

`check_package` lanza `ValueError` con un mensaje claro si:

- hay ids repetidos (`nav` y `ncx` están reservados);
- hay hrefs repetidos;
- una entrada de `spine` apunta a un id inexistente, o `spine` está vacío;
- `cover_image_id` no existe entre los recursos;
- `toc` o `landmarks` están vacíos;
- un `Resource` no tiene exactamente uno de `data` o `source_path`;
- el paquete es `fixed` y `original_resolution` es `None`.

`write_epub` sigue §7.1:

1. Llama a `check_package` y crea la carpeta de destino.
2. Escribe en `out_path.with_name(out_path.name + ".tmp")` con `zipfile.ZipFile(tmp, "w", allowZip64=True)`.
3. Al terminar, `os.replace(tmp, out_path)`, dentro del mismo `try`. Ante cualquier excepción, incluida `KeyboardInterrupt` o un fallo del propio renombrado, borra `tmp` y relanza.
4. Los recursos con `data` se escriben con `writestr`; los que tienen `source_path`, con `zf.write(source_path, arcname)`.

### 5.12 `validate.py`

```python
DATA_DIR = Path.home() / ".local" / "share" / "pdf2epub"


@dataclass(frozen=True)
class ValidationResult:
    fatals: int
    errors: int
    warnings: int
    messages: tuple[str, ...]      # como mucho 20, formato "ERROR(RSC-001) OEBPS/x.xhtml:12: texto"

    @property
    def ok(self) -> bool:
        return self.fatals == 0 and self.errors == 0


def find_java() -> str | None: ...
def find_epubcheck_jar() -> Path | None: ...
def epubcheck_available() -> bool: ...
def run_epubcheck(epub_path: Path, timeout: int = 900) -> ValidationResult | None: ...
```

- `find_java` busca, en este orden: la variable de entorno `PDF2EPUB_JAVA` (si apunta a un archivo), `shutil.which("java")` y `DATA_DIR / "jre/bin/java"`.
- `find_epubcheck_jar` busca la variable de entorno `PDF2EPUB_EPUBCHECK_JAR` (si apunta a un archivo) y luego `DATA_DIR / "epubcheck/epubcheck.jar"`.
- `run_epubcheck`:
  - Devuelve `None` si falta Java o el jar.
  - Ejecuta `[java, "-jar", jar, str(epub_path), "-q", "--json", "-"]` con `subprocess.run(capture_output=True, text=True, encoding="utf-8", timeout=timeout, check=False)`.
  - Analiza el JSON de stdout. `checker.nFatal`, `checker.nError` y `checker.nWarning` dan los contadores.
  - De `messages[]` usa solo las de `severity` FATAL, ERROR o WARNING. Cada una se formatea como `"{severity}({ID}) {path}[:{line}]: {message}"`, con `path` y `line` tomados de `locations[0]`; la línea solo se añade si es > 0.
  - Si se agota el tiempo, devuelve `ValidationResult(1, 0, 0, ("epubcheck superó el tiempo límite",))`.
  - Si stdout no es JSON, devuelve `ValidationResult(1, 0, 0, (f"epubcheck no devolvió un informe JSON (código {returncode}): {stderr[:300]}",))`.

Formato real de epubcheck 5.4.0 (comprobado):

```json
{"checker": {"nFatal": 0, "nError": 1, "nWarning": 0, "...": "..."},
 "messages": [{"ID": "RSC-001", "severity": "ERROR",
               "message": "File \"OEBPS/images/i0001.jpg\" could not be found.",
               "locations": [{"path": "OEBPS/images/i0001.jpg", "line": -1, "column": -1}]}]}
```

El código de salida de epubcheck es 0 sin errores y 1 con errores.

### 5.13 `fixed/split.py`

```python
def plan_parts(costs: Sequence[int], budget: int) -> list[tuple[int, int]]: ...
```

Devuelve rangos semiabiertos `(inicio, fin)` sobre las posiciones de `costs`. El algoritmo está en §6.3.

### 5.14 `fixed/pipeline.py`

```python
PART_FIXED_OVERHEAD = 16_384    # bytes por EPUB (OPF, nav, ncx, CSS, zip)
PART_PAGE_OVERHEAD = 2_048      # bytes por página (XHTML y entradas)


@dataclass(frozen=True)
class PageImage:
    index: int        # índice desde 0 en el PDF
    label: str        # page.get_label() o str(index + 1)
    filename: str     # f"p{index + 1:04d}.jpg"
    width: int
    height: int
    size: int         # bytes del JPEG


def part_output_path(out_path: Path, part: int, total: int) -> Path: ...
def render_pages(pdf_path: Path, indices: Sequence[int], img_dir: Path, options: Options,
                 progress: Progress) -> list[PageImage]: ...
def build_fixed_package(meta: BookMeta, pages: Sequence[PageImage], img_dir: Path, *, part: int,
                        parts: int, cover: PageImage,
                        outline_entries: Sequence[tuple[int, str, int]]) -> EpubPackage: ...
def convert_fixed(pdf_path: Path, out_path: Path, options: Options, meta: BookMeta,
                  progress: Progress) -> list[Path]: ...
```

**`part_output_path`**: si `total == 1` devuelve `out_path`; si no, `out_path.with_name(f"{out_path.stem}_parte{part}de{total}.epub")`.

**`render_pages`**:

- Llama a `progress.start("Renderizando páginas", len(indices))`, avanza una vez por página y llama a `progress.finish()` al terminar, también si hay un error (en un `finally`).
- Este módulo define su propia global `_WORKER_DOC: pymupdf.Document | None = None` y sus funciones de proceso (no las comparte con `reflow/extract.py`):
  - `_init_worker(pdf_path: str, ignore_sigint: bool = False) -> None`: si `ignore_sigint`, hace `signal.signal(signal.SIGINT, signal.SIG_IGN)` (solo en los procesos hijos, para que Ctrl+C lo gestione el proceso principal sin trazas de cada hijo); desactiva los mensajes de MuPDF (`pymupdf.TOOLS.mupdf_display_errors(False)` y `mupdf_display_warnings(False)`) y guarda en `_WORKER_DOC` el resultado de `pymupdf.open(pdf_path, filetype="pdf")`.
  - `_render_page_task(index, box_w, box_h, grayscale, quality, img_dir) -> PageImage`: usa `_WORKER_DOC[index]`, llama a `render_page`, escribe `img_dir / filename` y devuelve los metadatos. No devuelve los bytes, para no pasar datos grandes entre procesos. `img_dir` se pasa como `str`.
- Con `options.jobs == 1` (o una sola página) trabaja en el mismo proceso: llama a `_init_worker(str(pdf_path))`, después a `_render_page_task` para cada página, y en un `finally` cierra `_WORKER_DOC` y lo deja en `None`.
- Si no, usa `ProcessPoolExecutor(max_workers=min(options.jobs, len(indices)), mp_context=multiprocessing.get_context("spawn"), initializer=_init_worker, initargs=(str(pdf_path), True))`. Envía una tarea por página y recoge con `as_completed`. Ante cualquier excepción mientras recoge (un fallo de página o `KeyboardInterrupt`), llama a `executor.shutdown(wait=False, cancel_futures=True)` antes de relanzar, para no esperar a las páginas pendientes.
- Devuelve los `PageImage` en el orden de `indices`.
- Si falla una página, lanza `Pdf2EpubError(f"Error al renderizar la página {index + 1}: {e}")`.

**`build_fixed_package`** recibe `meta` ya ajustado a la parte. Sea `n = p.index + 1`:

- Recursos, en este orden:
  1. CSS: `Resource("css", "css/fixed.css", "text/css", data=FIXED_CSS.encode())`.
  2. Si `cover` no está en `pages` (partes 2 y siguientes): `Resource("cover-image", f"images/{cover.filename}", "image/jpeg", properties="cover-image", source_path=img_dir / cover.filename, compress=False)`.
  3. Por cada página `p`:
     - Imagen: id `"cover-image"` con `properties="cover-image"` si `p` es `cover`; si no, `f"img-p{n:04d}"`. Href `f"images/{p.filename}"`, `source_path`, `compress=False`.
     - XHTML: id `f"page-p{n:04d}"`, href `f"text/p{n:04d}.xhtml"`, con el contenido de `fixed_page_xhtml(title=meta.title, lang=meta.language, label=p.label, image_name=p.filename, width=p.width, height=p.height)` codificado en UTF-8.
- `spine`: una entrada por página, con `properties="page-spread-right"` si `n` es impar y `"page-spread-left"` si es par.
- `toc` (sin hrefs repetidos; gana el primero), donde `href(p) = f"text/p{n:04d}.xhtml"`:
  - Si `outline_entries` tiene entradas de nivel ≤ 2 cuya página está en esta parte:
    - El nivel 1 crea una entrada principal.
    - El nivel 2 es hijo de la última entrada principal; si todavía no hay ninguna, se trata como nivel 1.
    - Si la primera entrada no apunta a la primera página de la parte, se antepone "Portada" (parte 1) o `f"Parte {part} de {parts}"` (resto) apuntando a esa página.
  - Si no hay entradas de marcadores:
    - Parte 1: `[TocEntry("Portada", href(pages[0]))]`, más `TocEntry("Inicio", href(pages[1]))` si hay al menos 2 páginas.
    - Resto: `[TocEntry(f"Parte {part} de {parts}", href(pages[0]))]`.
- `landmarks`:
  - Parte 1: `Landmark("cover", "Portada", href(pages[0]))` y `Landmark("bodymatter", "Inicio", href(pages[1] if len(pages) > 1 else pages[0]))`.
  - Resto: solo `Landmark("bodymatter", "Inicio", href(pages[0]))`.
- `page_list = [(p.label, href(p)) for p in pages]`.
- `original_resolution` = (ancho máximo, alto máximo) de las páginas de la parte.
- `cover_image_id = "cover-image"` y `layout = "fixed"`.

**`convert_fixed`**:

1. Abre el PDF con `open_pdf`, obtiene `indices = resolve_pages(options.pages_spec, doc.page_count)` y `outline_entries = outline(doc)`, y cierra el documento.
2. Crea `tempfile.TemporaryDirectory(prefix="pdf2epub-")` y llama a `render_pages` con `img_dir = tmp/images`.
3. Calcula las partes:
   - Con `options.max_part_bytes == 0`, una sola parte.
   - Si no, `budget = max_part_bytes - PART_FIXED_OVERHEAD - pages[0].size` y `costs = [p.size + PART_PAGE_OVERHEAD for p in pages]`. Si `sum(costs) <= budget`, una sola parte; si no, `plan_parts(costs, budget)`.
   - Un `ValueError` de `plan_parts` se convierte en `Pdf2EpubError` con un mensaje que sugiera subir `--max-part-mb`.
4. Para cada parte `i` de `n`, construye el paquete con `part_meta(meta, i, n)` si `n > 1` y lo escribe en `part_output_path(out_path, i, n)`. Si la escritura de una parte falla (también con `KeyboardInterrupt`), borra las partes que esta llamada ya escribió y relanza: no quedan libros a medias.
5. Devuelve las rutas escritas.

### 5.15 `reflow/ir.py`

```python
BlockKind = Literal["paragraph", "heading", "label", "list_item", "caption", "note", "figure", "table"]


@dataclass
class Run:
    text: str
    bold: bool = False
    italic: bool = False


@dataclass
class Line:
    bbox: tuple[float, float, float, float]
    runs: list[Run]
    size: float                      # tamaño de letra máximo de la línea
    baseline: float | None = None    # y de la línea base (origin del span más grande); §6.6


@dataclass
class Block:
    kind: BlockKind
    page: int                        # índice desde 0 en el PDF
    bbox: tuple[float, float, float, float]
    runs: list[Run] = field(default_factory=list)
    size: float = 0.0                # ver §5.18
    level: int = 0                   # títulos: 1..4 (lo asigna structure)
    image: str | None = None         # figura: nombre de archivo, p. ej. "i0093_01.jpg"
    image_size: tuple[int, int] | None = None
    caption: list[Run] | None = None
    rows: list[list[str]] | None = None
    anchor: str | None = None        # títulos: "h0001"... (lo asigna structure)


@dataclass
class Chapter:
    title: str
    blocks: list[Block]
    generated_heading: bool          # True: render emite un <h1> con `title` al principio
    anchor: str | None = None
```

### 5.16 `reflow/text.py`

```python
TERMINAL_CHARS = frozenset(".!?…:;\"”»)]'’")
LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl",
             "\ufb05": "st", "\ufb06": "st"}
BULLETS = "•●▪◦‣∙·–—-*"

def round_half(x: float) -> float: ...                  # round(x * 2) / 2
def normalize_text(s: str) -> str: ...
def span_is_bold(span: dict) -> bool: ...
def span_is_italic(span: dict) -> bool: ...
def runs_text(runs: Sequence[Run]) -> str: ...
def merge_runs(runs: Sequence[Run]) -> list[Run]: ...
def finalize_runs(runs: Sequence[Run]) -> list[Run]: ...
def line_from_spans(spans: Sequence[dict]) -> Line | None: ...                  # §6.5
def join_lines(lines: Sequence[Sequence[Run]]) -> list[Run]: ...                # §6.6
def split_paragraphs(lines: Sequence[Line], box_x1: float) -> list[list[Line]]: ...   # §6.6
def strip_bullet(runs: Sequence[Run]) -> list[Run]: ...
```

- `normalize_text`: aplica NFC, sustituye las ligaduras de `LIGATURES` y cambia los caracteres de control (categoría Unicode `Cc`, incluidos `\t`, `\n` y `\r`) por un espacio. **No** elimina U+00AD (lo usa `join_lines`) ni junta espacios.
- `span_is_bold(span)`: verdadero si `span["flags"] & 16`, o si `span["font"]` contiene (sin distinguir mayúsculas) `bold`, `black`, `heavy`, `semibold`, `demibold`, `extrabold` o `ultrabold`.
- `span_is_italic(span)`: verdadero si `span["flags"] & 2`, si la fuente contiene `italic` u `oblique` (sin distinguir mayúsculas) o si lo que queda tras el último `-` del nombre termina en `It` (distinguiendo mayúsculas; por ejemplo `BkCdIt` o `BoldIt`).
- `runs_text`: concatena los textos.
- `merge_runs`: une los runs adyacentes con el mismo estilo y descarta los vacíos.
- `finalize_runs`, en este orden:
  1. Elimina los U+00AD que queden.
  2. En cada run, convierte cada secuencia de espacios en blanco (salvo U+00A0) en un solo espacio.
  3. Si un run empieza por espacio y el texto acumulado anterior ya termina en espacio, quita ese espacio inicial.
  4. Quita los espacios del principio del primer run y del final del último.
  5. Llama a `merge_runs`.

  Por ejemplo, `[Run("  a  "), Run(" b\u00ad", italic=True)]` da `[Run("a "), Run("b", italic=True)]`. Una lista vacía o solo con espacios devuelve `[]`.
- `strip_bullet`: si el texto empieza (tras espacios) por un carácter de `BULLETS` seguido de espacio, lo quita junto con ese espacio.

### 5.17 `reflow/order.py`

```python
WIDE_FRACTION = 0.6
COLUMN_OVERLAP = 0.3

def reading_order(boxes: Sequence[tuple[float, float, float, float]]) -> list[int]: ...  # §6.4
```

### 5.18 `reflow/extract.py`

```python
SKIP_CLASSES = frozenset({"page-header", "page-footer"})
HEADING_CLASSES = frozenset({"section-header", "title"})
IMAGE_CLASSES = frozenset({"picture", "formula"})
TEXT_KINDS = {"text": "paragraph", "list-item": "list_item", "caption": "caption", "footnote": "note"}
MIN_PICTURE_PT = 24.0
CHUNK_PAGES = 8
MAX_REFLOW_JOBS = 3


def page_to_blocks(page_json: dict, page: pymupdf.Page, img_dir: Path, *, max_side: int,
                   quality: int, grayscale: bool) -> list[Block]: ...
def extract_document(pdf_path: Path, indices: Sequence[int], img_dir: Path, options: Options,
                     progress: Progress) -> list[list[Block]]: ...
```

**`page_to_blocks`** recibe un elemento de `json.loads(pymupdf4llm.to_json(...))["pages"]` y el `Page` correspondiente. En el JSON real, `textlines` es `null` en las tablas y `[]` en las imágenes, y `table` es `null` salvo en las tablas; lee siempre con `b.get("textlines") or []` y `(b.get("table") or {}).get("extract") or []`.

1. `index = page_json["page_number"] - 1`.
2. Toma `boxes = [b for b in page_json["boxes"] if b["boxclass"] not in SKIP_CLASSES]`.
3. Recorre `boxes` en el orden de `reading_order([(b["x0"], b["y0"], b["x1"], b["y1"]) for b in boxes])`.
4. Según `boxclass`:
   - **`IMAGE_CLASSES`**: si la caja mide menos de `MIN_PICTURE_PT` de ancho o de alto, se ignora. Si no, `render_clip(page, pymupdf.Rect(bbox), max_side, ...)`; si devuelve `None`, se ignora. Si hay imagen, se escribe como `img_dir / f"i{index + 1:04d}_{k:02d}.jpg"` (`k` = 1, 2... dentro de la página) y se crea un bloque `figure` con `image` e `image_size`.
   - **`"table"`**: cada celda se limpia línea a línea, para conservar los saltos de línea: `"\n".join(p for p in (normalize_text(x).strip() for x in (c or "").split("\n")) if p)`. Se descartan las filas en las que todas las celdas quedan vacías. Si queda alguna fila, se crea un bloque `table`.
   - **Resto**:
     - `lines = [line_from_spans(tl["spans"]) for tl in (b.get("textlines") or [])]`, sin los `None`. Si no queda ninguna, se ignora la caja.
     - Si la clase está en `HEADING_CLASSES`: un bloque `heading` con `runs = finalize_runs(join_lines(...))` de todas sus líneas y `size = round_half(max(ln.size for ln in lines))`.
     - Si no, `kind = TEXT_KINDS.get(boxclass, "paragraph")` y `size` = tamaño dominante de la caja: el valor de `round_half(span["size"])` que suma más caracteres; en empate, el menor.
       - Si `kind == "paragraph"`, cada grupo de `split_paragraphs(lines, b["x1"])` es un bloque.
       - Si no, toda la caja es un bloque; los `list_item` pasan además por `strip_bullet`.
   - Los bloques con `runs` vacíos no se emiten. El `bbox` de cada bloque es el de su caja.

**`extract_document`**:

- Divide `indices` en bloques consecutivos de `CHUNK_PAGES`. Llama a `progress.start("Analizando páginas", len(indices))` y, al terminar (también si hay error, en un `finally`), a `progress.finish()`.
- Este módulo define su propia global `_WORKER_DOC` y su propio `_init_worker(pdf_path: str, ignore_sigint: bool = False)`, iguales a los de §5.14 pero independientes (no importa nada de `fixed/`). El pool usa `initargs=(str(pdf_path), True)` y, ante una excepción al recoger, `executor.shutdown(wait=False, cancel_futures=True)` antes de relanzar.
- Con `jobs = min(options.jobs, MAX_REFLOW_JOBS, número_de_bloques)`:
  - Si `jobs == 1`, trabaja en el mismo proceso: `_init_worker(str(pdf_path))`, después `_extract_chunk` para cada bloque, y en un `finally` cierra `_WORKER_DOC` y lo deja en `None`.
  - Si no, usa un `ProcessPoolExecutor` con contexto `spawn`, `initializer=_init_worker`, `initargs=(str(pdf_path), True)` y una tarea `_extract_chunk(chunk, img_dir, max_side, quality, grayscale) -> list[tuple[int, list[Block]]]` por bloque (con `img_dir` como `str`).
- `_extract_chunk` usa `_WORKER_DOC`: llama a `pymupdf4llm.to_json(_WORKER_DOC, pages=list(chunk), use_ocr=False, write_images=False, embed_images=False, show_progress=False)`, hace `json.loads` y aplica `page_to_blocks` a cada elemento de `pages`, con `_WORKER_DOC[page_number - 1]` como `Page`.
- `progress.advance(len(chunk))` por cada bloque terminado.
- Devuelve las listas de bloques en el orden de `indices`.
- Los parámetros de imagen salen de `options`: `max_side=options.reflow_image_max_side`, `quality=options.jpeg_quality` y `grayscale=options.grayscale`.

### 5.19 `reflow/structure.py`

```python
FIGURE_LIKE = frozenset({"figure", "caption", "table", "note"})
CHAPTER_MIN_COUNT = 3
PAGES_PER_FALLBACK_CHAPTER = 20


def drop_decorative_figures(blocks: list[Block], img_dir: Path, page_total: int) -> list[Block]: ...  # §6.12
def merge_paragraphs(blocks: list[Block]) -> list[Block]: ...        # §6.7
def attach_captions(blocks: list[Block]) -> list[Block]: ...         # §6.11
def assign_heading_levels(blocks: list[Block]) -> list[Block]: ...   # §6.8
def build_chapters(blocks: list[Block], outline_entries: Sequence[tuple[int, str, int]]) -> list[Chapter]: ...  # §6.9
def assign_anchors(chapters: list[Chapter]) -> None: ...
```

`assign_anchors` lleva un contador global que empieza en 1. Para cada capítulo, en orden: si `generated_heading`, le asigna `chapter.anchor = f"h{n:04d}"` e incrementa el contador. Después asigna `block.anchor = f"h{n:04d}"` a cada bloque `heading` del capítulo, en orden. Si el capítulo no tiene título generado, `chapter.anchor` es el anchor de su primer bloque.

### 5.20 `reflow/render.py`

```python
MAX_XHTML_BYTES = 250_000


@dataclass
class XhtmlFile:
    name: str            # "c0001.xhtml", "c0001-2.xhtml"... (relativo a OEBPS/text/)
    title: str
    body: str            # HTML del <body>, ya escapado
    anchors: list[str]   # ids de los títulos de este archivo, en orden


def runs_to_html(runs: Sequence[Run]) -> str: ...
def block_to_html(block: Block) -> str: ...
def render_blocks(blocks: Sequence[Block]) -> list[tuple[str, str | None]]: ...
def chapter_files(chapters: Sequence[Chapter], max_bytes: int = MAX_XHTML_BYTES) -> list[XhtmlFile]: ...
def build_toc(chapters: Sequence[Chapter], files: Sequence[XhtmlFile]) -> list[TocEntry]: ...
```

- `runs_to_html`: escapa cada run con `escape_text`. Negrita y cursiva → `<strong><em>…</em></strong>`; solo negrita → `<strong>…</strong>`; solo cursiva → `<em>…</em>`.
- `block_to_html` (no acepta `list_item`; esos los agrupa `render_blocks`):
  - `heading` → `<h{L} id="{anchor}">…</h{L}>`, con `L = min(max(level, 1), 4)`.
  - `paragraph` → `<p>…</p>`; `caption` → `<p class="caption">…</p>`; `note` → `<p class="note">…</p>`; `label` → `<p class="label">…</p>`.
  - `figure` → `<figure><img src="../images/{image}" alt=""/></figure>`; si tiene leyenda, `<figcaption>…</figcaption>` va antes de `</figure>`.
  - `table` → `<table><tbody>` con una `<tr>` por fila y una `<td>` por celda, y `</tbody></table>`. Cada celda se escapa y sus `\n` pasan a `<br/>`.
- `render_blocks`: devuelve `(fragmento, anchor)`, donde `anchor` es el del título o `None`. Una secuencia de `list_item` consecutivos genera un solo fragmento `<ul><li>…</li>…</ul>`.
- `chapter_files`, para el capítulo `k` (desde 1):
  - Los fragmentos son `<h1 id="{chapter.anchor}">{título escapado}</h1>` si `generated_heading`, seguido de `render_blocks(chapter.blocks)`.
  - Se reparten en archivos según §6.10. El primero se llama `f"c{k:04d}.xhtml"` y los siguientes `f"c{k:04d}-{m}.xhtml"` (m = 2, 3...).
  - El `title` de todos los archivos del capítulo es `chapter.title`.
- `build_toc`:
  - Construye el mapa anchor → `f"text/{file.name}#{anchor}"`.
  - Crea una entrada por capítulo, con `chapter.title` y el href de `chapter.anchor`.
  - Sus hijos son los bloques `heading` del capítulo con el nivel más alto que haya en él (el número menor, a partir de 2), con `runs_text(runs)` como título. Normalmente es el nivel 2; si un capítulo no tiene títulos de nivel 2, son los de nivel 3, y así sucesivamente. En la enciclopedia, con "hijos de nivel 2", 170 de los 225 capítulos quedaban sin hijos.

### 5.21 `reflow/pipeline.py`

```python
def build_reflow_package(meta: BookMeta, files: Sequence[XhtmlFile], chapters: Sequence[Chapter],
                         img_dir: Path) -> EpubPackage: ...
def convert_reflow(pdf_path: Path, out_path: Path, options: Options, meta: BookMeta,
                   progress: Progress) -> list[Path]: ...
```

**`build_reflow_package`**:

- Recursos, en este orden:
  1. `css` (`css/book.css`, `REFLOW_CSS`).
  2. `cover-image` (`images/cover.jpg`, `properties="cover-image"`, `source_path=img_dir/"cover.jpg"`, `compress=False`).
  3. `cover` (`text/cover.xhtml`, con `reflow_doc_xhtml(title=meta.title, lang=meta.language, body=cover_body())`).
  4. Una imagen por cada archivo distinto que usen los bloques `figure` de los capítulos, en orden de aparición: `Resource("img-" + nombre_sin_extensión, f"images/{nombre}", "image/jpeg", source_path=img_dir / nombre, compress=False)`.
  5. Un XHTML por archivo de `files`: id = nombre sin `.xhtml` (por ejemplo `c0001` o `c0001-2`) y href `text/{nombre}`.
- `spine`: `cover` y luego los archivos en orden.
- `toc = build_toc(chapters, files)`.
- `landmarks = [Landmark("cover", "Portada", "text/cover.xhtml"), Landmark("bodymatter", "Inicio", f"text/{files[0].name}")]`.
- `cover_image_id = "cover-image"` y `layout = "reflow"`.

**`convert_reflow`**:

1. Abre el PDF, resuelve `indices` y obtiene `outline(doc)`.
2. En un `TemporaryDirectory`, con `img_dir = tmp/images`, llama a `extract_document`.
3. Aplana los bloques y aplica en este orden: `drop_decorative_figures(blocks, img_dir, len(indices))`, `merge_paragraphs`, `attach_captions`, `assign_heading_levels` y `build_chapters(blocks, outline_entries)`.
4. Si ningún bloque es de texto (todos son `figure`, o no hay bloques), lanza `Pdf2EpubError("No se encontró texto para el modo fluido. Prueba con --layout fixed.")`. Esta comprobación va antes de `build_chapters`: Layout clasifica una página solo con vectores como `picture`, así que puede haber bloques sin texto.
5. Llama a `assign_anchors` y `chapter_files`.
6. Renderiza la portada con `render_page(doc[indices[0]], box_width, box_height, ...)` en `img_dir/"cover.jpg"`.
7. Construye el paquete, lo escribe en `out_path`, cierra el documento (en un `finally`) y devuelve `[out_path]`.

### 5.22 `cli.py`

```python
def build_parser() -> argparse.ArgumentParser: ...
def options_from_args(args: argparse.Namespace) -> Options: ...
def collect_inputs(paths: Sequence[str], recursive: bool) -> tuple[list[Path], list[tuple[str, str]]]: ...
def existing_outputs(out_dir: Path, stem: str) -> list[Path]: ...
def main(argv: Sequence[str] | None = None) -> int: ...
```

Los argumentos, el flujo y los mensajes están en §8.

## 6. Algoritmos

### 6.1 Decisión de modo

```python
def decide_layout(s: DocStats) -> str:
    if s.full_image_ratio >= 0.5:      # FULL_IMAGE_RATIO_FOR_FIXED
        return "fixed"
    if s.median_text_density >= 12.0:  # TEXT_DENSITY_FOR_REFLOW
        return "reflow"
    if s.image_heavy_ratio >= 0.5:     # HEAVY_RATIO_FOR_FIXED
        return "fixed"
    if s.median_text_density < 1.0:    # MIN_TEXT_DENSITY (páginas vectoriales sin texto)
        return "fixed"
    return "reflow"
```

Valores medidos con una muestra de 40 páginas:

| PDF | imagen a pág. completa | imágenes grandes | densidad (car./pulg²) | modo |
|---|---|---|---|---|
| 13 cómics | 0,88–1,00 | 0,95–1,00 | 0–6,2 | fijo (regla 1) |
| halographicnovelnewedition | 0,78 | 0,97 | 0,1 | fijo (regla 1) |
| theartofhaloinfinite | 0,97 | 0,98 | 0,8 | fijo (regla 1) |
| themakingofhalo… | 0,28 | 0,88 | 6,6 | fijo (regla 3) |
| haloencyclopedia | 0,05 | 0,29 | 24,4 | fluido (regla 2) |

### 6.2 Muestreo

Ver `sample_indices` (§5.5). La CLI pasa a `analyze` los índices `[indices[i] for i in sample_indices(len(indices))]`, de modo que la muestra sale de las páginas seleccionadas.

### 6.3 División en partes

```python
def plan_parts(costs, budget):
    if budget <= 0:
        raise ValueError("presupuesto no positivo")
    if any(c > budget for c in costs):
        raise ValueError("una página supera el tamaño máximo por parte")
    n = len(costs)
    total = sum(costs)
    if total <= budget:
        return [(0, n)]
    k = math.ceil(total / budget)
    target = total / k
    parts, start, acc = [], 0, 0
    for i, c in enumerate(costs):
        if acc > 0 and (acc + c > budget or (acc >= target and len(parts) < k - 1)):
            parts.append((start, i))
            start, acc = i, 0
        acc += c
    parts.append((start, n))
    return parts
```

| `costs` | `budget` | Resultado |
|---|---|---|
| `[10] * 10` | 100 | `[(0, 10)]` |
| `[10] * 10` | 60 | `[(0, 5), (5, 10)]` |
| `[10] * 10` | 25 | `[(0, 2), (2, 4), (4, 6), (6, 8), (8, 10)]` |
| `[30, 30, 30]` | 20 | `ValueError` |
| `[]` | 10 | `[(0, 0)]` |

### 6.4 Orden de lectura

```python
def reading_order(boxes):
    n = len(boxes)
    if n == 0:
        return []
    cx0 = min(b[0] for b in boxes)
    cx1 = max(b[2] for b in boxes)
    cw = cx1 - cx0
    if cw <= 0:
        return sorted(range(n), key=lambda i: (boxes[i][1], boxes[i][0]))
    wide = sorted((i for i in range(n) if boxes[i][2] - boxes[i][0] >= WIDE_FRACTION * cw),
                  key=lambda i: (boxes[i][1], boxes[i][0]))
    wide_set = set(wide)
    slots = [[] for _ in range(len(wide) + 1)]
    for i in range(n):
        if i in wide_set:
            continue
        yc = (boxes[i][1] + boxes[i][3]) / 2
        k = sum(1 for w in wide if boxes[w][1] <= yc)
        slots[k].append(i)
    order = []
    for k, slot in enumerate(slots):
        order.extend(_order_columns(slot, boxes))
        if k < len(wide):
            order.append(wide[k])
    return order


def _order_columns(idx, boxes):
    cols = []  # cada una: {"x0": float, "x1": float, "items": [int]}
    for i in sorted(idx, key=lambda i: (boxes[i][0], boxes[i][1])):
        x0, _, x1, _ = boxes[i]
        for c in cols:
            ov = min(x1, c["x1"]) - max(x0, c["x0"])
            if ov > 0 and ov >= COLUMN_OVERLAP * min(x1 - x0, c["x1"] - c["x0"]):
                c["items"].append(i)
                c["x0"], c["x1"] = min(c["x0"], x0), max(c["x1"], x1)
                break
        else:
            cols.append({"x0": x0, "x1": x1, "items": [i]})
    cols.sort(key=lambda c: c["x0"])
    out = []
    for c in cols:
        out.extend(sorted(c["items"], key=lambda i: (boxes[i][1], boxes[i][0])))
    return out
```

En resumen: las cajas anchas (≥ 60 % del ancho del contenido) cortan la página en franjas. Dentro de cada franja, las cajas se agrupan en columnas por solapamiento horizontal y se leen columna a columna, de arriba abajo.

**Caso 1** (enciclopedia, página 93; dos columnas con títulos a media columna). Cajas en el orden en que las entrega Layout:

```
0 A (55, 58, 317, 230)    1 B (55, 238, 315, 470)   2 C (332, 58, 595, 290)
3 D (332, 297, 477, 309)  4 E (332, 313, 593, 485)  5 F (55, 477, 200, 489)
6 G (55, 493, 319, 725)   7 H (55, 734, 319, 830)   8 I (332, 494, 595, 638)
9 J (332, 644, 595, 830)
```

Resultado esperado: `[0, 1, 5, 6, 7, 2, 3, 4, 8, 9]`.

**Caso 2** (enciclopedia, página 125; imágenes a todo el ancho y una ficha técnica ancha):

```
0 P (0, 56, 648, 262)     1 R (561, 265, 615, 272)  2 K (55, 282, 299, 296)
3 S (60, 299, 536, 340)   4 L (55, 343, 314, 450)   5 M (337, 344, 398, 354)
6 N (332, 357, 595, 450)  7 Q (0, 462, 648, 650)    8 T (569, 655, 615, 662)
9 U (55, 672, 279, 686)   10 V (60, 689, 313, 780)  11 X (332, 688, 595, 780)
```

Resultado esperado: `[0, 2, 1, 3, 4, 5, 6, 7, 9, 10, 8, 11]`.

**Casos 3 y 4**: con una sola columna, el orden es por `y0`. Una lista vacía devuelve `[]`.

### 6.5 Spans a línea (`line_from_spans`)

```python
def line_from_spans(spans):
    runs, prev_x1 = [], None
    kept = []
    for s in sorted(spans, key=lambda s: s["bbox"][0]):
        t = normalize_text(s["text"])
        if t == "":
            continue
        if prev_x1 is not None:
            gap = s["bbox"][0] - prev_x1
            prev_ws = runs[-1].text[-1:].isspace()
            if gap > 0.15 * s["size"] and not prev_ws and not t[0].isspace():
                t = " " + t
        runs.append(Run(t, bold=span_is_bold(s), italic=span_is_italic(s)))
        kept.append(s)
        prev_x1 = s["bbox"][2]
    if not runs or runs_text(runs).strip() == "":
        return None
    bbox = (min(s["bbox"][0] for s in kept), min(s["bbox"][1] for s in kept),
            max(s["bbox"][2] for s in kept), max(s["bbox"][3] for s in kept))
    big = max(kept, key=lambda s: s["size"])
    baseline = big["origin"][1] if "origin" in big else None
    return Line(bbox=bbox, runs=merge_runs(runs), size=max(s["size"] for s in kept),
                baseline=baseline)
```

Ejemplo: dos spans `"Heavy Machinery"` (bbox x1 = 200, size 5.5) y `"ENTERED SERVICE"` (bbox x0 = 230) dan el texto `"Heavy Machinery ENTERED SERVICE"`.

### 6.6 Líneas a párrafos

**`join_lines(lines)`** une las líneas (listas de runs) de un párrafo:

```python
def join_lines(lines):
    out = []
    for line in lines:
        new = [Run(r.text, r.bold, r.italic) for r in line]
        nxt = runs_text(new).lstrip()
        if not nxt:
            continue
        if not out:
            out.extend(new)
            continue
        _rstrip_runs(out)        # quita espacios finales del último run con texto
        _lstrip_runs(new)        # quita espacios iniciales del primer run con texto
        prev = runs_text(out)
        last, before = prev[-1:], prev[-2:-1]
        if last == "\u00ad":
            _drop_last_char(out)                       # guion opcional: se une sin espacio
        elif last in ("-", "\u2010") and before.isalpha() and nxt[0].islower():
            _drop_last_char(out)                       # "conver-" + "sión" -> "conversión"
        elif last in ("-", "\u2010", "/", "—", "–"):
            pass                                       # "anti-" + "American" -> "anti-American"
        else:
            out[-1] = Run(out[-1].text + " ", out[-1].bold, out[-1].italic)
        out.extend(new)
    return merge_runs(out)
```

| Entrada (líneas) | Resultado |
|---|---|
| `["conver-"]`, `["sión del texto"]` | `"conversión del texto"` |
| `["Hola"]`, `["mundo"]` | `"Hola mundo"` |
| `["anti-"]`, `["American"]` | `"anti-American"` |
| `["conver\u00ad"]`, `["sión"]` | `"conversión"` |
| `["texto ", ("en cursiva", italic)]`, `[("sigue", italic)]` | `[Run("texto "), Run("en cursiva sigue", italic=True)]` |
| `["fin.  "]`, `["   Otra"]` | `"fin. Otra"` |

Auxiliares (todos modifican la lista que reciben):

- `_rstrip_runs(runs)`: quita los espacios del final del último run que tenga texto no vacío y elimina los runs que queden detrás de él.
- `_lstrip_runs(runs)`: quita los espacios del principio del primer run que tenga texto no vacío y elimina los runs anteriores a él.
- `_drop_last_char(runs)`: quita el último carácter del último run con texto.

**`split_paragraphs(lines, box_x1)`** divide las líneas de una caja de texto en párrafos:

```python
def split_paragraphs(lines, box_x1):
    if len(lines) <= 1:
        return [list(lines)]
    if all(ln.baseline is not None for ln in lines):
        # Distancia entre líneas base: no depende de ascendentes ni descendentes.
        pitches = [cur.baseline - prev.baseline for prev, cur in zip(lines, lines[1:])]
        ref = min(statistics.median(pitches), 1.75 * max(ln.size for ln in lines))
        breaks = [p > 1.3 * ref for p in pitches]
    else:
        # Sin línea base (líneas construidas a mano): hueco entre cajas.
        h = statistics.median(ln.bbox[3] - ln.bbox[1] for ln in lines)
        breaks = [cur.bbox[1] - prev.bbox[3] > 0.5 * h for prev, cur in zip(lines, lines[1:])]
    paras = [[lines[0]]]
    for k, (prev, cur) in enumerate(zip(lines, lines[1:], strict=False)):
        prev_text = runs_text(prev.runs).rstrip()
        short = prev.bbox[2] < box_x1 - 3 * prev.size
        if breaks[k] or (short and prev_text[-1:] in TERMINAL_CHARS):
            paras.append([cur])
        else:
            paras[-1].append(cur)
    return paras
```

Las cajas de línea de PyMuPDF Layout se ajustan a los glifos: una línea sin descendentes ("sión de archivos") es unos 2 pt más baja que las demás, y en la enciclopedia el hueco entre cajas (unos 8 pt con letra de 9,2 pt) supera siempre la mitad de la altura. Por eso se compara la distancia entre líneas base con la mediana de la caja, acotada a 1,75 veces el tamaño de letra para que una caja de 2 líneas muy separadas también se corte. Medido: en la página 93 de la enciclopedia, la regla por huecos daba 92 párrafos (uno por línea) y la de líneas base, 8.

Las líneas se usan en el orden recibido; no se reordenan.

### 6.7 Unión de párrafos entre columnas y páginas (`merge_paragraphs`)

```python
def merge_paragraphs(blocks):
    out, i = [], 0
    while i < len(blocks):
        b = blocks[i]
        if b.kind != "paragraph":
            out.append(b)
            i += 1
            continue
        cur, held, j = b, [], i + 1
        while j < len(blocks):
            x = blocks[j]
            if x.kind in FIGURE_LIKE:
                held.append(x)
                j += 1
                continue
            if x.kind == "paragraph" and _should_merge(cur, x):
                cur = Block(kind="paragraph", page=cur.page, bbox=cur.bbox, size=cur.size,
                            runs=finalize_runs(join_lines([cur.runs, x.runs])))
                j += 1
                continue
            break
        out.append(cur)
        out.extend(held)
        i = j
    return out


def _should_merge(a, b):
    ta, tb = runs_text(a.runs).rstrip(), runs_text(b.runs).lstrip()
    return bool(ta) and bool(tb) and ta[-1] not in TERMINAL_CHARS and tb[0].islower()
```

Las figuras, leyendas, tablas y notas que había entre los dos trozos quedan detrás del párrafo unido, en su orden original. Un `heading` o `label` detiene la búsqueda.

### 6.8 Niveles de título (`assign_heading_levels`)

1. **Tamaño del cuerpo**: entre los bloques `paragraph` y `list_item` con `size > 0`, el tamaño que suma más caracteres (`len(runs_text)`); en empate, el menor. Si no hay ninguno, vale 0.
2. Todo `heading` con `size < tamaño_cuerpo - 0.25` pasa a ser `label`, con nivel 0.
3. Con los `heading` restantes:
   - `sizes` = tamaños distintos de mayor a menor; `counts` = cuántas veces aparece cada uno.
   - `chapter_size` = el primer tamaño de `sizes` con `counts >= CHAPTER_MIN_COUNT` (3); si no hay ninguno, `sizes[0]`.
   - Nivel 1 para los tamaños ≥ `chapter_size`. Los menores se ordenan de mayor a menor y reciben el nivel `min(4, 2 + posición)`.

| Títulos (tamaño × cantidad) | Cuerpo | Niveles |
|---|---|---|
| 22×3, 14×6 | 10 | 22→1, 14→2 |
| 33×1, 17.5×6, 10×146, 9×2 | 9 | 33→1, 17.5→1, 10→2, 9→3 |
| 20×1 | 10 | 20→1 |
| 7×5 | 9 | todos pasan a `label` |

### 6.9 Capítulos (`build_chapters`)

Se aplica el primer modo que corresponda:

1. **Modo marcadores** (hay 2 o más entradas de nivel 1 en `outline_entries` tras filtrarlas):
   - Sean `first` y `last` la página mínima y máxima de los bloques. Usa las entradas de nivel 1 sin páginas repetidas (gana la primera), ordenadas por página, y conserva solo las de `first <= página <= last`. Si alguna entrada queda antes de `first` y ninguna de las conservadas está en `first`, la última de las anteriores también se conserva, con su página cambiada a `first` (es el capítulo donde empieza la selección de `--pages`). Si ya hay una entrada en `first`, las anteriores se descartan: añadirla crearía un capítulo vacío con el título del capítulo anterior.
   - Los bloques con `page` menor que la del primer marcador forman `Chapter("Inicio", ..., generated_heading=True)` si existen.
   - Cada marcador forma `Chapter(título, bloques con marcador.page <= b.page < siguiente.page, generated_heading=True)`. El capítulo se crea aunque no tenga bloques.
   - Títulos duplicados: si uno de los 3 primeros bloques de un capítulo es un `heading` cuyo texto normalizado (`" ".join(t.split()).casefold()`) coincide con el del marcador, se elimina; el `<h1>` generado ocupa su lugar.
   - Después, sea `m` el nivel mínimo entre todos los `heading` que queden en el libro. Cada uno pasa a `level = min(4, level - m + 2)`, de modo que los títulos internos más grandes quedan en el nivel 2.
2. **Modo títulos** (hay algún `heading` de nivel 1):
   - Los bloques anteriores al primer título de nivel 1 forman `Chapter("Inicio", ..., generated_heading=True)` si existen.
   - Cada título de nivel 1 abre `Chapter(runs_text(título), [título, ...hasta el siguiente título de nivel 1], generated_heading=False)`.
3. **Modo páginas** (no hay títulos):
   - Se agrupan las páginas distintas presentes, en orden, en tandas de `PAGES_PER_FALLBACK_CHAPTER` (20).
   - Cada tanda forma `Chapter(f"Páginas {primera + 1}–{última + 1}", bloques, generated_heading=True)`.
4. Si `blocks` está vacío, devuelve `[]`.

### 6.10 División de XHTML grandes

Dentro de cada capítulo, los fragmentos se acumulan en un archivo. Antes de añadir un fragmento se suma su tamaño `len(fragmento.encode("utf-8")) + 1` a una base de 600 bytes por la plantilla. Si el archivo ya tiene fragmentos y la suma supera `max_bytes`, se empieza un archivo nuevo. Un fragmento que por sí solo supere `max_bytes` va solo en su archivo. Los anchors de los títulos se anotan en el archivo donde quedan.

### 6.11 Leyendas (`attach_captions`)

1. Primera pasada: si una `caption` va justo después de una `figure` de la misma página sin leyenda, se convierte en `figure.caption` y desaparece como bloque.
2. Segunda pasada: si una `caption` que quedó suelta va justo antes de una `figure` de la misma página sin leyenda, se le asigna esa figura.
3. Las demás `caption` se quedan como bloque (se renderizan como `<p class="caption">`).

### 6.12 Imágenes decorativas y repetidas (`drop_decorative_figures`)

1. Calcula el SHA-1 del archivo de cada `figure`.
2. Si un hash aparece en 3 o más páginas distintas **y** en al menos el 10 % de `page_total`, es decorativo y sus figuras se eliminan.
3. Si un hash no decorativo aparece en varias figuras, todas pasan a usar el `image` de la primera, para no duplicar archivos.

### 6.13 Detección de idioma (`detect_language`)

```python
ES_WORDS = {"de", "la", "que", "el", "en", "y", "los", "del", "las", "un", "por", "con", "una",
            "para", "es", "al", "lo", "como", "más", "pero", "sus", "le", "ya", "este", "porque",
            "esta", "entre", "cuando", "muy", "sin", "sobre", "también", "fue", "había", "era",
            "son", "nos", "ni", "otro", "ese", "eso"}
EN_WORDS = {"the", "of", "and", "to", "in", "is", "that", "it", "was", "for", "on", "are", "with",
            "as", "his", "they", "at", "be", "this", "from", "have", "or", "by", "one", "had",
            "not", "but", "what", "all", "were", "when", "we", "there", "been", "which", "their",
            "has", "would", "will", "who"}
```

Las palabras se obtienen con `re.findall(r"[a-záéíóúüñ]+", text.lower())`. Si hay menos de 20 coincidencias en total, devuelve `None`. Si las españolas son al menos 1,5 veces las inglesas, `"es"`; si las inglesas son al menos 1,5 veces las españolas, `"en"`; si no, `None`.

### 6.14 Título desde el nombre de archivo

`title_from_filename(stem)`:

1. Cambia cada secuencia de `_`, `-` o `.` por un espacio, junta los espacios y quita los de los extremos.
2. Si el resultado no tiene ninguna mayúscula, pone en mayúscula la primera letra de cada palabra sin tocar el resto: `" ".join(w[:1].upper() + w[1:] for w in s.split())`.
3. Si queda vacío, devuelve `"Sin título"`.

Ejemplos:

- `"halo_escalationvolume1"` → `"Halo Escalationvolume1"`
- `"mi-libro.de.prueba"` → `"Mi Libro De Prueba"`
- `"  Libro   Raro__ "` → `"Libro Raro"`
- `"___"` → `"Sin título"`

`is_junk_title(t)` es verdadero si, tras `strip().lower()`:

- mide menos de 2 caracteres;
- está en `{"untitled", "sin título", "sin titulo", "document", "documento"}`;
- empieza por `"microsoft word - "`;
- o termina en `.pdf`, `.doc`, `.docx`, `.indd`, `.qxd`, `.qxp`, `.rtf` o `.txt`.

## 7. Plantillas EPUB (validadas con epubcheck 5.4.0)

### 7.1 Contenido y orden del ZIP

| Orden | Entrada | Compresión |
|---|---|---|
| 1 | `mimetype` (contenido exacto `application/epub+zip`, sin salto de línea) | `ZIP_STORED` |
| 2 | `META-INF/container.xml` | `ZIP_DEFLATED` |
| 3 | `OEBPS/content.opf` | `ZIP_DEFLATED` |
| 4 | `OEBPS/nav.xhtml` | `ZIP_DEFLATED` |
| 5 | `OEBPS/toc.ncx` | `ZIP_DEFLATED` |
| 6… | `OEBPS/` + `resource.href` para cada recurso, en orden | `DEFLATED` si `compress`, si no `STORED` |

`mimetype` se escribe así: `zf.writestr(zipfile.ZipInfo("mimetype"), MIMETYPE, compress_type=zipfile.ZIP_STORED)`.

Las rutas de OPF, nav y NCX son relativas a `OEBPS/`. Los XHTML viven en `OEBPS/text/` y enlazan `../css/...` y `../images/...`.

### 7.2 Código de `templates.py`

Copia este código tal cual; solo añade docstrings. Ya pasa `ruff format --check` y `ruff check` con la configuración de §4.1, y los EPUB que genera pasan epubcheck 5.4.0 sin errores ni avisos.

```python
from __future__ import annotations

from pdf2epub.epub.model import EpubPackage, TocEntry
from pdf2epub.epub.xmlutil import escape_attr, escape_text

XML_DECL = '<?xml version="1.0" encoding="UTF-8"?>'
XHTML_OPEN = (
    '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" '
    'xml:lang="{lang}" lang="{lang}">'
)

FIXED_CSS = """@page { margin: 0; }
html, body { margin: 0; padding: 0; }
body { text-align: center; }
div.page { margin: 0; padding: 0; }
div.page img {
  display: block; margin: 0 auto; width: auto; height: auto;
  max-width: 100%; max-height: 100vh;
}
"""

REFLOW_CSS = """html, body { margin: 0; padding: 0; }
body { font-family: serif; line-height: 1.4; }
h1, h2, h3, h4 {
  font-family: sans-serif; line-height: 1.2; page-break-after: avoid; break-after: avoid;
}
h1 { font-size: 1.6em; margin: 1.2em 0 0.6em; }
h2 { font-size: 1.3em; margin: 1.0em 0 0.5em; }
h3 { font-size: 1.1em; margin: 0.9em 0 0.4em; }
h4 { font-size: 1.0em; margin: 0.8em 0 0.3em; }
p { margin: 0 0 0.6em; text-indent: 0; text-align: justify; }
p.caption, figcaption {
  font-size: 0.85em; font-style: italic; text-align: left; margin: 0.3em 0 1em;
}
p.label { font-family: sans-serif; font-weight: bold; font-size: 0.9em; margin: 0.6em 0 0.2em; }
p.note { font-size: 0.85em; }
figure {
  margin: 1em 0; padding: 0; text-align: center; page-break-inside: avoid; break-inside: avoid;
}
figure img { max-width: 100%; max-height: 95vh; height: auto; }
table { border-collapse: collapse; margin: 1em 0; font-size: 0.85em; width: 100%; }
td { border: 1px solid #888; padding: 0.2em 0.4em; vertical-align: top; text-align: left; }
ul { margin: 0 0 0.6em 1.2em; padding: 0; }
div.cover { margin: 0; padding: 0; text-align: center; }
div.cover img { max-width: 100%; max-height: 100vh; height: auto; }
"""

FIXED_META = (
    '<meta property="rendition:layout">pre-paginated</meta>',
    '<meta property="rendition:orientation">auto</meta>',
    '<meta property="rendition:spread">landscape</meta>',
    '<meta name="fixed-layout" content="true"/>',
    '<meta name="original-resolution" content="{w}x{h}"/>',
    '<meta name="book-type" content="comic"/>',
    '<meta name="primary-writing-mode" content="horizontal-lr"/>',
    '<meta name="zero-gutter" content="true"/>',
    '<meta name="zero-margin" content="true"/>',
    '<meta name="ke-border-color" content="#FFFFFF"/>',
    '<meta name="ke-border-width" content="0"/>',
    '<meta name="orientation-lock" content="none"/>',
    '<meta name="region-mag" content="false"/>',
)


_CONTAINER_LINES = [
    XML_DECL,
    '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">',
    "<rootfiles>",
    '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>',
    "</rootfiles>",
    "</container>",
]


def container_xml() -> str:
    return "\n".join(_CONTAINER_LINES) + "\n"


def package_opf(pkg: EpubPackage) -> str:
    m = pkg.meta
    lang = escape_attr(m.language)
    lines = [
        XML_DECL,
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
        f'unique-identifier="bookid" xml:lang="{lang}">',
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">',
        f'<dc:identifier id="bookid">{escape_text(m.identifier)}</dc:identifier>',
        f"<dc:title>{escape_text(m.title)}</dc:title>",
        f"<dc:language>{escape_text(m.language)}</dc:language>",
    ]
    lines += [f"<dc:creator>{escape_text(a)}</dc:creator>" for a in m.authors]
    lines.append(f'<meta property="dcterms:modified">{escape_text(m.modified)}</meta>')
    if pkg.cover_image_id:
        lines.append(f'<meta name="cover" content="{escape_attr(pkg.cover_image_id)}"/>')
    if pkg.layout == "fixed":
        w, h = pkg.original_resolution
        lines += [x.format(w=w, h=h) for x in FIXED_META]
    lines += [
        "</metadata>",
        "<manifest>",
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
        '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
    ]
    for r in pkg.resources:
        props = f' properties="{escape_attr(r.properties)}"' if r.properties else ""
        lines.append(
            f'<item id="{escape_attr(r.id)}" href="{escape_attr(r.href)}" '
            f'media-type="{escape_attr(r.media_type)}"{props}/>'
        )
    lines.append("</manifest>")
    ppd = ' page-progression-direction="ltr"' if pkg.layout == "fixed" else ""
    lines.append(f'<spine toc="ncx"{ppd}>')
    for s in pkg.spine:
        props = f' properties="{escape_attr(s.properties)}"' if s.properties else ""
        linear = "" if s.linear else ' linear="no"'
        lines.append(f'<itemref idref="{escape_attr(s.idref)}"{props}{linear}/>')
    lines += ["</spine>", "</package>"]
    return "\n".join(lines) + "\n"


def _toc_items(entries: list[TocEntry]) -> list[str]:
    out: list[str] = []
    for e in entries:
        link = f'<li><a href="{escape_attr(e.href)}">{escape_text(e.title)}</a>'
        if e.children:
            out += [link, "<ol>", *_toc_items(e.children), "</ol>", "</li>"]
        else:
            out.append(link + "</li>")
    return out


def nav_xhtml(pkg: EpubPackage) -> str:
    m = pkg.meta
    lang = escape_attr(m.language)
    lines = [
        XML_DECL,
        "<!DOCTYPE html>",
        XHTML_OPEN.format(lang=lang),
        "<head>",
        '<meta charset="UTF-8"/>',
        f"<title>{escape_text(m.title)}</title>",
        "</head>",
        "<body>",
        '<nav epub:type="toc" id="toc">',
        "<h1>Contenido</h1>",
        "<ol>",
        *_toc_items(pkg.toc),
        "</ol>",
        "</nav>",
        '<nav epub:type="landmarks" id="landmarks" hidden="">',
        "<ol>",
    ]
    lines += [
        f'<li><a epub:type="{escape_attr(lm.epub_type)}" href="{escape_attr(lm.href)}">'
        f"{escape_text(lm.title)}</a></li>"
        for lm in pkg.landmarks
    ]
    lines += ["</ol>", "</nav>"]
    if pkg.page_list:
        lines += ['<nav epub:type="page-list" id="page-list" hidden="">', "<ol>"]
        lines += [
            f'<li><a href="{escape_attr(href)}">{escape_text(label)}</a></li>'
            for label, href in pkg.page_list
        ]
        lines += ["</ol>", "</nav>"]
    lines += ["</body>", "</html>"]
    return "\n".join(lines) + "\n"


def toc_ncx(pkg: EpubPackage) -> str:
    m = pkg.meta
    depth = 2 if any(e.children for e in pkg.toc) else 1
    counter = 0

    def points(entries: list[TocEntry]) -> list[str]:
        nonlocal counter
        out: list[str] = []
        for e in entries:
            counter += 1
            head = (
                f'<navPoint id="np-{counter}" playOrder="{counter}"><navLabel><text>'
                f'{escape_text(e.title)}</text></navLabel><content src="{escape_attr(e.href)}"/>'
            )
            if e.children:
                out += [head, *points(e.children), "</navPoint>"]
            else:
                out.append(head + "</navPoint>")
        return out

    lines = [
        XML_DECL,
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1" '
        f'xml:lang="{escape_attr(m.language)}">',
        "<head>",
        f'<meta name="dtb:uid" content="{escape_attr(m.identifier)}"/>',
        f'<meta name="dtb:depth" content="{depth}"/>',
        '<meta name="dtb:totalPageCount" content="0"/>',
        '<meta name="dtb:maxPageNumber" content="0"/>',
        "</head>",
        f"<docTitle><text>{escape_text(m.title)}</text></docTitle>",
        "<navMap>",
        *points(pkg.toc),
        "</navMap>",
        "</ncx>",
    ]
    return "\n".join(lines) + "\n"


def fixed_page_xhtml(
    *, title: str, lang: str, label: str, image_name: str, width: int, height: int
) -> str:
    lang_a = escape_attr(lang)
    return (
        "\n".join(
            [
                XML_DECL,
                "<!DOCTYPE html>",
                XHTML_OPEN.format(lang=lang_a),
                "<head>",
                '<meta charset="UTF-8"/>',
                f"<title>{escape_text(title)} - {escape_text(label)}</title>",
                f'<meta name="viewport" content="width={width}, height={height}"/>',
                '<link rel="stylesheet" type="text/css" href="../css/fixed.css"/>',
                "</head>",
                "<body>",
                f'<div class="page"><img src="../images/{escape_attr(image_name)}" width="{width}" '
                f'height="{height}" alt="{escape_attr(label)}"/></div>',
                "</body>",
                "</html>",
            ]
        )
        + "\n"
    )


def reflow_doc_xhtml(*, title: str, lang: str, body: str) -> str:
    lang_a = escape_attr(lang)
    return (
        "\n".join(
            [
                XML_DECL,
                "<!DOCTYPE html>",
                XHTML_OPEN.format(lang=lang_a),
                "<head>",
                '<meta charset="UTF-8"/>',
                f"<title>{escape_text(title)}</title>",
                '<link rel="stylesheet" type="text/css" href="../css/book.css"/>',
                "</head>",
                "<body>",
                body,
                "</body>",
                "</html>",
            ]
        )
        + "\n"
    )


def cover_body() -> str:
    return '<div class="cover"><img src="../images/cover.jpg" alt="Portada"/></div>'
```

### 7.3 Por qué cada metadato del modo fijo

| Metadato | Para qué |
|---|---|
| `rendition:layout = pre-paginated` | EPUB 3 fijo (estándar) |
| `rendition:spread = landscape` | En horizontal, dos páginas enfrentadas |
| `fixed-layout`, `original-resolution`, `book-type=comic` | Obligatorios para Kindle en novelas gráficas (KDP) |
| `primary-writing-mode = horizontal-lr` | Lectura de izquierda a derecha en Kindle |
| `zero-gutter`, `zero-margin`, `ke-border-*`, `orientation-lock`, `region-mag=false` | Pantalla completa sin márgenes en Kindle (igual que KCC) |
| `page-spread-right` (impares) y `page-spread-left` (pares) | Emparejado como en el libro impreso |
| CSS con `max-height: 100vh` | Calibre (que trata el libro como fluido) ajusta la imagen a la ventana |

## 8. CLI

### 8.1 Argumentos

```
pdf2epub [opciones] ENTRADA [ENTRADA ...]

  ENTRADA                       PDF o carpeta con PDFs
  -o, --output-dir DIR          carpeta de salida (por defecto, la del PDF)
  --layout {auto,fixed,reflow}  modo del EPUB (auto)
  --profile {kindle-basic,kindle-pw,kindle-scribe,tablet}
                                tamaño de página de destino (kindle-pw)
  --size ANCHOxALTO             tamaño máximo en píxeles; sustituye a --profile
  --quality N                   calidad JPEG, 40-95 (85)
  --grayscale                   imágenes en escala de grises
  --max-part-mb N               tamaño máximo por EPUB fijo en MB; 0 = sin dividir (200)
  --pages RANGOS                páginas a convertir, p. ej. "1-10,15" (todas)
  --title TEXTO                 título del libro
  --author TEXTO                autor (se puede repetir)
  --language CÓDIGO             idioma, p. ej. es o en (detectado)
  --jobs N                      procesos en paralelo (DEFAULT_JOBS)
  --recursive                   buscar PDFs también en subcarpetas
  --overwrite                   sobrescribir EPUBs existentes
  --no-validate                 no ejecutar epubcheck
  --inspect                     solo analizar y mostrar el modo elegido
  -v, --verbose                 mostrar trazas de error
  --version                     muestra "pdf2epub 0.1.0" y sale
```

Validación en `options_from_args`. Lanza `ValueError` en español y `main` lo pasa a `parser.error`, que sale con código 2:

- `--quality` entre 40 y 95.
- `--max-part-mb` igual a 0 o entre 10 y 4000.
- `--jobs` entre 1 y 32.
- `--size` con `parse_size`.
- `--language` debe cumplir `^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$`; se guarda con la primera subetiqueta en minúsculas.
- `--author` vacío se descarta.
- Las opciones numéricas (`--quality`, `--max-part-mb`, `--jobs`) usan un `type` propio que lanza `argparse.ArgumentTypeError(f"'{texto}' no es un número entero")`, para que el mensaje salga en español.

### 8.2 Flujo de `main`

1. Lee los argumentos y crea `Options` (los errores salen con código 2).
2. Llama a `pymupdf.TOOLS.mupdf_display_errors(False)` y `pymupdf.TOOLS.mupdf_display_warnings(False)`.
3. `collect_inputs(args.inputs, options.recursive)` devuelve `(pdfs, problemas)`, donde cada problema es `(ruta_tal_como_se_escribió, mensaje)`:
   - Un archivo con sufijo `.pdf` (sin distinguir mayúsculas) se acepta.
   - Una carpeta aporta los archivos de `carpeta.iterdir()` (con `--recursive`, de `carpeta.rglob("*")`) que cumplan `p.is_file() and p.suffix.lower() == ".pdf"`, ordenados con `key=lambda p: str(p).lower()`. No uses `glob("*.pdf")`: en Linux distingue mayúsculas.
   - Cualquier otra ruta va a `problemas`, con el mensaje `"no existe"` (si no existe) o `"no es un PDF"` (si existe pero no lo es).
   - Se eliminan duplicados por ruta resuelta, conservando el orden.
4. Si no hay PDFs ni problemas, escribe "No se encontraron PDFs." y devuelve 1.
5. Si hay que validar (`options.validate` y no `--inspect`) pero `epubcheck_available()` es falso, avisa una vez: "AVISO: epubcheck no está disponible; ejecuta scripts/install_epubcheck.sh para validar los EPUB." y desactiva la validación.
6. Para cada PDF escribe `[{k}/{total}] {nombre}` en stderr y lo procesa (§8.3). Un error nunca detiene el lote.
7. Escribe el resumen (§8.4) en stdout.
8. Devuelve 0 si no hubo problemas ni errores; si no, 1. Ante `KeyboardInterrupt`, escribe "Cancelado." y devuelve 130.

### 8.3 Procesar un PDF

Todo el procesamiento de un PDF, incluidos los borrados, va dentro del mismo `try`: un error de un PDF nunca detiene el lote.

1. `out_dir = options.output_dir or pdf.parent` y `out_path = out_dir / f"{pdf.stem}.epub"`. Si otro PDF de este mismo lote ya usó ese `out_path` (comparado con `resolve()`), el estado es error con el mensaje `otro PDF del lote produce el mismo EPUB ({out_path.name}); usa -o con otra carpeta`.
2. Si no es `--inspect`:
   - `existing_outputs(out_dir, pdf.stem)` devuelve `{stem}.epub`, si existe, más los archivos de `out_dir.glob(glob.escape(stem) + "_parte*de*.epub")` cuyo nombre cumple `re.fullmatch(re.escape(stem) + r"_parte\d+de\d+\.epub", nombre)`, ordenados. El filtro evita atrapar libros como `historia_partes_de_la_guerra.epub`.
   - Si hay archivos y no se pasó `--overwrite`, el estado es "omitido (ya existe)". Si se pasó, se anotan como `stale` y **no se borran todavía** (ver paso 8): si la conversión falla, el EPUB anterior se conserva.
3. `doc = open_pdf(pdf)` y `indices = resolve_pages(options.pages_spec, doc.page_count)`. Un `ValueError` es un error del PDF.
4. Toma la muestra `[indices[i] for i in sample_indices(len(indices))]`, calcula `stats = analyze(doc, muestra)` y `layout` (forzado o `decide_layout`).
5. `meta = build_meta(pdf, doc.metadata or {}, options, sample_text(doc, muestra[:10]))` y cierra el documento.
6. Con `--inspect`, escribe el informe en stdout con este formato y pasa al siguiente PDF:

   ```
   {nombre}
     páginas: {page_count} (seleccionadas: {n}, muestra: {m})
     imagen a página completa: {full_image_ratio:.0%}
     imágenes grandes: {image_heavy_ratio:.0%}
     densidad de texto (mediana): {median_text_density:.1f} caracteres/pulgada²
     marcadores del PDF: {sí|no}
     título: {meta.title} | idioma: {meta.language}
     modo: {fijo|fluido}{" (forzado)" si --layout no es auto}
   ```

7. Escribe `  modo: fijo` o `  modo: fluido` en stderr y llama a `convert_fixed` o `convert_reflow` con un `Progress()`.
8. Por cada archivo generado escribe `  → {ruta} ({tamaño_MB:.1f} MB)`. Después borra los archivos de `stale` que no estén entre los generados (los que tienen el mismo nombre ya los sustituyó `os.replace`). Si un borrado falla, escribe `  AVISO: no se pudo borrar {ruta}: {error}` y el estado no cambia.
9. Si se valida, ejecuta `run_epubcheck` sobre cada archivo:
   - Con `fatals == errors == warnings == 0` escribe `  epubcheck: sin errores ni avisos`. Si no, `  epubcheck: {fatals + errors} errores, {warnings} avisos`, seguido de hasta 10 mensajes.
   - Si `not result.ok`, el estado es error ("epubcheck encontró errores") y el EPUB se conserva.
10. En modo fluido, si `0 < max_part_bytes < tamaño`, avisa: `  AVISO: el EPUB pesa {X:.0f} MB; Send to Kindle admite hasta {Y:.0f} MB.`
11. Los `Pdf2EpubError` y los `ValueError` de `resolve_pages` (que se capturan solo alrededor de esa llamada) se informan como `  ERROR: {mensaje}`; los demás `ValueError` son errores inesperados. Cualquier otra excepción se informa como `  ERROR inesperado: {tipo}: {mensaje}`, con traza solo si se pasó `--verbose`.

### 8.4 Resumen (stdout)

```
Resumen
  OK       halo_escalationvolume1.pdf   fijo     1 archivo    58.3 MB   41 s
  OMITIDO  halo_initiation.pdf          ya existe
  ERROR    roto.pdf                     'roto.pdf' no es un PDF válido o está dañado.
Total: 1 convertidos, 1 omitidos, 1 con error
```

Las rutas problemáticas de `collect_inputs` aparecen como `ERROR` con su mensaje. Con `--inspect`, el estado es `ANALIZADO`.

## 9. Errores, mensajes y limpieza

- Los errores esperados son `Pdf2EpubError` y se muestran sin traza.
- Los EPUB se escriben en un `.tmp` y se renombran al final, así que una conversión interrumpida no deja EPUB a medias.
- Los temporales usan `tempfile.TemporaryDirectory` en un `with`.
- Los mensajes de MuPDF se silencian en el proceso principal y en cada proceso hijo.
- Los mensajes de estado y progreso van a stderr; el informe de `--inspect` y el resumen, a stdout.

## 10. Pruebas

### 10.1 `tests/pdf_factory.py`

Todos los constructores reciben la ruta de destino, guardan el PDF y devuelven esa ruta. Usan PyMuPDF y Pillow, y son deterministas (sin aleatoriedad, o con `random.Random(semilla)`).

```python
PARAGRAPH = ("La conversión de documentos requiere reconstruir párrafos completos a partir de "
             "líneas sueltas. Cada línea del PDF termina donde la maquetación lo decidió, no "
             "donde termina la idea. ") * 3

def make_jpeg(width: int, height: int, color: tuple[int, int, int], label: str = "",
              noise_seed: int | None = None) -> bytes: ...
def make_comic_pdf(path: Path, n_pages: int = 6, *, page_size: tuple[float, float] = (477, 734),
                   with_text: bool = True, landscape_pages: tuple[int, ...] = (),
                   outline: bool = False) -> Path: ...
def make_text_pdf(path: Path, *, chapters: int = 3, sections_per_chapter: int = 2,
                  outline: bool = False, two_columns: bool = False, with_figure: bool = False,
                  header_text: str = "MI LIBRO DE PRUEBA") -> Path: ...
def make_hyphenated_pdf(path: Path) -> Path: ...
def make_encrypted_pdf(path: Path) -> Path: ...
def make_broken_pdf(path: Path) -> Path: ...
```

- **`make_jpeg`**: imagen RGB de color sólido. Con `label`, lo dibuja con `ImageDraw` y la fuente por defecto. Con `noise_seed`, añade 2000 puntos de colores con `random.Random(noise_seed)` (así el JPEG no es trivialmente pequeño). Calidad 90.
- **`make_comic_pdf`**:
  - La página `i` (desde 0) mide `page_size`, o `(2 * page_size[0], page_size[1])` si `i` está en `landscape_pages`.
  - Ocupa toda la página con `page.insert_image(page.rect, stream=make_jpeg(954, 1468, ((40 * i) % 256, 80, 160), f"P{i + 1}", noise_seed=i))`.
  - Con `with_text`, añade `page.insert_text((40, 60), f"GLOBO {i + 1}", fontsize=18, fontname="hebo")`.
  - Con `outline` (exige `n_pages >= 4`), añade `doc.set_toc([[1, "Capítulo 1", 1], [1, "Capítulo 2", 3], [2, "Escena", 4]])`.
- **`make_text_pdf`** (páginas de 420×595 pt):
  - En cada página: `header_text` en `(40, 30)` con tamaño 8 y fuente `helv`, y el número de página en `(360, 575)` con tamaño 8.
  - Cada capítulo empieza en página nueva con `f"Capítulo {c}"` en tamaño 22, fuente `hebo`, en `y + 20`, y avanza `y` 50 pt.
  - Cada sección: `f"Sección {c}.{s}"` en tamaño 14, `hebo`, en `y + 10`, avanza 30 pt; después 2 párrafos de `PARAGRAPH`.
  - Cada párrafo va en `page.insert_textbox(Rect(40, y, 380, y + 110), PARAGRAPH, fontsize=10, fontname="tiro", align=pymupdf.TEXT_ALIGN_JUSTIFY)` y avanza 125 pt. Con `two_columns`, el párrafo ocupa dos cajas `Rect(40, y, 200, y + 230)` y `Rect(220, y, 380, y + 230)` (el mismo texto en las dos) y avanza 245 pt.
  - Se pasa a página nueva (`y = 60`) cuando el siguiente elemento no cabe antes de `y = 545`. Altura de cada elemento: título de capítulo 50, título de sección 30, párrafo 125 (245 a dos columnas) y figura con leyenda 195.
  - Comprueba con `assert rc >= 0` que el texto cupo.
  - Con `with_figure`, tras el título del capítulo 1 inserta `make_jpeg(600, 300, (20, 120, 200), noise_seed=7)` en `Rect(40, y, 380, y + 170)` y avanza 175 pt. Después escribe la leyenda `"Figura 1: prueba"` en `(40, y + 8)` (tamaño 8, `tiit`) y avanza 20 pt.
  - Con `outline`, añade `doc.set_toc([[1, f"Capítulo {c}", página_inicio_desde_1] ...])`.
  - Medidas comprobadas: el párrafo cabe en 340×110 pt (sobran 13,8 pt) y en 160×230 pt (sobran 27 pt). PyMuPDF Layout clasifica estas páginas como `page-header`, `section-header` (22 y 14 pt), `picture`, `caption`, `text` y `page-footer`. Una página que solo tiene vectores (`page.draw_rect`) sale como una caja `picture`.
- **`make_hyphenated_pdf`**: una página de 420×595 con estas líneas en `insert_text`, fuente `tiro` tamaño 11, a partir de `y = 100` y cada 14 pt: `"Este documento explica la conver-"`, `"sión de archivos PDF a libros elec-"`, `"trónicos. Fin del párrafo."`
- **`make_encrypted_pdf`**: una página con texto, guardada con `encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="dueno", user_pw="secreto"`.
- **`make_broken_pdf`**: escribe `b"%PDF-1.7\nesto no es un pdf\n"`.

### 10.2 `tests/epub_asserts.py`

```python
@dataclass
class EpubView:
    path: Path
    names: list[str]                  # entradas del zip en orden
    def read(self, name: str) -> bytes: ...
    def text(self, name: str) -> str: ...
    def xml(self, name: str) -> ET.Element: ...   # parsea con xml.etree; falla si no está bien formado

def open_epub(path: Path) -> EpubView: ...
def assert_epub_structure(view: EpubView) -> None: ...
def opf_items(view: EpubView) -> dict[str, dict[str, str]]: ...     # id -> atributos del <item>
def opf_spine(view: EpubView) -> list[dict[str, str]]: ...          # atributos de cada <itemref>
def opf_meta(view: EpubView) -> dict[str, list[str]]: ...           # "dc:title" -> [...], "property:rendition:layout" -> [...], "name:book-type" -> [...]
def nav_links(view: EpubView) -> list[tuple[int, str, str]]: ...    # (profundidad, href, texto) del nav toc
def body_text(view: EpubView) -> str: ...                           # texto de todos los XHTML de text/ en orden del spine
```

`assert_epub_structure` comprueba:

- que `names[0] == "mimetype"`, que esa entrada usa `ZIP_STORED` y que su contenido es exacto;
- que están `META-INF/container.xml`, `OEBPS/content.opf`, `OEBPS/nav.xhtml` y `OEBPS/toc.ncx`;
- que todo `.xhtml`, `.opf` y `.ncx` está bien formado;
- que cada `href` del manifiesto existe en el zip y cada `idref` del spine existe en el manifiesto;
- que los JPEG usan `ZIP_STORED`.

Los espacios de nombres de ElementTree son `{http://www.idpf.org/2007/opf}`, `{http://purl.org/dc/elements/1.1/}` y `{http://www.w3.org/1999/xhtml}`.

### 10.3 `tests/conftest.py`

```python
@pytest.fixture
def epubcheck():
    """Devuelve run_epubcheck o salta la prueba si no está disponible."""
    from pdf2epub.validate import epubcheck_available, run_epubcheck
    if not epubcheck_available():
        pytest.skip("epubcheck no disponible")
    return run_epubcheck

SAMPLES_DIR = Path(__file__).resolve().parents[1] / "Halo"
```

Las pruebas que validan marcan `@pytest.mark.epubcheck`, reciben la fixture `epubcheck` y comprueban `result.ok and result.warnings == 0` (si fallan, muestran `result.messages`).

### 10.4 Comandos de verificación

- Una tarea: `uv run pytest -q tests/test_<módulo>.py`.
- Todo: `uv run pytest -q`.
- Muestras reales: `uv run pytest -q -m samples`.
- Estilo: `uv run ruff format --check src tests` y `uv run ruff check src tests`.

## 11. Rendimiento y memoria

- **Modo fijo:** `--jobs` procesos `spawn` (6 por defecto en esta máquina), cada uno con el PDF abierto. MuPDF decodifica a resolución reducida las imágenes enormes al renderizar a menor tamaño. Estimación: un cómic de 150 páginas en 20–60 s.
- **Modo fluido:** hasta 3 procesos, porque cada uno carga el modelo de Layout (onnxruntime). Medido en la tarea 16 con la enciclopedia completa (496 páginas): 430 s con 2 procesos, 329 s con 3 y 333 s con 4; con 4, la memoria libre mínima baja de 4,0 a 3,45 GB. Por eso `MAX_REFLOW_JOBS = 3`.
- Los JPEG se escriben en `/tmp` y se añaden al zip desde disco (`source_path`), sin cargar el libro entero en memoria.

## 12. Riesgos y verificaciones con el usuario

| Riesgo | Mitigación |
|---|---|
| El EPUB fijo puede verse distinto en Calibre (que no admite bien el formato fijo) y en Kindle | Hito 1 (tras la tarea 10): el usuario prueba cómics en Calibre y en su Kindle antes de seguir. Ya hay un EPUB de prueba en `pruebas/`. |
| Calibre 4.23 es antiguo y el usuario no lo actualizará | Es la versión de destino. Cada hito se prueba en ella, y no se usa nada que necesite un Calibre moderno. El EPUB de prueba de `pruebas/` ya se abrió bien. |
| Reconstrucción imperfecta del texto en maquetaciones de revista | Hito 2 (tras la tarea 16): el usuario revisa la enciclopedia; `--layout fixed` siempre está disponible. |
| PyMuPDF 2.3 es reciente (2026-12-18) | Versión fijada en `uv.lock`; las pruebas cubren las partes de su API que usamos. |
| Sobrecarga de hilos de onnxruntime con varios procesos | `MAX_REFLOW_JOBS = 3`, medido en la tarea 16 (4 procesos no son más rápidos). |
