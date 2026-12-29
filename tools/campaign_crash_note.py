"""Release V1: the game writes a small crash note from its own unhandled-exception filter.

At start the CRT installs ``0x7aa476`` with ``SetUnhandledExceptionFilter``; the accepted composition chains its own
integer capture in front of it and ends with a jump to ``0x7aa476``, so that address is reached for every exception
nothing else handled.  The hook writes ``core\\user\\coop-crash.bin`` (beside ``BOS.exe``, found from the module path,
because the game moves its working directory) and then continues with the stock filter.  The launcher turns the note
into a text report.  Only functions the game already imports are used (plus two kernel32 queries through
``GetProcAddress``); nothing runs during play, and it works the same in co-op, single player and multiplayer.

Layout of the note: ``HEADER_FIELDS`` (32-bit words), one ``base, size, name[64]`` entry per loaded module, up to
8 KiB of stack from the faulting ESP, and ``END!``.  One note per process: the state word ``V1_CRASH`` is taken with
``xchg`` first, so a fault while writing cannot recurse.  One site, one page.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_pe_layout as layout
from tools.campaign_session_lifecycle import offset

SITE = 0x7aa476                                     # the stock filter: push esi ; mov esi,[esp+8]
OLD = bytes.fromhex('568b742408')
HOOK_SPANS = ((SITE, len(OLD)),)
FLAG = state.V1_CRASH                               # taken by the first crashing thread
STATE_SIZE = 16
MAGIC = 0x48535243                                  # 'CRSH'
MAX_MODULES, STACK_BYTES = 64, 0x2000
TRAILER = b'END!'
HEADER_FIELDS = ('magic', 'version', 'tick', 'code', 'flags', 'address', 'nparam', 'param0', 'param1',
                 'edi', 'esi', 'ebx', 'edx', 'ecx', 'eax', 'ebp', 'eip', 'cs', 'eflags', 'esp', 'ss',
                 'coop', 'context', 'world', 'worldtick', 'modules', 'stack_bytes')
COOP, CONTEXT, WORLD, WORLD_TICK = 0x948000, 0xd02000, 0x8bc564, 0x2eb
IAT = {'CreateFileA': 0x7fc118, 'WriteFile': 0x7fc0e0, 'CloseHandle': 0x7fc178, 'IsBadReadPtr': 0x7fc13c,
       'GetTickCount': 0x7fc14c, 'GetModuleHandleA': 0x7fc198, 'GetProcAddress': 0x7fc194,
       'GetModuleFileNameA': 0x7fc0c0}


def imports(raw):
    """{IAT address: function name} of the image's KERNEL32 imports."""
    meta = layout.inspect(raw)
    peat = int.from_bytes(raw[60:64], 'little')
    directory = int.from_bytes(raw[peat + 24 + 104:peat + 24 + 108], 'little')

    def at(rva):
        for s in meta['sections']:
            if s['rva'] <= rva < s['rva'] + s['raw_size']:
                return s['raw'] + rva - s['rva']
        raise ValueError('Import data outside the file')

    def text(position):
        return raw[position:raw.index(b'\0', position)].decode('ascii')

    found = {}
    entry = at(directory)
    while True:
        names, _, _, library, first = (int.from_bytes(raw[entry + 4*i:entry + 4*i + 4], 'little') for i in range(5))
        if not first:
            return found
        if text(at(library)).upper() == 'KERNEL32.DLL':
            index = 0
            while True:
                value = int.from_bytes(raw[at((names or first) + 4*index):at((names or first) + 4*index) + 4], 'little')
                if not value:
                    break
                if not value & 0x80000000:
                    found[0x400000 + first + 4*index] = text(at(value) + 2)
                index += 1
        entry += 20


def verify(raw):
    at = offset(raw, SITE, len(OLD))
    if raw[at:at + len(OLD)] != OLD:
        raise ValueError('Exact stock unhandled-exception filter required')
    names = imports(raw)
    for name, address in IAT.items():
        if names.get(address) != name:
            raise ValueError(f'Imported {name} required at {address:#x}')
    state.verify_free(raw, FLAG, STATE_SIZE)


def source():
    words = {name: 4*i for i, name in enumerate(HEADER_FIELDS)}
    header = 4*len(HEADER_FIELDS)
    entry, mods = header, header + 72                  # one module entry, then the module handles
    needed, done, file, get_modules, get_name, path = (mods + 4*MAX_MODULES + 4*i for i in range(6))
    frame = path + 0x130                               # MAX_PATH and the note's file name
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global filter
filter:                                     # [esp+4] = EXCEPTION_POINTERS
 push ebp
 mov ebp,esp
 pushad
 cld
 mov eax,1
 xchg eax,dword ptr [{FLAG:#x}]
 test eax,eax
 jnz resume
 sub esp,{frame}
 mov ebx,esp
 call note
 add esp,{frame}
resume:
 popad
 pop ebp
 push esi                                   # the displaced stock instructions
 mov esi,dword ptr [esp+8]
 jmp {SITE + len(OLD):#x}

note:                                       # EBX = frame, EBP = the filter's frame
 mov edi,ebx
 xor eax,eax
 mov ecx,{frame//4}
 rep stosd
 mov dword ptr [ebx+{words['magic']}],{MAGIC:#x}
 mov dword ptr [ebx+{words['version']}],1
 call dword ptr [{IAT['GetTickCount']:#x}]
 mov dword ptr [ebx+{words['tick']}],eax
 mov esi,dword ptr [ebp+8]
 mov edi,dword ptr [esi]                    # EXCEPTION_RECORD
 mov esi,dword ptr [esi+4]                  # CONTEXT
 mov eax,[edi]
 mov [ebx+{words['code']}],eax
 mov eax,[edi+4]
 mov [ebx+{words['flags']}],eax
 mov eax,[edi+12]
 mov [ebx+{words['address']}],eax
 mov eax,[edi+16]
 mov [ebx+{words['nparam']}],eax
 mov eax,[edi+20]
 mov [ebx+{words['param0']}],eax
 mov eax,[edi+24]
 mov [ebx+{words['param1']}],eax
 add esi,0x9c                               # Edi .. SegSs, twelve words
 lea edi,[ebx+{words['edi']}]
 mov ecx,12
 rep movsd
 mov eax,dword ptr [{COOP:#x}]
 mov [ebx+{words['coop']}],eax
 mov eax,dword ptr [{CONTEXT:#x}]
 mov [ebx+{words['context']}],eax
 mov eax,dword ptr [{WORLD:#x}]
 mov [ebx+{words['world']}],eax
 test eax,eax
 jz modules
 lea esi,[eax+{WORLD_TICK:#x}]
 push 4
 push esi
 call dword ptr [{IAT['IsBadReadPtr']:#x}]
 test eax,eax
 jnz modules
 mov eax,[esi]
 mov [ebx+{words['worldtick']}],eax
modules:
 push offset s_kernel
 call dword ptr [{IAT['GetModuleHandleA']:#x}]
 test eax,eax
 jz stack
 mov esi,eax
 push offset s_base_name
 push esi
 call dword ptr [{IAT['GetProcAddress']:#x}]
 mov [ebx+{get_name}],eax
 push offset s_enum
 push esi
 call dword ptr [{IAT['GetProcAddress']:#x}]
 mov [ebx+{get_modules}],eax
 test eax,eax
 jz stack
 lea ecx,[ebx+{needed}]
 push ecx
 push {4*MAX_MODULES}
 lea ecx,[ebx+{mods}]
 push ecx
 push -1                                    # the current process
 call eax
 test eax,eax
 jz stack
 mov eax,[ebx+{needed}]
 shr eax,2
 cmp eax,{MAX_MODULES}
 jbe 1f
 mov eax,{MAX_MODULES}
1:
 mov [ebx+{words['modules']}],eax
stack:
 mov esi,[ebx+{words['esp']}]
 mov edi,{STACK_BYTES:#x}
2:
 push edi
 push esi
 call dword ptr [{IAT['IsBadReadPtr']:#x}]
 test eax,eax
 jz 3f
 shr edi,1
 cmp edi,64
 jae 2b
 xor edi,edi
3:
 mov [ebx+{words['stack_bytes']}],edi
 # <game folder>\\core\\user\\coop-crash.bin
 lea edi,[ebx+{path}]
 push 0x104
 push edi
 push 0
 call dword ptr [{IAT['GetModuleFileNameA']:#x}]
 test eax,eax
 jz written
 lea ecx,[edi+eax]
4:
 dec ecx
 cmp ecx,edi
 jbe written
 cmp byte ptr [ecx],0x5c
 jne 4b
 inc ecx
 mov esi,offset s_note
5:
 lodsb
 mov [ecx],al
 inc ecx
 test al,al
 jnz 5b
 push 0
 push 0x80                                  # FILE_ATTRIBUTE_NORMAL
 push 2                                     # CREATE_ALWAYS
 push 0
 push 1                                     # FILE_SHARE_READ
 push 0x40000000                            # GENERIC_WRITE
 push edi
 call dword ptr [{IAT['CreateFileA']:#x}]
 cmp eax,-1
 je written
 mov [ebx+{file}],eax
 mov esi,ebx
 mov edx,{header}
 call write
 xor edi,edi
module:
 cmp edi,[ebx+{words['modules']}]
 jae tail
 mov esi,[ebx+{mods}+edi*4]
 push edi
 lea edi,[ebx+{entry}]
 xor eax,eax
 mov ecx,18
 rep stosd
 pop edi
 mov [ebx+{entry}],esi
 lea ecx,[esi+0x3c]
 call readable
 jz named
 mov ecx,[esi+0x3c]
 lea ecx,[esi+ecx+0x50]                     # SizeOfImage
 call readable
 jz named
 mov eax,[ecx]
 mov [ebx+{entry}+4],eax
named:
 mov eax,[ebx+{get_name}]
 test eax,eax
 jz 6f
 push 63
 lea ecx,[ebx+{entry}+8]
 push ecx
 push esi
 push -1
 call eax
6:
 lea esi,[ebx+{entry}]
 mov edx,72
 call write
 inc edi
 jmp module
tail:
 mov esi,[ebx+{words['esp']}]
 mov edx,[ebx+{words['stack_bytes']}]
 test edx,edx
 jz 7f
 call write
7:
 mov esi,offset s_end
 mov edx,4
 call write
 push dword ptr [ebx+{file}]
 call dword ptr [{IAT['CloseHandle']:#x}]
written:
 ret

write:                                      # ESI = data, EDX = length
 push 0
 lea ecx,[ebx+{done}]
 push ecx
 push edx
 push esi
 push dword ptr [ebx+{file}]
 call dword ptr [{IAT['WriteFile']:#x}]
 ret

readable:                                   # ECX = address of 4 bytes: ZF set when unreadable; keeps ECX, ESI, EDI
 push ecx
 push 4
 push ecx
 call dword ptr [{IAT['IsBadReadPtr']:#x}]
 pop ecx
 test eax,eax
 sete al
 movzx eax,al
 test eax,eax
 ret
s_kernel: .asciz "KERNEL32.dll"
s_enum: .asciz "K32EnumProcessModules"
s_base_name: .asciz "K32GetModuleBaseNameA"
s_note: .asciz "core\\\\user\\\\coop-crash.bin"
s_end: .ascii "END!"
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'filter')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded crash note page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['filter']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
