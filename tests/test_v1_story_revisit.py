"""Release V1: ``campaign_story_revisit`` (return to a completed story mission) on the composed image under qemu-i386.

The emitted click classification, CAM mode admission and exit check run as they are; the game's own two-squad exit test is replaced by a stub
in the mapped copy.  A missing toolchain fails the test (never skipped).
"""
import itertools
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_revisit as X
from tools.campaign_session_lifecycle import offset

MARKED = 'classified'
# the game's catch-up loop: its head, the calls of one tick and its two ways on
LOOP, LOOP_END, CAN_STEP, COUNTERS, COMMANDS, SIMULATE = 0x4fc0a8, 0x4fc16b, 0x16f70b2, 0x4fc1f0, 0x635e00, 0x4fc230
TICK_END, TICK_END_STOCK = 0x4fc163, bytes.fromhex('84db0f843dffffff')   # test bl,bl ; je 0x4fc0a8
LABELS = itertools.count()
PATHS = []                                      # the clicked Strings, emitted into the data block (the harness's table comes first)


def step_target(image):
    """Where the loop's per-tick call now goes."""
    at = offset(image, X.STEP, 5)
    assert image[at] == 0xe8
    return X.STEP + 5 + struct.unpack_from('<i', image, at + 1)[0]


def wide(text):
    return ','.join(str(b) for b in (text + '\0').encode('utf-16-le'))


def click(path, *, coop=1, mode=3, caller=X.MARKER_RETURN, stale=9):
    """The admission frame: +36 caller, +40 &String, +44 mode.  A String's object starts with its length."""
    label = f'path_{next(LABELS)}'
    PATHS.append(f'{label}: .byte {wide(path)}\n')
    return f'''
 mov dword ptr [{X.COOP:#x}],{coop}
 mov dword ptr [{X.STATE:#x}],{stale}
 mov dword ptr [frame+36],{caller:#x}
 mov dword ptr [frame+40],offset pointer
 mov dword ptr [frame+44],{mode}
 mov dword ptr [strlen],{len(path)}
 mov esi,offset {label}
 mov edi,offset chars
 mov ecx,{len(path) + 1}
 cld
 rep movsw
 mov dword ptr [pointer],offset chars
 mov ebp,offset frame
 mov eax,0x11111111
 mov ecx,0x22222222
 mov edx,0x33333333
 mov ebx,0x44444444
 mov esi,0x55555555
 mov edi,0x66666666
 jmp {X.CLICK:#x}
'''


DATA = '''
frame: .zero 64
pointer: .zero 4
strlen: .zero 4
chars: .zero 128
campaign: .zero 0x140
world: .zero 0x900
'''
RECORD = [f' mov eax,[{X.STATE:#x}]', ' mov eax,[regs+12]', ' mov eax,[regs+4]', ' mov eax,[regs+24]']


class StoryRevisit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.image = release_v1_images('campaign_story_revisit')

    def test_one_page_the_named_sites_and_no_second_application(self):
        self.assertEqual(len(self.image) - len(self.base), hotfix.PAGE)
        with self.assertRaises(ValueError):
            X._append(self.image)
        spans = [(offset(self.base, a, n), n) for a, n in X.HOOK_SPANS]
        changed = [i for i in range(0x1000, len(self.base)) if self.base[i] != self.image[i]]
        self.assertEqual([i for i in changed if not any(a <= i < a + n for a, n in spans)], [])

    def test_only_a_completed_story_marker_click_is_classified_as_a_revisit(self):
        prior = hotfix.jump_target(self.base, X.CLICK)
        taken = {f'user/$$current$$/mission{n:02d}.sav': (n, X.MARK + n if n > 3 else n) for n in (3, *X.STORY_NUMBERS)}
        refused = [click('user/$$current$$/mission24.sav'), click('user/$$current$$/mission01.sav'), click('user/$$current$$/mission02.sav'), click('user/$$current$$/mission13.sav'),
                   click('user/$$current$$/bunker01.sav'), click('user/$$current$$/random.sav'),
                   click('campaigns/missions/core/mission10.mis'), click('user/$$current$$/mission10.sav', mode=1),
                   click('user/$$current$$/mission10.sav', caller=0x6bcc98)]
        single = click('user/$$current$$/mission10.sav', coop=0)
        cases = [click(path) for path in taken] + refused + [single]
        # the engine's readability probe asks Windows; here every pointer of the frame is mapped
        rows = imgemu.run(self.image, cases, {MARKED: X.CLASSIFIED, 'other': prior}, RECORD, data=DATA + ''.join(PATHS),
                          patches=[(X.READABLE, b'\xb8\x01\x00\x00\x00\xc3')])
        for (path, (number, value)), row in zip(taken.items(), rows):
            state, ebx = row['values'][:2]
            self.assertEqual((row['exit'], state, ebx), (MARKED, number, value), path)
        for row in rows[len(taken):-1]:
            self.assertEqual((row['exit'], row['values']), ('other', [0, 0x44444444, 0x22222222, 0x55555555]))
        # single player: not even the remembered number is touched
        self.assertEqual((rows[-1]['exit'], rows[-1]['values'][0]), ('other', 9))

    def test_a_shared_load_of_a_mission_on_the_completed_list_is_a_revisit_again(self):
        # Strings carry their length before the text; the manager's list is a vector of String pointers
        names = {'m1': 'MISSION_NAME_01', 'm9': 'MISSION_NAME_09', 'm0': 'mission_name_00', 'nb': 'bunker01'}
        paths = {f'p{n}': f'user/$$current$$/mission{n:02d}.sav' for n in (2, 8, 10, 11)}
        strings = ''.join(f' .long {len(text)}\n{label}: .byte {wide(text)}\n' for label, text in {**names, **paths}.items())
        data = DATA + strings + 'list: .long ' + ','.join(names) + '\n'

        def load(path, mode=1, coop=1, entries=len(names)):
            return f''' mov dword ptr [{X.COOP:#x}],{coop}
 mov dword ptr [campaign+{X.MODE:#x}],{mode}
 mov dword ptr [campaign+{X.CURRENT:#x}],offset {path}
 mov dword ptr [campaign+{X.LISTED:#x}],offset list
 mov dword ptr [campaign+{X.LISTED_END:#x}],offset list+{4 * entries}
 mov ebx,0x44444444
 mov esi,0x55555555
 mov ebp,offset campaign
 jmp {X.LOAD_MODE:#x}
'''
        cases = [(load('p10'), 'ok', 3),                 # Jefferson is listed: a revisit again
                 (load('p8'), 'ok', 3),                  # Springfield is location 00, listed in lower case
                 (load('p11'), 'ok', 1),                 # not listed: a first visit
                 (load('p10', entries=1), 'ok', 1),      # not listed yet
                 (load('p10', entries=0), 'ok', 1),
                 (load('p2'), 'ok', 1),                  # Mission 2 is not covered
                 (load('p10', coop=0), 'ok', 1),
                 (load('p10', mode=3), 'ok', 3),
                 (load('p10', mode=3, coop=0), 'refused', 3),
                 (load('p10', mode=2), 'refused', 2)]
        record = [f' mov eax,[campaign+{X.MODE:#x}]', ' mov eax,[regs+12]', ' mov eax,[regs+24]']
        rows = imgemu.run(self.image, [case for case, _, _ in cases], {'ok': X.LOAD_OK, 'refused': X.LOAD_REFUSE}, record, data=data)
        for row, (case, out, mode) in zip(rows, cases):
            self.assertEqual((row['exit'], row['values'], row['stack']), (out, [mode, 0x44444444, 0x55555555], 0), case)

    def test_in_a_revisit_the_local_exit_timer_only_waits(self):
        prior = hotfix.jump_target(self.base, X.EXIT)

        def check(context, mode, coop=1, mp=1):
            return f''' mov dword ptr [{X.COOP:#x}],{coop}
 mov dword ptr [{X.CONTEXT:#x}],{context}
 mov dword ptr [{X.CAMPAIGN:#x}],offset campaign
 mov dword ptr [campaign+{X.MODE:#x}],{mode}
 mov dword ptr [{X.WORLD:#x}],offset world
 mov byte ptr [world+0x7c9],{mp}
 mov eax,0x11111111
 mov ebp,0
 mov esi,0x55555555
 jmp {X.EXIT:#x}
'''
        cases = [check(3, 3), check(2, 3), check(3, 1), check(4, 3), check(3, 3, coop=0), check(3, 3, mp=0)]
        record = [' mov eax,[regs]', ' mov eax,[regs+20]', ' mov eax,[regs+24]']
        rows = imgemu.run(self.image, cases, {'stock': prior, 'wait': X.EXIT_WAIT}, record, data=DATA)
        self.assertEqual([row['exit'] for row in rows], ['wait'] * 2 + ['stock'] * 4)
        for row in rows:
            self.assertEqual((row['values'], row['stack']), ([0x11111111, 0, 0x55555555], 0))

    def test_a_simulated_tick_arms_end_mission_with_both_squads_on_the_grid(self):
        """Both games decide in the same tick.  The timer is armed as the script action does; the mode still says "revisit" until the
        ending has asked its test."""
        test = X.placement()[0]
        from tools import campaign_silent_ending as silent
        self.assertEqual((X.GAME, X.ENDING_STATE, X.HANDOFF, X.TIMER, X.TIMERS, X.NOW, X.QUEUE),
                         (silent.GAME, silent.E, silent.B, silent.TIMER, silent.TIMERS, silent.NOW, silent.QUEUE))
        queued = X.STATE + 0x10
        page = step_target(self.image)

        def tick(*, context=3, mode=3, counter=64, ended=0, handoff=0, pending=0, world='offset world', ended_world=0):
            return f''' mov dword ptr [{silent.E + 4:#x}],{ended_world}
 mov dword ptr [{X.COOP:#x}],1
 mov dword ptr [{X.CONTEXT:#x}],{context}
 mov dword ptr [{X.CAMPAIGN:#x}],offset campaign
 mov dword ptr [campaign+{X.MODE:#x}],{mode}
 mov dword ptr [{X.WORLD:#x}],offset world
 mov byte ptr [world+0x7c9],1
 mov dword ptr [world+0x2eb],{counter}
 mov dword ptr [{silent.E:#x}],{ended}
 mov dword ptr [{silent.B:#x}],{handoff}
 mov dword ptr [{silent.GAME:#x}],offset game
 mov dword ptr [game+{silent.TIMER + 1:#x}],{pending}
 mov dword ptr [{queued:#x}],0
 mov eax,0x11111111
 mov ebp,0x22222222
 mov esi,{world}
 jmp {page:#x}
'''
        cases = [tick(), tick(handoff=6),                                          # armed
                 # the record of an earlier ending of the session does not count, whatever it holds: the two games may differ
                 tick(ended=4, ended_world=0x1234), tick(ended=3, ended_world=0x1234), tick(ended=2, ended_world='offset world'),
                 # once the ending has taken this visit over the mode is 1: no second ending (and none while the timer is pending)
                 tick(counter=65), tick(mode=1), tick(mode=1, ended=1, ended_world='offset world'), tick(context=2),
                 tick(handoff=3), tick(pending=1), tick(world='0')]
        record = [f' mov eax,[{queued:#x}]', f' mov eax,[game+{silent.TIMER + 1:#x}]', f' mov eax,[game+{silent.TIMER + 5:#x}]',
                  f' mov eax,[campaign+{X.MODE:#x}]', ' mov eax,[regs]', ' mov eax,[regs+20]']
        now = b'\xb8' + struct.pack('<I', 1000) + b'\x31\xd2\xc3'                                # mov eax,1000 ; xor edx,edx ; ret
        queue = b'\xff\x05' + struct.pack('<I', queued) + b'\xc2\x0c\x00'                        # inc [queued] ; ret 12
        for ready in (0, 1):
            stub = b'\xb8' + struct.pack('<I', ready) + b'\xc3'                                    # mov eax,ready ; ret
            rows = imgemu.run(self.image, cases, {'on': X.STEP_CALLEE}, record,
                              data=DATA + 'game: .zero 0x200\n',
                              patches=[(test, stub), (silent.NOW, now), (silent.QUEUE, queue)])
            for number, row in enumerate(rows):
                armed = bool(ready) and number < 5
                queued_count, delay, due, mode, eax, ebp = row['values']
                self.assertEqual((row['exit'], row['stack'], eax, ebp), ('on', 0, 0x11111111, 0x22222222), number)
                self.assertEqual(queued_count, int(armed), (ready, number))
                if armed:
                    self.assertEqual((delay, due, mode), (1, 1001, 3))

    def test_the_leave_is_decided_in_the_same_tick_at_any_frame_rate(self):
        """The game's own catch-up loop (``0x4fc0a8``) runs one, three, five or twenty ticks in one update, while the squads stand on
        the grid for 1, 8 or 15 ticks around a multiple of 16: every game arms End Mission in the same tick, or none does."""
        test = X.placement()[0]
        from tools import campaign_silent_ending as silent
        queued, armed_at, grid_from, grid_length = (X.STATE + n for n in (0x10, 0x14, 0x18, 0x1c))
        last = 200
        rates, phases = (1, 3, 5, 20), (148, 151, 157)
        spans = [(start, length) for length in (1, 8, 15)
                 for start in (160 - length, 160 - length + 1, 160 - length // 2, 160, 161, 177 - length, 176)]

        def game(rate, first, start, length):
            number = next(LABELS)
            return f''' mov dword ptr [{X.COOP:#x}],1
 mov dword ptr [{X.CONTEXT:#x}],3
 mov dword ptr [{X.CAMPAIGN:#x}],offset campaign
 mov dword ptr [campaign+{X.MODE:#x}],3
 mov dword ptr [{X.WORLD:#x}],offset world
 mov byte ptr [world+0x7c9],1
 mov dword ptr [world+0x427],1
 mov dword ptr [world+0x2eb],{first}
 mov dword ptr [world+0x2c1],0x3f800000
 mov dword ptr [number],{first}
 fild dword ptr [number]
 fstp dword ptr [world+0x2f7]
 mov dword ptr [{silent.B:#x}],0
 mov dword ptr [{silent.GAME:#x}],offset game
 mov dword ptr [game+{silent.TIMER + 1:#x}],0
 mov dword ptr [{queued:#x}],0
 mov dword ptr [{armed_at:#x}],0
 mov dword ptr [{grid_from:#x}],{start}
 mov dword ptr [{grid_length:#x}],{length}
 mov dword ptr [updates],0
update_{number}:
 cmp dword ptr [world+0x2eb],{last}
 jae done_{number}
 inc dword ptr [updates]
 mov eax,[world+0x2eb]
 mov [number],eax
 fild dword ptr [number]
 mov dword ptr [number],{rate}
 fiadd dword ptr [number]
 fsub dword ptr [half]
 fstp dword ptr [world+0x2e7]
 mov esi,offset world
 mov edi,offset main
 xor ebx,ebx
 sub esp,0x40
 call {LOOP:#x}
 add esp,0x40
 jmp update_{number}
done_{number}:
 jmp {{back}}
'''
        runs = [(rate, first, start, length) for rate in rates for first in phases for start, length in spans]
        record = [f' mov eax,[{queued:#x}]', f' mov eax,[{armed_at:#x}]', ' mov eax,[updates]']
        # the squads are on the grid while the World's tick is inside the span; the queued timer notes the tick it was armed in
        squads = (b'\xa1' + struct.pack('<I', X.WORLD) + b'\x8b\x80\xeb\x02\x00\x00' + b'\x2b\x05' + struct.pack('<I', grid_from)
                  + b'\x3b\x05' + struct.pack('<I', grid_length) + b'\x0f\x92\xc0\x0f\xb6\xc0\xc3')
        queue = (b'\xff\x05' + struct.pack('<I', queued) + b'\xa1' + struct.pack('<I', X.WORLD) + b'\x8b\x80\xeb\x02\x00\x00'
                 + b'\xa3' + struct.pack('<I', armed_at) + b'\xc2\x0c\x00')
        stubs = [(test, squads), (silent.QUEUE, queue), (silent.NOW, b'\xb8' + struct.pack('<I', 1000) + b'\x31\xd2\xc3'),
                 (CAN_STEP, b'\xb0\x01\xc3'), (COUNTERS, b'\xc3'), (COMMANDS, b'\xc3'), (SIMULATE, b'\xc3'), (X.STEP_CALLEE, b'\xc3'),
                 (TICK_END, TICK_END_STOCK), (LOOP_END, b'\xc3')]
        rows = imgemu.run(self.image, [game(*row) for row in runs], {}, record, patches=stubs,
                          data=DATA + 'game: .zero 0x200\nmain: .zero 0x300\nnumber: .long 0\nupdates: .long 0\nhalf: .float 0.5\n')
        for (rate, first, start, length), row in zip(runs, rows):
            looked = [tick for tick in range(start, start + length) if tick % 16 == 0 and first <= tick < last]
            count, armed_tick, updates = row['values']
            with self.subTest(rate=rate, first=first, start=start, length=length):
                self.assertEqual((row['stack'], updates), (0, (last - first + rate - 1) // rate))
                self.assertEqual((count, armed_tick), (1, looked[0]) if looked else (0, 0))
        self.assertTrue(any(row['values'][0] for row in rows) and not all(row['values'][0] for row in rows))

    def test_nothing_is_left_on_the_update_head(self):
        """The head of the World update is passed once per picture, not once per tick: this layer decides nothing there."""
        head = offset(self.image, 0x4fbf8e, 5)
        self.assertEqual(self.image[head:head + 5], self.base[head:head + 5])

    def test_the_ending_takes_the_visit_over_in_campaign_mode_one(self):
        from tools import campaign_silent_ending as silent

        def ask(context, mode, handoff=0, ended=0):
            return f''' mov dword ptr [{silent.E:#x}],{ended}
 mov dword ptr [{X.COOP:#x}],1
 mov dword ptr [{X.CONTEXT:#x}],{context}
 mov dword ptr [{X.CAMPAIGN:#x}],offset campaign
 mov dword ptr [campaign+{X.MODE:#x}],{mode}
 mov dword ptr [{X.WORLD:#x}],offset world
 mov byte ptr [world+0x7c9],1
 mov dword ptr [{X.RECEIPT:#x}],{handoff}
 mov eax,0x11111111
 call {X.ACTIVE:#x}
 jmp {X.SAVE_NEXT:#x}
'''
        cases = [ask(3, 3), ask(3, 3, 6)] + [ask(3, 3, ended=state) for state in (1, 2, 3, 4, 5)]
        rows = imgemu.run(self.image, cases, {'back': X.SAVE_NEXT},
                          [' mov eax,[regs]', f' mov eax,[campaign+{X.MODE:#x}]', f' mov eax,[{silent.E:#x}]'], data=DATA)
        for row in rows:
            # the visit's ending starts a record of its own, whatever an earlier ending left
            self.assertEqual((row['exit'], row['values'], row['stack']), ('back', [1, 1, 0], 0))

    def test_the_save_check_admits_a_revisit_and_nothing_else_new(self):
        def save(mode, context):
            return f''' mov dword ptr [{X.CONTEXT:#x}],{context}
 mov dword ptr [campaign+{X.MODE:#x}],{mode}
 mov eax,0x11111111
 mov esi,0x55555555
 mov ebp,offset campaign
 jmp {X.SAVE_MODE:#x}
'''
        cases = [(1, 2, 'on'), (1, 3, 'on'), (3, 3, 'on'), (3, 2, 'refused'), (3, 4, 'refused'), (2, 3, 'refused'), (4, 3, 'refused')]
        record = [' mov eax,[regs]', ' mov eax,[regs+24]']
        rows = imgemu.run(self.image, [save(mode, context) for mode, context, _ in cases],
                          {'on': X.SAVE_NEXT, 'refused': X.SAVE_REFUSE}, record, data=DATA)
        for row, (mode, context, out) in zip(rows, cases):
            self.assertEqual((row['exit'], row['values'], row['stack']), (out, [0x11111111, 0x55555555], 0), (mode, context))

    def test_a_co_op_revisit_save_is_labelled_with_its_location(self):
        def label(mode, context, coop=1, capturing=0):
            return f''' mov dword ptr [{X.COOP:#x}],{coop}
 mov dword ptr [{X.CAPTURING:#x}],{capturing}
 mov dword ptr [{X.CONTEXT:#x}],{context}
 mov dword ptr [campaign+{X.MODE:#x}],{mode}
 mov esi,offset campaign
 mov eax,0x11111111
 jmp {X.LABEL:#x}
'''
        cases = [(1, 3, 1, 'named'), (1, 0, 0, 'named'), (3, 3, 1, 'named'), (3, 3, 0, 'other'), (3, 4, 1, 'other'), (4, 3, 1, 'other'),
                 (2, 3, 1, 'other')]
        # The automatic arrival save of a revisit: written before the players join, so context 0.  A world map stays "Wastelands".
        captures = [(3, 0, 1, 'named', 1), (3, 0, 0, 'named', 1), (0, 0, 1, 'other', 1), (3, 0, 1, 'other', 0)]
        cases = [(*case, 0) for case in cases] + captures
        rows = imgemu.run(self.image, [label(*case[:3], case[4]) for case in cases], {'named': X.LABEL_NAMED, 'other': X.LABEL_OTHER},
                          [' mov eax,[regs]'], data=DATA)
        for row, case in zip(rows, cases):
            self.assertEqual((row['exit'], row['values'], row['stack']), (case[3], [0x11111111], 0), case)

    def test_a_destination_chosen_before_this_return_is_spent_and_a_second_click_is_still_refused(self):
        def gate(committed, chosen, receipt):
            return f''' mov dword ptr [{X.COMMITTED:#x}],{committed}
 mov dword ptr [{X.STATE + 4:#x}],{chosen[0]}
 mov dword ptr [{X.STATE + 8:#x}],{chosen[1]}
 mov dword ptr [{X.RECEIPT + 0x14:#x}],{receipt[0]}
 mov dword ptr [{X.RECEIPT + 4:#x}],{receipt[1]}
 mov eax,0x11111111
 jmp {X.GATE:#x}
'''
        cases = [gate(0, (100, 7), (100, 7)),        # nothing committed: as before
                 gate(3, (100, 7), (100, 7)),        # the second click of the same departure
                 gate(3, (0, 0), (100, 7)),          # nothing recorded: as before
                 gate(3, (100, 7), (900, 7)),        # a later return of the same World
                 gate(4, (100, 7), (100, 8))]        # another World
        rows = imgemu.run(self.image, cases, {'click': hotfix.jump_target(self.image, X.CLICK), 'refused': X.GATE_REFUSE},
                          [' mov eax,[regs]', f' mov eax,[{X.COMMITTED:#x}]'], data=DATA)
        expected = [('click', 0), ('refused', 3), ('refused', 3), ('click', 0), ('click', 0)]
        for row, (out, committed) in zip(rows, expected):
            self.assertEqual((row['exit'], row['values'], row['stack']), (out, [0x11111111, committed], 0))
        # every departure remembers the receipt it was chosen on
        commit = f''' mov dword ptr [{X.STATE:#x}],0
 mov dword ptr [{X.RECEIPT + 0x14:#x}],1234
 mov dword ptr [{X.RECEIPT + 4:#x}],77
 mov eax,0x11111111
 mov ebx,1
 jmp {X.COMMIT:#x}
'''
        rows = imgemu.run(self.image, [commit], {'prior': hotfix.jump_target(self.base, X.COMMIT)},
                          [' mov eax,[regs]', f' mov eax,[{X.STATE + 4:#x}]', f' mov eax,[{X.STATE + 8:#x}]'], data=DATA)
        self.assertEqual((rows[0]['exit'], rows[0]['values'], rows[0]['stack']), ('prior', [0x11111111, 1234, 77], 0))


    def test_the_lobby_takes_rock_falls_from_the_world_map_out_of_a_bunker_or_an_encounter(self):
        """Slot 3 is Rock Falls.  Reached from the World Map after a mission ending (source 2 or 3), or out of a Bunker (1) or an
        encounter (4), where the story word is 0: the accepted rules look for a later story number there."""
        def lobby(site, source, *, slot=3, story=0, target=4, state=3):
            return f''' mov dword ptr [{X.COOP:#x}],1
 mov dword ptr [{X.STATE:#x}],{state}
 mov dword ptr [{X.TARGET:#x}],{target}
 mov dword ptr [{X.SOURCE:#x}],{source}
 mov dword ptr [{X.STORY:#x}],{story}
 mov dword ptr [{X.COMMITTED:#x}],{slot}
 mov eax,{slot}
 jmp {site:#x}
'''
        for site, bound in ((X.HOST_ACCEPT, X.HOST_BOUND), (X.GUEST_ACCEPT, X.GUEST_BOUND)):
            prior = hotfix.jump_target(self.base, site)
            ours = [lobby(site, 1), lobby(site, 4)]
            theirs = [lobby(site, 1, story=4), lobby(site, 4, target=2), lobby(site, 1, slot=2), lobby(site, 5)]
            if site == X.GUEST_ACCEPT:
                theirs = theirs[1:]          # the Guest has no click and reads no story word
                theirs.append(lobby(site, 2, target=4))
            rows = imgemu.run(self.image, ours + theirs, {'bound': bound, 'prior': prior},
                              [f' mov eax,[{X.TARGET:#x}]'], data=DATA, patches=[(X.BINDING, b'\xb8\x01\x00\x00\x00\xc3')])
            self.assertEqual([(row['exit'], row['values'][0]) for row in rows[:2]], [('bound', 3)] * 2, hex(site))
            self.assertEqual([row['exit'] for row in rows[2:]], ['prior'] * len(theirs), hex(site))
            self.assertEqual({row['stack'] for row in rows}, {0})

    def test_cheyenne_mountain_and_the_finale_are_not_entered_again(self):
        """Their maps have no exit grid: the click goes on to the ordinary refusal and nothing is recorded."""
        prior = hotfix.jump_target(self.base, X.CLICK)
        rows = imgemu.run(self.image, [click(f'user/$$current$$/mission{n:02d}.sav') for n in (24, 26)],
                          {MARKED: X.CLASSIFIED, 'other': prior}, RECORD, data=DATA + ''.join(PATHS),
                          patches=[(X.READABLE, b'\xb8\x01\x00\x00\x00\xc3')])
        for row in rows:
            self.assertEqual((row['exit'], row['values'][0]), ('other', 0))

    def test_the_state_words_are_outside_the_ending_record_and_survive_its_reset(self):
        from tools import campaign_silent_ending as silent
        self.assertTrue(X.STATE + 0x20 <= silent.E or X.STATE >= silent.E + 0x40)

        # a departure is recorded, the ending begins (its record is zeroed, all 64 bytes), then the Host clicks on the next World Map
        def run(receipt):
            return f''' mov dword ptr [{X.RECEIPT + 0x14:#x}],100
 mov dword ptr [{X.RECEIPT + 4:#x}],7
 mov eax,0x11111111
 mov ebx,1
 jmp {X.COMMIT:#x}
''', f''' mov edi,{silent.E:#x}
 mov ecx,16
 xor eax,eax
 cld
 rep stosd
 mov dword ptr [{X.COMMITTED:#x}],3
 mov dword ptr [{X.RECEIPT + 0x14:#x}],{receipt}
 mov eax,0x11111111
 jmp {X.GATE:#x}
'''
        for receipt, outcome in ((100, 'refused'), (900, 'click')):
            commit, gate = run(receipt)
            rows = imgemu.run(self.image, [commit, gate],
                              {'prior': hotfix.jump_target(self.base, X.COMMIT), 'click': hotfix.jump_target(self.image, X.CLICK),
                               'refused': X.GATE_REFUSE}, [' mov eax,[regs]'], data=DATA)
            self.assertEqual([row['exit'] for row in rows], ['prior', outcome])


if __name__ == '__main__':
    unittest.main()
