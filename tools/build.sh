#!/bin/bash
# Run inside the build directory (see docs/BUILD.md). All outputs stay here.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
: "${YAM:?path to yam}" "${YAM_PROFILES:?YAM platforms directory}"
export CARGO_TARGET_DIR="$PWD/target"
export CC_aarch64_unknown_linux_musl=aarch64-linux-musl-gcc AR_aarch64_unknown_linux_musl=aarch64-linux-musl-ar
export CC_armv7_unknown_linux_musleabihf=arm-linux-musleabihf-gcc AR_armv7_unknown_linux_musleabihf=arm-linux-musleabihf-ar
mkdir -p scratch
export TMPDIR="$PWD/scratch"
for cross in aarch64-linux-musl arm-linux-musleabihf; do
    "$cross-gcc" -Os -s -static -Wall -Wextra -Werror -o "$cross-sta-cap" luna/tools/wifi-radio/sta-cap.c
done
for arch in arm64 armhf; do bash "$here/build-tools.sh" "$arch"; done
(
    cd luna
    for target in aarch64-unknown-linux-musl armv7-unknown-linux-musleabihf; do
        args=()
        for p in $(python3 - "$target" <<'PY'
import json, sys, tomllib
for row in json.load(open('luna-manifest.json'))['devices']:
    if row['target'] == sys.argv[1]:
        print(tomllib.load(open(row['manifest_path'], 'rb'))['package']['name'])
PY
        ); do args+=(-p "$p"); done
        cargo build --locked --release --target "$target" "${args[@]}"
    done
)
python3 "$here/pack.py" "${1:-dist}"
