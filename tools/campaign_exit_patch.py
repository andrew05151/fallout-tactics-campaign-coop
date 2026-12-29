"""Experimental campaign-only correction of All Alive at Exit Grid in MP.

The native MP branch otherwise tests the invalid SP lead actor and returns false.
Retarget only that branch to the existing selected-player actor iteration. SP
behavior, each living actor's native exit predicate, and PATCH01/02 stay intact.
"""
import argparse
import hashlib
import json
from pathlib import Path

from tools import mission_preservation as files
from tools import patch01

SOURCE_SHA = '8a9fc22a9a6ac89c8c6554ce0ad9e7fb3ee8a015542c3b441207c918cb395291'
TARGET_SHA = '3ab0e03ccca1bb83b74352cca56cf9a40cb4977545459574dfea2fed09062bec'
SIZE = 5353472
BASE, BRANCH, DESTINATION = 0x400000, 0x694a51, 0x694ac7
OFFSET = BRANCH + 1 - BASE
WINDOW_ADDRESS, WINDOW_SIZE = 0x694a49, 0x8e
PROFILE = 'mp05-bufpair-campaign-exit-v1'
IMAGE = 'patch01-patch02-v2-campaign-exit-v1'
NAME = 'campaign-exit-v1.exe'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def transform(raw, *, reverse=False):
    if type(reverse) is not bool or len(raw) != SIZE or digest(raw) != (TARGET_SHA if reverse else SOURCE_SHA):
        raise ValueError('Exact finite combined-patch image required')
    operand = 0x74 if reverse else 0x1e
    if raw[OFFSET-1:OFFSET+1] != bytes((0x75, operand)):
        raise ValueError('Pinned MP conditional branch differs')
    if raw[DESTINATION-BASE:DESTINATION-BASE+10] != bytes.fromhex('8b4424308b0ca88b514b'):
        raise ValueError('Native selected-player actor iteration differs')
    out = raw[:OFFSET] + bytes((0x1e if reverse else 0x74,)) + raw[OFFSET+1:]
    if digest(out) != (SOURCE_SHA if reverse else TARGET_SHA):
        raise ValueError('Finite output identity differs')
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    raw = patch01.read_regular(args.source.absolute(), 8*1024*1024)
    result = transform(raw)
    if args.output.name != NAME:
        raise ValueError('Expected finite campaign exit image filename')
    out = files.write_new_output(args.output, result,
                                 output_root=files.ROOT/'poc/campaign-coop-20261105/work')
    if patch01.read_regular(out, 8*1024*1024) != result:
        raise ValueError('Output read-back differs')
    print(json.dumps(dict(source_sha256=SOURCE_SHA, output_sha256=TARGET_SHA,
                         offset=OFFSET, branch=hex(BRANCH), destination=hex(DESTINATION),
                         bytes_changed=1, limits='Experimental campaign exit predicate only; '
                         'no full-route, final outcome or progression acceptance.'), indent=2))


if __name__ == '__main__':
    main()
