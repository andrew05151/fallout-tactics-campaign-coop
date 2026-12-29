"""V1.3 gambling from the conversation window: ``campaign_gamble_talk`` (whole image, qemu)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_field_barter as field
from tools import campaign_gamble_session as session
from tools import campaign_gamble_talk as layer
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_gamble_talk')
RECORD = layer.RECORDS[3]
WINDOW = 0x5150
SERIAL, INDEX = 0x14, 0x24b
PERSON = INDEX << 16 | SERIAL
SOLDIER = 0x0123 << 16 | 0x07
OWN, OTHER = 0x11, 0x22
STATE_WORDS = 13
W = {name: n for n, name in enumerate(('world', 'soldier', 'person', 'record', 'at', 'lost', 'tick', 'wishes', 'sent', 'dropped',
                                       'orders', 'opened', 'refused'))}
ORDER = {name: 4 * n for n, name in enumerate(imgemu.REGS)}
TICK_STUB = 'clock: mov eax,[now]\n ret\n'
DEAD_STUB = 'dead: mov eax,[is_dead]\n ret\n'
# Player::barter(soldier, person): note both, and bind the trade session the way an admission does
BARTER_STUB = (f'barter: mov eax,[{session.ARMED:#x}]\n mov [got_armed],eax\n mov eax,[esp+4]\n mov [got_soldier],eax\n mov eax,[esp+8]\n mov [got_person],eax\n inc dword ptr [barters]\n'
               f' cmp dword ptr [binds],0\n je barter_out\n mov dword ptr [{session.F:#x}],1\n mov dword ptr [{session.F + 4:#x}],offset world\n'
               f' mov eax,[got_soldier]\n mov [{session.D + 12:#x}],eax\n mov eax,[got_person]\n mov [{session.D + 16:#x}],eax\n'
               'barter_out: ret 8\n')
DATA = ('entry_esp: .long 0\nworld: .space 0x800\nslots: .space 0x2000\nunit: .space 0x1100\nsoldier: .space 0x1100\n'
        'players: .space 0x600\nplayer: .long 0\nplayer_vt: .space 0x40\ngame: .space 0x200\nclient: .space 0x300\n'
        'record: .space 32\nhandle: .long 0\nis_dead: .long 0\nnow: .long 0\nbinds: .long 1\nbarters: .long 0\n'
        'got_soldier: .long 0\ngot_person: .long 0\ngot_armed: .long 0\ndummy: .long dummy,dummy,dummy,dummy\n')


def state():
    return tuple(f' mov eax,[{layer.W + 4 * n:#x}]' for n in range(STATE_WORDS))


def put(**values):
    return ''.join(f' mov dword ptr [{layer.W + 4 * W[name]:#x}],{value}\n' for name, value in values.items())


def base(coop=1, context=3, mp=1):
    return (f' mov dword ptr [{layer.COOP:#x}],{coop}\n mov dword ptr [{layer.CONTEXT:#x}],{context}\n'
            f' mov dword ptr [{layer.WORLD:#x}],offset world\n mov byte ptr [world+{layer.MULTIPLAYER:#x}],{mp}\n'
            f' mov dword ptr [{layer.GET_TIME:#x}],offset clock\n')


def conversation(record=RECORD, held=1, leads=1, closing=0, phase=2, window=WINDOW, completed=0, world='offset world'):
    fields = {0: phase, 4: world, 0xc: SOLDIER, 0x10: PERSON, 0x24: window, 0x58: held, 0xac: leads, 0xb4: closing, 0xd4: completed}
    return ''.join(f' mov dword ptr [{record + at:#x}],{value}\n' for at, value in fields.items())


def done_stub(record=RECORD, accepted=True):
    """The shared DONE (0x4cffd0): the conversation's own route sets the close word when it accepts."""
    code = (b'\xc7\x05' + (record + 0xb4).to_bytes(4, 'little') + (1).to_bytes(4, 'little')) if accepted else b''
    return layer.SPEECH_DONE, code + b'\x31\xc0\xc2\x04\x00'


def one(case, exits, record=(), patches=(), image=AFTER):
    (row,) = imgemu.run(image, [case], exits, record, data=DATA, helpers=TICK_STUB + DEAD_STUB + BARTER_STUB, patches=list(patches))
    return row


class Enable(unittest.TestCase):
    def way(self, **kw):
        case = base(**kw) + f' mov eax,offset world\n push {layer.ENABLE:#x}\n ret\n'
        return one(case, {'test': layer.ENABLE_STOCK, 'grey': layer.ENABLE_GREY})['exit']

    def test_co_op_shared_conversations_ask_the_original_test(self):
        for context in (1, 2, 3):
            self.assertEqual(self.way(context=context), 'test', context)

    def test_elsewhere_as_before(self):
        for kw in (dict(context=0), dict(context=4), dict(coop=0), dict(coop=2)):
            self.assertEqual(self.way(**kw), 'grey', kw)
        for kw in (dict(mp=0, coop=0), dict(mp=0, coop=1, context=0)):
            self.assertEqual(self.way(**kw), 'test', kw)


class Press(unittest.TestCase):
    def press(self, extra='', patch=None, window=WINDOW, **kw):
        case = (base(**kw) + conversation() + extra + ' mov dword ptr [now],7000\n sub esp,0x40\n mov [entry_esp],esp\n'
                f' push 0x99\n push offset back_here\n mov ecx,{window}\n mov esi,0x3333\n push {layer.PRESS:#x}\n ret\n'
                'back_here:\n mov [left],esp\n jmp {back}\n')
        record = state() + (' mov eax,[entry_esp]\n sub eax,[left]', f' mov eax,[{RECORD + 0xb4:#x}]')
        (row,) = imgemu.run(AFTER, [case], {'stock': layer.PRESS_NEXT}, record, data=DATA + 'left: .long 0\n',
                            helpers=TICK_STUB + DEAD_STUB + BARTER_STUB, patches=[patch or done_stub()])
        values = row['values']
        return row['exit'], values[:STATE_WORDS], values[STATE_WORDS:]

    def test_the_leading_player_closes_the_conversation_and_wishes(self):
        way, marks, (left, closing) = self.press()
        self.assertEqual((way, left, closing), ('returned', 0, 1))
        self.assertEqual(marks[W['soldier']:W['person'] + 1], [SOLDIER, PERSON])
        self.assertEqual((marks[W['record']], marks[W['at']], marks[W['tick']], marks[W['wishes']]), (RECORD, 7000, 0, 1))
        self.assertNotEqual(marks[W['world']], 0)

    def test_nothing_for_the_other_player_or_out_of_phase(self):
        for kw in (dict(extra=conversation(leads=0)), dict(extra=conversation(held=0)), dict(extra=conversation(phase=1)),
                   dict(extra=conversation(closing=1)), dict(window=WINDOW + 4), dict(extra=conversation(world=0x4444)),
                   dict(extra=f' mov dword ptr [{session.PERSON:#x}],5\n'), dict(context=4)):
            way, marks, (left, _) = self.press(**kw)
            self.assertEqual((way, left, marks[W['world']], marks[W['wishes']]), ('returned', 0, 0, 0), kw)

    def test_a_done_that_is_not_accepted_leaves_no_wish(self):
        way, marks, (left, closing) = self.press(patch=done_stub(accepted=False))
        self.assertEqual((way, left, closing, marks[W['world']], marks[W['wishes']]), ('returned', 0, 0, 0, 0))

    def test_outside_co_op_the_original_handler(self):
        for kw in (dict(mp=0, coop=0), dict(coop=0), dict(coop=2)):
            way, marks, (_, closing) = self.press(**kw)
            self.assertEqual((way, marks[W['world']], closing), ('stock', 0, 0), kw)


def client(queues=1):
    return (f' mov dword ptr [{layer.GAME:#x}],offset game\n mov dword ptr [game+0xfe],offset client\n'
            f' mov dword ptr [client],{layer.CLIENT_VTABLE:#x}\n mov byte ptr [client+{layer.QUEUES:#x}],{queues}\n')


def wish(at=1000, lost=0, tick=0, world='offset world', record=RECORD):
    return put(world=world, soldier=SOLDIER, person=PERSON, record=record, at=at, lost=lost, tick=tick)


class Send(unittest.TestCase):
    PRIOR = hotfix.jump_target(BEFORE, layer.HEAD)
    GATE = hotfix.jump_target(BEFORE, layer.APPEND)

    def frame(self, extra, tick=100, now=1500, queues=1, lost=0):
        case = (base() + client(queues) + f' mov dword ptr [world+{layer.TICK:#x}],{tick}\n mov dword ptr [now],{now}\n'
                f' mov dword ptr [{layer.LOST:#x}],{lost}\n' + extra + f' mov esi,offset world\n push {layer.HEAD:#x}\n ret\n')
        # at the order append (below the gate): [esp+4] the handle pointer, [esp+8] the record
        # (at the other exit the registers are anything: read a harmless dummy instead)
        here = f' mov ecx,offset dummy\n cmp dword ptr [reached],1\n cmovne eax,ecx\n'
        sent = tuple(f' mov eax,[regs+{ORDER["esp"]}]\n{here} mov eax,[eax+{at}]\n mov eax,[eax+{field}]' for at, field in
                     ((4, 0), (8, 0), (8, 3))) + (f' mov eax,[regs+{ORDER["ecx"]}]\n{here} mov eax,[eax]',)
        row = one(case, {'update': self.PRIOR, 'order': self.GATE}, state() + sent)
        return row['exit'], row['values'][:STATE_WORDS], row['values'][STATE_WORDS:]

    def test_nothing_while_the_conversation_holds(self):
        for extra in (wish() + conversation(held=1, closing=1, completed=0), wish() + conversation(held=0, completed=0)):
            way, marks, _ = self.frame(extra)
            self.assertEqual((way, marks[W['world']] != 0, marks[W['tick']], marks[W['sent']]), ('update', True, 0, 0))

    def test_two_ticks_after_it_is_over_one_order_goes_out(self):
        over = conversation(held=0, completed=1)
        way, marks, _ = self.frame(wish() + over, tick=100)
        self.assertEqual((way, marks[W['tick']], marks[W['sent']]), ('update', 101, 0))
        way, marks, _ = self.frame(wish(tick=101) + over, tick=101)
        self.assertEqual((way, marks[W['sent']]), ('update', 0))
        way, marks, (handle, first, person, vtable) = self.frame(wish(tick=101) + over, tick=102)
        self.assertEqual((way, marks[W['world']], marks[W['sent']], marks[W['dropped']]), ('order', 0, 1, 0))
        self.assertEqual((handle, first & 0xff, person, vtable), (SOLDIER, layer.ORDER_TYPE, PERSON, layer.CLIENT_VTABLE))

    def test_a_record_that_was_reset_is_over(self):
        way, marks, _ = self.frame(wish(tick=50) + conversation(phase=0, held=0), tick=60)
        self.assertEqual((way, marks[W['sent']]), ('order', 1))

    def test_a_client_that_does_not_queue_is_waited_for(self):
        way, marks, _ = self.frame(wish(tick=50) + conversation(held=0, completed=1), tick=60, queues=0)
        self.assertEqual((way, marks[W['world']] != 0, marks[W['sent']]), ('update', True, 0))

    def test_the_wish_is_dropped_and_nothing_sent(self):
        over = conversation(held=0, completed=1)
        for case in (dict(extra=wish(world=0x4444) + over), dict(extra=wish() + over, lost=1),
                     dict(extra=wish() + over, now=1001 + layer.LIMIT_MS),
                     dict(extra=wish() + over + f' mov dword ptr [{RECORD + 0xc:#x}],7\n'),
                     dict(extra=wish() + over + f' mov dword ptr [{RECORD + 0x10:#x}],7\n')):
            way, marks, _ = self.frame(**case)
            self.assertEqual((way, marks[W['world']], marks[W['sent']], marks[W['dropped']]), ('update', 0, 0, 1), case)

    def test_without_a_wish_nothing(self):
        way, marks, _ = self.frame('')
        self.assertEqual((way, marks), ('update', [0] * STATE_WORDS))


class OtherOrder(unittest.TestCase):
    def append(self, kind, index, pending=True):
        case = (base() + (wish() if pending else '') + f' mov byte ptr [record],{kind}\n mov dword ptr [handle],{index << 16 | 7}\n'
                f' push offset record\n push offset handle\n push offset back_here\n push {layer.APPEND:#x}\n ret\nback_here: jmp {{back}}\n')
        row = one(case, {'gate': hotfix.jump_target(BEFORE, layer.APPEND)}, state())
        return row['exit'], row['values']

    def test_another_order_for_that_soldier_cancels(self):
        for kind in (0x17, 0x01):
            way, marks = self.append(kind, SOLDIER >> 16)
            self.assertEqual((way, marks[W['world']], marks[W['dropped']]), ('gate', 0, 1), kind)

    def test_its_own_order_and_other_soldiers_do_not(self):
        for kind, index in ((layer.ORDER_TYPE, SOLDIER >> 16), (0x17, (SOLDIER >> 16) + 1)):
            way, marks = self.append(kind, index)
            self.assertEqual((way, marks[W['world']] != 0, marks[W['dropped']]), ('gate', True, 0), (kind, index))
        self.assertEqual(self.append(0x17, SOLDIER >> 16, pending=False), ('gate', [0] * STATE_WORDS))


class Execute(unittest.TestCase):
    PRIOR = hotfix.jump_target(BEFORE, layer.DISPATCH)

    def order(self, extra='', kind=layer.ORDER_TYPE, gambler=1, dead=0, hp=50, soldier_hp=50, person=PERSON, binds=1, relation=0, **kw):
        teams = (f' mov dword ptr [world+0x733],offset players\n mov dword ptr [world+0x737],offset players+{0x15d * 4}\n'
                 f' mov word ptr [players+{0x15d + 0x39}],1\n mov word ptr [players+{0x15d * 2 + 0x39}],2\n'
                 f' mov byte ptr [world+{0x571 + 9 * 1 + 2:#x}],{relation}\n mov byte ptr [world+{0x571 + 9 * 2 + 1:#x}],{relation}\n')
        case = (base(**kw) + teams + f' mov dword ptr [world+0x743],offset slots\n mov dword ptr [world+0x747],offset slots+0x2000\n'
                f' mov dword ptr [world+0x2b9],offset player\n mov dword ptr [player],offset player_vt\n'
                f' mov dword ptr [player_vt+0x28],offset barter\n mov dword ptr [{layer.ACTOR_VTABLE + 0x29c:#x}],offset dead\n'
                f' mov dword ptr [slots+{INDEX * 8}],offset unit\n mov word ptr [slots+{INDEX * 8 + 6}],{SERIAL}\n'
                f' mov dword ptr [unit],{layer.ACTOR_VTABLE:#x}\n mov dword ptr [unit+{layer.HANDLE:#x}],{PERSON}\n'
                f' mov dword ptr [unit+{layer.HITPOINTS:#x}],{hp}\n mov dword ptr [unit+{layer.OWNER:#x}],2\n'
                f' mov byte ptr [unit+0x1058],{gambler}\n mov dword ptr [is_dead],{dead}\n'
                f' mov dword ptr [soldier],{layer.ACTOR_VTABLE:#x}\n mov dword ptr [soldier+{layer.HANDLE:#x}],{SOLDIER}\n'
                f' mov dword ptr [soldier+{layer.HITPOINTS:#x}],{soldier_hp}\n mov dword ptr [soldier+{layer.OWNER:#x}],1\n'
                f' mov byte ptr [record],{kind}\n mov dword ptr [record+3],{person}\n mov dword ptr [binds],{binds}\n'
                f' mov dword ptr [{session.OWN_ID:#x}],{OWN}\n mov dword ptr [{session.OTHER_ID:#x}],{OTHER}\n'
                f' mov dword ptr [{session.IS_INITIATOR:#x}],0\n' + extra
                + f' sub esp,0x40\n mov [entry_esp],esp\n mov ecx,offset soldier\n mov edx,offset record\n mov ebx,0x1111\n mov esi,0x2222\n'
                f' push {layer.DISPATCH:#x}\n ret\n')
        record = state() + tuple(f' mov eax,[{session.W + 4 * n:#x}]' for n in range(6)) + (
            ' mov eax,[barters]', ' mov eax,[got_soldier]', ' mov eax,[got_person]',
            f' mov eax,[regs+{ORDER["ebx"]}]', f' mov eax,[regs+{ORDER["esi"]}]',
            f' mov eax,[entry_esp]\n sub eax,[regs+{ORDER["esp"]}]', ' mov eax,[got_armed]', f' mov eax,[{session.ARMED:#x}]')
        row = one(case, {'next': layer.DISPATCH_NEXT, 'earlier': self.PRIOR}, record)
        self.armed = row['values'][-2:]
        row['values'] = row['values'][:-2]
        v = row['values']
        return row['exit'], v[:STATE_WORDS], v[STATE_WORDS:STATE_WORDS + 6], v[STATE_WORDS + 6:]

    def test_both_games_open_the_trade_with_the_gambling_mark(self):
        way, marks, mark, (barters, soldier, person, ebx, esi, depth) = self.order()
        self.assertEqual((way, barters, soldier, person, ebx, esi, depth), ('next', 1, SOLDIER, PERSON, 0x1111, 0x2222, 0))
        self.assertEqual((marks[W['orders']], marks[W['opened']], marks[W['refused']]), (1, 1, 0))
        # person, World, soldier, player (the other game is the initiator here), opened, dropped
        self.assertEqual((mark[0], mark[2], mark[3], mark[4], mark[5]), (PERSON, SOLDIER, OTHER, 1, 0))
        self.assertNotEqual(mark[1], 0)
        # the mark answers the admission inside the barter call, and is not armed after it
        self.assertEqual(self.armed, [1, 0])

    def test_no_session_bound_no_mark(self):
        way, marks, mark, (barters, *_) = self.order(binds=0)
        self.assertEqual((way, barters, marks[W['opened']], marks[W['refused']]), ('next', 1, 0, 1))
        self.assertEqual((mark[0], mark[1], mark[2], mark[5]), (0, 0, 0, 1))

    def test_refused_without_a_call(self):
        for case in (dict(gambler=0), dict(dead=1), dict(hp=0), dict(soldier_hp=0), dict(mp=0), dict(coop=0), dict(context=0),
                     dict(context=5), dict(person=PERSON + 1), dict(person=(0x500 << 16) | SERIAL), dict(relation=0xf6),
                     dict(extra=f' mov dword ptr [{session.F:#x}],1\n'), dict(extra=f' mov dword ptr [{session.PERSON:#x}],9\n')):
            way, marks, mark, (barters, *_, depth) = self.order(**case)
            self.assertEqual((way, barters, marks[W['refused']], marks[W['opened']], depth), ('next', 0, 1, 0, 0), case)

    def test_an_order_in_the_tick_after_a_gambling_session_ended_is_not_refused(self):
        # V1.3 review 1, finding 1: the session's end (here its own ``F = 0``) takes the mark with it, so both games execute the order
        site = session.ENDS[2]                                      # the field session's World update: Done, transition
        ended = (f' mov dword ptr [{session.PERSON:#x}],{PERSON}\n mov dword ptr [{session.F:#x}],1\n'
                 f' mov byte ptr [{site + len(session.END_WRITE):#x}],0xe9\n mov eax,offset ended_now\n'
                 f' sub eax,{site + len(session.END_WRITE) + 5:#x}\n mov [{site + len(session.END_WRITE) + 1:#x}],eax\n'
                 f' push {site:#x}\n ret\nended_now:\n')
        way, marks, mark, (barters, *_) = self.order(extra=ended)
        self.assertEqual((way, barters, marks[W['refused']], marks[W['opened']]), ('next', 1, 0, 1))
        self.assertEqual(session.F, field.F)

    def test_a_friendly_team_is_no_reason(self):
        self.assertEqual(self.order(relation=5)[3][0], 1)

    def test_every_other_order_keeps_its_route(self):
        for kind in (0x17, 0x7e, 0x01):
            way, marks, mark, (barters, *_) = self.order(kind=kind)
            self.assertEqual((way, barters, marks[W['orders']]), ('earlier', 0, 0), kind)


class Structure(unittest.TestCase):
    def test_the_layer_changes_its_sites_and_appends_one_page(self):
        allowed = {i for site, length in layer.HOOK_SPANS
                   for i in range(offset(BEFORE, site, length), offset(BEFORE, site, length) + length)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= allowed)
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)

    def test_the_three_clears_run_in_front_of_the_earlier_ones(self):
        dirty = put(**{name: 9 for name in W})
        for site in layer.CALLS:
            case = dirty + f' push {hotfix.jump_target(AFTER, site):#x}\n ret\n'
            row = one(case, {'prior': hotfix.jump_target(BEFORE, site)}, state())
            self.assertEqual((row['exit'], row['values']), ('prior', [0] * STATE_WORDS))


if __name__ == '__main__':
    unittest.main()
