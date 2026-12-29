"""Finite MP22 experiment: original combat XP across the original split squad.

Only the native combat-credit tail is hooked. Quest awards and the general XP
distributor remain intact. Runtime admission checks the two known human Players,
their campaign faction relation and the three original Actor registrations.
This is a private, exact-image/MP22 candidate, not a stock multiplayer patch.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from tools import campaign_squad_patch as previous

SOURCE_SHA = previous.TARGET_SHA
TARGET_SHA = '1ff5e107f8a147800922e9a69f7c4e9c6d9d964a438b4847705fa94515246dc7'
BASE, SIZE = previous.BASE, previous.SIZE
HOOK, CONTINUE, RETURN = 0x4e05fb, 0x4e0605, 0x4e062b
DISPLACED = bytes.fromhex('8b108bc8ff92dc050000')
ADDRESS, RAW_OFFSET = 0x91e100, 0x51a100
NAME = 'campaign-original-combat-xp-v1.exe'
PROFILE = 'mp05-bufpair-campaign-original-combat-xp-v1'
IMAGE = 'patch01-patch02-v2-campaign-original-squad-combat-xp-v1'
ACTORS = ((656, 22, (1, 38)), (659, 18, (1,)), (1307, 0, (1,)))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class Code:
    """Small deterministic rel32 emitter; no assembler at publication time."""
    def __init__(self, address):
        self.address, self.raw, self.labels, self.fixups = address, bytearray(), {}, []

    def emit(self, value):
        self.raw.extend(bytes.fromhex(value))

    def u32(self, value):
        self.raw.extend(struct.pack('<I', value))

    def label(self, name):
        self.labels[name] = len(self.raw)

    def rel(self, opcode, target):
        self.emit(opcode)
        self.fixups.append((len(self.raw), target))
        self.raw.extend(bytes(4))

    def finish(self):
        for offset, target in self.fixups:
            destination = self.address + self.labels[target] if isinstance(target, str) else target
            struct.pack_into('<i', self.raw, offset, destination-(self.address+offset+4))
        return bytes(self.raw)


def thunk(address=ADDRESS, *, actors=ACTORS, faction_base=0x571, admission_guard=None):
    if admission_guard is not None and (type(admission_guard)is not int or not 0x10000<=admission_guard<=0xffffffff):
        raise ValueError('Exact current-roster admission helper address required')
    if admission_guard is None and (len(actors)!=3 or len({a[0] for a in actors})!=3
            or any(not 0<slot<65536 or not 0<=generation<65536
                   or owners not in ((1,), (38,), (1,38)) for slot,generation,owners in actors)):
        raise ValueError('Finite three-original combat XP profile required')
    if faction_base not in (0x520,0x571):
        raise ValueError('Known native faction table required')
    c = Code(address)
    c.emit('9c60')                         # Save flags/all GPRs during admission.
    # EAX is the native resolved victim. Its +5dc may be another class's method;
    # only the actual Actor class may enter the Actor-specific SP interior.
    c.emit('8138'); c.u32(0x80c1d0); c.rel('0f85', 'fallback')
    c.emit('80bdc907000001'); c.rel('0f85', 'fallback')  # MP only.
    c.emit('80bdb907000001'); c.rel('0f85', 'fallback')  # Native Allow XP.
    c.emit('8b953307000085d2'); c.rel('0f84', 'fallback')
    c.emit('8bc2 05'); c.u32(39*0x15d)
    c.rel('0f82', 'fallback')              # No pointer addition wrap.
    c.emit('3b8537070000'); c.rel('0f87', 'fallback')
    c.emit('8db2'); c.u32(0x15d)           # ESI = Player1.
    c.emit('8dba'); c.u32(38*0x15d)        # EDI = Player38.
    # PUSHFD/PUSHAD add36; native credited Player was [SP+10].
    c.emit('39742434'); c.rel('0f84', 'owner_ok')
    c.emit('397c2434'); c.rel('0f85', 'fallback')
    c.label('owner_ok')
    for reg, index, team in (('be', 1, 1), ('bf', 38, 8)):
        # CMP [ESI/EDI], Player vtable; kind2, index, team and active.
        c.emit('81'+('3e' if reg=='be' else '3f')); c.u32(0x80942c)
        c.rel('0f85', 'fallback')
        for offset, value in ((0x159, 2), (0x3b, index)):
            c.emit('81'+reg); c.u32(offset); c.u32(value)
            c.rel('0f85', 'fallback')
        c.emit('6681'+reg); c.u32(0x39); c.raw.extend(struct.pack('<H', team))
        c.rel('0f85', 'fallback')
        c.emit('80'+reg); c.u32(4); c.emit('01'); c.rel('0f85', 'fallback')
    # Exact established BOS1 <-> Co-op BOS8 friendly relation, not equal teams.
    for offset in (faction_base+1*9+8, faction_base+8*9+1):
        c.emit('80bd'); c.u32(offset); c.emit('0a'); c.rel('0f85', 'fallback')
    if admission_guard is None:
        c.emit('8b954307000085d2'); c.rel('0f84', 'fallback')
        c.emit('8bc2 05'); c.u32((max(a[0] for a in actors)+1)*8)
        c.rel('0f82', 'fallback')
        c.emit('3b8547070000'); c.rel('0f87', 'fallback')
        for slot, generation, owners in actors:
            c.emit('6681ba'); c.u32(slot*8+6); c.raw.extend(struct.pack('<H', generation))
            c.rel('0f85', 'fallback')
            c.emit('8b82'); c.u32(slot*8)
            c.emit('85c0'); c.rel('0f84', 'fallback')
            c.emit('8138'); c.u32(0x80c1d0); c.rel('0f85', 'fallback')
            c.emit('81b8'); c.u32(0x146); c.u32((slot<<16)|generation)
            c.rel('0f85', 'fallback')
            c.emit('83b863010000'); c.raw.append(owners[0])
            if owners == (1, 38):
                c.rel('0f84', 'actor_owner_ok')
                c.emit('83b86301000026')
            c.rel('0f85', 'fallback')
            if owners == (1, 38): c.label('actor_owner_ok')
    else:
        # The composed helper owns current identity/session validation and must
        # preserve FX as well as the native GP/stack state. Reward code below
        # stays byte-for-byte the same computation, assembled at this address.
        c.rel('e8',admission_guard)
        c.emit('85c0');c.rel('0f84','fallback')
    c.emit('619d')
    # Execute the UNCHANGED SP computation with its required eight-byte locals.
    c.emit('8bc8'); c.rel('e8', 'sp_amount')
    c.emit('8944241c 8b9533070000 8db2'); c.u32(0x15d)
    c.emit('8dba'); c.u32(38*0x15d)
    # One award, once per disjoint owning roster; no actor/stat copy or RNG draw.
    c.emit('db44241c d8463f d95e3f db44241c d8473f d95f3f')
    c.emit('83bd2704000000'); c.rel('0f85', RETURN)
    c.emit('8bce'); c.rel('e8', 0x4e0640)
    c.emit('8bcf'); c.rel('e8', 0x4e0640)
    c.rel('e9', RETURN)
    c.label('fallback')
    c.emit('619d'); c.raw.extend(DISPLACED); c.rel('e9', CONTINUE)
    c.label('sp_amount')
    c.emit('83ec08'); c.rel('e9', 0x57d971)
    return c.finish()


def _build(raw):
    if len(raw) != SIZE or digest(raw) != SOURCE_SHA:
        raise ValueError('Exact accepted original-squad executable required')
    if raw[HOOK-BASE:HOOK-BASE+len(DISPLACED)] != DISPLACED:
        raise ValueError('Native combat-credit call differs')
    pe = struct.unpack_from('<I', raw, 60)[0]
    opt, table = pe+24, pe+24+struct.unpack_from('<H', raw, pe+20)[0]
    header = table+5*40
    name, size, rva, rawsize, at = struct.unpack_from('<8s4I', raw, header)
    if ((name, size, rva, rawsize, at) != (b'.aijit\0\0', 0x75, 0x51e000, 4096, 0x51a000)
            or struct.unpack_from('<I', raw, header+36)[0] != 0x60000020
            or raw[at+size:at+rawsize] != bytes(rawsize-size)):
        raise ValueError('Exact owned RX section and unused padding required')
    code = thunk()
    if len(code)+0x100 > rawsize:
        raise ValueError('Combat code exceeds owned RX allocation')
    out = bytearray(raw)
    out[RAW_OFFSET:RAW_OFFSET+len(code)] = code
    struct.pack_into('<I', out, header+8, 0x100+len(code))
    out[HOOK-BASE:HOOK-BASE+len(DISPLACED)] = (b'\xe9'+struct.pack('<i', ADDRESS-HOOK-5)
                                            +b'\x90'*(len(DISPLACED)-5))
    return bytes(out)


def transform(raw, *, reverse=False):
    if type(reverse) is not bool:
        raise ValueError('Explicit transform direction required')
    if reverse:
        if len(raw) != SIZE or digest(raw) != TARGET_SHA:
            raise ValueError('Exact combat XP candidate required')
        out = bytearray(raw)
        pe = struct.unpack_from('<I', raw, 60)[0]
        header = pe+24+struct.unpack_from('<H', raw, pe+20)[0]+5*40
        struct.pack_into('<I', out, header+8, 0x75)
        out[RAW_OFFSET:RAW_OFFSET+len(thunk())] = bytes(len(thunk()))
        out[HOOK-BASE:HOOK-BASE+len(DISPLACED)] = DISPLACED
        result = bytes(out)
        if digest(result) != SOURCE_SHA or _build(result) != raw:
            raise ValueError('Combat XP reversal differs')
        return result
    result = _build(raw)
    if digest(result) != TARGET_SHA:
        raise ValueError('Frozen combat XP candidate differs')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    raw = previous.casualty.speech.exit_patch.patch01.read_regular(a.source.absolute(), 8*1024*1024)
    result = transform(raw)
    if a.output.name != NAME:
        raise ValueError('Exact combat XP output filename required')
    files = previous.casualty.speech.exit_patch.files
    target = files.write_new_output(a.output, result,
                                   output_root=files.ROOT/'poc/integrated-coop-20261108/work')
    if target.read_bytes() != result:
        raise ValueError('Combat XP publication readback differs')
    print(json.dumps(dict(source_sha256=SOURCE_SHA, output_sha256=TARGET_SHA,
                          hook=hex(HOOK), thunk=hex(ADDRESS), thunk_size=len(thunk()),
                          limits='Private MP22 original three-Actor profile only; native validation pending.'), indent=2))


if __name__ == '__main__': main()
