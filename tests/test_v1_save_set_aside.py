"""Release V1: a save that fails, is refused or is interrupted leaves the previous save (``tools/campaign_save_set_aside.py``).

The layer's own live bytes run under emulation against a small file table that stands for the disk: the writers' open, their
writes and closes, their two epilogues and the Save window's three hooks.
"""
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest import mock

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_load_host as files
from tools import campaign_save_recovery as recovery
from tools import campaign_save_set_aside as layer
from tools.campaign_session_lifecycle import offset

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'packaging/alpha02'))
import alpha02_launch as launch                                                                   # noqa: E402

OLD, NEW, OTHER = 0x111, 0x222, 0x333
SLOTS = 8
NAMES = {'save': 'core/user/save/A.sav', 'aside': 'core/user/save/A.sav.fotold', 'done': 'core/user/save/A.sav.fotdone',
         'kept': 'core/user/save/A.sav.fotnew', 'kept2': 'core/user/save/A.sav.fotnew2', 'chosen': 'core/user/save/B.sav',
         'chosen_aside': 'core/user/save/B.sav.fotold', 'upper': 'core/user/save/a.SAV', 'slash': 'core\\\\user\\\\save\\\\A.sav',
         'short': 'user/save/A.sav', 'capitals': 'c:\\\\Game\\\\CORE\\\\User\\\\SAVE\\\\A.sav',
         'current': 'core/user/$$current$$/map.sav', 'current_aside': 'core/user/$$current$$/map.sav.fotold',
         'capture': 'core/user/alpha02-load/FOTCoopEntry-1.sav', 'almost': 'core/xuser/save/A.sav', 'longer': 'core/user/savex/A.sav',
         'bare': 'A.sav', 'umlaut': 'core/user/save/\\334bung.sav', 'small_umlaut': 'core/user/save/\\374BUNG.sav',
         'long_umlaut': 'core/user/save/\\334bungen.sav'}
FD, HANDLE = 5, 0x4d4
DATA = ''.join(f' .long 1,0,0\ns_{key}: .asciz "{name}"\n .balign 4\np_{key}: .long s_{key}\n' for key, name in NAMES.items()) + '''
files: .zero 768
pio: .zero 256
open_flags: .long 0x8301
open_fails: .long 0
move_fails: .long 0
flush_result: .long 1
flushes: .long 0
last_error: .long 0
slept: .long 0
close_result: .long 1
write_result: .long 1
write_short: .long 0
freed: .long 0
deleted_by_game: .long 0
written: .long 0
result: .long 0
ldt: .long -1, offset teb, 0xfff, 0x41
teb: .zero 64
'''

# A file row is 96 bytes: used, tag, read-only, name, and at +92 how often another program's hold still refuses a rename or a
# removal of it (error 32).
STUBS = '''
find:                       # EAX = name; EAX = row or 0
 push esi
 push edi
 push ebx
 mov ebx,offset files
find_row:
 cmp dword ptr [ebx],0
 je find_next
 mov esi,eax
 lea edi,[ebx+12]
find_char:
 mov cl,[esi]
 cmp cl,[edi]
 jne find_next
 inc esi
 inc edi
 test cl,cl
 jnz find_char
 mov eax,ebx
 jmp find_done
find_next:
 add ebx,96
 cmp ebx,offset files+768
 jb find_row
 xor eax,eax
find_done:
 pop ebx
 pop edi
 pop esi
 ret
rename:                     # EBX = row, ESI = name
 push edi
 lea edi,[ebx+12]
rename_char:
 mov al,[esi]
 mov [edi],al
 inc esi
 inc edi
 test al,al
 jnz rename_char
 pop edi
 ret
make:                       # EAX = name, ECX = tag
 push ebx
 push esi
 mov esi,eax
 mov ebx,offset files
make_row:
 cmp dword ptr [ebx],0
 je make_here
 add ebx,96
 jmp make_row
make_here:
 mov dword ptr [ebx],1
 mov [ebx+4],ecx
 mov dword ptr [ebx+8],0
 mov dword ptr [ebx+92],0
 call rename
 mov eax,ebx
 pop esi
 pop ebx
 ret
tag:                        # EAX = name; EAX = its tag, 0 when there is no such file
 call find
 test eax,eax
 jz tag_done
 mov eax,[eax+4]
tag_done:
 ret
f_attributes:
 mov eax,[esp+4]
 call find
 test eax,eax
 jz f_missing
 mov eax,[eax+8]
 or eax,0x80
 ret 4
f_missing:
 mov eax,-1
 ret 4
held:                       # EAX = row; ZF clear when it is refused this time
 cmp dword ptr [eax+92],0
 je held_done
 dec dword ptr [eax+92]
 mov dword ptr [last_error],32
 or eax,eax
held_done:
 ret
f_move:                     # (from, to, flags)
 push ebx
 push esi
 mov dword ptr [last_error],183
 cmp dword ptr [move_fails],0
 jne f_not_moved
 mov eax,[esp+12]
 call find
 test eax,eax
 jz f_not_moved
 mov ebx,eax
 call held
 jnz f_not_moved
 mov eax,[esp+16]
 call find
 test eax,eax
 jz f_target_free
 test dword ptr [esp+20],1
 jz f_not_moved
 mov dword ptr [eax],0
f_target_free:
 mov esi,[esp+16]
 call rename
 mov eax,1
 jmp f_moved
f_not_moved:
 xor eax,eax
f_moved:
 pop esi
 pop ebx
 ret 12
f_delete:
 mov dword ptr [last_error],2
 mov eax,[esp+4]
 call find
 test eax,eax
 jz f_not_deleted
 push eax
 call held
 pop eax
 jnz f_not_deleted
 mov dword ptr [eax],0
 mov eax,1
 ret 4
f_not_deleted:
 xor eax,eax
 ret 4
f_create:                   # the mark: a new empty file (disposition CREATE_ALWAYS); the handle is its row
 mov eax,[esp+4]
 call find
 test eax,eax
 jnz f_truncated
 mov eax,[esp+4]
 mov ecx,0x555
 call make
 ret 28
f_truncated:
 mov dword ptr [eax+4],0x555
 ret 28
f_size_of:                  # GetFileAttributesExA(name, 0, &data): the file's own size; a file of tag 0x555 holds nothing
 mov eax,[esp+4]
 call find
 test eax,eax
 jz f_none
 mov edx,[esp+12]
 mov dword ptr [edx+28],0
 mov dword ptr [edx+32],1000
 cmp dword ptr [eax+4],0x555
 jne f_sized
 mov dword ptr [edx+32],0
f_sized:
 mov eax,1
 ret 12
f_none:
 xor eax,eax
 ret 12
f_find:                     # FindFirstFileA with a stale folder entry: every file looks empty.  The layer must not ask it.
 mov eax,[esp+4]
 call find
 test eax,eax
 jz f_not_listed
 mov edx,[esp+8]
 mov dword ptr [edx+28],0
 mov dword ptr [edx+32],0
 ret 8
f_not_listed:
 mov eax,-1
 ret 8
f_find_close:
 mov eax,1
 ret 4
f_error:
 mov eax,[last_error]
 ret
f_sleep:
 mov eax,[esp+4]
 add [slept],eax
 ret 4
f_flush:
 inc dword ptr [flushes]
 mov eax,[flush_result]
 ret 4
f_close:
 mov eax,[close_result]
 ret 4
f_write:                    # (handle, buffer, count, &written, overlapped)
 mov eax,[esp+16]
 mov ecx,[esp+12]
 sub ecx,[write_short]
 mov [eax],ecx
 mov eax,[write_result]
 ret 20
f_module:
 mov eax,1
 ret 4
f_proc:                     # the two functions the layer looks up
 mov eax,[esp+8]
 cmp byte ptr [eax],'G'
 mov eax,offset f_size_of
 je f_looked_up
 mov eax,offset f_move
f_looked_up:
 ret 8
f_open:                     # cdecl _open(path, flags, pmode): creates or truncates
 cmp dword ptr [open_fails],0
 jne f_open_failed
 mov eax,[esp+4]
 call find
 test eax,eax
 jz f_create_row
 cmp dword ptr [eax+8],0
 jne f_open_failed
 test dword ptr [esp+8],0x200
 jz f_opened
 mov dword ptr [eax+4],NEWTAG
 jmp f_opened
f_create_row:
 mov eax,[esp+4]
 mov ecx,NEWTAG
 call make
f_opened:
 mov eax,FDNUMBER
 ret
f_open_failed:
 mov eax,-1
 ret
f_fs_open:                  # thiscall FS open(&path, mode): the disk provider's call of _open
 mov eax,[esp+4]
 push 0x180
 push dword ptr [open_flags]
 push dword ptr [eax]
 call OPENHOOK
 add esp,12
 ret 8
f_narrow:                   # cdecl (&out, &in)
 mov eax,[esp+8]
 mov eax,[eax]
 inc dword ptr [eax-12]
 mov ecx,[esp+4]
 mov [ecx],eax
 ret
f_free:
 inc dword ptr [freed]
 ret
f_game_delete:              # thiscall (&path)
 inc dword ptr [deleted_by_game]
 mov eax,[esp+4]
 mov eax,[eax]
 call find
 test eax,eax
 jz f_game_deleted
 mov dword ptr [eax],0
f_game_deleted:
 ret 4
'''

IMPORTS = {layer.ATTRIBUTES: 'f_attributes', layer.DELETE: 'f_delete', layer.CREATE: 'f_create', layer.FLUSH: 'f_flush',
           layer.CLOSE: 'f_close', layer.WRITE: 'f_write', 0x7fc0fc: 'f_find', 0x7fc108: 'f_find_close',
           layer.ERROR: 'f_error', layer.SLEEP: 'f_sleep', layer.MODULE: 'f_module', layer.PROC: 'f_proc'}

class SaveSetAside(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_save_set_aside')
        _, cls.labels = layer.build(hotfix.next_page_address(cls.before))

    def run_cases(self, cases, record):
        # The game's functions the layer calls jump through cells that each case fills.
        stubs = {layer.FS_OPEN: 'f_fs_open', layer.CRT_OPEN: 'f_open', layer.TO_NARROW: 'f_narrow', layer.FREE: 'f_free',
                 layer.FS_DELETE: 'f_game_delete'}
        cells = 0x3900000
        patches, setup = [], ''
        import struct
        for n, (at, name) in enumerate(stubs.items()):
            patches.append((at, b'\xff\x25' + struct.pack('<I', 0x948100 + 4 * n)))
            setup += f' mov dword ptr [{0x948100 + 4 * n:#x}],offset {name}\n'
        patches.append((layer.MESSAGE_CLEAR, b'\xc2\x04\x00'))
        for cell, name in IMPORTS.items():
            setup += f' mov dword ptr [{cell:#x}],offset {name}\n'
        setup += (' mov eax,243\n mov ebx,offset ldt\n int 0x80\n mov eax,[ldt]\n lea eax,[eax*8+3]\n mov fs,ax\n'
                  f' mov dword ptr [teb+{layer.TEB_THREAD}],7\n')
        setup += (f' mov dword ptr [{layer.OSFHND:#x}],offset pio\n'
                  f' mov dword ptr [pio+{FD * 8}],{HANDLE:#x}\n cld\n mov edi,offset files\n xor eax,eax\n mov ecx,192\n rep stosd\n'
                  f' mov edi,{layer.STATE:#x}\n mov ecx,{layer.STATE_SIZE // 4}\n rep stosd\n'
                  ' mov dword ptr [open_flags],0x8301\n mov dword ptr [open_fails],0\n mov dword ptr [move_fails],0\n'
                  ' mov dword ptr [flushes],0\n mov dword ptr [last_error],0\n mov dword ptr [slept],0\n'
                  ' mov dword ptr [flush_result],1\n mov dword ptr [close_result],1\n mov dword ptr [write_result],1\n'
                  ' mov dword ptr [write_short],0\n mov dword ptr [freed],0\n mov dword ptr [deleted_by_game],0\n'
                  ' mov dword ptr [result],0\n' + ''.join(f' mov dword ptr [s_{key}-12],1\n' for key in NAMES))
        helpers = (STUBS.replace('NEWTAG', str(NEW)).replace('FDNUMBER', str(FD))
                   .replace('OPENHOOK', hex(self.labels['open_c'])))
        return imgemu.run(self.after, [setup + case for case in cases], {'camp': 0x6a1db9, 'tac': 0x4eaeb5}, record=record,
                          data=DATA, helpers=helpers, patches=patches)

    # -- pieces of a case -------------------------------------------------------------------------------------------------
    def files(self, **held):
        return ''.join(f' mov eax,offset s_{key}\n mov ecx,{tag}\n call make\n' for key, tag in held.items())

    def open_writer(self, key='save'):
        return f' mov ecx,0x8bdf20\n push 2\n push offset p_{key}\n call {self.labels["open_call"]:#x}\n'

    def write(self, count=100, handle=HANDLE):
        return (f' push 0\n push offset written\n push {count}\n push offset written\n push {handle:#x}\n'
                f' call {self.labels["write_call"]:#x}\n')

    def close(self, handle=HANDLE):
        return f' push {handle:#x}\n call {self.labels["close_call"]:#x}\n'

    def end(self, answer, writer='end_tactical'):
        return f' mov eax,{answer}\n jmp {self.labels[writer]:#x}\n'

    def state_record(self, *keys):
        return ['\n mov eax,[regs]\n and eax,0xff'] + [f' mov eax,offset s_{key}\n call tag' for key in keys] + [
            f' mov eax,[{layer.PATH:#x}]', f' mov eax,[{layer.HANDLE:#x}]', ' mov eax,[s_save-12]']

    def outcome(self, case, keys=('save', 'aside')):
        row = self.run_cases([case], self.state_record(*keys))[0]
        values = row['values']
        return dict(answer=values[0], files=dict(zip(keys, values[1:1 + len(keys)])),
                    held=values[1 + len(keys)], handle=values[2 + len(keys)], refs=values[3 + len(keys)])

    def saved(self, answer=1, between=' ', before=None, writer='end_tactical', keys=('save', 'aside')):
        case = (self.files(save=OLD) if before is None else before) + self.open_writer() + self.write() + between \
            + self.close() + self.end(answer, writer)
        return self.outcome(case, keys)

    def hold(self, key, times):
        """Another program holds the file: its next ``times`` renames or removals are refused."""
        return f' mov eax,offset s_{key}\n call find\n mov dword ptr [eax+92],{times}\n'

    def values(self, case, *record):
        return self.run_cases([case], list(record))[0]['values']

    FOR_GOOD = 1000

    # -- the tests ---------------------------------------------------------------------------------------------------------
    def test_a_successful_save_replaces_the_old_file_and_leaves_nothing_beside_it(self):
        for writer in ('end_tactical', 'end_campaign'):
            got = self.saved(writer=writer, keys=('save', 'aside', 'done'))
            self.assertEqual(got, dict(answer=1, files=dict(save=NEW, aside=0, done=0), held=0, handle=0, refs=1), writer)

    def test_every_failure_brings_the_old_file_back(self):
        for name, between, answer in (
                ('the writer answers failure', ' ', 0),
                ('a write fails', ' mov dword ptr [write_result],0\n' + self.write(), 1),
                ('a write is short', ' mov dword ptr [write_short],1\n' + self.write(), 1),
                ('the flush fails', ' mov dword ptr [flush_result],0\n', 1),
                ('the close fails', ' mov dword ptr [close_result],0\n', 1)):
            for writer in ('end_tactical', 'end_campaign'):
                got = self.saved(answer, between, writer=writer)
                self.assertEqual(got, dict(answer=0, files=dict(save=OLD, aside=0), held=0, handle=0, refs=1), (name, writer))

    def test_writes_and_closes_of_other_handles_do_not_count(self):
        between = (' mov dword ptr [write_result],0\n' + self.write(handle=0x777) + ' mov dword ptr [write_result],1\n'
                   + ' mov dword ptr [close_result],0\n' + self.close(handle=0x777) + ' mov dword ptr [close_result],1\n')
        self.assertEqual(self.saved(between=between)['files'], dict(save=NEW, aside=0))
        outside = self.files(save=OLD) + ' mov dword ptr [write_result],0\n' + self.write() + self.end(1)
        got = self.outcome(outside)
        self.assertEqual((got['answer'], got['files']), (1, dict(save=OLD, aside=0)))

    def test_only_the_guarded_handle_on_its_thread_and_only_while_the_writer_runs(self):
        fail = ' mov dword ptr [write_result],0\n mov dword ptr [close_result],0\n'
        work = ' mov dword ptr [write_result],1\n mov dword ptr [close_result],1\n'
        other = f' mov dword ptr [teb+{layer.TEB_THREAD}],8\n'
        mine = f' mov dword ptr [teb+{layer.TEB_THREAD}],7\n'
        # another thread uses the same handle value while the save runs
        got = self.saved(between=other + fail + self.write() + self.close() + work + mine)
        self.assertEqual((got['answer'], got['files']), (1, dict(save=NEW, aside=0)))
        # a log or film file gets the handle value after the save closed it, and after the writer ended
        flag = f' mov eax,[{layer.FAILED:#x}]\n mov [result],eax\n'
        after_close = self.files(save=OLD) + self.open_writer() + self.close() + fail + self.write() + self.close() + flag + self.end(1)
        row = self.run_cases([after_close], [' mov eax,[result]', ' mov eax,offset s_save\n call tag', f' mov eax,[{layer.HANDLE:#x}]'])[0]
        self.assertEqual(row['values'], [0, NEW, 0])
        # a writer that never reached its end leaves no record behind for the next one
        lost = self.files(save=OLD) + self.open_writer() + self.open_writer()
        got = self.outcome(lost + self.end(0))
        self.assertEqual((got['answer'], got['files'], got['held'], got['handle']), (0, dict(save=OLD, aside=0), 0, 0))

    def test_a_new_name_that_fails_leaves_no_file(self):
        got = self.saved(0, before=' ')
        self.assertEqual((got['answer'], got['files']), (0, dict(save=0, aside=0)))
        got = self.saved(1, before=' ')
        self.assertEqual((got['answer'], got['files']), (1, dict(save=NEW, aside=0)))

    def test_a_refused_rename_or_a_read_only_file_is_never_opened(self):
        for name, fault in (('rename', ' mov dword ptr [move_fails],1\n'),
                            ('read only', ' mov eax,offset s_save\n call find\n mov dword ptr [eax+8],1\n')):
            case = self.files(save=OLD) + fault + self.open_writer() + ' mov [result],eax\n' + self.open_writer() + self.end(0)
            row = self.run_cases([case], [' mov eax,[result]', ' mov eax,offset s_save\n call tag',
                                          ' mov eax,offset s_aside\n call tag', f' mov eax,[{layer.REFUSED:#x}]'])[0]
            self.assertEqual(row['values'], [0xffffffff, OLD, 0, 0], name)

    def test_an_open_that_fails_after_the_rename_restores_the_file(self):
        got = self.outcome(self.files(save=OLD) + ' mov dword ptr [open_fails],1\n' + self.open_writer() + self.end(0))
        self.assertEqual((got['answer'], got['files'], got['held']), (0, dict(save=OLD, aside=0), 0))

    def test_the_empty_reservation_of_an_automatic_save_is_written_without_a_rename(self):
        reserved = self.files(save=0x555) + ' mov dword ptr [move_fails],1\n'
        got = self.saved(1, before=reserved)
        self.assertEqual((got['answer'], got['files']), (1, dict(save=NEW, aside=0)))
        got = self.saved(0, before=reserved)
        self.assertEqual((got['answer'], got['files']), (0, dict(save=0, aside=0)))      # as before: a failed save leaves no file

    def test_files_are_set_aside_or_removed_only_in_the_save_folder(self):
        for key in ('slash', 'short', 'capitals'):
            case = (self.files(**{key: OLD}) + self.open_writer(key) + self.write() + self.close() + self.end(0))
            self.assertEqual(self.outcome(case, (key,))['files'], {key: OLD}, key)
        # elsewhere (the running campaign's map exports, the launcher's captures) the file is written in place, as before
        for key in ('current', 'capture', 'almost', 'longer', 'bare'):
            case = (self.files(**{key: OLD}) + ' mov dword ptr [move_fails],1\n' + self.open_writer(key)
                    + ' mov dword ptr [write_result],0\n' + self.write() + self.close() + self.end(1))
            got = self.outcome(case, (key, 'current_aside'))
            self.assertEqual((got['answer'], got['files'][key], got['files']['current_aside'], got['held']), (0, NEW, 0, 0), key)

    def test_reads_appends_and_opens_outside_a_writer_are_untouched(self):
        read = self.files(save=OLD) + ' mov dword ptr [open_flags],0x8000\n' + self.open_writer() + self.end(1)
        append = self.files(save=OLD) + ' mov dword ptr [open_flags],0x8109\n' + self.open_writer() + self.end(1)
        plain = self.files(save=OLD) + f' push 0x180\n push 0x8301\n push offset s_save\n call {self.labels["open_c"]:#x}\n add esp,12\n' \
            + self.end(1)
        for case, tag in ((read, OLD), (append, OLD), (plain, NEW)):
            got = self.outcome(case)
            self.assertEqual((got['files'], got['held'], got['refs']), (dict(save=tag, aside=0), 0, 1))

    def test_a_set_aside_file_of_an_interrupted_save_is_never_the_one_overwritten(self):
        keys = ('save', 'aside', 'kept', 'kept2')
        leftover = self.files(save=OTHER, aside=OLD)          # OTHER: what the interrupted write left
        ok = self.saved(1, before=leftover, keys=keys)
        self.assertEqual(ok['files'], dict(save=NEW, aside=0, kept=OTHER, kept2=0))
        failed = self.saved(0, before=leftover, keys=keys)
        self.assertEqual(failed['files'], dict(save=OLD, aside=0, kept=OTHER, kept2=0))
        again = self.saved(0, before=self.files(save=OTHER, aside=OLD, kept=0x444), keys=keys)
        self.assertEqual(again['files'], dict(save=OLD, aside=0, kept=0x444, kept2=OTHER))
        alone = self.saved(0, before=self.files(aside=OLD), keys=keys)
        self.assertEqual(alone['files'], dict(save=OLD, aside=0, kept=0, kept2=0))

    def test_a_rename_refused_for_a_moment_is_tried_again(self):
        got = self.outcome(self.files(save=OLD) + self.hold('save', 3) + self.open_writer() + self.write() + self.close()
                           + self.end(1), ('save', 'aside', 'done', 'kept'))
        self.assertEqual((got['answer'], got['files']), (1, dict(save=NEW, aside=0, done=0, kept=0)))
        case = self.files(save=OLD) + self.hold('save', self.FOR_GOOD) + self.open_writer() + ' mov [result],eax\n' + self.end(0)
        self.assertEqual(self.values(case, ' mov eax,[result]', ' mov eax,offset s_save\n call tag',
                                     ' mov eax,offset s_aside\n call tag'), [0xffffffff, OLD, 0])

    def test_a_set_aside_file_held_for_a_moment_is_removed_all_the_same(self):
        held = self.hold('aside', 3)                  # taken while the writer runs: the rename at the end, then the removal
        got = self.saved(between=held, keys=('save', 'aside', 'done'))
        self.assertEqual((got['answer'], got['files']), (1, dict(save=NEW, aside=0, done=0)))
        got = self.saved(between=self.hold('aside', 8), keys=('save', 'aside', 'done'))
        self.assertEqual((got['answer'], got['files']), (1, dict(save=NEW, aside=0, done=0)))

    def test_a_set_aside_file_that_cannot_be_removed_is_marked_superseded(self):
        got = self.saved(between=self.hold('aside', self.FOR_GOOD), keys=('save', 'aside', 'done'))
        self.assertEqual((got['answer'], got['files']), (1, dict(save=NEW, aside=OLD, done=0x555)))

    def test_the_marked_file_goes_before_the_name_is_saved_again(self):
        keys = ('save', 'aside', 'done', 'kept')
        marked = self.files(save=OTHER, aside=OLD, done=0x555)          # OTHER: the newer, complete save
        for hold in (' ', self.hold('aside', 3), self.hold('done', 3)):
            ok = self.saved(1, before=marked + hold, keys=keys)
            self.assertEqual(ok['files'], dict(save=NEW, aside=0, done=0, kept=0), hold)
            failed = self.saved(0, before=marked + hold, keys=keys)
            self.assertEqual(failed['files'], dict(save=OTHER, aside=0, done=0, kept=0), hold)
        for key in ('aside', 'done'):                                   # still refused: the save is refused, the newer one stays
            case = (marked + self.hold(key, self.FOR_GOOD) + self.open_writer() + ' mov [result],eax\n' + self.end(0))
            got = self.values(case, ' mov eax,[result]', ' mov eax,offset s_save\n call tag', ' mov eax,offset s_kept\n call tag',
                              ' mov eax,offset s_done\n call tag')
            self.assertEqual(got, [0xffffffff, OTHER, 0, 0x555], key)

    def test_a_mark_without_its_save_is_removed_and_the_set_aside_file_counts(self):
        keys = ('save', 'aside', 'done', 'kept')
        failed = self.saved(0, before=self.files(aside=OLD, done=0x555), keys=keys)
        self.assertEqual(failed['files'], dict(save=OLD, aside=0, done=0, kept=0))
        with_content = self.saved(0, before=self.files(save=OTHER, aside=OLD, done=0x444), keys=keys)    # no mark
        self.assertEqual(with_content['files'], dict(save=OLD, aside=0, done=0x444, kept=OTHER))

    def test_the_handle_is_flushed_once_before_it_is_closed(self):
        case = self.files(save=OLD) + self.open_writer() + self.write() + self.close() + ' mov eax,[flushes]\n mov [result],eax\n' \
            + self.end(1)
        self.assertEqual(self.values(case, ' mov eax,[result]', ' mov eax,[flushes]'), [1, 1])

    def test_a_stale_folder_entry_does_not_turn_a_complete_save_into_a_failure(self):
        got = self.saved(keys=('save', 'aside', 'done'))          # FindFirstFileA answers 0 bytes for every file here
        self.assertEqual((got['answer'], got['files']), (1, dict(save=NEW, aside=0, done=0)))

    def test_a_new_file_that_is_empty_or_gone_is_a_failure(self):
        for name, fault in (('empty', ' mov eax,offset s_save\n call find\n mov dword ptr [eax+4],0x555\n'),
                            ('gone', ' mov eax,offset s_save\n call find\n mov dword ptr [eax],0\n')):
            got = self.saved(1, between=fault)
            self.assertEqual((got['answer'], got['files']), (0, dict(save=OLD, aside=0)), name)

    def test_a_restore_is_tried_again_and_a_refused_one_answers_failure(self):
        got = self.saved(0, between=self.hold('aside', 3))
        self.assertEqual((got['answer'], got['files']), (0, dict(save=OLD, aside=0)))
        got = self.saved(0, between=self.hold('aside', self.FOR_GOOD))
        self.assertEqual((got['answer'], got['files']), (0, dict(save=NEW, aside=OLD)))         # the next start puts it right

    def test_the_pauses_of_one_save_stay_short(self):
        every = self.hold('aside', self.FOR_GOOD)
        for between, answer in ((every, 1), (every, 0)):
            case = self.files(save=OLD) + self.open_writer() + between + self.close() + self.end(answer)
            slept = self.values(case, ' mov eax,[slept]')[0]
            self.assertTrue(0 < slept <= 1000, slept)
        case = (self.files(save=OTHER, aside=OLD, done=0x555) + self.hold('aside', 5) + self.hold('done', 5) + self.open_writer()
                + self.hold('aside', self.FOR_GOOD) + self.close() + self.end(1))
        self.assertTrue(self.values(case, ' mov eax,[slept]')[0] <= 1000)

    def test_another_thread_opening_a_file_while_a_writer_runs_is_not_guarded(self):
        case = (self.files(save=OLD) + f' mov dword ptr [{layer.MODE:#x}],8\n push 0x180\n push 0x8301\n push offset s_save\n'
                + f' call {self.labels["open_c"]:#x}\n add esp,12\n' + self.end(0))
        got = self.outcome(case)
        self.assertEqual((got['files'], got['held']), (dict(save=NEW, aside=0), 0))

    def window(self, chosen, answer, *, files):
        """The Save window: the chosen entry's deletion, a writer, then one of its two ends.  EBP = the target's String."""
        end = (f' mov ebp,offset p_save\n push offset written\n mov ecx,0x8bd9a8\n call {self.labels["dlg_saved"]:#x}\n'
               if answer else f' push offset p_save\n mov ecx,0x8bdf20\n call {self.labels["dlg_failed"]:#x}\n')
        pick = f' push offset p_{chosen}\n mov ecx,0x8bdf20\n call {self.labels["dlg_chosen"]:#x}\n' if chosen else ''
        case = self.files(**files) + pick + end
        row = self.run_cases([case], [' mov eax,offset s_save\n call tag', ' mov eax,offset s_chosen\n call tag',
                                      ' mov eax,[deleted_by_game]', f' mov eax,[{layer.CHOSEN:#x}]',
                                      ' mov eax,[s_save-12]'])[0]
        self.assertEqual(row['stack'], 0)
        save, other, deleted, held, refs = row['values']
        self.assertEqual((held, refs), (0, 1))
        return save, other, deleted

    def test_the_save_window_deletes_only_another_chosen_entry_and_only_after_success(self):
        both = dict(save=NEW, chosen=OTHER)
        self.assertEqual(self.window('chosen', True, files=both), (NEW, 0, 1))
        self.assertEqual(self.window('chosen', False, files=both), (NEW, OTHER, 0))
        for same in ('save', 'upper', 'slash'):
            self.assertEqual(self.window(same, True, files=dict(save=NEW)), (NEW, 0, 0), same)
        self.assertEqual(self.window(None, True, files=both), (NEW, OTHER, 0))
        self.assertEqual(self.window(None, False, files=both), (NEW, OTHER, 0))

    def test_an_entry_that_may_be_the_same_file_by_a_letter_outside_ascii_is_kept(self):
        for chosen, target, deleted in (('small_umlaut', 'umlaut', 0), ('umlaut', 'umlaut', 0), ('long_umlaut', 'umlaut', 1),
                                        ('chosen', 'umlaut', 1)):
            case = (self.files(**{target: NEW}) + (self.files(**{chosen: OTHER}) if chosen != target else '')
                    + f' push offset p_{chosen}\n mov ecx,0x8bdf20\n call {self.labels["dlg_chosen"]:#x}\n'
                    + f' mov ebp,offset p_{target}\n push offset written\n mov ecx,0x8bd9a8\n call {self.labels["dlg_saved"]:#x}\n')
            self.assertEqual(self.values(case, ' mov eax,[deleted_by_game]')[0], deleted, (chosen, target))

    def test_only_the_listed_sites_change_and_the_state_is_free(self):
        layer.verify(self.before)
        changed = set()
        for site, size in layer.HOOK_SPANS:
            at = offset(self.before, site, size)
            changed.update(range(at, at + size))
        header = 0x1000
        for i in range(header, len(self.before)):
            if self.before[i] != self.after[i]:
                self.assertIn(i, changed)
        self.assertEqual(len(self.after), len(self.before) + 4096)


class Recovery(unittest.TestCase):
    """The launcher's part: what an interrupted save left set aside is put back, and nothing is ever overwritten."""

    def folder(self, **held):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        app = Path(tmp.name)
        saves = app/recovery.SAVES
        saves.mkdir(parents=True)
        for name, content in held.items():
            (saves/name).write_bytes(content.encode())
        return app, saves

    @staticmethod
    def held(saves):
        return {path.name: path.read_bytes().decode() for path in saves.iterdir()}

    def test_the_cases(self):
        for before, after, done in (
                ({'A.sav.fotdone': '', 'A.sav.fotold': 'older', 'A.sav': 'new'}, {'A.sav': 'new'},
                 [('A.sav', 'superseded-removed', '')]),
                ({'A.sav.fotdone': '', 'A.sav.fotold': 'old'}, {'A.sav': 'old'}, [('A.sav', 'restored', '')]),
                ({'A.sav.fotdone': ''}, {}, [('A.sav', 'superseded-removed', '')]),
                ({'A.sav.fotdone': '', 'A.sav': 'new'}, {'A.sav': 'new'}, [('A.sav', 'superseded-removed', '')]),
                ({'A.sav.fotdone': 'older', 'A.sav.fotold': 'newer'}, {'A.sav': 'newer'},
                 [('A.sav', 'restored', ''), ('A.sav', 'superseded-removed', '')]),
                ({'A.sav.fotdone': 'older', 'A.sav.fotold': 'newer', 'A.sav': 'half'},
                 {'A.sav': 'newer', 'A.sav.fotnew': 'half'},
                 [('A.sav', 'restored', 'A.sav.fotnew'), ('A.sav', 'superseded-removed', '')]),
                ({'A.sav.fotold': 'old'}, {'A.sav': 'old'}, [('A.sav', 'restored', '')]),
                ({'A.sav.fotold': 'old', 'A.sav': 'new'}, {'A.sav': 'old', 'A.sav.fotnew': 'new'}, [('A.sav', 'restored', 'A.sav.fotnew')]),
                ({'A.sav.fotold': 'old', 'A.sav': 'new', 'A.sav.fotnew': 'earlier'},
                 {'A.sav': 'old', 'A.sav.fotnew': 'earlier', 'A.sav.fotnew2': 'new'}, [('A.sav', 'restored', 'A.sav.fotnew2')]),
                ({'A.sav.fotdone': 'older', 'A.sav': 'new'}, {'A.sav': 'new'}, [('A.sav', 'superseded-removed', '')]),
                ({'A.sav.fotdone': 'older'}, {'A.sav': 'older'}, [('A.sav', 'restored', '')]),
                ({'A.sav': 'x', 'notes.txt': 'y', 'B.fotold': 'z', 'A.sav.fotnew': 'n'},
                 {'A.sav': 'x', 'notes.txt': 'y', 'B.fotold': 'z', 'A.sav.fotnew': 'n'}, [])):
            app, saves = self.folder(**before)
            self.assertEqual(recovery.recover(app), done, before)
            self.assertEqual(self.held(saves), after, before)

    def test_a_refused_step_names_the_file_that_is_there(self):
        for before, aside in (({'A.sav.fotdone': 'older'}, 'A.sav.fotdone'), ({'A.sav.fotold': 'old'}, 'A.sav.fotold')):
            app, saves = self.folder(**before)
            with mock.patch.object(recovery.os, 'rename', side_effect=PermissionError):
                rows = recovery.recover(app)
            self.assertEqual(rows, [('A.sav', 'left-as-found: PermissionError', aside)])
            self.assertIn(f'"{aside}"', recovery.notice(rows)[0])
            self.assertEqual(self.held(saves), before)

    def test_a_marked_file_that_cannot_be_removed_is_no_news_for_the_player(self):
        before = {'A.sav.fotdone': '', 'A.sav.fotold': 'older', 'A.sav': 'new'}
        app, saves = self.folder(**before)
        with mock.patch.object(recovery.os, 'unlink', side_effect=PermissionError):
            rows = recovery.recover(app)
        self.assertEqual(rows, [('A.sav', 'superseded-left: PermissionError', 'A.sav.fotold')])
        self.assertEqual(recovery.notice(rows), [])
        self.assertEqual(self.held(saves), before)

    def test_nothing_happens_when_it_cannot_be_told_whether_the_game_runs(self):
        app, saves = self.folder(**{'A.sav.fotold': 'old', 'A.sav': 'half'})
        with mock.patch.object(recovery, 'game_running', return_value=None):
            rows = recovery.recover(app)
        self.assertEqual(rows, [('', 'undecided: whether the game is running', '')])
        self.assertEqual(recovery.notice(rows), [])
        self.assertEqual(self.held(saves), {'A.sav.fotold': 'old', 'A.sav': 'half'})

    def test_on_windows_only_a_sharing_violation_or_the_running_program_means_a_game(self):
        app, saves = self.folder()
        program = app/'BOS.exe'
        self.assertIs(recovery.windows_game_running(program, None, None), False)         # no program, no game
        program.write_bytes(b'x')
        other = app/'other'/'BOS.exe'
        other.parent.mkdir()
        other.write_bytes(b'x')
        launcher = app/'Fallout Co-op Launcher.exe'
        launcher.write_bytes(b'x')
        for code, images, running in (
                (0, [], False), (0, [str(launcher), str(other)], False), (32, [str(launcher)], True), (33, [], True),
                (5, [str(launcher), str(other)], False),                  # read-only or another's folder: the list decides
                (5, [str(program)], True), (0, [str(program)], True),
                (5, [], None), (1117, [], None)):                         # no list and no answer
            got = recovery.windows_game_running(program, lambda path, access: code, lambda: images)
            self.assertIs(got, running, (code, images))
        self.assertIsNone(recovery.windows_game_running(program, mock.Mock(side_effect=OSError), lambda: []))

    def test_the_launcher_shows_a_message_box_on_windows_only_for_a_save_it_gave_back(self):
        user32 = mock.Mock()
        user32.MessageBoxW.return_value = 1
        self.assertEqual(launch.show_message(['one', 'two'], user32), 'shown')
        _, text, _, flags = user32.MessageBoxW.call_args.args
        self.assertEqual(text, 'one\n\ntwo')
        self.assertEqual(user32.MessageBoxW.call_args.args[2], 'Fallout Tactics: Co-op 1.4')
        self.assertTrue(flags & 0x10000 and flags & 0x40000)                # in the foreground, above the other windows
        for system, rows, boxes in (
                ('nt', [('A.sav', 'restored', '')], 1), ('posix', [('A.sav', 'restored', '')], 0),
                ('nt', [('A.sav', 'superseded-removed', '')], 0),
                ('nt', [('A.sav', 'left-as-found: PermissionError', 'A.sav.fotold')], 0)):
            installer = mock.Mock()
            with mock.patch.object(launch, 'os') as system_os, mock.patch.object(launch.save_recovery, 'recover', return_value=rows), \
                    mock.patch.object(launch, 'show_message', return_value='shown') as box, \
                    mock.patch.dict(sys.modules, {'alpha02_install': installer}), mock.patch.object(sys, 'stderr'):
                system_os.name = system
                launch.recover_saves(Path('game'), mock.Mock())
                self.assertEqual(box.call_count, boxes, (system, rows))
                probes = launch.save_recovery.recover.call_args.args[1]
                self.assertEqual(probes, (installer.open_error, installer.running_images) if system == 'nt' else None)

    def test_nothing_happens_while_a_game_runs_from_the_folder(self):
        app, saves = self.folder(**{'A.sav.fotold': 'old', 'A.sav': 'half'})
        with mock.patch.object(recovery, 'game_running', return_value=True):
            self.assertEqual(recovery.recover(app), [])
        self.assertEqual(self.held(saves), {'A.sav.fotold': 'old', 'A.sav': 'half'})
        self.assertFalse(recovery.game_running(app))

    @unittest.skipIf(os.name == 'nt', 'needs a privilege on Windows')
    def test_nothing_happens_in_a_save_folder_of_another_installation(self):
        held = {'A.sav': 'new', 'A.sav.fotdone': 'older', 'B.sav.fotold': 'old'}
        other, theirs = self.folder(**held)
        for part in ('core/user/save', 'core/user', 'core'):
            with self.subTest(part), tempfile.TemporaryDirectory() as tmp:
                app = Path(tmp)/'game'
                (app/part).parent.mkdir(parents=True)
                (app/part).symlink_to(other/part)
                rows = recovery.recover(app)
                self.assertEqual(rows, [('B.sav', 'left-as-found: linked save folder', 'B.sav.fotold')])
                self.assertIn('"B.sav.fotold"', recovery.notice(rows)[0])
                self.assertEqual(self.held(theirs), held)
        with tempfile.TemporaryDirectory() as tmp:                          # the game folder itself may be reached by a link
            (Path(tmp)/'game').symlink_to(other)
            self.assertEqual(len(recovery.recover(Path(tmp)/'game')), 2)

    def test_a_missing_folder_is_no_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(recovery.recover(Path(tmp)), [])

    def test_the_player_is_told_where_the_newer_file_is_and_its_new_name_loads(self):
        lines = recovery.notice([('Before the raid.sav', 'restored', 'Before the raid.sav.fotnew')])
        self.assertIn('"Before the raid.sav.fotnew"', lines[1])
        self.assertIn('"Before the raid newer.sav"', lines[1])
        self.assertEqual(files.save_name('user/save/Before the raid newer.sav'), 'Before the raid newer.sav')
        self.assertEqual(len(recovery.notice([('A.sav', 'restored', '')])), 1)
        self.assertEqual(recovery.notice([('A.sav', 'superseded-removed', '')]), [])


if __name__ == '__main__':
    unittest.main()
