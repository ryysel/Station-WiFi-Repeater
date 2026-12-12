#!/bin/bash
# Run inside an empty work directory; Luna itself is not a build input.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
: "${YAM:?path to yam}" "${YAM_PROFILES:?YAM platforms directory}"
export CARGO_TARGET_DIR="$PWD/target"
export CC_aarch64_unknown_linux_musl=aarch64-linux-musl-gcc AR_aarch64_unknown_linux_musl=aarch64-linux-musl-ar
export CC_armv7_unknown_linux_musleabihf=arm-linux-musleabihf-gcc AR_armv7_unknown_linux_musleabihf=arm-linux-musleabihf-ar
export CARGO_TARGET_AARCH64_UNKNOWN_LINUX_MUSL_LINKER=$CC_aarch64_unknown_linux_musl
export CARGO_TARGET_ARMV7_UNKNOWN_LINUX_MUSLEABIHF_LINKER=$CC_armv7_unknown_linux_musleabihf
mkdir -p scratch sources
export TMPDIR="$PWD/scratch"
for cross in aarch64-linux-musl arm-linux-musleabihf; do
    "$cross-gcc" -Os -s -static -Wall -Wextra -Werror -o "$cross-sta-cap" "$here/../controller/sta-cap.c"
done
for arch in arm64 armhf; do bash "$here/build-tools.sh" "$arch"; done
archive=sources/tweetnacl-1.0.3.tgz
if [[ ! -s $archive ]]; then
    curl -fsSL --proto '=https' --proto-redir '=https' https://registry.npmjs.org/tweetnacl/-/tweetnacl-1.0.3.tgz -o "$archive.tmp"
    mv "$archive.tmp" "$archive"
fi
echo "5f8dc49cb4483e206ba3ebb22abbccfc0218c59b60fc78cce24197ced5b9e102  $archive" | sha256sum -c -
mkdir -p nacl
tar -xf "$archive" -C nacl --strip-components=1 package/nacl-fast.min.js package/LICENSE
for target in aarch64-unknown-linux-musl armv7-unknown-linux-musleabihf; do
    cargo build --manifest-path "$here/../Cargo.toml" --locked --release --bins --target "$target"
done
python3 "$here/pack.py" "${1:-dist}"
