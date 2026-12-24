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
