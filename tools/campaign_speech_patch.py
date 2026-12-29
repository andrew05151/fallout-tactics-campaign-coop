"""Experimental native click-speech path for the campaign MP workflow.

Only the MP-disabled return gate in command17's existing helper changes. The
already tested exit correction, target checks, movement and speech implementation
remain. This is not stock, full-route or campaign-progression acceptance.
"""
import argparse
import json
from pathlib import Path

from tools import campaign_exit_patch as exit_patch

SOURCE_SHA = exit_patch.TARGET_SHA
TARGET_SHA = '079900279e5f7d37c1ea7cebfd506c140d4fff521c8e2977901e152e2f9315c2'
SIZE, BASE = exit_patch.SIZE, exit_patch.BASE
BRANCH, DESTINATION = 0x547582, 0x5475e3
OFFSET = BRANCH-BASE
WINDOW_ADDRESS, WINDOW_SIZE = 0x547577, 0xa4
PROFILE = 'mp05-bufpair-campaign-speech-v1'
IMAGE = 'patch01-patch02-v2-campaign-exit-speech-v1'
NAME = 'campaign-exit-speech-v1.exe'


def transform(raw, *, reverse=False):
    if type(reverse) is not bool or len(raw) != SIZE or exit_patch.digest(raw) != (TARGET_SHA if reverse else SOURCE_SHA):
        raise ValueError('Exact finite campaign image required')
    if raw[OFFSET:OFFSET+2] != bytes((0xeb if reverse else 0x74,0x5f)):
        raise ValueError('Pinned click-speech MP gate differs')
    out = raw[:OFFSET] + bytes((0x74 if reverse else 0xeb,)) + raw[OFFSET+1:]
    if exit_patch.digest(out) != (SOURCE_SHA if reverse else TARGET_SHA):
        raise ValueError('Finite speech image output differs')
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    raw = exit_patch.patch01.read_regular(args.source.absolute(),8*1024*1024)
    result = transform(raw)
    if args.output.name != NAME:
        raise ValueError('Expected finite speech image filename')
    out = exit_patch.files.write_new_output(args.output,result,
              output_root=exit_patch.files.ROOT/'poc/campaign-coop-20261105/work')
    if exit_patch.patch01.read_regular(out,8*1024*1024) != result:
        raise ValueError('Output read-back differs')
    print(json.dumps(dict(source_sha256=SOURCE_SHA,output_sha256=TARGET_SHA,
        offset=OFFSET,before='74',after='eb',destination=hex(DESTINATION),bytes_changed=1,
        limits='Experimental existing click-speech path only; native interaction '
        'and full-route/progression acceptance require actual tests.'),indent=2))


if __name__ == '__main__':
    main()
