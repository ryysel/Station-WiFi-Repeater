#!/bin/sh
# Fake sysfs, no network binaries on PATH, no writes to real /run or /data.
set -eu
umask 077
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
src=$(dirname "$0")/../controller
mkdir -p "$root/bin" "$root/sys/module/vlsicomm" "$root/ctl" "$root/home"
for cmd in awk basename cat cut dirname flock grep head mkdir od readlink sed; do
    ln -s "$(command -v "$cmd")" "$root/bin/$cmd"
done
for script in control profile-v1 interfaces; do
    sed -e "s|/sys/|$root/sys/|g" -e "s|/run/|$root/run/|g" -e "s|/data/|$root/data/|g" \
        "$src/$script" > "$root/ctl/$script"
done
cat > "$root/bin/blocked" <<'SH'
#!/bin/sh
echo unexpected >>"$FIXTURE/changes"
exit 1
SH
chmod +x "$root/bin/blocked"
for cmd in setsid ip iptables; do ln -s blocked "$root/bin/$cmd"; done
for cmd in iw hostapd hostapd_cli busybox; do ln -s ../bin/blocked "$root/ctl/$cmd"; done
cat > "$root/bin/wpa_cli" <<'SH'
#!/bin/sh
if [ "$*" = '-i wlan0 status' ]; then printf 'freq=5220\nwpa_state=COMPLETED\n'; else echo unexpected >>"$FIXTURE/changes"; exit 1; fi
SH
chmod +x "$root/bin/wpa_cli"
call() { FIXTURE=$root PATH=$root/bin WIFI_ENGINE_PID=$$ /bin/sh "$root/ctl/control" "$1"; }
check() {
    call status | grep -q '"reason":"w1_concurrency"'
    if answer=$(printf 'demo\n%064d\n' 0 | call start-psk); then exit 1; fi
    [ "$answer" = '{"error":"w1_concurrency","stage":"preflight"}' ]
    [ ! -e "$root/run/station-wifi-repeater/session" ]
    [ ! -e "$root/changes" ]
}
echo live >"$root/sys/module/vlsicomm/initstate"
check
echo going >"$root/sys/module/vlsicomm/initstate"
mkdir -p "$root/sys/class/net/wlan0/device" "$root/sys/aml_w1_sdio"
ln -s "$root/sys/aml_w1_sdio" "$root/sys/class/net/wlan0/device/driver"
check
echo 'PASS: W1 blocked by live module or driver before network actions'
