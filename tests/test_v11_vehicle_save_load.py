"""V1.1 ``campaign_vehicle_save_load``: the vehicle's action is not applied while writing a co-op save or during the loader's slot pass,
and is applied for every vehicle right after the pass (whole image, qemu; the game's string and set-action routines are stand-ins).
"""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_vehicle_save_load as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_vehicle_save_load')
CONT, LOGGED, FREES, GROW, REP = 0xd2c3c0, 0xd2c3c4, 0xd2c3c8, 0xd2c3cc, 0xd2c3e0   # scratch of the stand-ins
LOG = 0xd2c400                                                            # 16 entries of (vehicle, action argument, string argument)
SET_PLACE, RETURN_TO_CASE = layer.SITE + 0x40, b'\xff\x25' + CONT.to_bytes(4, 'little')     # jmp [CONT]


def word(value):
    return value.to_bytes(4, 'little')


# set-action: log ECX and both arguments; if [GROW] is set, move the table to the second copy (one more slot) as a growth would; ret 8
SET_ACTION = bytes.fromhex('a1') + word(LOGGED) + bytes.fromhex('6bc00c') + bytes.fromhex('8988') + word(LOG) + bytes.fromhex(
    '8b542404' '8990') + word(LOG + 4) + bytes.fromhex('8b542408' '8b12' '8990') + word(LOG + 8) + b'\xff\x05' + word(LOGGED)
SET_ACTION += bytes.fromhex('a1') + word(GROW) + bytes.fromhex('85c0' '7411' '8b08' '898b43070000' '8b4804' '898b47070000') + bytes.fromhex('c20800')
# string constructor (ECX = the holder, ret 8): a fresh text whose reference count is 1
STRING = bytes.fromhex('c701') + word(REP) + b'\xc7\x05' + word(REP - 12) + word(1) + bytes.fromhex('c20800')
FREE = b'\xff\x05' + word(FREES) + b'\xc3'
# the vehicle table's set-action entry
VTABLE_ENTRY = (layer.VEHICLE_VTABLE + layer.SET_ACTION, word(SET_PLACE))


def run(case, record, data=''):
    patches = ((SET_PLACE, SET_ACTION), (layer.STRING, STRING), (layer.FREE, FREE), VTABLE_ENTRY, (layer.END_BACK, RETURN_TO_CASE),
               (layer.BACK, RETURN_TO_CASE), (layer.BEGIN + 5, RETURN_TO_CASE), (layer.TABLE_RESET, b'\xc3'))
    (row,) = imgemu.run(AFTER, [case], {}, record, data=data, patches=patches)
    return row


class Structure(unittest.TestCase):
    def test_changes_three_sites_and_appends_one_page(self):
        allowed = set()
        for address, length in layer.HOOK_SPANS:
            at = offset(BEFORE, address, length)
            allowed |= set(range(at, at + length))
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= allowed, sorted(changed - allowed)[:8])
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)


def apply(*, coop, mode, pass_frame=None):
    """The vehicle serializer's six bytes with its two arguments pushed.  ``pass_frame``: (word left in the loader's slot, depth)."""
    frame = ''
    if pass_frame:
        returns, above = pass_frame
        if above:            # a stale pointer above the current stack: not the loader's frame any more
            frame = f' mov eax,esp\n sub eax,0x400\n mov [{layer.LOADING:#x}],eax\n mov dword ptr [eax-16],{returns:#x}\n'
        else:
            frame = f' mov [{layer.LOADING:#x}],esp\n sub esp,12\n push {returns:#x}\n'
    case = (f' mov dword ptr [{layer.COOP:#x}],{coop}\n mov dword ptr [archive+0x3f],{mode}\n mov dword ptr [{LOGGED:#x}],0\n'
            f' mov dword ptr [{GROW:#x}],0\n mov dword ptr [{layer.LOADING:#x}],0\n' + frame +
            f' mov dword ptr [{CONT:#x}],offset {{back}}\n mov esi,offset archive\n mov ecx,offset vehicle\n mov edx,{layer.VEHICLE_VTABLE:#x}\n'
            f' push offset holder\n push 0x111\n mov eax,{layer.SITE:#x}\n jmp eax\n')
    row = run(case, (f' mov eax,[{LOGGED:#x}]',), data='archive: .zero 0x80\nvehicle: .zero 16\nholder: .long 0\n')
    return row['values'][0], row['stack']


class VehicleCall(unittest.TestCase):
    def test_outside_a_load_only_the_co_op_write_is_left_out(self):
        self.assertEqual(apply(coop=1, mode=3), (0, 0))
        for coop, mode in ((1, 2), (1, 0), (1, 4), (0, 3), (0, 2)):
            self.assertEqual(apply(coop=coop, mode=mode), (1, 0), (coop, mode))

    def test_inside_the_slot_pass_it_is_left_out_in_co_op_and_solo(self):
        for coop in (0, 1):
            self.assertEqual(apply(coop=coop, mode=2, pass_frame=(layer.SLOT_RETURN, False))[0], 0, coop)

    def test_a_word_left_by_an_abandoned_load_means_nothing(self):
        self.assertEqual(apply(coop=1, mode=2, pass_frame=(layer.SLOT_RETURN + 1, False))[0], 1)
        self.assertEqual(apply(coop=1, mode=2, pass_frame=(layer.SLOT_RETURN, True))[0], 1)


    def test_a_word_left_set_cannot_match_a_write(self):
        # an exception past the pass leaves the word; a write below it, with the pass's return address still on the stack
        self.assertEqual(apply(coop=0, mode=3, pass_frame=(layer.SLOT_RETURN, False))[0], 1)

class Begin(unittest.TestCase):
    def test_the_table_reset_call_notes_the_loader_stack(self):
        case = (f' mov dword ptr [{layer.LOADING:#x}],0\n mov dword ptr [{CONT:#x}],offset {{back}}\n mov [seen],esp\n'
                f' mov eax,{layer.BEGIN:#x}\n jmp eax\n')
        row = run(case, (f' mov eax,[{layer.LOADING:#x}]\n sub eax,[seen]',), data='seen: .long 0\n')
        self.assertEqual(row['values'], (0,) if isinstance(row['values'], tuple) else [0])


# A table of eight slots: vehicles in the first and the last slot and one in the middle, an actor, free slots (the sentinel).
SLOTS = ('sentinel', 'v1', 'sentinel', 'actor', 'v2', 'sentinel', '0', 'v3')


def data(grown=False):
    entries = ''.join(f' .long {name}\n .long 0\n' for name in SLOTS)
    out = (f'world: .zero 0x760\nflags: .zero 16\nvbtable: .long 0,0\narchive: .long vbtable\n .zero 12\nslots: {entries}slots_end:\n'
           f'second: {entries} .long v4\n .long 0\nsecond_end:\nmoved: .long second\n .long second_end\n'
           'sentinel: .long 0\nactor: .long 0x80c1d0\n .zero 0x600\n')
    return out + ''.join(f'v{n}: .long {layer.VEHICLE_VTABLE:#x}\n .zero 0x600\n' for n in (1, 2, 3, 4))


def finish(*, state=0, grow=False):
    case = (f' mov dword ptr [{LOGGED:#x}],0\n mov dword ptr [{FREES:#x}],0\n mov dword ptr [{layer.AFTER:#x}],0\n'
            f' mov dword ptr [{GROW:#x}],{"offset moved" if grow else 0}\n mov dword ptr [{layer.LOADING:#x}],0x1234\n'
            ' mov byte ptr [archive+8],%d\n mov dword ptr [world+0x743],offset slots\n mov dword ptr [world+0x747],offset slots_end\n'
            ' mov dword ptr [world+0x751],offset sentinel\n sub esp,0x20\n mov dword ptr [esp+0x10],offset world\n'
            f' mov dword ptr [{CONT:#x}],offset {{back}}\n mov edi,offset archive\n mov ebx,0x55\n mov esi,0x66\n mov eax,{layer.END:#x}\n jmp eax\n') % state
    record = [f' mov eax,[{LOGGED:#x}]', f' mov eax,[{FREES:#x}]', f' mov eax,[{layer.AFTER:#x}]', f' mov eax,[{layer.LOADING:#x}]',
              ' mov eax,ebx', ' mov eax,esi', ' mov eax,edx']
    for n in range(4):
        record += [f' mov eax,[{LOG + 12 * n:#x}]\n sub eax,offset v{n + 1}', f' mov eax,[{LOG + 12 * n + 4:#x}]\n sub eax,offset v{n + 1}',
                   f' mov eax,[{LOG + 12 * n + 8:#x}]']
    row = run(case, tuple(record), data=data())
    values = list(row['values'])
    head, calls = values[:7], [tuple(values[7 + 3 * n:10 + 3 * n]) for n in range(4)]
    return dict(zip(('calls', 'frees', 'counted', 'loading', 'ebx', 'esi', 'edx'), head)), calls, row['stack']


class AfterTheSlotPass(unittest.TestCase):
    def test_every_vehicle_in_slot_order_with_its_action_and_an_empty_string(self):
        head, calls, stack = finish()
        self.assertEqual(head, dict(calls=3, frees=3, counted=3, loading=0, ebx=0x55, esi=0x66, edx=0))
        self.assertEqual(calls[:3], [(0, layer.ACTION, REP)] * 3)
        self.assertEqual(stack, 0x20)

    def test_a_table_that_grows_during_a_call_is_followed(self):
        head, calls, _ = finish(grow=True)
        self.assertEqual((head['calls'], head['frees']), (4, 4))
        self.assertEqual(calls, [(0, layer.ACTION, REP)] * 4)

    def test_a_failed_stream_applies_nothing_and_clears_the_word(self):
        for state in (2, 4, 6):
            head, _, stack = finish(state=state)
            self.assertEqual((head['calls'], head['frees'], head['loading'], stack), (0, 0, 0, 0x20), state)


# Every hook, every general register: a distinct value goes in, the same comes out.  The World pointer's low word is 0 or 1
# (what the loader's "cmp ax,di" would have read in place of the slot limit) and the limit is 0, 1 or 10.
REGS = imgemu.REGS
GIVEN = dict(eax=0x0a0a0a0a, ebx=0x11111111, ecx=0x22222222, edx=0x33333333, esi=0x44444444, edi=0x66666666, ebp=0x55555555)
DIRECTION = 0x400


def worlds():
    return ('archive: .long vbtable\n .zero 12\nvbtable: .long 0,0\nsentinel: .long 0\nentry_esp: .long 0\n'
            '.balign 0x10000\nworld0: .zero 0x760\n.balign 0x10000\n .zero 1\nworld1: .zero 0x760\n'
            'slots: .long sentinel\n .long 0\n .long vehicle\n .long 0\nslots_end:\n'
            f'vehicle: .long {layer.VEHICLE_VTABLE:#x}\n .zero 0x600\nholder: .long 0\n')


def enter(site, registers):
    """Set the registers and go to ``site`` without using any of them."""
    values = ''.join(f' mov {name},{value}\n' for name, value in registers.items())
    return f' mov [entry_esp],esp\n{values} push {site:#x}\n ret\n'


def capture(case, exits, extra=()):
    patches = ((SET_PLACE, SET_ACTION), (layer.STRING, STRING), (layer.FREE, FREE), VTABLE_ENTRY)
    record = tuple(f' mov eax,[regs+{4 * k}]' for k in range(8)) + (' mov eax,[entry_esp]', ' mov eax,[kept_flags]') + tuple(extra)
    (row,) = imgemu.run(AFTER, [case], exits, record, data=worlds(), patches=patches)
    values = row['values']
    return row['exit'], dict(zip(REGS, values[:8])), values[8], values[9], list(values[10:])


class EveryRegister(unittest.TestCase):
    def assert_registers(self, seen, flags, expected):
        self.assertEqual({k: hex(seen[k]) for k in expected}, {k: hex(v) for k, v in expected.items()})
        self.assertEqual(flags & DIRECTION, 0)

    def test_the_table_reset_call(self):
        case = f' mov dword ptr [{layer.LOADING:#x}],0\n' + enter(layer.BEGIN, GIVEN)
        exit_, seen, esp, flags, (word_, top) = capture(case, {'reset': layer.TABLE_RESET},
                                                         (f' mov eax,[{layer.LOADING:#x}]', ' mov eax,[regs+16]\n mov eax,[eax]'))
        self.assertEqual(exit_, 'reset')
        self.assert_registers(seen, flags, GIVEN)
        self.assertEqual((word_, seen['esp'], top), (esp, esp - 4, layer.BEGIN + 5))

    def serializer(self, *, coop, mode, in_pass):
        frame = f' mov [{layer.LOADING:#x}],esp\n sub esp,12\n push {layer.SLOT_RETURN:#x}\n' if in_pass else f' mov dword ptr [{layer.LOADING:#x}],0\n'
        registers = dict(GIVEN, ecx='offset vehicle', edx=layer.VEHICLE_VTABLE, esi='offset archive')
        case = (f' mov dword ptr [{layer.COOP:#x}],{coop}\n mov dword ptr [archive+0x3f],{mode}\n' + frame +
                ' push offset holder\n push 0x111\n' + enter(layer.SITE, registers))
        exit_, seen, esp, flags, (vehicle, archive) = capture(case, {'back': layer.BACK, 'set': SET_PLACE},
                                                              (' mov eax,offset vehicle', ' mov eax,offset archive'))
        return exit_, seen, esp, flags, dict(GIVEN, ecx=vehicle, edx=layer.VEHICLE_VTABLE, esi=archive)

    def test_the_serializer_call_left_out_or_made(self):
        for coop, mode, in_pass, want in ((0, 2, True, 'back'), (1, 2, True, 'back'), (1, 3, False, 'back'),
                                          (0, 3, False, 'set'), (1, 2, False, 'set')):
            exit_, seen, esp, flags, expected = self.serializer(coop=coop, mode=mode, in_pass=in_pass)
            self.assertEqual(exit_, want, (coop, mode, in_pass))
            self.assert_registers(seen, flags, expected)
            self.assertEqual(seen['esp'], esp + 8 if want == 'back' else esp - 4, (coop, mode, in_pass))

    def pass_end(self, low, limit, exits):
        # the loader's frame: [+0x10] the World, [+0x14] the slot limit, [+0x4c] binary; EAX holds the limit (0x4e56d6)
        registers = dict(GIVEN, eax=limit, edi='offset archive')
        case = (f' mov dword ptr [world{low}+0x743],offset slots\n mov dword ptr [world{low}+0x747],offset slots_end\n'
                f' mov dword ptr [world{low}+0x751],offset sentinel\n mov dword ptr [{layer.AFTER:#x}],0\n sub esp,0x60\n'
                f' mov dword ptr [esp+0x10],offset world{low}\n mov dword ptr [esp+0x14],{limit}\n mov byte ptr [esp+0x4c],1\n'
                + enter(layer.END, registers))
        return capture(case, exits, (' mov eax,offset archive', f' mov eax,offset world{low}', ' mov eax,offset vbtable',
                                     f' mov eax,[{layer.AFTER:#x}]'))

    def test_the_end_of_the_slot_pass(self):
        for low in (0, 1):
            for limit in (0, 1, 10):
                exit_, seen, esp, flags, (archive, world, vbtable, made) = self.pass_end(low, limit, {'back': layer.END_BACK})
                self.assertEqual((world & 0xffff, exit_, made), (low, 'back', 1), (low, limit))
                self.assert_registers(seen, flags, dict(GIVEN, eax=limit, ecx=vbtable, edx=0, edi=archive))
                self.assertEqual(seen['esp'], esp, (low, limit))

    def test_the_stock_loader_still_sees_its_slot_limit(self):
        # on through the stock code to "cmp ax,di ; jbe": Entity::PostLoad for every entity, or none for an empty table
        for low in (0, 1):
            for limit in (0, 1, 10):
                exit_ = self.pass_end(low, limit, {'entities': 0x4e5760, 'none': 0x4e5813})[0]
                self.assertEqual(exit_, 'entities' if limit > 1 else 'none', (low, limit))

if __name__ == '__main__':
    unittest.main()
