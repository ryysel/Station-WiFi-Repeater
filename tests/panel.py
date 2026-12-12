"""Run the actual Luna, relay and engine on loopback with an inert controller."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import time
import urllib.request

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import pack


def run(luna, debug):
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder:
        d = Path(folder)
        state = d/'state'
        control = d/'run'
        assert len(str(control/'control.sock').encode()) < 108
        run = d/'yam-run'
        run.mkdir()
        (run/'yam.lock').touch()
        yam = d/'yam'
        pkg = yam/'pkgs/station-wifi/repeater'
        version = pack.spec['version']
        root = pkg/version
        pack.stage_files(root, debug, Path('tools-arm64'), Path('aarch64-linux-musl-sta-cap'))
        engine = root/pack.plugins/'station-wifi.engine'
        shutil.rmtree(engine/'controller')
        backend = engine/'controller/control'
        backend.parent.mkdir()
        shutil.copyfile(pack.repo/'tests/mock_controller.py', backend)
        backend.chmod(0o755)
        (pkg/'current').symlink_to(version)
        (yam/pack.plugins).mkdir(parents=True)
        ids = []
        for p in (root/pack.plugins).iterdir():
            shutil.copytree(p,yam/pack.plugins/p.name,copy_function=lambda src,dst:Path(dst).symlink_to(src))
            ids.append(p.name)
        (state/'plugins').mkdir(parents=True)
        (state/'settings.toml').write_text('allow_plugin_binaries = true\n')
        (state/'plugins/enabled.json').write_text(json.dumps(ids))
        (state/'plugins/services.json').write_text(json.dumps([p for p in ids if p!='station-wifi.command']))
        with (d/'gateway.log').open('wb') as log:
            proc = sp.Popen([luna,'--listen','127.0.0.1:39544','--data-dir',state,
                             '--yam-root',yam,'--yam-run',run],stdout=log,stderr=log,
                            env=dict(os.environ,WIFI_TEST_RUN=str(control)))
            try:
                for _ in range(120):
                    if proc.poll() is not None:
                        break
                    if (control/'control.sock').is_socket():
                        with urllib.request.urlopen('http://127.0.0.1:39544/api/custom-web') as res:
                            if b'station-wifi.repeater' in res.read():
                                break
                    time.sleep(.1)
                else:
                    print((d/'gateway.log').read_text()[-1200:])
                    raise RuntimeError('missing service or panel')
                assert proc.poll() is None
                print('http://127.0.0.1:39544/#plugin/station-wifi.repeater',flush=True)
                for _ in range(1800):
                    if (control/'done').exists() or proc.poll() is not None:
                        break
                    time.sleep(.2)
            finally:
                proc.terminate()
                proc.wait(timeout=25)
        assert not (control/'control.sock').exists()
        if (control/'tested').exists():
            logs = list(d.rglob('*.log*'))
            assert any(f.name=='runtime.log' and b'WF1 box ' in f.read_bytes() for f in logs)
            for pw in [b'fail-only',b'test-only']:
                key = hashlib.pbkdf2_hmac('sha1',pw,b'Luna-WiFi',4096,32).hex().encode()
                for f in logs:
                    assert all(s not in f.read_bytes() for s in [pw,key,b'Luna-WiFi'])
            print('PASS: encrypted relay logs, no credentials or SSID, engine socket removed')


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(), Path('target/debug'))
