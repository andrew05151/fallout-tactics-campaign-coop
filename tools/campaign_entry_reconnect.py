"""Work in progress: retain native delivery/session state for original reconnect.

Explicit development candidate. Native launch requires matching independent
Sol acceptance followed by the required final Claude acceptance.
The shared nonce correlates sessions; it is not cryptographic authentication.
Native game passwords stay in owned native Strings in process memory only.
"""
from functools import lru_cache
import struct
from tools import campaign_entry_host as host
from tools import campaign_load_delivery as carrier
from tools import campaign_map_updates as maps
from tools import campaign_freeport_session_reset as sessions
from tools.campaign_freeport_debrief_patch import assemble

pe=host.pe
SOURCE_SHA='7af5e53a372188f4226d44063ff581663ae080d21335015feb9c256f9146f409'
ADDRESS=0x15c7000
DATA=host.DATA+128
STATE_BYTES=576
RESET_CALL=0x15bef9a
RESET_TARGET=0x15c01cf
MAP_SCOPE=0x15b002b


def fx(label,body,tail='ret'):
    return f'''
{label}:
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
 call {body}
 pop ebp
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 {tail}
'''


def receipt_source():
    """Only an existing successful Ready/Start permit can retain the receipt."""
    return f'''
permit:
 call {RESET_TARGET:#x}
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 cmp dword ptr [ebp+28],1
 jne permit_restore
 call latch
permit_restore:
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 ret

latch:
 cmp dword ptr [J],0
 jne done
 cmp dword ptr [0x948000],1
 jne done
 cmp dword ptr [0xd0a03c],1
 jne done
 cmp dword ptr [0x8bc384],0
 jne done
 cmp dword ptr [N],0
 jne done
 cmp dword ptr [C],0
 jne done
 mov eax,[Q+8]
 cmp eax,[F+16]
 jne done
 mov eax,[Q+4]
 cmp eax,1
 je latch_host
 cmp eax,2
 jne done
 cmp dword ptr [Q],4
 jne done
 cmp dword ptr [F+4],3
 jne done
 mov esi,[Q+16]
 mov eax,esi
 mov edx,0xac
 call readable
 test eax,eax
 jz done
 cmp dword ptr [esi],0x832aa4
 jne done
 mov eax,[Q+8]
 cmp [esi+0x48],eax
 jne done
 lea eax,[esi+0x10]
 mov [J+292],eax
 jmp latch_identity
latch_host:
 cmp dword ptr [Q],5
 jne done
 cmp dword ptr [F+4],1
 jne done
 mov esi,[Q+20]
 mov eax,esi
 mov edx,0xfb
 call readable
 test eax,eax
 jz done
 cmp dword ptr [esi],0x825260
 jne done
 lea eax,[esi+0x15]
 mov [J+292],eax
latch_identity:
 mov esi,Q+48
 mov ecx,4
 xor eax,eax
latch_nonce:
 or eax,[esi]
 add esi,4
 loop latch_nonce
 test eax,eax
 jz done
 mov eax,[Q+4]
 mov [J+4],eax
 mov eax,[Q+8]
 mov [J+8],eax
 mov eax,[Q+16]
 mov [J+12],eax
 mov esi,Q+24
 mov edi,J+16
 mov ecx,6
 rep movsd
 mov esi,Q+48
 mov edi,J+40
 mov ecx,4
 rep movsd
 mov esi,Q+84
 mov edi,J+56
 mov ecx,16
 rep movsd
 # A native String copy owns its own reference across original teardown.
 # Do not persist any password bytes, hashes or text in an observer/file.
 mov edi,J+124
 cmp dword ptr [J+4],2
 je latch_copy
 mov edi,J+128
latch_copy:
 mov esi,[J+292]
 mov eax,[esi]
 test eax,eax
 jz latch_failed
 sub eax,12
 mov edx,12
 call readable
 test eax,eax
 jz latch_failed
 mov eax,[esi]
 mov ecx,[eax-12]
 cmp ecx,1
 jl latch_failed
 cmp ecx,0x7ffffffe
 jae latch_failed
 # 6c8e80 is assignment, not construction: it releases the old destination.
 # Construct our zero-initialized owned slot before assigning a reference.
 push 0
 push 0
 mov ecx,edi
 call 0x6c8bf0
 push esi
 mov ecx,edi
 call 0x6c8e80
 cmp dword ptr [edi],0
 je latch_failed
 mov dword ptr [J+292],0
 # All 16 bytes of the already shared, non-secret native transfer nonce.
 # The room token is a correlation value, never a password or host identity.
 mov dword ptr [J+320],0x6f2d6f43
 mov word ptr [J+324],0x2070
 mov esi,J+40
 mov edi,J+326
 mov ecx,16
latch_hex:
 lodsb
 mov dl,al
 shr al,4
 and edx,15
 movzx eax,al
 mov al,[hex_digits+eax]
 stosb
 mov al,[hex_digits+edx]
 stosb
 loop latch_hex
 mov byte ptr [edi],0
 push dword ptr [0x82ea44]
 push J+320
 mov ecx,J+120
 call 0x6c8bf0
 cmp dword ptr [J+120],0
 je latch_failed
 inc dword ptr [J+232]
 mov dword ptr [J],1
 ret
latch_failed:
 mov dword ptr [J+228],1
 mov dword ptr [J],13
 ret
'''


def host_source():
    """Keep the original user's password while changing only the room token."""
    return f'''
host_ctor:
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 mov dword ptr [J+224],0
 cmp dword ptr [ebp+36],0x4a9a6c
 jne host_ctor_restore
 cmp dword ptr [J],2
 jne host_ctor_restore
 cmp dword ptr [J+4],1
 jne host_ctor_restore
 cmp dword ptr [J+120],0
 je host_ctor_restore
 cmp dword ptr [J+128],0
 je host_ctor_restore
 mov eax,[ebp+40]
 cmp eax,[F+12]
 jne host_ctor_restore
 call {host.code()[1]['scope']:#x}
 test eax,eax
 jz host_ctor_restore
 mov eax,[J+16]
 cmp eax,[C+8]
 jne host_ctor_restore
 mov eax,[J+20]
 cmp eax,[C+24]
 jne host_ctor_restore
 mov dword ptr [J+224],1
host_ctor_restore:
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 cmp dword ptr [J+224],1
 jne host_ctor_original
 # Original args remain on our caller's stack; duplicate only for this call.
 # The original constructor copies our separately owned name String.
 mov edx,[esp+4]
 push J+120
 push edx
 call 0x4aa890
 pushfd
 pushad
 mov ebp,esp
 sub esp,544
 and esp,-16
 fxsave [esp]
 fninit
 fldcw [esp]
 cld
 mov esi,[ebp+28]
 mov eax,esi
 mov edx,0x10c
 call readable
 test eax,eax
 jz host_ctor_finish
 cmp dword ptr [esi],0x8053bc
 jne host_ctor_finish
 mov eax,[F+12]
 cmp [esi+0x14],eax
 jne host_ctor_finish
 mov ecx,[esi+0x104]
 mov eax,ecx
 mov edx,0x14
 call readable
 test eax,eax
 jz host_ctor_finish
 mov ecx,[esi+0x104]
 mov eax,[ecx]
 # Original native Edit String setter, same interface used by the ctor.
 mov edx,0x7c
 call readable
 test eax,eax
 jz host_ctor_finish
 mov ecx,[esi+0x104]
 mov eax,[ecx]
 push J+128
 call dword ptr [eax+0x78]
 # Verify the same native getter the original Host callback later reads.
 push esi
 push J+368
 mov ecx,[esi+0x104]
 call 0x404a70
 mov esi,[J+368]
 mov edi,[J+128]
 call string_equal
 mov [J+132],eax
 mov ecx,J+368
 call release_string
 pop esi
 cmp dword ptr [J+132],1
 jne host_ctor_finish
 mov [J+136],esi
 mov dword ptr [J+132],1
 mov dword ptr [J],6
host_ctor_finish:
 fxrstor [esp]
 mov esp,ebp
 popad
 popfd
 ret 8
host_ctor_original:
 jmp 0x4aa890

# A new continuation never inherits permission to create an unprotected room
# from the earlier Host helper. Its retained password must already be applied.
host_loop:
 pushfd
 push eax
 cmp dword ptr [H],1
 jne host_loop_allowed
 cmp dword ptr [N],3
 je host_loop_continuation
 cmp dword ptr [N],4
 jne host_loop_allowed
host_loop_continuation:
 cmp dword ptr [J+4],1
 jne host_loop_manual
 cmp dword ptr [J],6
 jne host_loop_manual
 cmp dword ptr [J+132],1
 jne host_loop_manual
 mov eax,[J+136]
 cmp eax,[H+8]
 jne host_loop_manual
 pop eax
 popfd
 jmp {host.code()[1]['loop']:#x}
host_loop_allowed:
 pop eax
 popfd
 jmp {host.code()[1]['loop']:#x}
host_loop_manual:
 pop eax
 popfd
 jmp 0xd0d4b5
'''


def loss_source():
    return '''
loss_body:
 cmp dword ptr [J],2
 jne done
 cmp dword ptr [J+4],2
 jne done
 mov eax,[ebp+24]
 cmp eax,[J+8]
 jne done
 cmp eax,[F+16]
 jne done
 mov edx,0x255
 call readable
 test eax,eax
 jz done
 mov eax,[J+8]
 cmp dword ptr [eax],0x824ec0
 jne done
 mov edx,[eax+4]
 cmp edx,[J+12]
 jne done
 cmp byte ptr [eax+0x10b],38
 jne done
 cmp dword ptr [B],3
 jne done
 cmp dword ptr [A],2
 jne done
 cmp dword ptr [A+4],38
 jne done
 mov eax,[A+8]
 cmp eax,[J+8]
 jne done
 mov eax,[0x8bc564]
 cmp eax,[J+140]
 jne done
 cmp eax,[A+28]
 jne done
 mov eax,[0x8bdd2c]
 cmp eax,[J+152]
 jne done
 mov eax,[M+4]
 mov [J+160],eax
 mov eax,[M+8]
 mov [J+164],eax
 mov eax,[M+12]
 mov [J+168],eax
 mov eax,[M+16]
 mov [J+172],eax
 mov eax,[J+176]
 mov [J+180],eax
 mov dword ptr [J+156],0
 mov dword ptr [J],3
 ret

loss_dialog:
 pushfd
 cmp dword ptr [esp+4],0x6320ee
 jne loss_dialog_original
 cmp dword ptr [J],3
 jne loss_dialog_original
 cmp dword ptr [J+4],2
 jne loss_dialog_original
 push eax
 mov eax,[J+8]
 cmp edi,eax
 jne loss_dialog_pop
 add eax,9
 cmp eax,[esp+12]
 jne loss_dialog_pop
 # The exact original loss call site ignores the dialog result. Its own
 # String cleanup and native close(16) still execute after this return.
 inc dword ptr [J+236]
 mov dword ptr [J],4
 pop eax
 popfd
 ret
loss_dialog_pop:
 pop eax
loss_dialog_original:
 popfd
 jmp 0x660540

returned_body:
 cmp dword ptr [J],4
 jne done
 cmp dword ptr [J+4],2
 jne done
 cmp dword ptr [B],6
 jne done
 cmp dword ptr [A],3
 jne done
 mov eax,[A+8]
 cmp eax,[J+8]
 jne done
 mov dword ptr [J+156],1
 ret
'''


def map_and_menu_source():
    flow=host.entry.capture.load.flow.code()[1]
    return f'''
poll:
 cmp dword ptr [J+220],0
 jne done
 cmp dword ptr [J],1
 je qualify_map
 cmp dword ptr [J+4],1
 je host_poll
 cmp dword ptr [J+4],2
 jne done
 cmp dword ptr [J],4
 je wait_menu
 cmp dword ptr [J],5
 je request_join
 cmp dword ptr [J],7
 je discover
 cmp dword ptr [J],8
 je guest_delivery
 cmp dword ptr [J],9
 je mission_entered
 ret

qualify_map:
 call {MAP_SCOPE:#x}
 test eax,eax
 jz done
 mov eax,[W+12]
 cmp eax,[J+8]
 jne canceled
 mov eax,[W+28]
 cmp eax,[J+12]
 jne canceled
 cmp dword ptr [W+40],1
 jne canceled
 mov eax,1
 cmp dword ptr [J+4],1
 je qualify_role
 mov eax,38
qualify_role:
 cmp eax,[W+24]
 jne canceled
 mov eax,[W+4]
 mov [J+140],eax
 mov eax,[W+16]
 mov [J+144],eax
 mov eax,[W+20]
 mov [J+148],eax
 mov eax,[W+8]
 mov [J+152],eax
 mov dword ptr [J],2
 ret

wait_menu:
 cmp dword ptr [J+156],1
 jne done
 call menu_choice
 test eax,eax
 jz canceled
 cmp dword ptr [M],0
 jne done
 cmp dword ptr [B],6
 jne done
 cmp dword ptr [A],3
 jne done
 cmp dword ptr [0x8bc384],0
 jne done
 mov eax,[M+4]
 cmp eax,[J+160]
 jbe done
 mov esi,[M+24]
 mov eax,esi
 mov edx,0x124
 call readable
 test eax,eax
 jz done
 cmp dword ptr [esi],0x82e060
 jne done
 mov dword ptr [J],5
 mov dword ptr [J+220],1
 push 0
 mov ecx,esi
 call {flow['open_menu']:#x}
 mov dword ptr [J+220],0
 ret

menu_choice:
 mov eax,[J+176]
 cmp eax,[J+180]
 jne no
 mov eax,[M+12]
 cmp eax,[J+168]
 jne no
 mov eax,[M+16]
 cmp eax,[J+172]
 jne no
 mov eax,1
 ret
request_join:
 call menu_choice
 test eax,eax
 jz canceled
 cmp dword ptr [M],1
 jne canceled
 mov eax,[J+164]
 inc eax
 cmp eax,[M+8]
 jne canceled
 cmp dword ptr [F],5
 jne canceled
 cmp dword ptr [F+4],0
 jne canceled
 mov ecx,[F+8]
 mov eax,ecx
 mov edx,0xfa
 call readable
 test eax,eax
 jz canceled
 mov ecx,[F+8]
 cmp dword ptr [ecx],0x807868
 jne canceled
 # Publish before native Join blocks: its modal Pump must run discovery.
 mov dword ptr [J],7
 call dword ptr [0x7fc14c]
 mov [J+212],eax
 inc dword ptr [J+240]
 mov ecx,[F+8]
 push 0
 call {flow['join_game']:#x}
 ret

canceled:
 mov dword ptr [J+228],2
 mov dword ptr [J],13
 ret
no:
 xor eax,eax
 ret
yes:
 mov eax,1
 ret
done:
 ret
'''


def discovery_source():
    return '''
discover:
 call dword ptr [0x7fc14c]
 sub eax,[J+212]
 cmp eax,30000
 jae discovery_timeout
 call menu_choice
 test eax,eax
 jz canceled
 mov eax,[J+164]
 inc eax
 cmp eax,[M+8]
 jne canceled
 cmp dword ptr [M],1
 jne canceled
 cmp dword ptr [F+4],3
 jne canceled
 cmp dword ptr [F],1
 jne done
 cmp dword ptr [0x8bc384],0
 jne canceled
 mov esi,[F+12]
 mov eax,esi
 mov edx,0x13e
 call readable
 test eax,eax
 jz done
 cmp dword ptr [esi],0x805228
 jne canceled
 mov eax,[esi+0x100]
 cmp eax,[F+16]
 jne canceled
 mov edx,0x255
 call readable
 test eax,eax
 jz canceled
 mov eax,[F+16]
 cmp dword ptr [eax],0x824ec0
 jne canceled
 cmp dword ptr [eax+9],0x824d34
 jne canceled
 cmp byte ptr [eax+8],0
 jne canceled
 # Never install a connection or select a row beneath a foreign modal.
 cmp byte ptr [esi+0xf8],1
 jne done
 mov al,[esi+0xf7]
 and al,0x30
 cmp al,0x30
 jne done
 mov eax,[esi+0xb7]
 mov edx,0x177
 call readable
 test eax,eax
 jz canceled
 mov eax,[esi+0xb7]
 cmp [eax+0x173],esi
 jne done
 cmp dword ptr [J+184],0
 jne discovery_bound
 mov [J+184],esi
 mov eax,[F+16]
 mov [J+188],eax
 jmp discovery_current
discovery_bound:
 cmp esi,[J+184]
 jne canceled
 mov eax,[F+16]
 cmp eax,[J+188]
 jne canceled
discovery_current:
 cmp dword ptr [J+280],0
 jne discovery_initialized
 cmp dword ptr [J+124],0
 je canceled
 mov dword ptr [J+220],1
 # Restore only this new native cfg's String and original TCP init route.
 # The retained endpoint was supplied to the previous accepted Provider;
 # neither the global preference nor a guessed address is substituted.
 push J+124
 lea ecx,[esi+0x135]
 call 0x6c8e80
 lea eax,[esi+0x135]
 push eax
 mov ecx,[J+188]
 call 0x635cb0
 mov dword ptr [J+280],1
 mov dword ptr [J+220],0
 ret
discovery_initialized:
 mov eax,[J+188]
 mov edi,[eax+4]
 mov eax,edi
 mov edx,0xac
 call readable
 test eax,eax
 jz done
 cmp dword ptr [edi],0x832aa4
 jne canceled
 # Native +48 becomes meaningful only after successful Join (759505).
 # Discovery uses the newly bound Client's initialized, unjoined Provider.
 # The post-Join new_guest path still requires its exact +48 Client owner.
 cmp byte ptr [edi+0x18],1
 jne done
 cmp byte ptr [edi+0x1a],0
 jne canceled
 cmp byte ptr [edi+0x1b],0
 jne canceled
 cmp dword ptr [J+192],0
 je discovery_provider
 cmp edi,[J+192]
 jne canceled
discovery_provider:
 mov [J+192],edi
 push esi
 push edi
 mov esi,[edi+0x10]
 mov edi,[J+124]
 call string_equal
 pop edi
 pop esi
 test eax,eax
 jz canceled
 call dword ptr [0x7fc14c]
 mov edx,eax
 sub eax,[J+216]
 cmp eax,200
 jb done
 mov [J+216],edx
 inc dword ptr [J+252]
 mov dword ptr [J+220],1
 mov esi,[J+184]
 mov edi,[esi+0x125]
 mov eax,edi
 mov edx,0x113
 call readable
 test eax,eax
 jz discovery_cancel
 cmp dword ptr [edi],0x800a68
 jne discovery_cancel
 mov eax,[edi+0x103]
 mov edx,[edi+0x107]
 cmp edx,eax
 jb discovery_cancel
 cmp edx,[edi+0x10b]
 ja discovery_cancel
 sub edx,eax
 test edx,3
 jnz discovery_cancel
 shr edx,2
 cmp edx,64
 ja discovery_cancel
 mov [J+296],edx
 test edx,edx
 jz discovery_vector_valid
 shl edx,2
 mov eax,[edi+0x103]
 call readable
 test eax,eax
 jz discovery_cancel
discovery_vector_valid:
 mov dword ptr [J+256],0
 xor ebx,ebx
scan_row:
 cmp ebx,[J+296]
 jae scan_end
 push ebx
 mov ecx,edi
 call 0x6cdf30
 call token_row
 cmp eax,-1
 je discovery_cancel
 test eax,eax
 jz scan_next
 inc dword ptr [J+256]
 mov [J+260],ebx
 mov [J+264],esi
 mov eax,[esi+0x134]
 add eax,0x25
 push esi
 mov esi,eax
 push edi
 mov edi,J+196
 mov ecx,4
 rep movsd
 pop edi
 pop esi
scan_next:
 inc ebx
 jmp scan_row
scan_end:
 # Revalidate the count through the actual indexed getter. Its ABI is RET4;
 # the selected getter 6cde60 below has no argument and plain RET.
 push dword ptr [J+296]
 mov ecx,edi
 call 0x6cdf30
 test eax,eax
 jnz discovery_cancel
 cmp dword ptr [J+256],0
 je discovery_wait
 cmp dword ptr [J+256],1
 jne discovery_cancel
 push 0
 push dword ptr [J+260]
 mov ecx,edi
 call 0x6cded0
 mov ecx,edi
 call 0x6cde60
 cmp eax,[J+264]
 jne discovery_cancel
 call token_row
 cmp eax,1
 jne discovery_cancel
 mov esi,[esi+0x134]
 add esi,0x25
 mov edi,J+196
 mov ecx,4
 repe cmpsd
 jne discovery_cancel
 # The original callback performs the real native GUID join and any original
 # password prompt. A required password is never guessed or auto-acknowledged.
 mov dword ptr [J],8
 call dword ptr [0x7fc14c]
 mov [J+212],eax
 push 0
 mov ecx,[J+184]
 call 0x4a9820
 mov dword ptr [J+220],0
 mov eax,[J+188]
 cmp byte ptr [eax+8],1
 jne canceled
 call dword ptr [0x7fc14c]
 mov [J+212],eax
 ret
discovery_wait:
 mov dword ptr [J+220],0
 call dword ptr [0x7fc14c]
 sub eax,[J+212]
 cmp eax,30000
 jb done
 jmp discovery_timeout
discovery_timeout:
 mov dword ptr [J+220],0
 mov dword ptr [J+228],3
 mov dword ptr [J],13
 ret
discovery_cancel:
 mov dword ptr [J+220],0
 jmp canceled

# EAX=current row. Return EAX=1 only for the full exact room String and a
# readable current cloned descriptor. ESI=row is returned for immediate use.
token_row:
 push ebx
 push edi
 mov esi,eax
 mov edx,0x140
 call readable
 test eax,eax
 jz token_row_bad
 cmp dword ptr [esi],0x8056e4
 jne token_row_bad
 mov eax,[esi+0x134]
 mov edx,0x85
 call readable
 test eax,eax
 jz token_row_bad
 mov eax,[esi+0x134]
 cmp dword ptr [eax],0x833768
 jne token_row_bad
 mov ecx,[eax+0x25]
 or ecx,[eax+0x29]
 or ecx,[eax+0x2d]
 or ecx,[eax+0x31]
 jz token_row_bad
 mov ebx,[eax+8]
 mov eax,ebx
 sub eax,12
 mov edx,12
 call readable
 test eax,eax
 jz token_row_bad
 cmp dword ptr [ebx-4],38
 jne token_row_no
 mov eax,ebx
 mov edx,78
 call readable
 test eax,eax
 jz token_row_bad
 mov edi,[J+120]
 cmp dword ptr [edi-4],38
 jne token_row_bad
 push esi
 mov esi,ebx
 mov ecx,39
 repe cmpsw
 pop esi
 jne token_row_no
 mov eax,1
 jmp token_row_return
token_row_bad:
 mov eax,-1
 jmp token_row_return
token_row_no:
 xor eax,eax
token_row_return:
 pop edi
 pop ebx
 ret
'''


def delivery_source():
    return '''
guest_delivery:
 call dword ptr [0x7fc14c]
 sub eax,[J+212]
 cmp eax,120000
 jae discovery_timeout
 call new_guest
 test eax,eax
 jz done
 cmp dword ptr [Q],4
 jne done
 cmp dword ptr [0xd0a03c],2
 jne canceled
 call new_binding
 test eax,eax
 jz canceled
 call bind_new_receipt
 mov byte ptr [J+312],1
 mov dword ptr [J],9
 inc dword ptr [J+244]
 mov dword ptr [J+220],1
 push J+304
 mov ecx,[Q+12]
 call 0x484ae0
 mov dword ptr [J+220],0
 mov eax,[J+188]
 cmp byte ptr [eax+0x104],1
 jne canceled
 ret

new_guest:
 cmp dword ptr [M],1
 jne no
 cmp dword ptr [F+4],3
 jne no
 mov eax,[F+16]
 cmp eax,[J+188]
 jne no
 cmp eax,[Q+8]
 jne no
 mov edx,0x255
 call readable
 test eax,eax
 jz no
 mov ecx,[J+188]
 cmp dword ptr [ecx],0x824ec0
 jne no
 cmp byte ptr [ecx+8],1
 jne no
 cmp byte ptr [ecx+0x10b],38
 jne no
 cmp word ptr [ecx+0x138],8
 jne no
 cmp dword ptr [ecx+0x248],0
 jne no
 cmp dword ptr [ecx+0x130],0
 je no
 cmp dword ptr [ecx+0x130],1
 je no
 mov eax,[ecx+4]
 cmp eax,[J+192]
 jne no
 cmp eax,[Q+16]
 jne no
 cmp dword ptr [Q+4],2
 jne no
 mov edx,0xac
 call readable
 test eax,eax
 jz no
 mov eax,[J+192]
 cmp dword ptr [eax],0x832aa4
 jne no
 mov ecx,[J+188]
 cmp [eax+0x48],ecx
 jne no
 jmp yes

# The new native request is exactly the next host epoch in the same process.
# Refuse reuse of the old nonce/package; the existing carrier still validates
# actual Provider/member sender, complete envelope and preparation digest.
new_binding:
 mov eax,[J+16]
 cmp eax,-1
 je no
 inc eax
 cmp eax,[Q+24]
 jne no
 mov eax,[J+20]
 cmp eax,[Q+28]
 jne no
 mov esi,Q+48
 mov edi,J+40
 mov ecx,4
 repe cmpsd
 je no
 mov esi,Q+84
 mov edi,J+56
 mov ecx,8
 repe cmpsd
 je no
 jmp yes
bind_new_receipt:
 mov esi,Q+24
 mov edi,J+384
 mov ecx,6
 rep movsd
 mov esi,Q+48
 mov ecx,4
 rep movsd
 mov esi,Q+84
 mov ecx,16
 rep movsd
 mov dword ptr [J+488],1
 ret

host_poll:
 cmp dword ptr [J],6
 je host_lobby
 cmp dword ptr [J],8
 je host_delivery
 cmp dword ptr [J],10
 je mission_entered
 ret
host_lobby:
 cmp dword ptr [H],2
 jne done
 cmp dword ptr [H+24],1
 jne canceled
 cmp dword ptr [J+132],1
 jne canceled
 cmp dword ptr [F],3
 jne done
 cmp dword ptr [F+24],0
 jne done
 cmp dword ptr [F+4],1
 jne canceled
 mov dword ptr [J],8
 ret
host_delivery:
 cmp dword ptr [M],1
 jne done
 cmp dword ptr [0x8bc384],0
 jne done
 cmp dword ptr [Q+4],1
 jne done
 cmp dword ptr [Q],5
 jne done
 cmp dword ptr [F+4],1
 jne canceled
 mov eax,[F+16]
 cmp eax,[Q+8]
 jne canceled
 cmp dword ptr [L],3
 jne canceled
 mov eax,[Q+24]
 cmp eax,[N+28]
 jne canceled
 cmp dword ptr [0xd0a03c],2
 jne canceled
 call new_binding
 test eax,eax
 jz canceled
 mov esi,Q+84
 mov edi,N+80
 mov ecx,8
 repe cmpsd
 jne canceled
 call all_ready
 test eax,eax
 jz done
 call bind_new_receipt
 mov dword ptr [J],10
 inc dword ptr [J+248]
 mov dword ptr [J+220],1
 push 0
 mov ecx,[Q+12]
 call 0x484850
 mov dword ptr [J+220],0
 ret

mission_entered:
 cmp dword ptr [0xd02000],2
 jne done
 cmp dword ptr [0x8bc384],0
 je done
 cmp dword ptr [M],1
 jne done
 mov eax,[F+16]
 cmp dword ptr [J+4],2
 jne mission_host
 cmp eax,[J+188]
 jne done
 jmp mission_current
mission_host:
 cmp eax,[H+16]
 jne done
mission_current:
 mov eax,[0x8bc564]
 mov edx,0x800
 call readable
 test eax,eax
 jz done
 mov eax,[0x8bc564]
 cmp byte ptr [eax+0x7c9],1
 jne done
 mov ecx,[eax+0x737]
 sub ecx,[eax+0x733]
 cmp ecx,39*349
 jne done
 mov dword ptr [J],11
 ret
'''


def readiness_source():
    return '''
# Read-only mirror of the original 4848c1 Client readiness scan and the
# additional active-Server readiness scan in 63f0d3. Neither starts anything.
# The actual native callback subsequently rechecks permission and readiness.
all_ready:
 mov esi,[Q+8]
 mov eax,esi
 mov edx,0x255
 call readable
 test eax,eax
 jz no
 cmp dword ptr [esi],0x824ec0
 jne no
 mov edi,[Q+20]
 mov eax,edi
 mov edx,0xfb
 call readable
 test eax,eax
 jz no
 cmp dword ptr [edi],0x825260
 jne no
 cmp [esi+0x248],edi
 jne no
 mov eax,[Q+12]
 mov edx,0x12b
 call readable
 test eax,eax
 jz no
 mov eax,[Q+12]
 cmp dword ptr [eax],0x802e78
 jne no
 cmp [eax+0x107],esi
 jne no
 cmp [eax+0x10b],edi
 jne no
 cmp dword ptr [eax+0x10f],0
 jne no
 mov eax,[esi+0x130]
 cmp eax,1
 jne no
 mov [J+496],eax
 mov eax,[Q+180]
 cmp eax,1
 jbe no
 cmp eax,255
 ja no
 mov [J+500],eax
 mov ebx,[esi+0x142]
 mov eax,ebx
 mov edx,8
 call readable
 test eax,eax
 jz no
 mov esi,[ebx]
 xor edi,edi
 mov dword ptr [J+268],0
ready_client:
 cmp esi,ebx
 je ready_client_end
 cmp dword ptr [J+268],2
 jae no
 mov eax,esi
 mov edx,0x40
 call readable
 test eax,eax
 jz no
 cmp byte ptr [esi+9],0
 je no
 mov eax,[esi+0x35]
 cmp eax,[J+496]
 je ready_client_host
 cmp eax,[J+500]
 jne no
 test edi,2
 jnz no
 or edi,2
 jmp ready_client_next
ready_client_host:
 test edi,1
 jnz no
 or edi,1
ready_client_next:
 inc dword ptr [J+268]
 mov eax,[esi]
 mov edx,8
 call readable
 test eax,eax
 jz no
 mov eax,[esi]
 cmp [eax+4],esi
 jne no
 mov esi,eax
 jmp ready_client
ready_client_end:
 cmp edi,3
 jne no
 cmp dword ptr [J+268],2
 jne no
 mov eax,[Q+20]
 mov ebx,[eax+0xdb]
 mov eax,ebx
 mov edx,8
 call readable
 test eax,eax
 jz no
 mov esi,[ebx]
 xor edi,edi
 mov dword ptr [J+272],0
ready_server:
 cmp esi,ebx
 je ready_server_end
 cmp dword ptr [J+272],2
 jae no
 mov eax,esi
 mov edx,0x40
 call readable
 test eax,eax
 jz no
 mov eax,[esi+0x35]
 cmp eax,[J+496]
 je ready_server_host
 cmp eax,[J+500]
 jne no
 test edi,2
 jnz no
 or edi,2
 mov eax,[esi+0x31]
 cmp eax,[Q+184]
 jne no
 jmp ready_server_flags
ready_server_host:
 test edi,1
 jnz no
 or edi,1
ready_server_flags:
 cmp byte ptr [esi+8],0
 je ready_server_next
 cmp byte ptr [esi+0xf],0
 je ready_server_next
 cmp byte ptr [esi+9],0
 je no
ready_server_next:
 inc dword ptr [J+272]
 mov eax,[esi]
 mov edx,8
 call readable
 test eax,eax
 jz no
 mov eax,[esi]
 cmp [eax+4],esi
 jne no
 mov esi,eax
 jmp ready_server
ready_server_end:
 cmp edi,3
 jne no
 cmp dword ptr [J+272],2
 jne no
 jmp yes
'''


def string_source():
    return '''
# ESI/EDI are independently owned native String data pointers. This comparison
# is used only in memory. In particular no password contents/length/hash escape.
string_equal:
 push esi
 push edi
 push ebx
 test esi,esi
 jz string_no
 test edi,edi
 jz string_no
 mov eax,esi
 sub eax,12
 mov edx,12
 call readable
 test eax,eax
 jz string_no
 mov eax,edi
 sub eax,12
 mov edx,12
 call readable
 test eax,eax
 jz string_no
 mov ebx,[esi-4]
 cmp ebx,256
 ja string_no
 cmp ebx,[edi-4]
 jne string_no
 lea edx,[ebx*2+2]
 mov eax,esi
 call readable
 test eax,eax
 jz string_no
 mov eax,edi
 call readable
 test eax,eax
 jz string_no
 lea ecx,[ebx+1]
 repe cmpsw
 jne string_no
 mov eax,1
 jmp string_return
string_no:
 xor eax,eax
string_return:
 pop ebx
 pop edi
 pop esi
 ret
'''


@lru_cache(maxsize=1)
def code():
    readable=host.entry.capture.departure.cache_code()[1]['readable']
    release=host.entry.capture.load.flow.code()[1]['release_string']
    prefix=f'''.intel_syntax noprefix
.section .text,"ax"
.global permit,pump,host_ctor,host_loop,loss_detach,loss_dialog,returned
.equ J,{DATA:#x}
.equ H,{host.DATA:#x}
.equ N,{host.entry.DATA:#x}
.equ C,{host.entry.capture.DATA:#x}
.equ L,{host.entry.capture.load.DATA:#x}
.equ F,{host.entry.capture.load.flow.DATA:#x}
.equ B,{host.entry.capture.departure.DATA:#x}
.equ A,{maps.maps.DATA:#x}
.equ W,{maps.DATA:#x}
.equ Q,{carrier.DATA:#x}
.equ M,0x948000
readable:
 jmp {readable:#x}
release_string:
 jmp {release:#x}
'''
    choices=''
    for _,_,label in host.entry.CALLBACKS:
        previous=host.entry.code()[1][label]
        choices+=f'''
{label}:
 pushfd
 inc dword ptr [J+176]
 popfd
 jmp {previous:#x}
'''
    asm=(prefix+receipt_source()+host_source()+loss_source()+map_and_menu_source()
         +discovery_source()+delivery_source()+readiness_source()+string_source()
         +fx('pump','poll',f"jmp {host.entry.code()[1]['pump']:#x}")
         +fx('loss_detach','loss_body','jmp 0x7286e0')
         +fx('returned','returned_body','jmp 0x15b4000')
         +choices+'\nhex_digits:.ascii "0123456789abcdef"\n')
    machine,symbols=assemble(asm,ADDRESS,'pump')
    if len(machine)>8192:raise ValueError('Bounded native reconnect helper required')
    return machine,symbols,asm


def transform(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact native13 Host parent required')
    position=host.entry.capture.terminal.runtime.reuse._position
    k=position(raw,DATA)
    if raw[k:k+STATE_BYTES]!=bytes(STATE_BYTES):
        raise ValueError('Unused final intermission scratch required')
    machine,symbols,asm=code();out=bytearray(raw);hooks=[]
    targets=((RESET_CALL,5,0xe8,RESET_TARGET,'permit'),
        (0x705370,8,0xe9,host.entry.code()[1]['pump'],'pump'),
        (0x4a9a67,5,0xe8,0x4aa890,'host_ctor'),
        (0x736f90,5,0xe9,host.code()[1]['loop'],'host_loop'),
        (0x63209b,5,0xe8,0x7286e0,'loss_detach'),
        (0x6320e9,5,0xe8,0x660540,'loss_dialog'),
        (0x6c0c83,6,0xe9,0x15b4000,'returned'))
    for address,size,op,old,label in targets:
        at=position(raw,address)
        expected=bytes([op])+struct.pack('<i',old-address-5)+b'\x90'*(size-5)
        if raw[at:at+size]!=expected:raise ValueError('Exact reconnect predecessor required: '+label)
        out[at:at+size]=bytes([op])+struct.pack('<i',symbols[label]-address-5)+b'\x90'*(size-5)
        hooks.append(dict(address=address,bytes=size,previous_bytes=expected.hex(),
            previous_router=old,router=symbols[label],label='entry_reconnect_'+label))
    for address,_,label in host.entry.CALLBACKS:
        at=position(raw,address);old=host.entry.code()[1][label]
        if raw[at-1:at+4]!=b'\xbd'+struct.pack('<I',old):
            raise ValueError('Exact existing MainMenu cancellation delegate required')
        struct.pack_into('<I',out,at,symbols[label])
        hooks.append(dict(address=address,bytes=4,previous_bytes=raw[at:at+4].hex(),
            previous_router=old,router=symbols[label],label='entry_reconnect_'+label))
    h,opt,table=pe.pe._headers(raw);last=pe.sections(raw)[-1]
    if (last.name!='.rtfp' or last.flags!=0x60000020 or last.size!=49152
            or last.raw_size!=49152 or last.raw+last.raw_size!=len(raw)
            or struct.unpack_from('<I',raw,opt+56)[0]!=ADDRESS-pe.BASE):
        raise ValueError('Exact final native13 RX allocation required')
    out+=machine+bytes(8192-len(machine));header=table+(len(pe.sections(raw))-1)*40
    for field in (8,16):struct.pack_into('<I',out,header+field,last.size+8192)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+8192)
    struct.pack_into('<I',out,opt+56,ADDRESS-pe.BASE+8192)
    return bytes(out),dict(parent_sha256=SOURCE_SHA,executable_sha256=pe.sha(out),
        address=ADDRESS,data=DATA,state_bytes=STATE_BYTES,bytes=len(machine),
        helper_sha256=pe.sha(machine),symbols=symbols,hooks=hooks,
        limits='Offline candidate. Source review, native lifecycle/password/readiness and paired admission remain pending; one-shot per process.'),asm


def snapshot(memory):
    # Never expose password/endpoint Strings, their pointers, contents or hashes.
    offsets={'state':0,'role':4,'old_client':8,'old_provider':12,'old_sequence':16,
        'host_pid':20,'password_applied':132,'old_world':140,'old_loop_returned':156,
        'menu_cancellations':176,'new_cfg':184,'new_client':188,'new_provider':192,
        'busy':220,'error':228,'latched':232,'loss_ack_calls':236,'join_calls':240,
        'ready_calls':244,'start_calls':248,'discovery_polls':252,'matching_rooms':256,
        'client_ready_rows':268,'server_ready_rows':272,'endpoint_initialized':280,
        'new_receipt_bound':488}
    return {name:memory.u32(DATA+offset)for name,offset in offsets.items()}
