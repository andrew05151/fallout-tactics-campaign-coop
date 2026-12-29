"""M16-M20 stream C: the automatic departure of the two direct mission changes (``campaign_direct_departure``).

The map tick page runs on the composed Hotfix 1 image under qemu-i386 against a model campaign manager (three locations), the map objects
the autosave scope reads and the autosave's lease frame; the stock own-marker entry ``0x6ba580`` and the campaign's completed-list test
``0x6a85d0`` are replaced by recording stubs, and so are the game's three file calls (``CreateFileA``, ``ReadFile``, ``CloseHandle``) that read the
launcher's publication receipt (Sol review 1, F5).  A missing toolchain fails the test (never skipped).
"""
import struct
import unittest

from tests.layer_base import imgemu, through
from tools import campaign_alpha5_state as alpha5
from tools import campaign_direct_departure as X
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_departure as story_departure
from tools import campaign_story_table as stories
from tools.campaign_session_lifecycle import offset

BASE = 'campaign_skill_check_crit'
TEST = alpha5.BLOCK + 0x3e0
ENTRIES, ENTRY_ECX, ENTRY_ARG = TEST, TEST + 4, TEST + 8
FILES = TEST + 0x20                                       # BLOCK + 0x400 (spare): +0 opens, +4 reads, +8 mode (0 no file), +12 closes, +16..+28 access, share, disposition, read size
LOC = 0x2f
SRC, DST, OTHER = 0, 1, 2
PATHS = {SRC: X.PAIRS[0][0], DST: X.PAIRS[0][1], OTHER: 'mission_name_12'}
COORDS = {SRC: (700, 1400), DST: (800, 1500), OTHER: (50, 60)}
FRAME_WORLD, FRAME_GAME, FRAME_CLIENT, FRAME_MANAGER, FRAME_TICK = 0x6000, 0x7000, 0x5000, 0x8000, 0x99


def wide(label, text):
    return f' .long {len(text)}\n{label}: .byte {X.wide(text)}\n .balign 4\n'


DATA = '''
now: .long 0
camp: .zero 0x400
game: .zero 0x300
client: .zero 0x300
mapobj: .long 0x82d2a8
 .zero 0x200
child: .long 0x82db04
 .zero 0x200
world: .zero 0x10
locs: .zero 0x100
rdata: .zero 128
rlen: .long 0
pathbuf: .zero 64
''' + ''.join(wide(f'path_{k}', PATHS[k]) for k in PATHS) + wide('path_calculator', X.PAIRS[1][1])
HELPERS = '''
isbad_stub:
 xor eax,eax
 ret 8
tick_stub:
 mov eax,[now]
 ret
cf_stub:
 inc dword ptr [%(f)#x]
 mov eax,[esp+8]
 mov [%(f)#x+16],eax
 mov eax,[esp+12]
 mov [%(f)#x+20],eax
 mov eax,[esp+20]
 mov [%(f)#x+24],eax
 push esi
 push edi
 push ecx
 mov esi,[esp+16]
 mov edi,offset pathbuf
 mov ecx,12
 rep movsd
 pop ecx
 pop edi
 pop esi
 cmp dword ptr [%(f)#x+8],0
 je cf_none
 mov eax,0x4242
 ret 28
cf_none:
 mov eax,-1
 ret 28
rf_stub:
 inc dword ptr [%(f)#x+4]
 mov eax,[esp+12]
 mov [%(f)#x+28],eax
 push esi
 push edi
 push ecx
 mov edi,[esp+20]
 mov esi,offset rdata
 mov ecx,[rlen]
 cmp ecx,[esp+24]
 jbe rf_clamped
 mov ecx,[esp+24]
rf_clamped:
 mov eax,[esp+28]
 mov [eax],ecx
 rep movsb
 pop ecx
 pop edi
 pop esi
 mov eax,1
 ret 20
ch_stub:
 inc dword ptr [%(f)#x+12]
 mov eax,1
 ret 4
''' % dict(f=FILES)
SLOTS = ((0x7fc118, 'cf_stub'), (0x7fc0e4, 'rf_stub'), (0x7fc178, 'ch_stub'))
PATCHES = [
    (X.ENTER, b'\xff\x05' + struct.pack('<I', ENTRIES) + b'\x89\x0d' + struct.pack('<I', ENTRY_ECX) + bytes.fromhex('8b442404')
     + b'\xa3' + struct.pack('<I', ENTRY_ARG) + bytes.fromhex('c20400')),
    (X.COMPLETED, bytes.fromhex('8b442404' '8a4010' 'c20400')),          # AL = the flag byte at location + 0x2c (name String at +0x1c)
]
RECORD = [f' mov eax,[{X.D + 4 * i:#x}]' for i in range(8)] + [f' mov eax,[{ENTRIES:#x}]', f' mov eax,[{ENTRY_ECX:#x}]',
          f' mov eax,[{ENTRY_ARG:#x}]', ' mov eax,[camp+0xa5]', ' mov eax,[camp+0xa9]', f' mov eax,[{X.D + 40:#x}]']
RECORD += [f' mov eax,[{X.D + 48 + 4 * i:#x}]' for i in range(4)] + [f' mov eax,[{FILES + 4 * i:#x}]' for i in range(8)] + [
    f' mov eax,[pathbuf+{4 * i}]' for i in range(12)]
NAMES = ('state', 'world', 'since', 'steps', 'target', 'attempts', 'closed', 'gave_up', 'entries', 'entry_ecx', 'entry_arg', 'x', 'z', 'tx',
         'polled', 'party_x', 'party_z', 'reads', 'opens', 'file_reads', 'mode', 'closes', 'access', 'share', 'disposition', 'size') + tuple(f'p{i}' for i in range(12))
FLOAT_800, FLOAT_700 = struct.unpack('<I', struct.pack('<f', 800.0))[0], struct.unpack('<I', struct.pack('<f', 700.0))[0]


def setup(*, coop=1, context=3, host=1, source_done=1, target_done=0, target_state=2, at='source', state=3, frame_ok=1, busy=0, now=0,
          positioned=0, since=0, world=0x1234, popup=0, magic_ok=1, bound=None, receipt='ok', moved=False, poll_ago=None, travelling=0, story=24, second=False):
    lines = [f' mov dword ptr [{X.COOP:#x}],{coop}', f' mov dword ptr [{X.CONTEXT:#x}],{context}',
             f' mov dword ptr [{X.STORY:#x}],{story}', f' mov dword ptr [{X.A:#x}],2', f' mov dword ptr [{X.A + 4:#x}],1',
             f' mov dword ptr [{X.A + 12:#x}],offset mapobj', f' mov dword ptr [{X.A + 16:#x}],offset child',
             ' mov dword ptr [child+0x14],offset mapobj',
             f' mov dword ptr [{X.GAME:#x}],offset game', ' mov dword ptr [game+0xfe],offset client',
             f' mov dword ptr [client+0x248],{host}', f' mov byte ptr [client+0x10b],{1 if host else 38}',
             f' mov dword ptr [{X.WORLD:#x}],{world}', f' mov dword ptr [{X.CAMPAIGN:#x}],offset camp',
             f' mov dword ptr [{X.POPUP:#x}],{popup}', f' mov dword ptr [now],{now}',
             f' mov dword ptr [{X.GET_TICK:#x}],offset tick_stub', ' mov dword ptr [0x7fc13c],offset isbad_stub',
             ' mov dword ptr [camp+0x1cd],offset locs', f' mov dword ptr [camp+0x1d1],offset locs+{3 * LOC}',
             ' mov byte ptr [mapobj+0x102],%d' % busy, ' mov byte ptr [child+0x101],%d' % travelling, ' mov dword ptr [child+0x11a],0']
    lines += [f' mov dword ptr [{slot:#x}],offset {stub}' for slot, stub in SLOTS] + [f' mov dword ptr [{FILES + 4 * i:#x}],0' for i in range(8)]
    lines.append(f' mov dword ptr [{FILES + 8:#x}],{0 if receipt == "none" else 1}')
    done = {SRC: source_done, DST: target_done, OTHER: 0}
    state_of = {SRC: 2, DST: target_state, OTHER: 1}
    for k in (SRC, DST, OTHER):
        x, z = COORDS[k]
        lines += [f' mov dword ptr [locs+{k * LOC + 4}],{x}', f' mov dword ptr [locs+{k * LOC + 8}],{z}',
                  f' mov dword ptr [locs+{k * LOC + 0x1c}],offset path_{k}', f' mov dword ptr [locs+{k * LOC + 0x24}],{state_of[k]}',
                  f' mov byte ptr [locs+{k * LOC + 0x2c}],{done[k]}']
    if second:                                                   # the other pair: Vault 0 -> the Calculator
        lines += [f' mov dword ptr [locs+{SRC * LOC + 0x1c}],offset path_{DST}', f' mov dword ptr [locs+{DST * LOC + 0x1c}],offset path_calculator']
    px, pz = COORDS[DST if at == 'target' else SRC]
    lines += [f' mov dword ptr [camp+0xa5],{struct.unpack("<I", struct.pack("<f", px))[0]:#x}',
              f' mov dword ptr [camp+0xa9],{struct.unpack("<I", struct.pack("<f", pz))[0]:#x}']
    lines += [f' mov dword ptr [{X.D + 4 * i:#x}],0' for i in range(16)]
    lines += [f' mov dword ptr [{TEST + 4 * i:#x}],0' for i in range(3)]
    if positioned:
        lines += [f' mov dword ptr [{X.D:#x}],1', f' mov dword ptr [{X.D + 4:#x}],{world if bound is None else bound}', f' mov dword ptr [{X.D + 8:#x}],{since}',
                  f' mov dword ptr [{X.D + 16:#x}],offset locs+{DST * LOC}',
                  f' mov dword ptr [{X.D + 48:#x}],{0 if poll_ago is None else now - poll_ago}',
                  f' mov dword ptr [{X.D + 52:#x}],{FLOAT_700 + (7 if moved else 0):#x}', f' mov dword ptr [{X.D + 56:#x}],{struct.unpack("<I", struct.pack("<f", 1400.0))[0]:#x}']
    a, b = X.MAGIC if magic_ok else (0, 0)
    lines += [f' mov dword ptr [{X.C:#x}],{state}', f' mov dword ptr [{X.SAVED:#x}],{a:#x}', f' mov dword ptr [{X.SAVED + 4:#x}],{b:#x}',
              f' mov dword ptr [{X.SAVED + 20:#x}],{context}']
    fields = ((4, FRAME_WORLD), (8, FRAME_GAME), (12, FRAME_CLIENT), (64, FRAME_MANAGER), (20, FRAME_TICK))
    for off, value in fields:
        lines.append(f' mov dword ptr [{X.B + off:#x}],{value}')
    live = {4: world, 8: 0, 12: FRAME_CLIENT, 64: FRAME_MANAGER, 20: FRAME_TICK}
    saved = {24: world if frame_ok else world + 1, 28: 0, 32: FRAME_CLIENT, 36: FRAME_MANAGER, 40: FRAME_TICK}
    lines.append(f' mov dword ptr [{X.B + 4:#x}],{world}')
    lines.append(f' mov dword ptr [{X.B + 8:#x}],offset game')
    lines += [f' mov dword ptr [{X.SAVED + k:#x}],{v}' for k, v in saved.items() if k != 28]
    lines.append(f' mov dword ptr [{X.SAVED + 28:#x}],offset game')
    # the receipt file the stubs serve: the live lease frame, or a variation of it
    lines += [f' mov esi,{X.SAVED:#x}', ' mov edi,offset rdata', ' mov ecx,16', ' cld', ' rep movsd']
    if receipt == 'other':
        lines.append(' xor byte ptr [rdata+63],1')              # the last byte of the frame (its epoch stamp): another request
    if receipt == 'other_mission':
        lines.append(' xor dword ptr [rdata+24],1')             # the World word: another source mission's lease
    lines.append(' mov dword ptr [rlen],%d' % {'short': 63, 'long': 65, 'empty': 0}.get(receipt, 64))
    lines.append(' mov eax,offset child\n mov ecx,eax\n jmp %#x' % X.TICK)
    return '\n'.join(lines)


class Driver(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = through(BASE)
        cls.image = X._append(cls.base)
        cls.prior = hotfix.jump_target(cls.base, X.TICK)

    def run_cases(self, *cases):
        rows = imgemu.run(self.image, list(cases), {'prior': self.prior}, RECORD, data=DATA, helpers=HELPERS, patches=PATCHES)
        for row in rows:
            self.assertEqual(row['exit'], 'prior')
            self.assertEqual(row['stack'], 0)
        return [dict(zip(NAMES, row['values'])) for row in rows]

    def test_one_page_and_the_tick_site_only(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        with self.assertRaises(ValueError):
            X._append(self.image)                                         # the state words are referenced now: a second application is refused
        self.assertEqual(hotfix.jump_target(self.image, X.TICK) & ~0xfff, hotfix.next_page_address(self.base))   # the tick now enters the new page
        site = offset(self.base, X.TICK, 5)
        changed = [i for i in range(len(self.base)) if self.base[i] != self.image[i]]
        self.assertEqual([i for i in changed if i >= 0x1000 and not site <= i < site + 5], [])
        self.assertEqual(X.HOOK_SPANS, ((0x6ba780, 5),))

    def test_it_arms_once_and_nothing_moves_or_enters_before_the_save_has_ended(self):
        first, second, waiting = self.run_cases(setup(), setup(positioned=1, state=1), setup(state=1))
        self.assertEqual((first['state'], first['steps'], first['entries']), (1, 1, 0))
        self.assertEqual(struct.unpack('<2f', struct.pack('<2I', first['x'], first['z'])), (700.0, 1400.0))     # the party has not moved
        self.assertEqual((second['state'], second['entries'], second['attempts']), (1, 0, 0))
        self.assertEqual((waiting['state'], waiting['entries']), (1, 0))

    def test_it_moves_the_party_and_enters_once_after_the_save_succeeded(self):
        row, = self.run_cases(setup(positioned=1, state=3, now=1000, since=500))
        self.assertEqual((row['state'], row['entries'], row['attempts']), (2, 1, 1))
        self.assertEqual(row['entry_arg'], X.D + 32)
        self.assertEqual(struct.unpack('<2f', struct.pack('<2I', row['x'], row['z'])), (800.0, 1500.0))

    def test_a_failed_save_makes_it_give_up_without_touching_the_party(self):
        row, = self.run_cases(setup(positioned=1, state=4, now=1000, since=500))
        self.assertEqual((row['state'], row['entries'], row['gave_up']), (2, 0, 1))
        self.assertEqual(struct.unpack('<2f', struct.pack('<2I', row['x'], row['z'])), (700.0, 1400.0))

    def test_it_does_not_enter_with_another_ending_busy_map_popup_or_a_stale_save(self):
        cases = [setup(positioned=1, state=3, frame_ok=0), setup(positioned=1, state=3, busy=1),
                 setup(positioned=1, state=3, popup=1), setup(positioned=1, state=3, magic_ok=0),
                 setup(positioned=1, state=2)]
        for row in self.run_cases(*cases):
            self.assertEqual((row['state'], row['entries']), (1, 0))

    def test_it_gives_up_after_the_bound_and_the_marker_stays_for_the_manual_click(self):
        row, = self.run_cases(setup(positioned=1, state=1, now=100000, since=1000))
        self.assertEqual((row['state'], row['entries'], row['gave_up']), (2, 0, 1))

    def test_nothing_is_due_for_the_guest_a_pvp_session_another_context_or_a_finished_or_unopened_pair(self):
        cases = [setup(host=0), setup(coop=0), setup(context=4), setup(source_done=0), setup(target_done=1), setup(target_state=0),
                 setup(at='target')]
        for row in self.run_cases(*cases):
            self.assertEqual((row['entries'], row['steps']), (0, 0))

    def test_only_the_ending_of_the_pairs_own_source_arms_it(self):
        """Sol review 2, defect 2: Cheyenne is complete and Vault 0 still open when optional Springfield (or any other mission) ends: no departure."""
        for row in self.run_cases(*(setup(**kw) for kw in (dict(story=8), dict(story=0), dict(story=0, context=2), dict(context=2), dict(story=25), dict(story=26),
                                                           dict(second=True, story=24), dict(second=True, story=8)))):
            self.assertEqual((row['state'], row['steps'], row['entries']), (0, 0, 0))
        for row in self.run_cases(setup(), setup(second=True, story=25)):
            self.assertEqual((row['state'], row['steps'], row['entries']), (1, 1, 0))
        self.assertEqual(X.ENDED, tuple(stories.BY_STEM[s].number for s in ('mission24', 'mission25')))
        self.assertEqual((X.STORY, stories.BY_STEM['mission08'].number), (story_departure.STORY, 8))

    def test_leaving_the_scope_or_a_new_world_clears_the_state(self):
        left, new_world = self.run_cases(setup(positioned=1, context=1), setup(positioned=1, bound=0x1111))
        self.assertEqual((left['state'], left['world']), (0, 0))
        self.assertEqual((new_world['state'], new_world['steps'], new_world['entries']), (1, 1, 0))      # cleared, then armed afresh for the new World

    # ---- Sol review 1, F5: the departure follows the launcher's publication receipt -------------------------------------------------------

    def due(self, **kw):
        """A tick with the pair armed, the save ended successfully, the map idle and a minute not yet over."""
        return setup(positioned=1, state=3, now=1000, since=500, **kw)

    def test_it_arms_with_the_party_position_and_a_clear_poll_clock(self):
        row, = self.run_cases(setup(now=1000))
        self.assertEqual((row['state'], row['polled'], row['reads'], row['file_reads']), (1, 0, 0, 0))
        self.assertEqual((row['party_x'], row['party_z']), (FLOAT_700, struct.unpack('<I', struct.pack('<f', 1400.0))[0]))

    def test_no_receipt_no_departure_and_the_marker_stays_until_the_bound(self):
        none, other, other_mission, short, long, empty = self.run_cases(
            self.due(receipt='none'), self.due(receipt='other'), self.due(receipt='other_mission'), self.due(receipt='short'),
            self.due(receipt='long'), self.due(receipt='empty'))
        self.assertEqual((none['state'], none['entries'], none['opens'], none['file_reads']), (1, 0, 1, 0))      # no file: one open, nothing read
        for name, row in (('other request', other), ('other mission', other_mission), ('short', short), ('long', long), ('empty', empty)):
            self.assertEqual((row['state'], row['entries'], row['attempts'], row['gave_up'], row['opens'], row['file_reads'], row['closes']),
                             (1, 0, 0, 0, 1, 1, 1), name)
            self.assertEqual(struct.unpack('<2f', struct.pack('<2I', row['x'], row['z'])), (700.0, 1400.0), name)           # the party has not moved

    def test_a_matching_receipt_gives_exactly_one_departure(self):
        row, = self.run_cases(self.due())
        self.assertEqual((row['state'], row['entries'], row['attempts'], row['gave_up'], row['opens'], row['file_reads'], row['closes']), (2, 1, 1, 0, 1, 1, 1))
        self.assertEqual(struct.unpack('<2f', struct.pack('<2I', row['x'], row['z'])), (800.0, 1500.0))
        again, = self.run_cases(setup(positioned=1, state=3, now=2000, since=500, poll_ago=1000, receipt='ok').replace(
            f'mov dword ptr [{X.D:#x}],1', f'mov dword ptr [{X.D:#x}],2', 1))
        self.assertEqual((again['state'], again['entries'], again['opens']), (2, 0, 0))                    # the departure is never repeated

    def test_the_receipt_is_read_with_the_games_own_calls_as_the_request_is(self):
        from tools import campaign_map_autosave as autosave
        from tools import campaign_mission_return_checkpoint as launcher
        row, = self.run_cases(self.due())
        text = b''.join(struct.pack('<I', row[f'p{i}']) for i in range(12)).split(b'\0')[0].decode()
        self.assertEqual(text, X.RECEIPT_PATH)
        self.assertEqual((text, X.RECEIPT_PATH), (launcher.RECEIPT_PATH, launcher.RECEIPT_PATH))
        self.assertEqual(text.rsplit('/', 1)[0], autosave.REQUEST_PATH.rsplit('/', 1)[0])                    # beside the request
        self.assertEqual((row['access'], row['share'], row['disposition'], row['size']), (0x80000000, 5, 3, 65))   # as the autosave's request read, one byte more than the frame

    def test_the_receipt_is_read_at_most_four_times_a_second_and_only_when_everything_else_is_ready(self):
        quick, due, stale, state1, other, busy, popup, travelling = self.run_cases(
            self.due(poll_ago=100), self.due(poll_ago=250), self.due(poll_ago=5000), setup(positioned=1, state=1, now=1000, since=500),
            self.due(frame_ok=0), self.due(busy=1), self.due(popup=1), self.due(travelling=1))
        self.assertEqual((quick['opens'], quick['entries'], quick['polled']), (0, 0, 1000 - 100))              # polled 100 ms ago: no read
        self.assertEqual((due['opens'], due['entries'], due['polled']), (1, 1, 1000))
        self.assertEqual((stale['opens'], stale['entries'], stale['polled']), (1, 1, 1000))
        for name, row in (('save not ended', state1), ('other lease', other), ('busy', busy), ('window', popup), ('travelling', travelling)):
            self.assertEqual((row['opens'], row['entries'], row['state']), (0, 0, 1), name)

    def test_a_failed_save_or_the_bound_leave_the_normal_map_with_no_departure(self):
        failed, late, refused = self.run_cases(setup(positioned=1, state=4, now=1000, since=500), setup(positioned=1, state=3, now=100000, since=1000, receipt='none'),
                                               setup(positioned=1, state=1, now=100000, since=1000))
        for name, row in (('writer failed', failed), ('no receipt after a minute', late), ('save never ended', refused)):
            self.assertEqual((row['state'], row['entries'], row['gave_up'], row['opens']), (2, 0, 1, 0), name)

    def test_a_party_that_has_moved_since_the_arming_is_never_teleported(self):
        waiting, ready, ended = self.run_cases(setup(positioned=1, state=1, now=1000, since=500, moved=True), self.due(moved=True),
                                               setup(positioned=1, state=4, now=1000, since=500, moved=True))
        for name, row in (('during the wait', waiting), ('save ended and receipt present', ready), ('writer failed', ended)):
            self.assertEqual((row['state'], row['entries'], row['gave_up'], row['opens']), (2, 0, 1, 0), name)
            self.assertEqual(struct.unpack('<2f', struct.pack('<2I', row['x'], row['z'])), (700.0, 1400.0), name)

    def test_the_new_words_are_inside_the_state_block_this_layer_owns(self):
        self.assertEqual((X.D, X.D + 0x40), (alpha5.BLOCK + 0x700, alpha5.BLOCK + 0x740))
        self.assertLessEqual(max(X.D + 48, X.D + 52, X.D + 56, X.D + 60) + 4, X.D + 0x40)
        alpha5.verify_free(self.base, X.D, 0x40)                                      # nothing of the earlier image refers to the whole block


if __name__ == '__main__':
    unittest.main()
