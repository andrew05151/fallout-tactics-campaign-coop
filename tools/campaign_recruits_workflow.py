"""UNINSTALLED normal Bunker Recruits workflow on the existing agreement.

The Host's original Recruit/Done controls request OPEN/CLOSE on the existing
authenticated Prepare/Ready/Commit/Done/Finish transaction. Guests observe the
original window; composition remains Host-only. Original native constructor,
hire, dismissal, cleanup and GUI destruction retain their frames/SEH.

This is a separate composition over normal3e, never an unlock of a private
probe. Constructor receipts are per-window; a normal lease owns mode/Save
guards until original destruction/shared release and native Entity drain.
Faulted or mutated incomplete transactions remain stopped. An OPEN refused
before peer prepare may advance only one per-window serial; recovery requires
full cold session restart, not automatic retry or serial repair. Nonpositive-HP
casualties retain their owner and serialize with native status `dead`, which the
original reserve constructor skips. Positive-HP hire and assignment guards stay
intact. No dead assignment or resurrection is introduced. No publication,
native acceptance, new transport or persisted format is supplied here.
"""
from functools import lru_cache
import re
import struct

from tools import campaign_recruits_reserves_probe as constructor
from tools import campaign_recruits_hire_probe as hire
from tools import campaign_recruits_cleanup_probe as cleanup
from tools import campaign_recruits_cache_append as growth
from tools import campaign_recruits_cache_remove as compact
from tools import campaign_recruits_dismiss as dismissal
from tools import campaign_recruits_natural as natural
from tools import campaign_recruits_natural_assignment as composition
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble
from tools.campaign_runtime_freeport import fx_wrapper

SOURCE_SHA=constructor.SOURCE_SHA
ADDRESS,Q_ADDRESS,DISMISS_ADDRESS=0x15f4000,0x15f6000,0x15f8000
# Exact accepted parent entry includes the cinematic driver, Alt refresh and
# original recruitment/story chain. Do not jump into an older interior layer.
PARENT_TICK_TARGET=0x15e9236
DATA=cleanup.DATA+768
OPEN,CLOSE,DISMISS=2,3,0
STATE_IDLE,STATE_PREPARED,STATE_OPENING,STATE_ACTIVE,STATE_CLOSING,STATE_FAILED=0,1,2,3,4,14
FIELDS=('state','world','game','epoch','admission','counter','serial','operation',
        'pre_hash','post_hash','native_control','constructed_windows','completed_leases',
        'refused','error','old_actor_hash','request_argument','close_receipt',
        'scratch','record_count','stream_bytes','roster_count','pool_count','reserved',
        'dismiss_continuation','dismiss_target','open_expected_actor_hash',
        'open_selection_stamp','open_local_owner',
        'roster_hash','records_hash','registry_hash')
NATURAL=dict(request=0x15e2000,base=0x15e2071,finish=0x15e2875,active=0x15e28ab)


def replace_once(source,old,new):
    if source.count(old)!=1:raise ValueError('Exact normal composition seam required: '+repr(old))
    return source.replace(old,new,1)


def emitted(function,address):
    with pe.capture() as sources:machine,labels=function()
    return next(s.text for s in reversed(sources)if s.address==address and s.machine==machine),labels


def constructor_source():
    text,_=emitted(lambda:constructor.code(0xd113f9,0x15e5498,0x15c107e,0x15c1098,
                     hire.view.cache.code()[1]['readable']),constructor.ADDRESS)
    # An empty genuine reserve pool is a valid ordinary composition visit.
    return replace_once(text,''' cmp dword ptr [P+68],0
 je no
 mov dword ptr [P+12],0''',''' mov dword ptr [P+12],0''')


def growth_source(w):
    text,_=emitted(growth.code,growth.ADDRESS)
    begin=text.index(' cmp dword ptr [P+4],1\n',text.index('\ncontext:\n'))
    end=text.index(' mov eax,[esi+0x737]\n',begin)
    return text[:begin]+f''' call {w['action_scope']:#x}
 test eax,eax
 jz no
'''+text[end:]


def hire_source(w):
    text,_=emitted(hire.code,hire.ADDRESS)
    begin=text.index(' cmp dword ptr [P+4],1\n',text.index('\nboundary:\n'))
    end=text.index(' mov eax,[eax+0x2eb]\n',begin)
    text=text[:begin]+f''' call {w['action_scope']:#x}
 test eax,eax
 jz no
 mov eax,[H+8]
'''+text[end:]
    return text


def protocol_source(w):
    protocol=composition.protocol
    text,_=emitted(lambda:protocol.code(0x15e0986, w['envelope'],
                     old_callback=0x15e0c39,old_server=0x15e0a35),protocol.ADDRESS)
    text=composition.source_at(text)
    text=replace_once(text,'begin:\n pushfd\n pushad\n cld',f'''begin:
 pushfd
 pushad
 cld
 cmp dword ptr [{DATA+96:#x}],0
 je begin_lease_ready
 cmp dword ptr [{DATA+40:#x}],4
 jne no
begin_lease_ready:''')
    begin=text.index(' cmp dword ptr [V],2\n',text.index('\nscope:\n'))
    end=text.index(' mov eax,[ebp+0x733]\n',begin)
    # Provider/member/held-callback authentication BELOW this envelope stays
    # unchanged. The action dispatcher separately authorizes each operation.
    text=text[:begin]+f''' call {w['envelope']:#x}
 test eax,eax
 jz bad
 mov ebp,[0x8bc564]
 mov [Q+100],ebp
'''+text[end:]
    text=replace_once(text,''' mov eax,[V+8]
 mov [Q+8],eax''',f''' call {w['binding']:#x}
 mov [Q+8],eax''')
    text=replace_once(text,''' mov eax,[V+8]
 cmp eax,[Q+8]''',f''' call {w['binding']:#x}
 cmp eax,[Q+8]''')
    return text


def cleanup_source(w):
    text,_=emitted(lambda:cleanup.code(False),cleanup.ADDRESS)
    # This normal image has no supervisor arming step. W.close_scope and the
    # actual native Done/cleanup/destructor frames own authorization; the
    # private probe's RX constant is not a normal lifecycle capability.
    text=replace_once(text,'capture_body:\n cmp dword ptr [control],1\n jne no',
                           'capture_body:')
    text=replace_once(text,f'.equ L,{cleanup.DATA:#x}\n',
                           f'.equ L,{cleanup.DATA:#x}\n.equ W,{DATA:#x}\n')
    text=replace_once(text,' call mode_forward\n pushfd\n pushad\n call mode_return',
                           ' call mode_forward\nnormal_close_forward_return:\n pushfd\n pushad\n call mode_return')
    prior=cleanup.parents()[1]['mode_prior']
    text=replace_once(text,f'mode_forward:\n pushfd\n jmp {prior:#x}',f'''mode_forward:
 pushfd
 pushad
 # The inherited assignment UI router refuses Q5/A2. Only this already
 # captured/authenticated CLOSE may enter the unchanged original Mode body.
 cmp dword ptr [W],4
 jne normal_mode_original
 cmp dword ptr [W+40],2
 jne normal_mode_original
 cmp dword ptr [Q],5
 jne normal_mode_original
 cmp dword ptr [A],2
 jne normal_mode_original
 cmp dword ptr [L],1
 jne normal_mode_original
 cmp dword ptr [L+56],1
 jne normal_mode_original
 cmp dword ptr [esp+36],offset normal_close_forward_return
 jne normal_mode_original
 cmp dword ptr [esp+40],0
 jne normal_mode_original
 cmp dword ptr [esp+44],0x4d70a1
 jne normal_mode_original
 cmp dword ptr [esp+48],0
 jne normal_mode_original
 mov eax,[esp+24]
 test eax,eax
 jz normal_mode_original
 cmp eax,[W+8]
 jne normal_mode_original
 cmp eax,[L+12]
 jne normal_mode_original
 cmp eax,[0x8bc384]
 jne normal_mode_original
 mov edx,[L+16]
 cmp edx,[V+8]
 jne normal_mode_original
 cmp dword ptr [V],2
 jne normal_mode_original
 cmp [eax+0x122],edx
 jne normal_mode_original
 cmp dword ptr [eax+0x156],8
 jne normal_mode_original
 popad
 popfd
 # Complete original471ad0 prologue, also pinned at parent15e54f6.
 push -1
 push 0x7c300a
 jmp 0x471ad7
normal_mode_original:
 popad
 popfd
 pushfd
 jmp {prior:#x}''')
    # Six census rows occupy256..639. Move diagnostic-only GUI words into
    # spare640..763, leaving the normal lease768..1023 and pool1024+ disjoint.
    def move(match):
        value=int(match.group(1));return 'L+'+str(value+128 if 512<=value<636 else value)
    text=re.sub(r'L\+(\d+)',move,text)
    text=replace_once(text,''' mov eax,[H+16]
 mov [L+28],eax
 mov eax,[H+20]
 mov [L+32],eax''',''' mov dword ptr [L+28],0
 mov dword ptr [L+32],0''')
    text=replace_once(text,''' cmp dword ptr [V+12],4
 jne no''',''' mov eax,[V+12]
 dec eax
 cmp eax,5
 ja no
 inc eax
 mov [L+40],eax''')
    text=replace_once(text,' mov dword ptr [L+40],4\n','')
    text=replace_once(text,' sub edx,esi\n jbe no\n cmp edx,128*4',
                     ' sub edx,esi\n jb no\n cmp edx,128*4')
    text=replace_once(text,' mov [L+44],edx\n xor edi,edi\ncapture_pool:',
                     ' mov [L+44],edx\n test edx,edx\n jz capture_pool_done\n xor edi,edi\ncapture_pool:')
    text=replace_once(text,' cmp edi,[L+44]\n jb capture_pool\n mov eax,[L+20]',
                     ' cmp edi,[L+44]\n jb capture_pool\ncapture_pool_done:\n mov eax,[L+20]')
    start=text.index(' mov eax,[H+172]\n',text.index('\ncapture_body:\n'))
    end=text.index(' mov eax,[L+16]\n',start)
    text=text[:start]+f''' call {w['pool_hash']:#x}
 test eax,eax
 jz no
 mov [L+100],ebx
'''+text[end:]
    text=replace_once(text,' mov ecx,4\n lea ebx,[L+256]',
                     ' mov ecx,[L+40]\n lea ebx,[L+256]')
    start=text.index(' mov eax,[L+28]\n',text.index('\npool_not_party:\n'))
    end=text.index(' mov eax,[L+8]\n',start)
    text=text[:start]+text[end:]
    start=text.index(' cmp dword ptr [P+4],1\n',text.index('\nbase:\n'))
    end=text.index(' mov eax,1\n ret\nheld:',start)
    text=text[:start]+f''' call {w['close_scope']:#x}
 test eax,eax
 jz no
'''+text[end:]
    text=replace_once(text,' cmp ecx,4\n ja no',' cmp ecx,6\n ja no')
    text=replace_once(text,' cmp eax,4\n jae no',' cmp eax,6\n jae no')
    text=replace_once(text,' cmp dword ptr [L+128],4\n jne no',
                     ' mov eax,[L+128]\n cmp eax,[L+40]\n jne no')
    text=replace_once(text,' cmp dword ptr [L+176],1\n jne no',
                     ' cmp dword ptr [L+176],0\n jne no')
    text=replace_once(text,''' mov eax,[esi+0x6d]
 mov [ebx+40],eax
 jmp row_ok''',''' mov eax,[esi+0x61]
 or eax,[esi+0x65]
 or eax,[esi+0x69]
 or eax,[esi+0x6d]
 setz al
 movzx eax,al
 mov [ebx+44],eax
 mov eax,[esi+0x6d]
 mov [ebx+40],eax
 jmp row_ok''')
    text=replace_once(text,''' mov eax,[L+28]
 cmp [esi+0x146],eax
 je row_ok''',''' cmp dword ptr [ebx+44],1
 je row_ok''')
    start=text.index('\nplaced:\n');end=text.index('\n# Original linked deferred queue:',start)
    original=text[start:end]
    bounds=original[original.index(' mov ecx,4\n'):original.rindex(' mov eax,1\n ret')]
    text=text[:start]+'''
placed:
 xor edi,edi
placed_actor:
 cmp edi,[L+40]
 jae placed_done
 mov eax,edi
 shl eax,6
 mov esi,[L+260+eax]
'''+bounds+'''
 inc edi
 jmp placed_actor
placed_done:
 mov eax,1
 ret
'''+text[end:]
    return loner_cleanup_source(text)


def loner_cleanup_source(text):
    """Recognize only native first-placement Loner activation in close checks.

    Native112 raw before/after proof and native57ced8/630920/60f300 establish
    exactly+10 to18 skill DWORDs in temporary/current tables. This changes only
    the local comparison, never Actor bytes or the shared OPEN fingerprint.
    Existing/placed Actors, held cleanup, other buffs and every other byte keep
    their original exact comparison. Per-row48/52 fit the existing64-byte rows.
    """
    text=replace_once(text,''' mov eax,[esi+0x6d]
 mov [ebx+40],eax
 jmp row_ok''',''' mov eax,[esi+0x6d]
 mov [ebx+40],eax
 mov eax,[esi+0xed2]
 mov [ebx+48],eax
 movzx eax,byte ptr [esi+0x1086]
 mov [ebx+52],eax
 jmp row_ok''')
    text=replace_once(text,'''character:
 pushad
 xor ecx,ecx''','''character:
 pushad
 xor ebp,ebp
 # Only after genuine destruction/shared release and natural entity drain.
 # Captured unplaced row+44, Loner1 and inactive flag must become active.
 cmp dword ptr [L],4
 jb character_loner_qualified
 mov eax,[L+128]
 shl eax,6
 lea edi,[L+256+eax]
 cmp dword ptr [edi+44],1
 jne character_loner_qualified
 cmp dword ptr [edi+48],1
 jne character_loner_qualified
 cmp dword ptr [edi+52],0
 jne character_loner_qualified
 cmp dword ptr [esi+0xed2],1
 jne character_loner_qualified
 cmp byte ptr [esi+0x1086],1
 jne character_loner_qualified
 mov ebp,1
character_loner_qualified:
 xor ecx,ecx''')
    text=replace_once(text,'''character_byte:
 movzx eax,byte ptr [edx]
 call hash_word
 inc edx
 loop character_byte''','''character_byte:
 test ebp,ebp
 jz character_plain_byte
 lea eax,[esi+0x914+0xc5]
 cmp edx,eax
 jb character_plain_byte
 add eax,18*4
 cmp edx,eax
 jb character_loner_skill
 lea eax,[esi+0xc4d+0xc5]
 cmp edx,eax
 jb character_plain_byte
 add eax,18*4
 cmp edx,eax
 jae character_plain_byte
character_loner_skill:
 # Invert the proven native DWORD addition in registers only. Hash every
 # reconstructed byte: +11, missing skills or any unrelated change still fail.
 mov eax,[edx]
 sub eax,10
 push ecx
 mov ecx,4
character_loner_byte:
 mov edi,eax
 movzx eax,al
 call hash_word
 mov eax,edi
 shr eax,8
 loop character_loner_byte
 pop ecx
 add edx,4
 sub ecx,4
 jnz character_byte
 jmp character_bytes_done
character_plain_byte:
 movzx eax,byte ptr [edx]
 call hash_word
 inc edx
 dec ecx
 jnz character_byte
character_bytes_done:''')
    return text


def runtime_source(q,h,l,d,tick_target=PARENT_TICK_TARGET):
    c=hire.view.cache.code()[1]
    v=hire.layout()['view']
    source=f'''.intel_syntax noprefix
.section .text,"ax"
.global request,mode,eligibility,callback,writer,tick,enable,hire_request,dismiss_request
.equ W,{DATA:#x}
.equ L,{cleanup.DATA:#x}
.equ P,{constructor.DATA:#x}
.equ H,{hire.DATA:#x}
.equ G,{growth.DATA:#x}
.equ A,{hire.action.DATA:#x}
.equ Q,{hire.protocol.DATA:#x}
.equ V,{hire.view.DATA:#x}
.equ M,{natural.DATA:#x}
.equ D,0xa45000
.equ S,0xa1fd80
.equ X,W+128

# UI callbacks only propose; authenticated agreement owns native application.
request:
 pushfd
 pushad
 call {v['scope']:#x}
 test eax,eax
 jz request_old
 cmp dword ptr [W+40],1
 je request_apply
 call {q['scope']:#x}
 test eax,eax
 jz request_no
 cmp dword ptr [Q+116],1
 jne request_no
 cmp dword ptr [W],0
 jne request_no
 mov eax,[D+16]
 mov edx,{OPEN}
 mov ecx,[V+8]
 call {q['begin']:#x}
 jmp request_return
request_apply:
 popad
 popfd
 jmp {NATURAL['request']:#x}
request_no:
 inc dword ptr [W+52]
request_return:
 popad
 popfd
 ret 4
request_old:
 cmp dword ptr [W],0
 jne request_no
 popad
 popfd
 jmp {NATURAL['request']:#x}

mode:
 pushfd
 cmp dword ptr [W],0
 je mode_old
 pushad
 cmp dword ptr [W],14
 je mode_no
 cmp dword ptr [W+40],1
 jne mode_close
 cmp dword ptr [esp+36],0x4d0192
 jne mode_no
 cmp dword ptr [esp+40],8
 jne mode_no
 mov eax,[esp+24]
 cmp eax,[W+8]
 jne mode_no
 popad
 popfd
 jmp 0x15e5498
mode_close:
 cmp dword ptr [esp+36],0x4d70a1
 jne mode_no
 cmp dword ptr [esp+40],0
 jne mode_no
 mov eax,[esp+24]
 cmp eax,[W+8]
 jne mode_no
 cmp dword ptr [W+40],2
 je mode_close_apply
 cmp dword ptr [W],3
 jne mode_no
 cmp dword ptr [W+96],0
 jne mode_no
 call {q['scope']:#x}
 test eax,eax
 jz mode_no
 cmp dword ptr [Q+116],1
 jne mode_no
 mov eax,[D+16]
 mov edx,{CLOSE}
 mov ecx,[V+8]
 call {q['begin']:#x}
 jmp mode_no
mode_close_apply:
 popad
 popfd
 jmp {l['mode']:#x}
mode_no:
 inc dword ptr [W+52]
 popad
 popfd
 ret 4
mode_old:
 popfd
 jmp 0x15e5498

eligibility:
 cmp dword ptr [W],0
 jne save_no
 jmp 0x15c107e
save_no:
 xor eax,eax
 ret
callback:
 cmp dword ptr [W],0
 jne callback_no
 jmp 0x15c1098
callback_no:
 ret 4
writer:
 cmp dword ptr [W],0
 jne writer_no
 push -1
 push 0x7f0201
 jmp 0x6a1607
writer_no:
 xor eax,eax
 ret 20

tick:
 pushfd
 pushad
 call service
 popad
 popfd
tick_forward:
 jmp {tick_target:#x}

enable:
 pushfd
 pushad
 call ui_available
 test eax,eax
 jnz enable_return
 mov dword ptr [esp+40],0
enable_return:
 popad
 popfd
 jmp {h['enable']:#x}
hire_request:
 pushfd
 cmp dword ptr [W],0
 je hire_original
 pushad
 call arm_action
 test eax,eax
 jz hire_no
 popad
 popfd
 jmp {h['hire']:#x}
hire_no:
 popad
 popfd
 ret 4
hire_original:
 popfd
 jmp {v['recruit']:#x}
dismiss_request:
 pushfd
 cmp dword ptr [W],0
 je dismiss_original
 pushad
 call ui_available
 test eax,eax
 jz hire_no
 mov eax,[esp+40]
 test eax,eax
 jz hire_no
 cmp eax,[V+12]
 jae hire_no
 mov edi,eax
 mov eax,[V+128+edi*4]
 mov edx,{DISMISS}
 cmp dword ptr [V+192+edi*4],38
 jne dismiss_begin
 mov esi,[V+160+edi*4]
 cmp dword ptr [esi+0x281],0
 jle dismiss_begin
 # A live Guest-owned dismissal first uses the existing whole authenticated
 # ChangePlayer action. Stock RemoveActor/AddActor do not change Actor+163;
 # returning the reserve to Host ownership keeps stock re-hire semantics.
 mov [W+100],eax
 mov dword ptr [W+96],1
 mov edx,1
dismiss_begin:
 mov dword ptr [W+40],4
 mov ecx,[V+8]
 call {q['begin']:#x}
 mov dword ptr [W+40],0
 test eax,eax
 jnz hire_no
 mov dword ptr [W+96],0
 jmp hire_no
dismiss_original:
 popfd
 jmp {v['dismiss']:#x}
dismiss_button:
 pushfd
 cmp dword ptr [W],0
 je dismiss_button_original
 pushad
 call ui_available
 test eax,eax
 jz dismiss_button_return
 mov eax,[esp+24]
 cmp eax,[V+8]
 jne dismiss_button_return
 # The canonical portrait selection intentionally does not write World
 # selection bits. The original button scans those bits, unlike RMB, which
 # already supplies its portrait index to the same stock virtual dismissal.
 mov eax,[V+16]
 mov edi,1
dismiss_button_selected:
 cmp edi,[V+12]
 jae dismiss_button_return
 cmp eax,[V+128+edi*4]
 je dismiss_button_request
 inc edi
 jmp dismiss_button_selected
dismiss_button_request:
 push edi
 mov ecx,[V+8]
 call dismiss_request
dismiss_button_return:
 popad
 popfd
 ret 4
dismiss_button_original:
 popfd
 push -1
 push 0x7ceb22
 jmp 0x4d5017
disable_dismiss:
 pushfd
 cmp dword ptr [W],0
 je dismiss_enable_original
 pushad
 call ui_available
 test eax,eax
 jnz dismiss_enable_return
 mov dword ptr [esp+40],0
dismiss_enable_return:
 popad
 popfd
 jmp 0x6d1350
dismiss_enable_original:
 popfd
 jmp {v['disable_dismiss']:#x}

envelope_body:
 call {NATURAL['base']:#x}
 test eax,eax
 jz no
 cmp dword ptr [D+176],19
 jne no
 cmp dword ptr [D+196],19
 jne no
 cmp dword ptr [D+180],0
 jne no
 cmp dword ptr [W],14
 je no
 cmp dword ptr [W],0
 je speech_envelope
 call bound
 test eax,eax
 jz no
 cmp dword ptr [W],1
 je speech_envelope
 cmp dword ptr [W],2
 je window_envelope
 cmp dword ptr [W],3
 je window_envelope
 cmp dword ptr [W],4
 jne no
 # CLOSE may retire the local window before Done/Finish. No borrowed screen
 # is used to authenticate a pending control transaction.
 mov eax,[W+8]
 cmp dword ptr [eax+0x136],0
 jne no
 mov eax,1
 ret
speech_envelope:
 cmp dword ptr [V],0
 jne no
 cmp dword ptr [D+184],0
 jne no
 mov esi,[0x8bc384]
 cmp dword ptr [esi+0x156],12
 jne no
 mov eax,[esi+0x136]
 cmp eax,[D+36]
 jne no
 mov edx,0x108
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[esi+0x136]
 cmp dword ptr [eax],0x807d2c
 jne no
 mov eax,1
 ret
window_envelope:
 call {NATURAL['active']:#x}
 ret

bound:
 mov eax,[W+4]
 cmp eax,[0x8bc564]
 jne no
 cmp eax,[D+4]
 jne no
 mov eax,[W+8]
 cmp eax,[0x8bc384]
 jne no
 cmp eax,[D+8]
 jne no
 mov eax,[D+256]
 cmp eax,[W+12]
 jne no
 mov eax,[D+260]
 cmp eax,[W+16]
 jne no
 mov eax,1
 ret

binding_body:
 mov eax,[A+12]
 cmp dword ptr [Q+116],2
 jne binding_operation
 # Guest binds before prepare; its authenticated request is already in T.
 mov eax,[Q+128+20]
binding_operation:
 cmp eax,{OPEN}
 je opening_binding
 cmp eax,{CLOSE}
 je control_binding
 mov eax,[V+8]
 ret
control_binding:
 mov eax,[W+24]
 ret
opening_binding:
 mov eax,[W+24]
 cmp dword ptr [W],0
 jne opening_bound
 inc eax
opening_bound:
 ret

action_scope_body:
 cmp dword ptr [W],3
 jne no
 call bound
 test eax,eax
 jz no
 call {NATURAL['active']:#x}
 ret
close_scope_body:
 cmp dword ptr [W],4
 jne no
 call bound
 test eax,eax
 jz no
 cmp dword ptr [P+8],4
 jne no
 cmp dword ptr [P+20],1
 jne no
 cmp dword ptr [H],1
 je no
 cmp dword ptr [H],2
 je no
 cmp dword ptr [H],14
 je no
 cmp dword ptr [G],1
 je no
 cmp dword ptr [G],2
 je no
 cmp dword ptr [G],14
 je no
 mov eax,1
 ret

ui_available_body:
 cmp dword ptr [W+96],0
 jne no
 call action_scope
 test eax,eax
 jz no
 call {q['available']:#x}
 test eax,eax
 jz no
 call {q['scope']:#x}
 test eax,eax
 jz no
 cmp dword ptr [Q+116],1
 jne no
 mov eax,1
 ret
arm_action_body:
 call action_scope
 test eax,eax
 jz no
 call {q['available']:#x}
 test eax,eax
 jz no
 cmp dword ptr [A],1
 je no
 cmp dword ptr [A],2
 je no
 cmp dword ptr [A],14
 je no
 cmp dword ptr [H],3
 jne arm_idle
 cmp dword ptr [G],3
 jne no
 mov dword ptr [H],0
 mov dword ptr [G],0
arm_idle:
 cmp dword ptr [H],0
 jne no
 cmp dword ptr [G],0
 jne no
 mov dword ptr [H+4],1
 mov eax,1
 ret

backend_prepare_body:
 mov eax,[ecx+28]
 mov edx,[ecx+20]
 mov ecx,[ecx+24]
 cmp edx,{OPEN}
 je prepare_open
 cmp edx,{CLOSE}
 je prepare_close
 cmp edx,{DISMISS}
 je prepare_dismiss
 cmp edx,1
 je prepare_action
 cmp edx,38
 jne refused
prepare_action:
 push ecx
 push edx
 push eax
 call arm_action
 test eax,eax
 pop eax
 pop edx
 pop ecx
 jz refused
 call {h['prepare']:#x}
 ret
prepare_dismiss:
 call {d['prepare']:#x}
 ret
prepare_open:
 cmp dword ptr [W],0
 jne refused
 cmp eax,[D+16]
 jne refused
 cmp ecx,[0x8bc564]
 jne refused
 cmp dword ptr [W+24],0xffffffff
 je refused
 inc dword ptr [W+24]
 mov [W+4],ecx
 mov eax,[0x8bc384]
 mov [W+8],eax
 mov eax,[D+256]
 mov [W+12],eax
 mov eax,[D+260]
 mov [W+16],eax
 mov eax,[ecx+0x2eb]
 mov [W+20],eax
 mov dword ptr [W],1
 mov dword ptr [W+28],{OPEN}
 call fingerprint
 test eax,eax
 jz open_refused
 # fingerprint's native view census owns V/C only. Initialize the backend
 # span before the do-while whole-Actor hash, including a cold A+28==0.
 # control_prepared retains this same count for apply's prior comparison.
 mov eax,[V+12]
 dec eax
 cmp eax,5
 ja open_refused
 inc eax
 mov [A+28],eax
 call {h['prior_bytes']:#x}
 mov [W+60],eax
 jmp control_prepared
open_refused:
 mov dword ptr [W],0
 jmp refused
prepare_close:
 push eax
 call action_scope
 test eax,eax
 pop eax
 jz refused
 cmp eax,[D+16]
 jne refused
 mov dword ptr [W+28],{CLOSE}
 call fingerprint
 test eax,eax
 jz refused
control_prepared:
 mov eax,[W+72]
 mov [W+32],eax
 mov [A+32],eax
 mov eax,[W+4]
 mov [A+4],eax
 mov eax,[D+16]
 mov [A+8],eax
 mov eax,[W+28]
 mov [A+12],eax
 mov eax,[W+20]
 mov [A+16],eax
 mov eax,[V+12]
 mov [A+28],eax
 mov dword ptr [A],1
 mov eax,1
 ret
refused:
 inc dword ptr [W+52]
 mov dword ptr [A],13
no:
 xor eax,eax
 ret

backend_apply_body:
 mov eax,[ecx+24]
 cmp eax,[W+4]
 jne refused
 cmp dword ptr [A+12],{OPEN}
 je apply_open
 cmp dword ptr [A+12],{CLOSE}
 je apply_close
 cmp dword ptr [A+12],{DISMISS}
 je apply_dismiss
 mov ecx,eax
 call {h['apply']:#x}
 ret
apply_dismiss:
 mov ecx,eax
 call {d['apply']:#x}
 ret
apply_open:
 cmp dword ptr [W],1
 jne refused
 call control_unchanged
 test eax,eax
 jz refused
 call {h['prior_bytes']:#x}
 cmp eax,[W+60]
 jne refused
 call open_expected_prior
 test eax,eax
 jz refused
 # These are normal-image per-window receipts, NOT private guard clearing.
 # This image never installs the private permanent mode/Save routers.
 mov edi,{constructor.DATA:#x}
 mov ecx,256+256+1536
 xor eax,eax
 rep stosb
 mov edi,{cleanup.DATA:#x}
 mov ecx,768
 rep stosb
 mov edi,{cleanup.DATA+1024:#x}
 mov ecx,3072
 rep stosb
 mov dword ptr [P],1
 mov dword ptr [W],2
 mov dword ptr [A],2
 mov dword ptr [W+40],1
 mov eax,[W+8]
 mov ecx,[eax+0x136]
 push 0
 call {NATURAL['request']:#x}
 mov dword ptr [W+40],0
 cmp dword ptr [P+8],4
 jne poison
 cmp dword ptr [P+20],1
 jne poison
 cmp dword ptr [M],3
 jne poison
 inc dword ptr [W+44]
 call {h['prior_bytes']:#x}
 cmp eax,[W+60]
 je control_applied
 # Original Speech selection restore may stamp every LOCAL roster Actor.
 # Accept only that exact native result; no Actor byte is globally masked.
 cmp eax,[W+104]
 jne poison
 jmp control_applied
apply_close:
 cmp dword ptr [W],3
 jne refused
 call control_unchanged
 test eax,eax
 jz refused
 mov dword ptr [W],4
 mov dword ptr [A],2
 mov dword ptr [W+40],2
 mov ecx,[V+8]
 call 0x4d7090
 mov dword ptr [W+40],0
 cmp dword ptr [L],4
 je control_applied
 cmp dword ptr [L],6
 jne poison
control_applied:
 call fingerprint
 test eax,eax
 jz poison
 mov eax,[W+72]
 mov [W+36],eax
 mov [A+32],eax
 mov dword ptr [A],3
 mov eax,1
 ret

# Original4d0138 resolves Game+102 through65af20;4de580 calls4df8d0,
# which writes Actor+13c=World+2ef+1 for every actual local roster member.
# With no alive saved selection it writes nothing. Prepare a complete expected
# post-call hash for that sole DWORD transition, retaining the full raw prehash.
# This normal OPEN helper never changes legacy hire/probe hashing or Actors.
open_expected_prior:
 mov eax,[W+8]
 mov ecx,[eax+0x102]
 call 0x65af20
 test eax,eax
 jz no
 mov esi,eax
 mov edx,349
 call {c['readable']:#x}
 test eax,eax
 jz no
 cmp dword ptr [esi],0x80942c
 jne no
 mov eax,[esi+0x3b]
 cmp dword ptr [Q+116],1
 jne open_local_guest
 cmp eax,1
 jne no
 jmp open_local_bound
open_local_guest:
 cmp dword ptr [Q+116],2
 jne no
 cmp eax,38
 jne no
open_local_bound:
 mov [W+112],eax
 mov eax,[W+4]
 mov eax,[eax+0x2ef]
 inc eax
 mov [W+108],eax
 mov ebx,2166136261
 xor edi,edi
open_prior_actor:
 mov esi,[V+160+edi*4]
 xor ecx,ecx
open_prior_byte:
 cmp ecx,0x41
 jb open_prior_include
 cmp ecx,0x45
 jb open_prior_skip
 cmp ecx,0x72
 jb open_prior_include
 cmp ecx,0x76
 jb open_prior_skip
 cmp ecx,0xff9
 jb open_prior_include
 cmp ecx,0xffd
 jb open_prior_skip
open_prior_include:
 cmp ecx,0x13c
 jb open_prior_actual
 cmp ecx,0x140
 jae open_prior_actual
 mov eax,[esi+0x163]
 cmp eax,[W+112]
 jne open_prior_actual
 movzx eax,byte ptr [W+108+ecx-0x13c]
 jmp open_prior_hash
open_prior_actual:
 movzx eax,byte ptr [esi+ecx]
open_prior_hash:
 call word_hash
open_prior_skip:
 inc ecx
 cmp ecx,0x1100
 jb open_prior_byte
 inc edi
 cmp edi,[A+28]
 jb open_prior_actor
 mov [W+104],ebx
 mov eax,1
 ret

control_unchanged:
 cmp dword ptr [A],1
 jne no
 call bound
 test eax,eax
 jz no
 mov eax,[W+4]
 mov eax,[eax+0x2eb]
 cmp eax,[W+20]
 jne no
 call fingerprint
 test eax,eax
 jz no
 mov eax,[W+72]
 cmp eax,[W+32]
 jne no
 mov eax,1
 ret

backend_cancel_body:
 cmp dword ptr [A+12],{OPEN}
 je cancel_open
 cmp dword ptr [A+12],{CLOSE}
 je cancel_close
 cmp dword ptr [A+12],{DISMISS}
 je cancel_dismiss
 call {h['cancel']:#x}
 ret
cancel_dismiss:
 call {d['cancel']:#x}
 ret
cancel_open:
 cmp dword ptr [W],2
 je poison
 cmp dword ptr [W],1
 jne no
 mov dword ptr [W],0
 jmp control_cancelled
cancel_close:
 cmp dword ptr [W],4
 je poison
 cmp dword ptr [W],3
 jne no
control_cancelled:
 mov dword ptr [A],0
 mov eax,1
 ret

request_close:
 pushfd
 pushad
 cmp dword ptr [W],4
 jne request_close_original
 cmp dword ptr [Q],4
 jne request_close_return
request_close_original:
 mov dword ptr [D+180],1
request_close_return:
 popad
 popfd
 ret

service_body:
 cmp dword ptr [W],2
 je opened_service
 cmp dword ptr [W],3
 je active_service
 cmp dword ptr [W],4
 jne no
 cmp dword ptr [Q],4
 jne no
 cmp dword ptr [M],4
 jne no
 cmp dword ptr [D+172],1
 jne service_release
 cmp dword ptr [D+176],19
 jne service_release
 cmp dword ptr [D+180],0
 jne service_release
 call request_close
service_release:
 call {l['ready']:#x}
 test eax,eax
 jz no
 mov dword ptr [W],0
 mov dword ptr [W+68],1
 inc dword ptr [W+48]
 mov eax,1
 ret
active_service:
 cmp dword ptr [W+96],0
 je arm_action_body
 # Only the original Host Dismiss callback creates this local continuation.
 # Each phase is still a complete existing authenticated agreement; no new
 # packet, remote pointer, owner write or unacknowledged native mutation.
 call action_scope
 test eax,eax
 jz no
 call {q['scope']:#x}
 test eax,eax
 jz no
 cmp dword ptr [Q+116],1
 jne no
 cmp dword ptr [Q],13
 je dismissal_cancelled
 cmp dword ptr [Q],4
 jne no
 cmp dword ptr [A],3
 jne poison
 mov eax,[W+100]
 cmp eax,[A+8]
 jne poison
 cmp dword ptr [W+96],2
 je dismissal_finished
 cmp dword ptr [A+12],1
 jne poison
 xor edi,edi
dismissal_find_host:
 cmp edi,[V+12]
 jae poison
 cmp eax,[V+128+edi*4]
 je dismissal_host
 inc edi
 jmp dismissal_find_host
dismissal_host:
 cmp dword ptr [V+192+edi*4],1
 jne poison
 mov dword ptr [W+96],2
 mov edx,{DISMISS}
 mov dword ptr [W+40],4
 mov ecx,[V+8]
 call {q['begin']:#x}
 mov dword ptr [W+40],0
 test eax,eax
 jnz no
 jmp dismissal_cancelled
dismissal_finished:
 cmp dword ptr [A+12],{DISMISS}
 jne poison
dismissal_cancelled:
 mov dword ptr [W+96],0
 jmp arm_action_body
opened_service:
 cmp dword ptr [Q],4
 jne no
 call bound
 test eax,eax
 jz poison
 call {NATURAL['active']:#x}
 test eax,eax
 jz poison
 mov dword ptr [W],3
 jmp arm_action_body

poison:
 mov dword ptr [W],14
 mov dword ptr [A],14
park:
 push 1000
 call dword ptr [0x7fc19c]
 jmp park
'''
    source+=fingerprint_source(h,l)
    for name in ('envelope','binding','action_scope','close_scope','ui_available','arm_action',
                 'backend_prepare','backend_apply','backend_cancel','service','fingerprint'):
        source+=fx_wrapper(name,name+'_body')
    return source


def record_stream_source():
    """Bounded native Entity/Actor/ESH framing; payloads remain opaque.

    Mirrors campaign_checkpoint.Reader/table framing, including UTF8 names and
    duplicate rejection. ESI/EDX/ECX are readable buffer/physical length/cursor;
    EBX is the shared accumulator. Only a unique Selected Bool is omitted from
    its hash, with count/length/cursor adjusted. The native bytes are read only.
    """
    return '''
record_stream_hash:
 pushad
 mov ebp,esp
 sub esp,52
 mov [ebp-4],esi
 lea eax,[esi+edx]
 cmp eax,esi
 jb record_stream_bad
 mov [ebp-8],eax
 cmp edx,32
 jb record_stream_bad
 cmp dword ptr [esi],0x746e653c
 jne record_stream_bad
 cmp dword ptr [esi+4],0x3e797469
 jne record_stream_bad
 cmp word ptr [esi+8],0x3200
 jne record_stream_bad
 cmp byte ptr [esi+10],0
 jne record_stream_bad
 cmp dword ptr [esi+11],5
 jne record_stream_wide
 cmp dword ptr [esi+15],0x6f746341
 jne record_stream_bad
 cmp byte ptr [esi+19],0x72
 jne record_stream_bad
 add esi,20
 jmp record_stream_table
record_stream_wide:
 cmp edx,37
 jb record_stream_bad
 cmp dword ptr [esi+11],0x80000005
 jne record_stream_bad
 cmp dword ptr [esi+15],0x00630041
 jne record_stream_bad
 cmp dword ptr [esi+19],0x006f0074
 jne record_stream_bad
 cmp word ptr [esi+23],0x0072
 jne record_stream_bad
 add esi,25
record_stream_table:
 cmp dword ptr [esi],0x6873653c
 jne record_stream_bad
 cmp dword ptr [esi+4],0x0031003e
 jne record_stream_bad
 lea eax,[esi+8]
 mov [ebp-12],eax
 mov eax,[esi+8]
 cmp eax,10000
 ja record_stream_bad
 mov [ebp-20],eax
 mov [ebp-52],eax
 add esi,12
 mov [ebp-16],esi
 mov dword ptr [ebp-24],0
 mov dword ptr [ebp-28],0
 mov dword ptr [ebp-32],0
record_stream_field:
 mov eax,[ebp-24]
 cmp eax,[ebp-20]
 jae record_stream_fields_end
 mov [ebp-36],esi
 mov eax,[ebp-8]
 sub eax,esi
 cmp eax,12
 jb record_stream_bad
 mov ecx,[esi]
 cmp ecx,4096
 ja record_stream_bad
 sub eax,12
 cmp ecx,eax
 ja record_stream_bad
 mov [ebp-40],ecx
 lea edi,[esi+4+ecx]
 mov eax,[ebp-8]
 sub eax,edi
 sub eax,8
 cmp [edi+4],eax
 ja record_stream_bad
 mov eax,[edi+4]
 lea eax,[edi+8+eax]
 mov [ebp-44],eax
 push esi
 add esi,4
 call record_name_utf8
 pop esi
 test eax,eax
 jz record_stream_bad
 # Every previous field is already bounded. Compare exact UTF8 name bytes;
 # never interpret nested/unknown payloads as additional Actor properties.
 mov edx,[ebp-16]
record_stream_unique:
 cmp edx,esi
 jae record_stream_selected
 mov ecx,[edx]
 cmp ecx,[ebp-40]
 jne record_stream_next_previous
 push esi
 push edi
 lea esi,[esi+4]
 lea edi,[edx+4]
 repe cmpsb
 pop edi
 pop esi
 je record_stream_bad
record_stream_next_previous:
 mov eax,[edx]
 lea eax,[edx+4+eax]
 mov ecx,[eax+4]
 lea edx,[eax+8+ecx]
 jmp record_stream_unique
record_stream_selected:
 cmp dword ptr [ebp-40],8
 jne record_stream_next
 cmp dword ptr [esi+4],0x656c6553
 jne record_stream_next
 cmp dword ptr [esi+8],0x64657463
 jne record_stream_next
 cmp dword ptr [ebp-28],0
 jne record_stream_bad
 cmp dword ptr [edi],1
 jne record_stream_bad
 cmp dword ptr [edi+4],1
 jne record_stream_bad
 cmp byte ptr [edi+8],1
 ja record_stream_bad
 mov [ebp-28],esi
 mov eax,[ebp-44]
 mov [ebp-32],eax
 dec dword ptr [ebp-52]
record_stream_next:
 mov esi,[ebp-44]
 inc dword ptr [ebp-24]
 jmp record_stream_field
record_stream_fields_end:
 cmp esi,[ebp-8]
 jne record_stream_bad
 mov ecx,[ebp+24]
 mov edx,[ebp+20]
 cmp ecx,edx
 ja record_stream_bad
 cmp dword ptr [ebp-28],0
 je record_stream_hash_start
 mov eax,[ebp-28]
 sub eax,[ebp-4]
 cmp ecx,eax
 jbe record_stream_cursor_ready
 add eax,21
 cmp ecx,eax
 jb record_stream_bad
 sub ecx,21
record_stream_cursor_ready:
 sub edx,21
record_stream_hash_start:
 mov eax,ecx
 call word_hash
 mov eax,edx
 call word_hash
 mov esi,[ebp-4]
record_stream_bytes:
 cmp esi,[ebp-8]
 jae record_stream_good
 cmp esi,[ebp-28]
 je record_stream_skip
 cmp esi,[ebp-12]
 je record_stream_count
 movzx eax,byte ptr [esi]
 call word_hash
 inc esi
 jmp record_stream_bytes
record_stream_count:
 mov edx,[ebp-52]
 mov ecx,4
record_stream_count_byte:
 movzx eax,dl
 call word_hash
 shr edx,8
 inc esi
 loop record_stream_count_byte
 jmp record_stream_bytes
record_stream_skip:
 mov esi,[ebp-32]
 jmp record_stream_bytes
record_stream_good:
 mov [ebp+16],ebx
 mov dword ptr [ebp+28],1
 jmp record_stream_return
record_stream_bad:
 mov dword ptr [ebp+28],0
record_stream_return:
 mov esp,ebp
 popad
 ret

# Python Reader.string uses strict UTF8. Reject overlong forms, surrogate
# codepoints, missing continuation bytes and values above Unicode10ffff.
record_name_utf8:
 push esi
 push ecx
 push edx
 push ebx
 push ebp
record_name_char:
 test ecx,ecx
 jz record_name_good
 movzx eax,byte ptr [esi]
 inc esi
 dec ecx
 cmp eax,0x80
 jb record_name_char
 cmp eax,0xc2
 jb record_name_bad
 cmp eax,0xe0
 jb record_name_two
 cmp eax,0xf0
 jb record_name_three
 cmp eax,0xf5
 jae record_name_bad
 and eax,7
 mov ebx,3
 mov ebp,0x10000
 jmp record_name_continuations
record_name_three:
 and eax,15
 mov ebx,2
 mov ebp,0x800
 jmp record_name_continuations
record_name_two:
 and eax,31
 mov ebx,1
 mov ebp,0x80
record_name_continuations:
 cmp ecx,ebx
 jb record_name_bad
 mov edx,eax
record_name_continuation:
 movzx eax,byte ptr [esi]
 cmp eax,0x80
 jb record_name_bad
 cmp eax,0xbf
 ja record_name_bad
 and eax,63
 shl edx,6
 or edx,eax
 inc esi
 dec ecx
 dec ebx
 jnz record_name_continuation
 cmp edx,ebp
 jb record_name_bad
 cmp edx,0x10ffff
 ja record_name_bad
 cmp edx,0xd800
 jb record_name_char
 cmp edx,0xdfff
 jbe record_name_bad
 jmp record_name_char
record_name_good:
 mov eax,1
 jmp record_name_return
record_name_bad:
 xor eax,eax
record_name_return:
 pop ebp
 pop ebx
 pop edx
 pop ecx
 pop esi
 ret
'''


def fingerprint_source(h,l):
    c=hire.view.cache.code()[1]
    v=hire.layout()['view']
    return f'''
# Peer hashes exclude process-local pointers. Native streams, their cursor,
# ordered status/template records, registry link/generation words, roster and
# pool semantics, RNG and the ordered retirement queue remain represented.
# Only the optional top-level native Actor.Selected Bool is canonicalized:
# native selection is local UI state. No stream or Actor byte is written.
fingerprint_body:
 call {v['prepare_view']:#x}
 test eax,eax
 jz no
 mov ebx,2166136261
 mov eax,[D+256]
 call word_hash
 mov eax,[D+260]
 call word_hash
 mov eax,[D+16]
 call word_hash
 mov eax,[W+4]
 mov [X],eax
 mov [L+8],eax
 mov eax,[eax+0x2eb]
 call word_hash
 mov eax,[X]
 mov eax,[eax+0x729]
 call word_hash
 mov eax,[X]
 mov eax,[eax+0x2f7]
 call word_hash
 movzx eax,byte ptr [0x8bdd8b]
 call word_hash
 mov eax,[V+12]
 mov [W+84],eax
 call word_hash
 xor edi,edi
hash_roster:
 cmp edi,[V+12]
 jae hash_records
 mov esi,[V+160+edi*4]
 call {h['actor_hash']:#x}
 test eax,eax
 jz no
 inc edi
 jmp hash_roster
hash_records:
 mov [W+116],ebx
 mov dword ptr [W+76],0
 mov dword ptr [W+80],0
 mov eax,[0x8bdd2c]
 mov edx,0x18d
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[0x8bdd2c]
 mov eax,[eax+0x181]
 mov [X+4],eax
 mov edx,12
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov edi,[X+4]
 mov [X+8],edi
 mov edi,[edi]
hash_record:
 cmp edi,[X+4]
 je hash_records_end
 cmp dword ptr [W+76],128
 jae no
 mov eax,edi
 mov edx,20
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[X+8]
 cmp [edi+4],eax
 jne no
 mov eax,[edi+12]
 cmp eax,3
 ja no
 call word_hash
 push edi
 mov eax,[edi+16]
 call {h['key_hash']:#x}
 pop edi
 test eax,eax
 jz no
 call unique_record
 test eax,eax
 jz no
 mov ebp,[edi+8]
 mov eax,ebp
 mov edx,20
 call {c['readable']:#x}
 test eax,eax
 jz no
 cmp dword ptr [ebp],0x7fde04
 jne no
 cmp dword ptr [ebp+4],0
 jle no
 mov esi,[ebp+12]
 cmp esi,0x10004
 jb no
 lea eax,[esi-4]
 mov edx,4
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov edx,[esi-4]
 test edx,edx
 jz no
 cmp edx,2097152
 ja no
 mov ecx,[ebp+16]
 cmp ecx,edx
 ja no
 add [W+80],edx
 jc no
 cmp dword ptr [W+80],8388608
 ja no
 mov eax,esi
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov ecx,[ebp+16]
 call record_stream_hash
 test eax,eax
 jz no
 inc dword ptr [W+76]
 mov [X+8],edi
 mov edi,[edi]
 jmp hash_record
hash_records_end:
 mov eax,[X+8]
 cmp [edi+4],eax
 jne no
 mov eax,[W+76]
 call word_hash
 mov [W+120],ebx
 mov [X+28],ebx
 call pool_hash
 test eax,eax
 jz no
 mov eax,ebx
 mov ebx,[X+28]
 call word_hash
 mov eax,[W+88]
 call word_hash
 mov eax,[X]
 mov esi,[eax+0x743]
 mov edi,[eax+0x747]
 sub edi,esi
 jbe no
 cmp edi,8192*8
 ja no
 test edi,7
 jnz no
 mov eax,[eax+0x74b]
 sub eax,esi
 cmp eax,8192*8
 ja no
 cmp eax,edi
 jb no
 test eax,7
 jnz no
 call word_hash
 mov eax,edi
 call word_hash
 mov eax,esi
 mov edx,edi
 call {c['readable']:#x}
 test eax,eax
 jz no
 shr edi,3
registry_words:
 mov eax,[esi+4]
 call word_hash
 mov eax,[X]
 mov eax,[eax+0x751]
 cmp [esi],eax
 setne al
 movzx eax,al
 call word_hash
 add esi,8
 dec edi
 jnz registry_words
 mov eax,[X]
 movzx eax,word ptr [eax+0x74f]
 call word_hash
 mov [W+124],ebx
 mov [X+28],ebx
 mov eax,[W+4]
 mov [L+8],eax
 cmp dword ptr [W],4
 je fingerprint_close_queue
 mov dword ptr [L+124],1
 mov eax,[eax+0x75d]
 mov [L+104],eax
fingerprint_close_queue:
 call {l['queue']:#x}
 mov dword ptr [L+124],0
 test eax,eax
 jz no
 mov ebx,[X+28]
 mov eax,[L+116]
 call word_hash
 mov eax,[L+108]
 call word_hash
 mov [W+72],ebx
 mov eax,1
 ret

'''+record_stream_source()+f'''

unique_record:
 pushad
 mov ebp,edi
 mov esi,[X+4]
 mov esi,[esi]
unique_previous:
 cmp esi,ebp
 je unique_good
 mov eax,[ebp+16]
 mov edi,[esi+16]
 call {h['same_key']:#x}
 test eax,eax
 jnz unique_bad
 mov esi,[esi]
 jmp unique_previous
unique_good:
 cmp dword ptr [ebp+12],0
 jne unique_return
 xor ecx,ecx
record_active_collision:
 cmp ecx,[V+12]
 jae unique_return
 mov eax,[ebp+16]
 mov edi,[V+160+ecx*4]
 mov edi,[edi+0x199]
 call {h['same_key']:#x}
 test eax,eax
 jnz unique_bad
 inc ecx
 jmp record_active_collision
unique_return:
 mov dword ptr [esp+28],1
 popad
 ret
unique_bad:
 mov dword ptr [esp+28],0
 popad
 ret

pool_hash:
 mov ebx,2166136261
 mov dword ptr [W+88],0
 cmp dword ptr [V],2
 jne pool_empty
 mov eax,[V+8]
 mov edx,0x160
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[V+8]
 cmp dword ptr [eax],0x808bc0
 jne no
 mov edi,[eax+0x102]
 mov ebp,[eax+0x106]
 sub ebp,edi
 cmp ebp,128*4
 ja no
 test ebp,3
 jnz no
 mov eax,edi
 mov edx,ebp
 test edx,edx
 jz pool_good
 call {c['readable']:#x}
 test eax,eax
 jz no
 add ebp,edi
pool_actor:
 cmp edi,ebp
 jae pool_good
 mov esi,[edi]
 mov eax,esi
 mov edx,0x1100
 call {c['readable']:#x}
 test eax,eax
 jz no
 cmp dword ptr [esi],0x80c1d0
 jne no
 cmp byte ptr [esi+0x141],0
 jne no
 mov eax,[esi+0x146]
 push edi
 push ebp
 call {l['entity']:#x}
 pop ebp
 pop edi
 cmp eax,esi
 jne no
 mov eax,[V+8]
 mov eax,[eax+0x102]
pool_unique:
 cmp eax,edi
 jae pool_distinct
 mov edx,[eax]
 mov edx,[edx+0x146]
 cmp edx,[esi+0x146]
 je no
 add eax,4
 jmp pool_unique
pool_distinct:
 xor ecx,ecx
pool_not_party:
 cmp ecx,[V+12]
 jae pool_not_party_done
 mov eax,[V+128+ecx*4]
 cmp eax,[esi+0x146]
 je no
 inc ecx
 jmp pool_not_party
pool_not_party_done:
 call {h['actor_hash']:#x}
 test eax,eax
 jz no
 inc dword ptr [W+88]
 add edi,4
 jmp pool_actor
pool_empty:
 cmp dword ptr [V],0
 jne no
pool_good:
 mov eax,1
 ret
word_hash:
 xor ebx,eax
 imul ebx,ebx,16777619
 ret
'''


@lru_cache(maxsize=2)
def helpers(tick_target=PARENT_TICK_TARGET):
    if type(tick_target)is not int or tick_target!=PARENT_TICK_TARGET:
        raise ValueError('Exact complete inherited normal tick chain required')
    # Fixed page addresses make external CALL/JMP extents stable. First bind
    # the normal helper labels, then reproduce every caller at final targets.
    names=('envelope','binding','action_scope','close_scope','pool_hash','arm_action','fingerprint')
    provisional={name:ADDRESS for name in names}
    dummy_h={name:hire.ADDRESS for name in ('actor_hash','key_hash','same_key','prior_bytes',
                                           'prepare','apply','cancel','enable','hire')}
    dummy_q={name:Q_ADDRESS for name in ('scope','begin','available')}
    dummy_l={name:cleanup.ADDRESS for name in ('mode','ready','queue','entity')}
    dummy_d={name:DISMISS_ADDRESS for name in ('prepare','apply','cancel')}
    _,initial=assemble(runtime_source(dummy_q,dummy_h,dummy_l,dummy_d,tick_target),ADDRESS,'request')
    provisional.update({name:initial[name]for name in names})

    def compile_bound(w):
        sources={}
        sources['constructor']=(constructor.ADDRESS,'construct',constructor_source())
        sources['growth']=(growth.ADDRESS,'prepare',growth_source(w))
        sources['hire']=(hire.ADDRESS,'hire',hire_source(w))
        sources['cleanup']=(cleanup.ADDRESS,'mode',cleanup_source(w))
        sources['protocol']=(Q_ADDRESS,'begin',protocol_source(w))
        built={name:assemble(text,address,entry)for name,(address,entry,text)in sources.items()}
        text=dismissal.source(w,built['hire'][1])
        sources['dismiss']=(DISMISS_ADDRESS,'prepare',text)
        built['dismiss']=assemble(text,DISMISS_ADDRESS,'prepare')
        text=runtime_source(built['protocol'][1],built['hire'][1],built['cleanup'][1],built['dismiss'][1],tick_target)
        sources['workflow']=(ADDRESS,'request',text)
        built['workflow']=assemble(text,ADDRESS,'request')
        sources['compact']=(compact.ADDRESS,'prepare',compact.source())
        built['compact']=compact.code()
        return built,sources

    built,sources=compile_bound(provisional)
    final={name:built['workflow'][1][name]for name in names}
    if final!=provisional:raise ValueError('Normal workflow external binding changed instruction layout')
    for name,(machine,_)in built.items():
        cap=4096 if name in ('constructor','growth','compact')else 8192
        if len(machine)>cap:raise ValueError('Bounded normal workflow helper exceeded: '+name)
    return built,sources


def position(raw,address):
    for section in pe.sections(raw):
        if section.address<=address<section.address+section.raw_size:
            return section.raw+address-section.address
    raise ValueError('Mapped original hook required')


def inherited_tick(raw):
    """Bind the complete accepted parent router before replacing its entry."""
    site=hire.view.TICK;at=position(raw,site);before=raw[at:at+6]
    if len(before)!=6 or before[0]!=0xe9 or before[5]!=0x90:
        raise ValueError('Complete inherited native tick router required')
    target=site+5+struct.unpack_from('<i',before,1)[0]
    if target!=PARENT_TICK_TARGET:
        raise ValueError('Exact cinematic/Alt inherited tick predecessor required')
    return target


def transform(raw):
    """Pure normal3e composition. The caller owns review, output and promotion."""
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact normal integrated parent required')
    growth.verify_source(raw)
    button=position(raw,0x4d5010)
    if (raw[button:button+7]!=bytes.fromhex('6aff6822eb7c00')or
            raw[button+0x1b4:button+0x1b7]!=bytes.fromhex('c20400')):
        raise ValueError('Exact original Dismiss button SEH/RET4 required')
    status=position(raw,0x4d6c42)
    if raw[status:status+5]!=bytes.fromhex('68a8de8900'):
        raise ValueError('Exact original dismissal add-status argument required')
    tick_target=inherited_tick(raw)
    built,sources=helpers(tick_target)
    sections=pe.sections(raw);last=sections[-1]
    _,opt,table=pe.pe._headers(raw)
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.raw_size!=last.size
            or last.address+last.size!=constructor.ADDRESS or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=constructor.ADDRESS-pe.BASE):
        raise ValueError('Exact normal RX tail required')
    state=next(s for s in sections if s.address==hire.view.DATA)
    if (state.flags!=0xc0000040 or state.size!=0x8000 or state.raw_size!=4096
            or DATA!=0xd13300 or DATA+256!=0xd13400):
        raise ValueError('Exact existing normal RW reservation required')
    out=bytearray(raw)
    order=('constructor','growth','hire','cleanup','workflow','protocol','dismiss','compact')
    extent=constructor.ADDRESS
    inventory=[]
    for name in order:
        address,entry,text=sources[name]
        if address!=extent:raise ValueError('Contiguous normal helper layout required: '+name)
        machine,labels=built[name]
        amount=4096 if name in ('constructor','growth','compact')else 8192
        out+=machine+bytes(amount-len(machine));extent+=amount
        inventory.append(dict(name=name,address=address,bytes=len(machine),span=amount,
            source_sha256=pe.sha(text.encode()),machine_sha256=pe.sha(machine),entry=entry,labels=labels))
    index=table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,index+field,last.size+len(out)-len(raw))
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+len(out)-len(raw))
    struct.pack_into('<I',out,opt+56,extent-pe.BASE)
    p,g,h,l,w,q,d=(built[x][1]for x in ('constructor','growth','hire','cleanup','workflow','protocol','dismiss'))
    old=hire.layout();a=old['action'][1];oldq=old['protocol'][1]
    hooks=[]
    def hook(at,size,target,opcode=0xe9,label=''):
        at_file=position(raw,at);before=raw[at_file:at_file+size]
        out[at_file:at_file+size]=bytes([opcode])+struct.pack('<i',target-at-5)+b'\x90'*(size-5)
        hooks.append(dict(address=at,bytes=size,router=target,opcode=opcode,label=label,
                          previous_bytes=before.hex()))
    for at,size,target,opcode,label in (
            (constructor.CONSTRUCT,6,p['construct'],0xe9,'normal_constructor_frame'),
            (constructor.SELECTION,6,p['selection'],0xe9,'normal_constructor_selection'),
            (0x4d0110,11,w['request'],0xe9,'normal_original_recruit_request'),
            (0x471ad0,7,w['mode'],0xe9,'normal_lease_mode'),
            (0x4782a0,6,w['eligibility'],0xe9,'normal_lease_save'),
            (0x482180,6,w['callback'],0xe9,'normal_lease_save_callback'),
            (0x6a1600,7,w['writer'],0xe9,'normal_lease_physical_writer'),
            (hire.view.TICK,6,w['tick'],0xe9,'normal_lease_service'),
            (hire.HIRE,7,w['hire_request'],0xe9,'normal_repeat_hire'),
            (hire.ENABLE,5,w['enable'],0xe8,'normal_host_hire_availability'),
            (hire.PLAYER,5,h['player'],0xe8,'normal_hire_real_host'),
            (hire.SELECT,5,h['selected'],0xe8,'normal_agreed_reserve_selection'),
            (cleanup.CLEANUP,6,l['cleanup'],0xe9,'normal_stock_cleanup'),
            (cleanup.RESOLVER,5,l['resolver'],0xe8,'normal_cleanup_real_controllers'),
            (cleanup.DESTROY,6,l['destroy'],0xe9,'normal_real_destructor'),
            (0x4d6980,7,w['dismiss_request'],0xe9,'normal_host_dismiss'),
            (0x4d5010,7,w['dismiss_button'],0xe9,'normal_host_dismiss_button'),
            (0x4d5e1c,5,w['disable_dismiss'],0xe8,'normal_host_dismiss_availability'),
            (0x4d69a6,5,d['player'],0xe8,'normal_dismiss_real_owner'),
            (0x4d69cb,5,d['index'],0xe8,'normal_dismiss_native_owner_index'),
            (0x4d6c42,5,d['status'],0xe9,'normal_dismiss_casualty_status'),
            (hire.protocol.CALLBACK,12,q['callback'],0xe9,'normal_agreement_callback'),
            (hire.protocol.RECEIVE,7,q['receive'],0xe9,'normal_agreement_receive'),
            (hire.protocol.SERVER_CHAT,5,q['server_chat'],0xe8,'normal_agreement_server')):
        hook(at,size,target,opcode,label)
    for name,size in (('scope',7),('begin',8),('available',7)):
        hook(oldq[name],size,q[name],label='normal_agreement_'+name)
    for name,size in (('prepare',10),('apply',10),('cancel',9)):
        hook(a[name],size,w['backend_'+name],label='normal_backend_'+name)
    # Keep the original finish_window path, deferring only its existing close
    # request until the same agreement has finished on both native windows.
    close_request=0x15e2724
    expected=bytes.fromhex('c705b450a40001000000')
    if raw[position(raw,close_request):position(raw,close_request)+10]!=expected:
        raise ValueError('Exact original natural close request required')
    hook(close_request,10,w['request_close'],0xe8,'normal_agreement_before_shared_close')
    return bytes(out),dict(parent_sha256=pe.sha(raw),executable_sha256=pe.sha(out),
        helpers=inventory,hooks=hooks,lease_data=DATA,
        inherited_tick=dict(site=hire.view.TICK,target=tick_target,
            forward=built['workflow'][1]['tick_forward']),
        fields={name:DATA+4*i for i,name in enumerate(FIELDS)},
        limits='UNINSTALLED normal source candidate. Original UI/transport only. '
               'Independent source gates and native repeat/reopen/dismiss/Save/Load/import '
               'acceptance required; no publication or release authority.')


def snapshot(mem):
    """Owning-supervisor reads of this layout; no calls, writes or authority."""
    raw=mem.read(DATA,4*len(FIELDS))
    result={name:struct.unpack_from('<I',raw,i*4)[0]for i,name in enumerate(FIELDS)}

    class CleanupTelemetry:
        # The normal image moves these two diagnostic blocks to make room for
        # six Actor rows. Reuse the accepted reader without changing its file
        # or interpreting rows four/five as GUI lifecycle observations.
        def read(self,address,count):
            if (address,count)in((cleanup.DATA+512,108),(cleanup.DATA+620,16)):
                address+=128
            return mem.read(address,count)
        def u32(self,address):
            return mem.u32(address)
        def __getattr__(self,name):
            return getattr(mem,name)

    result['cleanup']=cleanup.snapshot(CleanupTelemetry())
    count=result['cleanup']['actor_count']
    result['placement_loner_rows']=[]
    if 0<count<=6:
        rows=mem.read(cleanup.DATA+256,count*64)
        result['placement_loner_rows']=[dict(full_id=struct.unpack_from('<I',rows,i*64)[0],
            was_unplaced=struct.unpack_from('<I',rows,i*64+44)[0],
            captured_loner=struct.unpack_from('<I',rows,i*64+48)[0],
            captured_active=struct.unpack_from('<I',rows,i*64+52)[0])for i in range(count)]
    if mem.u32(hire.view.DATA)==2:
        result['constructor']=constructor.snapshot(mem)
    else:
        # Constructor retains the former screen pointer after real deletion.
        # Read its receipts only; never follow a screen the view has retired.
        state=mem.read(constructor.DATA,constructor.STATE_BYTES)
        result['constructor']={name:struct.unpack_from('<I',state,4*i)[0]
                               for i,name in enumerate(constructor.FIELDS)}
    # Dismissal deliberately shares the serialized hire backend storage; its
    # words must not be mislabeled as a hire receipt during that operation.
    result['backend_words']=list(struct.unpack('<64I',mem.read(hire.DATA,256)))
    # Words that gate the Recruit/Dismiss/assignment controls without moving any counter when they refuse:
    # protocol state (Host-role word at +116), action state, and the bounded view state with its row arrays.
    result['gate_words']=dict(protocol=list(struct.unpack('<40I',mem.read(hire.protocol.DATA,160))),
        action=list(struct.unpack('<16I',mem.read(hire.action.DATA,64))),
        view=list(struct.unpack('<54I',mem.read(hire.view.DATA,216))),
        natural=list(struct.unpack('<22I',mem.read(natural.DATA,88))),
        # The assignment cache the hire gate ``canonical`` compares with the live view (count at +12, 20-byte rows from +128):
        # with these, view-versus-cache agreement is computable offline from the log.
        cache=list(struct.unpack('<64I',mem.read(hire.view.cache.DATA,256))))
    # Inputs of the stillness predicate that gates hire/assignment (quiet_components): per view soldier the order-list
    # words (+0x1062, +0x1066) and the animation state name (+0xf8e). Read-only, bounded, failures recorded as gaps.
    rows=[]
    count=min(result['gate_words']['view'][3],6)
    for i in range(count):
        pointer=result['gate_words']['view'][40+i]            # V+160+4*i
        if not 0x10000<=pointer<0x7ff00000:
            rows.append(dict(index=i,pointer=pointer,gap='no actor pointer'));continue
        try:
            rows.append(dict(index=i,pointer=pointer,orders=mem.u32(pointer+0x1062),order_state=mem.u32(pointer+0x1066),
                animation=mem.read(pointer+0xf8e,16).split(b'\0')[0].decode('latin1')))
        except (OSError,ValueError)as error:rows.append(dict(index=i,pointer=pointer,gap=str(error)[:80]))
    result['gate_words']['quiet_inputs']=rows
    result['growth_words']=list(struct.unpack('<16I',mem.read(growth.DATA,64)))
    result['operation_names']={OPEN:'open',CLOSE:'close',DISMISS:'dismiss',
                               1:'assignment-or-hire',38:'assignment'}
    result['limits']='Read-only asynchronous normal-workflow observation; no native acceptance.'
    return result
