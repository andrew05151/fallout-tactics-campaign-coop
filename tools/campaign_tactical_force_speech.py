"""Reuse the stock Force Speech action and shared tactical dialogue presenter."""
import struct

from tools import campaign_encounter_reconnect_destination as parent
from tools import campaign_force_speech as authored
from tools import campaign_horus_shared_presentation as horus
from tools.campaign_freeport_debrief_patch import assemble, replace_once
from tools.campaign_runtime_freeport import fx_wrapper


PE = parent.parent.parent
ADDRESS = PE.ADDRESS + 0x600
LEASE = horus.DATA + 652
MAP = 0xd02000
WORLD = 0x8bc564
GAME = 0x8bc384
ORIGINAL_FORCE, ORIGINAL_RETURN = 0xd005e4, 0xd00600
FORCE_BODY = 0x684e74
MATCH = 0x944d96
READABLE = 0x15bb54b
SPEECH_CALLER = 0x4fb547
IMAGE_SHA = 'a7d416352af6a5ad6ea7be9869657ebcdcfab38006e4de020f82c2c1eebc4703'
ORIGINALS = {
    2: 'b4b5b20b80ad66a015e4271a0c1ca3456cfd90ced8327fe2e6435d714c9a4761',
    3: '6b365585e32e16ecee459093530c5d964c17b559a342e3f343b726d619f231cf',
}
HOOKS = (
    ('force', 0x684e6e, 'e971b7670090'),
    ('returned_force', 0x684fb7, 'e944b66700'),
    ('close_initiator_2', 0x15bc023, '8b442430e855f5ffff85c00f8433010000'),
    ('close_initiator_3', 0x15d9023, '8b442430e855f5ffff85c00f8433010000'),
    ('close_owner_2', 0x15bc2f7, 'a1f050b400e880f2ffff85c00f84820000008b9063010000'),
    ('close_owner_3', 0x15d92f7, 'a1f050c400e880f2ffff85c00f84820000008b9063010000'),
)


def catalogue(originals):
    """Extract the finite original Unit/node pairs from the preserved missions."""
    if set(originals) != set(ORIGINALS):
        raise ValueError('Exact original Freeport and Rock Falls assets required')
    events = {}
    for context, digest in ORIGINALS.items():
        raw = originals[context]
        if PE.pe.sha(raw) != digest:
            raise ValueError(f'Original context {context} mission asset differs')
        events[context] = authored.authored_events(raw)
    return events


def tables(events):
    blocks = []
    for context, actions in events.items():
        rows, strings = [], []
        for index, event in enumerate(actions):
            unit = f'unit_{context}_{index}'
            node = f'node_{context}_{index}'
            row = [str(int(event.modal))]
            for label, value in ((unit,event.unit),(node,event.node)):
                raw = (value+'\0').encode('utf-16-le')
                row.extend((label,str(len(raw))))
                strings.append(f'{label}: .byte '+','.join(map(str,raw)))
            rows.append(' .long '+','.join(row))
        blocks.append(f'.balign 4\nevents_{context}:\n'+'\n'.join(rows+strings))
    return '\n'.join(blocks)


def code(originals):
    events = catalogue(originals)
    # The existing wrapper uses ECX as its frame pointer. The Horus string
    # matcher also takes its comparison length in ECX.
    matcher = replace_once(fx_wrapper('match_action_string',hex(MATCH)),
                           ' cld\n call ', ' cld\n mov ecx,[ecx+24]\n call ')
    routes = []
    for context,story,check,owner in (
        (2,0x15bc000,0x15bb000,0xb450f0), (3,0x15d9000,0x15d8000,0xc450f0)
    ):
        routes.append(f'''
check_world_{context}:
 call {check+0x4df:#x}
 test eax,eax
 jz old_force
 call {check+0x515:#x}
 test eax,eax
 jz old_force
 mov esi,offset events_{context}
 mov ebx,{len(events[context])}
 jmp check_event

close_initiator_{context}:
 mov eax,[esp+48]
 test eax,eax
 jnz party_initiator_{context}
 cmp dword ptr [L],{context}
 jne {story+0x167:#x}
 cmp [L+4],ebp
 jne {story+0x167:#x}
 cmp dword ptr [esp+44],{SPEECH_CALLER:#x}
 jne {story+0x167:#x}
 jmp {story+0x34:#x}
party_initiator_{context}:
 call {check+0x581:#x}
 test eax,eax
 jz {story+0x167:#x}
 jmp {story+0x34:#x}

close_owner_{context}:
 mov eax,[{owner:#x}]
 test eax,eax
 jnz party_owner_{context}
 cmp dword ptr [L],{context}
 jne {story+0x38b:#x}
 cmp [L+4],ebp
 jne {story+0x38b:#x}
 mov edx,1
 jmp {story+0x30f:#x}
party_owner_{context}:
 call {check+0x581:#x}
 test eax,eax
 jz {story+0x38b:#x}
 mov edx,[eax+0x163]
 jmp {story+0x30f:#x}
''')
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global {','.join(label for label,_,_ in HOOKS)}
.equ L,{LEASE:#x}
.equ W,{WORLD:#x}
force:
 pushfd
 pushad
 test dword ptr [esp+32],0x40
 jnz old_force
 mov eax,[{MAP:#x}]
 sub eax,2
 cmp eax,1
 ja old_force
 cmp esi,[W]
 jne old_force
 cmp byte ptr [esi+0x7c9],1
 jne old_force
 cmp dword ptr [L],0
 jne old_force
 mov ebp,esi
 mov eax,edi
 mov edx,0x13
 call {READABLE:#x}
 test eax,eax
 jz old_force
 cmp dword ptr [edi],0x82b708
 jne old_force
 cmp dword ptr [{MAP:#x}],2
 je check_world_2
 cmp dword ptr [{MAP:#x}],3
 jne old_force
 jmp check_world_3

check_event:
 mov eax,[edi+0xb]
 mov edx,[esi+4]
 mov ecx,[esi+8]
 call match_action_string
 test eax,eax
 jz next_event
 mov eax,[edi+0xf]
 mov edx,[esi+12]
 mov ecx,[esi+16]
 call match_action_string
 test eax,eax
 jnz original_action
next_event:
 add esi,20
 dec ebx
 jnz check_event
old_force:
 popad
 popfd
 jmp {ORIGINAL_FORCE:#x}
original_action:
 cmp dword ptr [esi],0
 je invoke_native
 mov eax,[{GAME:#x}]
 mov edx,0x140
 call {READABLE:#x}
 test eax,eax
 jz old_force
 mov eax,[{GAME:#x}]
 cmp dword ptr [eax+0x136],0
 jne old_force
 cmp ebp,[W]
 jne old_force
 # Match the existing Horus lease lifetime. The caller return address is
 # 52 bytes above the Force Speech frame and another 36 above our saved ABI.
 mov eax,[{MAP:#x}]
 mov [L],eax
 mov [L+4],ebp
 lea eax,[esp+88]
 mov [L+12],eax
invoke_native:
 popad
 popfd
 jmp {FORCE_BODY:#x}

returned_force:
 pushfd
 push eax
 cmp dword ptr [L],2
 je release
 cmp dword ptr [L],3
 jne old_return
release:
 # Still on the exact Force Speech caller frame, after its native epilogue.
 lea eax,[esp+8]
 cmp eax,[L+12]
 jne old_return
 mov dword ptr [L],0
old_return:
 pop eax
 popfd
 jmp {ORIGINAL_RETURN:#x}
{''.join(routes)}
{matcher}
{tables(events)}
''', ADDRESS, 'force')


def overlay(raw,originals):
    """Build an uninstalled private candidate over the exact native parent."""
    if PE.pe.sha(raw) != parent.IMAGE_SHA:
        raise ValueError('Exact reviewed encounter destination parent required')
    machine, labels = code(originals)
    if not 0 < len(machine) <= 0xa00:
        raise ValueError('Bounded campaign speech helper required')
    at = PE.offset(raw,ADDRESS,len(machine))
    if raw[at:at+len(machine)] != bytes(len(machine)):
        raise ValueError('Unused executable speech padding required')
    image = bytearray(raw)
    image[at:at+len(machine)] = machine
    for label,site,original in HOOKS:
        expected = bytes.fromhex(original)
        start = PE.offset(raw,site,len(expected))
        if raw[start:start+len(expected)] != expected:
            raise ValueError(f'Exact original speech route required at {site:#x}')
        image[start:start+len(expected)] = (
            b'\xe9' + struct.pack('<i',labels[label]-site-5) + b'\x90'*(len(expected)-5))
    image = bytes(image)
    if PE.pe.sha(image) != IMAGE_SHA:
        raise ValueError('Exact tactical Force Speech image required')
    return image
