"""PRIVATE four-soldier original Recruits cleanup/release/Save candidate.

Explicit paired held-input/pre-close qualification remains procedural. The real
Done -> GameMode -> window cleanup/destructor owns closure; this module neither
closes the peer window nor publishes new network state. The original cleanup
runs Host then Guest, with its ordered deferred destruction unchanged. Existing
GUI frames own managed-window deferred deletion; an enqueued window remains
locked until its actual destructor. SharedSpeech alone owns release.
P.latched is NEVER cleared. Normal Host Save
chains are eligible only after verified cleanup, real destruction, shared
release and native deferred-queue drain. No publication authority is granted.
"""
from functools import lru_cache
import math
import struct

from tools import campaign_recruits_hire_probe as hire
from tools import campaign_recruits_natural as natural
from tools import campaign_bunker_manual_save as native_save
from tools.campaign_freeport_debrief_patch import assemble
from tools.campaign_runtime_freeport import fx_wrapper

pe, view, reserves = hire.pe, hire.view, hire.reserves
SOURCE_SHA = '51c6f6c861c6cfc1457c353dfd52e9fba8bed7608beda6bd4b6ed7b2be6ef37b'
ADDRESS, DATA, STATE_BYTES = 0x15f2000, 0xd13000, 4096
CLEANUP, RESOLVER, DESTROY = 0x4d70b0, 0x4d70c3, 0x4d68dd
CHAR_FIELDS = tuple(x for x in hire.action.FIELDS if x not in (0x9a,0x9e,0xa2))
FIELDS = ('state','armed','world','game','screen','anchor_id','anchor_actor',
          'target_id','target_actor','tick','actor_count','pool_count','passes',
          'active_owner','depth','cleanup_calls','destructors','ready_checks',
          'save_forwards','mode_blocks','save_blocks','stage','failure',
          'character_hash','cache_hash','pool_hash','queue_before','queue_after',
          'queue_head','queue_hash','released','capture_mode')
STAGES = {1:'close context',2:'rosters/cache',3:'ordered pool/anchor/queue',
          4:'original Host cleanup',5:'original Guest cleanup',6:'cleanup postconditions',
          7:'real destructor',8:'released Bunker qualification',9:'original mode return',
          10:'managed GUI deletion receipt',11:'awaiting original GUI destructor'}
GUI_FIELDS = dict(zip(('phase','mode_returns','state_at_return','mode_at_return',
    'window_at_return','speech_at_return','view_at_return','view_screen_at_return',
    'natural_at_return','depth_at_return','manager','head_before','count_before',
    'head_after','count_after','node_index','node','matches','flags_before','flags_after',
    'owner_before','stage','destructor_path','scalar_return','deletion_return',
    'destruction_flag','pending_receipt'),range(512,620,4)))
GUI_PHASES = {1:'owner captured',2:'mode returned',3:'awaiting original GUI delete',
              4:'real destructor tail',5:'synchronous destruction accepted'}
GUI_STAGES = {101:'screen readable',102:'screen not already queued',103:'manager readable',
    104:'manager vtable',105:'manager self identity',106:'queue count bound',107:'head readable',
    108:'premature sentinel',109:'node readable',110:'previous link',111:'screen multiplicity',
    112:'final sentinel',113:'sentinel previous link',114:'screen queued flag',
    115:'same queue and increased count',116:'same owning manager',117:'Recruits vtable'}
MODE_REFUSAL_FIELDS = dict(zip(('caller','argument','ecx','outer_word'),range(620,636,4)))
# Non-owning refusal telemetry uses the previously unused final 68 bytes
# before the first census row. No queue/Entity/registry writes are introduced.
QUEUE_FIELDS = dict(zip(('stage','node_index','node','entity','full_id','registry_slot',
    'registry_generation','expected_generation','matched_pool','prefix_cursor',
    'expected_id','retired_flag','registry_entity','capture_mode','count',
    'prefix_count','head'),range(188,256,4)))
QUEUE_STAGES = {1:'count bound',2:'head readable',3:'premature sentinel',4:'node readable',
    5:'previous link',6:'Entity readable',7:'Entity retired',8:'duplicate Entity',
    9:'nonzero registry slot',10:'registry slot limit',11:'registry end bound',
    12:'registry slot readable',13:'registry Entity pointer',14:'registry generation',
    15:'original prefix identity',16:'final sentinel',17:'sentinel previous link',
    18:'complete ordered pool subsequence',19:'queue accepted'}
NATIVE_SHA = 'b9c683d11686ede29f8c97931d21d7d9578e97904cfbd55f9ab338b4edcec493'
# The unchanged chooser wrapper qualifies before setting its busy receipt.
# Its physical CALL returns here; repeating eligibility while busy would refuse.
WRITER_RECEIPT_RETURN = 0x155037b


def parents():
    c = view.cache.code()[1]
    machine,p = reserves.code(0xd113f9,0x15e5498,0x15c107e,0x15c1098,c['readable'])
    return machine,p,c,hire.code()[1]


@lru_cache(maxsize=2)
def code(armed=False):
    if type(armed) is not bool:raise ValueError('Explicit private arming boolean required')
    _,p,c,h = parents()
    source = f'''.intel_syntax noprefix
.section .text,"ax"
.global mode,cleanup,resolver,destroy,eligibility,callback,writer,ready
.equ L,{DATA:#x}
.equ H,{hire.DATA:#x}
.equ P,{reserves.DATA:#x}
.equ G,{hire.growth.DATA:#x}
.equ A,{hire.action.DATA:#x}
.equ Q,{hire.protocol.DATA:#x}
.equ V,{view.DATA:#x}
.equ M,{natural.DATA:#x}
.equ D,{reserves.STORY:#x}
.equ S,0xa1fd80

mode:
 pushfd
 cmp dword ptr [P+4],0
 je mode_original
 pushad
 cmp dword ptr [esp+36],0x471abe
 je toggle_open
 cmp dword ptr [esp+36],0x471ab5
 je toggle_close
 cmp dword ptr [esp+36],0x4b4c6c
 je menu_open
 cmp dword ptr [esp+36],0x48246d
 je menu_resume
 cmp dword ptr [esp+36],0x4d70a1
 jne mode_no
 cmp dword ptr [esp+40],0
 jne mode_no
 mov eax,[esp+24]
 cmp eax,[0x8bc384]
 jne mode_no
 call capture
 test eax,eax
 jz mode_no
 mov dword ptr [L+56],1
 popad
 popfd
 push dword ptr [esp+4]
 call mode_forward
 pushfd
 pushad
 call mode_return
 test eax,eax
 jz poison
 popad
 popfd
 ret 4
toggle_open:
 cmp dword ptr [esp+40],2
 jne mode_no
 xor edx,edx
 jmp toggle_scope
toggle_close:
 cmp dword ptr [esp+40],0
 jne mode_no
 mov edx,2
toggle_scope:
 # Generic Game.ToggleMode is used elsewhere. Only the real Bunker MNU or
 # menu key dispatcher may reach this private mode0<->2 exception.
 mov eax,[esp+44]
 cmp eax,0x47fb31
 je toggle_outer_ok
 cmp eax,0x475237
 jne mode_no
toggle_outer_ok:
 cmp dword ptr [esp+48],2
 jne mode_no
 mov eax,[esp+24]
 cmp eax,[L+12]
 jne mode_no
 cmp eax,[0x8bc384]
 jne mode_no
 test eax,eax
 jz mode_no
 cmp [eax+0x156],edx
 jne mode_no
 test edx,edx
 jnz menu_resume
 jmp menu_open
menu_open:
 cmp dword ptr [esp+40],2
 jne mode_no
 mov eax,[esp+24]
 cmp eax,[L+12]
 jne mode_no
 call save_allowed
 test eax,eax
 jz mode_no
 mov dword ptr [L+184],1
 jmp menu_forward
menu_resume:
 cmp dword ptr [esp+40],0
 jne mode_no
 cmp dword ptr [L+184],1
 jne mode_no
 mov eax,[esp+24]
 cmp eax,[L+12]
 jne mode_no
 call ready
 test eax,eax
 jz mode_no
 mov dword ptr [L+184],0
menu_forward:
 popad
 popfd
 push dword ptr [esp+4]
 call mode_forward
 ret 4
mode_no:
 inc dword ptr [L+76]
 mov eax,[esp+36]
 mov [L+620],eax
 mov eax,[esp+40]
 mov [L+624],eax
 mov eax,[esp+24]
 mov [L+628],eax
 mov eax,[esp+44]
 mov [L+632],eax
 popad
mode_original:
 popfd
 jmp {p['mode']:#x}
mode_forward:
 pushfd
 jmp {p['mode_prior']:#x}

cleanup:
 pushfd
 pushad
 cmp dword ptr [P+4],0
 je cleanup_old
 cmp dword ptr [L],1
 jne poison
 cmp dword ptr [L+56],1
 jne poison
 cmp ecx,[L+16]
 jne poison
 cmp dword ptr [esp+36],0x6c627c
 jne poison
 cmp dword ptr [esp+44],0x471b91
 jne poison
 cmp dword ptr [esp+48],0x10
 jne poison
 call execute
 test eax,eax
 jz poison
 popad
 popfd
 ret
cleanup_old:
 popad
 popfd
 jmp 0xd115e0

resolver:
 pushfd
 cmp dword ptr [L],2
 jne resolver_old
 cmp dword ptr [L+56],1
 jne resolver_old
 cmp dword ptr [esp+4],0x4d70c8
 jne resolver_old
 mov eax,[L+8]
 mov eax,[eax+0x733]
 imul edx,[L+52],349
 add eax,edx
 popfd
 ret
resolver_old:
 popfd
 jmp 0x65af20

destroy:
 pushfd
 pushad
 cmp edi,[L+16]
 jne destroy_old
 mov dword ptr [L+84],7
 mov eax,[esp+72]
 mov [L+604],eax
 mov eax,[esp+80]
 mov [L+608],eax
 mov eax,[esp+84]
 mov [L+612],eax
 cmp dword ptr [L],3
 je destroy_during_mode
 cmp dword ptr [L],6
 jne poison
 cmp dword ptr [L+56],0
 jne poison
 cmp dword ptr [L+616],1
 jne poison
 # At the existing tail: native frame is36B; our flags/GP save adds36B.
 # The unchanged scalar frame adds savedESI before the GUI drain return.
 cmp dword ptr [L+604],0x4d9288
 jne poison
 cmp dword ptr [L+608],0x725b82
 jne poison
 cmp dword ptr [L+612],1
 jne poison
 mov dword ptr [L+600],2
 jmp destroy_qualified
destroy_during_mode:
 cmp dword ptr [L+56],1
 jne poison
 mov dword ptr [L+600],1
destroy_qualified:
 cmp dword ptr [L+48],2
 jne poison
 mov dword ptr [L+512],4
 mov dword ptr [L],4
 inc dword ptr [L+64]
destroy_old:
 popad
 popfd
 # Retain assignment UI -> natural finish_window -> V cleanup -> native tail.
 jmp 0x15e5502

eligibility:
 pushfd
 cmp dword ptr [P+4],0
 je eligibility_old
 popfd
 call save_allowed
 test eax,eax
 jz eligibility_block
 inc dword ptr [L+72]
 ret
eligibility_block:
 inc dword ptr [L+80]
 xor eax,eax
 ret
eligibility_old:
 popfd
 jmp {p['save']:#x}
callback:
 pushfd
 cmp dword ptr [P+4],0
 je callback_old
 pushad
 cmp dword ptr [L+184],1
 jne callback_no
 mov eax,[L+12]
 cmp dword ptr [eax+0x156],2
 jne callback_no
 call save_allowed
 test eax,eax
 jz callback_no
 inc dword ptr [L+72]
 popad
 popfd
 pushfd
 jmp {p['callback_prior']:#x}
callback_no:
 inc dword ptr [L+80]
 popad
callback_old:
 popfd
 jmp {p['callback']:#x}
writer:
 pushfd
 cmp dword ptr [P+4],0
 je writer_old
 pushad
 mov edx,[esp+36]
 mov esi,[esp+24]
 mov ebx,[esp+40]
 call writer_allowed
 test eax,eax
 jz writer_no
 inc dword ptr [L+72]
 popad
 popfd
 pushfd
 jmp {p['writer_prior']:#x}
writer_no:
 inc dword ptr [L+80]
 popad
writer_old:
 popfd
 jmp {p['writer']:#x}
normal_eligibility:
 pushfd
 jmp {p['save_prior']:#x}

capture_body:
 cmp dword ptr [control],1
 jne no
 cmp dword ptr [L],0
 jne no
 mov dword ptr [L+4],1
 mov dword ptr [L+84],1
 mov eax,[0x8bc564]
 mov [L+8],eax
 mov eax,[0x8bc384]
 mov [L+12],eax
 mov eax,[V+8]
 mov [L+16],eax
 mov eax,[H+16]
 mov [L+28],eax
 mov eax,[H+20]
 mov [L+32],eax
 mov eax,[0x8bc4b4]
 mov [L+20],eax
 mov eax,[L+8]
 mov eax,[eax+0x2eb]
 mov [L+36],eax
 call held
 test eax,eax
 jz no
 cmp dword ptr [V+12],4
 jne no
 cmp dword ptr [M],3
 jne no
 mov eax,[L+16]
 cmp eax,[M+32]
 jne no
 mov eax,[L+12]
 cmp dword ptr [eax+0x156],8
 jne no
 mov eax,[eax+0x122]
 cmp eax,[L+16]
 jne no
 mov dword ptr [L+124],1
 mov dword ptr [L+84],2
 call census
 test eax,eax
 jz no
 mov dword ptr [L+40],4
 mov dword ptr [L+84],3
 mov eax,[H+172]
 mov [L+100],eax
 call {h['final_pool']:#x}
 mov edx,[H+172]
 mov ecx,[L+100]
 mov [H+172],ecx
 test eax,eax
 jz no
 cmp edx,ecx
 jne no
 mov eax,[L+16]
 mov esi,[eax+0x102]
 mov edx,[eax+0x106]
 sub edx,esi
 jbe no
 cmp edx,128*4
 ja no
 test edx,3
 jnz no
 shr edx,2
 mov [L+44],edx
 xor edi,edi
capture_pool:
 mov ebp,[esi+edi*4]
 mov eax,ebp
 mov edx,0x1100
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[ebp+0x146]
 mov [L+1024+edi*8],eax
 mov [L+1028+edi*8],ebp
 call entity
 cmp eax,ebp
 jne no
 cmp byte ptr [ebp+0x141],0
 jne no
 mov ecx,4
 lea ebx,[L+256]
pool_not_party:
 mov eax,[ebp+0x146]
 cmp [ebx],eax
 je no
 add ebx,64
 loop pool_not_party
 inc edi
 cmp edi,[L+44]
 jb capture_pool
 mov eax,[L+20]
 call entity
 test eax,eax
 jz no
 cmp dword ptr [eax],0x80c1d0
 jne no
 mov edx,[D+16]
 cmp [eax+0x146],edx
 jne no
 mov [L+24],eax
 mov eax,[L+28]
 call entity
 cmp eax,[L+32]
 jne no
 cmp dword ptr [eax+0x61],0
 jne no
 cmp dword ptr [eax+0x65],0
 jne no
 cmp dword ptr [eax+0x69],0
 jne no
 cmp dword ptr [eax+0x6d],0
 jne no
 cmp word ptr [eax+0x195],0
 jne no
 mov eax,[L+8]
 mov eax,[eax+0x75d]
 mov [L+104],eax
 call queue
 test eax,eax
 jz no
 call gui_capture
 test eax,eax
 jz no
 mov dword ptr [L+124],0
 mov dword ptr [L],1
 mov eax,1
 ret

# Managed WinClose queues the screen and returns before its real destructor.
# Bind that owner before teardown; the original GUI frame alone drains it.
gui_capture:
 mov dword ptr [L+84],10
 mov dword ptr [L+596],101
 mov eax,[L+16]
 mov edx,0x160
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov esi,[L+16]
 mov dword ptr [L+596],117
 cmp dword ptr [esi],0x808bc0
 jne no
 movzx eax,byte ptr [esi+0xf7]
 mov [L+584],eax
 mov dword ptr [L+596],102
 test eax,8
 jnz no
 mov eax,[esi+0xb7]
 mov [L+552],eax
 mov [L+592],eax
 test eax,eax
 jz gui_capture_done
 call gui_scan
 test eax,eax
 jz no
 mov dword ptr [L+596],111
 cmp dword ptr [L+580],0
 jne no
 mov eax,[L+564]
 mov [L+556],eax
 mov eax,[L+568]
 mov [L+560],eax
gui_capture_done:
 mov dword ptr [L+512],1
 mov eax,1
 ret

mode_return_body:
 mov dword ptr [L+84],9
 mov dword ptr [L+512],2
 inc dword ptr [L+516]
 mov eax,[L]
 mov [L+520],eax
 mov eax,[L+56]
 mov [L+548],eax
 mov eax,[V]
 mov [L+536],eax
 mov eax,[V+8]
 mov [L+540],eax
 mov eax,[M]
 mov [L+544],eax
 mov eax,[L+12]
 mov ecx,[eax+0x156]
 mov [L+524],ecx
 mov ecx,[eax+0x122]
 mov [L+528],ecx
 mov ecx,[eax+0x136]
 mov [L+532],ecx
 call held
 test eax,eax
 jz no
 cmp dword ptr [L+548],1
 jne no
 cmp dword ptr [L+524],0
 jne no
 cmp dword ptr [L+528],0
 jne no
 cmp dword ptr [L+532],0
 jne no
 cmp dword ptr [L],4
 je mode_return_destroyed
 cmp dword ptr [L],3
 jne no
 cmp dword ptr [L+64],0
 jne no
 cmp dword ptr [V],2
 jne no
 mov eax,[L+16]
 cmp eax,[V+8]
 jne no
 cmp dword ptr [M],3
 jne no
 cmp eax,[M+32]
 jne no
 mov dword ptr [L+84],10
 mov dword ptr [L+596],101
 mov edx,0x160
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov esi,[L+16]
 mov dword ptr [L+596],117
 cmp dword ptr [esi],0x808bc0
 jne no
 mov eax,[esi+0xb7]
 mov dword ptr [L+596],116
 cmp eax,[L+552]
 jne no
 test eax,eax
 jz no
 movzx eax,byte ptr [esi+0xf7]
 mov [L+588],eax
 mov dword ptr [L+596],114
 test eax,8
 jz no
 call gui_scan
 test eax,eax
 jz no
 mov dword ptr [L+596],111
 cmp dword ptr [L+580],1
 jne no
 mov dword ptr [L+596],115
 mov eax,[L+564]
 cmp eax,[L+556]
 jne no
 mov eax,[L+568]
 cmp eax,[L+560]
 jbe no
 mov dword ptr [L+616],1
 mov dword ptr [L+512],3
 mov dword ptr [L+84],11
 mov dword ptr [L],6
 jmp mode_return_good
mode_return_destroyed:
 # The base destructor and scalar delete may already have freed the screen.
 # Inspect only retained receipts and live Game/V/M; NEVER follow screen here.
 cmp dword ptr [L+64],1
 jne no
 cmp dword ptr [V],0
 jne no
 cmp dword ptr [M],4
 jne no
 mov dword ptr [L+512],5
mode_return_good:
 mov dword ptr [L+56],0
 mov eax,1
 ret

# Bounded native GUIManager list (next,prev,Window*). This observes pointer
# identities only; the adapter never enqueues, drains, edits flags or deletes.
gui_scan:
 mov dword ptr [L+596],103
 mov esi,[L+552]
 mov eax,esi
 mov edx,0x18b
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov dword ptr [L+596],104
 cmp dword ptr [esi],0x832878
 jne no
 mov dword ptr [L+596],105
 cmp [esi+0xb7],esi
 jne no
 mov edi,[esi+0x183]
 mov [L+564],edi
 mov eax,[esi+0x187]
 mov [L+568],eax
 mov dword ptr [L+596],106
 cmp eax,128
 ja no
 mov eax,edi
 mov edx,12
 mov dword ptr [L+596],107
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov ebx,edi
 mov ebp,[edi]
 mov dword ptr [L+572],0
 mov dword ptr [L+580],0
gui_scan_node:
 mov [L+576],ebp
 mov eax,[L+572]
 cmp eax,[L+568]
 jae gui_scan_end
 mov dword ptr [L+596],108
 cmp ebp,edi
 je no
 mov eax,ebp
 mov edx,12
 mov dword ptr [L+596],109
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov dword ptr [L+596],110
 cmp [ebp+4],ebx
 jne no
 mov eax,[L+16]
 cmp [ebp+8],eax
 jne gui_scan_next
 inc dword ptr [L+580]
gui_scan_next:
 mov ebx,ebp
 mov ebp,[ebp]
 inc dword ptr [L+572]
 jmp gui_scan_node
gui_scan_end:
 mov dword ptr [L+596],112
 cmp ebp,edi
 jne no
 mov dword ptr [L+596],113
 cmp [edi+4],ebx
 jne no
 mov eax,1
 ret

execute_body:
 call held
 test eax,eax
 jz no
 inc dword ptr [L+60]
 mov dword ptr [L],2
 mov dword ptr [L+84],4
 mov dword ptr [L+52],1
 mov ecx,[L+16]
 call native_cleanup
 inc dword ptr [L+48]
 mov dword ptr [L+84],5
 mov dword ptr [L+52],38
 mov ecx,[L+16]
 call native_cleanup
 inc dword ptr [L+48]
 mov dword ptr [L+52],0
 mov dword ptr [L+84],6
 mov eax,[L+16]
 mov edx,[eax+0x102]
 cmp [eax+0x106],edx
 jne no
 call census
 test eax,eax
 jz no
 call placed
 test eax,eax
 jz no
 call queue
 test eax,eax
 jz no
 mov dword ptr [L],3
 mov eax,1
 ret

base:
 cmp dword ptr [0xd02000],1
 jne no
 cmp dword ptr [S],3
 jne no
 cmp dword ptr [S+164],3
 jne no
 cmp dword ptr [0xd08000],3
 jne no
 mov eax,[L+8]
 cmp eax,[0x8bc564]
 jne no
 cmp eax,[S+16]
 jne no
 cmp eax,[0xd08004]
 jne no
 mov edx,0x800
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[L+8]
 cmp byte ptr [eax+0x7c9],1
 jne no
 mov eax,[L+12]
 cmp eax,[0x8bc384]
 jne no
 mov edx,0x160
 call {c['readable']:#x}
 test eax,eax
 jz no
 cmp dword ptr [P+4],1
 jne no
 cmp dword ptr [P+8],4
 jne no
 cmp dword ptr [P+20],1
 jne no
 cmp dword ptr [H],3
 jne no
 cmp dword ptr [H+104],1
 jne no
 cmp dword ptr [H+96],0
 jne no
 cmp dword ptr [G],3
 jne no
 cmp dword ptr [Q],4
 jne no
 cmp dword ptr [A],3
 jne no
 mov eax,1
 ret
held:
 call base
 test eax,eax
 jz no
 mov eax,[L+8]
 mov eax,[eax+0x2eb]
 cmp eax,[L+36]
 jne no
 cmp dword ptr [D],2
 jne no
 mov eax,[L+8]
 cmp eax,[D+4]
 jne no
 mov eax,[L+12]
 cmp eax,[D+8]
 jne no
 cmp dword ptr [D+88],1
 jne no
 cmp dword ptr [D+184],1
 jne no
 mov eax,[D+176]
 sub eax,19
 cmp eax,4
 ja no
 mov eax,[D+196]
 sub eax,19
 cmp eax,4
 ja no
 mov eax,1
 ret

# FullID EAX -> current live Entity pointer, preserving caller's loop state.
entity:
 push ebx
 push ecx
 push edx
 push esi
 mov ecx,eax
 shr eax,16
 test eax,eax
 jz entity_bad
 mov edx,[L+8]
 mov esi,[edx+0x743]
 mov ebx,[edx+0x747]
 sub ebx,esi
 jbe entity_bad
 cmp ebx,8192*8
 ja entity_bad
 test ebx,7
 jnz entity_bad
 shr ebx,3
 cmp eax,ebx
 jae entity_bad
 lea esi,[esi+eax*8]
 mov eax,esi
 mov edx,8
 call {c['readable']:#x}
 test eax,eax
 jz entity_bad
 cmp word ptr [esi+6],cx
 jne entity_bad
 mov ebx,[esi]
 mov eax,ebx
 mov edx,0x14a
 call {c['readable']:#x}
 test eax,eax
 jz entity_bad
 cmp [ebx+0x146],ecx
 jne entity_bad
 mov eax,ebx
 jmp entity_end
entity_bad:
 xor eax,eax
entity_end:
 pop esi
 pop edx
 pop ecx
 pop ebx
 ret

# Four actual controller-linked Actors, caches and character tables. Rows at
# L+256 are non-owning observations, never passed to a native destructor.
census:
 mov eax,[L+8]
 mov esi,[eax+0x733]
 mov edx,[eax+0x737]
 sub edx,esi
 cmp edx,39*349
 jne no
 mov eax,esi
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov dword ptr [L+128],0
 mov dword ptr [L+132],2166136261
 mov dword ptr [L+136],2166136261
 mov dword ptr [L+140],1
 mov dword ptr [L+176],0
player_loop:
 mov eax,[L+140]
 imul esi,eax,349
 mov eax,[L+8]
 add esi,[eax+0x733]
 mov [L+144],esi
 cmp dword ptr [esi],0x80942c
 jne no
 cmp dword ptr [esi+0x159],2
 jne no
 mov eax,[L+140]
 cmp [esi+0x3b],eax
 jne no
 mov ecx,[esi+0x4f]
 cmp ecx,4
 ja no
 mov [L+148],ecx
 imul edx,ecx,123
 mov eax,[esi+0x14d]
 mov ebx,[esi+0x151]
 sub ebx,eax
 cmp ebx,edx
 jne no
 mov edx,[esi+0x155]
 sub edx,eax
 cmp edx,128*123
 ja no
 cmp edx,ebx
 jb no
 test edx,edx
 jz cache_empty
 call {c['readable']:#x}
 test eax,eax
 jz no
cache_empty:
 mov edi,[esi+0x4b]
 mov eax,edi
 mov edx,12
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov [L+152],edi
 mov [L+156],edi
 mov ebp,[edi]
 xor edi,edi
roster_loop:
 cmp edi,[L+148]
 jae roster_end
 cmp ebp,[L+152]
 je no
 mov eax,ebp
 mov edx,12
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[L+156]
 cmp [ebp+4],eax
 jne no
 mov eax,[ebp+8]
 call entity
 test eax,eax
 jz no
 mov esi,eax
 mov edx,0x1100
 call {c['readable']:#x}
 test eax,eax
 jz no
 cmp dword ptr [esi],0x80c1d0
 jne no
 cmp byte ptr [esi+0x141],0
 jne no
 cmp [esi+0xff9],edi
 jne no
 mov eax,[L+140]
 cmp [esi+0x163],eax
 jne no
 mov eax,[esi+0x146]
 xor ecx,ecx
party_unique:
 cmp ecx,[L+128]
 jae party_unique_done
 mov edx,ecx
 shl edx,6
 cmp eax,[L+256+edx]
 je no
 inc ecx
 jmp party_unique
party_unique_done:
 cmp eax,[L+28]
 jne party_target_done
 cmp esi,[L+32]
 jne no
 inc dword ptr [L+176]
party_target_done:
 mov eax,[L+128]
 cmp eax,4
 jae no
 shl eax,6
 lea ebx,[L+256+eax]
 cmp dword ptr [L+124],1
 jne row_known
 mov eax,[esi+0x146]
 mov [ebx],eax
 mov [ebx+4],esi
 mov eax,[L+140]
 mov [ebx+8],eax
 mov [ebx+12],edi
 mov eax,[esi+0x9a]
 mov [ebx+16],eax
 mov eax,[esi+0x9e]
 mov [ebx+20],eax
 mov eax,[esi+0xa2]
 mov [ebx+24],eax
 mov eax,[esi+0x61]
 mov [ebx+28],eax
 mov eax,[esi+0x65]
 mov [ebx+32],eax
 mov eax,[esi+0x69]
 mov [ebx+36],eax
 mov eax,[esi+0x6d]
 mov [ebx+40],eax
 jmp row_ok
row_known:
 mov eax,[esi+0x146]
 cmp eax,[ebx]
 jne no
 cmp esi,[ebx+4]
 jne no
 mov eax,[L+140]
 cmp eax,[ebx+8]
 jne no
 cmp edi,[ebx+12]
 jne no
 cmp dword ptr [L],4
 jae row_ok
 mov eax,[L+28]
 cmp [esi+0x146],eax
 je row_ok
 mov eax,[esi+0x9a]
 cmp eax,[ebx+16]
 jne no
 mov eax,[esi+0x9e]
 cmp eax,[ebx+20]
 jne no
 mov eax,[esi+0xa2]
 cmp eax,[ebx+24]
 jne no
 mov eax,[esi+0x61]
 cmp eax,[ebx+28]
 jne no
 mov eax,[esi+0x65]
 cmp eax,[ebx+32]
 jne no
 mov eax,[esi+0x69]
 cmp eax,[ebx+36]
 jne no
 mov eax,[esi+0x6d]
 cmp eax,[ebx+40]
 jne no
row_ok:
 mov ebx,[L+132]
 call character
 mov [L+132],ebx
 mov eax,[L+144]
 imul edx,edi,123
 add edx,[eax+0x14d]
 mov eax,edx
 call {c['record_valid']:#x}
 test eax,eax
 jz no
 mov ebx,[L+136]
 mov ecx,123
cache_bytes:
 movzx eax,byte ptr [edx]
 call hash_word
 inc edx
 loop cache_bytes
 mov [L+136],ebx
 inc dword ptr [L+128]
 mov [L+156],ebp
 mov ebp,[ebp]
 inc edi
 jmp roster_loop
roster_end:
 cmp ebp,[L+152]
 jne no
 mov eax,[L+156]
 cmp [ebp+4],eax
 jne no
 cmp dword ptr [L+140],1
 jne census_done
 mov dword ptr [L+140],38
 jmp player_loop
census_done:
 cmp dword ptr [L+128],4
 jne no
 cmp dword ptr [L+176],1
 jne no
 cmp dword ptr [L+124],1
 jne census_compare
 mov eax,[L+132]
 mov [L+92],eax
 mov eax,[L+136]
 mov [L+96],eax
 mov eax,1
 ret
census_compare:
 mov eax,[L+132]
 cmp eax,[L+92]
 jne no
 cmp dword ptr [L],4
 jae census_good
 mov eax,[L+136]
 cmp eax,[L+96]
 jne no
census_good:
 mov eax,1
 ret

character:
 pushad
 xor ecx,ecx
character_word:
 mov edx,[offsets+ecx*4]
 mov eax,[esi+edx]
 call hash_word
 inc ecx
 cmp ecx,{len(CHAR_FIELDS)}
 jb character_word
 lea edx,[esi+0x2a2]
 mov ecx,4*0x339
character_byte:
 movzx eax,byte ptr [edx]
 call hash_word
 inc edx
 loop character_byte
 mov [esp+16],ebx
 popad
 ret
hash_word:
 xor ebx,eax
 imul ebx,ebx,16777619
 ret

placed:
 mov eax,[L+28]
 call entity
 cmp eax,[L+32]
 jne no
 mov esi,eax
 mov ecx,4
 lea edx,[esi+0x61]
placed_bound:
 cmp dword ptr [edx],0
 jle no
 cmp dword ptr [edx],16384
 ja no
 add edx,4
 loop placed_bound
 mov eax,[esi+0x61]
 cmp eax,[esi+0x69]
 jae no
 mov eax,[esi+0x65]
 cmp eax,[esi+0x6d]
 jae no
 lea edx,[esi+0x9a]
 mov ecx,3
placed_finite:
 mov eax,[edx]
 and eax,0x7fffffff
 cmp eax,0x46800000
 ja no
 add edx,4
 loop placed_finite
 mov eax,1
 ret

# Original linked deferred queue: retain every pre-existing ID in order;
# native nested Entities may be appended. No manual drain or generation edit.
queue:
 mov dword ptr [L+188],1
 mov dword ptr [L+192],0
 mov dword ptr [L+196],0
 mov dword ptr [L+200],0
 mov dword ptr [L+204],0
 mov dword ptr [L+208],0
 mov dword ptr [L+212],0
 mov dword ptr [L+216],0
 mov dword ptr [L+220],0
 mov dword ptr [L+224],0
 mov dword ptr [L+228],0
 mov dword ptr [L+232],0
 mov dword ptr [L+236],0
 mov eax,[L+124]
 mov [L+240],eax
 mov eax,[L+104]
 mov [L+248],eax
 mov eax,[L+8]
 mov esi,[eax+0x759]
 mov ecx,[eax+0x75d]
 mov [L+244],ecx
 mov [L+252],esi
 cmp ecx,512
 ja no
 mov [L+108],ecx
 mov [L+112],esi
 mov dword ptr [L+160],0
 mov dword ptr [L+164],0
 mov dword ptr [L+168],2166136261
 mov eax,esi
 mov edx,12
 mov dword ptr [L+188],2
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov [L+172],esi
 mov ebp,[esi]
queue_node:
 mov edi,[L+160]
 mov [L+192],edi
 mov [L+196],ebp
 cmp edi,[L+108]
 jae queue_end
 mov dword ptr [L+200],0
 mov dword ptr [L+204],0
 mov dword ptr [L+208],0
 mov dword ptr [L+212],0
 mov dword ptr [L+216],0
 mov dword ptr [L+228],0
 mov dword ptr [L+232],0
 mov dword ptr [L+236],0
 mov dword ptr [L+188],3
 cmp ebp,[L+112]
 je no
 mov eax,ebp
 mov edx,12
 mov dword ptr [L+188],4
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[L+172]
 mov dword ptr [L+188],5
 cmp [ebp+4],eax
 jne no
 mov esi,[ebp+8]
 mov [L+200],esi
 mov eax,esi
 mov edx,0x14a
 mov dword ptr [L+188],6
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[esi+0x146]
 mov [L+204],eax
 inc eax
 and eax,0xffff
 mov [L+216],eax
 movzx eax,byte ptr [esi+0x141]
 mov [L+232],eax
 mov dword ptr [L+188],7
 cmp byte ptr [esi+0x141],1
 jne no
 mov edx,[L+112]
 mov edx,[edx]
 xor ecx,ecx
 mov dword ptr [L+188],8
queue_unique:
 cmp ecx,edi
 jae queue_unique_done
 cmp [edx+8],esi
 je no
 mov edx,[edx]
 inc ecx
 jmp queue_unique
queue_unique_done:
 mov eax,[esi+0x146]
 mov ebx,eax
 shr eax,16
 mov dword ptr [L+188],9
 test eax,eax
 jz no
 mov dword ptr [L+188],10
 cmp eax,8192
 jae no
 mov edx,[L+8]
 mov edx,[edx+0x743]
 lea edx,[edx+eax*8]
 mov [L+208],edx
 mov eax,[L+8]
 lea ecx,[edx+8]
 mov dword ptr [L+188],11
 cmp ecx,[eax+0x747]
 ja no
 mov eax,edx
 mov edx,8
 mov dword ptr [L+188],12
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov edx,[L+208]
 mov eax,[edx]
 mov [L+236],eax
 movzx eax,word ptr [edx+6]
 mov [L+212],eax
 mov dword ptr [L+188],13
 cmp [edx],esi
 jne no
 inc ebx
 mov dword ptr [L+188],14
 cmp word ptr [edx+6],bx
 jne no
 mov eax,[esi+0x146]
 cmp dword ptr [L+124],1
 jne queue_prefix
 mov [L+2048+edi*4],eax
 mov [L+224],edi
 inc dword ptr [L+224]
 jmp queue_order
queue_prefix:
 cmp edi,[L+104]
 jae queue_unused
 mov ecx,[L+2048+edi*4]
 mov [L+228],ecx
 mov dword ptr [L+188],15
 cmp eax,[L+2048+edi*4]
 jne no
 mov [L+224],edi
 inc dword ptr [L+224]
 jmp queue_order
queue_unused:
 mov ecx,[L+164]
 cmp ecx,[L+44]
 jae queue_order
 mov edx,[L+1024+ecx*8]
 mov [L+228],edx
 cmp eax,[L+1024+ecx*8]
 jne queue_order
 inc dword ptr [L+164]
 inc dword ptr [L+220]
queue_order:
 mov ebx,[L+168]
 call hash_word
 mov [L+168],ebx
 mov [L+172],ebp
 mov ebp,[ebp]
 inc dword ptr [L+160]
 jmp queue_node
queue_end:
 mov dword ptr [L+188],16
 cmp ebp,[L+112]
 jne no
 mov eax,[L+172]
 mov dword ptr [L+188],17
 cmp [ebp+4],eax
 jne no
 cmp dword ptr [L+124],1
 je queue_good
 mov eax,[L+164]
 mov [L+220],eax
 mov dword ptr [L+228],0
 cmp eax,[L+44]
 jae queue_pool_count
 mov edx,[L+1024+eax*8]
 mov [L+228],edx
queue_pool_count:
 mov dword ptr [L+188],18
 cmp eax,[L+44]
 jne no
queue_good:
 mov dword ptr [L+188],19
 mov eax,[L+168]
 mov [L+116],eax
 mov eax,1
 ret

ready_body:
 inc dword ptr [L+68]
 cmp dword ptr [L],4
 je ready_candidate
 cmp dword ptr [L],5
 jne no
ready_candidate:
 call base
 test eax,eax
 jz no
 cmp dword ptr [L+48],2
 jne no
 cmp dword ptr [L+64],1
 jne no
 cmp dword ptr [L+56],0
 jne no
 cmp dword ptr [V],0
 jne no
 cmp dword ptr [M],4
 jne no
 cmp dword ptr [D+88],0
 jne no
 cmp dword ptr [D+208],2
 jne no
 cmp dword ptr [D+212],1
 jne no
 mov eax,[D+176]
 cmp eax,1
 je phase_local_ok
 sub eax,26
 cmp eax,1
 ja no
phase_local_ok:
 mov eax,[D+196]
 cmp eax,1
 je phase_peer_ok
 sub eax,26
 cmp eax,1
 ja no
phase_peer_ok:
 mov eax,[L+12]
 cmp dword ptr [L],4
 je ready_initial_mode
 cmp dword ptr [eax+0x156],0
 je ready_mode_ok
 cmp dword ptr [eax+0x156],2
 jne no
 cmp dword ptr [L+184],1
 jne no
 jmp ready_mode_ok
ready_initial_mode:
 cmp dword ptr [eax+0x156],0
 jne no
ready_mode_ok:
 cmp dword ptr [eax+0x122],0
 jne no
 cmp dword ptr [eax+0x136],0
 jne no
 mov eax,[L+8]
 cmp dword ptr [eax+0x75d],0
 jne no
 mov dword ptr [L+84],8
 call census
 test eax,eax
 jz no
 call placed
 test eax,eax
 jz no
 mov dword ptr [L+120],1
 mov dword ptr [L],5
 mov eax,1
 ret
save_allowed_body:
 call ready
 test eax,eax
 jz no
 # The retained normal chain owns Host role, campaign provenance, tactical
 # refusal and native death/eligibility. A ready flag alone grants nothing.
 call normal_eligibility
 test eax,eax
 jz no
 mov eax,1
 ret
writer_allowed_body:
 cmp edx,{WRITER_RECEIPT_RETURN:#x}
 jne no
 cmp esi,[0x8bdd2c]
 jne no
 cmp esi,[{native_save.DATA+20:#x}]
 jne no
 cmp ebx,[{native_save.DATA+28:#x}]
 jne no
 cmp dword ptr [{native_save.DATA:#x}],1
 jne no
 cmp dword ptr [{native_save.DATA+36:#x}],1
 jne no
 mov eax,[{native_save.DATA+8:#x}]
 inc eax
 cmp eax,[{native_save.DATA+4:#x}]
 jne no
 mov eax,[L+8]
 cmp eax,[{native_save.DATA+16:#x}]
 jne no
 mov eax,[S+20]
 cmp eax,[{native_save.DATA+24:#x}]
 jne no
 cmp dword ptr [L+184],1
 jne no
 mov eax,[L+12]
 cmp dword ptr [eax+0x156],2
 jne no
 # This exact synchronous wrapper already passed all normal Host, role,
 # provenance, living-roster and permission gates before recording busy.
 # Retain its receipt and revalidate our current lifecycle without changing it.
 call ready
 ret

no:
 xor eax,eax
 ret
poison:
 mov eax,[L+84]
 mov [L+88],eax
 mov dword ptr [L],14
park:
 push 1000
 call dword ptr [0x7fc19c]
 jmp park
native_cleanup:
 sub esp,0x10
 push ebx
 push ebp
 push esi
 jmp 0x4d70b6
.balign 4
control:.long {int(armed)}
offsets:.long {','.join(hex(x)for x in CHAR_FIELDS)}
'''
    for label in ('capture','execute','ready','save_allowed','writer_allowed','mode_return'):
        source += fx_wrapper(label,label+'_body')
    machine,labels = assemble(source,ADDRESS,'mode')
    if len(machine)>8192:raise ValueError('Two bounded cleanup RX pages required')
    return machine,labels


def transform(raw, *, armed=False):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact paired-hire V4 private parent required')
    if pe.sha(raw[CLEANUP+6-pe.BASE:0x4d72bb-pe.BASE])!=NATIVE_SHA:
        raise ValueError('Exact original cleanup body required')
    save_machine,save_symbols=native_save.code()
    save_section=next(s for s in pe.sections(raw)if s.address==native_save.ADDRESS)
    start=save_symbols['writer']-native_save.ADDRESS
    end=save_symbols['native_writer']-native_save.ADDRESS+5
    if raw[save_section.raw+start:save_section.raw+end]!=save_machine[start:end]:
        raise ValueError('Exact original qualified chooser writer receipt required')
    parent,p,_,_ = parents()
    sections=pe.sections(raw);last=sections[-1]
    section=next(s for s in sections if s.address==view.DATA)
    offset=last.raw+reserves.ADDRESS-last.address
    if raw[offset:offset+4096]!=parent+bytes(4096-len(parent)):
        raise ValueError('Exact immutable constructor guards/forward chains required')
    _,opt,table=pe.pe._headers(raw)
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=last.raw_size
            or last.address+last.size!=ADDRESS or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE
            or section.flags!=0xc0000040 or section.size!=0x8000 or section.raw_size!=0x1000
            or DATA<section.address+section.raw_size or DATA+STATE_BYTES>section.address+section.size
            or DATA!=view.DATA+0x1000):
        raise ValueError('Exact RX tail/unused relocated-legacy RW zero-fill page required')
    machine,labels=code(armed)
    extent=(len(machine)+4095)//4096*4096
    out=bytearray(raw);out+=machine+bytes(extent-len(machine))
    head=table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,head+field,last.size+extent)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+extent)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+extent)
    hooks=[]
    for at,size,label,opcode in ((0x471ad0,7,'mode',0xe9),(CLEANUP,6,'cleanup',0xe9),
            (RESOLVER,5,'resolver',0xe8),(DESTROY,6,'destroy',0xe9),
            (0x4782a0,6,'eligibility',0xe9),(0x482180,6,'callback',0xe9),(0x6a1600,7,'writer',0xe9)):
        pos=at-pe.BASE
        hooks.append(dict(address=at,bytes=size,label=label,router=labels[label],
                          previous_bytes=raw[pos:pos+size].hex()))
        out[pos:pos+size]=bytes([opcode])+struct.pack('<i',labels[label]-at-5)+b'\x90'*(size-5)
    return bytes(out),dict(parent_sha256=pe.sha(raw),executable_sha256=pe.sha(out),
        helper=ADDRESS,data=DATA,state_bytes=STATE_BYTES,armed=armed,hooks=hooks,
        fields={name:DATA+i*4 for i,name in enumerate(FIELDS)},stages=STAGES,
        queue_fields={name:DATA+offset for name,offset in QUEUE_FIELDS.items()},queue_stages=QUEUE_STAGES,
        gui_fields={name:DATA+offset for name,offset in GUI_FIELDS.items()},
        gui_phases=GUI_PHASES,gui_stages=GUI_STAGES,
        mode_refusal_fields={name:DATA+offset for name,offset in MODE_REFUSAL_FIELDS.items()},
        limits='Private first-four lifecycle candidate. Procedural paired held input/order '
               'qualification first. Original cleanup/destructor/shared release/Host Save only. '
               'No publication, rollback, native cleanup/Save or Windows acceptance.')


def snapshot(mem):
    """Owning-reader observation remains usable after the Recruits view is freed."""
    state=mem.read(DATA,128)
    result={name:struct.unpack_from('<I',state,i*4)[0]for i,name in enumerate(FIELDS)}
    queue=mem.read(DATA+188,68)
    result['queue']={name:struct.unpack_from('<I',queue,offset-188)[0]
                     for name,offset in QUEUE_FIELDS.items()}
    gui=mem.read(DATA+512,108)
    result['gui']={name:struct.unpack_from('<I',gui,offset-512)[0]
                   for name,offset in GUI_FIELDS.items()}
    mode_refusal=mem.read(DATA+620,16)
    result['mode_refusal']={name:struct.unpack_from('<I',mode_refusal,offset-620)[0]
                            for name,offset in MODE_REFUSAL_FIELDS.items()}
    result.update(protocol_state=mem.u32(hire.protocol.DATA),backend_state=mem.u32(hire.action.DATA),
                  cache_growth_state=mem.u32(hire.growth.DATA),menu_entered=mem.u32(DATA+184))
    world=mem.u32(0x8bc564)
    if world and world==result['world']:
        from tools import campaign_runtime_observer as observer
        live=observer.snapshot(mem)
        result['party']=live.get('party',[])
        result['story']=live.get('story',{})
        result['deferred_count']=mem.u32(world+0x75d)
        result['anchor_id_current']=mem.u32(0x8bc4b4)
        result['rosters']={str(owner):[row['full_id'] for row in result['party']
                                     if row['owner']==owner] for owner in (1,38)}
        def text(pointer):
            if not 0x10000<=pointer<=2**32-514:
                raise ValueError('Bounded native lifecycle string required')
            units=bytearray()
            for i in range(257):
                unit=mem.read(pointer+i*2,2)
                if unit==b'\0\0':return units.decode('utf-16-le')
                units+=unit
            raise ValueError('Terminated native lifecycle string required')
        target=result['target_id']
        for row in result['party']:
            ident=row['full_id'];begin,end=mem.u32(world+0x743),mem.u32(world+0x747)
            if not (0x10000<=begin<end<=begin+8192*8 and (end-begin)%8==0
                    and 0<ident>>16<(end-begin)//8):
                raise ValueError('Bounded current lifecycle registry required')
            actor,link,generation=struct.unpack('<IHH',mem.read(begin+(ident>>16)*8,8))
            if not 0x10000<=actor<=2**32-0x1100:
                raise ValueError('Bounded lifecycle Actor required')
            raw=mem.read(actor,0x1100)
            field=lambda offset:struct.unpack_from('<I',raw,offset)[0]
            if (len(raw)!=0x1100 or link or generation!=ident&65535
                    or field(0)!=0x80c1d0 or field(0x146)!=ident):
                raise ValueError('Current lifecycle Actor identity required')
            row.update(gsid_bits=field(0x171),cache_index=field(0xff9),squad_order=field(0x1f2),
                loner_rank=field(0xed2),loner_active=raw[0x1086],
                key=text(field(0x152)),template=text(field(0x199)),
                placement_words=list(struct.unpack_from('<4I',raw,0x61)),
                inventory_full_id=field(0x1006),
                equipped_full_ids=list(struct.unpack_from('<3I',raw,0x100e)),
                unarmed_id_tier_words=list(struct.unpack_from('<4I',raw,0xf9e)),
                attribute_table_sha256=[pe.sha(raw[0x2a2+i*0x339:0x2a2+(i+1)*0x339])
                                        for i in range(4)])
            if ident==target:
                row['position_finite']=all(math.isfinite(x)for x in row['position'])
                result['target']=row
        players=mem.u32(world+0x733)
        if mem.u32(world+0x737)-players!=39*349:
            raise ValueError('Bounded lifecycle controllers required')
        result['caches']={}
        for owner in (1,38):
            player=players+owner*349
            begin,end=mem.u32(player+0x14d),mem.u32(player+0x151)
            count=len(result['rosters'][str(owner)])
            if count>6 or end-begin!=123*count or (count and not 0x10000<=begin<=2**32-123*count):
                raise ValueError('Current bounded lifecycle cache required')
            result['caches'][str(owner)]={'count':count,'sha256':pe.sha(mem.read(begin,123*count))
                                         if count else pe.sha(b'')}
    result['limits']='Read-only asynchronous lifecycle observation; no paired/native acceptance.'
    return result
