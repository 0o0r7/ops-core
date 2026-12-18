#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo 'usage: read-x-source.sh <public-source-url>' >&2
  exit 2
fi

reader="${XR_BIN:-x-reader}"
# The managed resolver can take just over x-reader's five-second DNS deadline.
# This tunes libc DNS timing; x-reader still validates and pins public IPs.
export RES_OPTIONS="timeout:1 attempts:1"
exec "$reader" "$1" --json
