"""Package the engine, relay and inline UI together. No Luna fork or PCM files."""
import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile
import tomllib

import yaml

assert __debug__
r = Path.cwd()
repo = Path(__file__).resolve().parents[1]
plugins = Path('share/luna/plugins')
spec = yaml.safe_load((repo/'yam.yaml').read_text())
engine = 'station-wifi-repeater'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def panel():
    js = (r/'nacl/nacl-fast.min.js').read_bytes()
    assert sha(js) == '3ec535c004aeeb225785d8e93fb33bf99f52e399bd7dfc01969b5629baea5131'
    page = (repo/'panel/plugin/index.html').read_text()
    marker = '<!-- INLINE_TRANSPORT -->'
    assert page.count(marker) == 1
    return page.replace(marker, '<script>\n' + js.decode() + '\n</script>\n<script>\n' +
                        (repo/'panel/transport.js').read_text() + '\n</script>')


def install(src, dest):
    shutil.copyfile(src, dest)
    dest.chmod(0o755)


def stage_files(out, binaries, tools, probe):
    for suffix, folder in [('engine','engine'), ('command','command'), ('repeater','panel/plugin')]:
        plugin = out/plugins/('station-wifi.' + suffix)
        shutil.copytree(repo/folder, plugin)
        mf = tomllib.loads((plugin/'plugin.toml').read_text())
        assert mf['id'] == plugin.name and mf['version'] == spec['version']
        if suffix == 'repeater':
            (plugin/'index.html').write_text(panel())
        else:
            install(binaries/mf['entry'], plugin/mf['entry'])
    dest = out/plugins/'station-wifi.engine/controller'
    dest.mkdir()
    for name in ['control','interfaces','profile-v1']:
        install(repo/'controller'/name, dest/name)
    for name in ['busybox','hostapd','hostapd_cli','iptables','iw']:
        install(tools/name, dest/name)
    install(probe, dest/'sta-cap')
    licenses = out/plugins/'station-wifi.engine/licenses'
    shutil.copytree(tools/'licenses', licenses)
    shutil.copy2(r/'nacl/LICENSE', licenses/'tweetnacl.txt')
    shutil.copy2(repo/'LICENSE', licenses/'repeater.txt')


def pack(dist, stage, board):
    out = dist/('repeater-' + board + '.yampkg')
    sp.run([os.environ['YAM'],'pack','--profiles',os.environ['YAM_PROFILES'],
            '--platform',board,'--source',stage,'-o',out],check=True,stdout=sp.DEVNULL)
    with tarfile.open(fileobj=io.BytesIO(sp.check_output(['zstd','-dc',out]))) as tar:
        mf = yaml.safe_load(tar.extractfile('MANIFEST.yaml'))
        files = mf['files_sha256']
        assert mf['target'] == board and mf['version'] == spec['version']
        assert mf['depends'] == spec['depends'] and mf['name'] == spec['name']
        assert not any(f.endswith('.ko') or f == 'bin/luna' for f in files)
        assert len([f for f in files if f.endswith('/plugin.toml')]) == 3
        for name, digest in files.items():
            member = tar.getmember('files/' + name)
            assert sha(tar.extractfile(member).read()) == digest
            assert sha((stage/'files'/name).read_bytes()) == digest
            if name.endswith(('/'+engine,'/wifi-command','/control','/sta-cap')):
                assert member.mode & 0o111
        return len(files)


def checksums(folder):
    sums = ''.join(f'{sha(p.read_bytes())}  {p.name}\n' for p in sorted(folder.iterdir()) if p.is_file())
    (folder/'SHA256SUMS').write_text(sums)


def main(dist):
    dist.mkdir()
    kit = dist/'radio-check'
    kit.mkdir()
    outputs = []
    for arch, target, cc in [('arm64','aarch64-unknown-linux-musl','aarch64-linux-musl'),
                             ('armhf','armv7-unknown-linux-musleabihf','arm-linux-musleabihf')]:
        binaries = r/'target'/target/'release'
        probe = r/(cc+'-sta-cap')
        install(binaries/engine, kit/('radio-'+arch))
        install(probe, kit/('probe-'+arch))
        with tempfile.TemporaryDirectory(dir=r/'scratch') as path:
            stage = Path(path)
            shutil.copy2(repo/'yam.yaml',stage/'yam.yaml')
            stage_files(stage/'files',binaries,r/('tools-'+arch),probe)
            for board in spec['targets']:
                if (board == 'mango') == (arch == 'armhf'):
                    outputs.append(pack(dist,stage,board))
    assert len(outputs) == 12
    print('PASS', len(outputs), 'archives,', sum(outputs), 'files')
    shutil.copy2(repo/'LICENSE',kit/'LICENSE')
    shutil.copy2(repo/'tools/owner.sh',kit/'owner.sh')
    shutil.copy2(repo/'docs/REPORT.md',kit/'README.md')
    checksums(kit)
    with tarfile.open(dist/'radio-check.tar.gz','w:gz') as archive:
        archive.add(kit,arcname=kit.name)
    checksums(dist)


if __name__ == '__main__':
    main(r/sys.argv[1])
