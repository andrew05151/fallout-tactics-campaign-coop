"""The merchant interaction is owned by its initiator: native screen closes/replacements go through the shared Done.

Real emitted x86 under qemu-i386, every scenario run as BASELINE (the accepted image: ``0x471ad0`` goes straight to the Recruits
mode router = the native close) and with the LAYER.  Outcomes: NATIVE (previous target), DONE (hooked barter Done, ecx = barter
window, setMode stack shape), SPEECH (hooked speech Done, ecx = speech window), SWALLOWED (returned without closing; the counter
byte records which counter moved: observer_done or trade.rejected).  A missing toolchain fails the test (never skipped).
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import campaign_barter_native_close as close

CODE = 0x1632000
WORLD, GAME, OTHER = 0x2001000, 0x2000000, 0x2005000
BARTER_WINDOW, SPEECH_WINDOW = 0x2003000, 0x2004000
ESC, RETURN, TOGGLE, SWITCH = 0x47320b, 0x47325d, 0x471ab5, 0x471abe
NATIVE, DONE, SPEECH, SWALLOWED, BAD = 2, 1, 5, 4, 3
OBSERVER_COUNT, REJECTED_COUNT = 0x10, 0x20
S, M, T = close.STORY, close.MERCHANT, close.TRADE
PREVIOUS = 0x15f4068
FIELDS = ('ret', 'arg', 'mode', 'merchant', 'world', 'game', 'mp', 's88', 's176', 's196', 'npc', 'grant', 'request', 'initiator',
          't0', 't4', 't28', 't8', 't12', 'bwin', 'swin', 'gm136')
GOOD = dict(ret=ESC, arg=0, mode=6, merchant=2, world=1, game=1, mp=1, s88=1, s176=19, s196=19, npc=close.OCTAVIUS, grant=0,
            request=0, initiator=1, t0=0, t4=0, t28=0, t8=3, t12=3, bwin=BARTER_WINDOW, swin=SPEECH_WINDOW, gm136=SPEECH_WINDOW)


def case(**change):
    v = dict(GOOD, **change)
    if 'arg' not in change and v['ret'] == SWITCH:
        v['arg'] = 7
    return tuple(v[f] for f in FIELDS)


def barter(**change):
    return case(mode=6, **change)


def dialogue(**change):
    return case(mode=12, merchant=0, **change)


ROW = 4 * len(FIELDS)


def harness(scenarios, entry, layer):
    rows = ''.join(' .long ' + ','.join(str(v) for v in row) + '\n' for row in scenarios)
    jump = f'jmp {entry:#x}' if layer else f'jmp {PREVIOUS:#x}'
    index = {name: 4 * i for i, name in enumerate(FIELDS)}
    def load(field, target):
        return f' mov eax,[esi+{index[field]}]\n mov [{target:#x}],eax\n'
    setup = (load('merchant', M) + load('s88', S + 88) + load('s176', S + 176) + load('s196', S + 196) + load('npc', S + 16)
             + load('grant', S + 188) + load('request', S + 180) + load('initiator', S + 172) + load('t0', T)
             + load('t4', T + 4) + load('t28', T + 28) + load('t8', T + 8) + load('t12', T + 12)
             + load('bwin', close.BARTER_WINDOW) + load('swin', S + 36) + load('mode', GAME + 0x156)
             + load('gm136', GAME + 0x136) + load('mp', WORLD + 0x7c9))
    return f'''.intel_syntax noprefix
.global _start
.section .text,"ax"
_start:
 mov dword ptr [idx],0
next:
 mov ecx,[idx]
 cmp ecx,[count]
 jae done
 imul edx,ecx,{ROW}
 lea esi,[rows+edx]
 mov dword ptr [0x8bc564],{WORLD:#x}
 mov dword ptr [0x8bc384],{GAME:#x}
 mov dword ptr [{S + 4:#x}],{WORLD:#x}
 cmp dword ptr [esi+{index['world']}],0
 jne world_ok
 mov dword ptr [{S + 4:#x}],{OTHER:#x}
world_ok:
 mov dword ptr [{S + 8:#x}],{GAME:#x}
 cmp dword ptr [esi+{index['game']}],0
 jne game_ok
 mov dword ptr [{S + 8:#x}],{OTHER:#x}
game_ok:
{setup} mov eax,[{S + 100:#x}]
 mov [obs_before],eax
 mov eax,[{T + 44:#x}]
 mov [rej_before],eax
 push dword ptr [esi+{index['arg']}]
 push dword ptr [esi+{index['ret']}]
 mov [saved_esp],esp
 mov [expect],esi
 mov ecx,0x7777
 {jump}
record:                                   # EDX = outcome; both pushed words are on the stack unless the call returned
 mov esp,[saved_esp]
 add esp,8
counted:
 mov eax,[{S + 100:#x}]
 cmp eax,[obs_before]
 je no_obs
 or edx,{OBSERVER_COUNT}
no_obs:
 mov eax,[{T + 44:#x}]
 cmp eax,[rej_before]
 je no_rej
 or edx,{REJECTED_COUNT}
no_rej:
 mov ecx,[idx]
 mov [logbuf+ecx],dl
 inc ecx
 mov [idx],ecx
 jmp next
swallowed_record:                         # ret 4 popped the return address and the argument
 mov edx,{SWALLOWED}
 mov esp,[saved_esp]
 add esp,8
 jmp counted
done:
 mov eax,4
 mov ebx,1
 mov ecx,offset logbuf
 mov edx,[count]
 int 0x80
 mov eax,1
 xor ebx,ebx
 int 0x80
.section .done,"ax"                       # hooked barter Done
 mov esi,[expect]
 mov edx,{DONE}
 cmp ecx,[esi+{index['bwin']}]
 jne bad
 jmp check
.section .speech,"ax"                     # hooked speech Done
 mov esi,[expect]
 mov edx,{SPEECH}
 cmp ecx,[esi+{index['swin']}]
 jne bad
check:
 mov eax,[esp]
 cmp eax,[esi+{index['ret']}]
 jne bad
 mov eax,[esp+4]
 cmp eax,[esi+{index['arg']}]
 jne bad
 jmp record
bad:
 mov edx,{BAD}
 jmp record
.section .orig,"ax"                       # previous target: the native close
 mov esi,[expect]
 mov edx,{NATIVE}
 mov eax,[esp]
 cmp eax,[esi+{index['ret']}]
 je record
 mov edx,{BAD}
 jmp record
.section .r1,"ax"
 jmp swallowed_record
.section .r2,"ax"
 jmp swallowed_record
.section .r3,"ax"
 jmp swallowed_record
.section .r4,"ax"
 jmp swallowed_record
.section .data,"aw"
count: .long {len(scenarios)}
idx: .long 0
saved_esp: .long 0
expect: .long 0
obs_before: .long 0
rej_before: .long 0
rows:
{rows}logbuf: .zero 128
'''


LINK = f'''SECTIONS {{
 . = 0x1000000; .text : {{ *(.text) }}
 . = 0x1100000; .data : {{ *(.data) }}
 . = {close.DONE:#x}; .done : {{ *(.done) }}
 . = {close.SPEECH_DONE:#x}; .speech : {{ *(.speech) }}
 . = {PREVIOUS:#x}; .orig : {{ *(.orig) }}
 . = {ESC:#x}; .r1 : {{ *(.r1) }}
 . = {RETURN:#x}; .r2 : {{ *(.r2) }}
 . = {TOGGLE:#x}; .r3 : {{ *(.r3) }}
 . = {SWITCH:#x}; .r4 : {{ *(.r4) }}
 . = {S:#x}; .story : {{ *(.story) }}
 . = 0x8bc000; .ptrs : {{ *(.ptrs) }}
 . = {GAME:#x}; .objs : {{ *(.objs) }}
 . = {CODE:#x}; .code : {{ *(.code) }}
}}
'''


def run(scenarios, layer=True):
    for tool in ('as', 'ld', 'qemu-i386'):
        if shutil.which(tool) is None:
            raise AssertionError(f'{tool} is required to run the emitted code (not skipped)')
    machine, entry = close.build(CODE, PREVIOUS)
    with tempfile.TemporaryDirectory(prefix='native-close-') as directory:
        folder = Path(directory)
        (folder / 'page.bin').write_bytes(machine)
        source = harness(scenarios, entry, layer) + '.section .code,"ax"\n .incbin "page.bin"\n'
        source += '.section .story,"aw"\n .zero 0x1000\n.section .ptrs,"aw"\n .zero 0x1000\n.section .objs,"aw"\n .zero 0x6000\n'
        (folder / 'h.s').write_text(source)
        (folder / 'link.ld').write_text(LINK)
        subprocess.run(['as', '--32', '-o', 'h.o', 'h.s'], cwd=folder, check=True, capture_output=True)
        subprocess.run(['ld', '-m', 'elf_i386', '-T', 'link.ld', '-e', '_start', '-o', 'h.elf', 'h.o'],
                       cwd=folder, check=True, capture_output=True)
        done = subprocess.run(['qemu-i386', './h.elf'], cwd=folder, capture_output=True, timeout=60)
    if done.returncode != 0 or len(done.stdout) != len(scenarios):
        raise AssertionError(f'harness failed ({done.returncode}): {done.stderr!r} {done.stdout!r}')
    return list(done.stdout)


ROUTES = (ESC, RETURN, TOGGLE, SWITCH)
OBS, REJ = SWALLOWED | OBSERVER_COUNT, SWALLOWED | REJECTED_COUNT


class InitiatorOwnsTheInteraction(unittest.TestCase):
    def test_old_defect_every_route_closes_or_replaces_the_screen_natively(self):
        rows = [barter(ret=r) for r in ROUTES] + [dialogue(ret=r) for r in ROUTES] + [barter(ret=ESC, initiator=0), dialogue(ret=ESC, initiator=0)]
        self.assertEqual(run(rows, layer=False), [NATIVE] * 10)

    def test_barter_initiator_settled_exits_through_the_shared_done(self):
        self.assertEqual(run([barter(ret=ESC), barter(ret=RETURN), barter(ret=TOGGLE)]), [DONE, DONE, DONE])

    def test_barter_screen_switch_is_swallowed_for_the_initiator_too(self):
        self.assertEqual(run([barter(ret=SWITCH)]), [REJ])

    def test_delayed_ack_never_turns_escape_into_a_native_teardown(self):
        rows = [barter(ret=r, **state) for r in (ESC, RETURN, TOGGLE)
                for state in (dict(t4=1), dict(t0=1), dict(t8=4, t12=3))]
        self.assertEqual(run(rows), [REJ] * 9)

    def test_a_transaction_error_keeps_the_native_close_as_the_recovery(self):
        self.assertEqual(run([barter(ret=ESC, t28=2), barter(ret=RETURN, t28=2, t4=1)]), [NATIVE, NATIVE])

    def test_a_close_already_requested_is_never_raced(self):
        self.assertEqual(run([barter(ret=ESC, request=1), dialogue(ret=ESC, request=1)]), [REJ, REJ])
        self.assertEqual(run([barter(ret=ESC, grant=1), dialogue(ret=ESC, grant=1)]), [NATIVE, NATIVE])

    def test_the_observer_never_closes_or_replaces_in_barter(self):
        rows = [barter(ret=r, initiator=0, **state) for r in ROUTES
                for state in ({}, dict(t4=1), dict(t0=1), dict(t8=4), dict(t28=2), dict(request=1))]
        self.assertEqual(run(rows), [OBS] * 24)

    def test_dialogue_initiator_exits_through_the_speech_done(self):
        self.assertEqual(run([dialogue(ret=ESC), dialogue(ret=RETURN), dialogue(ret=TOGGLE)]), [SPEECH] * 3)
        self.assertEqual(run([dialogue(ret=SWITCH)]), [REJ])

    def test_the_observer_never_closes_or_replaces_in_the_pre_barter_dialogue(self):
        self.assertEqual(run([dialogue(ret=r, initiator=0) for r in ROUTES]), [OBS] * 4)

    def test_sol_second_review_peer_phase_is_not_consulted_for_the_open_window(self):
        # local phase 19 with the peer still at 0 / 1 (its ready echo has not arrived) and a wild peer value
        for peer in (0, 1, 18, 21):
            self.assertEqual(run([dialogue(ret=r, initiator=0, s196=peer) for r in ROUTES]), [OBS] * 4, peer)
            self.assertEqual(run([dialogue(ret=r, s196=peer) for r in (ESC, RETURN, TOGGLE)]), [SPEECH] * 3, peer)
            self.assertEqual(run([dialogue(ret=SWITCH, s196=peer)]), [REJ], peer)

    def test_sol_second_review_old_guard_sent_all_of_these_to_native_setmode(self):
        rows = [dialogue(ret=r, initiator=0, s196=0) for r in ROUTES] + [dialogue(ret=r, s176=20, s196=21) for r in ROUTES]
        self.assertEqual(run(rows, layer=False), [NATIVE] * 8)

    def test_a_close_in_progress_swallows_repeat_presses_for_both_roles(self):
        # local phases 20..27: the shared handshake owns the close; no route may reach native setMode
        for phase in (20, 21, 22, 23, 24, 25, 26, 27):
            for peer in (0, 19, 20, 21, 22):
                self.assertEqual(run([dialogue(ret=r, s176=phase, s196=peer) for r in ROUTES]), [REJ] * 4, (phase, peer))
                self.assertEqual(run([dialogue(ret=r, initiator=0, s176=phase, s196=peer) for r in ROUTES]), [OBS] * 4, (phase, peer))

    def test_the_first_initiator_close_with_a_request_pending_is_not_repeated(self):
        self.assertEqual(run([dialogue(ret=r, request=1, s196=0) for r in (ESC, RETURN, TOGGLE)]), [REJ] * 3)

    def test_no_broad_suppression_outside_the_bound_interaction(self):
        rows = [barter(ret=ESC, arg=1), barter(ret=SWITCH, arg=0), barter(ret=0x455891), barter(ret=ESC, merchant=0),
                barter(ret=ESC, merchant=3), barter(ret=ESC, world=0), barter(ret=ESC, game=0), barter(ret=ESC, mp=0),
                barter(ret=ESC, bwin=0), case(ret=ESC, mode=8), case(ret=ESC, mode=0), case(ret=SWITCH, mode=8),
                dialogue(ret=ESC, s88=0), dialogue(ret=ESC, s176=1), dialogue(ret=ESC, s176=0), dialogue(ret=ESC, s176=28), dialogue(ret=ESC, npc=5308426),
                dialogue(ret=ESC, swin=0), dialogue(ret=ESC, gm136=0x2004100), dialogue(ret=ESC, world=0),
                dialogue(ret=ESC, initiator=0, npc=5308426), dialogue(ret=ESC, initiator=0, s88=0)]
        self.assertEqual(run(rows), [NATIVE] * 22)

    def test_page_is_bounded(self):
        machine, entry = close.build(CODE, PREVIOUS)
        self.assertEqual((len(machine), entry), (4096, CODE))


if __name__ == '__main__':
    unittest.main()
