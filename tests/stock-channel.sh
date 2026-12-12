#!/bin/sh
# Reject a neighbor's channel, a partial cache, or the wrong stock profile.
set -eu
. "$(dirname "$0")/../controller/interfaces"
ht='BSS 02:00:00:00:00:01(on wlan0) -- associated
 freq: 2447
 * primary channel: 8
 * secondary channel offset: no secondary
 * STA channel width: 20 MHz'
vht='BSS 02:00:00:00:00:02(on wlan0) -- associated
 freq: 5220
 * primary channel: 44
 * secondary channel offset: above
 * channel width: 1 (80 MHz)
 * center freq segment 1: 42'
check() { printf '%s\n' "$1" | stock_channel "$2" "$3"; }
check "$ht" w1-8 2447
check "$vht" w1-44 5220
check "$vht" unisoc44 5220
if check "$vht" w1-8 5220 || check "$ht" unisoc44 2447 || check "$vht" w1-44 5240; then exit 1; fi
if check "${vht%42}58" w1-44 5220 || check "${vht%42}" unisoc44 5220; then exit 1; fi
if check "$ht
$vht" w1-44 5220; then exit 1; fi
if check "$ht
$(echo "$vht" | sed 's/ -- associated//')" w1-44 5220; then exit 1; fi
echo 'PASS: associated BSS, stock profile and channel width'
