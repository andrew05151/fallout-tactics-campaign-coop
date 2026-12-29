"""Private terminal saved-M2 handoff through the whole native Change Player.

The carried Farsight has no M1 COOP tag. One armed empty-selector action receives
her descriptor ID through the native vector insertion API. All other actions
retain native tag selection. No tactical play may resume after the transfer:
native XP caches still describe the pre-transfer rosters. This is not a general
assignment feature or authorization to publish a completed checkpoint.
"""
from functools import lru_cache
import struct

from tools import campaign_freeport_debrief_patch as previous
from tools import campaign_handoff_patch as original

ADDRESS,RAW_OFFSET=0x943000,0x521000
STATUS=0x91fed0
WRITER=0x91fff0
SELECTOR_CALL=0x685858


def assembly(spec,*,context='freeport'):
    path=previous.previous.previous.saved_map(spec,context)
    _,front,helpers=previous.code(spec,True,context=context)
    _,old=original.previous.code()
    source=original.assembly(True)
    source=previous.replace_once(source,'.equ T, 0x91f0a0',f'.equ T, {STATUS:#x}')
    source=previous.replace_once(source,'.equ D, 0x91f000',f'.equ D, {previous.DATA:#x}')
    for label in ('same_context','same_members','context','members','readable'):
        source=source.replace(hex(old[label]),hex(helpers[label]))
    source=source.replace(hex(old['competitive']),hex(front['competitive']))
    source=previous.replace_once(source,''' cmp [0x91f080],ebp
 jne return_handoff
 cmp dword ptr [0x91f084],2
 jne return_handoff
''','')
    source=previous.replace_once(source,','.join(str(v) for v in original._map()),
        ','.join(str(v) for v in (path+'\0').encode('utf-16-le')))
    source=previous.replace_once(source,f'mov edx,{len(original._map())}',
        f'mov edx,{len((path+chr(0)).encode("utf-16-le"))}')
    source=previous.replace_once(source,f'mov ecx,{len(original._map())}',
        f'mov ecx,{len((path+chr(0)).encode("utf-16-le"))}')
    actors={a[1]:a for a in spec.actors}
    if (set(actors)!={'CORE_rec_hf03','CORE_rec_hm09','CORE_prefab1'}
            or any(a[3]!=(38 if key=='CORE_rec_hf03' else 1) for key,a in actors.items())):
        raise ValueError('Finite original savedM2 squad required')
    guest=actors['CORE_rec_hf03'][2]
    for key,old_id in (('CORE_rec_hf03','0x02900016'),('CORE_rec_hm09','0x02930012'),('CORE_prefab1','0x051b0000')):
        source=source.replace(old_id,hex(actors[key][2]<<16))
    source=source.replace('656*8',f'{guest}*8')
    source=previous.replace_once(source,f'cmp word ptr [eax+{guest}*8+6],0x16',
                                 f'cmp word ptr [eax+{guest}*8+6],0')
    source=previous.replace_once(source,''' push dword ptr [0x82ea44]
 push offset original_tag
 lea ecx,[edi+32]
 call 0x6c8bf0
 lea eax,[edi+32]
 push eax
 lea ecx,[edi+0xb]
 call 0x6c8e80
''','')
    source=previous.replace_once(source,''' call unique_target
 test eax,eax
 jz release_rejected
 mov ecx,edi
 call 0x685800
 mov dword ptr [T],11
''',''' mov [T+84],edi
 mov dword ptr [T+88],1
 mov ecx,edi
 call 0x685800
 mov dword ptr [T+84],0
 mov dword ptr [T],11
 cmp dword ptr [T+88],3
 jne release_action
 mov dword ptr [T+88],4
''')
    source=previous.replace_once(source,''' mov eax,[edi+32]
 call release_string
''','')
    source=previous.replace_once(source,'return_handoff:\n popad',
        'return_handoff:\n mov dword ptr [T+84],0\n popad')
    # The old bounded list proof checks identity/link uniqueness. Also bind the
    # native count used by remove/add to the same exact pre/post roster mask.
    source=previous.replace_once(source,'''roster_end:
 cmp [edi+4],ebx
 jne roster_bad
 cmp ebp,[esp+20]
''','''roster_end:
 cmp [edi+4],ebx
 jne roster_bad
 mov eax,ebp
 xor edx,edx
roster_count:
 test eax,eax
 jz roster_count_done
 lea ecx,[eax-1]
 and eax,ecx
 inc edx
 jmp roster_count
roster_count_done:
 mov eax,[esp+24]
 cmp [eax+0x4f],edx
 jne roster_bad
 cmp ebp,[esp+20]
''')
    # Remove unused tag lookup and its borrowed tag entirely. The action's native
    # empty String has exactly one constructor reference, released above.
    start=source.index('# Native lookup consumes a copied String by value')
    end=source.index('release_string:',start)
    source=source[:start]+source[end:]
    source=previous.replace_once(source,'original_tag:\n .asciz "COOP_Farsight"\n','')
    source+=selector_assembly(spec,helpers)
    return source


def selector_assembly(spec,h):
    guest=next(a[2] for a in spec.actors if a[1]=='CORE_rec_hf03')
    return f'''
.global selector,save_result
selector:
 push ebp
 mov ebp,esp
 push ecx
 pushfd
 pushad
 cmp dword ptr [T],1
 jne selector_forward
 cmp dword ptr [T+8],1
 jne selector_forward
 cmp dword ptr [T+88],1
 jne selector_forward
 cmp [T+84],esi
 jne selector_forward
 cmp dword ptr [ebp+4],0x68585d
 jne selector_forward
 cmp dword ptr [ebp+8],0x8af7e4
 jne selector_forward
 test ebx,ebx
 jnz selector_forward
 cmp edi,[T+4]
 jne selector_forward
 lea eax,[edi+0x603]
 cmp eax,[ebp-4]
 jne selector_forward
 lea eax,[ebp+0x24]
 cmp eax,[ebp+12]
 jne selector_forward
 mov [T+92],eax
 mov dword ptr [T+88],2
selector_forward:
 popad
 popfd
 push dword ptr [ebp+12]
 push dword ptr [ebp+8]
 call 0x501d50
 pushfd
 pushad
 cmp dword ptr [T],1
 jne selector_return
 cmp dword ptr [T+8],1
 jne selector_return
 cmp dword ptr [T+88],2
 jne selector_return
 cmp [T+84],esi
 jne selector_return
 cmp edi,[T+4]
 jne selector_return
 cmp dword ptr [ebp+4],0x68585d
 jne selector_return
 mov eax,[ebp+12]
 cmp eax,[T+92]
 jne selector_return
 mov edx,16
 call {h['readable']:#x}
 test eax,eax
 jz selector_return
 mov eax,esi
 mov edx,17
 call {h['readable']:#x}
 test eax,eax
 jz selector_return
 cmp dword ptr [esi],0x82b7a0
 jne selector_return
 cmp dword ptr [esi+0xb],0x8af7e4
 jne selector_return
 cmp byte ptr [esi+0xf],1
 jne selector_return
 cmp byte ptr [esi+0x10],1
 jne selector_return
 call selector_context
 test eax,eax
 jz selector_return
 mov ecx,[T+92]
 cmp dword ptr [ecx+4],0
 jne selector_return
 cmp dword ptr [ecx+8],0
 jne selector_return
 cmp dword ptr [ecx+12],0
 jne selector_return
 mov dword ptr [T+96],{guest<<16:#x}
 push offset T+96
 push 1
 push dword ptr [ecx+8]
 call 0x430c60
 mov ecx,[T+92]
 mov eax,[ecx+4]
 mov edx,[ecx+8]
 sub edx,eax
 cmp edx,4
 jne selector_return
 mov edx,[ecx+8]
 cmp edx,[ecx+12]
 ja selector_return
 mov edx,4
 call {h['readable']:#x}
 test eax,eax
 jz selector_return
 mov ecx,[T+92]
 mov eax,[ecx+4]
 cmp dword ptr [eax],{guest<<16:#x}
 jne selector_return
 mov dword ptr [T+88],3
 inc dword ptr [T+100]
selector_return:
 popad
 popfd
 lea esp,[esp+4]
 pop ebp
 ret 8

selector_context:
 pushad
 call {h['context']:#x}
 test eax,eax
 jz selector_context_bad
 call {h['same_context']:#x}
 test eax,eax
 jz selector_context_bad
 call {h['members']:#x}
 test eax,eax
 jz selector_context_bad
 call {h['same_members']:#x}
 test eax,eax
 jz selector_context_bad
 cmp dword ptr [{previous.DATA+52:#x}],1
 jne selector_context_bad
 mov ebp,[0x8bc564]
 cmp ebp,[T+4]
 jne selector_context_bad
 call census
 test eax,eax
 jz selector_context_bad
 mov eax,[ebp+0x743]
 mov eax,[eax+{guest}*8]
 cmp dword ptr [eax+0x27d],0x824c24
 jne selector_context_bad
 cmp dword ptr [eax+0x281],0
 jle selector_context_bad
 mov eax,[eax+0x281]
 cmp eax,[T+36]
 jne selector_context_bad
 mov ecx,[ebp+0x733]
 add ecx,349
 mov edx,6
 call roster
 test eax,eax
 jz selector_context_bad
 mov ecx,[ebp+0x733]
 add ecx,38*349
 mov edx,1
 call roster
 test eax,eax
 jz selector_context_bad
 mov eax,1
 jmp selector_context_return
selector_context_bad:
 xor eax,eax
selector_context_return:
 mov [esp+28],eax
 popad
 ret

save_result:
 push dword ptr [esp+8]
 push dword ptr [esp+8]
 call 0x6a0020
 pushfd
 pushad
 cmp dword ptr [T],3
 jne save_result_return
 cmp dword ptr [T+8],1
 jne save_result_return
 cmp dword ptr [T+88],4
 jne save_result_return
 cmp dword ptr [T+100],1
 jne save_result_return
 mov edx,[0x8bc564]
 cmp edx,[T+4]
 jne save_result_return
 mov [{WRITER:#x}],eax
 inc dword ptr [{WRITER+4:#x}]
save_result_return:
 popad
 popfd
 ret 8
'''


@lru_cache(maxsize=4)
def code(spec,*,context='freeport'):
    machine,symbols=previous.assemble(assembly(spec,context=context),ADDRESS,'handoff')
    if len(machine)>4096:raise ValueError('Finite savedM2 handoff RX page exceeded')
    return machine,symbols


def transform(raw,*,profile,stack_observer=False,context='freeport'):
    out=bytearray(previous.transform(raw,profile=profile,stack_observer=stack_observer,release=True,context=context))
    pe,opt,table=previous.original._headers(out);header=table+12*40
    if len(out)!=RAW_OFFSET or out[header:header+40]!=bytes(40):
        raise ValueError('Exact savedM2 debrief image and unused PE header required')
    data_at=previous.original.DATA_RAW+STATUS-previous.original.DATA
    if out[data_at:data_at+160]!=bytes(160):raise ValueError('Unused terminal M2 state required')
    writer_at=previous.original.DATA_RAW+WRITER-previous.original.DATA
    if out[writer_at:writer_at+8]!=bytes(8):raise ValueError('Unused native writer witness required')
    machine,symbols=code(profile,context=context);_,front,_=previous.code(profile,True,context=context)
    hooks=((0x6a243e,bytes.fromhex('a184c38b00'),'handoff',0xe9),
           (0x4fbf76,bytes.fromhex('8a86da020000'),'tick',0xe9),
           (0x4fcaff,b'\xe9'+struct.pack('<i',front['competitive']-0x4fcaff-5),'competitive',0xe9),
           (0x6a3039,bytes.fromhex('c7461400000000'),'finished',0xe9),
           (SELECTOR_CALL,bytes.fromhex('e8f3c4e7ff'),'selector',0xe8),
           (0x6a2fd7,bytes.fromhex('e844d0ffff'),'save_result',0xe8))
    for at,expected,label,opcode in hooks:
        offset=at-previous.original.BASE
        if out[offset:offset+len(expected)]!=expected:
            raise ValueError('Exact native savedM2 terminal hook required: '+label)
        out[offset:offset+len(expected)]=bytes((opcode,))+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(len(expected)-5)
    out+=machine+bytes(4096-len(machine))
    struct.pack_into('<8sIIIIIIHHI',out,header,b'.fphand',len(machine),ADDRESS-previous.original.BASE,
                     4096,RAW_OFFSET,0,0,0,0,0x60000020)
    struct.pack_into('<H',out,pe+6,13)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',out,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-previous.original.BASE+4096)
    struct.pack_into('<I',out,table+6*40+8,WRITER-previous.original.DATA+8)
    return bytes(out)
