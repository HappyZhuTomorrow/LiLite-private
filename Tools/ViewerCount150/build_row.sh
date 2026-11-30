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
aarch64-linux-gnu-as "$source_dir/AudioResume.s" -o "$tmp/resume.o"
aarch64-linux-gnu-as "$source_dir/CardCover.s" -o "$tmp/card.o"
aarch64-linux-gnu-ld -e _LiLite150DetailRow -Ttext=0x103310100 \
    --section-start=.lilite_resume=0x103310190 \
    --section-start=.lilite_clock=0x103310280 \
    --section-start=.lilite_reset=0x1033103c0 \
    --section-start=.lilite_retry=0x1033103e0 \
    --section-start=.lilite_card=0x103310420 \
    --defsym=LiLite150OriginOffset=0x1035a2448 \
    --defsym=LiLite150CoverMarkerOffset=0x1035a21d8 \
    --defsym=LiLite150CardSource=0x1012d9588 \
    --defsym=LiLite150LayoutIfNeeded=0x10297d100 \
    --defsym=LiLite150WeakLoadStrong=0x10296dfbc \
    --defsym=LiLite150ObjCRelease=0x10296ced0 \
    --defsym=LiLite150CardCoverGOT=0x1034ccd30 \
    --defsym=LiLite150ReleaseX19=0x10296dc5c \
    --defsym=LiLite150CoreIdle=0x1030e3324 \
    --defsym=LiLite150AudioPTS=0x1030e300d \
    --defsym=LiLite150GetProperty=0x102810f60 \
    --defsym=_LiLite150CIDStateCache=0x1035393a0 \
    --defsym=_LiLite150CIDStateTypeRef=0x1029b5f00 \
    --defsym=_LiLite150ResolveType=0x1000075a8 \
    --defsym=_LiLite150StateGet=0x1029694a4 \
    --defsym=_LiLite150ViewerGOT=0x1034ccd28 \
    "$tmp/detail.o" "$tmp/resume.o" "$tmp/card.o" -o "$tmp/detail.elf"
aarch64-linux-gnu-objcopy -O binary --only-section=.text --only-section=.lilite_resume \
    --only-section=.lilite_clock --only-section=.lilite_reset --only-section=.lilite_retry \
    --only-section=.lilite_card \
    "$tmp/detail.elf" "$tmp/detail.bin"
mkdir -p -- "$(dirname -- "$output")"
mv -fT -- "$tmp/detail.bin" "$output"
