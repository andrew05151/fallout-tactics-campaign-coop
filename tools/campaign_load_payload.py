"""Pure envelope for delivering one existing native save plus saved ownership.

No new save format, database, file paths, network transport or authority: native
package and metadata bytes remain exact. The caller must authenticate the actual
native sender/current lobby and bind expected_digest to that held source before
using decode. An untrusted packet's own digest grants no authority. Publishing
prepared files and acknowledging readiness are separate consequential operations.
"""
from dataclasses import dataclass
import hashlib
import hmac
import json
import re
import struct
import zlib

from tools import campaign_bunker_load as load

MAGIC=b'A2CPSV01'
COMPRESSED_MAGIC=b'A2CPSV02'
# Release V1: the same two forms with the name of the Host's manual save between header and body, so that the Guest can
# keep a copy.  The game reads none of the envelope; without a name the Hotfix 1 forms are written.
LABELED_MAGIC=b'A2CPSV03'
LABELED_COMPRESSED_MAGIC=b'A2CPSV04'
# The name of a save (without ".sav"), as the Host's Load accepts it and as the Guest writes it on its own disk: every name the
# game's Save window can create on Windows as one ordinary file.  The window types printable ASCII and refuses \ / : * ? < > |
# itself; Windows also refuses a quote and reads the device names as devices.  With no separator, nothing else in a name is
# harmful: ".." or a dot or space before ".sav" are part of an ordinary file name.
LONGEST_STEM=240                        # "core/user/save/<stem>.sav" still fits the 260 characters read from the game
_NEVER=frozenset('\\/:*?"<>|')
_DEVICE=re.compile(r'(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9]) *(?:\..*)?',re.IGNORECASE|re.ASCII)


def plain_save_name(stem):
    """Whether ``stem`` + ".sav" is one ordinary file in the folder it is written to, on Windows too."""
    return (1<=len(stem)<=LONGEST_STEM and not _DEVICE.fullmatch(stem)
            and all(' '<=c<='~' and c not in _NEVER for c in stem))
HEADER=struct.Struct('<8sII')
MAX_PACKAGE=8*1024*1024
MAX_OWNERSHIP=65536
MAX_ENVELOPE=HEADER.size+MAX_PACKAGE+MAX_OWNERSHIP
# The native carrier buffer starts at 0xd30000 and the loading curtain keeps its data (function pointers first) from
# 0x1540000, 16 bytes short of MAX_ENVELOPE.  One byte under the buffer, because the Host's file read asks for one byte
# more than the declared size.  ``campaign_transfer_bound`` gives the emitted checks the same limit.
CARRIER_BYTES=0x1540000-0xd30000-1


@dataclass(frozen=True)
class Payload:
    native_package: bytes
    ownership: bytes
    prepared: load.Prepared
    label: str = ''


def digest(raw):
    return hashlib.sha256(raw).digest()


def _sizes(package,ownership):
    if (type(package)is not bytes or not 0<len(package)<=MAX_PACKAGE
            or type(ownership)is not bytes or not 0<len(ownership)<=MAX_OWNERSHIP):
        raise ValueError('Bounded native save and ownership bytes required')


def encode(native_package,ownership,*,roster=False,native_import=False,encounter=False,compress=False,
           allow_authored=False,authored_mode=3,world_map=False,label=''):
    """Keep both inputs byte-exact after existing native/canonical validation."""
    if type(compress)is not bool:raise ValueError('Explicit envelope compression option required')
    if type(encounter)is not bool or encounter and (roster is not True or native_import is not False):
        raise ValueError('Explicit captured encounter roster required')
    if type(allow_authored)is not bool or allow_authored and not encounter:
        raise ValueError('Explicit authenticated authored encounter delivery required')
    if type(authored_mode) is not int or authored_mode not in (1,3) or authored_mode==1 and not allow_authored:
        raise ValueError('Explicit authenticated authored revisit delivery required')
    if (type(world_map) is not bool or world_map
            and (roster is not True or native_import is not False or encounter)):
        raise ValueError('Explicit original world-map delivery required')
    _sizes(native_package,ownership)
    if world_map:
        from tools import campaign_map_checkpoint
        campaign_map_checkpoint.prepare_load(native_package,ownership)
    elif encounter:
        from tools import mission_random_encounter_continuation
        mission_random_encounter_continuation.prepare(native_package,ownership,allow_authored=allow_authored,
                                                      authored_mode=authored_mode)
    else:
        load.prepare(native_package,ownership,roster=roster,native_import=native_import)
    return _pack_validated(native_package,ownership,compress=compress,label=label)


def _pack_validated(native_package,ownership,*,compress,label=''):
    """Frame the exact byte pair already checked by full native preparation."""
    _sizes(native_package,ownership)
    if label and not plain_save_name(label):raise ValueError('Plain save name required')
    name=bytes([len(label)])+label.encode('ascii') if label else b''
    body=native_package+ownership
    result=None
    if compress:
        compressed=zlib.compress(body,level=1)
        if len(compressed)<len(body):
            result=HEADER.pack(LABELED_COMPRESSED_MAGIC if label else COMPRESSED_MAGIC,
                               len(native_package),len(ownership))+name+compressed
    if result is None:
        result=HEADER.pack(LABELED_MAGIC if label else MAGIC,len(native_package),len(ownership))+name+body
    if len(result)>CARRIER_BYTES:raise ValueError('Campaign envelope exceeds the native carrier buffer')
    return result


def decode(raw,expected_digest,*,roster=False,allow_native_import=False,allow_encounter=False,
           allow_authored=False,first_mission_mp22=None,authored_mode=3,world_map=False):
    """Validate integrity and original native graph before returning pure data.

    expected_digest must come from the caller's separately qualified live source
    binding. Hash equality alone is not source authentication or publication.
    """
    if (type(raw)is not bytes or not HEADER.size<len(raw)<=CARRIER_BYTES
            or type(expected_digest)is not bytes or len(expected_digest)!=32):
        raise ValueError('Bounded envelope and externally bound SHA256 required')
    if not hmac.compare_digest(digest(raw),expected_digest):
        raise ValueError('Delivered campaign digest differs')
    magic,package_size,ownership_size=HEADER.unpack_from(raw)
    if not 0<package_size<=MAX_PACKAGE or not 0<ownership_size<=MAX_OWNERSHIP:
        raise ValueError('Exact bounded campaign envelope required')
    body=raw[HEADER.size:]
    label=''
    if magic in (LABELED_MAGIC,LABELED_COMPRESSED_MAGIC):
        label=body[1:1+body[0]].decode('ascii','replace')
        if len(label)!=body[0] or not plain_save_name(label):
            raise ValueError('Plain save name required in the campaign envelope')
        body=body[1+len(label):]
        magic=MAGIC if magic==LABELED_MAGIC else COMPRESSED_MAGIC
    size=package_size+ownership_size
    if magic==COMPRESSED_MAGIC and len(body)<size:
        stream=zlib.decompressobj()
        try:
            body=stream.decompress(body,size+1)
        except zlib.error as error:
            raise ValueError('Invalid compressed campaign envelope')from error
        if not stream.eof or stream.unconsumed_tail or stream.unused_data:
            raise ValueError('Exact compressed campaign stream required')
    elif magic!=MAGIC:
        raise ValueError('Unknown or oversized campaign envelope encoding')
    if len(body)!=size:
        raise ValueError('Exact bounded campaign envelope required')
    native_package,ownership=body[:package_size],body[package_size:]
    if type(allow_native_import)is not bool:raise ValueError('Explicit authenticated import delivery required')
    if type(allow_encounter)is not bool or allow_encounter and roster is not True:
        raise ValueError('Explicit authenticated encounter delivery required')
    if type(allow_authored)is not bool or allow_authored and not allow_encounter:
        raise ValueError('Explicit authenticated authored encounter delivery required')
    if (type(authored_mode) is not int or authored_mode not in (1,3)
            or authored_mode==1 and (not allow_authored or first_mission_mp22 is not None)):
        raise ValueError('Explicit authenticated authored revisit delivery required')
    if (type(world_map) is not bool or world_map and (roster is not True
            or allow_native_import or allow_encounter or first_mission_mp22 is not None)):
        raise ValueError('Explicit authenticated world-map delivery required')
    if world_map:
        from tools import campaign_map_checkpoint
        prepared=campaign_map_checkpoint.prepare_load(native_package,ownership)
        return Payload(native_package,ownership,prepared,label)
    if first_mission_mp22 is not None:
        if roster is not True or type(first_mission_mp22) is not bytes:
            raise ValueError('Explicit authenticated first-mission roster delivery required')
        from tools import campaign_m1_saved_world
        prepared=campaign_m1_saved_world.prepare(native_package,ownership,first_mission_mp22)
        return Payload(native_package,ownership,prepared,label)
    record=json.loads(ownership,object_pairs_hook=load.unique_object)
    if isinstance(record,dict) and 'native_encounter' in record:
        if not allow_encounter:
            raise ValueError('Explicit authenticated encounter delivery required')
        from tools import mission_random_encounter_continuation
        prepared=mission_random_encounter_continuation.prepare(native_package,ownership,
            allow_authored=allow_authored,authored_mode=authored_mode)
    else:
        if authored_mode==1:
            raise ValueError('Typed authored revisit must carry the original encounter')
        imported=allow_native_import and isinstance(record,dict)and 'native_import'in record
        prepared=load.prepare(native_package,ownership,roster=roster,native_import=imported)
    return Payload(native_package,ownership,prepared,label)
