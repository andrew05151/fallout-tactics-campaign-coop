"""V1.3 gambling in co-op: ``campaign_gamble_session`` and ``campaign_gamble_play`` (whole image, qemu)."""
import random
import unittest
from pathlib import Path

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_field_barter as field
from tools import campaign_field_barter_abort as field_abort
from tools import campaign_gamble_play as play
from tools import campaign_gamble_session as layer
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_mission_trader as trader
from tools.campaign_session_lifecycle import offset

BEFORE, SESSION = release_v1_images('campaign_gamble_session')
_, AFTER = release_v1_images('campaign_gamble_play')
STOCK = (Path(__file__).resolve().parents[1] / 'game/app/BOS.exe').read_bytes()

WORDS = 13
BOX_WORD, ARMED_WORD = 11, 12
SERIAL, INDEX = 0x14, 0x24b
PERSON = INDEX << 16 | SERIAL
SOLDIER = 0x0123 << 16 | 0x07
ORDER = {name: 4 * n for n, name in enumerate(imgemu.REGS)}
DEAD_STUB = 'dead: mov eax,[is_dead]\n ret\n'                       # vtable +0x29c of the predicates
DATA = ('entry_esp: .long 0\nworld: .space 0x800\nslots: .space 0x2000\nunit: .space 0x1100\nvtable: .space 0x900\n'
        'initiator: .long 0\nis_dead: .long 0\n')


def words(values, start=layer.W):
    return ''.join(f' mov dword ptr [{start + 4 * n:#x}],{v}\n' for n, v in values.items())


def regs(*names):
    return tuple(f' mov eax,[regs+{ORDER[name]}]' for name in names)


def state():
    return tuple(f' mov eax,[{layer.W + 4 * n:#x}]' for n in range(WORDS))


def setup(coop=1, context=3, mp=1, gambler=1, barter=0, dead=0, bound=0, extra=''):
    """A unit in the World with the ORIGINAL predicates in its vtable."""
    return (f' mov dword ptr [{layer.COOP:#x}],{coop}\n mov dword ptr [{layer.CONTEXT:#x}],{context}\n'
            f' mov dword ptr [{layer.WORLD:#x}],offset world\n mov byte ptr [world+{layer.MULTIPLAYER:#x}],{mp}\n'
            f' mov dword ptr [world+0x743],offset slots\n mov dword ptr [slots+{INDEX * 8}],offset unit\n'
            f' mov word ptr [slots+{INDEX * 8 + 6}],{SERIAL}\n mov dword ptr [unit],offset vtable\n'
            f' mov dword ptr [vtable+0x29c],offset dead\n mov dword ptr [vtable+0x3f8],{layer.CAN_BARTER:#x}\n'
            f' mov dword ptr [vtable+0x400],{layer.CAN_GAMBLE:#x}\n mov dword ptr [unit+{layer.HANDLE:#x}],{PERSON}\n'
            f' mov byte ptr [unit+0x1056],{barter}\n mov byte ptr [unit+0x1058],{gambler}\n mov dword ptr [is_dead],{dead}\n'
            f' mov dword ptr [{layer.F:#x}],{bound}\n mov dword ptr [initiator],{SOLDIER}\n{extra}')


def dispatch_case(**kw):
    """The registers and stack the dispatcher has at 0x547a56."""
    return (setup(**kw) + ' sub esp,0x100\n mov [entry_esp],esp\n mov dword ptr [esp+0x10],offset initiator\n'
            f' mov ebx,0\n mov ebp,{INDEX}\n mov esi,{SERIAL}\n mov edi,{INDEX}\n mov ecx,offset unit\n mov eax,offset vtable\n'
            f' push {layer.GAMBLE:#x}\n ret\n')


DISPATCH_EXITS = dict(barter_test=layer.BARTER_TEST, gambles=0x547a60, nothing=0x547aa4)


def dispatch(image=AFTER, **kw):
    record = regs('ebx', 'ebp', 'esi', 'edi', 'esp') + (' mov eax,[entry_esp]',) + state()
    (row,) = imgemu.run(image, [dispatch_case(**kw)], DISPATCH_EXITS, record, data=DATA, helpers=DEAD_STUB)
    values = row['values']
    return row['exit'], values[:6], values[6:]


class Dispatcher(unittest.TestCase):
    def test_a_gambler_opens_the_shared_trade(self):
        for context in (1, 2, 3, 4):
            way, registers, marks = dispatch(context=context)
            self.assertEqual(way, 'barter_test', context)
            self.assertEqual((marks[0], marks[2], marks[3], marks[ARMED_WORD]), (PERSON, SOLDIER, 0, 1))
            self.assertNotEqual(marks[1], 0)
            # BL = 0, the target's index and serial as the barter test reads them, the stack of the dispatcher itself
            self.assertEqual(registers[:4], [0, INDEX, SERIAL, INDEX])
            self.assertEqual(registers[4], registers[5])

    def test_a_person_who_also_trades_is_left_to_the_barter_test(self):
        # the dispatcher only gets here when the barter test said no; the mark is still made when both flags are set
        self.assertEqual(dispatch(barter=1)[0], 'barter_test')

    def test_everything_else_keeps_the_earlier_answer(self):
        for case in (dict(gambler=0), dict(dead=1), dict(mp=0), dict(context=0), dict(context=5), dict(bound=1)):
            way, registers, marks = dispatch(**case)
            self.assertEqual((way, marks[0]), ('nothing', 0), case)
            self.assertEqual(registers[4], registers[5])

    def test_one_session_at_a_time(self):
        way, _, marks = dispatch(extra=words({0: 999}))
        self.assertEqual((way, marks[0]), ('nothing', 999))

    def test_the_refusal_is_still_counted(self):
        (row,) = imgemu.run(AFTER, [dispatch_case(bound=1)], DISPATCH_EXITS, (f' mov eax,[{trader.REFUSED:#x}]',), data=DATA, helpers=DEAD_STUB)
        self.assertEqual((row['exit'], row['values']), ('nothing', [1]))

    def test_outside_co_op_the_original_gambling(self):
        for coop in (0, 2):
            way, _, marks = dispatch(coop=coop)
            self.assertEqual((way, marks), ('gambles', [0] * WORDS))
        self.assertEqual(dispatch(image=BEFORE, coop=0)[0], 'gambles')
        self.assertEqual(dispatch(coop=0, gambler=0)[0], 'nothing')


class Predicate(unittest.TestCase):
    def ask(self, marks, **kw):
        case = setup(extra=words(marks), **kw) + f' mov ecx,offset unit\n mov eax,0x55\n call {layer.CAN_BARTER:#x}\n mov [answer],eax\n jmp {{back}}\n'
        (row,) = imgemu.run(AFTER, [case], (), (' movzx eax,byte ptr [answer]',), data=DATA + 'answer: .long 0\n', helpers=DEAD_STUB)
        return row['values'][0]

    def test_only_the_marked_person_is_answered_as_a_gambler(self):
        world = 'offset world'
        armed = {0: PERSON, 1: world, ARMED_WORD: 1}
        self.assertEqual(self.ask({}), 0)
        self.assertEqual(self.ask(armed), 1)
        self.assertEqual(self.ask(armed | {0: PERSON + 1}), 0)
        self.assertEqual(self.ask(armed | {1: 0x1234}), 0)
        self.assertEqual(self.ask(armed, gambler=0), 0)
        self.assertEqual(self.ask(armed, dead=1), 0)

    def test_a_mark_without_its_session_or_its_barter_call_answers_nothing(self):
        # V1.3 review 1: a mark left over from an ended session must not make its person answer
        self.assertEqual(self.ask({0: PERSON, 1: 'offset world', 2: SOLDIER}), 0)

    def test_the_bound_session_answers_for_its_own_soldier_and_person_only(self):
        for case, answer in ((dict(), 1), (dict(soldier=SOLDIER + 1), 0), (dict(person=PERSON + 1), 0), (dict(world=0x4444), 0)):
            for armed in (0, 1):
                (row,) = imgemu.run(AFTER, [setup() + bound_session(**case) + words({ARMED_WORD: armed})
                                            + f' mov ecx,offset unit\n call {layer.CAN_BARTER:#x}\n mov [answer],eax\n jmp {{back}}\n'],
                                    (), (' movzx eax,byte ptr [answer]',), data=DATA + 'answer: .long 0\n', helpers=DEAD_STUB)
                self.assertEqual(row['values'][0], answer, (case, armed))

    def test_a_trader_as_before(self):
        for marks in ({}, {0: PERSON + 1, 1: 'offset world'}):
            self.assertEqual(self.ask(marks, barter=1, gambler=0), 1)
            self.assertEqual(self.ask(marks, barter=1, gambler=0, dead=1), 0)


D, F = layer.D, layer.F
OWN, OTHER = 0x11, 0x22


def bound_session(initiator=1, soldier=SOLDIER, person=PERSON, world='offset world', marked_world='offset world', held=1,
                  opened_player=0):
    return (f' mov dword ptr [{layer.WORLD:#x}],offset world\n' + words({0: PERSON, 1: marked_world, 2: SOLDIER, 3: opened_player})
            + f' mov dword ptr [{F:#x}],{held}\n mov dword ptr [{F + 4:#x}],{world}\n mov dword ptr [{D + 12:#x}],{soldier}\n'
            f' mov dword ptr [{D + 16:#x}],{person}\n mov dword ptr [{D + 0xa4:#x}],{OWN}\n mov dword ptr [{D + 0xa8:#x}],{OTHER}\n'
            f' mov dword ptr [{D + 0xac:#x}],{initiator}\n')


def through(site, extra, exits, record=()):
    (row,) = imgemu.run(AFTER, [extra + f' push {site:#x}\n ret\n'], exits, state() + tuple(record), data=DATA, helpers=DEAD_STUB)
    return row['exit'], row['values'][:WORDS], row['values'][WORDS:]


BOX_CLOSE_STUB = (layer.BOX_CLOSE, b'\xfe\x41\x40\xc3')              # inc byte ptr [ecx+0x40] ; ret


def open_box(visible=1):
    return (f' mov byte ptr [oldbox+0x40],0\n mov dword ptr [oldbox],{layer.BOX_VTABLE:#x}\n'
            f' mov byte ptr [oldbox+{layer.BOX_VISIBLE:#x}],{visible}\n mov dword ptr [{layer.BOX:#x}],offset oldbox\n')


class SessionLife(unittest.TestCase):
    def test_the_acting_player_is_the_initiator_of_the_trade_record(self):
        for initiator, player in ((1, OWN), (0, OTHER)):
            way, marks, _ = through(layer.AFTER_BARTER, bound_session(initiator), {'done': layer.DONE})
            self.assertEqual((way, marks[0], marks[3], marks[4], marks[5]), ('done', PERSON, player, 1, 0))

    def test_no_session_bound_no_mark(self):
        for case in (dict(held=0), dict(person=PERSON + 1), dict(soldier=SOLDIER + 1), dict(world=0x4444)):
            way, marks, _ = through(layer.AFTER_BARTER, bound_session(**case), {'done': layer.DONE})
            self.assertEqual((way, marks[:6]), ('done', [0, 0, 0, 0, 0, 1]), case)

    def test_an_ordinary_trade_counts_nothing(self):
        way, marks, _ = through(layer.AFTER_BARTER, bound_session() + words({0: 0, 1: 0, 2: 0}), {'done': layer.DONE})
        self.assertEqual((way, marks), ('done', [0] * WORDS))

    def test_every_place_that_ends_the_session_drops_the_mark_and_closes_the_box(self):
        record = (f' mov eax,[{F:#x}]', ' movzx eax,byte ptr [oldbox+0x40]', f' mov eax,[{layer.BOX:#x}]',
                  f' mov eax,[entry_esp]\n sub eax,[regs+{ORDER["esp"]}]') + regs('ebx', 'esi', 'ecx')
        for site in layer.ENDS:
            case = (bound_session(opened_player=OWN) + words({ARMED_WORD: 1}) + open_box()
                    + ' mov ebx,0x1111\n mov esi,0x2222\n mov ecx,0x3333\n sub esp,0x40\n mov [entry_esp],esp\n'
                    f' push {site:#x}\n ret\n')
            (row,) = imgemu.run(AFTER, [case], {'next': site + len(layer.END_WRITE)}, state() + record,
                                data=DATA + 'oldbox: .space 0x100\n', helpers=DEAD_STUB, patches=[BOX_CLOSE_STUB])
            marks = row['values'][:WORDS]
            self.assertEqual([marks[n] for n in (0, 1, 2, 3, BOX_WORD, ARMED_WORD)], [0] * 6, hex(site))
            self.assertEqual(row['values'][WORDS:], [0, 1, 0, 0, 0x1111, 0x2222, 0x3333], hex(site))

    def test_the_sites_are_every_end_of_the_field_session(self):
        self.assertEqual(BEFORE.count(layer.END_WRITE), len(layer.ENDS))
        # the one left is the write the replacement itself makes
        self.assertEqual(AFTER.count(layer.END_WRITE), 1)
        for site in layer.ENDS:
            self.assertEqual(AFTER[offset(AFTER, site, 1)], 0xe8, hex(site))

    def test_escape_and_return_do_nothing_while_the_refusal_box_is_open(self):
        prior = hotfix.jump_target(BEFORE, layer.SET_MODE)
        record = (f' mov eax,[regs+{ORDER["esp"]}]\n sub eax,[entry_esp]',)
        for back in layer.KEY_RETURNS:
            for box, visible, held, mode, way in ((1, 1, 1, 0, 'key'), (1, 0, 1, 0, 'prior'), (0, 1, 1, 0, 'prior'),
                                                  (1, 1, 0, 0, 'prior'), (1, 1, 1, 8, 'prior')):
                case = (bound_session(held=held) + f' mov dword ptr [oldbox],{layer.BOX_VTABLE:#x}\n'
                        f' mov byte ptr [oldbox+{layer.BOX_VISIBLE:#x}],{visible}\n'
                        f' mov dword ptr [{layer.BOX:#x}],{"offset oldbox" if box else 0}\n sub esp,0x40\n mov [entry_esp],esp\n'
                        f' push {mode}\n push {back:#x}\n push {layer.SET_MODE:#x}\n ret\n')
                (row,) = imgemu.run(AFTER, [case], {'key': back, 'prior': prior}, record, data=DATA + 'oldbox: .space 0x100\n',
                                    helpers=DEAD_STUB)
                # swallowed: back in the key handler with the argument popped; otherwise the earlier route gets the call as it was
                self.assertEqual((row['exit'], row['values'][0]), (way, 0 if way == 'key' else 0xfffffff8), (back, box, visible, held, mode))

    def test_an_ordinary_screen_change_keeps_the_earlier_route(self):
        prior = hotfix.jump_target(BEFORE, layer.SET_MODE)
        case = (bound_session() + f' mov dword ptr [{layer.BOX:#x}],0\n sub esp,0x40\n push 0\n push 0x471ab5\n push {layer.SET_MODE:#x}\n ret\n')
        (row,) = imgemu.run(AFTER, [case], {'prior': prior}, data=DATA, helpers=DEAD_STUB)
        self.assertEqual(row['exit'], 'prior')

    def test_the_clears_close_an_open_refusal_box(self):
        for site in layer.CALLS:
            case = (f' mov byte ptr [oldbox+0x40],0\n mov dword ptr [oldbox],{layer.BOX_VTABLE:#x}\n'
                    f' mov byte ptr [oldbox+{layer.BOX_VISIBLE:#x}],1\n mov dword ptr [{layer.BOX:#x}],offset oldbox\n'
                    f' push {hotfix.jump_target(AFTER, site):#x}\n ret\n')
            (row,) = imgemu.run(AFTER, [case], {'prior': hotfix.jump_target(BEFORE, site)},
                                (' movzx eax,byte ptr [oldbox+0x40]', f' mov eax,[{layer.BOX:#x}]'),
                                data=DATA + 'oldbox: .space 0x100\n', helpers=DEAD_STUB, patches=[BOX_CLOSE_STUB])
            self.assertEqual((row['exit'], row['values']), ('prior', [1, 0]))

    def test_the_three_clears_run_in_front_of_the_earlier_ones(self):
        dirty = words({n: 9 for n in range(WORDS) if n != BOX_WORD})    # the box pointer: only a box or nothing
        for site in layer.CALLS:
            way, marks, _ = through(hotfix.jump_target(AFTER, site), dirty, {'prior': hotfix.jump_target(BEFORE, site)})
            self.assertEqual((way, marks), ('prior', [0] * WORDS))


FIELD = field.build(field_abort.FIELD_PAGE)[1]
NEXT_SOLDIER = 0x0124 << 16 | 0x08


def jump_to(address, label):
    """At run time: the code at ``address`` continues at ``label`` of the test case."""
    return f' mov byte ptr [{address:#x}],0xe9\n mov eax,offset {label}\n sub eax,{address + 5:#x}\n mov [{address + 1:#x}],eax\n'


def done_in_the_update():
    """A gambling session whose Done has released the World, ended by the field session's own World update as every frame runs it; the
    frame's ticks follow.  No update head of a next frame has run: this is the game that is one frame behind its partner."""
    return (bound_session(opened_player=OWN) + f' mov dword ptr [{field.GAME:#x}],offset game\n mov dword ptr [{F + 8:#x}],offset game\n'
            f' mov dword ptr [{F + 40:#x}],1\n mov dword ptr [{D + 0x58:#x}],0\n mov dword ptr [{field.J:#x}],0\n'
            + jump_to(field.PREVIOUS[field.UPDATE], 'ended_now') + f' mov esi,offset world\n push {FIELD["update"]:#x}\n ret\nended_now:\n')


class OneFrameApart(unittest.TestCase):
    """V1.3 review 1, finding 1: the frame whose update ends the session also runs ticks.  A click in such a tick must be answered as on the
    partner's game, whose next frame has already begun."""
    GAME_DATA = DATA + 'game: .space 0x200\n'

    def test_the_update_leaves_no_mark_for_the_ticks(self):
        case = setup() + done_in_the_update() + ' jmp {back}\n'
        (row,) = imgemu.run(AFTER, [case], (), state() + (f' mov eax,[{F:#x}]',), data=self.GAME_DATA, helpers=DEAD_STUB)
        marks = row['values'][:WORDS]
        self.assertEqual(([marks[n] for n in (0, 1, 2, 3, ARMED_WORD)], row['values'][WORDS]), ([0] * 5, 0))

    def test_a_second_soldiers_click_on_the_gambler_opens_gambling(self):
        # before the fix: the stale mark answered the barter test and the admission opened an ordinary OFFER trade with a non-trader
        click = (dispatch_case().replace(f' mov dword ptr [initiator],{SOLDIER}\n', f' mov dword ptr [initiator],{NEXT_SOLDIER}\n'))
        first = (f' mov ecx,offset unit\n call {layer.CAN_BARTER:#x}\n mov [answer],eax\n')
        body = click.replace(' sub esp,0x100\n', done_in_the_update() + first + ' sub esp,0x100\n')
        (row,) = imgemu.run(AFTER, [body], DISPATCH_EXITS, state() + (' movzx eax,byte ptr [answer]',),
                            data=self.GAME_DATA + 'answer: .long 0\n', helpers=DEAD_STUB)
        marks = row['values'][:WORDS]
        self.assertEqual((row['values'][WORDS], row['exit']), (0, 'barter_test'))
        self.assertEqual((marks[0], marks[2], marks[3], marks[ARMED_WORD]), (PERSON, NEXT_SOLDIER, 0, 1))

    def test_the_same_soldiers_ordinary_trade_is_not_taken_for_gambling(self):
        # a person who trades and gambles: the next click binds the same soldier and person, and the windows must be Offer windows
        bind = (f' mov dword ptr [{F:#x}],1\n mov dword ptr [{F + 4:#x}],offset world\n mov dword ptr [{D + 12:#x}],{SOLDIER}\n'
                f' mov dword ptr [{D + 16:#x}],{PERSON}\n')
        case = (setup(barter=1) + done_in_the_update() + bind + ' push 0\n push 0x33\n push 0x22\n push 0x11\n'
                f' push {layer.FIRST_WINDOW_CALL:#x}\n ret\n')
        (row,) = imgemu.run(AFTER, [case], {'built': layer.WBARTER}, (f' mov eax,[regs+{ORDER["esp"]}]\n mov eax,[eax+16]',),
                            data=self.GAME_DATA, helpers=DEAD_STUB)
        self.assertEqual((row['exit'], row['values']), ('built', [0]))


class Windows(unittest.TestCase):
    def build(self, site, extra, constructor, depth):
        push = ' push 0\n push 0x33\n push 0x22\n push 0x11\n' if depth == 4 else ' push 0\n push 0x22\n push 0x11\n'
        record = tuple(f' mov eax,[regs+{ORDER["esp"]}]\n mov eax,[eax+{4 * n}]' for n in range(1, depth + 1))
        way, marks, args = through(site, extra + push, {'built': constructor}, record)
        self.assertEqual(way, 'built')
        return args, marks[6]

    def test_the_gamble_flag_of_both_constructors(self):
        for site, constructor, depth, given in ((layer.FIRST_WINDOW_CALL, layer.WBARTER, 4, [0x11, 0x22, 0x33]),
                                                (layer.TABLE_WINDOW_CALL, layer.WBARTER_TABLE, 3, [0x11, 0x22])):
            self.assertEqual(self.build(site, bound_session(), constructor, depth), (given + [1], 1))
            self.assertEqual(self.build(site, words({0: 0}), constructor, depth), (given + [0], 0))
            self.assertEqual(self.build(site, bound_session(person=PERSON + 1), constructor, depth), (given + [0], 0))


class Press(unittest.TestCase):
    def press(self, extra, scope=1):
        stub = (play.LIGHT_SCOPE, bytes((0xb8, scope, 0, 0, 0, 0xc3)))        # mov eax,scope ; ret
        case = (extra + ' sub esp,0x40\n mov [entry_esp],esp\n push 0x77\n push offset kept\n mov ecx,0x1111\n mov ebx,0x2222\n'
                f' push {play.BUTTON:#x}\n ret\nkept:\n mov [left],esp\n jmp {{back}}\n')
        (row,) = imgemu.run(AFTER, [case], {'earlier': play.BUTTON_SWALLOW, 'request': play.REQUEST},
                            state() + regs('ecx', 'ebx', 'ebp') + (' mov eax,[entry_esp]\n sub eax,[left]',),
                            data=DATA + 'left: .long 0\n', patches=[stub], helpers=DEAD_STUB)
        return row['exit'], row['values'][:WORDS], row['values'][WORDS:]

    def test_outside_a_gambling_session_as_before(self):
        way, marks, (ecx, ebx, _, _) = self.press(words({0: 0}))
        self.assertEqual((way, marks[7], ecx, ebx), ('earlier', 0, 0x1111, 0x2222))

    def test_in_a_gambling_session_it_is_a_request_with_opcode_5(self):
        way, marks, (ecx, ebx, ebp, _) = self.press(bound_session() + f' mov dword ptr [{play.APPLYING:#x}],0\n')
        self.assertEqual((way, marks[7], ecx, ebx, ebp), ('request', 1, 0x1111, 0x2222, play.PLAY))

    def test_swallowed_while_applying_or_out_of_scope(self):
        for applying, scope in ((1, 1), (0, 0)):
            way, marks, (_, _, _, left) = self.press(bound_session() + f' mov dword ptr [{play.APPLYING:#x}],{applying}\n', scope)
            # ret 4: back at the caller with its one argument gone
            self.assertEqual((way, marks[7], left), ('returned', 0, 0))


class Receiver(unittest.TestCase):
    def test_opcodes(self):
        exits = {'ok': play.OPCODE_OK, 'reject': play.REJECT}
        for gambling, allowed in ((True, {1, 2, 5}), (False, {1, 2, 3})):
            session = bound_session() if gambling else words({0: 0})
            for code in (0, 1, 2, 3, 5, 6, 0x80000000):
                way, marks, _ = through(play.OPCODE, session + f' mov eax,{code}\n', exits)
                self.assertEqual((way, marks[9]), ('ok', 0) if code in allowed else ('reject', 1), (gambling, code))

    def test_the_stage_flag_is_the_sessions(self):
        exits = {'ok': play.FLAG_OK, 'reject': play.REJECT}
        for gambling in (False, True):
            session = bound_session() if gambling else words({0: 0})
            for flag in (0, 1, 2):
                way, _, _ = through(play.FLAG, session + f' mov dword ptr [{play.RECEIVED_FLAG:#x}],{flag}\n', exits)
                self.assertEqual(way, 'ok' if flag == int(gambling) else 'reject', (gambling, flag))

    def test_apply_is_the_original_play_or_offer(self):
        for code, way_expected in ((5, 'play'), (3, 'offer')):
            extra = f' mov dword ptr [{play.RECEIVED_OPCODE:#x}],{code}\n mov dword ptr [{play.TABLE_WINDOW:#x}],0x7788\n'
            way, _, (ecx, argument) = through(play.APPLY, extra, {'play': play.GAMBLE_PLAY, 'offer': play.OFFER},
                                              regs('ecx') + (f' mov eax,[regs+{ORDER["esp"]}]\n mov eax,[eax+4]',))
            self.assertEqual((way, ecx), (way_expected, 0x7788))
            if way == 'offer':
                self.assertEqual(argument, 0)

    def test_apply_returns_to_the_receiver(self):
        stubs = [(play.GAMBLE_PLAY, b'\xc3'), (play.OFFER, b'\xc2\x04\x00')]
        for code, played in ((5, 1), (3, 0)):
            case = (f' sub esp,0x40\n mov [entry_esp],esp\n mov dword ptr [{play.RECEIVED_OPCODE:#x}],{code}\n push {play.APPLY:#x}\n ret\n')
            (row,) = imgemu.run(AFTER, [case], {'applied': play.APPLIED},
                                state() + regs('esp') + (' mov eax,[entry_esp]',), data=DATA, patches=stubs, helpers=DEAD_STUB)
            self.assertEqual((row['exit'], row['values'][8], row['values'][WORDS]), ('applied', played, row['values'][WORDS + 1]))


UNREADABLE_STUB = 'unreadable: xor eax,eax\n ret 8\n'                 # IsBadReadPtr: everything is readable
ACTOR_DATA = DATA + 'soldier: .space 0x1100\nactor_vtable: .space 0x900\n'
SOLDIER_INDEX, SOLDIER_SERIAL = 0x0123, 0x07
FIELDS = ((layer.HANDLE, None), (play.ID, None), (play.COUNTER, 100), (play.MOOD, 40), (0xc4d + play.CHARISMA, 5),
          (0xc4d + play.LUCK, 6), (0xc4d + play.GAMBLING, 50))


class Box(unittest.TestCase):
    """The message box of ``0x6602b0``: without its nested loop only while a gambling session applies an action."""
    STUBS = ''.join(f'{name}: mov eax,[calls]\n shl eax,4\n or eax,{code}\n mov [calls],eax\n ret{pop}\n'
                    for name, code, pop in (('create', 1, ''), ('size', 2, ''), ('place', 3, ''), ('modal', 4, ''))) + DEAD_STUB

    def show(self, extra, applying):
        # the box object in ESI, its vtable's four methods and the GUI manager's show() recorded
        case = extra + f' mov dword ptr [{play.APPLYING:#x}],{applying}\n'
        case += (' mov dword ptr [calls],0\n mov esi,offset thebox\n mov dword ptr [thebox],offset boxvt\n'
                 ' mov dword ptr [thebox+0xb7],0x5150\n mov dword ptr [boxvt+0xc],offset create\n mov dword ptr [boxvt+0x114],offset size\n'
                 ' mov dword ptr [boxvt+0xa4],offset place\n mov dword ptr [boxvt+0x2c],offset modal\n'
                 f' sub esp,0x20\n push {play.BOX_SHOW:#x}\n ret\n')
        data = DATA + 'thebox: .space 0x100\nboxvt: .space 0x200\ncalls: .long 0\n'
        (row,) = imgemu.run(AFTER, [case], {'shown': play.BOX_SHOWN, 'manager': play.SHOW_MODAL},
                            (' mov eax,[calls]', f' mov eax,[{layer.BOXES:#x}]', f' mov eax,[regs+{ORDER["ecx"]}]',
                             f' mov eax,[regs+{ORDER["esp"]}]\n mov eax,[eax+8]', f' mov eax,[regs+{ORDER["esp"]}]\n mov eax,[eax+4]',
                             ' mov eax,offset thebox'), data=data, helpers=self.STUBS)
        return row['exit'], row['values']

    def test_in_an_applied_gambling_action_the_manager_is_asked_without_the_loop(self):
        way, (calls, _, ecx, loop, box, address) = self.show(bound_session(), 1)
        self.assertEqual((way, calls, ecx, loop, box), ('manager', 0x123, 0x5150, 0, address))

    def test_otherwise_the_stock_method(self):
        for extra, applying in ((bound_session(), 0), (words({0: 0}), 1), (words({0: 0}), 0)):
            way, (calls, boxes, *_) = self.show(extra, applying)
            self.assertEqual((way, calls, boxes), ('shown', 4, 0))

    def close(self, site, extra, exits, visible=1, vtable=layer.BOX_VTABLE):
        """An earlier box is open: how often the box's close method ran, on which object, and the pointer kept."""
        case = (extra + f' mov dword ptr [oldbox],{vtable:#x}\n mov byte ptr [oldbox+{layer.BOX_VISIBLE:#x}],{visible}\n'
                f' mov dword ptr [{layer.BOX:#x}],offset oldbox\n mov dword ptr [closed],0\n mov dword ptr [closedbox],0\n')
        if site == play.BOX_SHOW:
            case += (f' mov dword ptr [{play.APPLYING:#x}],1\n mov dword ptr [calls],0\n mov esi,offset thebox\n'
                     ' mov dword ptr [thebox],offset boxvt\n mov dword ptr [boxvt+0xc],offset create\n'
                     ' mov dword ptr [boxvt+0x114],offset size\n mov dword ptr [boxvt+0xa4],offset place\n')
        # the close method and the manager are replaced in the mapped image by recorders (the originals need a whole GUI)
        for address, label in ((layer.BOX_CLOSE, 'closing'), (play.SHOW_MODAL, 'modal_done')):
            case += f' mov byte ptr [{address:#x}],0xe9\n mov eax,offset {label}\n sub eax,{address + 5:#x}\n mov [{address + 1:#x}],eax\n'
        case += f' sub esp,0x20\n push {site:#x}\n ret\n'
        data = DATA + 'thebox: .space 0x100\nboxvt: .space 0x200\noldbox: .space 0x100\ncalls: .long 0\nclosed: .long 0\nclosedbox: .long 0\n'
        record = (' mov eax,[closed]', ' mov eax,[closedbox]\n sub eax,offset oldbox', f' mov eax,[{layer.BOX:#x}]\n sub eax,offset thebox')
        stubs = self.STUBS + 'closing: inc dword ptr [closed]\n mov [closedbox],ecx\n ret\nmodal_done: ret 8\n'
        (row,) = imgemu.run(AFTER, [case], exits, record, data=data, helpers=stubs)
        return row['exit'], row['values']

    def test_a_new_refusal_replaces_the_box_still_open(self):
        way, (closed, which, kept) = self.close(play.BOX_SHOW, bound_session(), {'shown': play.BOX_SHOWN})
        self.assertEqual((way, closed, which, kept), ('shown', 1, 0, 0))

    def test_the_end_of_the_session_closes_an_open_box_only(self):
        for visible, vtable, ran in ((1, layer.BOX_VTABLE, 1), (0, layer.BOX_VTABLE, 0), (1, 0x123456, 0)):
            for site in layer.ENDS:
                way, (closed, _, _) = self.close(site, bound_session(), {'next': site + len(layer.END_WRITE)}, visible, vtable)
                self.assertEqual((way, closed), ('next', ran), (hex(site), visible, vtable))

    def test_the_box_pointer_does_not_outlive_the_box(self):
        """V1.3 review 1, finding 2.  The game frees a message box through its deleting destructor, whichever way it was closed (OK by mouse
        or key, our close, the game's clean-up): the vtable's first entry, and the thunk of its second base."""
        self.assertEqual(int.from_bytes(AFTER[offset(AFTER, layer.BOX_VTABLE, 4):][:4], 'little'), 0x665910)
        stubs = [(layer.BOX_DESTRUCTOR, b'\xc3'), (0x6c4e50, b'\xc3')]
        for entry, adjust in ((0x665910, 0), (0x6669a0, 0x10)):
            for named, kept in (('oldbox', 0), ('other', 1)):
                case = (f' mov dword ptr [{layer.BOX:#x}],offset {named}\n mov ecx,offset oldbox+{adjust}\n push 1\n push offset back_here\n'
                        f' push {entry:#x}\n ret\nback_here: jmp {{back}}\n')
                (row,) = imgemu.run(AFTER, [case], (), (f' mov eax,[{layer.BOX:#x}]\n sub eax,offset other',
                                                       f' mov eax,[{layer.BOX:#x}]'),
                                    data=DATA + 'oldbox: .space 0x100\nother: .space 0x100\n', helpers=DEAD_STUB, patches=stubs)
                offset_of_other, pointer = row['values']
                self.assertEqual((pointer != 0, offset_of_other == 0), (bool(kept), bool(kept)), (hex(entry), named))


class Hash(unittest.TestCase):
    def mix(self, gambling=True, change=None, person=PERSON):
        """change: (who, offset, value) applied after the defaults; returns (exit, EBX)."""
        case = (f' mov dword ptr [0x7fc13c],offset unreadable\n'
                f' mov dword ptr [0x8bc214],0x1234\n mov dword ptr [{D + 4:#x}],offset world\n'
                f' mov dword ptr [world+0x743],offset slots\n mov dword ptr [world+0x747],offset slots+0x2000\n'
                f' mov dword ptr [actor_vtable+0x57c],{play.STATS:#x}\n')
        for who, index, serial, handle in (('unit', INDEX, SERIAL, PERSON), ('soldier', SOLDIER_INDEX, SOLDIER_SERIAL, SOLDIER)):
            case += (f' mov dword ptr [slots+{index * 8}],offset {who}\n mov word ptr [slots+{index * 8 + 6}],{serial}\n'
                     f' mov dword ptr [{who}],offset actor_vtable\n mov dword ptr [{who}+{layer.HANDLE:#x}],{handle}\n'
                     f' mov word ptr [{who}+{play.ID}],{index}\n')
            case += ''.join(f' mov dword ptr [{who}+{at:#x}],{value}\n' for at, value in FIELDS[2:])
        if change:
            who, at, value = change
            case += f' mov dword ptr [{who}+{at:#x}],{value}\n'
        case += bound_session(person=person) if gambling else words({0: 0})
        if gambling:
            case += f' mov dword ptr [{layer.WORLD:#x}],offset world\n'
        case += f' mov ebx,0xabcd0000\n push {play.MIX:#x}\n ret\n'
        # the slot table of the test is small: the soldier's index must lie inside it
        (row,) = imgemu.run(AFTER, [case], {'mixed': play.MIXED, 'bad': play.HASH_BAD}, regs('ebx'), data=ACTOR_DATA, helpers=UNREADABLE_STUB + DEAD_STUB)
        return row['exit'], row['values'][0]

    def test_a_trade_is_hashed_as_before(self):
        self.assertEqual(self.mix(gambling=False), ('mixed', 0xabcd0000 ^ 0x1234))

    def test_every_value_of_the_play_changes_the_hash_of_both(self):
        way, base = self.mix()
        self.assertEqual(way, 'mixed')
        self.assertNotEqual(base, 0xabcd0000 ^ 0x1234)
        seen = {base}
        for who in ('unit', 'soldier'):
            for at, value in ((play.COUNTER, 101), (play.ID, 0x999), (play.MOOD, 39), (0xc4d + play.CHARISMA, 6),
                              (0xc4d + play.LUCK, 7), (0xc4d + play.GAMBLING, 51)):
                way, other = self.mix(change=(who, at, value))
                self.assertEqual(way, 'mixed')
                seen.add(other)
        self.assertEqual(len(seen), 13)

    def test_an_actor_that_does_not_resolve_fails_the_hash(self):
        self.assertEqual(self.mix(change=('unit', layer.HANDLE, 1))[0], 'bad')
        self.assertEqual(self.mix(change=('soldier', layer.HANDLE, 1))[0], 'bad')


# ---------------- the original's play routine 0x455e70 with stubbed actors, on the untouched and on the co-op image ----------------
PLAY_DATA = ('world: .space 0x800\nslots: .space 0x100\nplayer: .space 0x1100\nmerchant: .space 0x1100\nbox: .space 0x100\n'
             'vtable: .space 0x900\nboxvt: .space 0x900\nwindow: .space 0x200\nmine: .space 0x200\ntheirs: .space 0x200\n'
             'sentinel: .space 0x40\n')
STUBS = ('alive: mov eax,1\n ret\ngoods: mov eax,[esp+4]\n mov dword ptr [eax],0x30033\n ret 4\n'
         'items: mov eax,[esp+4]\n mov dword ptr [sentinel],offset sentinel\n mov dword ptr [sentinel+4],offset sentinel\n'
         ' mov dword ptr [eax],0\n mov dword ptr [eax+4],offset sentinel\n mov dword ptr [eax+8],0\n ret 4\n')
# no thread block in the harness: the routine's exception frame is skipped; the box lists are empty (head at +4) and nothing is freed
PLAY_PATCHES = [(0x455e77, b'\x90' * 6), (0x455e7e, b'\x90' * 7), (0x45698a, b'\x90' * 7), (0x6c4e50, b'\xc3')]
ROLL_EXITS = dict(roll=0x456233, sentence=0x456736, no_more=0x456746, gone=0x456980)


def play_setup(mine, theirs, skill, their_skill, luck, their_luck, charisma, mood, counter, identity):
    text = (f' mov dword ptr [{layer.WORLD:#x}],offset world\n mov dword ptr [world+0x743],offset slots\n'
             f' or byte ptr [0x8bce99],1\n mov dword ptr [0x8bc210],0x10011\n mov dword ptr [0x8bc20c],0x20022\n')
    for index, serial, who, table in ((1, 0x11, 'player', 'vtable'), (2, 0x22, 'merchant', 'vtable'), (3, 0x33, 'box', 'boxvt')):
        text += (f' mov dword ptr [slots+{index * 8}],offset {who}\n mov word ptr [slots+{index * 8 + 6}],{serial}\n'
                 f' mov dword ptr [{who}],offset {table}\n')
    text += (f' mov dword ptr [vtable+0xdc],offset alive\n mov dword ptr [vtable+0x57c],{play.STATS:#x}\n'
             f' mov dword ptr [vtable+0x658],offset goods\n mov dword ptr [boxvt+0x648],offset items\n'
             f' mov dword ptr [window+0x104],offset mine\n mov dword ptr [window+0x108],offset theirs\n'
             f' mov dword ptr [mine+0x147],{mine}\n mov dword ptr [theirs+0x147],{theirs}\n'
             f' mov dword ptr [player+{0xc4d + play.GAMBLING:#x}],{skill}\n mov dword ptr [merchant+{0xc4d + play.GAMBLING:#x}],{their_skill}\n'
             f' mov dword ptr [player+{0xc4d + play.LUCK:#x}],{luck}\n mov dword ptr [merchant+{0xc4d + play.LUCK:#x}],{their_luck}\n'
             f' mov dword ptr [player+{0xc4d + play.CHARISMA:#x}],{charisma}\n mov dword ptr [merchant+{play.MOOD:#x}],{mood}\n'
             f' mov dword ptr [merchant+{play.COUNTER:#x}],{counter}\n mov word ptr [merchant+{play.ID}],{identity}\n')
    return text


def grid(count):
    pick = random.Random(13).choice
    for _ in range(count):
        yield dict(mine=pick((0, 1, 50, 100, 101, 350, 900, 5000)), theirs=pick((0, 1, 60, 100, 500, 5000)),
                   skill=pick((0, 12, 60, 150, 200)), their_skill=pick((0, 30, 110, 200)), luck=pick((1, 5, 10)),
                   their_luck=pick((1, 5, 10)), charisma=pick((1, 4, 10)), mood=pick((-100, -20, 0, 25, 70, 130)),
                   counter=pick((0, 1, 77, 1000, 0x7fffffff)), identity=pick((5, 600, 0xffff)))


class OriginalPlay(unittest.TestCase):
    """``0x455e70`` behaves in the co-op image as in the untouched original: roll, chance, refusal sentence, mood and counter."""

    def run_grid(self, image, cases, exits, full):
        tail = ' mov ecx,offset window\n call 0x455e70\n jmp {back}\n' if full else ' mov ecx,offset window\n sub esp,4\n mov dword ptr [esp],0\n jmp 0x455e70\n'
        record = regs('eax', 'ebx', 'edx', 'ebp', 'edi') + (f' mov eax,[merchant+{play.MOOD:#x}]', f' mov eax,[merchant+{play.COUNTER:#x}]',
                                                           ' mov eax,[0x8bcf14]')
        return imgemu.run(image, [play_setup(**case) + tail for case in cases], exits, record, data=PLAY_DATA, patches=PLAY_PATCHES, helpers=STUBS)

    def test_roll_chance_and_refusal_over_a_grid(self):
        cases = list(grid(400))
        stock = self.run_grid(STOCK, cases, ROLL_EXITS, False)
        coop = self.run_grid(AFTER, cases, ROLL_EXITS, False)
        kinds = {}
        for case, a, b in zip(cases, stock, coop):
            eax, ebx, edx, ebp, edi, mood, counter, rolled = a['values']
            self.assertEqual(a['exit'], b['exit'], case)
            kinds[a['exit']] = kinds.get(a['exit'], 0) + 1
            picked = dict(roll=(2, 3, 4, 6, 7), sentence=(0, 3, 5, 6), no_more=(3, 5, 6), gone=())[a['exit']]
            self.assertEqual([a['values'][n] for n in picked], [b['values'][n] for n in picked], case)
        self.assertNotIn('gone', kinds)
        self.assertGreater(kinds['roll'], 100, kinds)
        self.assertGreater(kinds.get('sentence', 0) + kinds.get('no_more', 0), 40, kinds)

    def test_mood_and_counter_after_the_whole_play(self):
        cases = [case for case in grid(600)]
        roll = self.run_grid(STOCK, cases, ROLL_EXITS, False)
        cases = [case for case, row in zip(cases, roll) if row['exit'] == 'roll'][:120]
        stock = self.run_grid(STOCK, cases, {}, True)
        coop = self.run_grid(AFTER, cases, {}, True)
        moved = 0
        for case, a, b in zip(cases, stock, coop):
            self.assertEqual(a['values'][5:], b['values'][5:], case)
            moved += a['values'][5] != case['mood'] & 0xffffffff
        self.assertGreater(moved, 30)

    def test_empty_boxes_are_played_not_refused(self):
        # DESIGN.md expected a refusal; the original rolls with a share of 0
        case = dict(mine=0, theirs=0, skill=50, their_skill=50, luck=5, their_luck=5, charisma=5, mood=0, counter=0, identity=9)
        (row,) = self.run_grid(STOCK, [case], ROLL_EXITS, False)
        self.assertEqual((row['exit'], row['values'][3]), ('roll', 0))


class Structure(unittest.TestCase):
    def test_each_layer_changes_its_sites_and_appends_one_page(self):
        for module, before, after in ((layer, BEFORE, SESSION), (play, SESSION, AFTER)):
            allowed = {i for site, length in module.HOOK_SPANS
                       for i in range(offset(before, site, length), offset(before, site, length) + length)}
            changed = {i for i in range(0x1000, len(before)) if after[i] != before[i]}
            self.assertTrue(changed and changed <= allowed, module.__name__)
            self.assertEqual(len(after) - len(before), hotfix.PAGE)
            with self.assertRaises(ValueError):
                module._append(after)


if __name__ == '__main__':
    unittest.main()
