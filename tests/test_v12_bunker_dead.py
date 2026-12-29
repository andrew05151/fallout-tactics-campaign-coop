"""V1.2: a soldier who died in a Bunker stays there; the living leave (``tools/campaign_bunker_dead.py``).

Runs the real bytes of the Bunker hand-over in the image before and after the layer: the capture of a soldier, the step before the transfer and
the step after the commit, on a departure receipt filled by the test."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_bunker_dead as layer
from tools.campaign_session_lifecycle import offset

CAPTURED, B = 0x15a0234, layer.B
SPAN = layer.TEMPLATES - B + 6 * layer.TEMPLATE_BYTES         # header, rows, committed words, templates


def receipt(hps):
    """Assembly that fills the departure receipt with one row and one template per entry of ``hps``; IDs 0x100+n."""
    lines = [f' mov edi,{B:#x}\n xor eax,eax\n mov ecx,{SPAN // 4}\n cld\n rep stosd', f' mov dword ptr [{B + 24:#x}],{len(hps)}',
             f' mov dword ptr [{B + 84:#x}],9', f' mov dword ptr [{B:#x}],1']
    for n, hp in enumerate(hps):
        row = layer.ROWS + n * layer.ROW_SIZE
        lines += [f' mov dword ptr [{row:#x}],{0x100 + n}', f' mov dword ptr [{row + 4:#x}],{38 if n % 2 else 1}',
                  f' mov dword ptr [{row + layer.HP:#x}],{hp}', f' mov dword ptr [{row + layer.ROW_SIZE - 4:#x}],{0x700 + n}']
        lines += [f' mov dword ptr [{layer.TEMPLATES + n * layer.TEMPLATE_BYTES:#x}],{0x900 + n}',
                  f' mov dword ptr [{layer.TEMPLATES + (n + 1) * layer.TEMPLATE_BYTES - 4:#x}],{0xa00 + n}']
    return '\n'.join(lines)


DIGEST = (f' mov esi,{B:#x}\n mov ecx,{SPAN // 4}\n xor eax,eax\n1:\n rol eax,5\n add eax,[esi]\n add esi,4\n loop 1b')
WORD = lambda address: f' mov eax,[{address:#x}]'
ROW = lambda n, at: WORD(layer.ROWS + n * layer.ROW_SIZE + at)
TEMPLATE = lambda n, at: WORD(layer.TEMPLATES + n * layer.TEMPLATE_BYTES + at)


# EAX, ECX, EDX, EBX, EBP, ESI, EDI as the next instruction finds them (REGS index 4 is ESP).
REGISTERS = [f' mov eax,[regs+{4 * n}]' for n in (0, 1, 2, 3, 5, 6, 7)]


def run(raw, hps, entry, exits, record):
    return imgemu.run(raw, [receipt(hps) + f'\n jmp {entry:#x}'], exits=exits, record=record)[0]


MICK, RECRUIT = 'entities/special/prefab/prefab1.ent', 'entities/recruits/hm09.ent'


def world(actors, *, coop=1, context=layer.BUNKER, ending=0, guest_active=1, player_slots=layer.GUEST + 1):
    """A World holding the given actors, each (owner, hit points, entity path), as the warrior watch reads it: (assembly, data)."""
    slots = len(actors) * 8
    lines = [f' mov dword ptr [{layer.WORLD:#x}],offset the_world', f' mov dword ptr [{layer.COOP:#x}],{coop}',
             f' mov dword ptr [{layer.CONTEXT:#x}],{context}', f' mov dword ptr [{layer.WARRIOR_ID:#x}],0',
             f' mov dword ptr [{layer.WARRIOR_WORLD:#x}],0', f' mov dword ptr [the_world+{layer.ACTORS:#x}],offset slots',
             f' mov dword ptr [the_world+{layer.ACTORS + 4:#x}],offset slots+{slots}', f' mov dword ptr [the_world+{layer.ENDING:#x}],{ending}',
             f' mov dword ptr [the_world+{layer.PLAYERS:#x}],offset players',
             f' mov dword ptr [players+{layer.GUEST * layer.PLAYER_SIZE:#x}],{layer.PLAYER_VTABLE:#x}',
             f' mov byte ptr [players+{layer.GUEST * layer.PLAYER_SIZE + 4:#x}],{guest_active}',
             f' mov dword ptr [the_world+{layer.PLAYERS + 4:#x}],offset players+{player_slots * layer.PLAYER_SIZE}']
    data = ['the_world: .zero 0x900', 'slots: .zero 64', f'players: .zero {(layer.GUEST + 1) * layer.PLAYER_SIZE}']
    for n, (owner, hp, path) in enumerate(actors):
        lines += [f' mov dword ptr [slots+{8 * n}],offset actor{n}', f' mov dword ptr [actor{n}],{layer.ACTOR_VTABLE:#x}',
                  f' mov dword ptr [actor{n}+{layer.OWNER:#x}],{owner}', f' mov dword ptr [actor{n}+{layer.HEALTH:#x}],{hp}',
                  f' mov dword ptr [actor{n}+{layer.FULL_ID:#x}],{0x5000 + n}', f' mov dword ptr [actor{n}+{layer.PATH:#x}],offset path{n}']
        text = ','.join(map(str, path.encode('utf-16-le')))
        data += [f'actor{n}: .zero 0x400', f'.long {len(path)}', f'path{n}: .byte {text},0,0']
    return '\n'.join(lines), '\n'.join(data)


def step(raw, actors, **state):
    """The World step at the trigger manager's call: ('manager' or 'round', ECX, the round's winning team, the recorded Warrior)."""
    lines, data = world(actors, **state)
    case = f'{lines}\n mov ebx,offset the_world\n mov ecx,offset the_world+0x30d\n jmp {layer.STEP:#x}'
    record = [' mov eax,[regs+4]\n sub eax,offset the_world', ' mov eax,[regs+16]\n mov eax,[eax+4]',
              f' mov eax,[{layer.WARRIOR_ID:#x}]', f' mov eax,[{layer.WARRIOR_WORLD:#x}]\n sub eax,offset the_world']
    row = imgemu.run(raw, [case], exits={'manager': layer.TRIGGERS, 'round': layer.ROUND}, record=record, data=data)[0]
    return row['exit'], row['values']


class BunkerDead(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old, cls.new = release_v1_images('campaign_bunker_dead')

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            layer._append(self.new)

    def test_only_the_three_places_and_the_new_page_differ(self):
        allowed = {at for site, width in layer.HOOK_SPANS for at in range(offset(self.old, site, width), offset(self.old, site, width) + width)}
        changed = [at for at in range(0x1000, len(self.old)) if self.old[at] != self.new[at]]     # below 0x1000: the PE header of the page
        self.assertTrue(changed)
        self.assertEqual([hex(at) for at in changed if at not in allowed], [])
        self.assertEqual(len(self.new) - len(self.old), layer.hotfix.PAGE)

    def test_the_warriors_death_ends_a_bunker(self):
        for actors, who in (([(1, -4, MICK)], 0), ([(1, 50, RECRUIT), (38, 0, MICK)], 1), ([(1, 0, MICK.upper())], 0)):
            exit_, (manager_ecx, winner, warrior, in_world) = step(self.new, actors)
            self.assertEqual((exit_, manager_ecx, winner, warrior, in_world), ('round', 0, 0xffffffff, 0x5000 + who, 0), actors)

    def test_either_slash_names_a_premade_and_nothing_near_it_does(self):
        for path in (MICK.replace('/', chr(92)), MICK.upper().replace('/', chr(92)), MICK.replace('/', chr(92), 1)):
            self.assertEqual(step(self.new, [(1, -3, path)])[0], 'round', path)
        for path in (MICK.replace('/', '.'), MICK.replace('prefab/', 'prefabs/'), 'entities/special/prefab', RECRUIT):
            exit_, (manager_ecx, _, warrior, _) = step(self.new, [(1, -3, path)])
            self.assertEqual((exit_, manager_ecx, warrior), ('manager', 0x30d, 0), path)

    def test_a_player_array_without_the_guest_slot_is_not_read(self):
        # the slot beyond the array says "Guest gone"; it must not be believed
        for slots in (0, 1, layer.GUEST):
            self.assertEqual(step(self.new, [(38, -3, MICK)], guest_active=0, player_slots=slots)[0], 'round', slots)
        self.assertEqual(step(self.new, [(38, -3, MICK)], guest_active=0, player_slots=layer.GUEST + 1)[0], 'manager')

    def test_nothing_else_ends_a_bunker(self):
        for actors, state in (([(1, 50, MICK), (38, -3, RECRUIT)], {}),                       # a dead recruit, the Warrior alive
                              ([(0, -3, MICK), (1, 50, RECRUIT)], {}),                       # a body that left the squad
                              ([(1, -3, MICK)], {'coop': 0}), ([(1, -3, MICK)], {'context': 3}), ([(1, -3, MICK)], {'ending': 900}),
                              ([(38, -3, MICK)], {'guest_active': 0}), ([], {})):             # the Guest left; an empty World
            exit_, (manager_ecx, _, warrior, _) = step(self.new, actors, **state)
            self.assertEqual((exit_, manager_ecx, warrior), ('manager', 0x30d, 0), (actors, state))
        self.assertEqual(step(self.old, [(1, -3, MICK)])[0], 'manager')                      # Release V1: play went on

    def test_the_exit_is_refused_when_the_warrior_is_dead(self):
        exits = {'on': layer.TRANSFER, 'refused': layer.REFUSE}
        for actors, exit_ in (([(1, -3, MICK), (1, 9, RECRUIT)], 'refused'), ([(1, 9, MICK), (1, -3, RECRUIT)], 'on')):
            lines, data = world(actors)
            case = f'{lines}\n{receipt([9, -3])}\n jmp {layer.CHECK:#x}'
            self.assertEqual(imgemu.run(self.new, [case], exits=exits, data=data)[0]['exit'], exit_)

    def test_capture_of_a_soldier(self):
        def capture(raw, hp):
            case = f' mov esi,offset actor\n mov dword ptr [actor+0x281],{hp}\n jmp {layer.KEEP_DEAD - 7:#x}'
            return imgemu.run(raw, [case], exits={'captured': CAPTURED, 'refused': layer.REFUSE}, data='actor: .zero 1024')[0]['exit']
        for hp in (1, 200):
            self.assertEqual((capture(self.old, hp), capture(self.new, hp)), ('captured', 'captured'))
        for hp in (0, -4):
            self.assertEqual(capture(self.old, hp), 'refused')            # Release V1 refuses the whole departure
            self.assertEqual(capture(self.new, hp), 'captured')

    def test_nobody_dead_is_exactly_as_before(self):
        hps = [81, 214, 105, 80, 210, 99]
        for entry, exits in ((layer.CHECK, {'on': layer.TRANSFER, 'refused': layer.REFUSE}), (layer.COMMIT, {'on': layer.COMMITTED})):
            for count in (1, 3, 6):
                old, new = (run(raw, hps[:count], entry, exits, [DIGEST, WORD(layer.STATE), WORD(layer.STATE + 4)] + REGISTERS)
                            for raw in (self.old, self.new))
                self.assertEqual((old['exit'], new['exit']), ('on', 'on'))
                self.assertEqual(old['values'], new['values'], f'receipt or registers differ at {entry:#x} with {count} living')

    def test_refused_only_when_nobody_lives(self):
        exits = {'on': layer.TRANSFER, 'refused': layer.REFUSE}
        self.assertEqual(run(self.new, [0, -3, 0], layer.CHECK, exits, [])['exit'], 'refused')
        for hps in ([0, 0, 1], [1, 0, 0], [0, 5, 0, -2]):
            row = run(self.new, hps, layer.CHECK, exits, [WORD(B)])
            self.assertEqual((row['exit'], row['values']), ('on', [2]))

    def test_the_dead_leave_the_receipt_and_the_living_keep_their_order(self):
        hps = [81, -4, 105, 0, 210, 0]
        record = ([WORD(B), WORD(B + 24), WORD(B + 84), WORD(layer.STATE), WORD(layer.STATE + 4)]
                  + [ROW(n, at) for n in range(3) for at in (0, 4, layer.HP, layer.ROW_SIZE - 4)]
                  + [TEMPLATE(n, at) for n in range(3) for at in (0, layer.TEMPLATE_BYTES - 4)])
        row = run(self.new, hps, layer.COMMIT, {'on': layer.COMMITTED}, record)
        self.assertEqual(row['exit'], 'on')
        state, count, living, departures, left = row['values'][:5]
        self.assertEqual((state, count, living, departures, left), (3, 3, 3, 1, 3))
        rows, templates = row['values'][5:17], row['values'][17:]
        self.assertEqual(rows, [0x100, 1, 81, 0x700,  0x102, 1, 105, 0x702,  0x104, 1, 210, 0x704])
        self.assertEqual(templates, [0x900, 0xa00,  0x902, 0xa02,  0x904, 0xa04])


if __name__ == '__main__':
    unittest.main()
