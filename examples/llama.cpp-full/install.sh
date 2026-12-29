#!/usr/bin/env bash
# Install: unpack the archive inside the TMP workspace; ssvd moves TMP into
# dest/<version>, so the version dir ends up holding the unpacked contents
# plus the archive itself. dest belongs to ssvd alone — never write to $DEST.
set -euo pipefail

case "$ARCHIVE" in
  *.zip) unzip -q "$ARCHIVE" -d "$TMP" ;;
  *.tar.gz) tar -xzf "$ARCHIVE" -C "$TMP" ;;
  *) echo "install: unknown archive format: $ARCHIVE" >&2; exit 1 ;;
esac