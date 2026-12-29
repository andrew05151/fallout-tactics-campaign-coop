"""Bounded native focus reset: no synthetic events or window-mode changes.

Install only at Win32Window::Process's six-byte dispatch prelude. The caller
must verify DISPLACED and supply unused RX plus an optional zeroed RW counter.
"""
from pathlib import Path
import struct
import subprocess
import tempfile

HOOK = 0x7858ba
DISPLACED = bytes.fromhex('8d45fe83f812')
RESUME = HOOK + len(DISPLACED)
KEY_BEGIN, KEY_END = 0x8bdf94, 0x8be030
STOCK_SHA = 'c5b91fe56ef8de118ce22ccd5e6512f217ca16c8b8758ea14c626229eb5a4e40'
HERE = Path(__file__).resolve().parent


def detour(address):
    if type(address) is not int or not -(2**31) <= address-HOOK-5 < 2**31:
        raise ValueError('Representable native near detour required')
    return b'\xe9'+struct.pack('<i',address-HOOK-5)+b'\x90'


def assembly(data=None):
    if data is not None and (type(data) is not int or data % 4 or not 0x10000 <= data <= 0xfffffffc):
        raise ValueError('Counter must be an explicit aligned owned RW dword')
    count = '' if data is None else f' inc dword ptr [{data:#x}]\n'
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global focus_reset
focus_reset:
 pushfd
 pushad
 cmp ebp,7
 je reset
 cmp ebp,8
 jne replay
reset:
 # Keep only native CapsLock/NumLock toggle bits, discard momentary modifiers.
 and word ptr [esi+0x26],0x0600
 # Exactly keyboard indices4..159; preserve mouse1..3 and adjacent type IDs.
 xor eax,eax
 mov edi,{KEY_BEGIN:#x}
 mov ecx,{(KEY_END-KEY_BEGIN)//4}
 cld
 rep stosd
{count}replay:
 popad
 popfd
 # Replay whole original instructions; following native JA consumes CMP flags.
 lea eax,[ebp-2]
 cmp eax,0x12
 jmp {RESUME:#x}
'''


def code(address, data=None):
    detour(address)
    text=assembly(data)
    with tempfile.TemporaryDirectory(prefix='fot-focus-assemble-') as path:
        path=Path(path);(path/'focus.s').write_text(text)
        for command in (['as','--32','-o','focus.o','focus.s'],
                        ['ld','-m','elf_i386','-Ttext',hex(address),'-e','focus_reset','-o','focus.elf','focus.o'],
                        ['objcopy','-O','binary','-j','.text','focus.elf','focus.bin']):
            subprocess.run(command,cwd=path,check=True,capture_output=True)
        machine=(path/'focus.bin').read_bytes()
    if len(machine)>256:raise ValueError('Focus helper exceeds bounded RX budget')
    return machine,{'focus_reset':address},text
