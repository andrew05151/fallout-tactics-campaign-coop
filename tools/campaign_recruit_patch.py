"""Diagnostic: let MP14 submit an empty purchased roster for preplaced soldiers.

Retarget only two UI first-slot failure branches to the existing enabled path.
Native submission still validates/skips slots. This image permits empty purchases
globally in MP recruitment; use only the pinned isolated MP14 experiment.
"""
import argparse
import hashlib
import json
from pathlib import Path

from tools import campaign_speech_patch as speech

BASE=0x400000
SOURCE_SHA=speech.TARGET_SHA
TARGET_SHA='1f6f204e335da7531ee44ca752e0c5c2def263ee06b3257dea24a48aebd75ce7'
SIZE=speech.SIZE
CHANGES=((0x4d8ab1,0x0c,0x05),(0x4d8ab6,0x07,0x00))
DESTINATION=0x4d8ab7
WINDOW_ADDRESS,WINDOW_SIZE=0x4d8a89,0x43
NAME='campaign-recruit-empty-v1.exe'
PROFILE='mp05-bufpair-campaign-recruit-empty-v1'
IMAGE='patch01-patch02-v2-campaign-exit-speech-recruit-empty-v1'


def digest(raw):return hashlib.sha256(raw).hexdigest()


def transform(raw,*,reverse=False):
    if type(reverse) is not bool or len(raw)!=SIZE or digest(raw)!=(TARGET_SHA if reverse else SOURCE_SHA):
        raise ValueError('Exact finite campaign recruitment image required')
    out=bytearray(raw)
    for address,old,new in CHANGES:
        at=address-BASE
        if raw[at-1]!=(0x75 if address==0x4d8ab1 else 0x74) or raw[at]!=(new if reverse else old):
            raise ValueError('Native first-slot branches differ')
        out[at]=old if reverse else new
    if raw[DESTINATION-BASE:DESTINATION-BASE+5]!=bytes.fromhex('b801000000'):
        raise ValueError('Native enabled path differs')
    if digest(out)!=(SOURCE_SHA if reverse else TARGET_SHA):raise ValueError('Exact output identity differs')
    return bytes(out)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    raw=speech.exit_patch.patch01.read_regular(args.source.absolute(),8*1024*1024)
    result=transform(raw)
    if args.output.name!=NAME:raise ValueError('Exact candidate filename required')
    target=speech.exit_patch.files.write_new_output(args.output,result,
                      output_root=speech.exit_patch.files.ROOT/'poc/campaign-coop-20261105/work')
    if target.read_bytes()!=result:raise ValueError('Output readback differs')
    print(json.dumps(dict(source_sha256=SOURCE_SHA,output_sha256=TARGET_SHA,changed_offsets=[x[0]-BASE for x in CHANGES],
                         limits='Diagnostic empty-purchase UI gate only; no native shared-squad acceptance.'),indent=2))


if __name__=='__main__':main()
