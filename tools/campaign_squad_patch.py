"""Compose the accepted casualty and empty-purchase private diagnostics.

No new native branch is changed. This remains a private campaign experiment,
not a stock multiplayer patch, release guard or final all-squad-loss policy.
"""
import argparse
import hashlib
import json
from pathlib import Path

from tools import campaign_casualty_patch as casualty
from tools import campaign_recruit_patch as recruit

SOURCE_SHA = casualty.TARGET_SHA
TARGET_SHA = 'e4e049e1202e0bad7a16df6da9fc24f174c361dd54210111fc4afb119adc9591'
BASE, SIZE = casualty.BASE, casualty.SIZE
NAME = 'campaign-squad-v1.exe'
PROFILE = 'mp05-bufpair-campaign-squad-v1'
IMAGE = 'patch01-patch02-v2-campaign-exit-speech-casualty-recruit-v1'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def transform(raw, *, reverse=False):
    if (type(reverse) is not bool or len(raw) != SIZE
            or digest(raw) != (TARGET_SHA if reverse else SOURCE_SHA)):
        raise ValueError('Exact finite shared-squad image required')
    result = bytearray(raw)
    for address, old, new in recruit.CHANGES:
        offset = address - BASE
        if result[offset] != (new if reverse else old):
            raise ValueError('Accepted recruitment branch differs')
        result[offset] = old if reverse else new
    result = bytes(result)
    if digest(result) != (SOURCE_SHA if reverse else TARGET_SHA):
        raise ValueError('Shared-squad output identity differs')
    # Independently establish the same composition via the opposite patch order.
    accepted = result if reverse else raw
    other = recruit.transform(casualty.transform(accepted, reverse=True))
    at = casualty.CALL - BASE
    other = other[:at] + casualty.AFTER + other[at + 5:]
    if other != (raw if reverse else result):
        raise ValueError('Accepted patch compositions disagree')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    raw = casualty.speech.exit_patch.patch01.read_regular(args.source.absolute(), 8*1024*1024)
    result = transform(raw)
    if args.output.name != NAME:
        raise ValueError('Exact shared-squad candidate filename required')
    files = casualty.speech.exit_patch.files
    target = files.write_new_output(args.output, result,
                                   output_root=files.ROOT/'poc/campaign-coop-20261105/work')
    if target.read_bytes() != result:
        raise ValueError('Shared-squad output readback differs')
    print(json.dumps(dict(source_sha256=SOURCE_SHA, output_sha256=TARGET_SHA,
                          changed_offsets=[a-BASE for a, _, _ in recruit.CHANGES],
                          limits='Private diagnostic; empty recruitment and casualty suppression '
                                 'are global in this image. No final failure/recruitment policy.'), indent=2))


if __name__ == '__main__':
    main()
