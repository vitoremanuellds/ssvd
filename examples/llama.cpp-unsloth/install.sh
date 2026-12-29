#!/usr/bin/env bash
# Install: unpack the archive so dest/<version>/ holds its contents.
# ssvd runs this script inside the TMP workspace with $ARCHIVE staged there;
# if <dest>/<version> exists afterwards, ssvd keeps it — otherwise ssvd moves
# TMP into place. Either way dest/<version> appears only when complete.
set -euo pipefail

target="$DEST/$VERSION"
mkdir -p "$target"

case "$ARCHIVE" in
  *.zip) unzip -q "$ARCHIVE" -d "$TMP" ;;
  *.tar.gz) tar -xzf "$ARCHIVE" -C "$TMP" ;;
  *) echo "install: unknown archive format: $ARCHIVE" >&2; exit 1 ;;
esac

# everything extracted except the archive itself joins the version dir
find "$TMP" -mindepth 1 -maxdepth 1 ! -name "$(basename "$ARCHIVE")" \
  -exec mv {} "$target"/ \;
mv "$ARCHIVE" "$target"/