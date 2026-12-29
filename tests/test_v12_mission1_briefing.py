"""V1.2: the admission of the Mission 1 briefing after a Co-op Load (``campaign_story_mission1_briefing``).

The emitted bytes under qemu-i386 on the whole composed image.  No native evidence here.

run (from the repository root):  python3 -m unittest tests.test_v12_mission1_briefing
"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests.layer_base import imgemu, release_v1_images                     # noqa: E402
from tools import campaign_story_mission1_briefing as layer                # noqa: E402

PRIOR = ('campaign_story_mission1_identity', 'campaign_story_mission1_lobby', 'campaign_story_mission1_speech',
         'campaign_story_mission1_film')
B, J, ARMED = layer.B, layer.J, layer.ARMED_WORLD


def case(*, coop=1, story=1, context=3, j=1, role=1, film=0, tick=1, multi=1, episode=5, epoch=7, armed=(0, 0, 0),
         state=0, stale=0x1234):
    words = {layer.briefing.COOP: coop, layer.lobby.STORY: story, layer.briefing.CONTEXT: context, J: j, J + 4: role,
             layer.briefing.CINEMATIC: film, layer.briefing.EPISODE: episode, B: state, B + 4: 0, B + 8: 0, B + 0x190: stale,
             B + 0x19c: 0, layer.ARMED_EPISODE: armed[1],
             J + 16: epoch, layer.ARMED_EPOCH: armed[2]}
    out = ''.join(f' mov dword ptr [{a:#x}],{v}\n' for a, v in words.items())
    out += f' mov dword ptr [{layer.briefing.WORLD:#x}],offset world\n mov byte ptr [world+0x7c9],{multi}\n'
    out += f' mov dword ptr [world+0x2eb],{tick}\n'
    out += f' mov dword ptr [{ARMED:#x}],' + ('offset world\n' if armed[0] else '0\n')
    out += f' mov dword ptr [{layer.briefing.TICK:#x}],offset clock\n mov ebx,0x11\n mov esi,0x22\n'
    return out + f' jmp {layer.SITE:#x}\n'


class Admission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old, cls.new = release_v1_images('campaign_story_mission1_briefing', prior=PRIOR)

    def run_cases(self, cases):
        record = (f'mov eax,[{B:#x}]', f'mov eax,[{B + 4:#x}]', f'mov edx,[{B + 0x190:#x}]\n xor eax,eax\n test edx,edx\n jz 9f\n inc eax\n cmp edx,offset world\n je 9f\n inc eax\n9:',
                  f'mov eax,[{B + 0x19c:#x}]', f'mov eax,[{ARMED:#x}]\n sub eax,offset world', f'mov eax,[{layer.ARMED_EPISODE:#x}]',
                  'mov eax,[regs+16]', 'mov eax,[regs+4]', f'mov eax,[{layer.ARMED_EPOCH:#x}]')
        rows = imgemu.run(self.new, list(cases.values()), {'hop': layer.HOP}, record,
                          data='world: .zero 0x800\n', helpers='clock:\n mov eax,7000\n ret\n')
        self.assertEqual({r['exit'] for r in rows}, {'hop'})
        return {key: r['values'] for key, r in zip(cases, rows)}

    # third recorded value: the accepted layers' armed World is 0 none, 1 this World, 2 the stale one
    def test_the_host_admits_a_departure_like_token_once_per_world_and_load(self):
        rows = self.run_cases({'start': case(), 'again': case(armed=(1, 5, 7)), 'next load': case(armed=(1, 4, 7)),
                               'loaded in the game': case(armed=(1, 5, 6)), 'presenting': case(state=3)})
        # LOAD GAME in the running game keeps the menu episode, and its new World may sit at the old address
        for key in ('start', 'next load', 'loaded in the game'):
            state, mission, world, stamp, armed, episode = rows[key][:6]
            self.assertEqual((state, mission, world, stamp, armed, episode, rows[key][8]), (1, 3, 1, 7000, 0, 5, 7), key)
        self.assertEqual((rows['again'][0], rows['again'][2]), (0, 2))
        self.assertEqual((rows['presenting'][0], rows['presenting'][2]), (3, 2))

    def test_the_guest_forgets_the_old_world_and_window(self):
        rows = self.run_cases({'window': case(role=2, state=7), 'none': case(role=2), 'presenting': case(role=2, state=3),
                               'loaded in the game': case(role=2, state=5, armed=(1, 5, 6)),
                               'again': case(role=2, state=5, armed=(1, 5, 7))})
        self.assertEqual((rows['again'][0], rows['again'][2]), (5, 2))
        for key in ('window', 'none', 'loaded in the game'):
            self.assertEqual((rows[key][0], rows[key][2]), (0, 0), key)
        self.assertEqual((rows['presenting'][0], rows['presenting'][2]), (3, 2))

    def test_nothing_else_is_admitted(self):
        refused = {'single': case(coop=0), 'story 0': case(story=0), 'story 4': case(story=4), 'context 0': case(context=0),
                   'context 2': case(context=2), 'joining': case(j=2), 'menu': case(j=0), 'film': case(film=1),
                   'later save': case(tick=30), 'single world': case(multi=0), 'no role': case(role=0), 'role 3': case(role=3)}
        for key, row in self.run_cases(refused).items():
            self.assertEqual((row[0], row[1], row[2], row[3], row[4] != 0), (0, 0, 2, 0, True), key)

    def test_one_page_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.new) - len(self.old), 4096)
        with self.assertRaises(ValueError):
            layer.plan(self.new)


if __name__ == '__main__':
    unittest.main()
