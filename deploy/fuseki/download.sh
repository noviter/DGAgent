#!/bin/sh
set -eu
if [ "$1" != "--chksum" ] || [ "$#" -ne 3 ]; then echo "Usage: download.sh --chksum sha1 URL"; exit 1; fi
kind="$2"; url="$3"; name="$(basename "$url")"
curl -sS --fail --location --max-redirs 3 "$url" --output "$name"
curl -sS --fail --location --max-redirs 3 "${url}.${kind}" --output "${name}.${kind}"
checksum="$(cut -d' ' -f1 "${name}.${kind}")"
echo "$checksum  $name" | "${kind}sum" -c
