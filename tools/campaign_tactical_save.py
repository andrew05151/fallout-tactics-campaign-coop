"""Development-only original tactical Save lease for the WinPE7 successor."""
from functools import lru_cache
import struct

from tools import campaign_bunker_ai_deadline as deadline
from tools import campaign_bunker_handoff as handoff
from tools import campaign_cinematic_playback as movie
from tools import campaign_encounter_recovery_alpha as parent
from tools import campaign_freeport_manual_save as previous
from tools import campaign_load_host as load_host
from tools import campaign_pe_layout as layout
from tools import campaign_runtime_freeport as runtime
from tools import campaign_runtime_debrief as debrief
from tools import campaign_runtime_rockfalls_entry as rockfalls
from tools import campaign_runtime_rockfalls_endings as rockfalls_endings
from tools import campaign_runtime_rockfalls_terminal as rockfalls_terminal
from tools import campaign_session_lifecycle as lifecycle
from tools import campaign_terminal_outcome as terminal
from tools.campaign_freeport_debrief_patch import assemble, replace_once
from tools.campaign_unified_sources import sha


# Keep the experimental receipt out of the inherited Freeport Save receipt.
# Both ranges are in the same private writable PE page.
DATA = previous.DATA + 128
ADMISSIONS = {2: previous.ADMISSION, 3: rockfalls.ADMISSION}
COUNTER, DEPTH = 0x2eb, 0x2db
WORLD = 0x8bc564
TICK_RETURN = 0x4fc178
ADDRESS = parent.ADDRESS + 4096
RECEIPT_FIELDS = ('state', 'attempts', 'completed', 'native_result', 'world', 'campaign',
                  'client', 'selected_string', 'reserved', 'busy', 'eligibility_calls',
                  'callback_refusals', 'writer_refusals', 'held_world', 'context',
                  'counter_before', 'depth_before', 'counter_after', 'depth_after',
                  'cold_restore_required')
HOOKS = (
    (previous.save.ELIGIBILITY, 0x15f412e, 6, 0xe9, 'eligibility_route'),
    (previous.save.CALLBACK, 0x15f413f, 6, 0xe9, 'callback_route'),
    (previous.save.SAVE_CALL, 0x15c10af, 5, 0xe8, 'writer_route'),
    (0x4fbf76, 0x1602067, 6, 0xe9, 'tick'),
    (deadline.SITE, 0x1601725, 8, 0xe9, 'deadline_route'),
)


def _held_world():
    """Native lease check shared by the three Save routes and the writer hook."""
    return f'''
 cmp dword ptr [0x948000],1
 jne not_held
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz not_held
 cmp eax,[D+52]
 jne not_held
 cmp byte ptr [eax+0x7c9],1
 jne not_held
 mov edx,[0xd02000]
 cmp edx,[D+56]
 jne not_held
'''


def hold_source(tick_target, deadline_target):
    return f'''
.global tick, deadline_route
tick:
 pushfd
 push eax
 push edx
 cmp dword ptr [D+52],0
 je tick_prior
{_held_world()}
 cmp esi,eax
 jne tick_prior
 cmp dword ptr [D+36],1
 je tick_held
 cmp dword ptr [D+76],1
 je tick_held
 cmp dword ptr [esi+{DEPTH:#x}],-1
 jne tick_held
 jmp clear_hold
not_held:
clear_hold:
 mov dword ptr [D+52],0
 mov dword ptr [D+56],0
 mov dword ptr [D+76],0
tick_prior:
 pop edx
 pop eax
 popfd
 jmp {tick_target:#x}
tick_held:
 pop edx
 pop eax
 popfd
 mov al,0
 jmp {TICK_RETURN:#x}

deadline_route:
 pushfd
 push eax
 push edx
 cmp dword ptr [D+36],1
 jne deadline_prior
{_held_world().replace('not_held', 'deadline_prior')}
 # Only the native write modes in the synchronous admitted chooser call.
 # The earlier RNG draw and the original Read route remain in their old chain.
 cmp dword ptr [esi+0x3f],3
 je deadline_write
 cmp dword ptr [esi+0x3f],4
 jne deadline_prior
deadline_write:
 pop edx
 pop eax
 popfd
 jmp {deadline.CONTINUE:#x}
deadline_prior:
 pop edx
 pop eax
 popfd
 jmp {deadline_target:#x}
'''


def _path(context):
    return f'user/$$current$$/mission{context:02}.sav\0'.encode('utf-16-le')


def _idle_requirements(*, bind_export_identity):
    """Use current-World identity for receipts that survive a native rehost."""
    export_gate = '''
 call current_bunker_export
 test eax,eax
 jne refused
 # Preserve the addresses used by the subsequent native Save overlays.
 .fill 17-(.-gate_export),1,0x90
''' if bind_export_identity else f'''
 cmp esi,[{handoff.DATA+4:#x}]
 jne previous_lease
 cmp dword ptr [{handoff.DATA:#x}],0
 jne refused
'''
    return f''' mov esi,{runtime.DATA:#x}
 mov edi,{debrief.DATA:#x}
 mov ebx,{terminal.DATA:#x}
 cmp dword ptr [0xd02000],2
 je gate_story
 mov esi,{rockfalls_endings.runtime.DATA:#x}
 mov edi,{rockfalls_endings.DATA:#x}
 mov ebx,{rockfalls_terminal.DATA:#x}
gate_story:
 cmp dword ptr [esi+88],0
 jne refused
 # The original story-close protocol uses phases 19..27. Idle is 0 or 1.
 cmp dword ptr [esi+176],1
 ja refused
 cmp dword ptr [esi+772],0
 jne refused
 cmp dword ptr [esi+796],0
 jne refused
 cmp dword ptr [0xd13300],0
 jne refused
 mov esi,[{WORLD:#x}]
 cmp dword ptr [esi+0x427],0
 jne refused
 cmp esi,[edi+4]
 jne gate_movie
 cmp dword ptr [edi],0
 jne refused
gate_movie:
 cmp esi,[{movie.DATA+4:#x}]
 jne gate_outcome
 cmp dword ptr [{movie.DATA:#x}],0
 jne refused
gate_outcome:
 cmp esi,[ebx+4]
 jne gate_export
 cmp dword ptr [ebx+32],0
 jne refused
gate_export:
{export_gate}
previous_lease:
 mov eax,[D+52]
 test eax,eax
 jz gate_free
 cmp esi,eax
 jne refused
 mov eax,[0xd02000]
 cmp eax,[D+56]
 jne refused
gate_free:'''


@lru_cache(maxsize=2)
def writer_source(*, bind_export_identity=False):
    """Extend the existing Save emitter while forwarding its native argument ABI."""
    source = previous.source()
    source = replace_once(source, f'.equ D,{previous.DATA:#x}', f'.equ D,{DATA:#x}')
    source = replace_once(source, f'.equ S,{previous.ADMISSION:#x}', '')
    for label, pointer in (('S+164', '[ebx+164]'), ('S+16', '[ebx+16]'),
                           ('S+20', '[ebx+20]'), ('S', '[ebx]')):
        source = source.replace('[' + label + ']', pointer)
    source = replace_once(source, ''' cmp dword ptr [0xd02000],2
 jne gate_return''', f''' mov ebx,{ADMISSIONS[2]:#x}
 cmp dword ptr [0xd02000],2
 je gate_admitted_context
 mov ebx,{ADMISSIONS[3]:#x}
 cmp dword ptr [0xd02000],3
 jne gate_return
gate_admitted_context:''')
    source = replace_once(source, ' mov edi,offset bunker_path', ''' mov edi,offset bunker_path
 cmp dword ptr [0xd02000],2
 je gate_path
 mov edi,offset rockfalls_path
gate_path:''')
    source = replace_once(source, ''' cmp dword ptr [0xb45058],0
 jne refused
 cmp dword ptr [0xb45304],0
 jne refused
 cmp dword ptr [0xb4531c],0
 jne refused''', _idle_requirements(bind_export_identity=bind_export_identity))
    source = replace_once(source, ''' cmp eax,2
 je callback_no
 mov eax,fs:0''', ''' cmp eax,1
 jne callback_no
 push eax
 mov eax,[0x8bc564]
 mov [D+52],eax
 mov eax,[0xd02000]
 mov [D+56],eax
 pop eax
 mov eax,fs:0''')
    source = replace_once(source, ''' cmp eax,2
 je writer_no
 cmp eax,1
 jne native_writer''', ''' cmp eax,1
 jne writer_no
 cmp dword ptr [D+52],0
 je writer_no
 # Validate the chooser's first native argument without borrowing it later.
 pushfd
 pushad
 mov eax,[esp+40]
 call protected_name
 test eax,eax
 jnz protected_writer
 popad
 popfd''')
    source = replace_once(source, ''' mov [D+16],eax
 mov eax,[0x8bdd2c]''', f''' mov [D+16],eax
 mov ecx,[eax+{COUNTER:#x}]
 mov [D+60],ecx
 mov ecx,[eax+{DEPTH:#x}]
 mov [D+64],ecx
 mov eax,[0x8bdd2c]''')
    source = replace_once(source, ''' mov eax,[ebx+20]
 mov [D+24],eax
 mov eax,[esp+8]''', ''' push ecx
 mov ecx,0xb1fd80
 cmp dword ptr [0xd02000],2
 je writer_admission
 mov ecx,0xc1fd80
writer_admission:
 mov eax,[ecx+20]
 mov [D+24],eax
 pop ecx
 mov eax,[esp+8]''')
    source = replace_once(source, '''writer_recorded:
 mov dword ptr [D+36],0
 popad
 popfd
 ret 20
writer_no:''', f'''writer_recorded:
 mov dword ptr [D+36],0
 mov eax,[D+16]
 cmp eax,[{WORLD:#x}]
 jne writer_changed
 mov ecx,[eax+{COUNTER:#x}]
 mov [D+68],ecx
 cmp ecx,[D+60]
 jne writer_changed
 mov ecx,[eax+{DEPTH:#x}]
 mov [D+72],ecx
 cmp ecx,[D+64]
 jne writer_changed
 popad
 popfd
 ret 20
writer_changed:
 mov dword ptr [D+76],1
 mov dword ptr [D],13
 popad
 popfd
 xor eax,eax
 ret 20
protected_writer:
 popad
 popfd
writer_no:''')
    source = replace_once(source, ' pop eax\n # Only the original chooser', ''' pop eax
 mov ecx,[0x8bdd2c]
 # Only the original chooser''')
    source = replace_once(source, ''' mov dword ptr [D],2
 test eax,eax
 jnz writer_recorded''', ''' mov dword ptr [D],2
 test eax,eax
 jz writer_failed
 mov dword ptr [D+76],1
 jmp writer_recorded
writer_failed:''')
    source += '\nrockfalls_path: .byte ' + ','.join(map(str, _path(3))) + '\n'
    return source


def _protected_name_source():
    return '''
protected_name_body:
 # The first original argument points to the chooser's +0x100 String.
 mov ebx,eax
 mov edx,4
 call readable
 test eax,eax
 jz name_refused
 mov esi,[ebx]
 lea eax,[esi-4]
 mov edx,4
 call readable
 test eax,eax
 jz name_refused
 mov ecx,[esi-4]
 test ecx,ecx
 jz name_refused
 cmp ecx,259
 ja name_refused
 lea edx,[ecx*2+2]
 mov eax,esi
 call readable
 test eax,eax
 jz name_refused
 mov ecx,[esi-4]
 cmp word ptr [esi+ecx*2],0
 jne name_refused
 mov edi,esi
find_basename:
 movzx eax,word ptr [esi]
 test ax,ax
 jz name_refused
 cmp ax,47
 je path_separator
 cmp ax,92
 jne path_next
path_separator:
 lea edi,[esi+2]
path_next:
 add esi,2
 dec ecx
 jnz find_basename
 cmp esi,edi
 je name_refused
 mov ecx,esi
 sub ecx,edi
 shr ecx,1
 mov esi,edi
check_alias:
 cmp word ptr [esi],126
 je name_refused
 add esi,2
 dec ecx
 jnz check_alias
 mov esi,edi
 mov edi,offset automatic_prefix
 call prefix_matches
 test eax,eax
 jnz name_refused
 mov edi,offset entry_prefix
 jmp prefix_matches
name_refused:
 mov eax,1
 ret
prefix_matches:
 push esi
prefix_next:
 mov dl,[edi]
 test dl,dl
 jz prefix_yes
 mov ax,[esi]
 cmp ax,65
 jb prefix_compare
 cmp ax,90
 ja prefix_compare
 add ax,32
prefix_compare:
 movzx ecx,dl
 cmp eax,ecx
 jne prefix_no
 inc edi
 add esi,2
 jmp prefix_next
prefix_yes:
 mov eax,1
 jmp prefix_done
prefix_no:
 xor eax,eax
prefix_done:
 pop esi
 ret
automatic_prefix: .asciz "fotcoopauto"
entry_prefix: .asciz "fotcoopentry"
'''


@lru_cache(maxsize=2)
def code(*, bind_export_identity=False):
    source = writer_source(bind_export_identity=bind_export_identity)
    source += _protected_name_source() + hold_source(HOOKS[3][1], HOOKS[4][1])
    source += '.global protected_name\n' + runtime.fx_wrapper('protected_name', 'protected_name_body')
    for _, target, _, _, name in HOOKS[:3]:
        entry = name.removesuffix('_route')
        source += f'''
.global {name}
{name}:
 pushfd
 cmp dword ptr [0xd02000],2
 je {entry}_tactical
 cmp dword ptr [0xd02000],3
 jne {entry}_prior
{entry}_tactical:
 cmp dword ptr [0x948000],1
 jne {entry}_prior
 popfd
 jmp {entry}
{entry}_prior:
 popfd
 jmp {target:#x}
'''
    if bind_export_identity:
        source += f'''
current_bunker_export:
 # The engine can reuse a retiring Bunker's World address after rehosting.
 cmp esi,[{handoff.DATA+4:#x}]
 jne previous_export
 mov eax,[0x8bc384]
 cmp eax,[{handoff.DATA+8:#x}]
 jne previous_export
 mov eax,[eax+0xfe]
 cmp eax,[{handoff.DATA+12:#x}]
 jne previous_export
 mov eax,[{handoff.DATA:#x}]
 ret
previous_export:
 xor eax,eax
 ret
'''
    machine, symbols = assemble(source, ADDRESS, 'eligibility_route')
    if len(machine) > 4096:
        raise ValueError('Bounded tactical Save helper required')
    return machine, symbols


def overlay(raw):
    """Extend only the known disposable parent image."""
    if sha(raw) != parent.IMAGE_SHA:
        raise ValueError('Exact WinPE7 encounter-recovery development image required')
    meta = layout.inspect(raw)
    last = meta['sections'][-1]
    if (meta['size_of_image'] + 0x400000 != ADDRESS
            or last['raw'] + last['raw_size'] != len(raw)
            or last['flags'] != 0x60000020):
        raise ValueError('Gap-free executable tail required')
    data_offset = lifecycle.offset(raw, DATA, 80)
    if raw[data_offset:data_offset+80] != bytes(80):
        raise ValueError('Unused tactical Save receipt required')
    machine, symbols = code()
    out = bytearray(raw)
    for site, target, size, opcode, label in HOOKS:
        at = lifecycle.offset(raw, site, size)
        old = bytes([opcode]) + struct.pack('<i', target-site-5) + b'\x90' * (size-5)
        if raw[at:at+size] != old:
            raise ValueError('Exact preceding tactical Save hook required: ' + label)
        out[at:at+size] = bytes([opcode]) + struct.pack('<i', symbols[label]-site-5) + b'\x90' * (size-5)
    out += machine + bytes(4096-len(machine))
    for field in (8, 16):
        struct.pack_into('<I', out, last['header']+field, last['raw_size']+4096)
    optional = struct.unpack_from('<I', raw, 60)[0] + 24
    for field in (4, 56):
        at = optional + field
        struct.pack_into('<I', out, at, struct.unpack_from('<I', raw, at)[0]+4096)
    image = bytes(out)
    layout.inspect(image)
    return image


def snapshot(memory):
    return dict(zip(RECEIPT_FIELDS, struct.unpack('<20I', memory.read(DATA, 80))))


def validate_written(app, selected, *, context, original_base, mp22):
    """Run the normal Load preparation on one canonical writer output in memory."""
    if context not in ADMISSIONS:
        raise ValueError('Admitted tactical Save context required')
    path = load_host.source_path(app, selected)
    if path.name.casefold().startswith(('fotcoopauto', 'fotcoopentry')):
        raise ValueError('Protected automatic checkpoint name')
    raw, identity = load_host._read(path, load_host.load.c.m.LIMIT)
    ownership = load_host.load.embedded_ownership(raw, roster=True)
    prepared = load_host.load.prepare(raw, ownership, roster=True)
    if getattr(prepared, 'context', None) != context:
        raise ValueError('Written save differs from its active tactical context')
    _, report = prepared.build(original_base, mp22, selectable_host=True,
                               shared_sightings=context == 3)
    if not load_host._same(path, identity):
        raise ValueError('Writer output changed during Load preparation')
    return report
