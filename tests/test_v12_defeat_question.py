"""V1.2 ``campaign_defeat_question`` and ``campaign_defeat_cover``: the Host is asked after a co-op defeat, the Guest follows, and a
cover hides the menus until the new lobby is up or anything needs the player (whole image, qemu)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_curtain_art_table as art
from tools import campaign_defeat_cover as cover
from tools import campaign_defeat_question as ask
from tools import campaign_game_over_return as ret
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_loading_curtain as curtain
from tools.campaign_session_lifecycle import offset

BEFORE, ASKED = release_v1_images('campaign_defeat_question')
_, AFTER = release_v1_images('campaign_defeat_cover', prior=('campaign_defeat_question',))

B, S = ask.B, ret.screens.S
NEXT_PUMP = hotfix.jump_target(BEFORE, ask.PUMP_SITE)
NEXT_GATE = hotfix.jump_target(ASKED, cover.GATE_SITE)
NEXT_ENDED = hotfix.jump_target(BEFORE, ask.ENDED_SITE)
NEXT_RECEIVE = hotfix.jump_target(BEFORE, ask.RECEIVE_SITE)
END_VTABLE_SLOT = ask.WINDOW_VTABLE + 0x34
COOP, KIND, RECORD = ask.COOP, ask.KIND, ask.RECORD


def jump_to(site, label):
    """Replace the function at ``site`` by a helper."""
    return (f' mov byte ptr [{site:#x}],0xe9\n mov eax,offset {label}\n sub eax,{site + 5:#x}\n'
            f' mov dword ptr [{site + 1:#x}],eax\n')


HELPERS = '''
tick_stub:
 mov eax,[tick_now]
 ret
readable_stub:
 xor eax,eax
 ret 8
string_stub:
 ret 8
release_stub:
 ret
box_stub:
 inc dword ptr [boxes]
 mov eax,[esp+12]
 mov [box_flags],eax
 mov eax,[box_answer]
 ret
lost_stub:
 inc dword ptr [lost_shown]
 ret
close_stub:
 inc dword ptr [closed]
 ret 4
send_stub:
 inc dword ptr [sent]
 mov eax,[esp+4]
 mov eax,[eax]
 mov edx,[eax+12]
 mov [sent_type],edx
 mov edx,[eax+16]
 mov [sent_value],edx
 mov edx,[eax+20]
 mov [sent_picture],edx
 ret 12
'''
DATA = '''
tick_now: .long 0
boxes: .long 0
box_flags: .long 0
box_answer: .long 0
lost_shown: .long 0
closed: .long 0
sent: .long 0
sent_type: .long 0
sent_value: .long 0
sent_picture: .long 0
client: .zero 0x300
window: .zero 0x200
manager: .zero 0x200
packet: .zero 64
'''


def put(where, value):
    return f' mov dword ptr [{where}],{value}\n'


def state(at, value, size='byte'):
    return f' mov {size} ptr [{B + at:#x}],{value}\n'


def clean():
    words = ''.join(put(f'{B + at:#x}', 0) for at in range(0, ask.STATE_BYTES, 4))
    words += ''.join(put(name, 0) for name in ('boxes', 'box_answer', 'box_flags', 'lost_shown', 'closed', 'sent', 'sent_type',
                                               'sent_value', 'sent_picture'))
    words += ''.join(put(f'{ret.B + at:#x}', 0) for at in range(0, ret.STATE_BYTES, 4))
    words += ''.join(put(f'{S + at:#x}', 0) for at in range(0, ret.screens.STATE_BYTES, 4))
    words += put('tick_now', 100000) + put(f'{ask.TICK:#x}', 'offset tick_stub') + put('0x7fc13c', 'offset readable_stub')
    words += jump_to(ask.NEW_STRING, 'string_stub') + jump_to(ask.MESSAGE_BOX, 'box_stub') + jump_to(ask.LOST_BOX, 'lost_stub')
    words += jump_to(ask.SEND, 'send_stub') + put(f'{END_VTABLE_SLOT:#x}', 'offset close_stub')
    words += put('client', ask.CLIENT_VTABLE) + put('window', ask.WINDOW_VTABLE) + put(f'window+{ask.CLIENT_OF_WINDOW}', 'offset client')
    return words + put(f'{COOP:#x}', 1) + put(f'{RECORD:#x}', 'offset window') + put(f'{KIND:#x}', 1)


def read(at, size='byte'):
    return f' movzx eax,byte ptr [{B + at:#x}]' if size == 'byte' else f' mov eax,[{B + at:#x}]'


class Close(unittest.TestCase):
    def run_close(self, *setups, image=ASKED):
        cases = [clean() + setup + f' mov ecx,offset window\n push 0\n mov eax,{ask.BUTTON_SITE:#x}\n call eax\n' for setup in setups]
        record = ['mov eax,[boxes]', 'mov eax,[box_flags]', 'mov eax,[closed]', read(ask.PENDING), read(ask.ROLE), read(ask.SKIP),
                  read(ask.COVER), 'mov eax,[sent_value]', read(ask.PICTURE), 'mov eax,[sent_picture]', 'mov eax,[lost_shown]',
                  read(ask.ASKING)]
        rows = imgemu.run(image, cases, record=[' ' + line.strip() for line in record], data=DATA, helpers=HELPERS)
        self.assertEqual({row['stack'] for row in rows}, {0})
        names = 'boxes flags closed pending role skip cover value picture sent_picture lost asking'.split()
        return [dict(zip(names, row['values'])) for row in rows]

    def test_victory_solo_play_and_multiplayer_close_as_before(self):
        rows = self.run_close(put(f'{KIND:#x}', 3), put(f'{KIND:#x}', 0), put(f'{COOP:#x}', 0),
                              put(f'{RECORD:#x}', 0))
        for row in rows:
            self.assertEqual((row['boxes'], row['closed'], row['cover'], row['pending']), (0, 1, 0, 0))

    def test_the_host_is_asked_yes_or_no(self):
        host = put('client+0x248', 1)
        yes, no, other = self.run_close(host + put('box_answer', 1), host + put('box_answer', 2),
                                        host + put('box_answer', 0x20))
        self.assertEqual((yes['boxes'], yes['flags'], yes['closed'], yes['pending'], yes['role'], yes['cover'], yes['skip'],
                          yes['value'], yes['asking']), (1, 3, 0, 1, 1, 1, 0, 1, 0))
        self.assertTrue(1 <= yes['picture'] <= len(art.DEFEAT_POOL))
        self.assertEqual(yes['sent_picture'], yes['picture'])
        self.assertEqual((no['pending'], no['skip'], no['cover'], no['value']), (1, 1, 0, 2))
        self.assertEqual((other['pending'], other['skip'], other['cover'], other['closed'], other['asking']), (0, 0, 0, 0, 0))

    def test_the_guest_waits_follows_and_can_leave(self):
        said = lambda answer, picture=2: state(ask.ANSWER, answer) + state(ask.PICTURE_RX, picture)
        cancel, yes, no, gone = self.run_close(put('box_answer', 0x10), said(1), said(2), state(ask.LOST, 1))
        self.assertEqual((cancel['boxes'], cancel['flags'], cancel['closed'], cancel['skip'], cancel['cover']), (1, 0x10, 1, 1, 0))
        self.assertEqual((yes['boxes'], yes['closed'], yes['cover'], yes['role'], yes['picture'], yes['skip']), (0, 1, 1, 2, 2, 0))
        self.assertEqual((no['boxes'], no['flags'], no['closed'], no['skip'], no['cover']), (1, 4, 1, 1, 0))
        self.assertEqual((gone['boxes'], gone['lost'], gone['closed'], gone['skip'], gone['cover']), (0, 1, 1, 1, 0))

    def test_the_picture_is_never_the_last_one_again(self):
        setups = [put('client+0x248', 1) + put('box_answer', 1) + put('tick_now', tick * 16) + state(ask.LAST, last)
                  for last in range(1, 5) for tick in range(4)]
        picked = [row['picture'] for row in self.run_close(*setups)]
        for n, picture in enumerate(picked):
            self.assertNotEqual(picture, n // 4 + 1)
        self.assertEqual(set(picked), {1, 2, 3, 4})


class Ended(unittest.TestCase):
    def test_no_disarms_both_return_layers_and_yes_arms_the_cover(self):
        def case(setup):
            return clean() + setup + f' jmp {ask.ENDED_SITE:#x}\n'
        record = [f' mov eax,[{KIND:#x}]', read(ask.ARMED), read(ask.COVER), read(ask.SKIP), read(ask.ANSWER)]
        no, yes, plain = imgemu.run(ASKED, [case(state(ask.SKIP, 1) + state(ask.ANSWER, 2)), case(state(ask.COVER, 1)),
                                            case(put(f'{KIND:#x}', 3))], {'next': NEXT_ENDED}, record, data=DATA, helpers=HELPERS)
        self.assertEqual(no['values'], [0, 0, 0, 0, 0])
        self.assertEqual(yes['values'], [1, 1, 1, 0, 0])
        self.assertEqual(plain['values'], [3, 0, 0, 0, 0])


class Packets(unittest.TestCase):
    def receive(self, *setups):
        base = (put('packet', 0x12e) + put('packet+8', 0x100000) + put('packet+12', 0) + put('packet+16', ask.MAGIC)
                + put('packet+24', 1) + put('packet+28', 1) + put('packet+32', 1) + put('packet+36', 3))
        cases = [clean() + base + setup + f' mov ecx,offset client\n push 0\n push offset packet\n mov eax,{ask.RECEIVE_SITE:#x}\n call eax\n'
                 for setup in setups]
        record = [read(ask.ANSWER), read(ask.PICTURE_RX), read(ask.ACK_DUE), read(ask.ACK)]
        return imgemu.run(ASKED, cases, {'stock': NEXT_RECEIVE}, record, data=DATA, helpers=HELPERS)

    def test_only_the_partners_packet_counts(self):
        answered, echo, ack, other = self.receive('', put('client+0x248', 1), put('client+0x248', 1) + put('packet+24', 0)
                                                  + put('packet+28', 2), put('packet+16', 0x1234))
        self.assertEqual((answered['exit'], answered['stack'], answered['values']), ('returned', 0, [1, 3, 1, 0]))
        self.assertEqual((echo['exit'], echo['values']), ('returned', [0, 0, 0, 0]))
        self.assertEqual((ack['exit'], ack['values']), ('returned', [0, 0, 0, 1]))
        self.assertEqual((other['exit'], other['values']), ('stock', [0, 0, 0, 0]))


def lobby(on_top=1):
    return (put(f'{ret.LOBBY_STATUS:#x}', 2) + put(f'{ret.LOBBY_PTR:#x}', 'offset window+0') + put(f'{S + ret.screens.OPENED:#x}', 1)
            + put(f'{ret.LOBBY_HEADERS:#x}', 5) + put('window', 0x802e78) + ' mov byte ptr [window+0xf8],1\n mov byte ptr [window+0xf7],0x30\n'
            + put('window+0xb7', 'offset manager') + put('manager+0x173', 'offset window' if on_top else 0))


class Lift(unittest.TestCase):
    def passes(self, *setups):
        cases = []
        for setup in setups:
            case = clean() + state(ask.COVER, 1) + state(ask.ARMED, 1) + put(f'{B + ask.RAISED:#x}', 100000) + setup
            cases.append(case + f' mov byte ptr [{NEXT_PUMP:#x}],0xc3\n mov eax,{ask.PUMP_SITE:#x}\n call eax\n')
        record = [read(ask.COVER), read(ask.REASON)]
        rows = imgemu.run(AFTER, cases, record=record, data=DATA, helpers=HELPERS)
        self.assertEqual({row['stack'] for row in rows}, {0})
        return [tuple(row['values']) for row in rows]

    def test_host(self):
        host = state(ask.ROLE, 1) + f' mov byte ptr [{ret.B + ret.HOST:#x}],1\n'
        later = lambda ms: put('tick_now', 100000 + ms) + put(f'{B + ask.PROGRESS:#x}', 100000)
        # the signature the first pass notes, then the same state after 59 and 60 seconds
        signature = put(f'{B + ask.SIGNATURE:#x}', 1)
        self.assertEqual(self.passes(host + later(10), host + signature + later(59000), host + signature + later(60000),
                                     host + lobby(), host + lobby(on_top=0), host + f' mov byte ptr [{S + ret.screens.CLICK:#x}],1\n',
                                     state(ask.ROLE, 1), state(ask.ARMED, 0) + later(29000), state(ask.ARMED, 0) + later(30000)),
                         [(1, 0), (1, 0), (0, 7), (0, 5), (1, 0), (0, 4), (0, 6), (1, 0), (0, 3)])

    def test_guest(self):
        guest = state(ask.ROLE, 2) + f' mov byte ptr [{ret.B + ret.GUEST:#x}],1\n'
        done = state(ask.ROLE, 2) + put(f'{B + ask.JOINS:#x}', 3)
        later = lambda ms: put('tick_now', 100000 + ms)
        self.assertEqual(self.passes(guest + later(179000), guest + later(180000), guest + f' mov byte ptr [{ret.B + ret.PROMPTED:#x}],1\n',
                                     done + put(f'{ret.B + ret.AUTO_JOINS:#x}', 3),
                                     done + put(f'{ret.B + ret.AUTO_JOINS:#x}', 4),
                                     done + put(f'{ret.B + ret.AUTO_JOINS:#x}', 4) + put(f'{B + ask.JOINED_AT:#x}', 100000) + later(60000),
                                     guest + lobby()),
                         [(1, 0), (0, 11), (0, 8), (0, 9), (1, 0), (0, 10), (0, 5)])


class Input(unittest.TestCase):
    def gate(self, *messages):
        cases = [clean() + setup + f' mov ebp,{message:#x}\n mov ebx,{key:#x}\n mov edi,{flags:#x}\n jmp {cover.GATE_SITE:#x}\n'
                 for setup, message, key, flags in messages]
        record = [read(ask.COVER), f' movzx eax,byte ptr [{S + ret.screens.CLICK:#x}]', read(ask.SKIP)]
        rows = imgemu.run(AFTER, cases, {'eaten': curtain.INPUT_DEFAULT, 'passed': NEXT_GATE}, record, data=DATA, helpers=HELPERS)
        return [(row['exit'], *row['values']) for row in rows]

    def test_keys_and_presses_do_not_reach_the_menus(self):
        up = state(ask.COVER, 1) + state(ask.ARMED, 1)
        rows = self.gate((up, 0x201, 1, 0), (up, 0x204, 2, 0), (up, 0x100, 0x0d, 1), (up, 0x100, 0x20, 1), (up, 0x102, 0x0d, 1),
                         (up, 0x10, 0, 0), (up, 0x200, 0, 0), ('', 0x201, 1, 0), ('', 0x100, 0x1b, 1))
        self.assertEqual([row[0] for row in rows], ['eaten'] * 5 + ['passed'] * 4)
        self.assertEqual({row[1:] for row in rows[:7]}, {(1, 0, 0)})

    def test_esc_ends_the_return_and_lifts_the_cover(self):
        up = state(ask.COVER, 1)
        rows = self.gate((up + state(ask.ARMED, 1), 0x100, 0x1b, 1), (up + state(ask.ARMED, 0), 0x100, 0x1b, 1),
                         (up + state(ask.ARMED, 1), 0x100, 0x1b, 0x40000001), (state(ask.EAT_CHAR, 1), 0x102, 0x1b, 1))
        self.assertEqual(rows, [('eaten', 0, 1, 0), ('eaten', 0, 0, 1), ('eaten', 1, 0, 0), ('eaten', 0, 0, 0)])

    def test_a_message_box_lifts_the_cover(self):
        case = clean() + state(ask.COVER, 1) + f' jmp {cover.BOX_SITE:#x}\n'
        (row,) = imgemu.run(AFTER, [case], {'built': cover.BOX_SITE + len(cover.BOX_OLD)}, [read(ask.COVER), read(ask.REASON)],
                            data=DATA, helpers=HELPERS)
        self.assertEqual((row['exit'], row['stack'], row['values']), ('built', 8, [0, 2]))


class Structure(unittest.TestCase):
    def test_each_layer_changes_only_its_sites_and_appends_one_page(self):
        for layer, before, after in ((ask, BEFORE, ASKED), (cover, ASKED, AFTER)):
            sites = set()
            for site, size in layer.HOOK_SPANS:
                at = offset(before, site, size)
                sites |= set(range(at, at + size))
            changed = {i for i in range(0x1000, len(before)) if after[i] != before[i]}
            self.assertTrue(changed and changed <= sites, layer.__name__)
            self.assertEqual(len(after) - len(before), hotfix.PAGE)
            with self.assertRaises(ValueError):
                layer._append(after)


if __name__ == '__main__':
    unittest.main()
