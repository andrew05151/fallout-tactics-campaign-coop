"""Uninstalled native cache transaction prototype for original-squad reassignment.

No executable hook or networking is installed here. A future caller must qualify
a synchronous lockstep seam, validate the requested native ChangePlayer action,
and refuse simulation continuation on a failed postcondition. Source acceptance
of this helper does not qualify live reassignment or original Recruits UI.

prepare(ECX=World*) snapshots the two native human rosters, at most six actors,
and copy-constructs TWO independent complete record banks before ownership moves.
commit(ECX=same World*) requires the same tick, actors, old caches and indices,
but accepts any new partition/order of those actors between Players1/38. It moves
the owned copies into that order without allocation, exchanges pointer triples,
sets indices through the original Actor method, and destroys old native records.
cancel() destroys prepared copies. All entries preserve flags/registers except
EAX (boolean result). Caller must not interleave cache mutations between calls.
Original record construction retains original allocation/SEH behavior; internal
allocation exceptions are not converted into a recoverable boolean failure.
"""
from functools import lru_cache
from tools.campaign_freeport_debrief_patch import assemble

ADDRESS, DATA = 0xd0f000, 0xd10000
MAX_ACTORS = 6


@lru_cache(maxsize=1)
def code():
    asm = f'''.intel_syntax noprefix
.section .text,"ax"
.global prepare,commit,cancel
.equ D,{DATA:#x}
prepare:
 pushfd
 pushad
 cld
 cmp dword ptr [D],1
 je failed
 cmp dword ptr [D+68],0
 jne failed
 cmp dword ptr [D+84],0
 jne failed
 mov [D+4],ecx
 mov eax,ecx
 mov edx,0x800
 call readable
 test eax,eax
 jz failed
 mov eax,[D+4]
 cmp eax,[0x8bc564]
 jne failed
 cmp byte ptr [eax+0x7c9],1
 jne failed
 mov edx,[eax+0x2eb]
 mov [D+8],edx
 mov edx,[eax+0x737]
 sub edx,[eax+0x733]
 cmp edx,39*349
 jne failed
 mov edx,[eax+0x747]
 sub edx,[eax+0x743]
 cmp edx,8192*8
 ja failed
 test edx,7
 jnz failed
 mov eax,[eax+0x743]
 call readable
 test eax,eax
 jz failed
 mov eax,[D+4]
 mov eax,[eax+0x733]
 mov edx,39*349
 call readable
 test eax,eax
 jz failed
 mov eax,[D+4]
 mov eax,[eax+0x733]
 add eax,349
 mov [D+16],eax
 add eax,37*349
 mov [D+20],eax
 mov dword ptr [D+12],0
 mov dword ptr [D+24],0
 call census
 test eax,eax
 jz failed
 cmp dword ptr [D+12],0
 je failed
 # Keep exact descriptor ownership; allocator byte is never exchanged.
 mov esi,[D+16]
 add esi,0x149
 mov edi,D+640
 mov ecx,4
 rep movsd
 mov esi,[D+20]
 add esi,0x149
 mov ecx,4
 rep movsd
 xor ebx,ebx
prepare_bank:
 lea esi,[D+64+ebx*8]
 # EBX is 0 or 2, giving descriptors D+64 / D+80.
 mov eax,[D+12]
 imul eax,eax,123
 push eax
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz prepare_failed
 mov byte ptr [esi],0
 mov [esi+4],eax
 mov [esi+8],eax
 mov edx,[D+12]
 imul edx,edx,123
 add edx,eax
 mov [esi+12],edx
 xor edi,edi
prepare_record:
 imul eax,edi,20
 push dword ptr [D+128+eax+8]
 push dword ptr [esi+8]
 call 0x4e33d0
 add esp,8
 mov eax,[esi+8]
 add dword ptr [esi+8],123
 call record_valid
 test eax,eax
 jz prepare_failed
 lea eax,[D+384+ebx*8]
 # Tag arrays have 24-byte stride, independent of descriptor stride16.
 test ebx,ebx
 jz tag_ready
 add eax,8
tag_ready:
 mov [eax+edi*4],edi
 inc edi
 cmp edi,[D+12]
 jb prepare_record
 add ebx,2
 cmp ebx,4
 jb prepare_bank
 mov dword ptr [D],1
 jmp succeeded
prepare_failed:
 call cleanup
 jmp failed

commit:
 pushfd
 pushad
 cld
 cmp dword ptr [D],1
 jne failed
 cmp ecx,[D+4]
 jne failed
 cmp ecx,[0x8bc564]
 jne failed
 mov eax,[ecx+0x2eb]
 cmp eax,[D+8]
 jne failed
 mov eax,[ecx+0x733]
 add eax,349
 cmp eax,[D+16]
 jne failed
 add eax,37*349
 cmp eax,[D+20]
 jne failed
 # No intervening descriptor change is allowed.
 xor ebx,ebx
descriptor_check:
 mov esi,[D+16+ebx*4]
 add esi,0x149
 mov edi,ebx
 shl edi,4
 add edi,D+640
 mov al,[esi]
 cmp al,[edi]
 jne failed
 add esi,4
 add edi,4
 mov ecx,3
 repe cmpsd
 jne failed
 inc ebx
 cmp ebx,2
 jb descriptor_check
 # ChangePlayer must not have generated a newer delta into an old cache.
 # Compare meaningful state/queue contents against the first prepared copy.
 xor ebx,ebx
unchanged_record:
 imul eax,ebx,20
 mov eax,[D+128+eax+8]
 call record_valid
 test eax,eax
 jz failed
 imul eax,ebx,20
 mov esi,[D+128+eax+8]
 imul edi,ebx,123
 add edi,[D+68]
 call record_matches
 test eax,eax
 jz failed
 inc ebx
 cmp ebx,[D+12]
 jb unchanged_record
 mov dword ptr [D+24],1
 call census
 test eax,eax
 jz failed
 # census has validated every destination before the first publication write.
 xor ebx,ebx
order_bank:
 mov esi,ebx
 shl esi,4
 add esi,D+64
 imul ebp,ebx,24
 add ebp,D+384
 xor edi,edi
order_record:
 mov eax,[D+96+ebx*4]
 cmp edi,eax
 jae truncate_bank
 mov eax,[ebp+edi*4-64]
 mov edx,edi
find_tag:
 cmp [ebp+edx*4],eax
 je found_tag
 inc edx
 cmp edx,[D+12]
 jb find_tag
 # Unreachable after census plus internally constructed permutation.
 ud2
found_tag:
 cmp edx,edi
 je ordered
 mov ecx,[ebp+edi*4]
 mov [ebp+edx*4],ecx
 mov [ebp+edi*4],eax
 push ebx
 push esi
 push edi
 mov ebx,[esi+4]
 imul eax,edi,123
 add eax,ebx
 imul edx,edx,123
 add edx,ebx
 push eax
 push edx
 mov esi,eax
 mov edi,D+512
 mov ecx,123
 rep movsb
 pop esi
 pop edi
 push esi
 mov ecx,123
 rep movsb
 pop edi
 mov esi,D+512
 mov ecx,123
 rep movsb
 pop edi
 pop esi
 pop ebx
ordered:
 inc edi
 jmp order_record
truncate_bank:
 imul edi,edi,123
 add edi,[esi+4]
 mov ebp,edi
destroy_surplus:
 cmp edi,[esi+8]
 jae truncated
 mov ecx,edi
 call 0x467fb0
 add edi,123
 jmp destroy_surplus
truncated:
 mov [esi+8],ebp
 inc ebx
 cmp ebx,2
 jb order_bank
 # Exchange only the three ownership pointers, never allocator/padding.
 xor ebx,ebx
publish_bank:
 mov esi,ebx
 shl esi,4
 add esi,D+64
 mov edi,[D+16+ebx*4]
 add edi,0x149
 mov ecx,4
publish_pointer:
 mov eax,[esi+ecx]
 xchg eax,[edi+ecx]
 mov [esi+ecx],eax
 add ecx,4
 cmp ecx,16
 jb publish_pointer
 inc ebx
 cmp ebx,2
 jb publish_bank
 xor ebx,ebx
index_player:
 xor edi,edi
index_actor:
 cmp edi,[D+96+ebx*4]
 jae indexed
 imul eax,ebx,24
 lea eax,[D+320+eax]
 mov eax,[eax+edi*4]
 imul eax,eax,20
 mov ecx,[D+128+eax+4]
 push edi
 call 0x57e1d0
 inc edi
 jmp index_actor
indexed:
 inc ebx
 cmp ebx,2
 jb index_player
 call cleanup
 mov dword ptr [D],2
 jmp succeeded

cancel:
 pushfd
 pushad
 cld
 call cleanup
 mov dword ptr [D],0
succeeded:
 mov dword ptr [esp+28],1
 popad
 popfd
 ret
failed:
 mov dword ptr [D],14
 mov dword ptr [esp+28],0
 popad
 popfd
 ret

census:
 xor ebx,ebx
 mov dword ptr [D+40],0
player:
 mov esi,[D+16+ebx*4]
 cmp dword ptr [esi],0x80942c
 jne invalid
 cmp dword ptr [esi+0x159],2
 jne invalid
 mov eax,1
 test ebx,ebx
 jz owner_ready
 mov eax,38
owner_ready:
 cmp [esi+0x3b],eax
 jne invalid
 mov [D+48],eax
 mov eax,[esi+0x4f]
 cmp eax,6
 ja invalid
 mov [D+96+ebx*4],eax
 cmp dword ptr [D+24],0
 jne roster_ready
 mov edx,eax
 imul edx,edx,123
 mov eax,[esi+0x151]
 sub eax,[esi+0x14d]
 cmp eax,edx
 jne invalid
 mov eax,[esi+0x155]
 sub eax,[esi+0x14d]
 cmp eax,128*123
 ja invalid
 cmp eax,edx
 jb invalid
 mov edx,eax
 test edx,edx
 jz roster_ready
 mov eax,[esi+0x14d]
 call readable
 test eax,eax
 jz invalid
roster_ready:
 mov eax,[esi+0x4b]
 mov edx,12
 call readable
 test eax,eax
 jz invalid
 mov eax,[esi+0x4b]
 mov [D+36],eax
 mov [D+32],eax
 mov eax,[eax]
 mov [D+28],eax
 xor edi,edi
node:
 cmp edi,[D+96+ebx*4]
 jae roster_end
 mov ebp,[D+28]
 cmp ebp,[D+36]
 je invalid
 mov eax,ebp
 mov edx,12
 call readable
 test eax,eax
 jz invalid
 mov eax,[D+32]
 cmp [ebp+4],eax
 jne invalid
 mov ecx,[ebp+8]
 mov eax,ecx
 shr eax,16
 test eax,eax
 jz invalid
 mov edx,[D+4]
 mov edx,[edx+0x743]
 lea edx,[edx+eax*8]
 mov eax,[D+4]
 cmp edx,[eax+0x747]
 jae invalid
 cmp word ptr [edx+6],cx
 jne invalid
 mov eax,[edx]
 push ecx
 mov edx,0x1100
 call readable
 pop ecx
 test eax,eax
 jz invalid
 mov edx,[D+4]
 mov eax,ecx
 shr eax,16
 mov edx,[edx+0x743]
 mov edx,[edx+eax*8]
 cmp dword ptr [edx],0x80c1d0
 jne invalid
 cmp [edx+0x146],ecx
 jne invalid
 mov eax,[D+48]
 cmp [edx+0x163],eax
 jne invalid
 cmp dword ptr [D+24],0
 jne post_actor
 cmp [edx+0xff9],edi
 jne invalid
 mov eax,[D+12]
 cmp eax,6
 jae invalid
 xor ebp,ebp
duplicate:
 cmp ebp,eax
 jae new_actor
 imul edx,ebp,20
 cmp [D+128+edx],ecx
 je invalid
 inc ebp
 jmp duplicate
new_actor:
 # Resolve again because duplicate checking uses scratch registers.
 mov ecx,[D+28]
 mov ecx,[ecx+8]
 mov edx,ecx
 shr edx,16
 mov ebp,[D+4]
 mov ebp,[ebp+0x743]
 mov edx,[ebp+edx*8]
 imul eax,eax,20
 mov [D+128+eax],ecx
 mov [D+128+eax+4],edx
 mov [D+128+eax+16],edi
 mov edx,[D+48]
 mov [D+128+eax+12],edx
 imul edx,edi,123
 add edx,[esi+0x14d]
 mov [D+128+eax+8],edx
 mov eax,edx
 call record_valid
 test eax,eax
 jz invalid
 mov eax,[D+12]
 inc dword ptr [D+12]
 jmp remember_order
post_actor:
 xor eax,eax
find_actor:
 cmp eax,[D+12]
 jae invalid
 imul ebp,eax,20
 cmp [D+128+ebp],ecx
 je known_actor
 inc eax
 jmp find_actor
known_actor:
 cmp [D+128+ebp+4],edx
 jne invalid
 mov ecx,[D+128+ebp+16]
 cmp [edx+0xff9],ecx
 jne invalid
 bts dword ptr [D+40],eax
 jc invalid
remember_order:
 imul edx,ebx,24
 lea edx,[D+320+edx]
 mov [edx+edi*4],eax
 mov eax,[D+28]
 mov [D+32],eax
 mov eax,[eax]
 mov [D+28],eax
 inc edi
 jmp node
roster_end:
 mov eax,[D+28]
 cmp eax,[D+36]
 jne invalid
 mov edx,[D+32]
 cmp [eax+4],edx
 jne invalid
 inc ebx
 cmp ebx,2
 jb player
 mov eax,[D+96]
 add eax,[D+100]
 cmp eax,[D+12]
 jne invalid
 mov eax,1
 ret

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
string_check:
 mov eax,[esi+edi]
 sub eax,12
 mov edx,12
 call readable
 test eax,eax
 jz record_bad
 mov eax,[esi+edi]
 cmp dword ptr [eax-12],0
 jle record_bad
 cmp dword ptr [eax-12],0x7ffffff0
 jae record_bad
 add edi,4
 cmp edi,0x2c
 jb string_check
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
 jnz queue_readable
 test edx,edx
 jnz record_bad
 jmp record_good
queue_readable:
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

record_matches:
 pushad
 mov ebx,esi
 mov ebp,edi
 mov ecx,0x69
 repe cmpsb
 jne match_bad
 lea esi,[ebx+0x78]
 lea edi,[ebp+0x78]
 mov ecx,3
 repe cmpsb
 jne match_bad
 mov esi,[ebx+0x6c]
 mov edi,[ebp+0x6c]
 mov ecx,[ebx+0x70]
 sub ecx,esi
 mov edx,[ebp+0x70]
 sub edx,edi
 cmp ecx,edx
 jne match_bad
 repe cmpsb
 jne match_bad
 mov dword ptr [esp+28],1
 popad
 ret
match_bad:
 mov dword ptr [esp+28],0
 popad
 ret

cleanup:
 xor ebx,ebx
cleanup_bank:
 mov esi,ebx
 shl esi,4
 add esi,D+64
 mov edi,[esi+4]
cleanup_record:
 cmp edi,[esi+8]
 jae cleanup_buffer
 mov ecx,edi
 call 0x467fb0
 add edi,123
 jmp cleanup_record
cleanup_buffer:
 push dword ptr [esi+4]
 call 0x6c4e50
 add esp,4
 mov dword ptr [esi+4],0
 mov dword ptr [esi+8],0
 mov dword ptr [esi+12],0
 inc ebx
 cmp ebx,2
 jb cleanup_bank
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
invalid:
 xor eax,eax
 ret
'''
    machine, symbols = assemble(asm, ADDRESS, 'prepare')
    if len(machine) > 4096:
        raise ValueError('Bounded assignment cache prototype RX page exceeded')
    return machine, symbols
