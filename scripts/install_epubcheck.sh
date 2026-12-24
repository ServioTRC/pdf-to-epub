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
