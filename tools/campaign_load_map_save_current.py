"""V1.2: a World Map save is recognised in every language (in-game LOAD GAME and the World Map's Load).

``campaign_seamless_load`` refuses an in-session Load of a World Map save and recognises one the player named himself by the
location in the save's header, which the game writes translated ("Wastelands" in English).  With another language the Load went on,
re-hosted and never started.

This layer keeps that test and, when it says no, looks at what is not translated: the save's campaign database (``save.cam`` inside
``<campaign_save>``) names the map the party is in, and on the World Map that name is empty.  (A save in a random encounter
names its map, so it is not one here; in English the old test still refuses it by its location.)  Its place in the database is
``<campaign>``, the version ("21" 0 1), the campaign file's name, width and height of the World Map's tiles, four bytes per tile, then
the name.

The whole file is read into memory of its own (``VirtualAlloc``, released before the return), parsed with every bound checked, and
anything unexpected answers as before: not a World Map save.  Only EAX and the flags change, as with the routine it wraps.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

HEADER_CHOICE, CHOICE_CALL = 0x16d13d5, 0x16d139b           # campaign_seamless_load's map_header_choice and the call of it
CALL_OLD = b'\xe8' + struct.pack('<i', HEADER_CHOICE - CHOICE_CALL - 5)
HOOK_SPANS = ((CHOICE_CALL, len(CALL_OLD)),)
CREATE_FILE, READ_FILE, CLOSE_HANDLE, FILE_SIZE = 0x7fc118, 0x7fc0e4, 0x7fc178, 0x7fc18c
TO_ANSI, ALLOC, FREE = 0x7fc104, 0x7fc090, 0x7fc094
MAX_FILE, TAG_SEARCH, MAX_ENTRIES, MAX_NAME, MAX_PATH, MAX_SIDE = 64 << 20, 4 << 20, 512, 260, 260, 1024
CONTEXT = {
    CHOICE_CALL - 6: bytes.fromhex('75098b5c2410'),                             # ... jnz ; mov ebx,[esp+16]
    HEADER_CHOICE: bytes.fromhex('535152565755' '89e581ec') + struct.pack('<I', 528 + 1024 + 16),
}


def verify(raw):
    for site, expected in ((CHOICE_CALL, CALL_OLD), *CONTEXT.items()):
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact World Map save test required at {site:#x}')


def words(text):
    raw = text + b'\0' * (-len(text) % 4)
    return [int.from_bytes(raw[n:n + 4], 'little') for n in range(0, len(raw), 4)]


def source():
    campaign_save = words(b'<campaign_save>\0')
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global choice
# EBX = &String (the chosen save, relative to the game's core folder).  EAX = 1 for a World Map save.
choice:
 call {HEADER_CHOICE:#x}
 test eax,eax
 jnz choice_done
 push ebx
 push ecx
 push edx
 push esi
 push edi
 push ebp
 cld
 mov ebp,esp
 sub esp,560                                 # +0 "core/" and the name, +528 read count, +532 answer, +536 memory, +540 size
 and esp,-16
 mov dword ptr [esp+532],0
 call current
 mov eax,[esp+532]
 mov esp,ebp
 pop ebp
 pop edi
 pop esi
 pop edx
 pop ecx
 pop ebx
choice_done:
 ret

# [esp+4...] is the frame above (4 bytes further here: the return address).
current:
 mov esi,[ebx]
 test esi,esi
 jz out
 mov ecx,[esi-4]                             # the length; [esi-8] is the capacity, which may be larger
 test ecx,ecx
 jz out
 cmp ecx,{MAX_PATH}
 ja out
 mov dword ptr [esp+4],0x65726f63
 mov byte ptr [esp+8],0x2f
 push 0
 push 0
 push 520
 lea eax,[esp+16+5]
 push eax
 push ecx
 push esi
 push 0
 push 0
 call dword ptr [{TO_ANSI:#x}]
 test eax,eax
 jle out
 cmp eax,520
 jae out
 mov byte ptr [esp+4+5+eax],0
 push 0
 push 0x80
 push 3
 push 0
 push 3
 push 0x80000000
 lea eax,[esp+28]
 push eax
 call dword ptr [{CREATE_FILE:#x}]
 cmp eax,-1
 je out
 mov ebx,eax
 push 0
 push ebx
 call dword ptr [{FILE_SIZE:#x}]
 cmp eax,64
 jb close
 cmp eax,{MAX_FILE}
 ja close
 mov [esp+4+540],eax
 push 4                                      # read and write
 push 0x3000
 push eax
 push 0
 call dword ptr [{ALLOC:#x}]
 test eax,eax
 jz close
 mov [esp+4+536],eax
 mov dword ptr [esp+4+528],0
 push 0
 lea ecx,[esp+8+528]
 push ecx
 push dword ptr [esp+12+540]
 push eax
 push ebx
 call dword ptr [{READ_FILE:#x}]
 test eax,eax
 jz release
 mov eax,[esp+4+528]
 cmp eax,[esp+4+540]
 jne release
 mov esi,[esp+4+536]
 mov edi,[esp+4+540]
 push ebx
 call parse
 pop ebx
 mov [esp+4+532],eax
release:
 push 0x8000
 push 0
 push dword ptr [esp+12+536]
 call dword ptr [{FREE:#x}]
close:
 push ebx
 call dword ptr [{CLOSE_HANDLE:#x}]
out:
 ret

# ESI = the file in memory, EDI = its size.  EAX = 1 when its campaign database names no map.  EDX = the place reached.
# Any place where the file is not what it should be leaves by ``no``, whatever is on the stack.
parse:
 push ebp
 mov ebp,esp
 cmp dword ptr [esi],0x7661733c              # "<saveh>" 0, "2" 0, 1
 jne no
 cmp dword ptr [esi+4],0x003e6865
 jne no
 cmp word ptr [esi+8],0x0032
 jne no
 cmp byte ptr [esi+10],1
 jne no
 mov edx,11
 mov ebx,5                                   # three Strings, the location, the date
header:
 call skip_string
 dec ebx
 jnz header
 mov ecx,edi                                 # the thumbnail: search for the tag behind it
 sub ecx,32
 jbe no
 cmp ecx,{TAG_SEARCH}
 jbe search
 mov ecx,{TAG_SEARCH}
search:
 cmp edx,ecx
 jae no
 cmp dword ptr [esi+edx],{campaign_save[0]:#x}
 jne search_next
 cmp dword ptr [esi+edx+4],{campaign_save[1]:#x}
 jne search_next
 cmp dword ptr [esi+edx+8],{campaign_save[2]:#x}
 jne search_next
 cmp dword ptr [esi+edx+12],{campaign_save[3]:#x}
 je tagged
search_next:
 inc edx
 jmp search
tagged:
 add edx,18                                  # the tag and "1" 0
 mov eax,4
 call need
 mov ebx,[esi+edx]                           # entries
 add edx,4
 cmp ebx,{MAX_ENTRIES}
 ja no
 test ebx,ebx
 jz no
entry:
 call take_length                            # EAX = the name's characters
 lea ecx,[eax+eax+8]                         # the length word, the name and the size behind it
 xchg eax,ecx
 call need
 cmp ecx,8
 jb other
 lea ecx,[esi+ecx*2-12]                      # the last 8 characters: "save.cam", in either case
 add ecx,edx
 mov eax,[ecx]
 or eax,0x00200020
 cmp eax,0x610073
 jne other
 mov eax,[ecx+4]
 or eax,0x00200020
 cmp eax,0x650076
 jne other
 mov eax,[ecx+8]
 or eax,0x00200020
 cmp eax,0x63002e
 jne other
 mov eax,[ecx+12]
 or eax,0x00200020
 cmp eax,0x6d0061
 jne other
 call skip_string
 add edx,4                                   # the size
 jmp database
other:
 call skip_string
 mov eax,[esi+edx]                           # the entry's size
 add edx,4
 call need
 add edx,eax
 dec ebx
 jnz entry
 jmp no
database:
 mov eax,15
 call need
 cmp dword ptr [esi+edx],0x6d61633c          # "<campaign>" 0, "21" 0, 1
 jne no
 cmp dword ptr [esi+edx+4],0x67696170
 jne no
 cmp word ptr [esi+edx+8],0x3e6e
 jne no
 cmp dword ptr [esi+edx+11],0x01003132
 jne no
 add edx,15
 call skip_string                            # the campaign file
 mov eax,8
 call need
 mov eax,[esi+edx]
 mov ecx,[esi+edx+4]
 add edx,8
 cmp eax,{MAX_SIDE}
 ja no
 cmp ecx,{MAX_SIDE}
 ja no
 imul eax,ecx
 shl eax,2
 call need
 add edx,eax
 mov eax,4
 call need
 cmp dword ptr [esi+edx],0x80000000          # the empty String
 jne no
 mov eax,1
 jmp parsed
no:
 xor eax,eax
parsed:
 mov esp,ebp
 pop ebp
 ret

# The length word of the String at EDX: EAX = its characters (at most {MAX_PATH}).
take_length:
 mov eax,4
 call need
 mov eax,[esi+edx]
 btr eax,31
 jnc no
 cmp eax,{MAX_PATH}
 ja no
 ret
# Skip the String at EDX.
skip_string:
 call take_length
 lea edx,[edx+eax*2+4]
 cmp edx,edi
 ja no
 ret
# EAX more bytes at EDX are in the file, or parse ends.  Keeps EAX.
need:
 push eax
 add eax,edx
 jc no
 cmp eax,edi
 ja no
 pop eax
 ret
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'choice')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded World Map save test page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(CHOICE_CALL, b'\xe8' + hotfix.rel32(CHOICE_CALL, labels['choice']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
