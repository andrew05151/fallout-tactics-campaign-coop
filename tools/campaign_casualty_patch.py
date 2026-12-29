"""Private campaign diagnostic: skip automatic competitive casualty victory.

CAMP23 reproduces a guest casualty ending normal MP12 while the host squad and
Horus live. Skip only the call to 0x4fce80 at 0x4fcbcf. Keep statistics, other
native rules, explicit script outcomes and existing synchronization fixes.
This globally changes that call in this private image; it is not a PvP patch or
final campaign failure policy. All-squad loss and other branches need validation.
"""
import argparse
import hashlib
import json
from pathlib import Path

from tools import campaign_speech_patch as speech

SOURCE_SHA = speech.TARGET_SHA
TARGET_SHA = '350fb3386207797a7feead6eeb0a0ebece43e62e5e146feb324931f998eac974'
SIZE, BASE = speech.SIZE, speech.exit_patch.BASE
CALL, CALLEE = 0x4fcbcf, 0x4fce80
BEFORE, AFTER = bytes.fromhex('e8ac020000'), b'\x90'*5
WINDOW_ADDRESS, WINDOW_SIZE = 0x4fcac2, 0x129
NAME = 'campaign-casualty-v1.exe'
PROFILE = 'mp05-bufpair-campaign-casualty-v1'
IMAGE = 'patch01-patch02-v2-campaign-exit-speech-casualty-v1'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def transform(raw, *, reverse=False):
    if type(reverse) is not bool or len(raw) != SIZE or digest(raw) != (TARGET_SHA if reverse else SOURCE_SHA):
        raise ValueError('Exact finite casualty candidate image required')
    at = CALL-BASE
    if raw[at:at+5] != (AFTER if reverse else BEFORE):
        raise ValueError('Pinned automatic casualty winner call differs')
    out = raw[:at] + (BEFORE if reverse else AFTER) + raw[at+5:]
    if digest(out) != (SOURCE_SHA if reverse else TARGET_SHA):
        raise ValueError('Exact casualty image output differs')
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    raw = speech.exit_patch.patch01.read_regular(args.source.absolute(), 8*1024*1024)
    result = transform(raw)
    if args.output.name != NAME:
        raise ValueError('Expected finite casualty image filename')
    target = speech.exit_patch.files.write_new_output(args.output, result,
                         output_root=speech.exit_patch.files.ROOT/'poc/campaign-coop-20261105/work')
    if target.read_bytes() != result:
        raise ValueError('Casualty output read-back differs')
    print(json.dumps(dict(source_sha256=SOURCE_SHA, output_sha256=TARGET_SHA,
                          call=hex(CALL), callee=hex(CALLEE), changed_bytes=5,
                          limits='Private MP12 diagnostic; native casualty/script/failure/full-route tests pending.'), indent=2))


if __name__ == '__main__':
    main()
