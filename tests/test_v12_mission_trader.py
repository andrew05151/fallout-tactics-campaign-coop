"""V1.2 ``campaign_mission_trader``: a trader whose click line stays trades after his talk; no gambling in co-op (whole image, qemu)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_mission_trader as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_mission_trader')
SERIAL, INDEX = 0x14, 0x24b
HANDLE = INDEX << 16 | SERIAL
DATA = ('entry_esp: .long 0\nworld: .space 0x800\nslots: .space 0x2000\nunit: .space 0x1100\nvtable: .space 0x900\ntrader: .long 1\ngambler: .long 1\n'
        '.balign 4\n' + ''.join(f'line_{n}: .short {",".join(str(ord(c)) for c in name)},0\n.balign 4\n'
                                for n, name in enumerate(('Juan_A00', 'Juan_A01'))))
CODE = '''jmp over
barters: mov eax,[trader]
 xor ecx,ecx
 xor edx,edx
 ret
gambles: mov eax,[gambler]
 ret
over:
'''


def setup(line=0, coop=1, context=3, mp=1, trader=1, has_line=1, serial=SERIAL, count=5, extra=''):
    return (f' {CODE} mov dword ptr [{layer.COOP:#x}],{coop}\n mov dword ptr [{layer.CONTEXT:#x}],{context}\n'
            f' mov dword ptr [{layer.WORLD:#x}],offset world\n mov byte ptr [world+{layer.MULTIPLAYER:#x}],{mp}\n'
            f' mov dword ptr [world+0x743],offset slots\n mov dword ptr [slots+{INDEX * 8}],offset unit\n mov word ptr [slots+{INDEX * 8 + 6}],{serial}\n'
            f' mov dword ptr [unit],offset vtable\n mov dword ptr [vtable+0x3f8],offset barters\n mov dword ptr [vtable+0x400],offset gambles\n'
            f' mov dword ptr [trader],{trader}\n mov dword ptr [unit+{layer.CLICK_LINE}],offset line_{line}\n mov dword ptr [{layer.ARMED:#x}],{count}\n{extra}'
            f' sub esp,0x100\n mov [entry_esp],esp\n mov byte ptr [esp+0x84],{has_line}\n mov dword ptr [esp+0x26],{0x77770000 | INDEX}\n'
            f' mov ebx,0\n mov ebp,0x1234\n mov esi,{SERIAL}\n mov edi,{INDEX}\n')


def enter(site):
    return f' push {site:#x}\n ret\n'


STATE = (' mov eax,[regs+20]', ' mov eax,[regs+24]', ' mov eax,[regs+28]', ' mov eax,[entry_esp]', ' mov eax,[regs+12]') \
    + tuple(f' mov eax,[{layer.W + 4 * n:#x}]' for n in range(layer.STATE_BYTES // 4))
EXITS = dict(speech=layer.SPEECH, silent=layer.NO_SPEECH, barter=layer.BARTER, done=layer.DONE)


def heard(line_hash, handle=HANDLE, entry=0):
    return f' mov dword ptr [{layer.TABLE + 8 * entry:#x}],{handle}\n mov dword ptr [{layer.TABLE + 8 * entry + 4:#x}],{line_hash}\n'


def fnv(text):
    value = 0x811c9dc5
    for char in text:
        value = (value ^ ord(char)) * 0x1000193 & 0xffffffff
    return value


def talk(image=AFTER, **kw):
    (row,) = imgemu.run(image, [setup(**kw) + enter(layer.TALK)], EXITS, STATE, data=DATA)
    return row['exit'], row['values'][5:], row


def spoken(state, count):
    writes = ''.join(f' mov dword ptr [{layer.W + 4 * n:#x}],{v}\n' for n, v in state.items())
    (row,) = imgemu.run(AFTER, [setup(count=count, extra=writes) + enter(layer.SPOKEN)], EXITS, STATE, data=DATA)
    assert row['exit'] == 'done'
    return row['values'][5:]


class Talk(unittest.TestCase):
    def test_a_line_not_heard_yet_is_spoken_and_noted(self):
        for line, name in enumerate(('Juan_A00', 'Juan_A01')):
            way, state, _ = talk(line=line)
            self.assertEqual((way, state[:3]), ('speech', [HANDLE, fnv(name), 5]))

    def test_the_line_heard_before_opens_the_trade(self):
        way, state, _ = talk(line=1, extra=heard(fnv('Juan_A01'), entry=6))
        self.assertEqual((way, state[0], state[4]), ('barter', 0, 1))

    def test_a_new_line_of_the_same_unit_is_heard_first(self):
        self.assertEqual(talk(line=1, extra=heard(fnv('Juan_A00')))[0], 'speech')

    def test_the_same_line_of_another_unit_does_not_count(self):
        self.assertEqual(talk(line=1, extra=heard(fnv('Juan_A01'), handle=HANDLE + 1))[0], 'speech')

    def test_everybody_else_speaks_as_before(self):
        known = heard(fnv('Juan_A01'))
        for case in (dict(coop=0), dict(coop=2), dict(context=0), dict(context=1), dict(context=4), dict(mp=0), dict(trader=0), dict(serial=SERIAL + 1)):
            way, state, _ = talk(line=1, extra=known, **case)
            self.assertEqual((way, state[0], state[4]), ('speech', 0, 0), case)

    def test_a_unit_without_a_line_as_before(self):
        for image in (BEFORE, AFTER):
            self.assertEqual(talk(image=image, has_line=0)[0], 'silent')
            self.assertEqual(talk(image=image)[0], 'speech')

    def test_registers_and_stack(self):
        for case, ebp in ((dict(line=1), 0x1234), (dict(line=1, extra=heard(fnv('Juan_A01'))), 0x77770000 | INDEX)):
            row = talk(**case)[2]
            registers = dict(zip(imgemu.REGS, [None] * 8))
            self.assertIn('ebp', registers)
            order = {name: 4 * n for n, name in enumerate(imgemu.REGS)}
            record = tuple(f' mov eax,[regs+{order[r]}]' for r in ('ebx', 'ebp', 'esi', 'edi', 'esp')) + (' mov eax,[entry_esp]',)
            (row,) = imgemu.run(AFTER, [setup(**case) + enter(layer.TALK)], EXITS, record, data=DATA)
            values = row['values']
            self.assertEqual(values[:4], [0, ebp, SERIAL, INDEX])
            self.assertEqual(values[4], values[5])


class Heard(unittest.TestCase):
    def test_only_an_admitted_conversation_counts(self):
        state = spoken({0: HANDLE, 1: 77, 2: 5}, count=6)
        self.assertEqual((state[0], state[3], state[6], state[7:9]), (0, 1, 1, [HANDLE, 77]))
        state = spoken({0: HANDLE, 1: 77, 2: 5}, count=5)
        self.assertEqual((state[0], state[6], state[7:]), (0, 0, [0] * 14))

    def test_nothing_pending(self):
        self.assertEqual(spoken({2: 5}, count=6), [0, 0, 5] + [0] * 18)

    def test_a_unit_keeps_its_entry_and_a_full_table_starts_again(self):
        table = {7 + 2 * n: 100 + n for n in range(layer.ENTRIES)}
        state = spoken({0: 103, 1: 9, 3: 6, **table}, count=1)
        self.assertEqual((state[3], state[7 + 6:7 + 8]), (6, [103, 9]))
        state = spoken({0: HANDLE, 1: 9, 3: 6, **table}, count=1)
        self.assertEqual((state[3], state[7 + 12:]), (0, [HANDLE, 9]))


class Gamble(unittest.TestCase):
    def ask(self, image, coop, gambler):
        case = setup(coop=coop) + f' mov dword ptr [gambler],{gambler}\n mov ecx,offset unit\n mov eax,offset vtable\n' + enter(layer.GAMBLE)
        order = {name: 4 * n for n, name in enumerate(imgemu.REGS)}
        (row,) = imgemu.run(image, [case], {'nothing': 0x547aa4, 'gambles': 0x547a60},
                            (f' mov eax,[regs+{order["esp"]}]', ' mov eax,[entry_esp]', f' mov eax,[{layer.REFUSED:#x}]'), data=DATA)
        self.assertEqual(row['values'][0], row['values'][1])
        return row['exit'], row['values'][2]

    def test_co_op_never_gambles(self):
        self.assertEqual(self.ask(BEFORE, 1, 1)[0], 'gambles')
        self.assertEqual(self.ask(AFTER, 1, 1), ('nothing', 1))
        self.assertEqual(self.ask(AFTER, 1, 0), ('nothing', 0))

    def test_outside_co_op_as_before(self):
        self.assertEqual(self.ask(AFTER, 0, 1), ('gambles', 0))
        self.assertEqual(self.ask(AFTER, 0, 0), ('nothing', 0))


class Structure(unittest.TestCase):
    def test_the_conversation_count_is_the_one_the_product_writes(self):
        self.assertEqual(AFTER.count(b'\xff\x05' + layer.ARMED.to_bytes(4, 'little')), 1)
        self.assertEqual(AFTER.count(b'\xff\x05' + layer.conversations.ARMED.to_bytes(4, 'little')), 0)

    def test_changes_its_sites_and_appends_one_page(self):
        allowed = {i for site, length in layer.HOOK_SPANS for i in range(offset(BEFORE, site, length), offset(BEFORE, site, length) + length)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= allowed)
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)

    def test_the_three_clears_run_in_front_of_the_earlier_ones(self):
        dirty = ''.join(f' mov dword ptr [{layer.W + 4 * n:#x}],9\n' for n in range(layer.STATE_BYTES // 4))
        for site in layer.CALLS:
            prior = hotfix.jump_target(BEFORE, site)
            (row,) = imgemu.run(AFTER, [setup(extra=dirty) + enter(hotfix.jump_target(AFTER, site))], {'prior': prior}, STATE, data=DATA)
            self.assertEqual((row['exit'], row['values'][5:]), ('prior', [0] * (layer.STATE_BYTES // 4)))


if __name__ == '__main__':
    unittest.main()
