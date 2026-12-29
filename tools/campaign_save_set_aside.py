"""Release V1: writing a save never loses the save that was there (owner's third review, Astra 1).

Three stock behaviours lose a good save: the Save window deletes the chosen entry's file before it calls a writer and the
target's file after a refusal (also when no writer opened it); the writers truncate the file they open, so anything that stops a
write leaves no complete save; and the tactical writer answers success whenever its file could be opened, the campaign writer
tests its stream before the last buffered block is written.

* At the writers (``0x6a1600`` campaign, ``0x4ea450`` tactical), so for the Save window, quick save and every automatic save:
  when the file about to be truncated exists in the player's save folder, it is first renamed to ``<name>.sav.fotold``.  While
  that writer runs, a failed or short ``WriteFile`` of that one handle is noted, the handle is flushed before it is closed, and a
  failed flush or close is noted too.  When the writer answers success, nothing failed and the new file is there with content,
  the set-aside file is removed; otherwise the partial file is replaced by it, under its own name, with its bytes and time, and
  the writer answers failure.  A read-only file or a failed rename writes nothing.
* Another program (a virus scanner, a sync client) can hold a file for a moment: a rename or removal refused for that reason is
  tried again for a short while.  If the set-aside file of a complete save can still not be removed, an empty
  ``<name>.sav.fotdone`` beside it says that it is superseded; it is removed with that mark before the name is saved again.
* The Save window no longer deletes anything itself before a writer or after a failure.  The chosen entry, when it has another
  name than the target, is deleted after a successful save (the stock result).

What a successful save writes is unchanged.  Nothing here reads or changes the simulation; a Guest writes no save.

The launcher's recovery (``campaign_save_recovery``) restores a ``.fotold`` file that an interrupted save left behind; the same
rule applies here when that name is saved again: the unconfirmed target is kept as ``<name>.sav.fotnew`` and the set-aside file
is again the previous save.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

# Writable words (32 bytes): +0 the thread whose writer's open is running, +4 the real path being written (a held String), +8 its Win32
# handle, +c a write or close of it failed, +10 a previous file was set aside, +14 the set-aside was refused, +18 the Save
# window's chosen entry, +1c the thread that opened the handle.  Only that handle on that thread is watched.
STATE, STATE_SIZE = state.V1_SAVES, 0x20
MODE, PATH, HANDLE, FAILED, HAD, REFUSED, CHOSEN, THREAD = (STATE + at for at in range(0, 0x20, 4))
TEB_THREAD = 0x24                   # fs:[0x24] is the current thread's id

FS, FS_OPEN, FS_DELETE, TO_NARROW, FREE, CRT_OPEN, MESSAGE_CLEAR = 0x8bdf20, 0x6d4b50, 0x6d4c10, 0x6d5af0, 0x6c4e50, 0x7a71be, 0x6c8e80
OSFHND = 0x8bfdc0
# KERNEL32 import cells
FLUSH, WRITE, ATTRIBUTES, DELETE = 0x7fc0dc, 0x7fc0e0, 0x7fc0f0, 0x7fc114
CREATE, CLOSE, ERROR, PROC, MODULE, SLEEP = 0x7fc118, 0x7fc178, 0x7fc17c, 0x7fc194, 0x7fc198, 0x7fc19c
# A rename or removal refused because another program holds the file (sharing violation, access denied) is tried TRIES times,
# PAUSE milliseconds apart: at most about one second over everything one save does.
TRIES, PAUSE = 6, 40

# (site, stock bytes, label, opcode); an ``e8``/``e9`` of 5 bytes followed by NOPs up to the stock length
SITES = (
    (0x72ca9a, 'e81fa70700', 'open_c', 0xe8),            # disk provider: call _open(path, flags, pmode)
    (0x6a1742, 'e809340300', 'open_call', 0xe8),         # campaign writer: call FS open for writing
    (0x4ea497, 'e8b4a61e00', 'open_call', 0xe8),         # tactical writer: the same
    (0x6a1db2, '8b8c24c8000000', 'end_campaign', 0xe9),  # campaign writer: its one epilogue
    (0x4eaeae, '8b8c24b0000000', 'end_tactical', 0xe9),  # tactical writer: its one epilogue
    (0x7a8372, 'ff15e0c07f00', 'write_call', 0xe8),      # CRT _write, text mode
    (0x7a83d7, 'ff15e0c07f00', 'write_call', 0xe8),      # CRT _write, binary mode
    (0x7a858c, 'ff1578c17f00', 'close_call', 0xe8),      # CRT _close
    (0x4be397, 'e874682100', 'dlg_chosen', 0xe8),        # Save window: delete of the chosen entry, before the writer
    (0x4be540, 'e8cb662100', 'dlg_failed', 0xe8),        # Save window: delete of the target after a failure
    (0x4be551, 'e82aa92000', 'dlg_saved', 0xe8),         # Save window: the successful end
)
HOOK_SPANS = tuple((site, len(bytes.fromhex(old))) for site, old, _, _ in SITES)


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global open_c, open_call, end_campaign, end_tactical, write_call, close_call, dlg_chosen, dlg_failed, dlg_saved, prepare, commit

# The writers' open of the file they are about to write (thiscall, two arguments).
open_call:
 push dword ptr fs:[{TEB_THREAD:#x}]
 pop dword ptr [{MODE:#x}]
 mov dword ptr [{REFUSED:#x}],0
 mov dword ptr [{PATH:#x}],0
 mov dword ptr [{HANDLE:#x}],0
 push dword ptr [esp+8]
 push dword ptr [esp+8]
 call {FS_OPEN:#x}
 mov dword ptr [{MODE:#x}],0
 ret 8

# _open(path, flags, pmode) of the disk provider.  Only a writer's truncating open is guarded.
open_c:
 mov eax,fs:[{TEB_THREAD:#x}]
 cmp eax,[{MODE:#x}]
 jne to_open
 test dword ptr [esp+8],0x200
 jz to_open
 cmp dword ptr [{PATH:#x}],0
 jne to_open
 cmp dword ptr [{REFUSED:#x}],0
 jne refuse_now
 push ebx
 push esi
 mov esi,[esp+12]
 call prepare
 test eax,eax
 jz refused
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 call {CRT_OPEN:#x}
 add esp,12
 mov ebx,eax
 test ebx,ebx
 js not_opened
 mov [{PATH:#x}],esi
 inc dword ptr [esi-12]
 mov eax,ebx
 sar eax,5
 mov eax,[eax*4+{OSFHND:#x}]
 mov ecx,ebx
 and ecx,31
 mov eax,[eax+ecx*8]
 mov ecx,fs:[{TEB_THREAD:#x}]
 mov [{THREAD:#x}],ecx
 mov [{HANDLE:#x}],eax
 mov dword ptr [{FAILED:#x}],0
 jmp opened
not_opened:
 cmp dword ptr [{HAD:#x}],1
 jne opened
 call restore
opened:
 mov eax,ebx
 pop esi
 pop ebx
 ret
refused:
 mov dword ptr [{REFUSED:#x}],1
 pop esi
 pop ebx
refuse_now:
 or eax,-1
 ret
to_open:
 jmp {CRT_OPEN:#x}

# ESI = the path: move what is there out of the writer's way.  EAX 1 = write, 0 = write nothing.
prepare:
 push edi
 push ebp
 sub esp,1200
 mov edi,esp
 lea ebp,[esp+600]
 mov dword ptr [{HAD:#x}],2
 call in_saves
 jne may_write
 mov dword ptr [{HAD:#x}],0
 mov edx,offset s_old
 call join
 push edi
 mov edi,ebp
 mov edx,offset s_done
 call join
 pop edi
 mov eax,ebp
 call content
 test eax,eax
 jnz unmarked
 mov eax,esi
 call attributes
 cmp eax,-1
 je drop_mark
 mov eax,edi
 call attributes
 cmp eax,-1
 je drop_mark
 mov eax,edi
 call delete
 test eax,eax
 jz refuse_write
drop_mark:
 mov eax,ebp
 call delete
 test eax,eax
 jz refuse_write
unmarked:
 mov eax,edi
 call attributes
 cmp eax,-1
 je no_aside
 mov eax,esi
 call attributes
 cmp eax,-1
 je had
 push edi
 mov edi,ebp
 mov edx,offset s_new
 call join
 pop edi
 mov byte ptr [ecx+1],0
find_free:
 push ecx
 mov eax,ebp
 call attributes
 pop ecx
 cmp eax,-1
 je free_name
 cmp byte ptr [ecx],0
 jne next_digit
 mov byte ptr [ecx],'2'
 jmp find_free
next_digit:
 inc byte ptr [ecx]
 cmp byte ptr [ecx],'9'
 jbe find_free
 jmp refuse_write
free_name:
 mov eax,esi
 mov edx,ebp
 mov ecx,8
 call move
 test eax,eax
 jz refuse_write
 jmp had
no_aside:
 mov eax,esi
 call attributes
 cmp eax,-1
 je may_write
 test al,1
 jnz refuse_write
 mov eax,esi
 call content
 test eax,eax
 jz may_write
 mov eax,esi
 mov edx,edi
 mov ecx,8
 call move
 test eax,eax
 jz refuse_write
had:
 mov dword ptr [{HAD:#x}],1
may_write:
 mov eax,1
 jmp prepared
refuse_write:
 xor eax,eax
prepared:
 add esp,1200
 pop ebp
 pop edi
 ret

# ESI = the path: ZF set when its folder is the player's save folder ("...user/save/<file>", either separator, any case).
# Only there is a file set aside or removed: the other files the writers write (the running campaign's map exports, the
# launcher's capture folder) are packed or listed as they are, and only a failed write is reported for them.
in_saves:
 push edi
 mov edi,esi
 xor ecx,ecx
find_end:
 mov al,[edi]
 test al,al
 jz found_end
 inc edi
 cmp al,'/'
 je mark
 cmp al,92
 jne find_end
mark:
 lea ecx,[edi-1]
 jmp find_end
found_end:
 test ecx,ecx
 jz outside
 mov edi,ecx
 sub edi,9
 cmp edi,esi
 jb outside
 je at_start
 mov al,[edi-1]
 cmp al,'/'
 je at_start
 cmp al,92
 jne outside
at_start:
 mov eax,[edi]
 or eax,0x20202020
 cmp eax,0x72657375
 jne outside
 mov al,[edi+4]
 cmp al,'/'
 je middle
 cmp al,92
 jne outside
middle:
 mov eax,[edi+5]
 or eax,0x20202020
 cmp eax,0x65766173
 pop edi
 ret
outside:
 or edi,edi
 pop edi
 ret

# EAX = a path: -1 nothing there, 0 an empty file, 1 a file with content.  GetFileAttributesExA reads the file's own size
# (NTFS can answer FindFirstFileA with a stale one while another program has the file open), and it needs no opening that a
# program holding the file could refuse (an automatic save holds the empty file that reserves its name).
content:
 push esi
 mov esi,eax
 sub esp,36
 push offset s_kernel
 call dword ptr [{MODULE:#x}]
 push offset s_attributes
 push eax
 call dword ptr [{PROC:#x}]
 test eax,eax
 jz content_none
 mov edx,esp
 push edx
 push 0
 push esi
 call eax
 test eax,eax
 jz content_none
 mov eax,[esp+28]
 or eax,[esp+32]
 jz content_known
 mov eax,1
 jmp content_known
content_none:
 or eax,-1
content_known:
 add esp,36
 pop esi
 ret

# ESI = the path: the set-aside file takes its name again.
restore:
 push edi
 sub esp,600
 mov edi,esp
 mov edx,offset s_old
 call join
 mov eax,edi
 mov edx,esi
 mov ecx,9
 call move
 add esp,600
 pop edi
 ret

# ESI = the path, AL = the writer's answer.  Returns AL = whether the new save stands.
commit:
 push edi
 push ebp
 sub esp,1200
 mov edi,esp
 lea ebp,[esp+600]
 test al,al
 jz bad
 cmp dword ptr [{FAILED:#x}],0
 jne bad
 cmp dword ptr [{HAD:#x}],2
 je good
 mov eax,esi
 call content
 cmp eax,1
 jne bad
 cmp dword ptr [{HAD:#x}],1
 jne good
 mov edx,offset s_old
 call join
 push edi
 mov edi,ebp
 mov edx,offset s_done
 call join
 pop edi
 mov eax,edi
 mov edx,ebp
 mov ecx,9
 call move
 test eax,eax
 jz drop_aside
 mov eax,ebp
 call delete
 jmp good
drop_aside:
 mov eax,edi
 call delete
 test eax,eax
 jnz good
# the set-aside file stays: an empty file under the superseded name says so
 push 0
 push 0x80
 push 2
 push 0
 push 7
 push 0x40000000
 push ebp
 call dword ptr [{CREATE:#x}]
 cmp eax,-1
 je good
 push eax
 call dword ptr [{CLOSE:#x}]
good:
 mov eax,1
 jmp committed
bad:
 cmp dword ptr [{HAD:#x}],2
 je failed
 cmp dword ptr [{HAD:#x}],0
 je partial
 call restore
 jmp failed
partial:
 mov eax,esi
 call delete
failed:
 xor eax,eax
committed:
 add esp,1200
 pop ebp
 pop edi
 ret

# The end of either writer.  AL = its answer.
finish:
 mov dword ptr [{REFUSED:#x}],0
 mov dword ptr [{HANDLE:#x}],0
 cmp dword ptr [{PATH:#x}],0
 je unguarded
 push esi
 mov esi,[{PATH:#x}]
 call commit
 push eax
 mov dword ptr [{PATH:#x}],0
 dec dword ptr [esi-12]
 jnz held
 lea eax,[esi-12]
 push eax
 call {FREE:#x}
 add esp,4
held:
 pop eax
 pop esi
unguarded:
 ret

end_campaign:
 pushad
 mov eax,[esp+28]
 call finish
 mov [esp+28],al
 popad
 mov ecx,[esp+0xc8]
 jmp 0x6a1db9

end_tactical:
 pushad
 mov eax,[esp+28]
 call finish
 mov [esp+28],al
 popad
 mov ecx,[esp+0xb0]
 jmp 0x4eaeb5

# WriteFile(handle, buffer, count, &written, overlapped).  Whether it is the guarded write is decided before the call.
write_call:
 call guarded
 jne pass_write
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 call dword ptr [{WRITE:#x}]
 test eax,eax
 jz write_failed
 mov ecx,[esp+16]
 test ecx,ecx
 jz write_done
 mov ecx,[ecx]
 cmp ecx,[esp+12]
 jae write_done
write_failed:
 mov dword ptr [{FAILED:#x}],1
write_done:
 ret 20
pass_write:
 jmp dword ptr [{WRITE:#x}]

# CloseHandle(handle)
close_call:
 call guarded
 jne pass_close
 mov dword ptr [{HANDLE:#x}],0
 push dword ptr [esp+4]
 call dword ptr [{FLUSH:#x}]
 test eax,eax
 jnz close_it
 mov dword ptr [{FAILED:#x}],1
close_it:
 push dword ptr [esp+4]
 call dword ptr [{CLOSE:#x}]
 test eax,eax
 jnz close_done
 mov dword ptr [{FAILED:#x}],1
close_done:
 ret 4
pass_close:
 jmp dword ptr [{CLOSE:#x}]

# ZF set when the handle in the hooked call's first argument is the guarded one and this is the thread that opened it.
guarded:
 cmp dword ptr [{HANDLE:#x}],0
 je not_guarded
 mov ecx,[esp+8]
 cmp ecx,[{HANDLE:#x}]
 jne guard_done
 mov ecx,fs:[{TEB_THREAD:#x}]
 cmp ecx,[{THREAD:#x}]
guard_done:
 ret
not_guarded:
 cmp esp,0
 ret

# The Save window.  Its two deletions take one argument, a String.
dlg_chosen:
 mov eax,[esp+4]
 mov [{CHOSEN:#x}],eax
 ret 4
dlg_failed:
 mov dword ptr [{CHOSEN:#x}],0
 ret 4
# Success: the chosen entry goes unless its file name is the one just written (EBP = the target's String).
dlg_saved:
 pushad
 cmp dword ptr [{CHOSEN:#x}],0
 je saved_done
 sub esp,8
 push dword ptr [{CHOSEN:#x}]
 lea eax,[esp+4]
 push eax
 call {TO_NARROW:#x}
 add esp,8
 push ebp
 lea eax,[esp+8]
 push eax
 call {TO_NARROW:#x}
 add esp,8
 mov esi,[esp]
 call basename
 mov ebx,eax
 mov esi,[esp+4]
 call basename
 mov esi,eax
 xor edi,edi
same_name:
 mov cl,[ebx]
 mov dl,[esi]
 cmp cl,'A'
 jb lower_one
 cmp cl,'Z'
 ja lower_one
 add cl,32
lower_one:
 cmp dl,'A'
 jb lower_two
 cmp dl,'Z'
 ja lower_two
 add dl,32
lower_two:
 cmp cl,dl
 jne other_name
 inc ebx
 inc esi
 test cl,cl
 jnz same_name
 jmp compared
# Two names of one length with a letter outside ASCII can be one file to Windows: the chosen entry then stays.
other_name:
 mov esi,[esp]
 call basename
 call measure
 mov ebx,ecx
 mov edi,edx
 mov esi,[esp+4]
 call basename
 call measure
 or edx,edi
 mov edi,1
 cmp ecx,ebx
 jne compared
 test dl,0x80
 jz compared
 xor edi,edi
compared:
 mov esi,[esp]
 call release
 mov esi,[esp+4]
 call release
 add esp,8
 test edi,edi
 jz forget
 push dword ptr [{CHOSEN:#x}]
 mov ecx,{FS:#x}
 call {FS_DELETE:#x}
forget:
 mov dword ptr [{CHOSEN:#x}],0
saved_done:
 popad
 jmp {MESSAGE_CLEAR:#x}

# EAX = characters; ECX = how many, DL = all of them or-ed together.
measure:
 xor ecx,ecx
 xor edx,edx
measure_next:
 mov dh,[eax+ecx]
 test dh,dh
 jz measured
 or dl,dh
 inc ecx
 jmp measure_next
measured:
 ret

# ESI = a narrow String's characters; EAX = those after the last separator.
basename:
 mov eax,esi
base_next:
 mov dl,[esi]
 test dl,dl
 jz base_done
 inc esi
 cmp dl,'/'
 je base_mark
 cmp dl,92
 jne base_next
base_mark:
 mov eax,esi
 jmp base_next
base_done:
 ret
release:
 dec dword ptr [esi-12]
 jnz released
 lea eax,[esi-12]
 push eax
 call {FREE:#x}
 add esp,4
released:
 ret

# EDI = destination, ESI = path, EDX = suffix.  ECX = the address of the closing zero.
join:
 push esi
 push edi
join_path:
 mov al,[esi]
 test al,al
 jz join_suffix
 mov [edi],al
 inc esi
 inc edi
 jmp join_path
join_suffix:
 mov al,[edx]
 mov [edi],al
 test al,al
 jz joined
 inc edx
 inc edi
 jmp join_suffix
joined:
 mov ecx,edi
 pop edi
 pop esi
 ret

# EAX = path; EAX = its attributes, -1 when there is none.
attributes:
 push eax
 call dword ptr [{ATTRIBUTES:#x}]
 ret

# MoveFileExA(EAX, EDX, ECX), tried again while another program holds a file; EAX 0 = not moved.
move:
 push esi
 push edi
 push ebx
 mov esi,eax
 mov edi,edx
 mov ebx,ecx
 push {TRIES}
move_again:
 push ebx
 push edi
 push esi
 call move_once
 test eax,eax
 jnz moved
 call wait_if_held
 jz moved
 dec dword ptr [esp]
 jnz move_again
moved:
 add esp,4
 pop ebx
 pop edi
 pop esi
 ret
move_once:
 push offset s_kernel
 call dword ptr [{MODULE:#x}]
 push offset s_move
 push eax
 call dword ptr [{PROC:#x}]
 test eax,eax
 jz no_move
 jmp eax
no_move:
 ret 12

# DeleteFileA(EAX), tried again while another program holds the file; EAX 0 = still there.
delete:
 push esi
 mov esi,eax
 push {TRIES}
delete_again:
 push esi
 call dword ptr [{DELETE:#x}]
 test eax,eax
 jnz deleted
 call wait_if_held
 jz deleted
 dec dword ptr [esp]
 jnz delete_again
deleted:
 add esp,4
 pop esi
 ret

# After a refusal: ZF clear after a pause when it was for a sharing violation or for access; else ZF set and EAX 0.
wait_if_held:
 call dword ptr [{ERROR:#x}]
 cmp eax,32
 je held_pause
 cmp eax,5
 je held_pause
 xor eax,eax
 ret
held_pause:
 push {PAUSE}
 call dword ptr [{SLEEP:#x}]
 xor eax,eax
 cmp esp,0
 ret

s_attributes: .asciz "GetFileAttributesExA"
s_old: .asciz ".fotold"
s_new: .asciz ".fotnew"
 .byte 0,0
s_done: .asciz ".fotdone"
s_kernel: .asciz "kernel32.dll"
s_move: .asciz "MoveFileExA"
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'open_call')
    if len(machine) > hotfix.PAGE:
        raise ValueError('One save set-aside page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def verify(raw):
    for site, old, _, _ in SITES:
        expected = bytes.fromhex(old)
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock save bytes required at {site:#x}')
    if state.references(raw, STATE, STATE_SIZE):
        raise ValueError(f'Unreferenced state required at {STATE:#x}')


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = []
    for site, old, label, opcode in SITES:
        patch = bytes([opcode]) + hotfix.rel32(site, labels[label])
        patches.append((site, patch + b'\x90' * (len(bytes.fromhex(old)) - len(patch))))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
