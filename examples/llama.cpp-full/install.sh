#!/usr/bin/env bash
# Install: unpack the archive so dest/<version>/ holds its contents.
set -euo pipefail

target="$DEST/$VERSION"
mkdir -p "$target"

case "$ARCHIVE" in
  *.zip) unzip -q "$ARCHIVE" -d "$TMP" ;;
  *.tar.gz) tar -xzf "$ARCHIVE" -C "$TMP" ;;
  *) echo "install: unknown archive format: $ARCHIVE" >&2; exit 1 ;;
esac

find "$TMP" -mindepth 1 -maxdepth 1 ! -name "$(basename "$ARCHIVE")" \
  -exec mv {} "$target"/ \;
mv "$ARCHIVE" "$target"/