"""Uninstalled, one-shot Host cache growth experiment; no hooks or PE writer.

prepare/commit(ECX=current World*) return boolean EAX and preserve other GP,
flags and FX. The caller must keep BOTH peers in the existing story hold and
block hire/dismiss/assignment/close/save except for ONE agreed original append
between the calls. This is not a transport, hire callback or release authority.

Prepare only reads native objects and keeps non-owning byte snapshots. Commit
requires the exact old roster prefix plus one distinct Host Actor, detaches the
old Host bank, invokes original4e22d0 on the REAL Player, and ownership-exchanges
all old123-byte records into the rebuilt bank. Pending queues are never copied,
written or destroyed. Only the detached native blanks are destroyed/free'd.
The Guest bank is never published or mutated. Original builder sets Actor+ff9;
it does not construct Actors or touch character stats/inventory.

State0 virgin,1 prepared,2 mutation begun,3 complete,14 poisoned. cancel() can
discard ONLY state1 borrowed snapshots, returning to0 for a fresh prepare.
There is no post-mutation reset, rollback or retry. ANY false requires continued
hold and disposable-process termination. Native SEH/allocation exceptions are
not recovered here: state2 remains latched; the caller must never resume.
Snapshots do not own strings/queues and must never be native-destructed.
"""
from functools import lru_cache
import hashlib

from tools.campaign_freeport_debrief_patch import assemble
from tools.campaign_runtime_freeport import fx_wrapper

ADDRESS, DATA, STATE_BYTES = 0x15ef000, 0xd12a00, 1536
SOURCE_SHA = '3e4961c9b65bb2c144118b7119299da1f9eb98b1c76d6e189f27c79aed07f0f0'
# Exact original bodies used by the experiment and instruction fixtures.
NATIVE = {
    'builder': (0x4e22d0, 0x4e255a, 'f63415eb205414728530d9d2ff9e5e0702604f22fc63801182c73ab526a0f7a0'),
    'insert': (0x4e2f50, 0x4e33d0, '0e71c7e14d76e1a8b906a6243e2b811b6773eba78de4970cace9a5fbff01e75e'),
    'prefix': (0x6100d0, 0x6100e9, '66d36f237ab00c4a47709b3815bb8239f3a3842bdb24af302fddcc0bba92fd3e'),
    'index': (0x57e1d0, 0x57e1dd, '40ebbad608e4b9208b12c47739ad01be307a1641df78e9659ef03f5487289208'),
    'destroy': (0x467fb0, 0x468068, '732dd4b7719d48467b44e8c0370576a0eefe5d00f92f92f4fa18167ee3fcdf53'),
}
# Natural view state ends1112, reserve probe2048..2304, future hire2304..2560.
# This reservation2560..4096 reaches precisely the existing raw RW page end.
assert 1112 <= 2048 < 2304 <= 2560 == DATA-0xd12000
assert DATA+STATE_BYTES == 0xd13000
# Header0..127; six rows24B at128; six snapshots123B at288; scratch1056..1179.
assert 128+6*24 <= 288 and 288+6*123 <= 1056 and 1056+123 <= STATE_BYTES


def verify_source(raw):
    """Read-only exact normal-image/native-body verification, no transform."""
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError('Exact normal3e integrated image required')
    for name, (begin, end, digest) in NATIVE.items():
        if hashlib.sha256(raw[begin-0x400000:end-0x400000]).hexdigest() != digest:
            raise ValueError('Original native body mismatch: '+name)


@lru_cache(maxsize=1)
def code():
    source = f'''.intel_syntax noprefix
.section .text,"ax"
.global prepare,commit,cancel
.equ D,{DATA:#x}
.equ V,0xd12000
.equ P,0xd12800
.equ H,0xa45000
{fx_wrapper('prepare', 'prepare_body')}
{fx_wrapper('commit', 'commit_body')}
{fx_wrapper('cancel', 'cancel_body')}
cancel_body:
 cmp dword ptr [D],1
 jne poison
 mov dword ptr [D],0
 mov eax,1
 ret
prepare_body:
 mov eax,[ecx+24]
 cmp dword ptr [D],0
 jne poison
 mov [D+4],eax
 call context
 test eax,eax
 jz poison
 mov eax,[D+4]
 mov eax,[eax+0x2eb]
 mov [D+8],eax
 mov dword ptr [D+12],0
 mov dword ptr [D+24],0
 call census
 test eax,eax
 jz poison
 mov eax,[D+32]
 add eax,[D+36]
 cmp eax,5
 ja poison
 test eax,eax
 jz poison
 mov [D+40],eax
 # Snapshot complete descriptor bytes, preserving allocator and padding too.
 xor ebx,ebx
snapshot_descriptor:
 mov esi,[D+16+ebx*4]
 add esi,0x149
 mov edi,ebx
 shl edi,4
 add edi,D+64
 mov ecx,16
 rep movsb
 inc ebx
 cmp ebx,2
 jb snapshot_descriptor
 # Owning banks must not alias: retiring Host must never free Guest storage.
 mov eax,[D+68]
 cmp eax,[D+76]
 je disjoint
 mov edx,[D+84]
 cmp edx,[D+92]
 je disjoint
 cmp eax,[D+92]
 jae disjoint
 cmp edx,[D+76]
 jb poison
disjoint:
 mov dword ptr [D],1
 mov eax,1
 ret

commit_body:
 mov eax,[ecx+24]
 cmp dword ptr [D],1
 jne poison
 cmp eax,[D+4]
 jne poison
 call context
 test eax,eax
 jz poison
 mov eax,[D+4]
 mov eax,[eax+0x2eb]
 cmp eax,[D+8]
 jne poison
 call descriptors
 test eax,eax
 jz poison
 mov dword ptr [D+24],1
 mov dword ptr [D+12],0
 call census
 test eax,eax
 jz poison
 # All preconditions precede first native write. Latched even on exception.
 mov dword ptr [D],2
 mov ecx,[D+16]
 # Old Host bank remains owned and live throughout the native rebuild.
 mov dword ptr [ecx+0x14d],0
 mov dword ptr [ecx+0x151],0
 mov dword ptr [ecx+0x155],0
 call 0x4e22d0
 mov dword ptr [D+24],2
 mov dword ptr [D+12],0
 call census
 test eax,eax
 jz poison
 mov esi,[D+20]
 add esi,0x149
 mov edi,D+80
 mov ecx,16
 repe cmpsb
 jne poison
 # The verified unchanged prefix fixes the oldID -> newindex mapping.
 xor ebx,ebx
exchange:
 cmp ebx,[D+32]
 jae dispose
 mov esi,[D+68]
 imul eax,ebx,123
 add esi,eax
 mov edx,[D+16]
 mov edi,[edx+0x14d]
 add edi,eax
 push esi
 push edi
 mov edi,D+1056
 mov ecx,123
 rep movsb
 pop esi
 pop edi
 push esi
 mov ecx,123
 rep movsb
 pop edi
 mov esi,D+1056
 mov ecx,123
 rep movsb
 inc ebx
 jmp exchange
dispose:
 mov edi,[D+68]
dispose_record:
 cmp edi,[D+72]
 jae dispose_buffer
 mov ecx,edi
 call 0x467fb0
 add edi,123
 jmp dispose_record
dispose_buffer:
 push dword ptr [D+68]
 call 0x6c4e50
 add esp,4
 mov dword ptr [D],3
 mov eax,1
 ret
poison:
 mov dword ptr [D],14
 xor eax,eax
 ret

# Fixed mapped protocol data are existing installed pages; dynamic pointers
# below are bounded/readable before dereference. No owned hold is established
# here: completion of private materialization and BOTH story opens are required.
context:
 cmp eax,[0x8bc564]
 jne no
 mov edx,0x800
 call readable
 test eax,eax
 jz no
 mov esi,[D+4]
 cmp byte ptr [esi+0x7c9],1
 jne no
 cmp dword ptr [V],2
 jne no
 cmp esi,[V+4]
 jne no
 cmp dword ptr [P+4],1
 jne no
 cmp dword ptr [P+8],4
 jne no
 cmp dword ptr [P+20],1
 jne no
 cmp esi,[P+24]
 jne no
 mov eax,[P+28]
 cmp eax,[V+8]
 jne no
 cmp dword ptr [H],2
 jne no
 cmp esi,[H+4]
 jne no
 cmp dword ptr [H+88],1
 jne no
 cmp dword ptr [H+176],19
 jne no
 cmp dword ptr [H+196],19
 jne no
 cmp dword ptr [H+180],0
 jne no
 # Native speech may already be retired; the common phase19 hold persists.
 cmp dword ptr [H+184],1
 ja no
 mov eax,[esi+0x737]
 sub eax,[esi+0x733]
 cmp eax,39*349
 jne no
 mov eax,[esi+0x733]
 mov edx,39*349
 call readable
 test eax,eax
 jz no
 mov eax,[esi+0x743]
 mov edx,[esi+0x747]
 sub edx,eax
 jbe no
 cmp edx,8192*8
 ja no
 test edx,7
 jnz no
 call readable
 test eax,eax
 jz no
 mov eax,[esi+0x733]
 add eax,349
 cmp dword ptr [D],0
 jne same_players
 mov [D+16],eax
 add eax,37*349
 mov [D+20],eax
 jmp yes
same_players:
 cmp eax,[D+16]
 jne no
 add eax,37*349
 cmp eax,[D+20]
 jne no
yes:
 mov eax,1
 ret
no:
 xor eax,eax
 ret

descriptors:
 xor ebx,ebx
descriptor:
 mov esi,[D+16+ebx*4]
 add esi,0x149
 mov edi,ebx
 shl edi,4
 add edi,D+64
 mov ecx,16
 repe cmpsb
 jne no
 inc ebx
 cmp ebx,2
 jb descriptor
 jmp yes

census:
 xor ebx,ebx
player:
 mov esi,[D+16+ebx*4]
 cmp dword ptr [esi],0x80942c
 jne no
 cmp dword ptr [esi+0x159],2
 jne no
 mov eax,1
 test ebx,ebx
 jz owner
 mov eax,38
owner:
 cmp [esi+0x3b],eax
 jne no
 mov [D+44],eax
 mov eax,[esi+0x4f]
 cmp eax,6
 ja no
 mov [D+48],eax
 cmp dword ptr [D+24],0
 jne post_count
 mov [D+32+ebx*4],eax
 jmp count_ready
post_count:
 mov edx,[D+32+ebx*4]
 test ebx,ebx
 jnz compare_count
 inc edx
compare_count:
 cmp eax,edx
 jne no
count_ready:
 # Before hire and after builder, bank length must equal actual roster count.
 cmp dword ptr [D+24],1
 je bank_ready
 mov edx,[D+48]
 imul edx,edx,123
 mov eax,[esi+0x151]
 sub eax,[esi+0x14d]
 cmp eax,edx
 jne no
 mov eax,[esi+0x155]
 sub eax,[esi+0x14d]
 cmp eax,128*123
 ja no
 cmp eax,edx
 jb no
 mov edx,eax
 mov eax,[esi+0x14d]
 test edx,edx
 jz bank_ready
 call readable
 test eax,eax
 jz no
bank_ready:
 mov eax,[esi+0x4b]
 mov edx,12
 call readable
 test eax,eax
 jz no
 mov eax,[esi+0x4b]
 mov [D+52],eax
 mov [D+56],eax
 mov eax,[eax]
 mov [D+60],eax
 xor edi,edi
node:
 cmp edi,[D+48]
 jae end_list
 mov ebp,[D+60]
 cmp ebp,[D+52]
 je no
 mov eax,ebp
 mov edx,12
 call readable
 test eax,eax
 jz no
 mov eax,[D+56]
 cmp [ebp+4],eax
 jne no
 mov ecx,[ebp+8]
 mov eax,ecx
 shr eax,16
 test eax,eax
 jz no
 mov edx,[D+4]
 mov edx,[edx+0x743]
 lea edx,[edx+eax*8]
 mov eax,[D+4]
 cmp edx,[eax+0x747]
 jae no
 cmp word ptr [edx+6],cx
 jne no
 cmp word ptr [edx+4],0
 jne no
 mov eax,[edx]
 mov edx,0x1100
 push ecx
 call readable
 pop ecx
 test eax,eax
 jz no
 mov edx,ecx
 shr edx,16
 mov eax,[D+4]
 mov eax,[eax+0x743]
 mov edx,[eax+edx*8]
 cmp dword ptr [edx],0x80c1d0
 jne no
 cmp [edx+0x146],ecx
 jne no
 mov eax,[D+44]
 cmp [edx+0x163],eax
 jne no
 cmp dword ptr [D+24],2
 jne actor_record_ready
 mov eax,edi
 imul eax,eax,123
 add eax,[esi+0x14d]
 call record_valid
 test eax,eax
 jz no
actor_record_ready:
 mov eax,[D+12]
 cmp eax,6
 jae no
 imul ebp,eax,24
 add ebp,D+128
 cmp dword ptr [D+24],0
 jne post_row
 # Exact identities are distinct across BOTH players.
 xor eax,eax
duplicate:
 cmp eax,[D+12]
 jae remember
 imul esi,eax,24
 cmp [D+128+esi],ecx
 je no
 inc eax
 jmp duplicate
remember:
 mov [ebp],ecx
 mov [ebp+4],edx
 mov [ebp+8],edi
 mov esi,[D+16+ebx*4]
 imul eax,edi,123
 add eax,[esi+0x14d]
 mov [ebp+12],eax
 cmp [edx+0xff9],edi
 jne no
 call record_valid
 test eax,eax
 jz no
 mov esi,[ebp+12]
 imul eax,[D+12],123
 lea edi,[D+288+eax]
 mov ecx,123
 rep movsb
 mov edi,[ebp+8]
 jmp next_node
post_row:
 # New Host tail is not in prepared rows; Guest rows retain old offsets.
 test ebx,ebx
 jnz old_guest
 cmp edi,[D+32]
 jb old_row
 cmp dword ptr [D+24],1
 jne known_new
 xor eax,eax
new_unique:
 cmp eax,[D+40]
 jae remember_new
 imul esi,eax,24
 cmp [D+128+esi],ecx
 je no
 inc eax
 jmp new_unique
remember_new:
 mov [D+96],ecx
 mov [D+100],edx
 jmp next_node
known_new:
 cmp ecx,[D+96]
 jne no
 cmp edx,[D+100]
 jne no
 cmp [edx+0xff9],edi
 jne no
 jmp next_node
old_guest:
 sub ebp,24
old_row:
 cmp [ebp],ecx
 jne no
 cmp [ebp+4],edx
 jne no
 cmp [edx+0xff9],edi
 jne no
 # Before builder, BOTH complete old records must still be exact.
 cmp dword ptr [D+24],1
 je compare_old_record
 test ebx,ebx
 jz next_node
compare_old_record:
 mov eax,[ebp+12]
 call record_valid
 test eax,eax
 jz no
 mov esi,[ebp+12]
 mov eax,ebp
 sub eax,D+128
 xor edx,edx
 mov ecx,24
 div ecx
 imul eax,eax,123
 push edi
 lea edi,[D+288+eax]
 mov ecx,123
 repe cmpsb
 pop edi
 jne no
next_node:
 inc dword ptr [D+12]
 mov eax,[D+60]
 mov [D+56],eax
 mov eax,[eax]
 mov [D+60],eax
 mov esi,[D+16+ebx*4]
 inc edi
 jmp node
end_list:
 mov eax,[D+60]
 cmp eax,[D+52]
 jne no
 mov edx,[D+56]
 cmp [eax+4],edx
 jne no
 inc ebx
 cmp ebx,2
 jb player
 jmp yes

record_valid:
 pushad
 mov esi,eax
 mov edx,123
 call readable
 test eax,eax
 jz record_bad
 cmp dword ptr [esi],0x809434
 jne record_bad
 mov edi,0x20
string:
 mov eax,[esi+edi]
 sub eax,12
 mov edx,12
 call readable
 test eax,eax
 jz record_bad
 mov eax,[esi+edi]
 cmp dword ptr [eax-12],0
 jle record_bad
 add edi,4
 cmp edi,0x2c
 jb string
 mov eax,[esi+0x6c]
 mov edx,[esi+0x74]
 sub edx,eax
 cmp edx,65536
 ja record_bad
 test edx,3
 jnz record_bad
 mov ecx,[esi+0x70]
 sub ecx,eax
 cmp ecx,edx
 ja record_bad
 test ecx,3
 jnz record_bad
 test eax,eax
 jnz queue
 test edx,edx
 jnz record_bad
 jmp record_good
queue:
 call readable
 test eax,eax
 jz record_bad
record_good:
 mov dword ptr [esp+28],1
 popad
 ret
record_bad:
 mov dword ptr [esp+28],0
 popad
 ret
readable:
 push ecx
 push edx
 cmp eax,0x10000
 jb unreadable
 mov ecx,eax
 add ecx,edx
 jc unreadable
 push edx
 push eax
 call dword ptr [0x7fc13c]
 test eax,eax
 sete al
 movzx eax,al
 pop edx
 pop ecx
 ret
unreadable:
 xor eax,eax
 pop edx
 pop ecx
 ret
'''
    machine, symbols = assemble(source, ADDRESS, 'prepare')
    if len(machine) > 4096:
        raise ValueError('Cache append RX page exceeded')
    return machine, symbols
