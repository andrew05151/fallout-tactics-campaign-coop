"""V1.3: conversations and kill experience on a return visit (``tools/campaign_visit_conversation.py``; whole image, qemu).

Every caller of both story contexts' World checks runs the real check from its own call site, against a World the check accepts.  The one
routine replaced in the mapped copy is the session record check ``0x1554000`` (unchanged code, after the mode comparison).

The experience cases run the combat-credit tail from its hook (``0x4e05fb``) through the context router, the XP page, its story check and
the original single-player formula.  Replaced there: the engine's soldier distribution ``0x4e0640`` (counted) and the stock multiplayer
formula ``0x57d940`` (a marker value), whose callers in this image would need a whole engine."""
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_visit_conversation as layer
from tools.campaign_session_lifecycle import offset

# Every call of each check's wrapper in the composed image.
CALLERS = {
    3: {'talk_click': 0x15d9034,        # story page: the click on a person starts the conversation
        'talk_tick': 0x15d9395,         # story page: the open conversation window, every tick
        'item_transfer': 0x15d9a2f,     # story page: Steal between the two players' soldiers (campaign_friendly_transfer)
        'combat_xp': 0x15da026,         # XP page
        'extraction': 0x15db17f,        # the ending's extraction condition
        'debrief': 0x15dc3e6,           # the story context's debriefing helper
        'sighting': 0x15fb075,          # Mission 3's leader sighting condition
        'speech_first': 0x161d7cf,      # Force Speech, Rock Falls
        'speech_stories': 0x16a2065,    # Force Speech, the later stories' layers (next four)
        'speech_m1015': 0x16c1065,
        'speech_springfield': 0x16d6065,
        'speech_m1620': 0x16ee065,
        'speech_mission1': 0x1738051},
    2: {'talk_click': 0x15bc034,
        'talk_tick': 0x15bc395,
        'item_transfer': 0x15bca2f,
        'combat_xp': 0x15bd026,
        'extraction': 0x15c917f,
        'debrief': 0x15ca3e6,
        'speech_first': 0x161d71c},
}
ADMITTED = ('talk_click', 'talk_tick', 'combat_xp')
# the check's own words: (World admission, its World, scratch World, its World, story state, client; the check writes its scratch itself)
STATE = {3: (0xc1fd80, 0xc1fd90, 0xc46000, 0xc46004, 0xc1fe24, 0xc1fd94),
         2: (0xb1fd80, 0xb1fd90, 0x15b8000, 0x15b8004, 0xb1fe24, 0xb1fd94)}
MAPS = {3: 'map_mission07', 2: 'map_mission02'}
HELPER = 0x1554000
WORLD, GAME, IAT_BAD_READ = 0x8bc564, 0x8bc384, 0x7fc13c
STORY, DIFFICULTY_MODE = 0x1540f64, 0x1540f60
SENTINELS = {'ebx': 0x11111111, 'edx': 0x22222222, 'esi': 0x33333333, 'edi': 0x44444444, 'ebp': 0x55555555}


def wide(text):
    return ','.join(map(str, (text + '\0').encode('utf-16-le')))


DATA = f'''world: .zero 0x800
players: .zero 0x3800
units: .zero 16
game: .zero 0x200
client: .zero 0x300
node_head: .zero 0x40
node_one: .zero 0x40
node_two: .zero 0x40
campaign: .zero 0x40
map_mission07: .byte {wide('user/$$current$$/mission07.sav')}
map_mission05: .byte {wide('user/$$current$$/mission05.sav')}
map_mission02: .byte {wide('user/$$current$$/mission02.sav')}
map_encounter: .byte {wide('user/$$current$$/encounte7.sav')}
'''
HELPERS = 'readable_stub:\n xor eax,eax\n ret 8\n'


def world(mode, *, check=3, context=None, coop=1, multiplayer=1, session_world='offset world', path=None, story=7):
    """The World as that context's check reads it: a completed Mission 7 (context 3) or Mission 2 (context 2)."""
    record = lambda at, index, serial: f''' mov dword ptr [players+{at:#x}],0x80942c
 mov byte ptr [players+{at + 4:#x}],1
 mov word ptr [players+{at + 0x39:#x}],{serial}
 mov byte ptr [players+{at + 0x3b:#x}],{index}
 mov dword ptr [players+{at + 0x159:#x}],2
'''
    ready, ready_world, scratch, scratch_world, state, client = STATE[check]
    return f''' mov dword ptr [{IAT_BAD_READ:#x}],offset readable_stub
 mov dword ptr [0xd02000],{check if context is None else context}
 mov dword ptr [0x948000],{coop}
 mov dword ptr [{WORLD:#x}],offset world
 mov byte ptr [world+0x7c9],{multiplayer}
 mov byte ptr [world+0x531],0xa
 mov byte ptr [world+0x569],0xa
 mov dword ptr [world+0x733],offset players
 mov dword ptr [world+0x737],offset players+0x352b
 mov dword ptr [world+0x743],offset units
 mov dword ptr [world+0x747],offset units+8
 mov dword ptr [{DIFFICULTY_MODE:#x}],0
 mov dword ptr [{STORY:#x}],{story}
{record(0x15d, 1, 1)}{record(0x33ce, 0x26, 8)} mov dword ptr [{ready:#x}],3
 mov eax,{session_world}
 mov [{ready_world:#x}],eax
 mov dword ptr [{scratch:#x}],3
 mov [{scratch_world:#x}],eax
 mov dword ptr [{state:#x}],3
 mov dword ptr [0x8bdd2c],offset campaign
 mov dword ptr [campaign+0x10],offset {path or MAPS[check]}
 mov dword ptr [campaign+0x14],{mode}
 mov dword ptr [{GAME:#x}],offset game
 mov dword ptr [game],0x801ac8
 mov dword ptr [game+0xfa],0x801a58
 mov dword ptr [game+0xfe],offset client
 mov dword ptr [client],0x824ec0
 mov dword ptr [client+9],0x824d34
 mov dword ptr [client+0x130],1
 mov dword ptr [client+0x248],0
 mov dword ptr [{client:#x}],offset client
 mov dword ptr [client+0x142],offset node_head
 mov dword ptr [client+0x146],2
{node('node_head', 'node_one', 'node_two')}{node('node_one', 'node_two', 'node_head', 1, 0)}{node('node_two', 'node_head', 'node_one', 2, 1)}'''


def node(name, ahead, behind, identity=None, slot=None):
    """One entry of the session's two-player list, as the second half of the experience admission reads it."""
    text = f' mov dword ptr [{name}],offset {ahead}\n mov dword ptr [{name}+4],offset {behind}\n'
    if identity is not None:
        text += f''' mov byte ptr [{name}+8],1
 mov byte ptr [{name}+9],3
 mov byte ptr [{name}+0xf],1
 mov dword ptr [{name}+0x35],{identity}
 mov dword ptr [{name}+0x39],{slot}
'''
    return text


def fixture(site, mode, *, extra='', **kw):
    """The World, then the caller's own call instruction."""
    registers = ''.join(f' mov {name},{value:#x}\n' for name, value in SENTINELS.items())
    return world(mode, **kw) + f'{extra}{registers} jmp {site:#x}\n'


def answers(raw, cases):
    """{case key: the check's answer at that caller} for ``cases`` = [(key, check, caller, keyword arguments)]."""
    exits = {f'{name}_{check}': site + 5 for check, callers in CALLERS.items() for name, site in callers.items()}
    rows = imgemu.run(raw, [fixture(CALLERS[check][caller], check=check, **kw) for _, check, caller, kw in cases], exits,
                      data=DATA, helpers=HELPERS,
                      record=[f' mov eax,[regs+{4 * imgemu.REGS.index(name)}]' for name in ('eax', *SENTINELS)]
                             + [' mov eax,[campaign+0x14]'],
                      patches=[(HELPER, b'\xb8\x01\x00\x00\x00\xc3')])
    out = {}
    for (key, check, caller, kw), row in zip(cases, rows):
        assert row['exit'] == f'{caller}_{check}' and row['stack'] == 0, (key, row)
        answer, *registers, mode = row['values']
        assert registers == list(SENTINELS.values()) and mode == kw['mode'], (key, row)     # nothing of the caller's, nor the word
        out[key] = answer
    return out


# ---- experience: the whole credit tail ---------------------------------------------------------------------------------------------------
CREDIT, CREDITED, DISTRIBUTE, STOCK_FORMULA = 0x4e05fb, 0x4e062b, 0x4e0640, 0x57d940
MARKER, CALLS = 9999, 0x100                                         # CALLS: an unused word of a Player record, for the stub
REWARD = 13                                                         # single player: max(reward,1) x 1.1892^(level-1)
HOST, GUEST = 0x15d, 0x33ce


def credit(mode, killer, *, check=3, level=1, **kw):
    """A player's soldier kills an enemy; the stack as the credit tail leaves it (the killer's Player at [esp+0x10])."""
    return world(mode, check=check, **kw) + f''' mov byte ptr [world+0x7b9],1
 mov dword ptr [world+0x427],0
 mov dword ptr [players+{HOST + 0x3f:#x}],0
 mov dword ptr [players+{GUEST + 0x3f:#x}],0
 mov dword ptr [players+{HOST + CALLS:#x}],0
 mov dword ptr [players+{GUEST + CALLS:#x}],0
 mov dword ptr [victim],0x80c1d0
 mov dword ptr [victim+0x163],7
 mov dword ptr [victim+0xfe9],{REWARD}
 mov dword ptr [victim+0x1ac],{level}
 mov eax,offset players+{killer:#x}
 mov [esp+0x10],eax
 mov eax,offset victim
 mov ebp,offset world
 jmp {CREDIT:#x}
'''


def paid(raw, cases):
    """{key: (Host's pool, Guest's pool, Host distributions, Guest distributions)} for ``cases`` = [(key, fixture)]."""
    rows = imgemu.run(raw, [text for _, text in cases], {'credited': CREDITED}, data=DATA + 'victim: .zero 0x1100\n', helpers=HELPERS,
                      record=[f' mov eax,[players+{at:#x}]' for at in (HOST + 0x3f, GUEST + 0x3f, HOST + CALLS, GUEST + CALLS)],
                      patches=[(HELPER, b'\xb8\x01\x00\x00\x00\xc3'),
                               (STOCK_FORMULA, b'\xb8' + struct.pack('<I', MARKER) + b'\xc3'),
                               (DISTRIBUTE, b'\x83\x81' + struct.pack('<I', CALLS) + b'\x01\xc3')])   # add [ecx+CALLS],1 ; ret
    out = {}
    for (key, _), row in zip(cases, rows):
        assert row['exit'] == 'credited', (key, row)
        host, guest, *calls = row['values']
        out[key] = (*(round(struct.unpack('<f', struct.pack('<I', bits))[0]) for bits in (host, guest)), *calls)
    return out


class VisitConversation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_visit_conversation')

    def test_the_sites_were_as_expected_and_a_second_application_is_refused(self):
        for site, length in layer.HOOK_SPANS:
            at = offset(self.before, site, length)
            self.assertEqual(self.before[at:at + length], layer.OLD)
            self.assertEqual(self.after[offset(self.after, site, 1)], 0xe9)
        layer.verify(self.before)
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_only_the_two_mode_comparisons_of_the_earlier_image_change(self):
        changed = []
        for start, size, raw_at, raw_size in imgemu.sections(self.before):
            then = self.before[raw_at:raw_at + raw_size]
            at = imgemu.file_offset(self.after, start) if raw_size else 0
            now = self.after[at:at + raw_size]
            changed += [start + n for n in range(raw_size) if then[n] != now[n]] if then != now else []
        inside = [[a for a in changed if site <= a < site + length] for site, length in layer.HOOK_SPANS]
        self.assertTrue(all(inside))
        self.assertEqual(sorted(changed), sorted(sum(inside, [])))

    def test_the_callers_of_the_checks_are_these(self):
        direct, wrapped = {}, {}
        for start, size, raw_at, raw_size in imgemu.sections(self.after):
            blob = self.after[raw_at:raw_at + raw_size]
            for n in range(len(blob) - 4):
                if blob[n] in (0xe8, 0xe9):
                    target = (start + n + 5 + struct.unpack_from('<i', blob, n + 1)[0]) & 0xffffffff
                elif blob[n] == 0x0f and 0x80 <= blob[n + 1] <= 0x8f and n + 6 <= len(blob):
                    target = (start + n + 6 + struct.unpack_from('<i', blob, n + 2)[0]) & 0xffffffff
                else:
                    continue
                for context, story in layer.STORIES.items():
                    if target == story[0]:
                        direct.setdefault(context, []).append(start + n)
                    if target == story[1]:
                        wrapped.setdefault(context, []).append(start + n)
        for context, story in layer.STORIES.items():
            with self.subTest(context=context):
                self.assertEqual(direct[context], [story[1] + 0x1e])     # the wrapper alone, so the frame read is always its own
                self.assertEqual(sorted(wrapped[context]), sorted(CALLERS[context].values()))
                self.assertEqual([CALLERS[context][name] for name in ADMITTED], list(story[5]))

    def test_every_caller_in_every_mode(self):
        cases = [((check, caller, mode), check, caller, {'mode': mode})
                 for check in CALLERS for caller in CALLERS[check] for mode in (0, 1, 2, 3, 4, 5)]
        before, after = answers(self.before, cases), answers(self.after, cases)
        for check, caller, mode in before:
            with self.subTest(context=check, caller=caller, mode=mode):
                self.assertEqual(before[check, caller, mode], int(mode == 1))
                self.assertEqual(after[check, caller, mode], int(mode == 1 or mode == 3 and caller in ADMITTED))

    def test_a_refused_world_stays_refused_on_a_visit_and_in_a_mission(self):
        refused = {
            'bunker context': {'context': 1}, 'encounter context': {'context': 4}, 'no context': {'context': 0},
            'Solo Play or ordinary multiplayer': {'coop': 0}, 'another co-op word': {'coop': 2},
            'no multiplayer World': {'multiplayer': 0},
            'a foreign World': {'session_world': 'offset game'},
            "another mission's map": {'path': 'map_mission05'}, 'a special encounter map': {'path': 'map_encounter'},
            "one player's soldiers missing": {'extra': ' mov byte ptr [players+0x33d2],0\n'},
            'another client': {'extra': ' mov dword ptr [0xc1fd94],offset game\n mov dword ptr [0xb1fd94],offset game\n'},
        }
        cases = [((what, check, caller, mode), check, caller, {'mode': mode, **kw})
                 for what, kw in refused.items() for check in CALLERS for caller in ADMITTED for mode in (1, 3)]
        cases += [(('accepted', check, caller, 3), check, caller, {'mode': 3}) for check in CALLERS for caller in ADMITTED]
        for key, answer in answers(self.after, cases).items():
            with self.subTest(case=key):
                self.assertEqual(answer, int(key[0] == 'accepted'))

    def test_the_other_stories_own_maps(self):
        cases = [((story, mode), 3, 'talk_click', {'mode': mode, 'story': story, 'path': path})
                 for story, path in ((5, 'map_mission05'), (7, 'map_mission07')) for mode in (1, 3)]
        self.assertEqual(list(answers(self.after, cases).values()), [1, 1, 1, 1])


class VisitExperience(unittest.TestCase):
    """The whole credit of one kill: (Host's pool, Guest's pool, Host distributions, Guest distributions)."""

    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_visit_conversation')
        cls.cases = [((check, mode, killer, level), credit(mode, killer, check=check, level=level))
                     for check in CALLERS for mode in (1, 3) for killer in (HOST, GUEST) for level in (1, 5, 9)]
        cls.was, cls.now = paid(cls.before, cls.cases), paid(cls.after, cls.cases)

    def test_a_mission_pays_both_squads_the_single_player_amount(self):
        for check in CALLERS:
            for killer in (HOST, GUEST):
                self.assertEqual(self.now[check, 1, killer, 1], (REWARD, REWARD, 1, 1))

    def test_a_visit_paid_the_multiplayer_amount_to_the_killers_squad_alone(self):
        for check in CALLERS:
            self.assertEqual(self.was[check, 3, HOST, 1], (MARKER, 0, 1, 0))
            self.assertEqual(self.was[check, 3, GUEST, 1], (0, MARKER, 0, 1))

    def test_a_visit_now_pays_exactly_what_the_mission_pays(self):
        for check, mode, killer, level in self.now:
            with self.subTest(context=check, killer=killer, level=level, mode=mode):
                mission = self.now[check, 1, killer, level]
                self.assertEqual(self.now[check, mode, killer, level], mission)
                self.assertEqual(self.was[check, 1, killer, level], mission)      # first visits unchanged
                self.assertEqual(mission[0], mission[1])

    def test_everything_else_keeps_its_earlier_payment(self):
        others = {'Solo Play or ordinary multiplayer': {'coop': 0}, 'another co-op word': {'coop': 2},
                  'bunker context': {'context': 1}, 'encounter context': {'context': 4}, 'a foreign World': {'session_world': 'offset game'},
                  'a special encounter map': {'path': 'map_encounter'}}
        cases = [((what, check, mode), credit(mode, HOST, check=check, **kw))
                 for what, kw in others.items() for check in CALLERS for mode in (1, 3)]
        cases += [((mode, check, mode), credit(mode, HOST, check=check)) for check in CALLERS for mode in (0, 2, 4)]
        was = paid(self.before, cases)
        self.assertEqual(paid(self.after, cases), was)
        for key, value in was.items():
            if key[0] != 'encounter context':                 # encounters have their own route, which pays in the single-player way
                self.assertEqual(value, (MARKER, 0, 1, 0), key)


if __name__ == '__main__':
    unittest.main()
