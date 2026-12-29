"""Current-roster terminal Bunker export through existing native machinery.

Native ChangePlayer and the accepted complete cache transaction normalize the
retiring World to the host before original campaign serialization. Pre-export
identities/assignments remain diagnostic rows for subsequent native import
binding. No display-name selection, new save format or transport is introduced.
"""
from functools import lru_cache
import re
import struct
from tools import campaign_unified_sources as pe
from tools import campaign_runtime_bunker as runtime
from tools import campaign_runtime_roster as roster
from tools import campaign_bunker_exit as exit_gate
from tools import campaign_assignment_cache as cache
from tools import campaign_assignment_action as action
from tools import campaign_map_transition as maps
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='8f2c63a92c201bbfab8aca9ea848c79b9f98754ada51e9aefa42900078cef041'
ADDRESS,CACHE,DATA,CACHE_DATA=0x15a0000,0x15a2000,0x15a3000,0x15a4000
HANDOFF,WRITER,ENDING,SELECTOR=0x6a243e,0x6a2fd7,0x6a3040,0x685858
FIELDS=action.FIELDS
ROW_SIZE=80
# Current transition image keeps immutable pre-transfer templates in the same
# resettable receipt page, outside the inherited six export rows.
COMMITTED_DIGEST=DATA+0x260
COMMITTED_CONTEXT=DATA+0x280
TEMPLATES=DATA+0x300
TEMPLATE_BYTES=512


@lru_cache(maxsize=1)
def cache_code():
    with pe.capture()as emitted:cache.code()
    text=next(s.text for s in emitted if s.address==cache.ADDRESS)
    before=f'.equ D,{cache.DATA:#x}'
    if text.count(before)!=1:raise ValueError('Exact reusable native cache source required')
    text=text.replace(before,f'.equ D,{CACHE_DATA:#x}')
    machine,symbols=assemble(text,CACHE,'prepare')
    if len(machine)>4096:raise ValueError('Bounded reused cache helper required')
    return machine,symbols,text


def selector_source(old_selector):
    with pe.capture()as emitted:action.code(old_selector)
    text=next(s.text for s in emitted if s.address==action.ADDRESS)
    text=text[text.index('\nselector:'):text.index('\n.balign 4\noffsets:')]
    # Reuse the accepted original Action frame/vector/String lifetime checks.
    offsets={4:4,8:32,44:36,48:28,52:40}
    def offset(match):
        value=int(match[1])
        if value not in offsets:raise ValueError('Unknown native selector state reference')
        return f'B+{offsets[value]}'
    text=re.sub(r'A\+(\d+)',offset,text).replace('[A]','[B]')
    text=text.replace(f"{cache.code()[1]['readable']:#x}",f"{cache_code()[1]['readable']:#x}")
    return text


def map_source():
    text=maps.assembly()
    text=text[text.index('\nclient_ok:'):text.index('\n# The guest exported')]
    text=text.replace('client_ok:', 'present_map:\n pushad\n call map_scope\n test eax,eax\n jz failed\n mov esi,[B+12]\n mov ebx,[B+16]')
    text=text.replace('call guest_reveal',f"call {maps.code()[1]['guest_reveal']:#x}")
    text=text.replace('call readable',f"call {cache_code()[1]['readable']:#x}")
    # Only internal labels are renamed; the native calls/constants stay exact.
    for label in ('map_ready','failed','done'):
        text=re.sub(r'\b'+label+r'\b','bunker_map_'+label,text)
    return text


def code(old_handoff,old_writer,old_ending,old_selector,old_active):
    c=cache_code()[1];r=roster.code()[1]
    fields=','.join(hex(n)for n in FIELDS)
    text=f'''.intel_syntax noprefix
.section .text,"ax"
.global handoff,writer,ending,active_map,merge,selector,present_map
.equ B,{DATA:#x}
.equ C,{CACHE_DATA:#x}
.equ A,{maps.DATA:#x}
.equ F,0xd0e000
handoff:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 push ebp
 cmp dword ptr [0xd02000],1
 jne handoff_plain
 inc dword ptr [B+72]
 call qualify
 test eax,eax
 jz handoff_plain
 call merge
 test eax,eax
 jz handoff_plain
 cmp dword ptr [B+16],38
 jne handoff_plain
 # Guest has the same normalized retiring World but never writes canonical CAM.
 call present_map
 mov dword ptr [B],6
 # Original Game::End(16), after the read-only native map retires.
 mov eax,[0x8bc384]
 cmp eax,[B+8]
 jne poisoned
 mov edx,0x110
 call {c['readable']:#x}
 test eax,eax
 jz poisoned
 mov eax,[0x8bc384]
 cmp dword ptr [eax],0x801ac8
 jne poisoned
 mov ecx,eax
 mov edx,[eax]
 push 16
 call dword ptr [edx+0x38]
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 # Exact original no-local-allocation early epilogue of Campaign::EndMission.
 jmp 0x6a2478
handoff_plain:
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {old_handoff:#x}

qualify:
 mov dword ptr [B+76],1
 cmp dword ptr [B],0
 jne no
 cmp dword ptr [0x948000],1
 jne no
 cmp dword ptr [0xd02000],1
 jne no
 call {exit_gate.CONTEXT:#x}
 test eax,eax
 jz no
 mov dword ptr [B+76],2
 call {runtime.PAGES['context']+0x346:#x}
 test eax,eax
 jz no
 mov dword ptr [B+76],3
 mov eax,[0x8bc564]
 mov [B+4],eax
 mov eax,[0x8bc384]
 mov [B+8],eax
 mov eax,[eax+0xfe]
 mov [B+12],eax
 mov eax,[0x8bdd2c]
 mov [B+64],eax
 # A successful shared physical predicate is required, not just a menu close.
 sub esp,8
 mov dword ptr [esp],0
 mov dword ptr [esp+4],0x101
 mov ecx,esp
 call {exit_gate.ADDRESS:#x}
 add esp,8
 test al,al
 jz no
 mov dword ptr [B+76],4
 mov eax,[B+12]
 movzx edx,byte ptr [eax+0x10b]
 cmp edx,1
 je qualified_host
 cmp edx,38
 jne no
 cmp dword ptr [F+4],3
 jne no
 cmp word ptr [eax+0x138],8
 jne no
 cmp dword ptr [eax+0x248],0
 jne no
 jmp qualified
qualified_host:
 cmp dword ptr [F+4],1
 jne no
 cmp word ptr [eax+0x138],1
 jne no
 mov ecx,[eax+0x248]
 cmp ecx,[F+104]
 jne no
 test ecx,ecx
 jz no
qualified:
 mov dword ptr [B+76],5
 mov [B+16],edx
 mov eax,[B+4]
 mov eax,[eax+0x2eb]
 mov [B+20],eax
 mov eax,1
 ret
no:
 xor eax,eax
 ret

merge:
 mov ecx,[B+4]
 call {c['prepare']:#x}
 test eax,eax
 jz refused
 mov eax,[C+12]
 mov [B+24],eax
 xor ebx,ebx
capture_row:
 imul edx,ebx,20
 mov esi,[C+128+edx+4]
 imul edi,ebx,{ROW_SIZE}
 add edi,B+128
 mov eax,[esi+0x146]
 mov [edi],eax
 mov eax,[esi+0x163]
 mov [edi+4],eax
 mov [edi+8],esi
 cmp dword ptr [esi+0x281],0
 jle cancel_refused
 xor ecx,ecx
capture_word:
 mov edx,[offsets+ecx*4]
 mov eax,[esi+edx]
 mov [edi+12+ecx*4],eax
 inc ecx
 cmp ecx,{len(FIELDS)}
 jb capture_word
 inc ebx
 cmp ebx,[B+24]
 jb capture_row
 mov dword ptr [B],2
 xor ebx,ebx
transfer_row:
 imul esi,ebx,{ROW_SIZE}
 add esi,B+128
 cmp dword ptr [esi+4],38
 jne transfer_next
 mov eax,[esi]
 mov [B+32],eax
 mov dword ptr [B+28],1
 sub esp,32
 mov edi,esp
 mov [B+36],edi
 mov ecx,edi
 call 0x6856b0
 mov byte ptr [edi+0x10],1
 mov ecx,edi
 call 0x685800
 mov eax,[edi+0xb]
 sub eax,12
 dec dword ptr [eax]
 jnz action_released
 push eax
 call 0x6c4e50
 add esp,4
action_released:
 add esp,32
 mov dword ptr [B+36],0
 cmp dword ptr [B+28],3
 jne poisoned
 inc dword ptr [B+44]
transfer_next:
 inc ebx
 cmp ebx,[B+24]
 jb transfer_row
 call unchanged
 test eax,eax
 jz poisoned
 mov ecx,[B+4]
 call {c['commit']:#x}
 test eax,eax
 jz poisoned
 call unchanged
 test eax,eax
 jz poisoned
 mov dword ptr [B],3
 mov eax,1
 ret
cancel_refused:
 call {c['cancel']:#x}
refused:
 mov dword ptr [B],13
 xor eax,eax
 ret

unchanged:
 mov ebp,[B+4]
 cmp ebp,[0x8bc564]
 jne no
 mov eax,[ebp+0x2eb]
 cmp eax,[B+20]
 jne no
 xor ebx,ebx
compare_row:
 imul edi,ebx,{ROW_SIZE}
 add edi,B+128
 mov eax,[edi]
 call {r['resolve']:#x}
 test eax,eax
 jz no
 cmp eax,[edi+8]
 jne no
 mov esi,eax
 xor ecx,ecx
compare_word:
 mov edx,[offsets+ecx*4]
 mov eax,[edi+12+ecx*4]
 cmp ecx,1
 jne compare_value
 mov eax,1
compare_value:
 cmp eax,[esi+edx]
 jne no
 inc ecx
 cmp ecx,{len(FIELDS)}
 jb compare_word
 inc ebx
 cmp ebx,[B+24]
 jb compare_row
 mov eax,1
 ret

writer:
 push dword ptr [esp+8]
 push dword ptr [esp+8]
 call {old_writer:#x}
 pushfd
 pushad
 cmp dword ptr [B],3
 jne writer_return
 cmp dword ptr [B+16],1
 jne writer_return
 mov edx,[0x8bc564]
 cmp edx,[B+4]
 jne writer_return
 mov [B+52],eax
 inc dword ptr [B+48]
 test al,al
 jz writer_return
 mov dword ptr [B],4
writer_return:
 popad
 popfd
 ret 8

ending:
 pushfd
 pushad
 cmp dword ptr [0xd02000],1
 jne ending_no_diagnostic
 inc dword ptr [B+80]
ending_no_diagnostic:
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 cmp dword ptr [B],4
 jne ending_return
 cmp dword ptr [B+16],1
 jne ending_return
 cmp dword ptr [B+48],1
 jne ending_return
 cmp byte ptr [B+52],0
 je ending_return
 mov eax,[0x8bdd2c]
 cmp eax,[B+64]
 jne ending_return
 cmp dword ptr [eax+0x14],0
 jne ending_return
 mov eax,[0x8bc564]
 cmp eax,[B+4]
 jne ending_return
 push ebp
 call present_map
 pop ebp
 mov dword ptr [B],6
ending_return:
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 jmp {old_ending:#x}

active_map:
 call {old_active:#x}
 test eax,eax
 jnz active_return
 pushfd
 pushad
 cmp dword ptr [0xd02000],1
 jne active_bad
 cmp dword ptr [A],2
 jne active_bad
 cmp dword ptr [B],3
 je active_stage
 cmp dword ptr [B],4
 jne active_bad
active_stage:
 mov eax,[0x8bc564]
 cmp eax,[B+4]
 jne active_bad
 cmp eax,[A+28]
 jne active_bad
 mov eax,[B+12]
 cmp eax,[A+8]
 jne active_bad
 cmp eax,[F+16]
 jne active_bad
 mov eax,[A+4]
 cmp eax,[B+16]
 jne active_bad
 mov eax,[A+12]
 mov edx,0x1f5
 call {c['readable']:#x}
 test eax,eax
 jz active_bad
 mov eax,[A+12]
 cmp dword ptr [eax],0x82d2a8
 jne active_bad
 mov eax,[A+16]
 mov edx,0x18f
 call {c['readable']:#x}
 test eax,eax
 jz active_bad
 mov eax,[A+16]
 cmp dword ptr [eax],0x82db04
 jne active_bad
 mov dword ptr [esp+28],1
 jmp active_done
active_bad:
 mov dword ptr [esp+28],0
active_done:
 popad
 popfd
active_return:
 ret

map_scope:
 # Native export can retire Actors, but map construction must still borrow
 # the same live campaign/Game/Client/Provider/Server, never cached Actors.
 cmp dword ptr [0x948000],1
 jne no
 cmp dword ptr [0xd02000],1
 jne no
 cmp dword ptr [B],3
 je map_stage
 cmp dword ptr [B],4
 jne no
map_stage:
 mov eax,[0x8bc564]
 cmp eax,[B+4]
 jne no
 mov edx,0x800
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[0x8bdd2c]
 cmp eax,[B+64]
 jne no
 mov edx,0x251
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[0x8bc384]
 cmp eax,[B+8]
 jne no
 mov edx,0x110
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[0x8bc384]
 cmp dword ptr [eax],0x801ac8
 jne no
 mov eax,[eax+0xfe]
 cmp eax,[B+12]
 jne no
 cmp eax,[F+16]
 jne no
 mov edx,0x255
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov esi,[B+12]
 cmp dword ptr [esi],0x824ec0
 jne no
 cmp dword ptr [esi+9],0x824d34
 jne no
 cmp dword ptr [B+16],38
 je map_guest
 cmp dword ptr [B+16],1
 jne no
 mov eax,[esi+4]
 mov edx,0x2c
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[esi+4]
 cmp dword ptr [eax],0x83366c
 jne no
 cmp [eax+0x28],esi
 jne no
 cmp byte ptr [esi+0x10b],1
 jne no
 cmp word ptr [esi+0x138],1
 jne no
 mov eax,[esi+0x248]
 cmp eax,[F+104]
 jne no
 mov edx,0xfb
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[esi+0x248]
 cmp dword ptr [eax],0x825260
 jne no
 mov eax,1
 ret
map_guest:
 # Native network Guest Provider differs from the host loopback Provider.
 mov eax,[esi+4]
 mov edx,0x54
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[esi+4]
 cmp dword ptr [eax],0x832aa4
 jne no
 cmp [eax+0x48],esi
 jne no
 cmp byte ptr [esi+0x10b],38
 jne no
 cmp word ptr [esi+0x138],8
 jne no
 cmp dword ptr [esi+0x248],0
 jne no
 mov eax,1
 ret

poisoned:
 mov dword ptr [B],14
parked:
 push 1000
 call dword ptr [0x7fc19c]
 jmp parked
{selector_source(old_selector)}
{map_source()}
.balign 4
offsets:
 .long {fields}
'''
    machine,symbols=assemble(text,ADDRESS,'handoff')
    if len(machine)>8192:raise ValueError('Bounded Bunker terminal helper required')
    return machine,symbols,text


def transform(raw,*,intermission_symbols):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted shared-exit parent required')
    expected={HANDOFF:(0xe9,0xd0068a),WRITER:(0xe8,0xd006c3),ENDING:(0xe9,maps.ADDRESS),
              SELECTOR:(0xe8,0xd0061b)}
    for at,(op,target)in expected.items():
        pos=runtime._position(raw,at)
        if raw[pos:pos+5]!=bytes([op])+struct.pack('<i',target-at-5):
            raise ValueError('Exact preceding native Bunker chain required')
    machine,symbols,text=code(expected[HANDOFF][1],expected[WRITER][1],expected[ENDING][1],
                              expected[SELECTOR][1],intermission_symbols['active_map'])
    out=bytearray(raw);hooks=[]
    for at,label in ((HANDOFF,'handoff'),(WRITER,'writer'),(ENDING,'ending'),(SELECTOR,'selector')):
        pos=runtime._position(raw,at);before=raw[pos:pos+5]
        out[pos:pos+5]=before[:1]+struct.pack('<i',symbols[label]-at-5)
        hooks.append(dict(address=at,bytes=5,label='bunker_terminal_'+label,previous_bytes=before.hex(),router=symbols[label]))
    # Extend the existing map lifetime checks, retaining original M1 behavior.
    active=intermission_symbols['active_map'];matches=[]
    for label,end in (('map_tick','world_tick'),('world_tick','parked_bunker')):
        start=intermission_symbols[label];stop=intermission_symbols[end]
        for address in range(start,stop-4):
            pos=runtime._position(raw,address)
            if raw[pos:pos+5]==b'\xe8'+struct.pack('<i',active-address-5):matches.append(address)
    if len(matches)!=2:raise ValueError('Exact two intermission map lifetime calls required')
    for at in matches:
        pos=runtime._position(raw,at);before=raw[pos:pos+5]
        out[pos:pos+5]=b'\xe8'+struct.pack('<i',symbols['active_map']-at-5)
        hooks.append(dict(address=at,bytes=5,label='bunker_terminal_active_map',previous_bytes=before.hex(),router=symbols['active_map']))
    cache_machine,cache_symbols,cache_text=cache_code()
    body=machine+bytes(8192-len(machine))+cache_machine+bytes(4096-len(cache_machine))
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0];header=table+count*40
    if (header+80>struct.unpack_from('<I',raw,opt+60)[0]or raw[header:header+80]!=bytes(80)
            or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>ADDRESS-pe.BASE):
        raise ValueError('Two bounded terminal sections required')
    for i,(name,address,content,flags)in enumerate(((b'.bterm',ADDRESS,body,0x60000020),
            (b'.btermst',DATA,bytes(8192),0xc0000040))):
        start=len(out);out+=content
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,len(content),address-pe.BASE,
                         len(content),start,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,count+2)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+len(body))
    struct.pack_into('<I',out,opt+8,struct.unpack_from('<I',raw,opt+8)[0]+8192)
    struct.pack_into('<I',out,opt+56,CACHE_DATA-pe.BASE+4096)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),hooks=hooks,
        address=ADDRESS,data=DATA,symbols=symbols,cache_symbols=cache_symbols,
        helper_sha256=pe.sha(machine),helper_bytes=len(machine),cache_sha256=pe.sha(cache_machine),
        limits='UNACCEPTED Bunker terminal native merge/export/map candidate. Assignment rebinding, '
               'map updates/mission admission, Windows and release remain pending.'),dict(terminal=text,cache=cache_text)


def snapshot(mem,*,pre_transfer_templates=False):
    names=('state','world','game','client','role','tick','count','selector_state','selected_id',
           'action','vector','transfers','writer_calls','writer_result','reserved','error','manager')
    result=dict(zip(names,struct.unpack('<17I',mem.read(DATA,68))))
    result.update(zip(('handoff_calls','qualification_step','ending_calls'),
                      struct.unpack('<3I',mem.read(DATA+72,12))))
    if result['count']<=6:
        result['original_roster']=[dict(zip(('full_id','owner','pointer'),
            struct.unpack('<3I',mem.read(DATA+128+i*ROW_SIZE,12))))for i in range(result['count'])]
        if pre_transfer_templates and result['state'] in (4,6) and result['role']==1:
            for i,row in enumerate(result['original_roster']):
                raw=mem.read(TEMPLATES+i*TEMPLATE_BYTES,TEMPLATE_BYTES)
                units=struct.unpack('<256H',raw)
                row['native_template']=raw[:2*units.index(0)].decode('utf-16-le')
            if mem.read(DATA,68)!=struct.pack('<17I',*(result[name]for name in names)):
                raise ValueError('Native departure receipt changed during template read')
    return result
