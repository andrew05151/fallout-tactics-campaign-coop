"""Release V1 ``campaign_lobby_close_leaves``: the end screen's close runs the live loop bytes to "leave" or "build the lobby again"."""
import unittest

from tests import layer_base
from tools import campaign_lobby_close_leaves as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = layer_base.release_v1_images('campaign_lobby_close_leaves')
LEAVE, REBUILD = 0x637a72, 0x63778d
CASES = ((1, 1), (1, 0), (0, 1), (0, 0), (2, 1))            # co-op word, the game-ended flag Client+0x1f3


def case(coop, ended):
    return f''' mov dword ptr [{layer.COOP:#x}],{coop}
 mov dword ptr [count],5
 mov byte ptr [client+0x1f3],{ended}
 mov byte ptr [client+0x100],0
 mov byte ptr [0x8bddbd],1
 mov esi,offset client
 mov edi,-1
 sub esp,0x60
 mov eax,offset count
 jmp {layer.SITE:#x}'''


def run(raw):
    return layer_base.imgemu.run(raw, [case(*c) for c in CASES], {'leave': LEAVE, 'lobby': REBUILD},
                                 [' movzx eax,byte ptr [0x8bddbd]'], data='client: .zero 0x300\ncount: .long 0\n')


class CloseLeavesTest(unittest.TestCase):
    def test_in_coop_an_ended_game_leaves_and_multiplayer_is_unchanged(self):
        self.assertEqual([r['exit'] for r in run(BEFORE)], ['lobby', 'leave', 'lobby', 'leave', 'lobby'])
        after = run(AFTER)
        self.assertEqual([r['exit'] for r in after], ['leave', 'leave', 'lobby', 'leave', 'lobby'])
        self.assertEqual([r['values'][0] for r in after], [0] * len(CASES))          # the displaced instruction still runs

    def test_only_the_site_changes_in_the_old_image(self):
        at = offset(BEFORE, layer.SITE, len(layer.OLD))
        allowed = range(at, at + len(layer.OLD))
        self.assertEqual([i for i in range(0x1000, len(BEFORE)) if BEFORE[i] != AFTER[i] and i not in allowed], [])


if __name__ == '__main__':
    unittest.main()
