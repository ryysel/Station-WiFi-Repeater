"""Package and verify all stock NAT targets with YAM. Run inside the build directory."""
import os
import hashlib
import io
import json
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile
from pathlib import Path

import yaml

assert __debug__
r = Path.cwd()
dist = r / sys.argv[1]
dist.mkdir()
repo = Path(__file__).resolve().parents[1]
yam = Path(os.environ['YAM']).resolve()
profiles = Path(os.environ['YAM_PROFILES']).resolve()


def sha(b):
    return hashlib.sha256(b).hexdigest()


mf = yaml.safe_load((r / "luna/yam.yaml").read_text())
assert mf["version"] == "0.2.43"
for arch, digest in {
    "arm64": "55c8b5e6c6fd1b1c6b7508b9fcb4f77aa4fa0589ea0f26c784a07eb394aacff3",
    "armhf": "f842854885011be0098f805dcfdc3667483b31635b1d0999481d7557b5274fcb",
}.items():
    assert sha((r / "pcm" / ("luna-pcm-" + arch)).read_bytes()) == digest, arch
version = "0.2.43+wifi.5"
depends = ["yam/luna =" + version]
outputs = []


def pack(board, source, name):
    out = dist / (name + "-" + board + ".yampkg")
    sp.run(
        [
            yam,
            "pack",
            "--profiles",
            profiles,
            "--platform",
            board,
            "--source",
            source,
            "-o",
            out,
        ],
        check=True,
        stdout=sp.DEVNULL,
    )
    with tarfile.open(fileobj=io.BytesIO(sp.check_output(["zstd", "-dc", out]))) as tar:
        m = yaml.safe_load(tar.extractfile("MANIFEST.yaml"))
        files = m["files_sha256"]
        assert m["target"] == board
        if name != "luna":
            assert m["depends"] == depends
        assert all(sha(tar.extractfile("files/" + f).read()) == h for f, h in files.items())
        assert not any(f.endswith((".ko", "/wds-link", "/trial", "/worker")) for f in files)
        if name == "luna":
            assert m["version"] == version and "share/luna/wifi-radio/sta-cap" in files
            for helper in helpers:
                assert "share/luna/wifi-nat/" + helper in files
        else:
            assert m["version"] == "0.1.0-pilot.5"
            assert "share/luna/plugins/station-wifi.repeater/index.html" in files
    outputs.append((out, len(files)))


def install(src, dest):
    dest.parent.mkdir(exist_ok=True, parents=True)
    shutil.copy2(src, dest)
    dest.chmod(0o755)


scripts = ("control", "profile-v1", "interfaces")
programs = ("busybox", "hostapd", "hostapd_cli", "iw", "iptables")
helpers = scripts + programs
for d in json.loads((r / "luna/luna-manifest.json").read_text())["devices"]:
    t = d["yam_target"]
    targets = [t] + {"plum": ["yandexplum"], "cucumber": ["yandexmidi"]}.get(t, [])
    stage = Path(tempfile.mkdtemp(dir=r / "scratch"))
    run = stage / "files"
    shared = run / "share/luna"
    radio = shared / "wifi-radio"
    install(r / "target" / d["target"] / "release" / d["binary"], run / "bin/luna")
    install(r / "luna/tools/luna-postinstall.sh", run / "bin/luna-postinstall")
    for pcm in ["luna-pcm-armhf", "luna-pcm-arm64"]:
        install(r / "pcm" / pcm, shared / pcm)
    tools = r / ("tools-armhf" if t == "mango" else "tools-arm64")
    shutil.copytree(tools / "licenses", shared / "licenses")
    shutil.copy2(r / "luna/media-output/LICENSE", shared / "licenses/media-output.txt")
    shutil.copytree(r / "luna/web", shared / "web")
    install(
        r / ("arm-linux-musleabihf-sta-cap" if t == "mango" else "aarch64-linux-musl-sta-cap"),
        radio / "sta-cap",
    )
    nat = shared / "wifi-nat"
    for n in scripts:
        install(r / "luna/tools/wifi-nat" / n, nat / n)
    for n in programs:
        install(tools / n, nat / n)
    spec = {
        k: mf[k] for k in ("name", "license", "description", "provides", "postinstall", "services")
    }
    spec.update(
        version=version, targets=targets, files={"bin/": "files/bin/", "share/": "files/share/"}
    )
    (stage / "yam.yaml").write_text(yaml.safe_dump(spec, allow_unicode=True, sort_keys=False))
    for target in targets:
        pack(target, stage, "luna")
        pack(target, repo / "panel", "repeater")
assert len(outputs) == 24
print("PASS", len(outputs), "archives,", sum(n for _, n in outputs), "files")

# An offline owner kit is independent of the installed YAM or Luna version.
kit = dist / "radio-check"
kit.mkdir()
for board, arch in [("orion", "arm64"), ("mango", "armhf")]:
    for name, path in [("radio", "bin/luna"), ("probe", "share/luna/wifi-radio/sta-cap")]:
        output = kit / (name + "-" + arch)
        output.write_bytes(sp.check_output([
            "tar", "--zstd", "-xOf", dist / ("luna-" + board + ".yampkg"), "files/" + path
        ]))
        output.chmod(0o755)
shutil.copy2(r / "luna/LICENSE", kit / "LICENSE.luna")
shutil.copy2(repo / "tools/owner.sh", kit / "owner.sh")
shutil.copy2(repo / "docs/REPORT.md", kit / "README.md")


def checksums(folder):
    sums = "".join(f"{sha(p.read_bytes())}  {p.name}\n" for p in sorted(folder.iterdir()) if p.is_file())
    (folder / "SHA256SUMS").write_text(sums)


checksums(kit)
with tarfile.open(dist / "radio-check.tar.gz", "w:gz") as package:
    package.add(kit, arcname=kit.name)
checksums(dist)
