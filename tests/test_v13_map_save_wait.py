"""V1.3: the Host's World Map is shown when its return save is written (``tools/campaign_map_save_wait.py``)."""
import struct
import unittest

from tests import layer_base
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_map_autosave as autosave
from tools import campaign_map_save_wait as layer
from tools import campaign_map_transition as maps

BEFORE, AFTER = layer_base.release_v1_images('campaign_map_save_wait')
imgemu = layer_base.imgemu
FRAME_PRIOR, INPUT_PRIOR, EDGE_PRIOR, QUALIFY = layer.verify(BEFORE)
A, C = maps.DATA, autosave.STATE
ANSWER, ASKED = layer.S + 0x30, layer.S + 0x34          # the stand-in for the autosave's qualify: its answer, the ECX it got
TICK_IMPORT = 0x7fc14c
START = 1000000
MAP_WIDGET = 0x1234
EXITS = {'pass': FRAME_PRIOR, 'skip': layer.FRAME_SKIP, 'full': layer.FRAME_FULL}
# qualify: mov [ASKED],ecx ; mov eax,[ANSWER] ; ret
STUB = [(QUALIFY, b'\x89\x0d' + struct.pack('<I', ASKED) + b'\xa1' + struct.pack('<I', ANSWER) + b'\xc3')]
DATA = 'now: .long 0\nroot: .zero 0x200\nwm: .zero 0x200\n'
HELPERS = 'tick:\n mov eax,[now]\n ret\n'
RECORD = [f' mov eax,[{word:#x}]' for word in (layer.HELD, layer.HOLDS, layer.DROPS, layer.LIMITS, ASKED)]


def put(where, value):
    return f' mov dword ptr [{where:#x}],{value}\n'


def world(at, *, save=1, qualified=1, top=True, running=2, role=1, coop=1, curtain=0, phase=2):
    text = f' mov dword ptr [{TICK_IMPORT:#x}],offset tick\n mov dword ptr [now],{START + at}\n'
    text += put(0x948000, coop) + put(A, running) + put(A + 4, role) + put(A + 12, 'offset root') + put(A + 16, MAP_WIDGET)
    text += f' mov dword ptr [root+{layer.MAP_WM:#x}],offset wm\n mov dword ptr [wm+{layer.WM_TOP:#x}],{"offset root" if top else 0}\n'
    return text + put(C, save) + put(ANSWER, qualified) + put(layer.CURTAIN_STATE, curtain) + put(layer.curtain.J, phase)


def frame(at, **state):
    return world(at, **state) + f' jmp {layer.FRAME_HOOK:#x}\n'


def frames(*cases, image=AFTER):
    rows = imgemu.run(image, list(cases), EXITS, RECORD, data=DATA, helpers=HELPERS, patches=STUB)
    return [(row['exit'], row['values']) for row in rows]


def exits(*cases):
    return [row[0] for row in frames(*cases)]


class Hold(unittest.TestCase):
    def test_held_from_the_first_frame_until_the_save_is_written_and_drained(self):
        rows = frames(frame(0), frame(100), frame(200, save=2, qualified=0), frame(300, save=3),
                      frame(399, save=3), frame(400, save=3), frame(500, save=3))
        self.assertEqual([r[0] for r in rows], ['skip', 'skip', 'skip', 'skip', 'skip', 'full', 'pass'])
        self.assertEqual(rows[0][1][:2], [1, 1])
        self.assertEqual(rows[0][1][4], MAP_WIDGET)             # the autosave is asked about the map child, as its own hooks do
        self.assertEqual(rows[5][1][:3], [0, 1, 1])

    def test_a_failed_save_ends_it(self):
        self.assertEqual(exits(frame(0), frame(12000, save=4), frame(12100, save=4)), ['skip', 'skip', 'full'])

    def test_every_other_exit(self):
        for name, state in (('a window on top of the map', dict(top=False)), ('the map no longer runs', dict(running=3)),
                            ('not the autosave\'s map', dict(qualified=0)), ('no longer co-op', dict(coop=0)),
                            ('a transition begins', dict(phase=3)), ('a transition under way', dict(phase=10))):
            with self.subTest(name):
                self.assertEqual(exits(frame(0), frame(50, **state), frame(150, **state)), ['skip', 'skip', 'full'])

    def test_a_condition_that_returns_starts_the_drain_again(self):
        self.assertEqual(exits(frame(0), frame(50, top=False), frame(120), frame(200, save=3), frame(299, save=3), frame(300, save=3)),
                         ['skip', 'skip', 'skip', 'skip', 'skip', 'full'])

    def test_it_ends_after_the_limit_and_stays_ended_for_that_save(self):
        rows = frames(frame(0), frame(14999), frame(15000), frame(15100), frame(15200, save=3), frame(20000))
        self.assertEqual([r[0] for r in rows], ['skip', 'skip', 'full', 'pass', 'pass', 'skip'])
        self.assertEqual(rows[2][1][:4], [0, 1, 1, 1])

    def test_never_for_a_guest_another_mode_a_map_without_a_save_or_under_the_curtain(self):
        for name, state in (('Guest', dict(role=38)), ('Solo Play', dict(coop=0)), ('no map', dict(running=0)),
                            ('not the autosave\'s map', dict(qualified=0)), ('saved already', dict(save=3)), ('failed', dict(save=4)),
                            ('no save', dict(save=0)), ('a write this layer did not wait for', dict(save=2)),
                            ('another window on top', dict(top=False)), ('the curtain is up', dict(curtain=1))):
            with self.subTest(name):
                self.assertEqual(exits(frame(0, **state)), ['pass'])

    def test_the_curtain_takes_a_held_screen_over(self):
        rows = frames(frame(0), frame(50, curtain=1), frame(100, save=3))
        self.assertEqual([r[0] for r in rows], ['skip', 'pass', 'pass'])
        self.assertEqual(rows[1][1][0], 0)


class Input(unittest.TestCase):
    def gate(self, held, message, age=10):
        setup = f' mov dword ptr [{TICK_IMPORT:#x}],offset tick\n mov dword ptr [now],{START + age}\n'
        return setup + put(layer.HELD, held) + put(layer.SINCE, START) + f' mov ebp,{message:#x}\n jmp {layer.INPUT_HOOK:#x}\n'

    def run_gate(self, *cases):
        rows = imgemu.run(AFTER, list(cases), {'prior': INPUT_PRIOR, 'default': layer.INPUT_DEFAULT},
                          [f' mov eax,[{layer.SWALLOWED:#x}]', ' mov eax,[regs+20]'], data=DATA, helpers=HELPERS)
        return [(row['exit'], row['values']) for row in rows]

    def test_keys_presses_wheel_and_movement_do_not_reach_the_hidden_map(self):
        rows = self.run_gate(*(self.gate(1, message) for message in layer.MESSAGES))
        self.assertEqual([r[0] for r in rows], ['default'] * len(layer.MESSAGES))
        self.assertEqual(rows[-1][1], [len(layer.MESSAGES), layer.MESSAGES[-1]])       # counted; EBP as it came

    def test_releases_system_keys_and_other_messages_pass(self):
        passing = (0x101, 0x104, 0x105, 0x202, 0x205, 0x208, 0x000f, 0x0010, 0x0112)
        self.assertEqual([r[0] for r in self.run_gate(*(self.gate(1, message) for message in passing))], ['prior'] * len(passing))

    def test_without_a_held_screen_or_after_the_limit_everything_passes(self):
        cases = [self.gate(0, message) for message in layer.MESSAGES] + [self.gate(1, 0x201, age=layer.LIMIT_MS)]
        self.assertEqual([r[0] for r in self.run_gate(*cases)], ['prior'] * len(cases))


class Edge(unittest.TestCase):
    """The World Map window's per-tick edge scroll test."""
    FLAGS = (0x184, 0x185, 0x186, 0x187)       # the four edge flags of the map child

    def run_edge(self, held):
        setup = put(layer.HELD, held) + f' mov dword ptr [window+{layer.MAP_VIEW:#x}],offset view\n'
        # the edge flags as the previous tick left them
        setup += ''.join(f' mov byte ptr [view+{flag:#x}],1\n' for flag in self.FLAGS)
        setup += ' mov dword ptr [view+0x189],1\n'          # their scroll timer is running, as it then is
        setup += f' mov esi,offset window\n jmp {layer.EDGE_HOOK:#x}\n'
        count = ' mov eax,dword ptr [view+0x184]'
        exits = {'answered no': layer.EDGE_HOOK + 5, 'prior': EDGE_PRIOR}
        rows = imgemu.run(AFTER, [setup], exits, [count], data='window: .zero 0x300\nview: .zero 512\n')
        return rows[0]['exit'], rows[0]['values'][0]

    def test_no_edge_scrolling_under_a_held_screen(self):
        self.assertEqual(self.run_edge(1), ('answered no', 0))

    def test_otherwise_the_accepted_test_answers(self):
        self.assertEqual(self.run_edge(0), ('prior', 0x01010101))


class Sites(unittest.TestCase):
    def test_only_the_three_hooks_change_and_a_second_application_is_refused(self):
        changed = {i for i, (a, b) in enumerate(zip(BEFORE, AFTER)) if a != b}
        sites = set()
        for address, length in layer.HOOK_SPANS:
            at = imgemu.file_offset(BEFORE, address)
            sites |= set(range(at, at + length))
        pe = struct.unpack_from('<I', BEFORE, 60)[0]
        headers = set(range(pe, struct.unpack_from('<I', BEFORE, pe + 24 + 60)[0]))
        self.assertEqual(changed - sites - headers, set())
        self.assertEqual(len(AFTER), len(BEFORE) + hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)


if __name__ == '__main__':
    unittest.main()
