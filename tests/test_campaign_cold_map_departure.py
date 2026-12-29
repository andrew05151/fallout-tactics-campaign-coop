"""Execute the emitted cold-map departure code under i386 emulation.

Fixtures stand in for the original map objects, the Guest-confirmation gate and
the downstream native departure targets. This is not paired Wine evidence.
"""
from hashlib import sha256
from pathlib import Path
import shutil
import resource
import struct
import subprocess
import tempfile
import unittest

from tools import campaign_cold_map_departure as d
from tools import campaign_cold_map_entry as entry
from tools import campaign_map_transition as maps


CONFIRMED = 0x180100
ORDINARY = dict(mouse=0x180200, destination=0x180210, admission=0x180220)
HELD = dict(mouse=0x180300, destination=0x180310, admission=0x180320)
CODE_AT = 0x1700000
SCOPE_CURRENT, SCOPE_BAD = 0x180400, 0x180410
STORY_STAGE = 0x180420
EXITS = {d.RESUME_NEXT: 14, d.RESUME_DONE: 15, d.SHARED_DEPARTURE: 10, d.NOT_READY: 11, d.PRIOR_OTHER: 12, d.COUNT_COMPARE: 13,
         SCOPE_CURRENT: 16, SCOPE_BAD: 17,
         **{v: 20+i for i, v in enumerate(ORDINARY.values())},
         **{v: 30+i for i, v in enumerate(HELD.values())}}
R176 = d.confirm.DATA + 512 + 176
PAGES = (0x1581000, 0x1561000, d.confirm.updates.DATA, 0x15a3000, 0xd1b000, 0xd0e000, 0xd02000, 0x8bc000)
WORLD, CLIENT, MANAGER, GAME = 0x2000001, 0x2000002, 0x2000003, 0


def run(setup, *, entry_label='cold_select', checks='', confirmed=1, ecx='0x2000010',
        call=False, story_stage=0):
    machine, labels = d.code(CODE_AT, confirmed=CONFIRMED, live=CONFIRMED+0x10, applied=CONFIRMED+0x20,
                             ordinary=ORDINARY, held=HELD, scope_current=SCOPE_CURRENT,
                             scope_bad=SCOPE_BAD, story_stage=STORY_STAGE)
    exits = ''.join(f'''
.section .x{at:x},"ax"
 mov ebx,{code}
 jmp done
''' for at, code in EXITS.items())
    asm = f'''.intel_syntax noprefix
.equ A,{maps.DATA:#x}
.equ E,{entry.DATA:#x}
.equ S,{d.DATA:#x}
.equ B,{d.TERMINAL:#x}
.equ H,0xd1b000
.equ F,0xd0e000
.equ R,{d.confirm.DATA + 512:#x}
.equ J,{d.confirm.scope.reconnect.DATA:#x}
.equ W,{d.confirm.updates.DATA:#x}
.section .text,"ax"
.global _start
_start:
 mov dword ptr [A],2
 mov dword ptr [A+4],1
 mov dword ptr [A+8],{CLIENT:#x}
 mov dword ptr [A+12],{ecx}
 mov dword ptr [A+16],{ecx}
 mov dword ptr [A+0x1c],{WORLD:#x}
 mov dword ptr [E],2
 mov dword ptr [E+4],1
 mov dword ptr [E+24],{MANAGER:#x}
 mov dword ptr [E+28],{WORLD:#x}
 mov dword ptr [E+32],3
 mov dword ptr [H],3
 mov dword ptr [H+8],7
 mov dword ptr [F+4],1
 mov dword ptr [F+16],{CLIENT:#x}
 mov dword ptr [J+504],{d.COLD_SOURCE}
 mov dword ptr [0xd02000],0
 mov dword ptr [0x8bc564],{WORLD:#x}
 mov dword ptr [0x8bdd2c],{MANAGER:#x}
 mov dword ptr [0x8bc384],{GAME:#x}
 mov dword ptr [stub_result],{confirmed}
{setup}
 mov ecx,{ecx}
 mov edi,offset ack
 mov eax,0x55
 {'call' if call else 'jmp'} {labels[entry_label]:#x}
 {'mov ebx,40' if call else ''}
 {'jmp done' if call else ''}
done:
{checks}
 mov eax,1
 int 0x80
fail:
 mov ebx,99
 mov eax,1
 int 0x80
.section .stub,"ax"
 mov eax,[stub_result]
 ret
.section .livestub,"ax"
 mov eax,[stub_result]
 ret
.section .appliedstub,"ax"
 ret
.section .stage,"ax"
 mov eax,{story_stage}
 ret
.section .data1,"aw"
stub_result:.long 0
ack:.zero 0x80
{exits}
.section .machine,"ax"
 .byte {','.join(map(str, machine))}
'''
    sections = [(CONFIRMED, 'stub'), (CONFIRMED+0x10, 'livestub'), (CONFIRMED+0x20, 'appliedstub'),
                (STORY_STAGE, 'stage'), (CODE_AT, 'machine'), (0x1500000, 'data1')]
    sections += [(at, f'x{at:x}') for at in EXITS]
    with tempfile.TemporaryDirectory(prefix='cold-departure-') as tmp:
        folder = Path(tmp)
        page_asm = ''.join(f'.section .p{at:x},"aw"\n .zero {0x2000 if at == 0x8bc000 else 0x1000}\n' for at in PAGES)
        (folder/'case.s').write_text(asm + page_asm)
        parts = sections + [(at, f'p{at:x}') for at in PAGES]
        (folder/'case.ld').write_text('SECTIONS {\n.text : { *(.text) }\n' + ''.join(
            f'. = {at:#x}; .{name} : {{ *(.{name}) }}\n' for at, name in sorted(parts)) + '}\n')
        for argv in (('as', '--32', '-o', 'case.o', 'case.s'),
                     ('ld', '-m', 'elf_i386', '-T', 'case.ld', '-e', '_start', '-o', 'case', 'case.o')):
            result = subprocess.run(argv, cwd=folder, capture_output=True)
            if result.returncode:
                raise AssertionError(result.stderr.decode())
        return subprocess.run(('qemu-i386', str(folder/'case')), capture_output=True, timeout=5,
                              preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
                              ).returncode


def terminal(*offsets):
    return ''.join(f' cmp dword ptr [B+{o}],{v}\n jne fail\n' for o, v in offsets)


@unittest.skipUnless(shutil.which('qemu-i386') and shutil.which('as') and shutil.which('ld'),
                     'actual emitted i386 required')
class ColdDeparture(unittest.TestCase):
    def test_current_confirmed_host_lease_arms_receipt_and_takes_shared_departure(self):
        code = run('', checks=terminal((0, 4), (4, WORLD), (8, GAME), (12, CLIENT), (16, 1),
                                       (20, 7), (48, 1), (60, 0), (64, MANAGER), (640, 0))
                   + ' cmp dword ptr [S],1\n jne fail\n cmp byte ptr [B+52],1\n jne fail\n'
                     f' cmp dword ptr [R+176],0\n jne fail\n')
        self.assertEqual(code, 10)

    def test_missing_guest_receipt_waits_without_touching_terminal(self):
        code = run('', confirmed=0, checks=terminal((0, 0), (4, 0)) + ' cmp dword ptr [S],0\n jne fail\n')
        self.assertEqual(code, 11)

    def test_other_roles_contexts_windows_and_unleased_maps_keep_prior_route(self):
        for setup in (' mov dword ptr [A+4],38\n', ' mov dword ptr [0xd02000],4\n',
                      ' mov dword ptr [E],3\n', ' mov dword ptr [A],3\n',
                      ' mov dword ptr [A+12],0x2000020\n'):
            with self.subTest(setup=setup):
                self.assertEqual(run(setup, checks=terminal((0, 0))), 12)

    def test_every_lease_identity_mismatch_waits(self):
        for setup in (' mov dword ptr [H],2\n', ' mov dword ptr [0x8bc564],0x2000009\n',
                      ' mov dword ptr [0x8bdd2c],0x2000009\n', ' mov dword ptr [F+16],0x2000009\n',
                      ' mov dword ptr [F+4],0\n', ' mov dword ptr [E+4],38\n',
                      ' mov dword ptr [E+32],2\n', ' mov dword ptr [E+28],0x2000009\n',
                      ' mov dword ptr [A+0x1c],0x2000009\n'):
            with self.subTest(setup=setup):
                self.assertEqual(run(setup, checks=terminal((0, 0))), 11)

    def test_foreign_terminal_state_is_never_overwritten(self):
        self.assertEqual(run(' mov dword ptr [B],3\n mov dword ptr [B+4],0x1234\n',
                             checks=terminal((0, 3), (4, 0x1234))), 11)
        self.assertEqual(run(' mov dword ptr [B],4\n mov dword ptr [B+4],0x1234\n',
                             checks=terminal((4, 0x1234))), 11)

    def test_prior_cold_arming_is_idempotent(self):
        setup = ' mov dword ptr [S],1\n mov dword ptr [B],4\n'
        self.assertEqual(run(setup), 10)

    def test_busy_receipt_scratch_refuses_instead_of_racing_the_provider_callback(self):
        self.assertEqual(run(f' mov dword ptr [{R176}],1\n', checks=terminal((0, 0))
                             + f' cmp dword ptr [{R176}],1\n jne fail\n'), 11)

    def test_party_count_follows_acknowledgment_only_for_armed_cold_lease(self):
        self.assertEqual(run(' mov dword ptr [S],1\n mov dword ptr [ack+0x38],2\n',
                             entry_label='cold_count',
                             checks=' cmp eax,2\n jne fail\n'+terminal((24, 2))), 13)
        self.assertEqual(run(' mov dword ptr [ack+0x38],2\n', entry_label='cold_count',
                             checks=' cmp eax,0x55\n jne fail\n'+terminal((24, 0))), 13)
        for state in (' mov dword ptr [0xd02000],1\n', ' mov dword ptr [J+504],1\n'):
            self.assertEqual(run(state+' mov dword ptr [S],1\n mov dword ptr [ack+0x38],2\n'
                                 ' mov dword ptr [B+24],4\n', entry_label='cold_count',
                                 checks=' cmp eax,0x55\n jne fail\n'+terminal((24, 4))), 13)

    def test_resume_continues_only_for_an_armed_committed_cold_lease(self):
        committed = f' mov dword ptr [{d.COMMITTED:#x}],4\n'
        returned = ' mov dword ptr [S],1\n mov dword ptr [B],4\n mov dword ptr [A],3\n mov dword ptr [A+20],4\n'
        self.assertEqual(run(returned+committed, entry_label='cold_resume',
                             checks=terminal((0, 6))+' cmp dword ptr [S],0\n jne fail\n'), 14)
        source = f' mov dword ptr [{d.SOURCE:#x}],{d.COLD_SOURCE}\n'
        self.assertEqual(run(returned+committed+source, entry_label='cold_resume',
                             checks=f' cmp dword ptr [{d.SOURCE:#x}],{d.ENCOUNTER_SOURCE}\n jne fail\n'
                             f' cmp dword ptr [{d.TARGET:#x}],{d.ENCOUNTER_SOURCE}\n jne fail\n'), 14)
        self.assertEqual(run(returned+committed+f' mov dword ptr [{d.SOURCE:#x}],1\n', entry_label='cold_resume',
                             checks=f' cmp dword ptr [{d.SOURCE:#x}],1\n jne fail\n'), 15)
        self.assertEqual(run(returned+committed+' mov dword ptr [A+20],3\n', entry_label='cold_resume',
                             checks=terminal((0, 4))), 15)
        self.assertEqual(run(returned+committed+' mov dword ptr [A],2\n', entry_label='cold_resume',
                             checks=terminal((0, 4))), 15)
        self.assertEqual(run(returned+' mov dword ptr [B],6\n'+committed, entry_label='cold_resume',
                             checks=terminal((0, 6))), 14)
        self.assertEqual(run(returned+' mov dword ptr [B],2\n'+committed, entry_label='cold_resume',
                             checks=terminal((0, 2))), 15)
        for setup in (returned+' mov dword ptr [S],0\n'+committed, committed, ' mov dword ptr [S],1\n', ' mov dword ptr [S],1\n'
                      f' mov dword ptr [{d.COMMITTED:#x}],1\n',
                      ' mov dword ptr [S],1\n'+committed+' mov dword ptr [0xd02000],1\n'):
            with self.subTest(setup=setup):
                self.assertEqual(run(setup, entry_label='cold_resume'), 15)

    def test_host_resumes_the_committed_original_story_selection(self):
        returned = ' mov dword ptr [S],1\n mov dword ptr [B],4\n mov dword ptr [A],3\n mov dword ptr [A+20],4\n'
        for destination in (2, 3):
            with self.subTest(destination=destination):
                committed = f' mov dword ptr [{d.COMMITTED:#x}],{destination}\n'
                self.assertEqual(run(returned+committed, entry_label='cold_resume',
                                     checks=terminal((0, 6))+
                                     f' cmp dword ptr [J+508],{destination}\n jne fail\n'
                                     ' cmp dword ptr [S],0\n jne fail\n cmp eax,0x55\n jne fail\n'), 14)
        unrecognized = f' mov dword ptr [{d.COMMITTED:#x}],5\n'
        self.assertEqual(run(returned+unrecognized, entry_label='cold_resume',
                             checks=terminal((0, 4))), 15)

    def test_guest_arms_a_map_identity_receipt_only_from_a_current_cold_apply(self):
        guest = ' mov dword ptr [A+4],38\n'
        arm = terminal((0, 3), (4, WORLD), (12, CLIENT), (16, 38), (64, MANAGER))
        self.assertEqual(run(guest, entry_label='guest_applied', call=True, checks=arm), 40)
        for setup in (guest+' mov dword ptr [B],6\n', guest+' mov dword ptr [E],3\n',
                      guest+' mov dword ptr [A],3\n', guest+' mov dword ptr [A+0x1c],0x2000009\n', ' '):
            with self.subTest(setup=setup):
                self.assertEqual(run(setup, entry_label='guest_applied', call=True,
                                     checks=' cmp dword ptr [S+28],0\n jne fail\n'), 40)
        self.assertEqual(run(guest, entry_label='guest_applied', call=True, confirmed=0,
                             checks=terminal((0, 0))), 40)

    def test_guest_qualifies_the_retained_reconnect_receipt_with_the_same_identity_checks(self):
        guest = (' mov dword ptr [A+4],38\n mov dword ptr [J],1\n mov dword ptr [J+4],2\n'
                 f' mov dword ptr [J+8],{CLIENT:#x}\n mov dword ptr [J+12],0x2000050\n'
                 f' mov dword ptr [W+12],{CLIENT:#x}\n mov dword ptr [W+28],0x2000050\n'
                 ' mov dword ptr [W+40],0\n mov dword ptr [W+24],38\n mov dword ptr [W+4],0x71\n'
                 ' mov dword ptr [W+16],0x72\n mov dword ptr [W+20],0x73\n mov dword ptr [W+8],0x74\n')
        done = (' cmp dword ptr [J],2\n jne fail\n cmp dword ptr [J+140],0x71\n jne fail\n'
                ' cmp dword ptr [J+144],0x72\n jne fail\n cmp dword ptr [J+148],0x73\n jne fail\n'
                ' cmp dword ptr [J+152],0x74\n jne fail\n cmp dword ptr [S+40],3\n jne fail\n')
        self.assertEqual(run(guest, entry_label='guest_applied', call=True, story_stage=3,
                             checks=done), 40)
        for bad in (' mov dword ptr [W+28],0x2000051\n', ' mov dword ptr [W+12],0x2000051\n',
                    ' mov dword ptr [W+40],1\n', ' mov dword ptr [W+24],1\n',
                    ' mov dword ptr [J],3\n', ' mov dword ptr [J+4],1\n'):
            with self.subTest(bad=bad):
                self.assertEqual(run(guest+bad, entry_label='guest_applied', call=True,
                                     checks=' cmp dword ptr [J+140],0\n jne fail\n'), 40)

    def test_host_arming_qualifies_the_retained_receipt_for_the_original_host_confirmation(self):
        setup = (' mov dword ptr [J],1\n mov dword ptr [J+4],1\n'
                 f' mov dword ptr [J+8],{CLIENT:#x}\n mov dword ptr [J+12],0x2000050\n'
                 f' mov dword ptr [W+12],{CLIENT:#x}\n mov dword ptr [W+28],0x2000050\n'
                 ' mov dword ptr [W+40],0\n mov dword ptr [W+24],1\n mov dword ptr [W+4],0x71\n')
        self.assertEqual(run(setup, checks=' cmp dword ptr [J],2\n jne fail\n cmp dword ptr [J+140],0x71\n jne fail\n'
                             + terminal((0, 4))), 10)
        # A Guest receipt shape never qualifies for the Host and arming still proceeds.
        self.assertEqual(run(setup+' mov dword ptr [J+4],2\n',
                             checks=' cmp dword ptr [J],1\n jne fail\n'), 10)

    def test_guest_retires_its_receipt_only_after_the_map_modal_returned(self):
        guest = ' mov dword ptr [A+4],38\n mov dword ptr [S+28],1\n mov dword ptr [B],3\n'
        self.assertEqual(run(guest+' mov dword ptr [A],3\n', entry_label='cold_resume',
                             checks=terminal((0, 6))+' cmp dword ptr [S+28],0\n jne fail\n'), 15)
        self.assertEqual(run(guest+' mov dword ptr [A],3\n'+f' mov dword ptr [{d.SOURCE:#x}],{d.COLD_SOURCE}\n',
                             entry_label='cold_resume',
                             checks=f' cmp dword ptr [{d.SOURCE:#x}],{d.ENCOUNTER_SOURCE}\n jne fail\n'), 15)
        joined = (f' mov dword ptr [J],4\n mov dword ptr [J+4],2\n mov dword ptr [J+8],{CLIENT:#x}\n')
        self.assertEqual(run(guest+' mov dword ptr [A],3\n'+joined, entry_label='cold_resume',
                             checks=' cmp dword ptr [J+156],1\n jne fail\n'), 15)
        for bad in (' mov dword ptr [J],3\n', ' mov dword ptr [J+8],0x2000099\n'):
            self.assertEqual(run(guest+' mov dword ptr [A],3\n'+joined+bad, entry_label='cold_resume',
                                 checks=' cmp dword ptr [J+156],0\n jne fail\n'), 15)
        for setup in (guest, guest+' mov dword ptr [A],3\n mov dword ptr [S+28],0\n',
                      guest+' mov dword ptr [A],3\n mov dword ptr [B],4\n'):
            with self.subTest(setup=setup):
                self.assertEqual(run(setup, entry_label='cold_resume'), 15)
        self.assertEqual(run(guest+' mov dword ptr [A],3\n mov dword ptr [S+28],0\n',
                             entry_label='cold_resume', checks=terminal((0, 3))), 15)

    def test_guest_pins_the_locally_prepared_story_step_until_successor_binding(self):
        returned = (' mov dword ptr [A+4],38\n mov dword ptr [A],3\n mov dword ptr [S+28],1\n'
                    ' mov dword ptr [B],3\n')
        for stage in (2, 3):
            self.assertEqual(run(returned+f' mov dword ptr [S+40],{stage}\n',
                                 entry_label='cold_resume',
                                 checks=terminal((0, 6))+
                                 f' cmp dword ptr [J+508],{stage}\n jne fail\n'
                                 ' cmp dword ptr [S+40],0\n jne fail\n'), 15)

    def test_host_inputs_are_released_only_with_a_current_receipt(self):
        for name, at in ORDINARY.items():
            with self.subTest(name=name):
                self.assertEqual(run('', entry_label=name+'_gate'), EXITS[at])
                self.assertEqual(run('', entry_label=name+'_gate', confirmed=0), EXITS[HELD[name]])
                self.assertEqual(run(' mov dword ptr [A+4],38\n', entry_label=name+'_gate'),
                                 EXITS[HELD[name]])
                self.assertEqual(run(' mov dword ptr [E],3\n', entry_label=name+'_gate'),
                                 EXITS[HELD[name]])
                self.assertEqual(run(f' mov dword ptr [{R176}],1\n', entry_label=name+'_gate'),
                                 EXITS[HELD[name]])

    def test_cold_scope_phase_allows_retained_and_qualified_map(self):
        for state in (0, 1, 2, 3, 4, 6):
            with self.subTest(state=state):
                self.assertEqual(run(f' mov dword ptr [J],{state}\n',
                                     entry_label='cold_reconnect_phase'),
                                 EXITS[SCOPE_CURRENT if state in (1, 2) else SCOPE_BAD])

    def test_exact_image_patch_changes_only_the_reviewed_sites(self):
        parent = Path(__file__).resolve().parents[1]/(
            'poc/alpha03-goal09/work/alpha3-cold-map-confirm-sonnet1/BOS-confirmation.exe')
        if not parent.exists():
            self.skipTest('retained Guest-confirmation image required')
        raw = parent.read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), d.PARENT_SHA)
        out = d.overlay(raw)
        self.assertEqual(len(out), len(raw) + d.confirm.scope.retention.entry.cold.PAGE)
        changed = [i for i in range(len(raw)) if raw[i] != out[i]]
        # PE header size fields and only the expected instruction windows.
        header = [i for i in changed if i < 0x1000]
        body = [i for i in changed if i >= 0x1000]
        self.assertLessEqual(len(header), 16)
        cold = d.confirm.scope.retention.entry.cold
        windows = [(cold.lifecycle.offset(raw, site, 6), 6) for site in
                   [s for _, s, _, _, _ in entry.INPUTS] + [d.SELECT_JNE, d.COUNT_JNE, d.RESUME_JNE, d.APPLY_SITE]]
        _, scope = d.confirm.scope.code(d.confirm.COLD_LIVE & -cold.PAGE)
        phase = scope['live_reconnect_phase']
        width = scope['live_reconnect_current']-phase
        windows.append((cold.lifecycle.offset(raw, phase, width), width))
        for i in body:
            self.assertTrue(any(w <= i < w+width for w, width in windows), hex(i))
        with self.assertRaises(ValueError):
            d.overlay(out)


if __name__ == '__main__':
    unittest.main()
