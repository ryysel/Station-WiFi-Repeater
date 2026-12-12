#!/usr/bin/env python3
"""Test double: receives only a derived WPA2 key on stdin, never calls Wi-Fi tools."""
import hashlib
import json
import os
from pathlib import Path
import sys

run = Path(os.environ['WIFI_TEST_RUN'])
state = run/'state'
command = sys.argv[1]
trial = '00000000-0000-4000-8000-000000000001'
value = json.loads(state.read_text()) if state.exists() else dict(
    available=True,nat=True,bridge=False,mode='nat',reason='ok',state='off',session='',profile_supported=True)
if command == 'start-psk':
    ssid, key = sys.stdin.read().splitlines()
    assert ssid == 'Luna-WiFi' and 'LUNA_API_TOKEN' not in os.environ
    def matches(password):
        return hashlib.pbkdf2_hmac('sha1',password,ssid.encode(),4096,32).hex()==key
    if matches(b'fail-only'):
        print(json.dumps({'error':'AP did not start broadcasting','stage':'ready'}))
        sys.exit(1)
    assert matches(b'test-only')
    (run/'tested').touch()
    value.update(session=trial,state='trial',seconds_left=118,ssid_hex=ssid.encode().hex())
elif command in ('stop','confirm','confirm-saved'):
    assert sys.stdin.read() == trial+'\n'
    if command == 'stop':
        value.update(session='',state='off',saved_session='')
    else:
        value.update(state='active',saved_session=trial if command=='confirm-saved' else '')
elif command in ('restore','shutdown'):
    sys.exit(0)
else:
    assert command=='status'
if (run/'w1').exists():
    value.update(available=False,nat=False,reason='w1_concurrency')
state.write_text(json.dumps(value))
print(json.dumps(value))
