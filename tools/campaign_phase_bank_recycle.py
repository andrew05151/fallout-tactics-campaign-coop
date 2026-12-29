"""Alpha 4 layer: the shared dialogue / barter phase banks are recycled, and a lap generation travels in the same native player
record as the phase byte, so a World has no shared-session capacity (owner decision 2026-12-04; investigation
``poc/alpha4/capacity`` on ``alpha4/interaction-capacity-investigation``).

Problem.  The wire phase byte is ``epoch * 9 + phase`` (phases 19..27) in the native ready byte ``Client+0x104``.  The epoch
``D+0x100`` moved on once per bound session and was never reused, so a record had 25 or 26 sessions per World (``pf12`` refuses at the
bound; before that, epoch 26 overflowed the byte).

Facts this rests on (static on ``pf12`` ``e242e53f``, native on Wine):

* The byte is not sent alone.  ``0x6347a0`` sends the whole 55-byte player record ``Client+0x103..0x139`` (message 0x64,
  guaranteed); the Host's Server stores it and sends every member's whole record back in one list message (``0x632691``: 0x37 bytes
  per member, copied whole into the peer nodes at ``node+8`` and, for the own id, back over ``Client+0x103``).  A second byte of that
  record therefore arrives **with** the phase byte, never before or after it.
* Record byte 0x28 (``Client+0x12b``, ``node+0x30``) is the 32nd byte of the name field.  Every native writer of the name is
  ``strncpy(Client+0x10c, name, 31)`` (``0x637d3c`` and ``0x637f91`` while a Client is constructed, ``0x6326de`` in the list echo),
  which never reaches it.  No other instruction uses it.
* Every live phase page has the same five epoch instructions (one template): the test of the own byte against the previous bank
  (session setup), the encoder, the bound, the increment and the peer decoder.
* All four record pages are cleared in blocks that contain ``D+0x100..0x11f`` wherever the epoch is cleared (Bunker ``0x160da6b``,
  missions ``0x15c0147`` / ``0x15df147`` / ``0x167d005``); ``D+0x114..0x11f`` are zero and unreferenced before this layer.

Rule (per record, four instructions re-pointed in its live page; no other layer is touched):

* **Increment**: ``epoch = (epoch + 1) mod 25``; a wrap increments the lap ``D+0x114``.  The epoch stays below every existing bound
  (the page's own, the direct Bunker barter's, the encounter merchants' and the field barter's), which remain and cannot fire.
* **Publish**: the instruction that writes the phase byte also writes the lap's low byte to ``Client+0x12b``; while that byte is not
  zero it first writes a terminator to ``Client+0x12a``, so nothing can read a name on into the lap byte.  (While it is zero it is
  itself the native terminator of a 31-character name, which then stays whole; from the first lap on such a name shows 30.)
* **Decode**: a peer value other than native 1 counts only when the lap byte of the SAME peer record equals this game's lap.  In the
  last bank the next bank's open is bank 0 of lap + 1 (wire value 19 with the peer's lap byte = lap + 1): it is handed on as the
  existing "next bank's open" (28).  Anything else is the existing "ignored" (also counted in ``D+0x118``).
* **Setup**: the own-byte test takes bank 24 as the bank before bank 0 once a lap has been completed.

A second session limit, hidden behind the epoch bound: the receive routine of a conversation's Barter button (the "merchant open"
message, Bunker record only: Bunker merchants and the T01-T04 encounter merchants) accepted at most 32 messages per World
(``cmp [D+0x208],32 ; jae``), so the 33rd conversational barter did nothing and the message appeared as chat.  Found natively by the
100-interaction run on the first integrated build.  The count is read by nothing else; the jump is removed.  Every other test of that
routine (open record, hold, one open per session, exact speech window, actor and merchant) stays.

Identity and the lap byte's period.  (lap, epoch) names a session of one record within one World runtime; a value of an earlier use
of the same bank carries another lap byte in the same record and is ignored.  The byte repeats after 256 laps = 6400 sessions: only a
peer record exactly that old (or a multiple) could be taken for current.  A peer record is not a queue: each game holds the latest
record the Server sent, every shared session needs the partner's own publications to open and to close, and a session that does not
get them ends the game within 20 s or is retired together with its Client words.  So a record 6400 sessions old would need 6399
sessions to finish on this game while nothing newer from the partner arrived.  This is a bound on the native lifecycle, not
unlimited stale-record protection.  Lap and epoch are cleared together by every existing reset, and the admission count ``D+0x104``
(layer 42's wire identity, the Recruits fingerprint) is untouched and stays monotone.

``D+0x114`` lap, ``D+0x118`` peer values ignored for their lap, ``D+0x11c`` wraps, ``D+0x208`` merchant-open messages accepted.
"""
import re
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

BANKS = 25
READY, NAME_LAST, LAP_BYTE = 0x104, 0x12a, 0x12b          # Client: phase byte, 31st name byte, the name field's 32nd byte
NODE_LAP = LAP_BYTE - 0x103 + 8                           # the same byte in a member node (record at node+8)
# context record -> the live phase page of that context (the older page of each context is a row of jumps into it)
LIVE = {0x945000: (0x944000, 0x945000), 0xa45000: (0x1556000, 0x1557000), 0xb45000: (0x15bc000, 0x15bd000), 0xc45000: (0x15d9000, 0x15da000)}
EPOCH, LAP, STALE, WRAPS = 0x100, 0x114, 0x118, 0x11c
HOOKS = ('setup', 'increment', 'decode', 'publish')
BUNKER = 0xa45000
OPENS, OPEN_PAGE, OPEN_BOUND = 0x208, (0x1557000, 0x1558000), 32     # the Bunker record's live receive routine of "merchant open"
OPEN_SPAN = (0x1557345, 6)                                            # its jae
# Literal spans of the four records (the launcher has no assembler); the tests compare them with the sites found by pattern.
HOOK_SPANS = ((0x9443d6, 7), (0x944b26, 6), (0x944b48, 6), (0x9448c2, 6), (0x15562a4, 7), (0x1556a83, 6), (0x1556aa5, 6), (0x155681f, 6),
              (0x15bc2a4, 7), (0x15bc999, 6), (0x15bc9bb, 6), (0x15bc735, 6), (0x15d92a4, 7), (0x15d9999, 6), (0x15d99bb, 6), (0x15d9735, 6),
              OPEN_SPAN)


def open_bound(raw):
    """The jump that refused a merchant-open message after the 32nd of a World: (site, length)."""
    lo, hi = OPEN_PAGE
    page = raw[offset(raw, lo, hi - lo):][:hi - lo]
    count = struct.pack('<I', BUNKER + OPENS)
    found = [m.start() for m in re.finditer(re.escape(b'\x83\x3d' + count + bytes([OPEN_BOUND]) + b'\x0f\x83') + b'....' + re.escape(b'\xff\x05' + count),
                                            page, re.S)]
    if len(found) != 1:
        raise ValueError(f'Exact merchant-open bound required ({len(found)})')
    return lo + found[0] + 7, 6


def _jcc(page, at, short, near):
    """Target and length of the conditional jump at ``at`` (page offset): short ``short xx`` or near ``0f near rel32``."""
    if page[at] == short:
        return at + 2 + struct.unpack_from('<b', page, at + 1)[0], 2
    if page[at] == 0x0f and page[at + 1] == near:
        return at + 6 + struct.unpack_from('<i', page, at + 2)[0], 6
    raise ValueError('Exact conditional jump required')


def sites(raw, d):
    """The four epoch instructions of the record's live page: {name: (site, length, {label: address})}."""
    lo, hi = LIVE[d]
    page = raw[offset(raw, lo, hi - lo):][:hi - lo]
    e = struct.pack('<I', d + EPOCH)

    def one(pattern, name):
        found = [m.start() for m in re.finditer(pattern, page, re.S)]
        if len(found) != 1:
            raise ValueError(f'Exact {name} instruction required in the page of {d:#x} ({len(found)})')     # also refuses a second application
        return found[0]
    out = {}
    # setup: cmp dword [E],0 ; je bad ; movzx eax,byte [ecx+0x104] ; mov edx,[E] ; dec edx ; imul edx,edx,9
    at = one(re.escape(b'\x83\x3d' + e + b'\x00') + b'(?:\x74.|\x0f\x84....)' + re.escape(b'\x0f\xb6\x81\x04\x01\x00\x00\x8b\x15' + e + b'\x4a\x6b\xd2\x09'), 'setup')
    bad, n = _jcc(page, at + 7, 0x74, 0x84)
    out['setup'] = (lo + at, 7, dict(bad=lo + bad, imul=lo + at + 7 + n + 7 + 6 + 1))
    # increment: inc dword [E] ; mov edi,D ; mov ecx,64
    at = one(re.escape(b'\xff\x05' + e + b'\xbf' + struct.pack('<I', d) + b'\xb9\x40\x00\x00\x00'), 'increment')
    out['increment'] = (lo + at, 6, dict(back=lo + at + 6))
    # decode: mov edx,[E] ; imul edx,edx,9 ; sub eax,edx ; cmp eax,19 ; jb ignored ; cmp eax,27 ; jbe decoded ; cmp eax,28
    at = one(re.escape(b'\x8b\x15' + e + b'\x6b\xd2\x09\x29\xd0\x83\xf8\x13') + b'(?:\x72.|\x0f\x82....)' + re.escape(b'\x83\xf8\x1b')
             + b'(?:\x76.|\x0f\x86....)' + re.escape(b'\x83\xf8\x1c'), 'decode')
    ignored, n = _jcc(page, at + 14, 0x72, 0x82)
    _, k = _jcc(page, at + 14 + n + 3, 0x76, 0x86)
    out['decode'] = (lo + at, 6, dict(ignored=lo + ignored, imul=lo + at + 6, next_open=lo + at + 14 + n + 3 + k))
    # publish: imul edx,[E],9 ; add edx,ebx ; ... ; mov [ecx+0x104],dl   (the one write of the encoded byte)
    at = one(re.escape(b'\x6b\x15' + e + b'\x09\x01\xda'), 'encoder')
    write = page.find(b'\x88\x91\x04\x01\x00\x00', at, at + 0x60)
    if write < 0 or page.count(b'\x88\x91\x04\x01\x00\x00') != 1:
        raise ValueError(f'Exact phase byte write required in the page of {d:#x}')
    out['publish'] = (lo + write, 6, dict(back=lo + write + 6))
    words = offset(raw, d + LAP, 12)
    if raw[words:words + 12] != bytes(12):
        raise ValueError('Zero-filled lap words required')
    return out


def source(found):
    names = ','.join(f'{name}_{n}' for n in range(len(found)) for name in HOOKS)
    text = f'.intel_syntax noprefix\n.section .text,"ax"\n.global {names}\n'
    for n, (d, s) in enumerate(found.items()):
        e, lap, stale, wraps = d + EPOCH, d + LAP, d + STALE, d + WRAPS
        text += f'''
# ---- record {d:#x} ----
# session setup: ECX = the Client, its phase byte is not native 1.  The bank before bank 0 is bank {BANKS - 1} of the lap before.
setup_{n}:
 movzx eax,byte ptr [ecx+{READY:#x}]
 mov edx,[{e:#x}]
 test edx,edx
 jnz setup_previous_{n}
 cmp dword ptr [{lap:#x}],0
 je {s['setup'][2]['bad']:#x}
 mov edx,{BANKS}
setup_previous_{n}:
 dec edx
 jmp {s['setup'][2]['imul']:#x}

# a bound record is replaced or retired: the next bank; after the last one, bank 0 of the next lap
increment_{n}:
 inc dword ptr [{e:#x}]
 cmp dword ptr [{e:#x}],{BANKS}
 jb increment_done_{n}
 mov dword ptr [{e:#x}],0
 inc dword ptr [{lap:#x}]
 inc dword ptr [{wraps:#x}]
increment_done_{n}:
 jmp {s['increment'][2]['back']:#x}

# peer decode: EAX = the peer's raw byte (not 1), ESI = the peer's member node; EDX is free
decode_{n}:
 cmp dword ptr [{e:#x}],{BANKS - 1}
 jne decode_lap_{n}
 cmp eax,19
 jne decode_lap_{n}
 movzx edx,byte ptr [esi+{NODE_LAP:#x}]
 dec edx
 cmp dl,[{lap:#x}]
 jne decode_stale_{n}
 mov eax,28
 jmp {s['decode'][2]['next_open']:#x}
decode_lap_{n}:
 mov dl,[esi+{NODE_LAP:#x}]
 cmp dl,[{lap:#x}]
 jne decode_stale_{n}
 mov edx,[{e:#x}]
 jmp {s['decode'][2]['imul']:#x}
decode_stale_{n}:
 inc dword ptr [{stale:#x}]
 jmp {s['decode'][2]['ignored']:#x}

# the one write of the encoded phase byte (ECX = the Client, DL = the byte): the lap rides in the same record.  A non-zero lap byte
# takes the place of the native terminator of a 31-character name, so the name is ended one byte earlier first.
publish_{n}:
 mov [ecx+{READY:#x}],dl
 pushfd
 push eax
 mov al,[{lap:#x}]
 test al,al
 jz publish_lap_{n}
 mov byte ptr [ecx+{NAME_LAST:#x}],0
publish_lap_{n}:
 mov [ecx+{LAP_BYTE:#x}],al
 pop eax
 popfd
 jmp {s['publish'][2]['back']:#x}
'''
    return text


def build(address, found):
    machine, labels = emitter.assemble(source(found), address, 'setup_0')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded phase bank page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    found = {d: sites(raw, d) for d in LIVE}
    machine, labels = build(hotfix.next_page_address(raw), found)
    patches = []
    for n, s in enumerate(found.values()):
        for name, (site, length, _) in s.items():
            patches.append((site, b'\xe9' + hotfix.rel32(site, labels[f'{name}_{n}']) + b'\x90' * (length - 5)))
    site, length = open_bound(raw)
    patches.append((site, b'\x90' * length))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
