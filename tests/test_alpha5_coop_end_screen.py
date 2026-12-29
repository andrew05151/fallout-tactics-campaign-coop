"""Alpha 5 Checkpoint 3 GO: the co-op Game Over presentation layer (``campaign_coop_end_screen``).

The seven hooks run on the composed image under qemu-i386 (the expansion investigation's whole-image harness), entered with
the registers and stack the stock code hands them: the end-screen constructor (single-player music, straight to CLOSE),
its paint (background only for the co-op defeat window), the death background, the co-op Warrior condition's resolution
(which reports no defeat for a Warrior whose Guest owner left: Neon M3), ``WGameMain`` slot 22's team test (the co-op defeat
decision), the "Your team has Failed!" message line and the World initialisation (which drops the previous World's Warrior
record: Neon M4).  The stock bytes each hook relies on are
proved by content, a second application is refused, and only the seven sites, the new page and the tail size fields change.
A missing toolchain or fixture fails the test (never skipped).
"""
import struct
import unittest

from tests.layer_base import before, imgemu, index, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_alpha5_state as alpha5
from tools import campaign_coop_end_screen as G
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_coop_end_screen'
GO = G.GAMEOVER
WORDS = [f' mov eax,[{GO + 4 * i:#x}]' for i in range(8)]
TEST = alpha5.BLOCK + 0x3e0              # test words (the spare tail of the state block, outside every sub-block in use)
STRING_ARG, PLAYS, FILLS, BLITS, BLIT_ARG, TEAM_ARG = (TEST + 4 * n for n in range(6))
OUT = G.OUT
CLEAR = ''.join(f' mov dword ptr [{GO + 4 * i:#x}],0\n' for i in range(8)) + ''.join(
    f' mov dword ptr [{OUT + 4 * i:#x}],0\n' for i in range(3)) + ''.join(
    f' mov dword ptr [{TEST + 4 * i:#x}],0\n' for i in range(6)) + ''.join(
    f' mov dword ptr [{G.TEAM + 4 * i:#x}],0\n' for i in range(8))
DATA = '''
surface: .long surface_vt
surface_vt: .zero 0x24
 .long fill_stub
 .long blit_stub
window: .zero 0x200
world_obj: .zero 0x800
slots: .zero 0x40
warrior: .zero 0x1200
other_world: .zero 0x800
records: .zero 0x3600
'''
HELPERS = f'''
fill_stub:
 inc dword ptr [{FILLS:#x}]
 ret 0x10
blit_stub:
 inc dword ptr [{BLITS:#x}]
 mov eax,[esp+4]
 mov [{BLIT_ARG:#x}],eax
 ret 0x10
isbad_stub:
 xor eax,eax
 ret 8
'''
# String::String records its text argument; the sound manager's play counts.  Both keep their stock calling conventions.
PATCHES = [(G.STRING, bytes.fromhex('8b542404') + b'\x89\x15' + struct.pack('<I', STRING_ARG) + bytes.fromhex('c20800')),
           (G.PLAY, b'\xff\x05' + struct.pack('<I', PLAYS) + bytes.fromhex('c20c00')),
           (G.RAND, bytes.fromhex('b807000000c3')),
           # the stock Alive predicate reduced to its hit-point test (thiscall ECX = the Actor): AL = [+0x281] > 0
           (G.ALIVE, bytes.fromhex('8b8181020000' '85c0' '0f9fc0' 'c3')),
           # the team test reduced to its recorded argument and one byte of that record (thiscall ECX = a Player record)
           (G.TEAM_ALIVE, b'\x89\x0d' + struct.pack('<I', TEAM_ARG) + bytes.fromhex('8a4110' 'c3'))]
HOST_RECORD, GUEST_RECORD = 0x15d, 38 * 0x15d
WARRIOR_INDEX, WARRIOR_GENERATION = 5, 0x22
WARRIOR_ID = WARRIOR_INDEX << 16 | WARRIOR_GENERATION
ACTOR_VTABLE = 0x80c1d0


def world_setup(world='offset world_obj', owner=1, hp=0, vtable=ACTOR_VTABLE, generation=WARRIOR_GENERATION):
    """A World whose registry slot 5 holds the Warrior Actor (the fields ``resolve_any`` and the reduced predicate read)."""
    return (f' mov dword ptr [0x7fc13c],offset isbad_stub\n mov dword ptr [{G.WORLD:#x}],{world}\n'
            ' mov dword ptr [world_obj+0x743],offset slots\n mov dword ptr [world_obj+0x747],offset slots+0x40\n'
            f' mov dword ptr [slots+{8 * WARRIOR_INDEX}],offset warrior\n mov word ptr [slots+{8 * WARRIOR_INDEX + 6}],{generation}\n'
            f' mov dword ptr [warrior],{vtable:#x}\n mov dword ptr [warrior+0x146],{WARRIOR_ID:#x}\n'
            f' mov dword ptr [warrior+0x163],{owner}\n mov dword ptr [warrior+0x281],{hp}\n')


def flags(coop, death=0, fail=0, win=0):
    return (f' mov dword ptr [{G.COOP:#x}],{coop}\n mov byte ptr [{G.DEATH:#x}],{death}\n'
            f' mov byte ptr [{G.FAIL:#x}],{fail}\n mov byte ptr [{G.WIN:#x}],{win}\n')


class Composition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)

    def test_one_page_after_the_checkpoint_3_predecessor_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image), len(self.base) + hotfix.PAGE)
        G.verify(self.base)
        with self.assertRaises(ValueError):
            G.verify(self.image)
        with self.assertRaises(ValueError):
            G._append(self.image)

    def test_only_the_seven_sites_the_page_and_the_tail_change(self):
        machine, patches = G.plan(self.base)
        self.assertEqual(len(patches), 7)
        self.assertEqual(sorted(site for site, _ in patches), sorted(site for site, _ in G.HOOK_SPANS))
        for site, new in patches:
            at = offset(self.image, site, len(new))
            self.assertEqual(self.image[at:at + len(new)], new)
            self.assertEqual(dict(G.HOOK_SPANS)[site], len(new))
        changed = [i for i in range(len(self.base)) if self.base[i] != self.image[i]]
        allowed = set()
        for site, new in patches:
            at = offset(self.image, site, len(new))
            allowed.update(range(at, at + len(new)))
        outside = [i for i in changed if i not in allowed]
        headers = min(raw_at for _, _, raw_at, raw_size in imgemu.sections(self.base) if raw_size)
        self.assertLess(len(outside), 64)            # PE header size fields only (section and image sizes, checksum)
        self.assertTrue(all(i < headers for i in outside), [hex(i) for i in outside[:8]])

    def test_each_stock_byte_it_relies_on_is_checked(self):
        for site, expected in ((G.SCREEN_SITE, G.SCREEN_BYTES), (G.MESSAGE_SITE, G.MESSAGE_BYTES), (G.INIT_SITE, G.INIT_BYTES),
                               *G.CONTEXT.items()):
            damaged = bytearray(self.base)
            damaged[offset(damaged, site, 1)] ^= 0x55
            with self.assertRaises(ValueError, msg=hex(site)):
                G.verify(bytes(damaged))

    def test_the_state_words_are_free_before_it(self):
        self.assertEqual(GO, alpha5.BLOCK + 0x360)
        alpha5.verify_free(self.base, GO, 0x20)
        alpha5.verify_free(self.base, TEST, 0x20)
        self.assertEqual(G.TEAM, alpha5.BLOCK + 0x3a0)
        alpha5.verify_free(self.base, G.TEAM, 0x20)
        self.assertEqual(OUT, alpha5.BLOCK + 0x640)                       # Neon remediation B's range: 0x640..0x6bf
        alpha5.verify_free(self.base, OUT, 0x20)

    def test_the_literal_addresses_are_the_accepted_routines(self):
        from tools import campaign_runtime_roster as roster
        from tools import campaign_warrior_condition as condition
        self.assertEqual(roster.code()[1]['resolve_any'], G.RESOLVE)
        labels = condition.code()[1]
        self.assertEqual((labels['actor_ready'], labels['return_condition']), (G.ACTOR_SITE, G.ACTOR_NEXT + 12))
        self.assertEqual(condition.ALIVE, G.ALIVE)

    def test_the_hook_spans_are_registered(self):
        spans = product.hook_spans()
        for site, length in G.HOOK_SPANS:
            self.assertIn((site, length), spans)


class Behaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through(LAYER)

    def run_cases(self, cases, exits, record=WORDS):
        return imgemu.run(self.image, [CLEAR + case for case in cases], exits, record, data=DATA, helpers=HELPERS,
                          patches=PATCHES)

    # --- the end-screen constructor ---------------------------------------------------------------------------------
    SCREEN_RECORD = WORDS[:6] + [f' mov eax,[{STRING_ARG:#x}]', f' mov eax,[{PLAYS:#x}]', ' mov eax,[regs+12]',
                                 ' mov eax,[stack_top-0x100+0x50]', ' mov eax,[stack_top-0x100+0x54]',
                                 ' mov eax,[stack_top-0x100+0x58]', ' mov eax,[regs+0]']

    def screen(self, coop, death=0, fail=0, win=0, argument=0):
        return (flags(coop, death, fail, win) + f' mov dword ptr [{GO + 0x14:#x}],0x1234\n sub esp,0x100\n'
                f' mov byte ptr [esp+0x88],{argument}\n mov dword ptr [esp+0x50],11\n mov dword ptr [esp+0x54],12\n'
                f' mov dword ptr [esp+0x58],13\n mov ebp,0x5150\n mov ebx,0x77\n mov ecx,0x9999\n jmp {G.SCREEN_SITE:#x}')

    def test_a_co_op_death_plays_the_single_player_music_and_shows_only_close(self):
        rows = self.run_cases([self.screen(1, death=1), self.screen(1, fail=1), self.screen(1, death=1, fail=1)],
                              {'close': G.CLOSE_BUTTON, 'stock': G.SCREEN_NEXT}, self.SCREEN_RECORD)
        for row, kind, music in zip(rows, (1, 2, 1), (G.DEATH_MUSIC, G.FAIL_MUSIC, G.DEATH_MUSIC)):
            shown, last, window, _, _, world = row['values'][:6]
            text, plays, ebx, list0, list1, list2 = row['values'][6:12]
            self.assertEqual(row['exit'], 'close')
            self.assertEqual(row['stack'], 0x100)
            self.assertEqual((shown, last, window, world), (1, kind, 0x5150, 0))
            self.assertEqual((text, plays), (music, 1))
            self.assertEqual((ebx, list0, list1, list2), (0, 0, 0, 0))

    def test_victory_pvp_and_an_undecided_end_keep_the_stock_screen(self):
        rows = self.run_cases([self.screen(0, death=1), self.screen(1, death=1, argument=1), self.screen(1, death=1, win=1),
                               self.screen(1)],
                              {'close': G.CLOSE_BUTTON, 'stock': G.SCREEN_NEXT}, self.SCREEN_RECORD)
        for row, argument in zip(rows, (0, 1, 0, 0)):
            self.assertEqual(row['exit'], 'stock')
            self.assertEqual(row['stack'], 0x100)
            self.assertEqual(row['values'][0], 0)                   # nothing shown
            self.assertEqual(row['values'][2], 0)                   # no co-op defeat window
            self.assertEqual(row['values'][7], 0)                   # no music
            self.assertEqual(row['values'][8:12], [0x77, 11, 12, 13])
            self.assertEqual(row['values'][12] & 0xff, argument)    # AL = the win argument (the stock instruction)

    # --- its paint ------------------------------------------------------------------------------------------------------
    PAINT_RECORD = [f' mov eax,[{BLITS:#x}]', f' mov eax,[{FILLS:#x}]', f' mov eax,[{BLIT_ARG:#x}]', ' mov eax,[regs+0]']

    def paint(self, own, bitmap):
        own_window = ' mov dword ptr [{0:#x}],offset window\n'.format(GO + 8) if own else ''
        return (own_window + f' mov dword ptr [window+0xfa],{bitmap}\n push offset surface\n push offset {{back}}\n'
                f' mov ecx,offset window\n jmp {G.PAINT_SITE:#x}')

    def test_the_co_op_defeat_window_draws_its_background_only(self):
        rows = self.run_cases([self.paint(True, 0x4440), self.paint(True, 0), self.paint(False, 0x4440)],
                              {'stock': G.PAINT_NEXT}, self.PAINT_RECORD)
        self.assertEqual((rows[0]['exit'], rows[0]['stack']), ('returned', 0))
        self.assertEqual(rows[0]['values'][:3], [1, 0, 0x4440])     # one background blit, no translucent fill
        self.assertEqual((rows[1]['exit'], rows[1]['stack']), ('returned', 0))
        self.assertEqual(rows[1]['values'][:2], [0, 0])
        self.assertEqual(rows[2]['exit'], 'stock')                  # any other window: the stock paint, EAX = its bitmap
        self.assertEqual(rows[2]['values'][3], 0x4440)

    # --- the death background -------------------------------------------------------------------------------------------
    def test_a_co_op_death_takes_the_single_player_background(self):
        locale = f' mov dword ptr [{G.LOCALE:#x}],0x2468\n'
        rows = self.run_cases([flags(1) + locale + f' jmp {G.RANDOM_SITE:#x}', flags(0) + locale + f' jmp {G.RANDOM_SITE:#x}'],
                              {'pick': G.DEATH_PICK, 'random': G.RANDOM_NEXT},
                              [' mov eax,[stack_top-4]', ' mov eax,[regs+0]'])
        self.assertEqual((rows[0]['exit'], rows[0]['stack'], rows[0]['values'][0]), ('pick', 4, 0x2468))
        self.assertEqual((rows[1]['exit'], rows[1]['stack'], rows[1]['values']), ('random', 4, [0, 7]))

    # --- the Warrior condition's resolution and slot 22 -----------------------------------------------------------------
    def seen(self, coop, hp):
        return (flags(coop) + world_setup(hp=hp) + f' mov ecx,offset warrior\n mov edi,{WARRIOR_ID:#x}\n mov ebp,offset world_obj\n'
                f' jmp {G.ACTOR_SITE:#x}')

    def test_the_condition_records_the_warrior_it_resolved_and_runs_the_alive_predicate(self):
        rows = self.run_cases([self.seen(1, 40), self.seen(1, 0), self.seen(0, 40)], {'next': G.ACTOR_NEXT},
                              WORDS[3:6] + [' mov eax,[regs+0]', ' mov eax,offset world_obj'])
        for row in rows:
            self.assertEqual((row['exit'], row['stack']), ('next', 0))
        world = rows[0]['values'][4]
        self.assertEqual(rows[0]['values'][:3], [1, WARRIOR_ID, world])     # alive: recorded all the same
        self.assertEqual(rows[0]['values'][3] & 0xff, 1)
        self.assertEqual(rows[1]['values'][:3], [1, WARRIOR_ID, world])
        self.assertEqual(rows[1]['values'][3] & 0xff, 0)
        self.assertEqual(rows[2]['values'][:3], [0, 0, 0])                  # single player / PvP: nothing recorded
        self.assertEqual(rows[2]['values'][3] & 0xff, 1)

    # --- slot 22's team test ----------------------------------------------------------------------------------------
    @staticmethod
    def records(local=GUEST_RECORD, host_alive=1, local_alive=0, count=39, array='offset records', vtable=0x80942c):
        """The World's Player records (Host index 1, Guest index 38; the reduced team test reads byte +0x10), then the stock
        registers at 0x476cc4: EDI the local record, the others sentinels."""
        return (f' mov dword ptr [world_obj+0x733],{array}\n mov dword ptr [world_obj+0x737],offset records+{count * 0x15d:#x}\n'
                f' mov dword ptr [records+{HOST_RECORD:#x}],{vtable:#x}\n mov dword ptr [records+{GUEST_RECORD:#x}],0x80942c\n'
                f' mov byte ptr [records+{HOST_RECORD + 0x10:#x}],{host_alive}\n'
                f' mov byte ptr [records+{GUEST_RECORD + 0x10:#x}],{local_alive}\n'
                f' mov edi,offset records+{local:#x}\n mov eax,0x3131\n mov edx,0x4444\n mov ebx,0x5555\n'
                f' mov esi,0x6666\n mov ebp,0x7777\n jmp {G.TEAM_SITE:#x}')

    def team(self, coop, world='offset world_obj', **records):
        return flags(coop) + f' mov dword ptr [{G.WORLD:#x}],{world}\n' + self.records(**records)

    def decide(self, coop, *, seen_world='offset world_obj', seen_id=WARRIOR_ID, host_alive=1, local=GUEST_RECORD,
               local_alive=1, **actor):
        """A co-op Warrior recorded by the condition (full ID and World) and the Actor in the registry, plus the records."""
        return (flags(coop) + world_setup(**actor) + f' mov dword ptr [{GO + 0x10:#x}],{seen_id:#x}\n'
                f' mov dword ptr [{GO + 0x14:#x}],{seen_world}\n'
                + self.records(local=local, host_alive=host_alive, local_alive=local_alive))

    # AL, the record tested, the four GAMEOVER_TEAM words (record relative), then EDX EBX EBP ESI and EDI (relative)
    TEAM_RECORD = [' movzx eax,byte ptr [regs+0]', f' mov eax,[{TEAM_ARG:#x}]\n test eax,eax\n jz 1f\n sub eax,offset records\n1:',
                   f' mov eax,[{G.TEAM:#x}]',
                   f' mov eax,[{G.TEAM + 4:#x}]\n test eax,eax\n jz 1f\n sub eax,offset records\n1:',
                   f' mov eax,[{G.TEAM + 8:#x}]', f' movzx eax,byte ptr [{G.TEAM + 0xc:#x}]',
                   ' mov eax,[regs+8]', ' mov eax,[regs+12]', ' mov eax,[regs+20]', ' mov eax,[regs+24]',
                   ' mov eax,[regs+28]\n sub eax,offset records']

    def check_kept(self, row, local=GUEST_RECORD):
        self.assertEqual((row['exit'], row['stack']), ('next', 0))
        self.assertEqual(row['values'][6:11], [0x4444, 0x5555, 0x7777, 0x6666, local])

    def test_a_co_op_session_tests_the_hosts_team_on_both_games(self):
        rows = self.run_cases([self.team(1, host_alive=1, local_alive=0),        # Guest whose own squad is lost (Charon)
                               self.team(1, host_alive=0, local_alive=1),        # Guest, the Host's team gone (fresh M1)
                               self.team(1, local=HOST_RECORD, host_alive=0),    # the Host: its own record, as before
                               self.team(1, local=HOST_RECORD, host_alive=1)],
                              {'next': G.TEAM_NEXT}, self.TEAM_RECORD)
        for row, alive, local in zip(rows, (1, 0, 0, 1), (GUEST_RECORD, GUEST_RECORD, HOST_RECORD, HOST_RECORD)):
            self.check_kept(row, local)
            self.assertEqual(row['values'][:6], [alive, HOST_RECORD, 1, HOST_RECORD, 0, alive])

    def test_a_record_that_does_not_validate_and_single_player_keep_the_local_team(self):
        cases = [self.team(1, world=0), self.team(1, array=0), self.team(1, count=1), self.team(1, vtable=0x80db28),
                 self.team(0, host_alive=1, local_alive=0)]
        rows = self.run_cases(cases, {'next': G.TEAM_NEXT}, self.TEAM_RECORD)
        for n, row in enumerate(rows):
            self.check_kept(row)
            words = [0, GUEST_RECORD, 0, 0, 1, 0] if n < 4 else [0, GUEST_RECORD, 0, 0, 0, 0]
            self.assertEqual(row['values'][:6], words, n)

    DECIDE_RECORD = TEAM_RECORD + [f' mov eax,[{G.TEAM + 0x10:#x}]', f' mov eax,[{G.TEAM + 0x14:#x}]', WORDS[6]]

    def test_a_co_op_warrior_recorded_in_this_world_decides_alone(self):
        # AL 0 = death, 1 = fail; the team test is not run (TEAM_ARG 0) and its counters stay 0.
        cases = [(self.decide(1, hp=0), 0, 2),                          # the Warrior dead, the Host's team alive: death
                 (self.decide(1, hp=0, owner=38), 0, 2),                # the Warrior on the Guest's squad, dead: death
                 (self.decide(1, hp=-3), 0, 2),
                 (self.decide(1, hp=25, owner=38, host_alive=0), 1, 1),  # Sol cp3d 1: Guest's living Warrior, Host squad lost
                 (self.decide(1, hp=25, host_alive=1), 1, 1),           # an authored failure, the Warrior alive (Coldwater)
                 (self.decide(1, hp=25, local=HOST_RECORD, host_alive=0), 1, 1)]   # the same on the Host
        rows = self.run_cases([c for c, _, _ in cases], {'next': G.TEAM_NEXT}, self.DECIDE_RECORD)
        for n, (row, (_, al, state)) in enumerate(zip(rows, cases)):
            self.check_kept(row, HOST_RECORD if n == 5 else GUEST_RECORD)
            values = row['values']
            self.assertEqual(values[0], al, n)
            self.assertEqual(values[1:6], [0, 0, 0, 0, 0], n)                    # no team test, no team counters
            self.assertEqual(values[11:14], [1, state, 1 if state == 2 else 0], n)

    def test_without_a_usable_warrior_record_the_hosts_team_decides(self):
        cases = [self.decide(1, hp=0, seen_world='offset other_world', host_alive=0),   # recorded in another World
                 self.decide(1, hp=0, seen_world=0, host_alive=0),                     # nothing recorded (fresh New Campaign)
                 self.decide(1, hp=0, generation=WARRIOR_GENERATION + 1, host_alive=0),  # the slot now holds another entity
                 self.decide(1, hp=0, vtable=0x80db28, host_alive=0),                  # not an Actor
                 self.decide(1, hp=0, owner=2, host_alive=0),                          # not the shared squad
                 self.decide(1, hp=0, seen_id=WARRIOR_ID + 0x10000, host_alive=0),     # another full ID
                 self.decide(1, hp=25, seen_world=0, host_alive=1, local_alive=0)]     # Charon: the Guest's squad lost
        rows = self.run_cases(cases, {'next': G.TEAM_NEXT}, self.DECIDE_RECORD)
        for n, row in enumerate(rows):
            self.check_kept(row)
            alive = 1 if n == 6 else 0
            self.assertEqual(row['values'][:6], [alive, HOST_RECORD, 1, HOST_RECORD, 0, alive], n)
            self.assertEqual(row['values'][11:14], [0, 0, 0], n)

    def test_single_player_and_no_world_keep_the_local_team(self):
        cases = [self.decide(0, hp=0, host_alive=0, local_alive=1),     # single player / PvP: stock, the Warrior not consulted
                 self.decide(1, hp=0, world=0, host_alive=0, local_alive=1)]   # no World: no Warrior, the local record
        rows = self.run_cases(cases, {'next': G.TEAM_NEXT}, self.DECIDE_RECORD)
        for n, row in enumerate(rows):
            self.check_kept(row)
            self.assertEqual(row['values'][:2], [1, GUEST_RECORD], n)
            self.assertEqual(row['values'][2:6], [0, 0, 0, 0] if n == 0 else [0, 0, 1, 1], n)
            self.assertEqual(row['values'][11:14], [0, 0, 0], n)

    # --- Neon M4: a new World forgets the previous World's Warrior record -------------------------------------------------
    def init(self, stale_id=WARRIOR_ID, stale_world='offset world_obj', coop=1):
        """The World initialisation reaches its store of the multiplayer byte (ESI = the World, EBX = 0, EAX = -1, flags set)."""
        return (flags(coop) + f' mov dword ptr [{GO + 0x10:#x}],{stale_id:#x}\n mov dword ptr [{GO + 0x14:#x}],{stale_world}\n'
                ' mov byte ptr [world_obj+0x7c9],1\n mov esi,offset world_obj\n xor ebx,ebx\n or eax,-1\n'
                f' mov ecx,0x1111\n mov edx,0x2222\n mov edi,0x3333\n mov ebp,0x4444\n stc\n jmp {G.INIT_SITE:#x}')

    INIT_RECORD = [WORDS[4], WORDS[5], f' mov eax,[{OUT:#x}]', f' mov eax,[{OUT + 4:#x}]', ' mov al,[world_obj+0x7c9]\n movzx eax,al',
                   ' mov eax,[regs+0]', ' mov eax,[regs+12]', ' mov eax,[regs+24]', ' mov eax,[regs+4]', ' mov eax,[regs+8]',
                   ' mov eax,[regs+28]', ' mov eax,[regs+20]', ' mov eax,[kept_flags]\n and eax,1']

    def test_a_world_initialisation_drops_the_previous_worlds_warrior_record(self):
        rows = self.run_cases([self.init(), self.init(stale_id=0, stale_world=0), self.init(coop=0)],
                              {'next': G.INIT_NEXT}, self.INIT_RECORD)
        for n, row in enumerate(rows):
            self.assertEqual((row['exit'], row['stack']), ('next', 0))
            values = row['values']
            self.assertEqual(values[:2], [0, 0], n)                          # the full ID and the World are gone
            self.assertEqual(values[2], 1, n)                                # one initialisation seen
            self.assertEqual(values[3], 0 if n == 1 else 1, n)               # of which one dropped a record
            self.assertEqual(values[4], 0, n)                                # the displaced store ran: [World+0x7c9] = BL = 0
            self.assertEqual(values[5:7], [0xffffffff, 0], n)                # EAX and EBX as the stock code has them
            self.assertEqual(values[12], 1, n)                               # the carry flag set by the caller is kept

    def test_a_world_initialisation_hands_every_register_on(self):
        row = self.run_cases([self.init()], {'next': G.INIT_NEXT}, [' mov eax,[regs+0]', ' mov eax,[regs+4]', ' mov eax,[regs+8]',
                                                                     ' mov eax,[regs+12]', ' mov eax,[regs+20]', ' mov eax,[regs+24]',
                                                                     ' mov eax,[regs+28]', ' mov eax,offset world_obj'])[0]
        eax, ecx, edx, ebx, ebp, esi, edi, world = row['values']
        self.assertEqual((eax, ecx, edx, ebx, ebp, edi), (0xffffffff, 0x1111, 0x2222, 0, 0x4444, 0x3333))
        self.assertEqual(esi, world)

    def test_the_stale_warrior_record_no_longer_decides_the_next_worlds_defeat(self):
        """Neon test 3: the previous mission's Warrior record (full ID and World) names the address the next World reuses, where an unrelated
        dead Actor of the same full ID is on the Guest's squad and the Host's team is alive.  Without the World initialisation in between
        (the baseline behaviour) slot 22 decides death from that stale Actor; with it the Host's team decides (fail)."""
        patch_init = (f' mov byte ptr [{G.INIT_NEXT:#x}],0xe9\n mov eax,offset after_init\n sub eax,{G.INIT_NEXT + 5:#x}\n'
                      f' mov [{G.INIT_NEXT + 1:#x}],eax\n')
        stale = (flags(1) + world_setup(hp=0, owner=38) + f' mov dword ptr [{GO + 0x10:#x}],{WARRIOR_ID:#x}\n'
                 f' mov dword ptr [{GO + 0x14:#x}],offset world_obj\n')
        after = self.records(local=GUEST_RECORD, host_alive=1, local_alive=0)
        helpers = HELPERS + 'after_init:\n' + after + '\n'
        control = stale + self.records(local=GUEST_RECORD, host_alive=1, local_alive=0)        # no initialisation: the baseline
        fixed = stale + patch_init + ' mov esi,offset world_obj\n xor ebx,ebx\n or eax,-1\n jmp {0:#x}'.format(G.INIT_SITE)
        rows = imgemu.run(self.image, [CLEAR + control, CLEAR + fixed], {'next': G.TEAM_NEXT},
                          self.TEAM_RECORD + [f' mov eax,[{G.TEAM + 0x10:#x}]', WORDS[4], WORDS[5]], data=DATA, helpers=helpers,
                          patches=PATCHES)
        baseline, now = rows
        self.assertEqual((baseline['exit'], baseline['values'][0], baseline['values'][11]), ('next', 0, 1))   # stale: the Warrior decides death
        self.assertEqual(baseline['values'][2], 0)                                                         # the Host's team was never asked
        self.assertEqual((now['exit'], now['values'][0], now['values'][11]), ('next', 1, 0))               # the Host's alive team decides fail
        self.assertEqual(now['values'][2:4], [1, HOST_RECORD])                                              # the Host's team test ran on its record
        self.assertEqual(now['values'][12:14], [0, 0])                                                      # the record is gone

    # --- Neon M3: a Warrior whose Guest owner left is not a defeat -------------------------------------------------------
    PLAYER_VTABLE = 0x80942c

    def left(self, coop, hp, owner=38, active=0, vtable=PLAYER_VTABLE, count=39, array='offset records'):
        """The condition has resolved the Warrior (ECX the Actor, EDI its full ID, EBP the World) and the Guest's record is as given."""
        return (flags(coop) + world_setup(hp=hp, owner=owner)
                + f' mov dword ptr [world_obj+0x733],{array}\n mov dword ptr [world_obj+0x737],offset records+{count * 0x15d:#x}\n'
                + f' mov dword ptr [records+{GUEST_RECORD:#x}],{vtable:#x}\n mov byte ptr [records+{GUEST_RECORD + 4:#x}],{active}\n'
                + f' mov ecx,offset warrior\n mov edi,{WARRIOR_ID:#x}\n mov ebp,offset world_obj\n jmp {G.ACTOR_SITE:#x}')

    LEFT_RECORD = [' mov eax,[regs+0]\n and eax,0xff', f' mov eax,[{OUT + 8:#x}]', WORDS[3], WORDS[4]]

    def test_a_dead_warrior_whose_guest_owner_left_is_not_reported_as_a_defeat(self):
        # AL is the Alive result the condition inverts: 1 = no defeat.  Columns: (AL, suppressed count).
        cases = [(self.left(1, hp=0), 1, 1),                                # Guest-owned, dead, the Guest left: no defeat
                 (self.left(1, hp=-4), 1, 1),
                 (self.left(1, hp=0, active=1), 0, 0),                      # the Guest still in the game: a real loss, as before
                 (self.left(1, hp=0, owner=1), 0, 0),                       # the Host's own Warrior: a real loss whatever the Guest did
                 (self.left(1, hp=0, owner=1, active=1), 0, 0),
                 (self.left(1, hp=25), 1, 0),                               # alive: nothing to change
                 (self.left(0, hp=0), 0, 0),                                # single player / PvP: stock
                 (self.left(1, hp=0, vtable=0x80db28), 0, 0),               # not a Player record: stock result
                 (self.left(1, hp=0, count=38), 0, 0),                      # the array does not reach the Guest's record
                 (self.left(1, hp=0, array=0), 0, 0)]                       # no record array
        rows = self.run_cases([c for c, _, _ in cases], {'next': G.ACTOR_NEXT}, self.LEFT_RECORD)
        for n, (row, (_, al, suppressed)) in enumerate(zip(rows, cases)):
            self.assertEqual((row['exit'], row['stack']), ('next', 0), n)
            self.assertEqual(row['values'][0], al, n)
            self.assertEqual(row['values'][1], suppressed, n)
            self.assertEqual(row['values'][2], 0 if n == 6 else 1, n)        # the record was made as before (co-op only)

    def test_the_warrior_record_is_still_made_for_a_departed_guests_warrior(self):
        row = self.run_cases([self.left(1, hp=0)], {'next': G.ACTOR_NEXT}, WORDS[3:6])[0]
        self.assertEqual(row['values'][:3], [1, WARRIOR_ID, row['values'][2]])
        self.assertNotEqual(row['values'][2], 0)

    # --- the message line -----------------------------------------------------------------------------------------------
    def test_a_co_op_session_does_not_post_your_team_has_failed(self):
        case = ' push 0\n push 0x6060\n mov ecx,0x8080\n jmp {0:#x}'.format(G.MESSAGE_SITE)
        rows = self.run_cases([flags(1) + case, flags(0) + case], {'next': G.MESSAGE_NEXT, 'post': G.POST},
                              [WORDS[7], ' mov eax,[stack_top-8]', ' mov eax,[stack_top-12]', ' mov eax,[regs+4]'])
        self.assertEqual((rows[0]['exit'], rows[0]['stack'], rows[0]['values'][0]), ('next', 0, 1))
        self.assertEqual((rows[1]['exit'], rows[1]['stack'], rows[1]['values'][0]), ('post', 12, 0))
        page = hotfix.next_page_address(before(LAYER))
        text, back, ecx = rows[1]['values'][1:]
        self.assertEqual((text, ecx), (0x6060, 0x8080))         # the caller's String and World are handed on unchanged
        self.assertTrue(page <= back < page + hotfix.PAGE)


if __name__ == '__main__':
    unittest.main()
