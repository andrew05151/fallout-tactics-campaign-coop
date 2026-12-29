"""UNINSTALLED private one-shot stock append hire through existing agreement.

The caller must first qualify BOTH constructed original views and complete held
input equality. No new readiness discovery, wire format, transport or UI exists.
Mode/Save locks inherited from the accepted constructor remain permanent. This
experiment ends with disposable-process termination while held, never cleanup,
release, persistence, publication or player-build acceptance.
"""
from functools import lru_cache
import struct

from tools import campaign_recruits_reserves_probe as reserves
from tools import campaign_recruits_cache_append as growth
from tools import campaign_recruits_natural_assignment as composition
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble
from tools.campaign_runtime_freeport import fx_wrapper

SOURCE_SHA = '3413ee675052c1f4e1b509619bbd4e83b474125b7a9455b758b720f795bcfb8a'
ADDRESS, DATA, STATE_BYTES = 0x15f0000, 0xd12900, 256
action, protocol, view = composition.action, composition.protocol, composition.view
HIRE, ENABLE, PLAYER, SELECT = 0x4d6da0, 0x4d4f64, 0x4d6dc8, 0x4d6df0
FIELDS = ('state','armed','world','screen','target_id','target_actor','pool_index',
          'pool_count','host_player','host_count','tick','pre_hash','post_hash',
          'pool_pre','pool_expected','records_pre','records_expected','record',
          'target_hash','prior_local_hash','rng_seed','seconds_bits','rng_selector',
          'scratch_rng','native_active','attempts','completed','refusals','error')
# Persisted across pre-mutation cancel; no extra buffer or owning snapshot.
DIAGNOSTICS = {'last_refusal_stage':188, 'observed_prior_hash':196,
               'observed_fingerprint':200, 'cancellations':208}
GUARD_STAGES = {1:'prepare request/boundary',2:'prepare active cache census/quiet',
                3:'prepare reserve/record/RNG inputs',
                61:'post-native prior Actor bytes',62:'post-native inputs',
                63:'post-native canonical remaining pool',64:'post-native campaign records',
                65:'post-native append-cache commit',
                7:'post-cache prior Actor bytes',8:'post-cache view refresh',
                40:'apply arguments/state',41:'apply common boundary',
                42:'apply reserve/record/RNG inputs',43:'apply complete prior Actor bytes',
                44:'apply listed Actor fields/cache indices',45:'apply normalized fingerprint',
                46:'apply quiet components',47:'append-cache prepare'}
NATIVE_HIRE_SHA = '075c63e4cdf4da7c0db2b4206980cbde303bd91c66ea4ec733a419703b531c90'


def layout():
    """Reproduce accepted relocated labels, without installing any source."""
    with pe.capture() as sources:
        action.code.cache_clear()
        action.code(0x15dd807)
        protocol.code(0x180000,0x180100,old_callback=0x180200,old_server=0x180300)
    result = {}
    for name,old,new,entry in (('action',action.ADDRESS,composition.ACTION,'prepare'),
                             ('protocol',protocol.ADDRESS,composition.WIRE,'begin')):
        source = next(s for s in sources if s.address == old)
        machine, labels = assemble(composition.source_at(source.text),new,entry)
        result[name] = (machine,labels)
    result['view'] = view.code(0x180000,survivor_view=True)[1]
    return result


@lru_cache(maxsize=2)
def code():
    parts = layout()
    a, q, v = parts['action'][1], parts['protocol'][1], parts['view']
    c = view.cache.code()[1]
    g = growth.code()[1]
    # The copied prologues are complete instructions; their conditional branches
    # remain in the original body. Active assignments retain original behavior.
    original = {name:parts['action'][0][a[name]-composition.ACTION:a[name]-composition.ACTION+size]
                for name,size in (('prepare',10),('apply',10),('cancel',9))}
    source = f'''.intel_syntax noprefix
.section .text,"ax"
.global hire,enable,player,selected,prepare,apply,cancel
.equ H,{DATA:#x}
.equ P,{reserves.DATA:#x}
.equ V,{view.DATA:#x}
.equ A,{action.DATA:#x}
.equ Q,{protocol.DATA:#x}
.equ D,{reserves.STORY:#x}

hire:
 pushfd
 pushad
 cmp dword ptr [V],2
 jne hire_old
 cmp ecx,[V+8]
 jne hire_old
 # An occupied slot is a replacement, outside this experiment.
 mov eax,[esp+40]
 cmp eax,[V+12]
 jb hire_no
 cmp eax,6
 jae hire_no
 cmp dword ptr [H],0
 jne hire_no
 cmp dword ptr [H+4],1
 jne hire_no
 call host
 test eax,eax
 jz hire_no
 mov ecx,[V+8]
 mov ecx,[ecx+0xfa]
 call 0x6cde70
 mov esi,[V+8]
 mov edx,[esi+0x106]
 mov esi,[esi+0x102]
 sub edx,esi
 jbe hire_no
 cmp edx,128*4
 ja hire_no
 test edx,3
 jnz hire_no
 mov [H+124],eax
 mov eax,edx
 shr eax,2
 cmp [H+124],eax
 jae hire_no
 mov eax,esi
 call {c['readable']:#x}
 test eax,eax
 jz hire_no
 mov eax,[H+124]
 mov eax,[esi+eax*4]
 mov edx,0x1100
 call {c['readable']:#x}
 test eax,eax
 jz hire_no
 mov ecx,[V+8]
 mov esi,[ecx+0x102]
 mov eax,[H+124]
 mov esi,[esi+eax*4]
 mov eax,[esi+0x146]
 mov edx,1
 call begin_safe
 test eax,eax
 jnz hire_return
hire_no:
 inc dword ptr [H+108]
hire_return:
 popad
 popfd
 ret 4
hire_old:
 popad
 popfd
 jmp old_hire

# Preserve the ORIGINAL computed availability boolean/count-cap for Host.
# Guest is disabled, including while a native hire refresh is running.
enable:
 pushfd
 pushad
 cmp dword ptr [V],2
 jne enable_old
 cmp esi,[V+8]
 jne enable_old
 call host
 test eax,eax
 jz enable_no
 cmp dword ptr [H],0
 jne enable_no
 cmp dword ptr [H+4],1
 jne enable_no
 jmp enable_return
enable_no:
 mov dword ptr [esp+40],0
enable_return:
 popad
 popfd
 jmp 0x6d1350
enable_old:
 popad
 popfd
 jmp old_enable

# Only these exact CALL sites in the qualified original native apply can
# substitute Host Player and agreed pool index. Guest UI selection is irrelevant.
player:
 pushfd
 cmp dword ptr [H+96],1
 jne player_old
 cmp dword ptr [H],2
 jne player_old
 cmp dword ptr [esp+4],0x4d6dcd
 jne player_old
 mov eax,[H+32]
 popfd
 ret
player_old:
 popfd
 jmp 0x65af20
selected:
 pushfd
 cmp dword ptr [H+96],1
 jne selected_old
 cmp dword ptr [H],2
 jne selected_old
 cmp dword ptr [esp+4],0x4d6df5
 jne selected_old
 mov eax,[H+24]
 popfd
 ret
selected_old:
 popfd
 jmp 0x6cde70

prepare:
 pushfd
 pushad
 # A current active-ID request always follows the accepted backend unchanged.
 mov ecx,[V+12]
 cmp ecx,6
 ja prepare_new
 xor ebx,ebx
classify:
 cmp ebx,ecx
 jae prepare_new
 cmp eax,[V+128+ebx*4]
 je prepare_old
 inc ebx
 jmp classify
prepare_old:
 popad
 popfd
 jmp original_prepare
prepare_new:
 popad
 popfd
 jmp reserve_prepare
apply:
 pushfd
 cmp dword ptr [H],1
 je apply_new
 cmp dword ptr [H],2
 je apply_park
 cmp dword ptr [H],14
 je apply_park
 popfd
 jmp original_apply
apply_new:
 popfd
 jmp reserve_apply
apply_park:
 popfd
 jmp poisoned
cancel:
 pushfd
 cmp dword ptr [H],1
 je cancel_new
 cmp dword ptr [H],2
 je cancel_park
 cmp dword ptr [H],14
 je cancel_park
 popfd
 jmp original_cancel
cancel_new:
 mov dword ptr [H],0
 mov dword ptr [H+112],0
 inc dword ptr [H+208]
 mov dword ptr [A],0
 popfd
 mov eax,1
 ret
cancel_park:
 popfd
 jmp poisoned

reserve_prepare_body:
 # FX wrapper's ECX points at saved GP registers, as in cache_append API.
 mov eax,[ecx+28]
 mov edx,[ecx+20]
 mov ecx,[ecx+24]
 cmp dword ptr [H],0
 jne no
 mov dword ptr [H+112],1
 cmp dword ptr [H+4],1
 jne no
 cmp edx,1
 jne no
 cmp dword ptr [A],1
 je no
 cmp dword ptr [A],2
 je no
 cmp dword ptr [A],14
 je no
 mov [H+8],ecx
 mov [H+16],eax
 mov [A+4],ecx
 mov [A+8],eax
 mov dword ptr [A+12],1
 mov eax,[ecx+0x2eb]
 mov [H+40],eax
 mov [A+16],eax
 mov eax,[V+8]
 mov [H+12],eax
 call boundary
 test eax,eax
 jz refused
 mov dword ptr [H+112],2
 mov ecx,[H+8]
 call {c['prepare']:#x}
 test eax,eax
 jz refused
 call canonical
 test eax,eax
 jz cancel_refused
 call {a['quiet_components']:#x}
 test eax,eax
 jz cancel_refused
 call {a['snapshot']:#x}
 call {c['cancel']:#x}
 mov dword ptr [H+112],3
 mov dword ptr [H+120],0
 call inputs
 test eax,eax
 jz refused
 mov eax,[H+172]
 mov [H+52],eax
 mov eax,[H+176]
 mov [H+56],eax
 mov eax,[H+180]
 mov [H+60],eax
 mov eax,[H+184]
 mov [H+64],eax
 call fingerprint
 mov eax,[A+32]
 mov [H+44],eax
 call prior_bytes
 mov [H+76],eax
 mov dword ptr [A],1
 mov dword ptr [H],1
 mov dword ptr [H+112],0
 inc dword ptr [H+100]
 mov eax,1
 ret
cancel_refused:
 call {c['cancel']:#x}
refused:
 mov eax,[H+112]
 mov [H+188],eax
 mov dword ptr [A],13
 inc dword ptr [H+108]
no:
 xor eax,eax
 ret

reserve_apply_body:
 mov dword ptr [H+112],40
 mov eax,[ecx+24]
 cmp eax,[H+8]
 jne refused
 cmp dword ptr [A],1
 jne refused
 mov eax,[A+8]
 cmp eax,[H+16]
 jne refused
 mov dword ptr [H+112],41
 call boundary
 test eax,eax
 jz refused
 mov dword ptr [H+112],42
 mov dword ptr [H+120],0
 call inputs
 test eax,eax
 jz refused
 mov dword ptr [H+112],43
 call prior_bytes
 mov [H+196],eax
 cmp eax,[H+76]
 jne refused
 mov dword ptr [H+112],44
 xor edx,edx
 call {a['unchanged']:#x}
 test eax,eax
 jz refused
 mov dword ptr [H+112],45
 # unchanged compares A+256 snapshots, never A+32. Rebuild the base hash
 # before folding reserve inputs; its earlier folded value is not a guard.
 call {a['snapshot']:#x}
 call fingerprint
 mov eax,[A+32]
 mov [H+200],eax
 cmp eax,[H+44]
 jne refused
 mov dword ptr [H+112],46
 call {a['quiet_components']:#x}
 test eax,eax
 jz refused
 mov dword ptr [H+112],47
 mov ecx,[H+8]
 call {g['prepare']:#x}
 test eax,eax
 jz refused
 # From here every failure remains held; neither cancel nor retry is safe.
 mov dword ptr [H],2
 mov dword ptr [A],2
 mov dword ptr [H+96],1
 mov ecx,[H+12]
 push dword ptr [H+36]
 call native_hire
 mov dword ptr [H+96],0
 mov dword ptr [H+112],61
 call prior_bytes
 cmp eax,[H+76]
 jne poisoned
 mov dword ptr [H+112],62
 mov dword ptr [H+120],1
 call inputs
 test eax,eax
 jz poisoned
 mov dword ptr [H+112],63
 mov eax,[H+176]
 cmp eax,[H+56]
 jne poisoned
 mov dword ptr [H+112],64
 mov eax,[H+180]
 cmp eax,[H+64]
 jne poisoned
 mov dword ptr [H+112],65
 mov ecx,[H+8]
 call {g['commit']:#x}
 test eax,eax
 jz poisoned
 mov dword ptr [H+112],7
 call prior_bytes
 cmp eax,[H+76]
 jne poisoned
 # Accepted view builder validates union and keeps Mick in canonical slot0.
 mov dword ptr [H+112],8
 call {v['prepare_view']:#x}
 test eax,eax
 jz poisoned
 mov eax,[H+28]
 dec eax
 mov edx,[H+12]
 mov ecx,[edx+0x106]
 sub ecx,[edx+0x102]
 shr ecx,2
 cmp ecx,eax
 jne poisoned
 mov eax,[A+28]
 inc eax
 cmp eax,[V+12]
 jne poisoned
 mov [A+28],eax
 mov ecx,[H+12]
 call 0x4d51d0
 # The second native refresh can reorder equal rank keys again. Publish the
 # actual final order, and recheck exact remaining membership/state after it.
 call final_pool
 test eax,eax
 jz poisoned
 call {a['snapshot']:#x}
 call fingerprint
 mov eax,[A+32]
 mov [H+48],eax
 mov dword ptr [A],3
 mov dword ptr [H],3
 mov dword ptr [H+112],0
 inc dword ptr [A+40]
 inc dword ptr [H+104]
 mov dword ptr [H+4],0
 mov eax,1
 ret
poisoned:
 mov dword ptr [H],14
 mov dword ptr [A],14
 mov dword ptr [H+96],0
parked:
 push 1000
 call dword ptr [0x7fc19c]
 jmp parked

host_body:
 call {q['scope']:#x}
 test eax,eax
 jz no
 cmp dword ptr [Q+116],1
 jne no
 mov eax,1
 ret
begin_safe_body:
 mov eax,[ecx+28]
 mov edx,[ecx+20]
 mov ecx,[ecx+24]
 call {q['begin']:#x}
 ret

boundary:
 mov ecx,[H+8]
 call {q['scope']:#x}
 test eax,eax
 jz no
 cmp dword ptr [P+4],1
 jne no
 cmp dword ptr [P+8],4
 jne no
 cmp dword ptr [P+20],1
 jne no
 mov eax,[H+8]
 cmp eax,[P+24]
 jne no
 mov edx,[H+12]
 cmp edx,[P+28]
 jne no
 cmp edx,[V+8]
 jne no
 mov eax,[eax+0x2eb]
 cmp eax,[H+40]
 jne no
 cmp dword ptr [D],2
 jne no
 cmp dword ptr [D+88],1
 jne no
 cmp dword ptr [D+176],19
 jne no
 cmp dword ptr [D+196],19
 jne no
 cmp dword ptr [D+180],0
 jne no
 cmp dword ptr [D+184],1
 jne no
 mov eax,[V+12]
 test eax,eax
 jz no
 cmp eax,5
 ja no
 mov eax,1
 ret

# The accepted cache census supplies exact controller/registry/union checks.
canonical:
 mov eax,[V+12]
 cmp eax,[{view.cache.DATA+12:#x}]
 jne no
 mov [A+28],eax
 xor ebx,ebx
canonical_next:
 mov eax,[V+128+ebx*4]
 cmp eax,[H+16]
 je no
 xor edi,edi
canonical_duplicate:
 cmp edi,ebx
 jae canonical_search
 cmp eax,[V+128+edi*4]
 je no
 inc edi
 jmp canonical_duplicate
canonical_search:
 xor edi,edi
canonical_find:
 cmp edi,[A+28]
 jae no
 imul edx,edi,20
 cmp eax,[{view.cache.DATA+128:#x}+edx]
 je canonical_found
 inc edi
 jmp canonical_find
canonical_found:
 mov eax,[{view.cache.DATA+132:#x}+edx]
 cmp eax,[V+160+ebx*4]
 jne no
 mov eax,[{view.cache.DATA+140:#x}+edx]
 cmp eax,[V+192+ebx*4]
 jne no
 inc ebx
 cmp ebx,[A+28]
 jb canonical_next
 mov eax,1
 ret

# Normalized input fingerprint uses only IDs, listed character state, the four
# established attribute tables, original template text/status and held RNG.
# Local pointers are validated separately and never enter the wire hash.
inputs:
 call boundary
 test eax,eax
 jz no
 mov esi,[H+12]
 mov edi,[esi+0x102]
 mov ebp,[esi+0x106]
 mov edx,[esi+0x10a]
 cmp edi,0x10000
 jb no
 cmp ebp,edi
 jbe no
 cmp edx,ebp
 jb no
 sub edx,edi
 cmp edx,128*4
 ja no
 test edx,3
 jnz no
 mov eax,ebp
 sub eax,edi
 test eax,3
 jnz no
 shr eax,2
 cmp dword ptr [H],0
 jne pool_count_known
 mov [H+28],eax
 jmp pool_count_ok
pool_count_known:
 mov edx,[H+28]
 sub edx,[H+120]
 cmp eax,edx
 jne no
pool_count_ok:
 mov eax,edi
 mov edx,ebp
 sub edx,edi
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov [H+128],edi
 mov [H+132],ebp
 mov dword ptr [H+140],0
 mov dword ptr [H+144],0
 # Resolve the agreed target through its current registry generation.
 mov eax,[H+8]
 mov esi,[eax+0x743]
 mov edx,[eax+0x747]
 sub edx,esi
 jbe no
 cmp edx,8192*8
 ja no
 test edx,7
 jnz no
 mov eax,esi
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[H+16]
 shr eax,16
 test eax,eax
 jz no
 shr edx,3
 cmp eax,edx
 jae no
 mov ecx,[H+16]
 cmp word ptr [esi+eax*8+6],cx
 jne no
 cmp word ptr [esi+eax*8+4],0
 jne no
 mov esi,[esi+eax*8]
 mov eax,esi
 mov edx,0x1100
 call {c['readable']:#x}
 test eax,eax
 jz no
 cmp dword ptr [esi],0x80c1d0
 jne no
 mov eax,[H+16]
 cmp [esi+0x146],eax
 jne no
 shr eax,16
 cmp word ptr [esi+4],ax
 jne no
 cmp dword ptr [esi+0x163],1
 jne no
 cmp dword ptr [esi+0x281],0
 jle no
 mov [H+20],esi
 mov [A+24],esi
 mov eax,[esi+0x199]
 mov [H+148],eax
 # Distinct IDs are insufficient when an active template already represents
 # this campaign character. Refuse a reserve/active template collision too.
 xor edi,edi
active_template:
 mov eax,[V+160+edi*4]
 mov eax,[eax+0x199]
 push edi
 mov edi,[H+148]
 call same_key
 pop edi
 test eax,eax
 jnz no
 inc edi
 cmp edi,[A+28]
 jb active_template
 mov ebx,2166136261
 call actor_hash
 test eax,eax
 jz no
 cmp dword ptr [H],0
 jne target_known
 mov [H+72],ebx
 jmp target_ok
target_known:
 cmp ebx,[H+72]
 jne no
target_ok:
 mov dword ptr [H+172],2166136261
 mov dword ptr [H+176],2166136261
 mov edi,[H+128]
pool_loop:
 cmp edi,[H+132]
 jae pool_done
 mov esi,[edi]
 mov eax,esi
 mov edx,0x1100
 call {c['readable']:#x}
 test eax,eax
 jz no
 cmp dword ptr [esi],0x80c1d0
 jne no
 mov eax,[esi+0x146]
 cmp eax,[H+16]
 jne pool_other
 inc dword ptr [H+140]
 mov eax,edi
 sub eax,[H+128]
 shr eax,2
 cmp dword ptr [H],0
 jne index_known
 mov [H+24],eax
index_known:
 cmp eax,[H+24]
 jne no
 jmp pool_hash
pool_other:
 push edi
 mov eax,[esi+0x199]
 mov edi,[H+148]
 call same_key
 pop edi
 test eax,eax
 jnz no
pool_hash:
 mov ebx,[H+172]
 call actor_hash
 test eax,eax
 jz no
 mov [H+172],ebx
 add edi,4
 jmp pool_loop
pool_done:
 mov eax,1
 sub eax,[H+120]
 cmp eax,[H+140]
 jne no
 # Original refresh4d51d0 sorts by alive/rank with no tie-break; native
 # partition4d9980 can swap equal keys. Keep precommit order/target-index
 # checks, but preserve the remaining membership/state in FullID order.
 call canonical_pool
 test eax,eax
 jz no
 mov [H+176],ebx
 mov eax,[H+8]
 mov eax,[eax+0x733]
 add eax,349
 cmp dword ptr [H],0
 jne host_known
 mov [H+32],eax
 mov edx,[eax+0x4f]
 mov [H+36],edx
host_known:
 cmp eax,[H+32]
 jne no
 mov edx,[H+36]
 add edx,[H+120]
 cmp [eax+0x4f],edx
 jne no
 mov eax,[0x8bdd2c]
 mov edx,0x18d
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[0x8bdd2c]
 mov edi,[eax+0x181]
 mov eax,edi
 mov edx,8
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov [H+136],edi
 mov [H+160],edi
 mov dword ptr [H+164],0
 mov dword ptr [H+144],0
 cmp dword ptr [H],0
 jne record_remembered
 mov dword ptr [H+68],0
record_remembered:
 mov dword ptr [H+180],2166136261
 mov dword ptr [H+184],2166136261
 mov edi,[edi]
records_loop:
 cmp edi,[H+136]
 je records_done
 cmp dword ptr [H+164],128
 jae no
 mov eax,edi
 mov edx,20
 call {c['readable']:#x}
 test eax,eax
 jz no
 mov eax,[H+160]
 cmp [edi+4],eax
 jne no
 cmp dword ptr [edi+12],3
 ja no
 push edi
 mov eax,[edi+16]
 mov edi,[H+148]
 call same_key
 pop edi
 mov ecx,[edi+12]
 test eax,eax
 jz record_status
 inc dword ptr [H+144]
 cmp dword ptr [H+120],0
 jne record_post
 test ecx,ecx
 jnz no
 jmp record_save
record_post:
 cmp ecx,2
 jne no
record_save:
 cmp dword ptr [H],0
 jne record_known
 mov [H+68],edi
record_known:
 cmp edi,[H+68]
 jne no
record_status:
 mov ebx,[H+180]
 mov eax,[edi+12]
 call word_hash
 mov eax,[edi+16]
 call key_hash
 test eax,eax
 jz no
 mov [H+180],ebx
 mov ebx,[H+184]
 mov eax,[edi+12]
 cmp edi,[H+68]
 jne expected_status
 mov eax,2
expected_status:
 call word_hash
 mov eax,[edi+16]
 call key_hash
 test eax,eax
 jz no
 mov [H+184],ebx
 mov [H+160],edi
 mov edi,[edi]
 inc dword ptr [H+164]
 jmp records_loop
records_done:
 mov eax,[H+160]
 cmp [edi+4],eax
 jne no
 cmp dword ptr [H+144],1
 jne no
 mov eax,[H+8]
 cmp dword ptr [H],0
 jne rng_known
 mov edx,[eax+0x729]
 mov [H+80],edx
 mov edx,[eax+0x2f7]
 mov [H+84],edx
 movzx edx,byte ptr [0x8bdd8b]
 mov [H+88],edx
 mov edx,[0x8bc560]
 mov [H+92],edx
rng_known:
 mov edx,[eax+0x729]
 cmp edx,[H+80]
 jne no
 mov edx,[eax+0x2f7]
 cmp edx,[H+84]
 jne no
 movzx edx,byte ptr [0x8bdd8b]
 cmp edx,[H+88]
 jne no
 mov edx,[0x8bc560]
 cmp edx,[H+92]
 jne no
 mov eax,1
 ret

word_hash:
 xor ebx,eax
 imul ebx,ebx,16777619
 ret

# Arrayless bounded selection by unsigned FullID. Each Actor is hashed once.
# A repeated/zero ID cannot contribute twice: distinct-selected count must
# equal the exact remaining vector length (target excluded before mutation).
# This does not sort or write the original GUI pool, or allocate storage.
canonical_pool:
 pushad
 mov ebx,2166136261
 xor ebp,ebp
 xor edi,edi
canonical_pool_next:
 xor ecx,ecx
 mov edx,0xffffffff
 mov esi,[H+128]
canonical_pool_scan:
 cmp esi,[H+132]
 jae canonical_pool_selected
 mov eax,[esi]
 push eax
 mov eax,[eax+0x146]
 cmp eax,[H+16]
 je canonical_pool_skip
 cmp eax,ebp
 jbe canonical_pool_skip
 cmp eax,edx
 jae canonical_pool_skip
 mov edx,eax
 mov ecx,[esp]
canonical_pool_skip:
 pop eax
 add esi,4
 jmp canonical_pool_scan
canonical_pool_selected:
 test ecx,ecx
 jz canonical_pool_done
 mov ebp,edx
 mov esi,ecx
 call actor_hash
 test eax,eax
 jz canonical_pool_bad
 inc edi
 cmp edi,128
 ja canonical_pool_bad
 jmp canonical_pool_next
canonical_pool_done:
 mov eax,[H+132]
 sub eax,[H+128]
 shr eax,2
 dec eax
 add eax,[H+120]
 cmp edi,eax
 jne canonical_pool_bad
 mov [esp+16],ebx
 mov dword ptr [esp+28],1
 popad
 ret
canonical_pool_bad:
 mov dword ptr [esp+28],0
 popad
 ret

# Pool-only verification after prepare_view: the target is now legitimately
# active, so the prehire active/template predicate must not run in this phase.
final_pool:
 pushad
 mov esi,[H+12]
 mov edi,[esi+0x102]
 cmp edi,[H+128]
 jne final_pool_bad
 mov ebp,[esi+0x106]
 cmp ebp,[H+132]
 jne final_pool_bad
 mov ebx,2166136261
final_pool_actor:
 cmp edi,ebp
 jae final_pool_done
 mov esi,[edi]
 mov eax,esi
 mov edx,0x1100
 call {c['readable']:#x}
 test eax,eax
 jz final_pool_bad
 cmp dword ptr [esi],0x80c1d0
 jne final_pool_bad
 call actor_hash
 test eax,eax
 jz final_pool_bad
 add edi,4
 jmp final_pool_actor
final_pool_done:
 mov [H+172],ebx
 call canonical_pool
 test eax,eax
 jz final_pool_bad
 cmp ebx,[H+56]
 jne final_pool_bad
 mov [H+176],ebx
 mov dword ptr [esp+28],1
 popad
 ret
final_pool_bad:
 mov dword ptr [esp+28],0
 popad
 ret
actor_hash:
 pushad
 xor ecx,ecx
actor_words:
 mov edx,[offsets+ecx*4]
 mov eax,[esi+edx]
 call word_hash
 inc ecx
 cmp ecx,{len(action.FIELDS)}
 jb actor_words
 mov eax,[esi+0x171]
 call word_hash
 lea edx,[esi+0x2a2]
 mov ecx,4*0x339
attribute_hash:
 movzx eax,byte ptr [edx]
 call word_hash
 inc edx
 loop attribute_hash
 mov eax,[esi+0x199]
 call key_hash
 test eax,eax
 jz hash_bad
 mov [esp+16],ebx
 mov dword ptr [esp+28],1
 popad
 ret
hash_bad:
 popad
 jmp no
key_hash:
 push esi
 push edi
 push ecx
 mov esi,eax
 xor edi,edi
key_next:
 cmp edi,257
 jae key_bad
 mov eax,esi
 mov edx,2
 call {c['readable']:#x}
 test eax,eax
 jz key_bad
 movzx eax,word ptr [esi]
 call ascii_fold
 call word_hash
 test eax,eax
 jz key_good
 add esi,2
 inc edi
 jmp key_next
key_good:
 mov eax,1
 jmp key_end
key_bad:
 xor eax,eax
key_end:
 pop ecx
 pop edi
 pop esi
 ret
same_key:
 push esi
 push edi
 push ecx
 mov esi,eax
 xor ecx,ecx
same_next:
 cmp ecx,257
 jae same_bad
 mov eax,esi
 mov edx,2
 call {c['readable']:#x}
 test eax,eax
 jz same_bad
 mov eax,edi
 call {c['readable']:#x}
 test eax,eax
 jz same_bad
 movzx eax,word ptr [esi]
 call ascii_fold
 push eax
 movzx eax,word ptr [edi]
 call ascii_fold
 pop edx
 cmp eax,edx
 jne same_bad
 test eax,eax
 jz same_good
 add esi,2
 add edi,2
 inc ecx
 jmp same_next
same_good:
 mov eax,1
 jmp same_end
same_bad:
 xor eax,eax
same_end:
 pop ecx
 pop edi
 pop esi
 ret
ascii_fold:
 cmp eax,65
 jb ascii_done
 cmp eax,90
 ja ascii_done
 add eax,32
ascii_done:
 ret
fingerprint:
 mov ebx,[A+32]
 # Peer agreement retains actual vector order before AND after hire: future
 # stock cleanup retires unused Actors in that order, affecting the free list.
 mov eax,[H+172]
 call word_hash
 mov eax,[H+180]
 call word_hash
 mov eax,[H+72]
 call word_hash
 mov eax,[H+80]
 call word_hash
 mov eax,[H+84]
 call word_hash
 mov eax,[H+88]
 call word_hash
 mov eax,[H+92]
 call word_hash
 mov [A+32],ebx
 ret

# Same-process preservation covers every prior Actor byte except the native
# cache index[ff9,ffd) and exactly two spatial-query visitation DWORDs:
# [41,45):5e114b Actor+4 ->5e11f0 subobject+3d;706800..706811 dedup.
# [72,76):740dd8 Entity base ->740e0e..740e19 separate traversal dedup.
# Hexadecimal offsets; adjacent fields and character state stay protected.
prior_bytes:
 mov ebx,2166136261
 xor edi,edi
prior_actor:
 mov esi,[V+160+edi*4]
 xor ecx,ecx
prior_byte:
 cmp ecx,0x41
 jb prior_include
 cmp ecx,0x45
 jb prior_skip
 cmp ecx,0x72
 jb prior_include
 cmp ecx,0x76
 jb prior_skip
 cmp ecx,0xff9
 jb prior_include
 cmp ecx,0xffd
 jb prior_skip
prior_include:
 movzx eax,byte ptr [esi+ecx]
 call word_hash
prior_skip:
 inc ecx
 cmp ecx,0x1100
 jb prior_byte
 inc edi
 cmp edi,[A+28]
 jb prior_actor
 mov eax,ebx
 ret

native_hire:
 push -1
 push 0x7cec2e
 jmp 0x4d6da7
old_hire:
 jmp 0xd11594
old_enable:
 jmp 0xd1162b
'''
    for name,size in (('prepare',10),('apply',10),('cancel',9)):
        source += f'original_{name}:\n .byte '+','.join(str(b) for b in original[name])+f'\n jmp {a[name]+size:#x}\n'
    for name in ('reserve_prepare','reserve_apply'):
        source += fx_wrapper(name,name+'_body')
    for name in ('host','begin_safe'):
        source += fx_wrapper(name,name+'_body')
    source += '\n.balign 4\noffsets:\n .long '+','.join(hex(n) for n in action.FIELDS)+'\n'
    machine, labels = assemble(source,ADDRESS,'hire')
    if len(machine)>8192:
        raise ValueError('Two bounded private hire RX pages required')
    return machine, labels


def transform(raw, *, armed=False):
    if type(armed) is not bool:
        raise ValueError('Explicit private hire arming boolean required')
    if pe.sha(raw) != SOURCE_SHA:
        raise ValueError('Exact accepted private reserve3413 image required')
    if pe.sha(raw[HIRE+7-pe.BASE:0x4d702e-pe.BASE]) != NATIVE_HIRE_SHA:
        raise ValueError('Exact original native hire body required')
    parts = layout()
    sections = pe.sections(raw)
    last = sections[-1]
    rw = next(s for s in sections if s.address==view.DATA)
    _,opt,table = pe.pe._headers(raw)
    body = parts['action'][0]
    off = last.raw+composition.ACTION-last.address
    if raw[off:off+4096] != body+bytes(4096-len(body)):
        raise ValueError('Exact accepted original assignment backend required')
    for at,wanted in ((parts['protocol'][1][name],parts['protocol'][0][
            parts['protocol'][1][name]-composition.WIRE:
            parts['protocol'][1][name]-composition.WIRE+32]) for name in ('scope','begin')):
        pos = last.raw+at-last.address
        if raw[pos:pos+len(wanted)] != wanted:
            raise ValueError('Exact accepted protocol entry layout required')
    view_section = next(s for s in sections if s.address==view.ADDRESS)
    prepare_at = parts['view']['prepare_view']-view.ADDRESS
    wanted = view.code(0x180000,survivor_view=True)[0][prepare_at:prepare_at+48]
    if raw[view_section.raw+prepare_at:view_section.raw+prepare_at+48] != wanted:
        raise ValueError('Exact accepted canonical view builder layout required')
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=last.raw_size
            or last.address+last.size!=growth.ADDRESS or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=growth.ADDRESS-pe.BASE
            or rw.flags!=0xc0000040 or rw.raw_size!=4096
            or raw[rw.raw+2304:rw.raw+4096]!=bytes(4096-2304)):
        raise ValueError('Exact private RX tail and isolated hire/cache RW tail required')
    for name,(begin,end,digest) in growth.NATIVE.items():
        if pe.sha(raw[begin-pe.BASE:end-pe.BASE])!=digest:
            raise ValueError('Exact native cache dependency required: '+name)
    machine,labels = code()
    cache_machine,_ = growth.code()
    span = (len(machine)+4095)//4096*4096
    out = bytearray(raw)
    out += cache_machine+bytes(4096-len(cache_machine))
    out += machine+bytes(span-len(machine))
    header = table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,header+field,last.size+4096+span)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+4096+span)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+span)
    struct.pack_into('<I',out,rw.raw+DATA-rw.address+4,int(armed))
    hooks = []
    for at,size,label,opcode in ((HIRE,7,'hire',0xe9),(ENABLE,5,'enable',0xe8),
            (PLAYER,5,'player',0xe8),(SELECT,5,'selected',0xe8),
            *((parts['action'][1][name],size,name,0xe9)
              for name,size in (('prepare',10),('apply',10),('cancel',9)))):
        section = next(s for s in sections if s.address<=at< s.address+s.raw_size)
        pos = section.raw+at-section.address
        hooks.append(dict(address=at,bytes=size,label=label,previous_bytes=raw[pos:pos+size].hex(),
                          router=labels[label],opcode=opcode))
        out[pos:pos+size]=bytes([opcode])+struct.pack('<i',labels[label]-at-5)+b'\x90'*(size-5)
    return bytes(out),dict(parent_sha256=pe.sha(raw),executable_sha256=pe.sha(out),
        helper=ADDRESS,data=DATA,armed=armed,hooks=hooks,fields={n:DATA+i*4 for i,n in enumerate(FIELDS)},
        diagnostics={name:DATA+offset for name,offset in DIAGNOSTICS.items()},guard_stages=GUARD_STAGES,
        limits='UNINSTALLED private held one-shot append. Existing authenticated protocol only. '
               'Both current original views/full held inputs must be independently qualified before input. '
               'No cleanup/release/Save/publication or native four-soldier acceptance.')


def snapshot(mem):
    """Read only: state, real controller rosters, reserve pool and target.

    Actor fields reuse the accepted reserve/assignment observers. Native stock
    cleanup4d7134.. checks the four placement words+61/+65/+69/+6d; they are
    reported as raw words, without implying world placement or commandability.
    """
    state = mem.read(DATA,STATE_BYTES)
    if len(state)!=STATE_BYTES:
        raise ValueError('Complete private hire state required')
    result = {name:struct.unpack_from('<I',state,i*4)[0] for i,name in enumerate(FIELDS)}
    result['guards'] = {name:struct.unpack_from('<I',state,offset)[0]
                        for name,offset in DIAGNOSTICS.items()}
    pool = reserves.snapshot(mem)
    result['reserve_probe'] = pool
    if pool['latched']!=1 or pool['state']!=4 or pool['completed']!=1:
        return result
    checks = {}
    def read(at,count):
        if not 0x10000<=at<=2**32-count or not 0<count<=8192*8:
            raise ValueError('Bounded private hire observation required')
        value = mem.read(at,count)
        if len(value)!=count or checks.setdefault((at,count),value)!=value:
            raise ValueError('Truncated or changing private hire observation')
        return value
    def u32(at):return struct.unpack('<I',read(at,4))[0]
    def text(at):
        value = bytearray()
        for i in range(257):
            unit = read(at+2*i,2)
            if unit==b'\0\0':return value.decode('utf-16-le')
            value += unit
        raise ValueError('Bounded terminated native template required')
    world = u32(0x8bc564)
    if world!=pool['world']:
        raise ValueError('Current materialized World required')
    begin,end,capacity,_,dummy = struct.unpack('<IIIHI',read(world+0x743,18))
    if not (0x10000<=begin<end<=capacity<2**32 and
            (end-begin)%8==(capacity-begin)%8==0 and capacity-begin<=8192*8):
        raise ValueError('Bounded current hire registry required')
    registry = read(begin,end-begin)
    def actor(ident):
        slot,generation = ident>>16,ident&65535
        if not 0<slot<len(registry)//8:
            raise ValueError('Current hire Actor slot required')
        pointer,link,actual = struct.unpack_from('<IHH',registry,slot*8)
        raw = read(pointer,0x1100)
        def field(offset):return struct.unpack_from('<I',raw,offset)[0]
        if (actual!=generation or link or pointer==dummy or field(0)!=0x80c1d0
                or field(0x146)!=ident or struct.unpack_from('<H',raw,4)[0]!=slot):
            raise ValueError('Current hire Actor identity required')
        return dict(full_id=ident,key=text(field(0x152)),template=text(field(0x199)),
            owner=field(0x163),hp=struct.unpack_from('<i',raw,0x281)[0],xp=field(0xc76),
            gsid_bits=field(0x171),cache_index=field(0xff9),squad_order=field(0x1f2),
            placement_words=list(struct.unpack_from('<4I',raw,0x61)),
            inventory_full_id=field(0x1006),equipped_full_ids=list(struct.unpack_from('<3I',raw,0x100e)),
            unarmed_id_tier_words=list(struct.unpack_from('<4I',raw,0xf9e)),
            attribute_table_sha256=[pe.sha(raw[0x2a2+i*0x339:0x2a2+(i+1)*0x339]) for i in range(4)])
    players,players_end = struct.unpack('<II',read(world+0x733,8))
    if players_end-players!=39*349:
        raise ValueError('Current admitted controller array required')
    rosters = {}
    seen = set()
    for name,owner in (('host',1),('guest',38)):
        player = players+owner*349
        if u32(player)!=0x80942c or u32(player+0x3b)!=owner:
            raise ValueError('Current human controller identity required')
        count = u32(player+0x4f)
        if count>6:raise ValueError('Bounded shared roster required')
        head = u32(player+0x4b)
        node,prior = u32(head),head
        rows = []
        for _ in range(count):
            nxt,previous,ident = struct.unpack('<III',read(node,12))
            if node==head or previous!=prior or ident in seen:
                raise ValueError('Current distinct linked roster required')
            row = actor(ident)
            if row['owner']!=owner:raise ValueError('Current controller ownership required')
            seen.add(ident)
            rows.append(row)
            prior,node = node,nxt
        if node!=head or u32(head+4)!=prior:
            raise ValueError('Current roster terminal links required')
        rosters[name] = rows
    if not 1<=len(seen)<=6:raise ValueError('Bounded original shared squad required')
    target = actor(result['target_id']) if result['target_id'] else None
    npc_ref = u32(0x8bc4b4)
    if (mem.read(DATA,STATE_BYTES)!=state or
            any(mem.read(at,count)!=value for (at,count),value in checks.items())):
        raise ValueError('Hire observation changed during final reread')
    return dict(result,rosters=rosters,target=target,recruits_npc_full_id=npc_ref,
        limits='Stable read-only snapshot; asynchronous across peers. Four placement words '
               'do not establish commandability. No native hire/cleanup/release/persistence acceptance.')
