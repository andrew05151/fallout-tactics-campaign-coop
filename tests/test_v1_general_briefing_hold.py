"""Release V1: the briefing page an event opens holds the shared World until both players closed it
(``tools/campaign_general_briefing_hold.py``).  The emitted bytes run under qemu, together with the message acknowledgement layer that
does the holding."""
import re
import unittest

from tests import test_alpha4_blocking_message_ack as base
from tests.layer_base import imgemu, release_v1_images
from tools import campaign_blocking_message_ack as ack
from tools import campaign_general_briefing_hold as layer
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_refusal_notice as notice
from tools import campaign_transfer_scratch as scratch
from tools.campaign_session_lifecycle import offset

STOCK_STEP = 0x635ce0                            # the stock can-step test behind every gate
DATA = 'world: .zero 0x1000\nworld2: .zero 0x1000\ngame: .zero 0x400\nclient: .zero 0x400\n'
HELPERS = 'tick:\n mov eax,777\n ret\n'
SETUP = f''' mov dword ptr [{ack.COOP:#x}],1
 mov dword ptr [{ack.WORLD:#x}],offset world
 mov byte ptr [world+{ack.MULTIPLAYER:#x}],1
 mov dword ptr [world+{ack.COUNTER:#x}],100
 mov dword ptr [{ack.GAME:#x}],offset game
 mov dword ptr [game],{layer.GAME_VTABLE:#x}
 mov dword ptr [client],{ack.CLIENT_VTABLE:#x}
 mov dword ptr [{layer.TICK:#x}],offset tick
'''
RECORD = [f' mov eax,[{a:#x}]' for a in (layer.ARMED, layer.OWN, layer.WINDOW, layer.G_NUMBER, notice.KIND)]


def page(site, setup=''):
    """The listener reaches its call of the screen opener with the Game in ECX."""
    return f'{setup} mov ecx,offset game\n push {layer.BRIEFINGS}\n jmp {site:#x}\n'


def frame(mode, setup=''):
    """One World update of a Guest whose screen mode is ``mode``."""
    return f'''{setup} mov dword ptr [game+{layer.MODE:#x}],{mode}
 sub esp,0x20
 mov dword ptr [esp+{ack.ARGUMENT:#x}],offset client
 mov esi,[{ack.WORLD:#x}]
 jmp {layer.UPDATE:#x}
'''


class GeneralBriefingHold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_general_briefing_hold')
        cls.step = hotfix.jump_target(cls.after, ack.OUTER)
        cls.can_step = f' mov esi,[{ack.WORLD:#x}]\n mov ecx,offset client\n mov edi,ecx\n mov eax,1\n call {cls.step:#x}\n'

    def run_cases(self, cases):
        return imgemu.run(self.after, cases, {'open': layer.OPEN, 'send': ack.SERIALIZE_CHAT, 'update': 0x4fbf93, 'step': STOCK_STEP},
                          record=RECORD, data=DATA, helpers=HELPERS)

    def test_only_the_two_listener_calls_and_the_world_update_change(self):
        allowed = set()
        for site, size in layer.HOOK_SPANS:
            at = offset(self.before, site, size)
            allowed.update(range(at, at + size))
        headers = 0x1000
        changed = [i for i in range(headers, len(self.before)) if self.before[i] != self.after[i]]
        self.assertTrue(set(changed) <= allowed, [hex(i) for i in changed if i not in allowed][:8])
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_an_events_page_holds_until_this_player_is_back_and_the_partner_confirmed(self):
        rows = self.run_cases([
            page(layer.GENERAL_CALL, SETUP),
            page(layer.HOLODISK_CALL),                     # the other soldier's talk in the same tick: still one occurrence
            self.can_step,
            frame(layer.BRIEFINGS),                        # still reading: the record says nothing is dismissed
            frame(4),                                      # moved on to another screen: not back yet
            frame(14),                                     # back in play: dismissed here, sent
            frame(14),                                     # the partner still reads: the waiting notice
            self.can_step,
            frame(14, f' mov dword ptr [{layer.ACKED:#x}],1\n'),       # the partner's record (what the receive route stores)
            self.can_step])
        state = [(row['exit'], *row['values']) for row in rows]
        self.assertEqual(state[0], ('open', 1, 0, 0, 1, 0))
        self.assertEqual(state[1], ('open', 1, 0, 0, 1, 0))
        self.assertEqual(state[2][0], 'returned')          # refused
        self.assertEqual(state[3][:4], ('send', 1, 0, 0))
        self.assertEqual(state[4][1:4], (1, 0, 0))
        self.assertEqual(state[5], ('send', 1, 1, 0, 1, 0))
        self.assertEqual(state[6][4:], (1, notice.WAIT))
        self.assertEqual(state[7][0], 'returned')          # still refused: only one has closed it
        self.assertEqual(state[8][4:], (0, 0))             # released, the notice taken down
        self.assertEqual(state[9][0], 'step')

    def test_single_player_counts_nothing_and_a_new_world_forgets_the_page(self):
        rows = self.run_cases([
            page(layer.GENERAL_CALL, SETUP + f' mov dword ptr [{ack.COOP:#x}],0\n'),
            page(layer.GENERAL_CALL, SETUP + f' mov byte ptr [world+{ack.MULTIPLAYER:#x}],0\n'),
            page(layer.GENERAL_CALL, SETUP),
            frame(layer.BRIEFINGS, f''' mov dword ptr [{ack.WORLD:#x}],offset world2
 mov byte ptr [world2+{ack.MULTIPLAYER:#x}],1
'''),
            self.can_step])
        self.assertEqual([(row['exit'], row['values'][0]) for row in rows[:3]], [('open', 0), ('open', 0), ('open', 1)])
        self.assertEqual(rows[3]['values'][3:], [0, 0])
        self.assertEqual(rows[4]['exit'], 'step')


# The whole World update from its first hook to the end of the holds: it either leaves (0x4fc178) or goes on to take the time and
# run the Host's Server clock (the stock code behind 0x4fbf99).
TIME_LOW, LAST_TIME = 0x1234567, 0x7654321


def moved(text):
    """The acknowledgement words as ``campaign_transfer_scratch`` moved them (that test's image is from before the move)."""
    def address(match):
        value = int(match.group(0), 16)
        return f'{value - scratch.OLD + scratch.NEW:#x}' if scratch.OLD <= value < scratch.OLD + scratch.SPAN else match.group(0)
    return re.sub('0x[0-9a-f]+', address, text)


def update(mode=layer.BRIEFINGS, page=1, is_open=1, **ackstate):
    """``base.state`` of the acknowledgement layer, this page's words, then one update of the live World."""
    ackstate.setdefault('armed', 1)
    ackstate.setdefault('last', 999)
    return moved(base.state(**ackstate)) + f''' mov dword ptr [{layer.TICK:#x}],offset tick
 mov dword ptr [game],{layer.GAME_VTABLE:#x}
 mov dword ptr [game+{layer.MODE:#x}],{mode}
 mov dword ptr [{layer.G_WORLD:#x}],offset world
 mov dword ptr [{layer.G_NUMBER:#x}],{page}
 mov dword ptr [{layer.G_OPEN:#x}],{is_open}
 mov dword ptr [{layer.HOLDS:#x}],0
 mov byte ptr [world+0x60],1
 mov byte ptr [other+0x60],1
 mov byte ptr [other+{ack.MULTIPLAYER:#x}],1
 mov dword ptr [world+0x2df],{LAST_TIME:#x}
 mov dword ptr [other+0x2df],{LAST_TIME:#x}
 sub esp,0x20
 mov dword ptr [esp+0x10],{TIME_LOW:#x}
 mov dword ptr [esp+{ack.ARGUMENT:#x}],offset client
 mov esi,[{ack.WORLD:#x}]
 jmp {layer.UPDATE:#x}
'''


class HostClock(unittest.TestCase):
    """The Host's Server must not issue turns while the Host still reads the page: its update leaves before the clock."""
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_general_briefing_hold')

    def run_cases(self, cases):
        slots = {ack.SERIALIZE_CHAT: ('s_serialize', 0x3800f04), ack.READABLE: ('s_readable', 0x3800f10),
                 ack.PUBLISH: ('s_publish', 0x3800f14), ack.DONE: ('s_done', 0x3800f18)}
        patches = [(address, b'\xff\x25' + slot.to_bytes(4, 'little')) for address, (_, slot) in slots.items()]
        prefix = ''.join(f' mov dword ptr [{slot:#x}],offset {name}\n' for name, slot in slots.values())
        record = [f' mov eax,[{a:#x}]' for a in (layer.HOLDS, layer.G_NUMBER, layer.G_OPEN, layer.OWN, layer.ACKED,
                                                  base.L.DEPARTED - scratch.OLD + scratch.NEW)] + [' mov eax,[regs+4]', ' mov eax,[regs+8]']
        rows = imgemu.run(self.after, [prefix + case for case in cases.values()], {'leave': ack.LEAVE, 'run': layer.SERVER_NEXT},
                          record=record, data=base.DATA, helpers=base.HELPERS + 'tick:\n mov eax,777\n ret\n', patches=patches)
        names = ('clock_holds', 'page', 'open', 'own', 'acked', 'departed', 'ecx', 'edx')
        return {key: dict(zip(names, row['values']), exit=row['exit']) for key, row in zip(cases, rows)}

    def check(self, row, exit_, clock_holds, **words):
        self.assertEqual((row['exit'], row['clock_holds']), (exit_, clock_holds), row)
        for key, value in words.items():
            self.assertEqual(row[key], value, (key, row))

    def test_the_host_stops_before_its_clock_only_while_its_own_page_is_open(self):
        rows = self.run_cases({
            'host reads, guest reads': update(),
            'host reads, guest done': update(acked=1),
            'guest reads, host reads': update(role='guest'),
            'guest reads, host done': update(role='guest', own=1, is_open=0, mode=0),
            'host closes first': update(mode=14),
            'host done, guest reads': update(mode=0, own=1, is_open=0),
            'host closes last': update(mode=0, acked=1),
            'both done': update(mode=0, own=1, acked=1, is_open=0)})
        self.check(rows['host reads, guest reads'], 'leave', 1, open=1, own=0)
        self.check(rows['host reads, guest done'], 'leave', 1, open=1)
        self.check(rows['guest reads, host reads'], 'run', 0)
        self.check(rows['guest reads, host done'], 'run', 0)
        self.check(rows['host closes first'], 'leave', 0, open=0, own=1)      # left by the acknowledgement layer's own hold
        self.check(rows['host done, guest reads'], 'leave', 0)
        self.check(rows['host closes last'], 'run', 0, open=0, own=1)
        self.check(rows['both done'], 'run', 0, page=0)
        for name in ('guest reads, host done', 'host closes last', 'both done'):  # the two displaced instructions ran
            self.assertEqual((rows[name]['ecx'], rows[name]['edx']), (LAST_TIME, TIME_LOW), name)

    def test_partner_loss_another_world_a_window_on_top_a_transition_and_other_game_types(self):
        gone = dict(members='departed', gone=ack.GONE - 1)
        rows = self.run_cases({
            'partner gone, host reads': update(**gone),
            'partner gone, host done': update(mode=0, own=1, is_open=0, **gone),
            'another World': update(same_world=0),
            'record cleared': update(bound=0),
            'window over the page': update(armed=2, own=1, acked=1, window=0x2000, popup=0x2000),
            'window closed, page still open': update(armed=2, own=2, acked=2),
            'transition': update(j=4),
            'single player': update(coop=0, mp=0),
            'ordinary multiplayer': update(coop=0),
            'not a multiplayer World': update(mp=0),
            'no page': update(page=0)})
        self.check(rows['partner gone, host reads'], 'leave', 1, departed=0)   # its own page, as in single player
        self.check(rows['partner gone, host done'], 'run', 0, departed=1, acked=1)
        self.check(rows['another World'], 'run', 0, page=0)
        self.check(rows['record cleared'], 'run', 0, page=0)
        self.check(rows['window over the page'], 'leave', 0, page=0)          # the message window's own holds
        self.check(rows['window closed, page still open'], 'run', 0, page=0)
        self.assertEqual(rows['transition']['clock_holds'], 0, rows['transition'])
        for name in ('single player', 'ordinary multiplayer', 'not a multiplayer World', 'no page'):
            self.assertEqual(rows[name]['clock_holds'], 0, (name, rows[name]))
        for name in ('single player', 'ordinary multiplayer', 'no page'):
            self.assertEqual(rows[name]['exit'], 'run', (name, rows[name]))


if __name__ == '__main__':
    unittest.main()
