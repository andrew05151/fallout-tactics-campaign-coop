"""V1.2: no squad damage once a co-op mission is won (``tools/campaign_v12_shield.py``), on the composed bytes under qemu.

Every case enters the game's own code in front of an alive test (the game's real actor test for soldiers: hit points, the death byte, the death
string) and records which way it goes and what happens to the hit points."""
import unittest
import zipfile
from pathlib import Path

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_v12_shield as layer
from tools import mission_campaign_audit as audit
from tools import mission_chain_rows as chain

ACTOR_ALIVE = 0x56df50
DEATH_STRING = 0x8bc71c
FAIL, DEATH = 'Fail Screen', 'Death Screen'
ENEMY, NEUTRAL = 2, 0

DATA = f'''
world: .zero 0x800
world_two: .zero 0x800
game: .zero 0x400
actor: .zero 0x1000
vehicle: .zero 0x600
actor_table: .zero 0x800
vehicle_table: .zero 0x800
 .long 5
alive_string: .ascii "alive"
 .byte 0
 .long 0
empty_string: .byte 0
trigger: .zero 0x40
sentinel: .long node_one, 0, 0
node_one: .long node_two, 0, wait_action
node_two: .long sentinel, 0, end_action
wait_action: .long 0x82b000, 0, 0, 0
end_action: .long 0, 0, 0, 0
'''
STRINGS = {'World Map': 's_map', 'Win Screen': 's_win', FAIL: 's_fail', DEATH: 's_death', 'World Man': 's_near', 'World': 's_short'}


def engine_string(label, text):
    """A ``String`` as the game builds it (0x6c8c50): references, capacity, length in characters, then UTF-16LE and a terminator; the value is the
    address of the first character."""
    return f''' .balign 4
 .long 1,{len(text)},{len(text)}
{label}: .short {','.join(str(ord(char)) for char in text)},0
'''


DATA += ''.join(engine_string(label, text) for text, label in STRINGS.items())


def scene(*, word='world', coop=1, context=3, multiplayer=1, controller=1, hp=20, world='world'):
    """The state in front of a case; ``word`` is what the shield word holds (None: not set)."""
    return f''' mov dword ptr [{layer.WORD:#x}],{f'offset {word}' if word else 0}
 mov dword ptr [{layer.WORD + 4:#x}],0
 mov dword ptr [{layer.WORD + 8:#x}],0
 mov dword ptr [{layer.COOP:#x}],{coop}
 mov dword ptr [{layer.CONTEXT:#x}],{context}
 mov dword ptr [{layer.WORLD:#x}],offset {world}
 mov dword ptr [{layer.GAME:#x}],offset game
 mov byte ptr [{world}+0x7c9],{multiplayer}
 mov dword ptr [{world}+0x513],-1
 mov dword ptr [{DEATH_STRING:#x}],offset empty_string
 mov dword ptr [actor_table+0x480],{ACTOR_ALIVE:#x}
 mov dword ptr [vehicle_table+0x480],offset vehicle_alive
 mov dword ptr [actor],offset actor_table
 mov word ptr [actor+0x146],7
 mov word ptr [actor+0x148],3
 mov dword ptr [actor+0x163],{controller}
 mov dword ptr [actor+0x281],{hp}
 mov byte ptr [actor+0xf96],0
 mov dword ptr [actor+0xf8a],offset alive_string
 mov dword ptr [vehicle],offset vehicle_table
 mov dword ptr [vehicle+0x163],{controller}
 mov dword ptr [vehicle+0x53a],{hp}
'''


HELPERS = '''
vehicle_alive:
 xor eax,eax
 cmp dword ptr [ecx+0x53a],0
 setg al
 ret
'''

# Each gate: how it is entered and where the two ways lead.
ATTACK = (' mov edi,offset actor\n jmp 0x54b75a\n', {'hit': 0x54b76c, 'no': 0x54c625})


def damage(amount):
    return f' mov esi,offset actor\n mov edx,[esi]\n mov ecx,esi\n sub esp,0x60\n mov dword ptr [esp+0x34],{amount}\n jmp 0x54c941\n'


def lethal(caller):
    return f''' push {caller:#x}
 push -1
 push 0
 push 0
 push 0
 mov esi,offset actor
 mov ecx,esi
 jmp 0x5518a8
'''


VEHICLE = ' mov esi,offset vehicle\n mov ecx,esi\n jmp 0x588dae\n'
EXITS = {'attack_hit': 0x54b76c, 'attack_no': 0x54c625, 'damage_hit': 0x54c969, 'damage_no': 0x54cc04, 'lethal_hit': 0x5518c2,
         'lethal_no': 0x55193f, 'vehicle_hit': 0x588dbe, 'vehicle_no': 0x589440}
RECORD = [' mov eax,[actor+0x281]', f' mov eax,[{layer.WORD:#x}]', f' mov eax,[{layer.WORD + 4:#x}]', f' mov eax,[{layer.WORD + 8:#x}]']
RADIATION, CUT, SCRIPT = 0x57c270, 0x5773f8, 0x6829bc
BREAKABLE, LASER_DOOR = 0x5a522f, 0x5b2508
DIRECT = {'radiation': lethal(RADIATION), 'cut': lethal(CUT), 'breakable': lethal(BREAKABLE), 'laser door': lethal(LASER_DOOR)}
GATES = {'attack': ATTACK[0], 'damage': damage(5), **DIRECT, 'vehicle': VEHICLE}


class Shield(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_v12_shield')

    def run_cases(self, cases, exits=EXITS, record=RECORD, image=None):
        return imgemu.run(image or self.after, cases, exits, record=record, data=DATA, helpers=HELPERS)

    def outcomes(self, gates, **state):
        rows = self.run_cases([scene(**state) + code for code in gates.values()])
        return {name: row['exit'].split('_')[1] for name, row in zip(gates, rows)}, rows

    def test_layer_applies_once_and_only_to_the_expected_sites(self):
        with self.assertRaises(ValueError):
            layer._append(self.after)
        changed = {i for i in range(len(self.before)) if self.before[i] != self.after[i] and i >= 0x1000}
        spans = set()
        for site, length in layer.HOOK_SPANS:
            at = imgemu.file_offset(self.before, site)
            spans.update(range(at, at + length))
        self.assertTrue(changed <= spans, sorted(hex(i) for i in changed - spans)[:8])

    def test_the_squad_is_shielded_only_after_the_word_and_only_the_squad(self):
        every = dict.fromkeys(GATES, 'hit')
        none = dict.fromkeys(GATES, 'no')
        for controller in (1, 38):
            self.assertEqual(self.outcomes(GATES, controller=controller, word=None)[0], every)
            found, rows = self.outcomes(GATES, controller=controller)
            self.assertEqual(found, none)
            self.assertEqual([row['values'][0] for row in rows], [20] * len(GATES))
            self.assertEqual([row['values'][3] for row in rows], [1] * len(GATES))
        for controller in (ENEMY, NEUTRAL, 37, 0xffffffff):
            self.assertEqual(self.outcomes(GATES, controller=controller)[0], every, controller)

    def test_new_world_solo_and_ordinary_multiplayer_reach_none_of_it(self):
        every = dict.fromkeys(GATES, 'hit')
        self.assertEqual(self.outcomes(GATES, word='world', world='world_two')[0], every)
        self.assertEqual(self.outcomes(GATES, coop=0)[0], every)

    def test_the_same_hit_points_are_lost_as_before_when_not_shielded(self):
        for state in (dict(word=None), dict(controller=ENEMY), dict(coop=0)):
            _, rows = self.outcomes({'damage': damage(5), **DIRECT}, **state)
            self.assertEqual([row['values'][0] for row in rows], [15] + [0] * len(DIRECT))

    def test_a_dying_soldier_stays_dead(self):
        gates = {name: code for name, code in GATES.items() if name != 'vehicle'}
        for state in (dict(hp=0), dict(hp=0, word=None), dict(hp=0, controller=ENEMY)):
            found, rows = self.outcomes(gates, **state)
            self.assertEqual(found, dict.fromkeys(gates, 'no'), state)
            self.assertEqual([row['values'][0] for row in rows], [0] * len(gates))
            self.assertEqual([row['values'][3] for row in rows], [0] * len(gates))     # the original answer, not the shield's
        # the death byte set in the same tick: dead for the game, and the shield neither counts nor changes it
        rows = self.run_cases([scene() + ' mov byte ptr [actor+0xf96],1\n' + ATTACK[0]])
        self.assertEqual((rows[0]['exit'], rows[0]['values'][3]), ('attack_no', 0))
        self.assertEqual(self.outcomes({'vehicle': VEHICLE}, hp=0)[0], {'vehicle': 'no'})

    def test_a_script_that_kills_still_kills(self):
        row = self.run_cases([scene() + lethal(SCRIPT)])[0]
        self.assertEqual((row['exit'], row['values'][0]), ('lethal_hit', 0))

    def test_healing_and_nothing_pass_through_the_damage_gate_as_before(self):
        rows = self.run_cases([scene() + damage(-4), scene() + damage(0)])
        self.assertEqual([(row['exit'], row['values'][0]) for row in rows], [('damage_hit', 24), ('damage_no', 20)])

    def trigger(self, action, target=None, *, register='esi', **state):
        vtable = {'debrief': layer.DEBRIEF, 'end': layer.END_MISSION, 'other': 0x82b000}[action]
        site = 0x6790bf if register == 'esi' else 0x679171
        return scene(word=None, **state) + f''' mov dword ptr [end_action],{vtable:#x}
 mov dword ptr [end_action+0xb],{f'offset {STRINGS[target]}' if target else 0}
 mov dword ptr [trigger+0x11],offset sentinel
 mov {register},offset trigger
 jmp {site:#x}
'''

    def test_which_triggers_set_the_word(self):
        exits = {'first': 0x6790c4, 'second': 0x679176}
        record = [f' mov eax,[{layer.WORD:#x}]', ' mov eax,offset world', ' mov eax,[regs]', ' mov eax,offset sentinel',
                  ' movzx eax,byte ptr [regs+12]']
        cases = {
            'debriefing': (self.trigger('debrief'), True),
            'end to the World Map': (self.trigger('end', 'World Map'), True),
            'end, Win Screen': (self.trigger('end', 'Win Screen'), True),
            'end, the second trigger loop': (self.trigger('end', 'World Map', register='edi'), True),
            'defeat, Fail Screen': (self.trigger('end', FAIL), False),
            'defeat, Death Screen': (self.trigger('end', DEATH), False),
            'another nine letters': (self.trigger('end', 'World Man'), False),
            'the first five letters': (self.trigger('end', 'World'), False),
            'no target': (self.trigger('end'), False),
            'neither action': (self.trigger('other', 'World Map'), False),
            'Bunker': (self.trigger('debrief', context=layer.BUNKER), False),
            'Solo Play': (self.trigger('debrief', coop=0), False),
            'single-player World': (self.trigger('debrief', multiplayer=0), False),
        }
        rows = self.run_cases([code for code, _ in cases.values()], exits, record)
        for (name, (_, sets)), row in zip(cases.items(), rows):
            word, world, eax, sentinel, bl = row['values']
            self.assertEqual(word, world if sets else 0, name)
            self.assertEqual((eax, bl), (sentinel, 1), name)      # the two instructions the hook replaced
        self.assertEqual([row['exit'] for row in rows], ['first'] * 3 + ['second'] + ['first'] * 9)

    def test_the_targets_are_the_game_s_own_names_as_wide_strings(self):
        """The strings of these tests are the literals End Mission compares with (0x680b98 ...), widened as the game widens them."""
        for text, address in (('World Map', 0x8ac838), ('Death Screen', 0x8ac828), ('Fail Screen', 0x8ac81c), ('Win Screen', 0x8ac810)):
            at = imgemu.file_offset(self.after, address)
            self.assertEqual(self.after[at:at + len(text) + 1], text.encode() + b'\0')
        # the game's String constructor: length * 2 + 14 bytes, the count in the third word of the header, a 16-bit terminator
        at = imgemu.file_offset(self.after, 0x6c8c84)
        self.assertEqual(self.after[at:at + 4], bytes.fromhex('8d44360e'))
        at = imgemu.file_offset(self.after, 0x6c8c9d)
        self.assertEqual(self.after[at:at + 7], bytes.fromhex('66c744780c0000'))
        for text in ('World Map', 'Win Screen'):
            page = layer.build(0x1000000, dict.fromkeys(layer.CALLS, 0x400000))[0]
            self.assertTrue(text.encode('utf-16-le') in page, text)

    def test_success_does_not_revive_a_defeat_of_the_same_tick(self):
        # The Warrior is at 0 hit points; the success trigger sets the word; every later hit still finds him dead.
        code = self.trigger('debrief', hp=0)
        rows = self.run_cases([code], {'first': 0x6790c4}, [f' mov eax,[{layer.WORD:#x}]', ' mov eax,[actor+0x281]'])
        self.assertNotEqual(rows[0]['values'][0], 0)
        self.assertEqual(rows[0]['values'][1], 0)
        found, _ = self.outcomes({'attack': ATTACK[0], 'radiation': lethal(RADIATION)}, hp=0)
        self.assertEqual(found, {'attack': 'no', 'radiation': 'no'})

    def test_a_return_visit_sets_the_word_where_it_arms_end_mission(self):
        record = [f' mov eax,[{layer.WORD:#x}]', ' mov eax,offset world', ' mov eax,[regs+8]', ' mov eax,offset game']
        for site in layer.ARMS:
            rows = self.run_cases([scene(word=None) + f' jmp {site:#x}\n', scene(word=None, coop=0) + f' jmp {site:#x}\n'],
                                  {'armed': site + 6}, record)
            (word, world, edx, game), solo = rows[0]['values'], rows[1]['values']
            self.assertEqual((word, edx), (world, game), hex(site))
            self.assertEqual((solo[0], solo[2]), (0, solo[3]), hex(site))

    def test_new_worlds_and_the_session_reset_drop_the_word(self):
        prior = layer.verify(self.before)
        for site in layer.CALLS:
            row = self.run_cases([scene() + f' call {site:#x}\n'], {'earlier': prior[site]}, [f' mov eax,[{layer.WORD:#x}]'])[0]
            self.assertEqual((row['exit'], row['values'][0]), ('earlier', 0), hex(site))


CORE = Path(__file__).resolve().parents[1] / 'game/app/core'
STORY = tuple(f'mission{number:02d}' for number in (*range(1, 13), 15, 16, 17, 19, *range(21, 27)))    # no 13, 14, 18, 20 (bos.cam)


@unittest.skipUnless((CORE / 'mis-core_A.bos').exists(), 'original game files required')
class Campaign(unittest.TestCase):
    """Every story mission of the original files has a success trigger the layer recognises, and no defeat is one."""

    @staticmethod
    def endings(stem):
        """(trigger name, has Display Debrief, End Mission targets) of the triggers that end ``stem`` in co-op."""
        loose = CORE / 'campaigns/missions/core' / f'{stem}.mis'
        if loose.is_file():
            raw = loose.read_bytes()
        else:
            member = f'campaigns/missions/core/{stem}.mis'
            raw = next(zipfile.ZipFile(path).read(member) for path in sorted(CORE.glob('mis-core_*.bos'))
                       if member in zipfile.ZipFile(path).namelist())
        found = []
        for trigger in audit.triggers(audit.m.parse(raw)):
            names = [name for name, _ in trigger['actions']]
            targets = [table.fields['Exit to'].string() for name, table in trigger['actions'] if name == 'End Mission']
            if stem in chain.DESTINATIONS and trigger['name'] == chain.TRIGGERS[stem]:
                # the co-op copy: Goto Mission is replaced, End Mission (World Map) is appended (mission_chain_rows)
                targets += ['World Map'] if 'Goto Mission' in names else []
            if targets:
                found.append((trigger['name'], 'Display Debrief window and text' in names, targets))
        return found

    def test_each_story_mission_has_a_success_that_shields_and_no_defeat_does(self):
        by_target = []
        for stem in STORY:
            endings = self.endings(stem)
            won = [row for row in endings if set(row[2]) & set(layer.SUCCESS)]
            self.assertTrue(won, stem)
            for name, debrief, targets in endings:
                if set(targets) - set(layer.SUCCESS):
                    self.assertEqual((debrief, set(targets) & set(layer.SUCCESS)), (False, set()), (stem, name))
            if not all(debrief for _, debrief, _ in won):
                by_target.append(stem)
        # these depend on the string compare alone
        self.assertEqual(by_target, ['mission24', 'mission25', 'mission26'])


if __name__ == '__main__':
    unittest.main()
