#!/bin/bash
# Build private static executables. No change to system binaries or loader paths.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
case ${1:-} in
  arm64) cross=aarch64-linux-musl; arch=arm64;;
  armhf) cross=arm-linux-musleabihf; arch=arm;;
  *) echo 'Usage: build-tools.sh arm64|armhf' >&2; exit 2;;
esac
jobs=${JOBS:-3}
work=$PWD/build-$1
out=$PWD/tools-$1
mkdir -p "$work" "$out/licenses" sources
while read -r sha url; do
    archive=$PWD/sources/${url##*/}
    if [[ ! -s $archive ]]; then
        curl --fail --location --proto '=https' --proto-redir '=https' "$url" -o "$archive.$$.tmp"
        mv "$archive.$$.tmp" "$archive"
    fi
    echo "$sha  $archive" | sha256sum -c -
    dir=${url##*/}; dir=${dir%.tar.*}
    if [[ ! -d $work/$dir ]]; then tar -xf "$archive" --no-same-owner -C "$work"; fi
    license=COPYING; if [[ $dir = busybox-* ]]; then license=LICENSE; fi
    cp "$work/$dir/$license" "$out/licenses/$dir.txt"
done <"$here/sources.list"
cd "$work"
export CC=$cross-gcc AR=$cross-ar RANLIB=$cross-ranlib STRIP=$cross-strip
export CFLAGS='-Os -ffunction-sections -fdata-sections' PKG_CONFIG_LIBDIR=$work/sys/lib/pkgconfig
unset PKG_CONFIG_PATH
if [[ ! -e sys/lib/libnl-genl-3.a ]]; then
    (cd libnl-3.11.0
     ./configure --host="$cross" --disable-shared --enable-static --disable-cli --prefix="$work/sys"
     make -j"$jobs" lib/libnl-genl-3.la lib/libnl-3.la
     mkdir -p "$work/sys/lib" "$work/sys/include"
     cp lib/.libs/libnl{,-genl}-3.a "$work/sys/lib/"
     cp -a include/netlink "$work/sys/include/")
fi
export LDFLAGS="-static -L$work/sys/lib -Wl,--gc-sections"
if [[ ! -x $out/iw ]]; then
    make -C iw-6.9 -j"$jobs" NO_PKG_CONFIG=1 CC="$CC" EXTRA_CFLAGS="-I$work/sys/include -DCONFIG_LIBNL30" LIBS='-lnl-genl-3 -lnl-3 -lm' LDFLAGS="-static -L$work/sys/lib"
    cp iw-6.9/iw "$out/"
fi
# Upstream hostapd converts a pre-created GO to an AP on startup. A cached
# unpatched binary would silently ignore the controller's driver_params.
go_patch=$here/hostapd-keep-go.patch
if [[ ! -x $out/hostapd || ! -x $out/hostapd_cli ]] || ! cmp -s "$go_patch" "$work/hostapd.applied"; then
    (src=$(mktemp -d "$work/hostapd-go.XXXXXX")
     trap 'rm -rf "$src"' EXIT
     tar -xf "$work/../sources/hostapd-2.11.tar.gz" --strip-components=1 --no-same-owner -C "$src"
     patch --batch --fuzz=0 -p1 -d "$src" <"$go_patch"
     cd "$src/hostapd"
     cat >.config <<CFG
CONFIG_DRIVER_NL80211=y
CONFIG_LIBNL32=y
LIBNL_INC=$work/sys/include
CONFIG_TLS=internal
CONFIG_INTERNAL_LIBTOMMATH=y
CONFIG_NO_RADIUS=y
CONFIG_NO_VLAN=y
CONFIG_NO_ACCOUNTING=y
CONFIG_CTRL_IFACE=y
CONFIG_IEEE80211N=y
CONFIG_IEEE80211AC=y
CFG
     make -j"$jobs" CC="$CC" hostapd hostapd_cli
     cp hostapd hostapd_cli "$out/"
     cp "$go_patch" "$work/hostapd.applied")
fi
unset LDFLAGS
if [[ ! -x $out/busybox ]]; then
    (cd busybox-1.37.0
     bb=(make ARCH="$arch" CROSS_COMPILE="$cross-")
     "${bb[@]}" allnoconfig >/dev/null
     sed -i -E 's/^# CONFIG_(STATIC|LFS|BUSYBOX|UDHCPD|TIMEOUT|FEATURE_UDHCPD_WRITE_LEASES_EARLY|FEATURE_INSTALLER|FEATURE_VERBOSE_USAGE) is not set$/CONFIG_\1=y/' .config
     "${bb[@]}" oldconfig </dev/null >/dev/null
     "${bb[@]}" -j"$jobs" busybox
     cp busybox "$out/")
fi
if [[ ! -x $out/iptables ]]; then
    (cd iptables-1.8.11
     LDFLAGS=-static ./configure --host="$cross" --enable-static --disable-shared --disable-nftables --disable-libnfnetlink --disable-connlabel --disable-ipv6 --prefix="$work/sys"
     make -j"$jobs" LDFLAGS=-all-static
     cp iptables/xtables-legacy-multi "$out/iptables")
fi
for tool in iw hostapd hostapd_cli busybox iptables; do
    "$STRIP" "$out/$tool"
    if readelf -l "$out/$tool" | grep -q INTERP; then echo "Dynamic: $tool" >&2;exit 1;fi
    sha256sum "$out/$tool"
done
