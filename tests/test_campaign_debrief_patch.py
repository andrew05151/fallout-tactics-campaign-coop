"""Execute the actual emitted i386 hooks and bounded barrier under qemu.

Only existing engine/Win32 dependencies are stubs. They deliberately clobber
volatile registers; the real guard, list walk, local state, hooks and control
flow execute. This does not establish live DirectPlay/modal-UI acceptance.
"""
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from tools import campaign_debrief_patch as p

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'poc/integrated-coop-20261108/work/campaign-original-combat-xp-v1.exe'


def execute(folder, actions, *, mutation='', initial_flag=0, freeport=None,release=False,context='freeport',replacement=None):
    machine, symbols = p.code()
    actors=p.previous.ACTORS;data=p.DATA;address=p.ADDRESS;extra_init=[];extra_sections={};extra_asm=''
    if freeport is not None:
        from tools import campaign_freeport_debrief_patch as fp
        (folder/'prior.bin').write_bytes(machine)
        machine,symbols,_=fp.code(freeport,release,context=context);data=fp.DATA;address=fp.ADDRESS
        actors=tuple((slot,0,(owner,)) for _,_,slot,owner,_ in freeport.actors)
        extra_init=['mov dword ptr [0x91fd80],3','mov dword ptr [0x91fd90],offset world',
            'mov dword ptr [0x91fd94],offset client','mov dword ptr [0x91fe90],3',
            'mov dword ptr [0x91fe94],offset world','mov dword ptr [0x91fe24],3',
            'mov dword ptr [0x8bdd2c],offset manager','mov dword ptr [manager+0x10],offset map_name',
            'mov byte ptr [world+0x531],10','mov byte ptr [world+0x569],10']
        extra_sections={'prior':p.ADDRESS,'manager_slot':0x8bdd2c}
        extra_asm='.section .prior,"ax"\n.incbin "prior.bin"\n.section .manager_slot,"aw"\n.long 0\n'
    if replacement is not None:
        assert freeport is None
        machine,symbols=replacement['machine'],replacement['symbols']
        data,address=replacement['data'],replacement['address']
        extra_init+=replacement['init']
        extra_sections.update(replacement['sections'])
        extra_asm+=replacement['asm']
    (folder/'thunk.bin').write_bytes(machine)
    init = [
        'mov dword ptr [0x8bc564],offset world',
        'mov dword ptr [0x8bc384],offset game',
        'mov dword ptr [0x8bc494],offset window',
        f'mov byte ptr [0x8abd9d],{initial_flag}',
        'mov dword ptr [game],0x801ac8',
        'mov dword ptr [game+0xfa],0x801a58',
        'mov dword ptr [game+0xfe],offset client',
        'mov dword ptr [window],0x807ec0',
        'mov dword ptr [other_window],0x807ec0',
        'mov dword ptr [window+0x10c],99',
        'mov dword ptr [client],0x824ec0',
        'mov dword ptr [client+9],0x824d34',
        'mov dword ptr [client+0x130],0x11112222',
        'mov dword ptr [client+0x142],offset head',
        'mov dword ptr [client+0x146],2',
        'mov byte ptr [client+0x104],1',
        'mov dword ptr [head],offset own',
        'mov dword ptr [head+4],offset peer',
        'mov dword ptr [own],offset peer',
        'mov dword ptr [own+4],offset head',
        'mov dword ptr [peer],offset head',
        'mov dword ptr [peer+4],offset own',
        'mov byte ptr [own+8],1', 'mov byte ptr [peer+8],1',
        'mov byte ptr [own+9],1', 'mov byte ptr [peer+9],1',
        'mov byte ptr [own+0xf],1', 'mov byte ptr [peer+0xf],1',
        'mov dword ptr [own+0x35],0x11112222',
        'mov dword ptr [peer+0x35],0x33334444',
        'mov dword ptr [own+0x39],0',
        'mov dword ptr [peer+0x39],1',
        'mov dword ptr [world+0x733],offset players',
        'mov dword ptr [world+0x737],offset players+40*349',
        'mov dword ptr [world+0x743],offset entities',
        'mov dword ptr [world+0x747],offset entities+2000*8',
        'mov byte ptr [world+0x7c9],1',
        'mov byte ptr [world+0x582],10', 'mov byte ptr [world+0x5ba],10',
    ]
    for index, team in ((1, 1), (38, 8)):
        at = f'players+{index}*349'
        init += [f'mov dword ptr [{at}],0x80942c',
                 f'mov byte ptr [{at}+4],1',
                 f'mov dword ptr [{at}+0x159],2',
                 f'mov dword ptr [{at}+0x3b],{index}',
                 f'mov word ptr [{at}+0x39],{team}']
    init+=extra_init
    for i, (slot, generation, owners) in enumerate(actors):
        at = f'actors+{i}*0x200'
        init += [f'mov dword ptr [entities+{slot}*8],offset {at}',
                 f'mov word ptr [entities+{slot}*8+6],{generation}',
                 f'mov dword ptr [{at}],0x80c1d0',
                 f'mov dword ptr [{at}+0x146],{(slot << 16) | generation}',
                 f'mov dword ptr [{at}+0x163],{owners[-1]}']
    # These sentinels cover unrelated state that the ending patch must not write.
    init += ['mov dword ptr [world+0x6fb],0x12345678',
             'mov dword ptr [actors+0x17],0x11223344',
             'mov dword ptr [players+349+0x3f],0x42aa0000',
             'mov dword ptr [players+38*349+0x3f],0x43bb0000']
    asm = f'''.intel_syntax noprefix
.equ D, {data}
.equ OPENED, {symbols['opened']}
.equ DONE, {symbols['done']}
.equ COMPLETE, {symbols['complete']}
.equ COMPETITIVE, {symbols['competitive']}
.section .text,"ax"
.global _start
_start:
 {'; '.join(init)}
 {mutation}
 {actions}
 cmp dword ptr [world+0x6fb],0x12345678
 jne failed
 cmp dword ptr [actors+0x17],0x11223344
 jne failed
 cmp dword ptr [players+349+0x3f],0x42aa0000
 jne failed
 cmp dword ptr [players+38*349+0x3f],0x43bb0000
 jne failed
 xor ebx,ebx
 jmp exit
failed: mov ebx,1
exit: mov eax,1
 int 0x80

# Every new native pointer must pass this dependency before use. Invalid
# fixture pointers are outside the declared mapped heap; the real Win32 IAT
# supplies the process mapping check in the Windows/Wine executable.
bad_read:
 mov eax,[esp+4]
 cmp eax,offset heap
 jb bad
 add eax,[esp+8]
 jc bad
 cmp eax,offset heap_end
 ja bad
 xor eax,eax
 jmp bad_exit
bad: mov eax,1
bad_exit:
 mov ecx,0xdeadbeef
 mov edx,0xcafebabe
 ret 8

seed:
 mov eax,0x5a5a5a5a
 mov ebx,0x11111111
 mov ecx,0x22222222
 mov edx,0x33333333
 mov esi,0x44444444
 mov edi,0x55555555
 mov ebp,0x66666666
 ret
check_nonvolatile:
 cmp ebx,0x11111111
 jne failed
 cmp esi,0x44444444
 jne failed
 cmp edi,0x55555555
 jne failed
 cmp ebp,0x66666666
 jne failed
 ret
check_volatile:
 cmp ecx,0x22222222
 jne failed
 cmp edx,0x33333333
 jne failed
 ret
do_open:
 call seed
 mov [saved_sp],esp
 stc
 call OPENED
 pushfd
 pop dword ptr [saved_flags]
 cmp esp,[saved_sp]
 jne failed
 cmp eax,[0x8bc494]
 jne failed
 test dword ptr [saved_flags],1
 jz failed
 call check_nonvolatile
 call check_volatile
 ret
do_done:
 call seed
 mov ecx,offset window
 mov [saved_sp],esp
 push 0
 call DONE
 cmp esp,[saved_sp]
 jne failed
 call check_nonvolatile
 ret
do_complete:
 call seed
 mov [saved_sp],esp
 stc
 call COMPLETE
 pushfd
 pop dword ptr [saved_flags]
 mov [last_result],eax
 cmp esp,[saved_sp]
 jne failed
 test dword ptr [saved_flags],1
 jz failed
 and eax,0xffffff00
 cmp eax,0x5a5a5a00
 jne failed
 call check_nonvolatile
 call check_volatile
 ret
do_competitive:
 call seed
 mov ecx,offset world
 mov [saved_sp],esp
 call COMPETITIVE
 mov [last_result],eax
 cmp esp,[saved_sp]
 jne failed
 call check_nonvolatile
 ret
close_window:
 inc dword ptr [close_calls]
 mov byte ptr [0x8abd9d],1
 mov dword ptr [0x8bc494],0
 mov eax,0xabad1dea
 xor ecx,ecx
 mov edx,0xdeadbeef
 ret 4
.section .open_continue,"ax"
 mov dword ptr [eax+0x10c],0
 ret
.section .done_continue,"ax"
 inc dword ptr [audio_calls]
 ret 4
.section .publish,"ax"
 cmp ecx,offset client
 jne failed
 inc dword ptr [send_calls]
 movzx eax,byte ptr [ecx+0x104]
 mov [sent_value],eax
 mov eax,0xdeadbeef
 xor ecx,ecx
 mov edx,0xcafebabe
 ret
.section .competitive_native,"ax"
 inc dword ptr [winner_calls]
 mov al,1
 ret
.section .competitive_continue,"ax"
 ret
.section .iat,"aw"
 .long bad_read
.section .window_vtable,"a"
 .zero 0x34
 .long close_window
.section .native_complete,"aw"
 .byte 0
.section .globals,"aw"
 .zero 0x600
.section .thunk,"ax"
 .incbin "thunk.bin"
.section .phase,"aw"
 .zero {4096 if freeport is not None else 64}
.section .data,"aw"
saved_sp:.long 0
saved_flags:.long 0
last_result:.long 0
send_calls:.long 0
sent_value:.long 0
close_calls:.long 0
audio_calls:.long 0
winner_calls:.long 0
heap:
world:.zero 0x800
other_world:.zero 0x800
game:.zero 0x300
client:.zero 0x260
server:.zero 0x100
window:.zero 0x140
other_window:.zero 0x140
head:.zero 8
own:.zero 0x40
peer:.zero 0x40
players:.zero 64*349
entities:.zero 2000*8
actors:.zero 3*0x200
manager:.zero 0x100
map_name:.byte {','.join(str(b) for b in ('user/$$current$$/'+{'freeport':'mission02.sav','rockfalls':'mission03.sav'}[context]+'\0').encode('utf-16-le'))}
heap_end:
{extra_asm}
'''
    (folder/'fixture.s').write_text(asm)
    subprocess.run(['as', '--32', '-o', 'fixture.o', 'fixture.s'], cwd=folder,
                   check=True, capture_output=True)
    sections = {'text': 0xa00000, 'open_continue': 0x68820c,
                'done_continue': 0x4d0ab7, 'publish': 0x6347a0,
                'competitive_native': 0x4fd320, 'competitive_continue': 0x4fcb04,
                'iat': p.IAT_BAD_READ, 'window_vtable': 0x807ec0,
                'native_complete': 0x8abd9d, 'globals': 0x8bc000,
                'thunk': address, 'phase': data if replacement is not None else p.DATA, 'data': 0xb00000}
    sections.update(extra_sections)
    args = ['ld', '-m', 'elf_i386', '-e', '_start', '-o', 'fixture']
    args += [f'--section-start=.{name}=0x{at:x}' for name, at in sections.items()]
    subprocess.run(args+['fixture.o'], cwd=folder, check=True, capture_output=True)
    return subprocess.run(['qemu-i386', str(folder/'fixture')], cwd=folder,
                          capture_output=True, timeout=5)


def expect_result(value):
    return f'call do_complete; cmp byte ptr [last_result],{value}; jne failed\n'


class DebriefPatch(unittest.TestCase):
    def run_fixture(self, actions, **kwargs):
        if not all(shutil.which(x) for x in ('as', 'ld', 'objcopy', 'nm', 'qemu-i386')):
            self.skipTest('Installed i386 binutils/qemu fixture dependencies required')
        with tempfile.TemporaryDirectory(prefix='debrief-test-') as path:
            result = execute(Path(path), actions, **kwargs)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))

    def test_actual_native_fallback_and_register_stack_flags(self):
        for flag in (0, 1):
            with self.subTest(flag=flag):
                self.run_fixture(expect_result(flag)+'''
 cmp dword ptr [send_calls],0
 jne failed
''', initial_flag=flag)

    def test_sp_open_keeps_original_window_and_completion(self):
        self.run_fixture('call do_open\n'+expect_result(1)+'''
 cmp dword ptr [D],0
 jne failed
 cmp dword ptr [window+0x10c],0
 jne failed
 cmp dword ptr [send_calls],0
 jne failed
''', mutation='mov byte ptr [world+0x7c9],0', initial_flag=1)

    def test_stale_boolean_readiness_cannot_release_before_both_done(self):
        for stale in (0, 1):
            with self.subTest(stale=stale):
                self.run_fixture('''
 call do_open
 cmp dword ptr [D],1
 jne failed
 cmp dword ptr [sent_value],2
 jne failed
 cmp byte ptr [peer+9],1
 jne failed
 mov byte ptr [0x8abd9d],1
'''+expect_result(0)+'''
 call do_done
 cmp dword ptr [close_calls],1
 jne failed
 cmp dword ptr [audio_calls],1
 jne failed
 cmp dword ptr [D+28],1
 jne failed
 cmp dword ptr [sent_value],3
 jne failed
 mov byte ptr [own+9],3
 mov byte ptr [peer+9],2
'''+expect_result(0)+'''
 mov byte ptr [peer+9],3
'''+expect_result(1), mutation=f'mov byte ptr [client+0x104],{stale}')

    def test_peer_first_ack_survives_late_open_and_snapshot_regression(self):
        self.run_fixture('''
 call do_open
 cmp byte ptr [peer+9],3
 jne failed
 call do_done
 mov byte ptr [own+9],3
 mov byte ptr [client+0x104],2
'''+expect_result(0)+'''
 cmp dword ptr [send_calls],3
 jne failed
 cmp dword ptr [D+28],1
 jne failed
 cmp byte ptr [client+0x104],3
 jne failed
'''+expect_result(1)+'''
 cmp dword ptr [send_calls],3
 jne failed
''', mutation='mov byte ptr [peer+9],3')

    def test_new_display_resets_local_epoch_and_unsupported_new_display(self):
        self.run_fixture('''
 call do_open
 call do_open
 cmp dword ptr [send_calls],1
 jne failed
 call do_done
 mov byte ptr [own+9],3
 mov byte ptr [peer+9],3
'''+expect_result(1)+'''
 # Native loading supplies fresh0/1; same allocation can be reused.
 mov byte ptr [peer+9],1
 mov dword ptr [0x8bc494],offset window
 call do_open
 cmp dword ptr [D+28],0
 jne failed
 cmp byte ptr [client+0x104],2
 jne failed
'''+expect_result(0)+'''
 call do_done
 mov byte ptr [world+0x7c9],0
 mov dword ptr [0x8bc494],offset window
 call do_open
 cmp dword ptr [D],0
 jne failed
'''+expect_result(1))

    def test_unacknowledged_same_address_reuse_revalidates_before_fast_return(self):
        # The independent review reproduced SP pointer reuse before Done.
        # Retain original native completion after every unsupported new display,
        # including native load0/1 while all allocation addresses remain equal.
        for ready in (0, 1):
            for mutation in ('mov byte ptr [world+0x7c9],0',
                             'mov word ptr [players+38*349+0x39],2',
                             'mov dword ptr [client],42',
                             'mov dword ptr [window],42',
                             'mov dword ptr [peer+0x35],0x11112222'):
                with self.subTest(ready=ready, mutation=mutation):
                    self.run_fixture('''
 call do_open
 cmp dword ptr [D],1
 jne failed
 cmp dword ptr [D+28],0
 jne failed
'''+f'mov byte ptr [client+0x104],{ready}\n'+mutation+'''
 mov byte ptr [0x8abd9d],1
 call do_open
 cmp dword ptr [D],0
 jne failed
 cmp dword ptr [D+28],0
 jne failed
 cmp dword ptr [send_calls],1
 jne failed
'''+expect_result(1)+'''
 call do_competitive
 cmp dword ptr [winner_calls],1
 jne failed
''')
        # A valid fresh originalMP debrief still admits native0/1; it must
        # initialize/publish2 instead of taking a stale same-window fast return.
        for ready in (0, 1):
            with self.subTest(fresh_supported_ready=ready):
                self.run_fixture('call do_open\n'+
                                 f'mov byte ptr [client+0x104],{ready}\n'+'''
 call do_open
 cmp dword ptr [D],1
 jne failed
 cmp dword ptr [send_calls],2
 jne failed
 cmp byte ptr [client+0x104],2
 jne failed
'''+expect_result(0))

    def test_done_scope_and_actual_local_close_are_required(self):
        self.run_fixture('''
 call do_open
 call seed
 mov ecx,offset other_window
 push 0
 call DONE
 cmp dword ptr [D+28],0
 jne failed
 mov byte ptr [own+9],3
 mov byte ptr [peer+9],3
'''+expect_result(0)+'''
 call do_done
 mov byte ptr [0x8abd9d],0
'''+expect_result(0)+'''
 mov byte ptr [0x8abd9d],1
'''+expect_result(1))

    def test_open_profile_admission_and_invalid_pointer_guards(self):
        mutations = {
            'world_null':'mov dword ptr [0x8bc564],0',
            'world_invalid':'mov dword ptr [0x8bc564],0xc01000',
            'game_null':'mov dword ptr [0x8bc384],0',
            'game_type':'mov dword ptr [game],42',
            'game_gui_type':'mov dword ptr [game+0xfa],42',
            'client_invalid':'mov dword ptr [game+0xfe],0xc01000',
            'client_type':'mov dword ptr [client],42',
            'client_gui_type':'mov dword ptr [client+9],42',
            'server_invalid':'mov dword ptr [client+0x248],0xc01000',
            'server_type':'mov dword ptr [client+0x248],offset server',
            'players_invalid':'mov dword ptr [world+0x733],0xc01000',
            'players_short':'mov dword ptr [world+0x737],offset players+38*349',
            'players_misaligned_end':'inc dword ptr [world+0x737]',
            'extra_human':'mov dword ptr [players+3*349+0x159],2; mov byte ptr [players+3*349+4],1',
            'human_type':'mov dword ptr [players+38*349],0',
            'human_inactive':'mov byte ptr [players+38*349+4],0',
            'human_team':'mov word ptr [players+38*349+0x39],2',
            'hostile':'mov byte ptr [world+0x582],246',
            'entities_invalid':'mov dword ptr [world+0x743],0xc01000',
            'actor_invalid':'mov dword ptr [entities+656*8],0xc01000',
            'actor_generation':'inc word ptr [entities+656*8+6]',
            'actor_identity':'inc dword ptr [actors+0x146]',
            'actor_owner':'mov dword ptr [actors+0x200+0x163],38',
            'window_type':'mov dword ptr [window],42',
        }
        for name, mutation in mutations.items():
            with self.subTest(name=name):
                self.run_fixture('call do_open\n'+expect_result(1)+'''
 cmp dword ptr [D],0
 jne failed
 cmp dword ptr [send_calls],0
 jne failed
''', mutation=mutation, initial_flag=1)

    def test_membership_guards_fail_closed_after_admitted_done(self):
        mutations = {
            'count':'mov dword ptr [client+0x146],1',
            'null_head':'mov dword ptr [client+0x142],0',
            'invalid_head':'mov dword ptr [client+0x142],0xc01000',
            'empty':'mov dword ptr [head],offset head',
            'null_node':'mov dword ptr [head],0',
            'invalid_node':'mov dword ptr [own],0xc01000',
            'cycle':'mov dword ptr [peer],offset own',
            'early_end':'mov dword ptr [own],offset head',
            'backlink':'mov dword ptr [peer+4],offset head',
            'tail':'mov dword ptr [head+4],offset own',
            'not_connected':'mov byte ptr [peer+8],0',
            'not_human':'mov byte ptr [peer+0xf],0',
            'null_identity':'mov dword ptr [peer+0x35],0',
            'duplicate_id':'mov dword ptr [peer+0x35],0x11112222',
            'changed_peer':'mov dword ptr [peer+0x35],0x77778888',
            'changed_own':'mov dword ptr [client+0x130],0x55556666',
            'duplicate_slot':'mov dword ptr [peer+0x39],0',
            'invalid_slot':'mov dword ptr [peer+0x39],16',
            'invalid_context':'mov dword ptr [game+0xfe],0xc01000',
        }
        for name, mutation in mutations.items():
            with self.subTest(name=name):
                self.run_fixture('''
 call do_open
 call do_done
 mov byte ptr [own+9],3
 mov byte ptr [peer+9],3
'''+mutation+'\n'+expect_result(0)+'''
 cmp dword ptr [send_calls],2
 jne failed
''')

    def test_host_server_type_guard_and_distinct_transport_identity(self):
        self.run_fixture('''
 call do_open
 cmp dword ptr [D],1
 jne failed
 cmp dword ptr [D+20],0x11112222
 jne failed
 cmp dword ptr [D+24],0x33334444
 jne failed
 call do_done
 mov byte ptr [own+9],3
 mov byte ptr [peer+9],3
'''+expect_result(1), mutation='''
 mov dword ptr [client+0x248],offset server
 mov dword ptr [server],0x825260
''')

    def test_last_team_winner_is_suppressed_only_for_current_ending(self):
        self.run_fixture('''
 # No owned phase: preserve original competitive check and result.
 call do_competitive
 cmp dword ptr [winner_calls],1
 jne failed
 cmp byte ptr [last_result],1
 jne failed
 call do_open
 call do_competitive
 cmp dword ptr [winner_calls],1
 jne failed
 cmp byte ptr [last_result],0
 jne failed
 call do_done
 # A normal peer exit can deactivate one Player and remove a replica node.
 mov byte ptr [players+38*349+4],0
 mov dword ptr [client+0x146],1
 call do_competitive
 cmp dword ptr [winner_calls],1
 jne failed
 cmp byte ptr [last_result],0
 jne failed
 # The next native load reuses pointers but restores ordinary readiness1.
 mov byte ptr [client+0x104],1
 call do_competitive
 cmp dword ptr [winner_calls],2
 jne failed
 cmp byte ptr [last_result],1
 jne failed
 # Neither SP nor a different context is covered by an old ending latch.
 mov byte ptr [client+0x104],3
 mov byte ptr [world+0x7c9],0
 call do_competitive
 cmp dword ptr [winner_calls],3
 jne failed
''')

    def test_competitive_fallback_rejects_stale_or_invalid_scope(self):
        mutations = {
            'world_changed':'mov dword ptr [0x8bc564],offset other_world',
            'game_changed':'mov dword ptr [0x8bc384],offset other_window',
            'game_type':'mov dword ptr [game],0',
            'client_changed':'mov dword ptr [game+0xfe],offset other_window',
            'client_type':'mov dword ptr [client],0',
            'window_changed':'mov dword ptr [0x8bc494],offset other_window',
            'next_load_zero':'mov byte ptr [client+0x104],0',
        }
        for name, mutation in mutations.items():
            with self.subTest(name=name):
                self.run_fixture('call do_open\n'+mutation+'''
 call do_competitive
 cmp dword ptr [winner_calls],1
 jne failed
 cmp byte ptr [last_result],1
 jne failed
''')
        self.run_fixture('''
 call do_open
 call do_done
 mov byte ptr [0x8abd9d],0
 call do_competitive
 cmp dword ptr [winner_calls],1
 jne failed
''')

    @unittest.skipUnless(SOURCE.is_file(), 'Exact owner asset required')
    def test_exact_image_reversal_diff_and_section_permissions(self):
        raw = SOURCE.read_bytes()
        output = p.transform(raw)
        self.assertEqual(p.transform(output, reverse=True), raw)
        pe, opt, table = p._headers(output)
        self.assertEqual(struct.unpack_from('<H', output, pe+6)[0], 7)
        self.assertEqual(struct.unpack_from('<I', output, table+6*40+36)[0], 0xc0000040)
        self.assertEqual(struct.unpack_from('<I', output, table+5*40+36)[0], 0x60000020)
        machine, _ = p.code()
        allowed = set()
        for start, size in ((pe+6, 2), (opt+8, 4), (opt+56, 4),
                            (table+5*40+8, 4), (table+6*40, 40),
                            (p.RAW_OFFSET, len(machine))):
            allowed.update(range(start, start+size))
        for at, old, _ in p.HOOKS:
            allowed.update(range(at-p.BASE, at-p.BASE+len(old)))
        changed = {i for i, (a, b) in enumerate(zip(raw, output)) if a != b}
        self.assertLessEqual(changed, allowed)
        self.assertEqual(output[p.DATA_RAW:], bytes(p.ALLOCATION))
        self.assertEqual(output[0x51a000:0x51a38b], raw[0x51a000:0x51a38b])
        for address, size in ((0x57d950, 0x200), (0x4e05f0, 0x100),
                              (0x680b60, 0x2ca), (0x4fcff0, 0x220)):
            self.assertEqual(output[address-p.BASE:address-p.BASE+size],
                             raw[address-p.BASE:address-p.BASE+size])
        for candidate, reverse in ((raw, True), (output, False),
                                   (output[:-1], True), (raw[:-1], False)):
            with self.assertRaises(ValueError):
                p.transform(candidate, reverse=reverse)
        changed_image = bytearray(output)
        changed_image[-1] = 1
        with self.assertRaises(ValueError):
            p.transform(bytes(changed_image), reverse=True)


if __name__ == '__main__':
    unittest.main()
