"""Batch the existing data frames within a bounded native pump."""
from functools import lru_cache
import struct

from tools import campaign_load_delivery as carrier
from tools import campaign_pe_layout as layout
from tools import campaign_tactical_save as parent
from tools.campaign_checkpoint import NORMAL_ALPHA_LOAD_PERFORMANCE_TEST_IMAGE_SHA as IMAGE_SHA
from tools.campaign_checkpoint import NORMAL_ALPHA_TACTICAL_SAVE_TEST_IMAGE_SHA as PARENT_SHA
from tools.campaign_freeport_debrief_patch import assemble
from tools.campaign_unified_sources import sha


ADDRESS = parent.ADDRESS + 4096
SENDS_PER_PUMP = 4
LARGE_SENDS_PER_PUMP = 8
LOCAL_BENCHMARK_SENDS_PER_PUMP = 16
LARGE_IMAGE_SHA = '111ddf9589341f242092dcfafdecff0bc27c467c4442025f5f39144cdf855075'
LOCAL_BENCHMARK_IMAGE_SHA = '97670380c94fd60a973dd8b0bac1a78d4014a1292958385a6bdd56d79241ebc8'
LIVE_PARENT_SHA = '5e89c11ceeaa2edbe4c884e6476c812dba2f023ec09983d48fe50a339d02973b'
LIVE_LARGE_IMAGE_SHA = 'ec46a520c7684f533583db6f0bc42626ead7efea7339ffa091e73ed10eeb8b7b'
ENCOUNTER_LOCATION_IMAGE_SHA = '222822e5a84097d3c3e5cf8a4577ea709d8b6ec742734943ffc479d138e3f867'
ENCOUNTER_LOCATION_LARGE_IMAGE_SHA = '79ba51c18180fb5f87c22c09ac5bbf9cc52a8a8047cef08a31cb35a8bd8e3aed'
DATA_ENTRY, DATA_EXIT = 0x15bebb7, 0x15bec02
POLL_DONE, POLL_FAILED = 0x15bee3e, 0x15bee27
SCOPE, BINDING, PEER = 0xd1c000, 0x15be038, 0x15be889


def _jump(origin, target):
    return b'\xe9' + struct.pack('<i', target-origin-5)


@lru_cache(maxsize=4)
def code(address=ADDRESS, *, data=DATA_ENTRY+5, scope=SCOPE, binding=BINDING, peer=PEER,
         done=POLL_DONE, failed=POLL_FAILED, sends=SENDS_PER_PUMP):
    if type(sends) is not int or sends not in (SENDS_PER_PUMP, LARGE_SENDS_PER_PUMP,
                                              LOCAL_BENCHMARK_SENDS_PER_PUMP):
        raise ValueError('Approved native pump burst required')
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global burst
.equ Q,{carrier.DATA:#x}
burst:
 # Enter from the original host-only qualified and paced data path. Its
 # original data builder and synchronous reliable sender become a subroutine.
 push {sends}
send_one:
 mov eax,2
 call {data:#x}
 dec dword ptr [esp]
 jz stop
 cmp dword ptr [Q],2
 jne stop
 mov eax,[Q+72]
 cmp eax,[Q+68]
 jae stop
 # The serializer/relay can synchronously call native code. Check the same
 # held binding and recipient again before sending another frame.
 call {scope:#x}
 test eax,eax
 jz stop
 call {binding:#x}
 test eax,eax
 jz stop
 call {peer:#x}
 test eax,eax
 jnz send_one
 add esp,4
 jmp {failed:#x}
stop:
 add esp,4
 jmp {done:#x}
''', address, 'burst')


def overlay(raw):
    if sha(raw) != PARENT_SHA:
        raise ValueError('Exact reviewed WinPE7 tactical development image required')
    meta = layout.inspect(raw)
    last = meta['sections'][-1]
    if (0x400000 + meta['size_of_image'] != ADDRESS
            or last['raw'] + last['raw_size'] != len(raw)
            or last['flags'] != 0x60000020):
        raise ValueError('Gap-free existing executable tail required')
    machine, _ = code()
    if len(machine)>4096:
        raise ValueError('Bounded load pacing code required')
    image = bytearray(raw)
    for address,previous,replacement in (
            (DATA_ENTRY,bytes.fromhex('b802000000'),_jump(DATA_ENTRY,ADDRESS)),
            (DATA_EXIT,_jump(DATA_EXIT,POLL_DONE),b'\xc3'+b'\x90'*4)):
        at = parent.lifecycle.offset(raw,address,len(previous))
        if raw[at:at+len(previous)] != previous:
            raise ValueError('Exact original data-pump instruction required')
        image[at:at+len(previous)] = replacement
    image += machine + bytes(4096-len(machine))
    for field in (8,16):
        struct.pack_into('<I',image,last['header']+field,last['raw_size']+4096)
    optional = struct.unpack_from('<I',raw,60)[0]+24
    for field in (4,56):
        offset = optional+field
        struct.pack_into('<I',image,offset,struct.unpack_from('<I',raw,offset)[0]+4096)
    result = bytes(image)
    layout.inspect(result)
    if sha(result)!=IMAGE_SHA:
        raise ValueError('Exact load performance development image differs')
    return result


def larger_burst(raw, *, sends=LARGE_SENDS_PER_PUMP):
    """Compose an explicitly selected, byte-pinned transfer variant."""
    choices = {
        (IMAGE_SHA, LARGE_SENDS_PER_PUMP): (SENDS_PER_PUMP, LARGE_IMAGE_SHA),
        (LIVE_PARENT_SHA, LARGE_SENDS_PER_PUMP): (SENDS_PER_PUMP, LIVE_LARGE_IMAGE_SHA),
        (ENCOUNTER_LOCATION_IMAGE_SHA, LARGE_SENDS_PER_PUMP):
            (SENDS_PER_PUMP, ENCOUNTER_LOCATION_LARGE_IMAGE_SHA),
        (LARGE_IMAGE_SHA, LOCAL_BENCHMARK_SENDS_PER_PUMP):
            (LARGE_SENDS_PER_PUMP, LOCAL_BENCHMARK_IMAGE_SHA),
    }
    if type(sends) is not int or (source := sha(raw), sends) not in choices:
        raise ValueError('Exact preceding transfer development image and supported frame bound required')
    predecessor, expected = choices[source, sends]
    previous, _ = code(sends=predecessor)
    replacement, _ = code(sends=sends)
    at = parent.lifecycle.offset(raw, ADDRESS, len(previous))
    if (raw[at:at+len(previous)] != previous or len(previous) != len(replacement)
            or previous[2:] != replacement[2:] or previous[:1] != replacement[:1]):
        raise ValueError('Exact original burst immediate required')
    result = raw[:at] + replacement + raw[at+len(replacement):]
    if sha(result) != expected:
        raise ValueError('Exact selected transfer image required')
    return result
