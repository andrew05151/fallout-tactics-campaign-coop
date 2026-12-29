"""Alpha 3.1 hotfix candidate: block the unsynchronised "take an item back out of the offer box" move.

Alpha 3 synchronises merchant barter by hooking the stock move routine ``0x456f20`` (inventory list -> offer box) and
its quantity point ``0x457058``: the initiator applies the move locally, sends it with a pre-state hash and waits for the
peer's ack.  Clicking an item that is already in an offer box instead reaches the sibling move routine ``0x457290`` from
four GUI click callbacks.  That routine was never hooked, so it ran natively on the clicking machine only.  The two
barter windows then differ (offer box contents and price fields), the next synchronised action fails the receiver's
pre-state hash check (``trade.error 2``), and the initiator stays ``pending``: every later Offer/Done click is blocked
and counted, the World stays paused behind the modal barter window.  Human playtest 1 (Host log 2026-11-22 21:13:28.9,
``happyPie`` returned with a new item id between the third and fourth sent actions) and a native Wine Host+Guest repro
show exactly this sequence.

This layer hooks ``0x457290`` and, only while a shared merchant barter is active (merchant state 1..3 in this
co-op World/Game) and only when the caller is one of the four click callbacks, returns without moving anything and
counts it in the existing ``rejected`` word.  Every other caller (internal cleanup paths) and every context outside the
shared barter runs the original instructions unchanged.  Staged goods that are not offered return through Done, as for
the already blocked Cancel/Gamble control.  No wire format, ownership, price or inventory logic changes.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_pe_layout as layout
from tools.campaign_session_lifecycle import offset

SITE = 0x457290
ORIGINAL = bytes.fromhex('64a100000000')          # mov eax,fs:0
CONTINUE = SITE + len(ORIGINAL)
# Return addresses of the four click-callback calls of 0x457290 (call sites 0x4555f2, 0x455683, 0x455772, 0x455803).
CLICK_CALLS = (0x4555f2, 0x455683, 0x455772, 0x455803)
CLICK_RETURNS = tuple(call + 5 for call in CLICK_CALLS)
STORY = 0xa45000                                   # story/barter data page
MERCHANT = STORY + 600                             # merchant state word (m.state in the recorder)
REJECTED = STORY + 768 + 44                        # trade.rejected
PAGE = 4096


def source():
    compare = ''.join(f' cmp eax,{value:#x}\n je block\n' for value in CLICK_RETURNS)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global guard
guard:
 pushfd
 pushad
 cmp dword ptr [{MERCHANT:#x}],1
 jb original
 cmp dword ptr [{MERCHANT:#x}],3
 ja original
 mov eax,[0x8bc564]
 test eax,eax
 jz original
 cmp eax,[{STORY + 4:#x}]
 jne original
 cmp byte ptr [eax+0x7c9],1
 jne original
 mov eax,[0x8bc384]
 test eax,eax
 jz original
 cmp eax,[{STORY + 8:#x}]
 jne original
 mov eax,[esp+36]
{compare} jmp original
block:
 inc dword ptr [{REJECTED:#x}]
 popad
 popfd
 ret
original:
 popad
 popfd
 .byte 0x64,0xa1,0x00,0x00,0x00,0x00
 jmp {CONTINUE:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'guard')
    if len(machine) > PAGE:
        raise ValueError('Bounded barter un-stage guard page exceeded')
    return machine + bytes(PAGE - len(machine)), labels['guard']


def plan(raw):
    """The one hook-site patch and the emitted page, after verifying every predecessor byte."""
    meta = layout.inspect(raw)
    address = 0x400000 + meta['size_of_image']
    machine, guard = build(address)
    at = offset(raw, SITE, len(ORIGINAL))
    if raw[at:at + len(ORIGINAL)] != ORIGINAL:
        raise ValueError('Exact original barter move routine entry required at 0x457290')
    for call in CLICK_CALLS:
        at = offset(raw, call, 5)
        if raw[at] != 0xe8 or call + 5 + struct.unpack_from('<i', raw, at + 1)[0] != SITE:
            raise ValueError(f'Exact original click-callback call of 0x457290 required at {call:#x}')
    jump = b'\xe9' + struct.pack('<i', guard - (SITE + 5)) + b'\x90'
    return machine, [(SITE, jump, 'unstage_guard')]


def _append(raw):
    machine, patches = plan(raw)
    meta = layout.inspect(raw)
    tail = meta['sections'][-1]
    address = 0x400000 + meta['size_of_image']
    if (tail['flags'] != 0x60000020 or tail['raw'] + tail['raw_size'] != len(raw)
            or tail['raw_size'] != tail['virtual_size']
            or 0x400000 + tail['rva'] + tail['virtual_size'] != address):
        raise ValueError('Contiguous native code tail required')
    out = bytearray(raw)
    for site, data, _ in patches:
        at = offset(raw, site, len(data))
        out[at:at + len(data)] = data
    out += machine
    for field in (8, 16):
        struct.pack_into('<I', out, tail['header'] + field, tail['raw_size'] + len(machine))
    optional = struct.unpack_from('<I', raw, 60)[0] + 24
    for field in (4, 56):
        value, = struct.unpack_from('<I', out, optional + field)
        struct.pack_into('<I', out, optional + field, value + len(machine))
    result = bytes(out)
    layout.inspect(result)
    return result


def hook_spans():
    """Loaded-image verification span of the one patched site."""
    return ((SITE, len(ORIGINAL)),)
