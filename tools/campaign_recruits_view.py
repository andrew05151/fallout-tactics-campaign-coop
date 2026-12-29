"""Private original Recruits canonical-view adapter, without squad mutations.

Retains original widgets/profiles. The original recruit-eligible NPC button opens
the view only in the pinned admitted Bunker. Native reserve deserialization,
campaign edits and Recruits-owned Actor selection writes are skipped. Normal
native speech-exit restoration of the local Player's prior selection remains.
Mutating virtual methods
are blocked, including double-click/empty-slot paths. No assignment transport,
recruitment, dismissal, synchronized opening or ownership persistence is claimed.
Included in the composed development build as an active-roster view; natural
entry and the mutating management workflow remain unqualified.
A separately enabled one-shot test control dispatches the original recruiter
World event after admission; ordinary images initialize that control to zero.
"""
from functools import lru_cache
import struct
from tools import campaign_assignment_cache as cache
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA='1b878e843f2b78703c8fe45dfae88d846592b5903127806c1858b2e73bcb6b83'
ADDRESS,DATA=0xd11000,0xd12000
TICK=0x4fbf76
DISPATCH,OLD_DISPATCH=0x637619,0xd07000
HOOKS=((0x4cff20,bytes.fromhex('75508b8043070000'),'eligible'),
       (0x4d0110,bytes.fromhex('51568bf1668b8604010000'),'request'),
       (0x4d60ab,bytes.fromhex('e870e2ffff'),'base_ctor'),
       (0x4d4d2e,bytes.fromhex('33edf6c740'),'character_button'),
       (0x4d610c,bytes.fromhex('8b3564c58b00'),'construct'),
       (0x4d7030,bytes.fromhex('8b894f010000'),'get_id'),
       (0x4d7070,bytes.fromhex('8b894f010000'),'get_count'),
       (0x4d68f0,bytes.fromhex('8b894f010000'),'get_active_count'),
       (0x4d4132,bytes.fromhex('752b8b8d12010000'),'portraits'),
       (0x4d41dd,bytes.fromhex('e8fe7dfeff'),'selected'),
       (0x4d5f60,bytes.fromhex('8b1564c58b00'),'profile'),
       (0x4d6da0,bytes.fromhex('6aff682eec7c00'),'recruit'),
       (0x4d6980,bytes.fromhex('6aff6814ec7c00'),'dismiss'),
       (0x4d70b0,bytes.fromhex('83ec10535556'),'cleanup'),
       (0x4d4e70,bytes.fromhex('6aff6810eb7c00'),'character'),
       (0x4d4f64,bytes.fromhex('e8e7c31f00'),'disable_recruit'),
       (0x4d5e1c,bytes.fromhex('e82fb51f00'),'disable_dismiss'),
       (0x4d685e,bytes.fromhex('a184c38b00'),'destroy_selection'),
       (0x4d68dd,bytes.fromhex('8b4c24185f5e'),'destroy_done'),
       (0x477670,bytes.fromhex('a164c58b00'),'event'))
CALLS={'base_ctor','selected','disable_recruit','disable_dismiss','bootstrap'}


@lru_cache(maxsize=4)
def code(old_tick, *, survivor_view=False):
    if type(survivor_view) is not bool:
        raise ValueError('Explicit survivor-view control required')
    h=cache.code()[1]
    leader=('CORE_prefab1\0').encode('utf-16-le')
    asm=f'''.intel_syntax noprefix
.section .text,"ax"
.global eligible,request,base_ctor,character_button,construct,get_id,get_count,get_active_count
.global portraits,selected,profile,recruit,dismiss,cleanup,character
.global disable_recruit,disable_dismiss,destroy_selection,destroy_done,tick,prepare_view
.global event,bootstrap
.equ V,{DATA:#x}
.equ C,{cache.DATA:#x}
.equ S,0xa1fd80

# Preserve registers except EAX for this bounded context predicate.
scope:
 push ecx
 push edx
 cmp dword ptr [0xd02000],1
 jne scope_bad
 cmp dword ptr [S],3
 jne scope_bad
 cmp dword ptr [S+164],3
 jne scope_bad
 cmp dword ptr [0xd08000],3
 jne scope_bad
 mov eax,[0x8bc564]
 cmp eax,[S+16]
 jne scope_bad
 cmp eax,[0xd08004]
 jne scope_bad
 mov edx,0x800
 call {h['readable']:#x}
 test eax,eax
 jz scope_bad
 mov eax,[0x8bc564]
 cmp byte ptr [eax+0x7c9],1
 jne scope_bad
 mov eax,1
 jmp scope_return
scope_bad:
 xor eax,eax
scope_return:
 pop edx
 pop ecx
 ret

# EAX=screen; identity remains guarded even if World/context disappears.
owned:
 cmp dword ptr [V],2
 jne not_owned
 cmp eax,[V+8]
 jne not_owned
 mov eax,1
 ret
not_owned:
 xor eax,eax
 ret
live:
 call scope
 test eax,eax
 jz not_owned
 mov eax,[0x8bc564]
 cmp eax,[V+4]
 jne not_owned
 mov eax,1
 ret

eligible:
 pushfd
 pushad
 call scope
 test eax,eax
 jnz eligible_private
 popad
 popfd
 jne 0x4cff72
 mov eax,[eax+0x743]
 jmp 0x4cff28
eligible_private:
 popad
 popfd
 mov eax,[eax+0x743]
 jmp 0x4cff28

request:
 pushfd
 pushad
 call scope
 test eax,eax
 jz request_original
 cmp dword ptr [V],0
 jne request_refused
 call prepare_view
 test eax,eax
 jz request_refused
 mov dword ptr [V],1
 inc dword ptr [V+24]
request_original:
 popad
 popfd
 .byte '''+','.join(str(v)for v in HOOKS[1][1])+f'''
 jmp 0x4d011b
request_refused:
 inc dword ptr [V+36]
 popad
 popfd
 ret 4

# Original Script/World Recruits event. Keep the public method's normal frame,
# validate its native target, then adapt only its SP/MP branch at47767f.
event:
 pushfd
 pushad
 call scope
 test eax,eax
 jz event_original
 mov eax,[0x8bc384]
 add eax,0xfa
 cmp ecx,eax
 jne event_original
 cmp dword ptr [V],0
 jne event_refused
 mov eax,[0x8bc564]
 mov esi,[eax+0x743]
 mov edx,[eax+0x747]
 sub edx,esi
 test edx,edx
 jz event_refused
 cmp edx,8192*8
 ja event_refused
 test edx,7
 jnz event_refused
 mov eax,esi
 call {h['readable']:#x}
 test eax,eax
 jz event_refused
 mov ebx,[esp+44]
 mov eax,ebx
 shr eax,16
 test eax,eax
 jz event_refused
 cmp eax,8192
 jae event_refused
 lea edi,[esi+eax*8]
 lea eax,[edi+8]
 mov edx,[0x8bc564]
 cmp eax,[edx+0x747]
 ja event_refused
 cmp word ptr [edi+6],bx
 jne event_refused
 mov eax,[edi]
 mov edx,0x1100
 call {h['readable']:#x}
 test eax,eax
 jz event_refused
 mov edi,[edi]
 cmp dword ptr [edi],0x80c1d0
 jne event_refused
 cmp [edi+0x146],ebx
 jne event_refused
 cmp byte ptr [edi+0x1054],0
 je event_refused
 call prepare_view
 test eax,eax
 jz event_refused
 mov [V+64],ebx
 mov dword ptr [V],1
 inc dword ptr [V+24]
 inc dword ptr [V+68]
 popad
 popfd
 jmp 0x47767f
event_refused:
 inc dword ptr [V+36]
 popad
 popfd
 ret 8
event_original:
 popad
 popfd
 mov eax,[0x8bc564]
 jmp 0x477675

# Explicit private test control only: initial V+60=1 in an auto-open image.
# All ordinary images/contexts tail-forward with native return identity intact.
bootstrap:
 pushfd
 cmp dword ptr [V+60],1
 jne bootstrap_original
 cmp dword ptr [0xd02000],1
 jne bootstrap_original
 popfd
 call {OLD_DISPATCH:#x}
 pushfd
 pushad
 inc dword ptr [V+76]
 test al,al
 jz bootstrap_return
 call scope
 test eax,eax
 jz bootstrap_return
 mov eax,[0x8bc564]
 cmp dword ptr [eax+0x2eb],5
 jb bootstrap_return
 mov eax,[0x8bc384]
 mov edx,0x160
 call {h['readable']:#x}
 test eax,eax
 jz bootstrap_return
 mov ecx,[0x8bc384]
 cmp dword ptr [ecx],0x801ac8
 jne bootstrap_return
 cmp dword ptr [ecx+0x156],14
 jne bootstrap_return
 cmp dword ptr [ecx+0x122],0
 jne bootstrap_return
 cmp dword ptr [ecx+0x136],0
 jne bootstrap_return
 cmp dword ptr [ecx+0x11a],0
 jne bootstrap_return
 cmp dword ptr [ecx+0x11e],0
 jne bootstrap_return
 mov dword ptr [V+60],0
 inc dword ptr [V+72]
 add ecx,0xfa
 push 81*65536+10
 push dword ptr [0x8bc564]
 call 0x477670
bootstrap_return:
 popad
 popfd
 ret
bootstrap_original:
 popfd
 jmp {OLD_DISPATCH:#x}

# Snapshot through accepted native cache validation; cancel all copies before UI.
# This is once per open, never a per-frame allocation or cache publication.
prepare_view:
 pushad
 mov ecx,[0x8bc564]
 mov [V+4],ecx
 call '''+hex(h['prepare'])+'''
 test eax,eax
 jz prepare_bad
 mov eax,[C+12]
 mov [V+12],eax
 xor ebx,ebx
 mov ebp,-1
copy_actor:
 imul edx,ebx,20
 mov eax,[C+128+edx]
 mov [V+128+ebx*4],eax
 mov esi,[C+132+edx]
 mov [V+160+ebx*4],esi
 mov eax,[C+140+edx]
 mov [V+192+ebx*4],eax
 mov eax,[esi+0x152]
 mov [V+56],eax
 mov edx,'''+str(len(leader))+'''
 call '''+hex(h['readable'])+'''
 test eax,eax
 jz prepare_cancel
 mov esi,[V+56]
 mov edi,offset leader_key
 mov ecx,'''+str(len(leader))+'''
 cld
 repe cmpsb
 jne actor_next
 cmp ebp,-1
 jne prepare_cancel
 mov ebp,ebx
actor_next:
 inc ebx
 cmp ebx,[V+12]
 jb copy_actor
 cmp ebp,-1
 je prepare_cancel
 # Preserve original leader protection: main character is canonical slot0.
 xor edi,edi
leader_swap:
 mov eax,[V+128+edi]
 xchg eax,[V+128+edi+ebp*4]
 mov [V+128+edi],eax
 add edi,32
 cmp edi,96
 jb leader_swap
 call '''+hex(h['cancel'])+'''
 mov dword ptr [esp+28],1
 popad
 ret
prepare_cancel:
 call '''+hex(h['cancel'])+'''
prepare_bad:
 mov dword ptr [esp+28],0
 popad
 ret

base_ctor:
 pushfd
 cmp dword ptr [V],1
 jne base_original
 mov [V+20],ecx
base_original:
 popfd
 jmp 0x4d4320
character_button:
 pushfd
 pushad
 cmp dword ptr [V],1
 jne character_created
 cmp esi,[V+20]
 jne character_created
 mov [V+44],eax
 mov ecx,eax
 push 0
 call 0x6d1350
character_created:
 popad
 popfd
 xor ebp,ebp
 test bh,0x40
 jmp 0x4d4d33

construct:
 pushfd
 cmp dword ptr [V],1
 jne construct_original
 cmp ebp,[V+20]
 jne construct_original
 mov [V+8],ebp
 mov dword ptr [V],2
 inc dword ptr [V+28]
 popfd
 mov esi,[0x8bc564]
 mov byte ptr [esp+0x64],4
 jmp 0x4d6804
construct_original:
 popfd
 mov esi,[0x8bc564]
 jmp 0x4d6112

get_id:
 pushfd
 pushad
 mov eax,ecx
 call owned
 test eax,eax
 jz get_id_original
 mov edi,[esp+40]
 mov dword ptr [edi],0
 call live
 test eax,eax
 jz id_return
 mov eax,[esp+44]
 cmp eax,[V+12]
 jae id_return
 mov eax,[V+128+eax*4]
 mov [edi],eax
id_return:
 mov [esp+28],edi
 popad
 popfd
 ret 8
get_id_original:
 popad
 popfd
 mov ecx,[ecx+0x14f]
 jmp 0x4d7036

get_count:
 pushfd
 pushad
 mov eax,ecx
 call owned
 test eax,eax
 jz count_original
 call live
 test eax,eax
 jz count_return
 mov eax,[V+12]
count_return:
 mov [esp+28],eax
 popad
 popfd
 ret
count_original:
 popad
 popfd
 mov ecx,[ecx+0x14f]
 jmp 0x4d7076
get_active_count:
 pushfd
 pushad
 mov eax,ecx
 call owned
 test eax,eax
 jz active_original
 call live
 test eax,eax
 jz active_return
 mov eax,[V+12]
active_return:
 mov [esp+28],eax
 popad
 popfd
 ret
active_original:
 popad
 popfd
 mov ecx,[ecx+0x14f]
 jmp 0x4d68f6

portraits:
 pushfd
 pushad
 mov eax,[ebp+0x112]
 call owned
 test eax,eax
 jz portraits_original
 mov eax,[V+8]
 cmp [eax+0x12a],ebp
 jne portraits_original
 popad
 popfd
 mov ecx,[ebp+0x112]
 jmp 0x4d413a
portraits_original:
 popad
 popfd
 jne 0x4d415f
 mov ecx,[ebp+0x112]
 jmp 0x4d413a

selected:
 pushfd
 pushad
 mov eax,[ebp+0x112]
 call owned
 test eax,eax
 jz selected_original
 cmp edi,6
 jae selected_original
 xor eax,eax
 cmp edi,[V+12]
 jae selected_set
 mov eax,[V+16]
 cmp eax,[V+128+edi*4]
 sete al
 movzx eax,al
selected_set:
 mov [esp+40],eax
selected_original:
 popad
 popfd
 jmp 0x4bbfe0

profile:
 pushfd
 pushad
 mov eax,esi
 call owned
 test eax,eax
 jz profile_original
 popad
 popfd
 mov eax,[esp+0x20]
 mov [V+16],eax
 mov [esi+0x10e],eax
 pop edi
 pop esi
 jmp 0x4d603f
profile_original:
 popad
 popfd
 mov edx,[0x8bc564]
 jmp 0x4d5f66
'''
    for label,address,original,cleanup in (
        ('recruit',0x4d6da0,HOOKS[11][1],4),
        ('dismiss',0x4d6980,HOOKS[12][1],4),
        ('cleanup',0x4d70b0,HOOKS[13][1],0),
        ('character',0x4d4e70,HOOKS[14][1],4)):
        asm+=f'''
{label}:
 pushfd
 pushad
 mov eax,ecx
 call owned
 test eax,eax
 jz {label}_original
 inc dword ptr [V+40]
 popad
 popfd
 ret {cleanup}
{label}_original:
 popad
 popfd
 .byte '''+','.join(str(v)for v in original)+f'''
 jmp {address+len(original):#x}
'''
    asm+=f'''
disable_recruit:
 pushfd
 pushad
 mov eax,esi
 call owned
 test eax,eax
 jz disable_recruit_original
 mov dword ptr [esp+40],0
disable_recruit_original:
 popad
 popfd
 jmp 0x6d1350
disable_dismiss:
 pushfd
 pushad
 mov eax,esi
 call owned
 test eax,eax
 jz disable_dismiss_original
 mov dword ptr [esp+40],0
disable_dismiss_original:
 popad
 popfd
 jmp 0x6d1350

destroy_selection:
 pushfd
 pushad
 mov eax,edi
 call owned
 test eax,eax
 jz destroy_selection_original
 popad
 popfd
 xor ebx,ebx
 mov dword ptr [esp+0x20],1
 jmp 0x4d688c
destroy_selection_original:
 popad
 popfd
 mov eax,[0x8bc384]
 jmp 0x4d6863
destroy_done:
 pushfd
 cmp edi,[V+8]
 jne destroy_done_original
 mov dword ptr [V],0
 mov dword ptr [V+8],0
 mov dword ptr [V+20],0
 inc dword ptr [V+32]
destroy_done_original:
 popfd
 mov ecx,[esp+0x18]
 pop edi
 pop esi
 jmp 0x4d68e3

tick:
 pushfd
 cmp dword ptr [V],2
 jne tick_original
 cmp esi,[V+4]
 jne tick_original
 popfd
 jmp 0x4fc178
tick_original:
 popfd
 jmp {old_tick:#x}
leader_key:
 .byte '''+','.join(str(v)for v in leader)+'\n'
    if survivor_view:
        # A dead/dismissed original leader need not be in the current squad.
        # Keep cache order when absent; still reject duplicate template keys.
        boundary=' cmp ebp,-1\n je prepare_cancel\n # Preserve original leader protection:'
        if asm.count(boundary) != 1:
            raise ValueError('Exact missing-leader view boundary required')
        asm=asm.replace(boundary, boundary.replace('je prepare_cancel', 'je leader_ready'), 1)
        boundary=" call "+hex(h['cancel'])+"\n mov dword ptr [esp+28],1"
        if asm.count(boundary) != 1:
            raise ValueError('Exact completed-view boundary required')
        asm=asm.replace(boundary, 'leader_ready:\n'+boundary, 1)
    machine,symbols=assemble(asm,ADDRESS,'eligible')
    if len(machine)>4096:raise ValueError('Bounded original Recruits adapter page exceeded')
    return machine,symbols


def transform(raw,*,auto_open=False):
    if type(auto_open)is not bool:raise ValueError('Explicit boolean test control required')
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted unified flow source required')
    old=raw[TICK-pe.BASE:TICK-pe.BASE+6]
    if old[0]!=0xe9 or old[5]!=0x90:raise ValueError('Existing whole native tick router required')
    old_tick=TICK+5+struct.unpack_from('<i',old,1)[0]
    dispatch=raw[DISPATCH-pe.BASE:DISPATCH-pe.BASE+5]
    if dispatch!=b'\xe8'+struct.pack('<i',OLD_DISPATCH-DISPATCH-5):
        raise ValueError('Exact native cache dispatcher chain required')
    machine,symbols=code(old_tick);helper,_=cache.code()
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0];head=table+count*40
    if (head+160>struct.unpack_from('<I',raw,opt+60)[0] or raw[head:head+160]!=bytes(160)
            or len(raw)%4096 or struct.unpack_from('<I',raw,opt+56)[0]>cache.ADDRESS-pe.BASE):
        raise ValueError('Four unused headers and isolated Recruits pages required')
    out=bytearray(raw)
    data=bytearray(4096);struct.pack_into('<I',data,60,int(auto_open))
    for i,(name,address,body,flags)in enumerate(((b'.asgc',cache.ADDRESS,helper,0x60000020),
        (b'.asgd',cache.DATA,bytes(4096),0xc0000040),(b'.recview',ADDRESS,machine,0x60000020),
        (b'.recvdat',DATA,bytes(data),0xc0000040))):
        start=len(out);out+=body+bytes(4096-len(body))
        struct.pack_into('<8sIIIIIIHHI',out,head+i*40,name,len(body),address-pe.BASE,
                         4096,start,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,count+4)
    for field in (4,8):struct.pack_into('<I',out,opt+field,struct.unpack_from('<I',raw,opt+field)[0]+8192)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    for at,original,label in HOOKS+((TICK,old,'tick'),(DISPATCH,dispatch,'bootstrap')):
        if raw[at-pe.BASE:at-pe.BASE+len(original)]!=original:
            raise ValueError('Exact whole Recruits instruction span required: '+label)
        opcode=0xe8 if label in CALLS else 0xe9
        out[at-pe.BASE:at-pe.BASE+len(original)]=bytes((opcode,))+struct.pack('<i',symbols[label]-at-5)+bytes((0x90,))*(len(original)-5)
    return bytes(out)
