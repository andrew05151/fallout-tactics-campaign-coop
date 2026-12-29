"""Private, one-shot original-frame reserve constructor experiment.

Only the exact normal integrated image is an input. Arming is explicit and off
by default. An armed owned constructor permanently latches mode/Save guards,
including on failed preflight. Terminate the owned processes while held; there
is no qualified close, World release, cleanup, hire, dismissal or publication.
The stock constructor interval retains its original rank/equipment behavior.
This module is deliberately absent from ordinary product composition/runners.
"""
from functools import lru_cache
import hashlib
import struct

from tools import campaign_recruits_view as view
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble
from tools.campaign_runtime_freeport import fx_wrapper

SOURCE_SHA = '3e4961c9b65bb2c144118b7119299da1f9eb98b1c76d6e189f27c79aed07f0f0'
ADDRESS, DATA, STATE_BYTES = 0x15ee000, view.DATA+2048, 256
STORY = 0xa45000
CONSTRUCT, LOOP, SELECTION, CONTINUE = 0x4d610c, 0x4d61a1, 0x4d6787, 0x4d6804
# Byte-for-byte native interval identity, verified in addition to the whole PE.
LOOP_SHA = '341f712143de666bfcd5696d5ff864ab6b2181a8c02eeef33644b1ef8a0edbda'
FIELDS = ('armed', 'latched', 'state', 'error', 'attempts', 'completed',
          'world', 'screen', 'reference_id', 'reference_actor', 'reference_xp',
          'counter_before', 'seed_before', 'seconds_before', 'campaign',
          'sentinel', 'records', 'eligible', 'stream_bytes', 'registry_begin',
          'registry_end', 'registry_capacity', 'last_node', 'last_stream',
          'last_length', 'last_cursor', 'counter_after', 'seed_after',
          'seconds_after', 'mode_blocks', 'save_blocks', 'writer_blocks',
          'callback_blocks', 'frame_esp', 'entry_ebx')
ERRORS = {1: 'frame/view', 2: 'context/world', 3: 'common story hold',
          4: 'canonical reference/registry', 5: 'campaign/list',
          6: 'record/status', 7: 'stream class/header', 8: 'stream bounds',
          9: 'no eligible records'}


@lru_cache(maxsize=4)
def code(old_construct, old_mode, old_save, old_callback, readable):
    source = f'''.intel_syntax noprefix
.section .text,"ax"
.global construct,selection,mode,save,callback,writer
.equ P,{DATA:#x}
.equ V,{view.DATA:#x}
.equ D,{STORY:#x}
.equ S,0xa1fd80

construct:
 pushfd
 cmp dword ptr [P+4],0
 jne construct_latched
 cmp dword ptr [P],1
 jne construct_prior
 cmp dword ptr [V],1
 jne construct_prior
 cmp ebp,[V+20]
 jne construct_prior
 # Permanent lock BEFORE validation or any original constructor instruction.
 mov dword ptr [P+4],1
 mov dword ptr [P],0
 mov dword ptr [P+8],1
 inc dword ptr [P+16]
 pushad
 lea eax,[esp+36]
 mov [P+132],eax
 mov [P+136],ebx
 mov [P+28],ebp
 # Exact owned-view transition formerly performed by old_construct.
 mov [V+8],ebp
 mov dword ptr [V],2
 inc dword ptr [V+28]
 call qualify
 test eax,eax
 jz construct_refused
 mov dword ptr [P+8],3
 mov eax,[P+36]
 mov [esp+24],eax
 mov eax,[P+24]
 mov [esp+4],eax
 mov dword ptr [esp+16],0
 popad
 popfd
 # Keep the ORIGINAL constructor frame, native SEH state and full EntityRef.
 mov eax,[P+32]
 mov [esp+0x30],eax
 mov byte ptr [esp+0x64],4
 jmp {LOOP:#x}
construct_refused:
 mov dword ptr [P+8],2
 popad
 popfd
 mov esi,[0x8bc564]
 mov byte ptr [esp+0x64],4
 jmp {CONTINUE:#x}
construct_prior:
 popfd
 jmp {old_construct:#x}
construct_latched:
 # Reentry after any armed attempt has no safe normal lifecycle. Park the
 # calling thread without returning into a second constructor or unwinding.
 popfd
 jmp construct_latched_park
construct_latched_park:
 pause
 jmp construct_latched_park

selection:
 pushfd
 cmp dword ptr [P+4],0
 je selection_prior
 cmp dword ptr [P+8],3
 jne selection_park
 cmp ebp,[P+28]
 jne selection_park
 pushad
 mov eax,[P+24]
 mov edx,[eax+0x2eb]
 mov [P+104],edx
 mov edx,[eax+0x729]
 mov [P+108],edx
 mov edx,[eax+0x2f7]
 mov [P+112],edx
 inc dword ptr [P+20]
 mov dword ptr [P+8],4
 popad
 popfd
 # Never execute the native Player selection writes at4d6787..4d6804.
 jmp {CONTINUE:#x}
selection_park:
 popfd
 pause
 jmp selection_park_body
selection_park_body:
 pause
 jmp selection_park_body
selection_prior:
 popfd
 mov ecx,[ebp+0x14f]
 jmp 0x4d678d

mode:
 pushfd
 cmp dword ptr [P+4],0
 je mode_prior
 inc dword ptr [P+116]
 popfd
 ret 4
mode_prior:
 popfd
 jmp {old_mode:#x}
save:
 pushfd
 cmp dword ptr [P+4],0
 je save_prior
 inc dword ptr [P+120]
 popfd
 xor eax,eax
 ret
save_prior:
 popfd
 jmp {old_save:#x}
callback:
 pushfd
 cmp dword ptr [P+4],0
 je callback_prior
 inc dword ptr [P+128]
 popfd
 ret 4
callback_prior:
 popfd
 jmp {old_callback:#x}
writer:
 pushfd
 cmp dword ptr [P+4],0
 je writer_prior
 inc dword ptr [P+124]
 popfd
 xor eax,eax
 # Five native arguments: original6a1dca is C2 14 00 (20 DECIMAL bytes).
 ret 0x14
writer_prior:
 popfd
 # Complete original physical writer prologue; no relocation-sensitive code.
 push -1
 push 0x7f0201
 jmp 0x6a1607

# All pointer validation is inside the existing project's FX-preserving helper
# ABI; readable may call a Windows API. No native seek/read/deserialize is used.
qualify_body:
 mov dword ptr [P+12],1
 cmp dword ptr [P+136],0
 jne no
 mov eax,[P+132]
 mov edx,[P+28]
 cmp [eax+0x18],edx
 jne no
 cmp dword ptr [V],2
 jne no
 cmp edx,[V+8]
 jne no
 mov eax,edx
 mov edx,0x160
 call {readable:#x}
 test eax,eax
 jz no
 mov eax,[P+28]
 cmp dword ptr [eax],0x808bc0
 jne no
 mov dword ptr [P+12],2
 cmp dword ptr [0xd02000],1
 jne no
 cmp dword ptr [S],3
 jne no
 cmp dword ptr [S+164],3
 jne no
 cmp dword ptr [0xd08000],3
 jne no
 mov esi,[0x8bc564]
 cmp esi,[V+4]
 jne no
 cmp esi,[S+16]
 jne no
 cmp esi,[0xd08004]
 jne no
 mov eax,esi
 mov edx,0x800
 call {readable:#x}
 test eax,eax
 jz no
 cmp byte ptr [esi+0x7c9],1
 jne no
 mov [P+24],esi
 mov eax,[esi+0x2eb]
 mov [P+44],eax
 mov eax,[esi+0x729]
 mov [P+48],eax
 mov eax,[esi+0x2f7]
 mov [P+52],eax
 mov dword ptr [P+12],3
 cmp dword ptr [D],2
 jne no
 cmp esi,[D+4]
 jne no
 cmp dword ptr [D+88],1
 jne no
 cmp dword ptr [D+176],19
 jne no
 cmp dword ptr [D+196],19
 jne no
 cmp dword ptr [D+180],0
 jne no
 cmp dword ptr [D+184],0
 jne no
 mov eax,[0x8bc384]
 cmp eax,[D+8]
 jne no
 mov edx,0x160
 call {readable:#x}
 test eax,eax
 jz no
 mov eax,[D+8]
 mov eax,[eax+0xfe]
 cmp eax,[D+160]
 jne no
 cmp eax,[S+20]
 jne no
 mov edx,0x24c
 call {readable:#x}
 test eax,eax
 jz no
 mov dword ptr [P+12],4
 cmp dword ptr [V+12],1
 jb no
 cmp dword ptr [V+12],6
 ja no
 mov edi,[esi+0x743]
 mov ebx,[esi+0x747]
 mov ebp,[esi+0x74b]
 cmp edi,0x10000
 jb no
 cmp ebx,edi
 jbe no
 cmp ebp,ebx
 jb no
 mov edx,ebp
 sub edx,edi
 cmp edx,8192*8
 ja no
 test edx,7
 jnz no
 mov eax,ebx
 sub eax,edi
 test eax,7
 jnz no
 mov eax,edi
 call {readable:#x}
 test eax,eax
 jz no
 mov [P+76],edi
 mov [P+80],ebx
 mov [P+84],ebp
 mov ecx,[V+128]
 mov [P+32],ecx
 mov eax,ecx
 shr eax,16
 test eax,eax
 jz no
 mov edx,ebx
 sub edx,edi
 shr edx,3
 cmp eax,edx
 jae no
 cmp word ptr [edi+eax*8+6],cx
 jne no
 cmp word ptr [edi+eax*8+4],0
 jne no
 mov ebx,[edi+eax*8]
 cmp ebx,[V+160]
 jne no
 mov eax,ebx
 mov edx,0x1100
 call {readable:#x}
 test eax,eax
 jz no
 cmp dword ptr [ebx],0x80c1d0
 jne no
 mov eax,[P+32]
 cmp [ebx+0x146],eax
 jne no
 cmp dword ptr [ebx+0x281],0
 jle no
 mov eax,[ebx+0x163]
 cmp eax,1
 je reference_owner
 cmp eax,38
 jne no
reference_owner:
 mov eax,[ebx+0xc76]
 test eax,eax
 jle no
 mov [P+40],eax
 mov [P+36],ebx
 mov dword ptr [P+12],5
 mov ebp,[0x8bdd2c]
 mov eax,ebp
 mov edx,0x18d
 call {readable:#x}
 test eax,eax
 jz no
 mov [P+56],ebp
 mov edi,[ebp+0x181]
 mov eax,edi
 mov edx,8
 call {readable:#x}
 test eax,eax
 jz no
 mov [P+60],edi
 mov ebx,edi
 mov edi,[edi]
records:
 cmp edi,[P+60]
 je records_done
 mov [P+88],edi
 mov dword ptr [P+12],6
 cmp dword ptr [P+64],128
 jae no
 mov eax,edi
 mov edx,20
 call {readable:#x}
 test eax,eax
 jz no
 cmp [edi+4],ebx
 jne no
 cmp dword ptr [edi+12],3
 ja no
 mov dword ptr [P+12],7
 mov ebp,[edi+8]
 mov [P+92],ebp
 mov eax,ebp
 mov edx,20
 call {readable:#x}
 test eax,eax
 jz no
 cmp dword ptr [ebp],0x7fde04
 jne no
 cmp dword ptr [ebp+4],0
 jle no
 mov dword ptr [P+12],8
 mov esi,[ebp+12]
 cmp esi,0x10004
 jb no
 lea eax,[esi-4]
 mov edx,4
 call {readable:#x}
 test eax,eax
 jz no
 mov edx,[esi-4]
 mov [P+96],edx
 test edx,edx
 jz no
 cmp edx,2097152
 ja no
 mov eax,[ebp+16]
 mov [P+100],eax
 cmp eax,edx
 ja no
 add [P+72],edx
 jc no
 cmp dword ptr [P+72],8388608
 ja no
 mov eax,esi
 call {readable:#x}
 test eax,eax
 jz no
 inc dword ptr [P+64]
 cmp dword ptr [edi+12],2
 jae record_next
 inc dword ptr [P+68]
record_next:
 mov ebx,edi
 mov edi,[edi]
 jmp records
records_done:
 mov dword ptr [P+12],5
 cmp [edi+4],ebx
 jne no
 mov dword ptr [P+12],9
 cmp dword ptr [P+68],0
 je no
 mov dword ptr [P+12],0
 mov eax,1
 ret
no:
 xor eax,eax
 ret
'''+fx_wrapper('qualify', 'qualify_body')
    machine, labels = assemble(source, ADDRESS, 'construct')
    if len(machine) > 4096:
        raise ValueError('Bounded reserve probe RX page required')
    return machine, labels


def transform(raw, *, armed=False):
    """Return private bytes and a manifest; caller alone writes ignored work."""
    if type(armed) is not bool:
        raise ValueError('Explicit boolean private arming control required')
    if pe.sha(raw) != SOURCE_SHA:
        raise ValueError('Exact normal integrated 3e4961c9 image required')
    if pe.sha(raw[LOOP-pe.BASE:SELECTION-pe.BASE]) != LOOP_SHA:
        raise ValueError('Exact complete original constructor interval required')
    spans = ((SELECTION, '8b8d4f010000'), (0x6a1600, '6aff6801027f00'),
             (0x472bbf, 'c20400'),
             (0x6a1dca, 'c21400'),
             (0x57e1e0, '8d814d0c0000c3'),
             (0x80c1d0+0x57c, 'e0e15700'),
             (0x4d6112, 'c644246404'),
             (0x4d608d, '896c2420'))
    for at, wanted in spans:
        if raw[at-pe.BASE:at-pe.BASE+len(bytes.fromhex(wanted))] != bytes.fromhex(wanted):
            raise ValueError(f'Exact original constructor/writer ABI span required: {at:#x}')
    targets = []
    sites = ((CONSTRUCT, 6, 'construct'), (0x471ad0, 7, 'mode'),
             (0x4782a0, 6, 'save'), (0x482180, 6, 'callback'))
    for at, size, label in sites:
        pos = at-pe.BASE
        if raw[pos] != 0xe9 or raw[pos+5:pos+size] != b'\x90'*(size-5):
            raise ValueError('Exact current whole-instruction router required: '+label)
        targets.append(at+5+struct.unpack_from('<i', raw, pos+1)[0])
    machine, labels = code(*targets, view.cache.code()[1]['readable'])
    sections = pe.sections(raw)
    last = sections[-1]
    state = next(s for s in sections if s.address == view.DATA)
    _, opt, table = pe.pe._headers(raw)
    # Existing state: view[0:216], natural[1024:1112]; protocol/UI occupy
    # separate virtual pages. This additional tail is inside the original raw
    # RW page, strictly beyond those owners. Verify all unused tail bytes.
    offset = DATA-state.address
    if (last.name != '.rtfp' or last.flags != 0x60000020 or last.size != last.raw_size
            or last.address+last.size != ADDRESS or last.raw+last.raw_size != len(raw)
            or struct.unpack_from('<I', raw, opt+56)[0] != ADDRESS-pe.BASE
            or state.flags != 0xc0000040 or state.raw_size != 4096 or state.size != 0x8000
            or offset < 1112 or offset+STATE_BYTES > state.raw_size
            or raw[state.raw+1112:state.raw+4096] != bytes(4096-1112)):
        raise ValueError('Exact RX tail and verified unused original RW tail required')
    out = bytearray(raw)
    out += machine+bytes(4096-len(machine))
    header = table+(len(sections)-1)*40
    for field in (8, 16):
        struct.pack_into('<I', out, header+field, last.size+4096)
    struct.pack_into('<I', out, opt+4, struct.unpack_from('<I', raw, opt+4)[0]+4096)
    struct.pack_into('<I', out, opt+56, ADDRESS-pe.BASE+4096)
    struct.pack_into('<I', out, state.raw+offset, int(armed))
    hooks = []
    for at, size, label in sites+((SELECTION, 6, 'selection'), (0x6a1600, 7, 'writer')):
        pos = at-pe.BASE
        out[pos:pos+size] = b'\xe9'+struct.pack('<i', labels[label]-at-5)+b'\x90'*(size-5)
        hooks.append(dict(address=at, bytes=size, label=label,
                          previous_bytes=raw[pos:pos+size].hex(), router=labels[label]))
    return bytes(out), dict(parent_sha256=pe.sha(raw), executable_sha256=pe.sha(out),
        armed=armed, helper=ADDRESS, data=DATA, state_bytes=STATE_BYTES,
        fields={name:DATA+i*4 for i, name in enumerate(FIELDS)}, errors=ERRORS,
        states={0:'idle', 1:'latched preflight', 2:'refused while locked',
                3:'native loop attempted', 4:'native loop returned'}, hooks=hooks,
        limits='Private diagnostic only. Independent Sol then final Sonnet acceptance required '
               'before native use. Terminate owned processes while held. No normal close, '
               'World release, cleanup, hire/dismiss, Save, publication or product authority.')


def snapshot(mem):
    """Bounded read-only observation through an already owning process reader.

    Reserve vector insertion at4d66e8 and4d9480 grounds begin+102/end+106/
    capacity+10a (the container itself is+fe). Actor attributes/equipment/
    inventory/unarmed layouts reuse the existing transfer/squad/action readers.
    No native calls, process opening, arming, seeks or game writes occur here.
    """
    state = mem.read(DATA, STATE_BYTES)
    if len(state) != STATE_BYTES:
        raise ValueError('Complete private probe state required')
    result = {name:struct.unpack_from('<I', state, 4*i)[0]
              for i, name in enumerate(FIELDS)}
    result['limits'] = ('Read-only stable observation, not common instruction phase, '
                        'peer equality, cleanup, recruitment or persistence acceptance.')
    if result['latched'] != 1 or result['state'] != 4 or result['completed'] != 1:
        return result
    checks = {}

    def read(at, count):
        if not 0x10000 <= at < 2**32-count or not 0 < count <= 8192*8:
            raise ValueError('Bounded private reserve observation required')
        value = mem.read(at, count)
        if len(value) != count or checks.setdefault((at,count), value) != value:
            raise ValueError('Truncated or changing private reserve observation')
        return value

    def u32(at):
        return struct.unpack('<I', read(at,4))[0]

    def text(at):
        value = bytearray()
        for i in range(257):
            unit = read(at+2*i,2)
            if unit == b'\0\0':
                return value.decode('utf-16-le')
            value += unit
        raise ValueError('Bounded terminated reserve key required')

    world, screen = result['world'], result['screen']
    if (u32(0x8bc564) != world or u32(view.DATA) != 2
            or u32(view.DATA+4) != world or u32(view.DATA+8) != screen
            or u32(screen) != 0x808bc0):
        raise ValueError('Current owned reserve window required')
    header = read(world+0x743,18)
    begin, end, cap, _, dummy = struct.unpack('<IIIHI',header)
    if not (0x10000 <= begin < end <= cap < 2**32 and
            (end-begin)%8 == (cap-begin)%8 == 0 and cap-begin <= 8192*8):
        raise ValueError('Bounded reserve registry required')
    registry = read(begin,end-begin)
    vector = read(screen+0xfe,16)
    allocator, start, stop, capacity = struct.unpack('<4I',vector)
    if (start,stop,capacity) != (0,0,0) and not (
            0x10000 <= start <= stop <= capacity < 2**32
            and (stop-start)%4 == (capacity-start)%4 == 0 and capacity-start <= 128*4):
        raise ValueError('Bounded original reserve pointer vector required')
    pointers = list(struct.unpack('<'+'I'*((stop-start)//4),
                                read(start,stop-start))) if stop != start else []
    if len(set(pointers)) != len(pointers):
        raise ValueError('Duplicate native reserve Actor pointer')
    rows = []
    seen = set()
    for pointer in pointers:
        actor = read(pointer,0x1100)
        def field(offset):
            return struct.unpack_from('<I',actor,offset)[0]
        ident = field(0x146)
        slot, generation = ident>>16, ident&65535
        if (not 0 < slot < len(registry)//8 or ident in seen
                or struct.unpack_from('<IHH',registry,slot*8) != (pointer,0,generation)
                or pointer == dummy or field(0) != 0x80c1d0):
            raise ValueError('Current distinct native reserve Actor required')
        seen.add(ident)
        row = dict(full_id=ident, template=text(field(0x199)), key=text(field(0x152)),
            gsid_bits=field(0x171), owner=field(0x163),
            hp=struct.unpack_from('<i',actor,0x281)[0], xp=field(0xc76),
            inventory_full_id=field(0x1006),
            equipped_full_ids=list(struct.unpack_from('<3I',actor,0x100e)),
            unarmed_id_tier_words=list(struct.unpack_from('<4I',actor,0xf9e)),
            active_hand=actor[0x1029],
            attribute_table_sha256=[hashlib.sha256(actor[0x2a2+i*0x339:0x2a2+(i+1)*0x339]).hexdigest()
                                    for i in range(4)])
        rows.append(row)
    if (mem.read(DATA,STATE_BYTES) != state
            or any(mem.read(at,count) != value for (at,count),value in checks.items())):
        raise ValueError('Reserve observation changed during final reread')
    return dict(result, reserve_vector=dict(container=screen+0xfe, allocator=allocator,
                begin=start, end=stop, capacity=capacity, count=len(rows)), reserves=rows)
