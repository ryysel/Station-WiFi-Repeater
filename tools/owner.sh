#!/bin/sh
# Offline owner diagnostics. First run is read-only.
set -eu
umask 077
cd "$(dirname "$(readlink -f "$0")")"
case $(uname -m) in
    aarch64|arm64) binary=radio-arm64;;
    armv7*|armv8l) binary=radio-armhf;;
    *) echo 'Неизвестная архитектура.' >&2; exit 2;;
esac
verify() {
    sum=$(awk -v path="$1" '$2==path {print $1}' "${2:-SHA256SUMS}")
    [ "${#sum}" = 64 ] && [ "$(sha256sum "$1" |cut -d' ' -f1)" = "$sum" ] || exit 3
}
verify "$binary"
report=$("./$binary" radio-report)
if [ "${1:-report}" = probe ]; then
    case "$report" in *'"probe_allowed":true'*) ;; *) printf '%s\n' "$report"; exit 4;; esac
    helper=probe-${binary#radio-}
    verify "$helper"
    rc=0; "./$helper" wlan0 >/dev/null 2>&1 || rc=$?
    case $rc in 0) answer=rejected;; 10) answer=not-rejected;; *) answer=inconclusive;; esac
    # Do not attribute a result to a different driver after a concurrent change.
    current=$("./$binary" radio-report)
    [ "$current" = "$report" ] || { printf '%s\n' "$current"; exit 4; }
    printf '%s,"guarded_probe":"%s"}\n' "${report%?}" "$answer"
    exit 0
fi
printf '%s\n' "$report"
case "${1:-report}" in
    report) exit 0;;
    *) echo 'Использование: sh owner.sh [report|probe]' >&2; exit 2;;
esac
