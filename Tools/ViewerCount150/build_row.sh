#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 1 || -z "$1" ]]; then
    echo "Usage: $0 OUTPUT.bin" >&2
    exit 2
fi

source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
output=$1
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT

aarch64-linux-gnu-as "$source_dir/DetailRow.s" -o "$tmp/detail.o"
aarch64-linux-gnu-ld -e _LiLite150DetailRow -Ttext=0x103310100 \
    --defsym=_LiLite150CIDStateCache=0x1035393a0 \
    --defsym=_LiLite150CIDStateTypeRef=0x1029b5f00 \
    --defsym=_LiLite150ResolveType=0x1000075a8 \
    --defsym=_LiLite150StateGet=0x1029694a4 \
    --defsym=_LiLite150ViewerGOT=0x1034ccd28 \
    "$tmp/detail.o" -o "$tmp/detail.elf"
aarch64-linux-gnu-objcopy -O binary --only-section=.text "$tmp/detail.elf" "$tmp/detail.bin"
mkdir -p -- "$(dirname -- "$output")"
mv -fT -- "$tmp/detail.bin" "$output"
