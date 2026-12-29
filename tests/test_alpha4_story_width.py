"""Layer campaign_story_width: every width-39 site follows the admitted story (shipped bytes under qemu-i386).

Differential: with the story word 0, 4, 9 or 10 each site must behave exactly as the unpatched image; with story 5 or 6 exactly
as the preparation's STATIC 49-controller overlay, and with story 7 as its static 55-controller overlay
(``campaign_story_scenery_gate.apply_controllers``), for values on both sides of every width.

run (from the repository root):  python3 -m unittest tests.test_alpha4_story_width
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import imgemu, through, unfixed, index     # noqa: E402
from tools import campaign_story_width as W                    # noqa: E402
from tools import campaign_alpha31_hotfix as hotfix_layers        # noqa: E402
from tools import campaign_story_scenery_gate as prep             # noqa: E402

FLAGS = 0x8d5                                    # CF PF AF ZF SF OF
SIZES = (39 * 349, 49 * 349, 55 * 349, 39 * 349 - 1, 49 * 349 + 1, 64 * 349)
COUNTS = (0, 38, 39, 40, 48, 49, 54, 55, 60)
STORIES = (0, 4, 5, 6, 7, 9, 10, 15, 16, 0x7fffffff)
PLAIN = {s for s in STORIES if s not in W.WIDTHS}


class Width(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = unfixed(index('campaign_story_width'))
        cls.sites = W.verify(base)
        cls.images = {'base': hotfix_layers.fixed_base(base), 'proto': through('campaign_story_width'),
                      49: hotfix_layers.fixed_base(prep.apply_controllers(base, 49)),
                      55: hotfix_layers.fixed_base(prep.apply_controllers(base, 55))}
        exits = {}
        for site, (kind, reg, length, branch) in cls.sites.items():
            if kind == 'count':
                exits[f'{site:x}:taken'] = branch[1]
                exits[f'{site:x}:next'] = branch[2]
            else:
                exits[f'{site:x}:next'] = site + length
        taken = sorted(exits.values())
        assert all(b - a >= 6 for a, b in zip(taken, taken[1:])), 'exit patches would overlap'
        cls.exits = exits

    def run_cases(self, image, stories):
        keys, texts = [], []
        for story in stories:
            for site, (kind, reg, _, _) in sorted(self.sites.items()):
                for value in (COUNTS if kind == 'count' else (0xdddd,) if kind == 'mov' else SIZES):
                    keys.append((story, site, value))
                    texts.append(f' mov dword ptr [{W.STORY:#x}],{story}\n mov eax,0xa1\n mov ecx,0xc3\n mov edx,0xd5\n mov ebx,0xb2\n'
                                 f' mov {reg},{value}\n cmp esp,esp\n jmp {site:#x}\n')
        record = ('mov eax,[kept_flags]\n and eax,%d' % FLAGS, 'mov eax,[regs]', 'mov eax,[regs+4]', 'mov eax,[regs+8]', 'mov eax,[regs+12]')
        rows = imgemu.run(image, texts, self.exits, record)
        out = {}
        for key, row in zip(keys, rows):
            kind = self.sites[key[1]][0]
            flags = row['values'][0] if kind != 'mov' else None      # a mov leaves the flags alone: compared separately below
            out[key] = (row['exit'], flags, tuple(row['values'][1:]), row['stack'])
        return out

    def test_every_site_follows_the_story(self):
        base = self.run_cases(self.images['base'], (0,))
        static = {49: self.run_cases(self.images[49], (0,)), 55: self.run_cases(self.images[55], (0,))}
        proto = self.run_cases(self.images['proto'], STORIES)
        self.assertGreater(len(proto), 2000)
        for (story, site, value), got in proto.items():
            width = W.WIDTHS.get(story, 39)
            want = (base if width == 39 else static[width])[(0, site, value)]
            self.assertEqual(got, want, (story, hex(site), value))

    def test_a_mov_site_keeps_the_flags(self):
        site = next(s for s, row in self.sites.items() if row[0] == 'mov')
        texts = [f' mov dword ptr [{W.STORY:#x}],{story}\n xor eax,eax\n {setup}\n jmp {site:#x}\n'
                 for story in (0, 5) for setup in ('cmp eax,1', 'cmp eax,0')]
        rows = imgemu.run(self.images['proto'], texts, {'next': site + 5}, ('mov eax,[kept_flags]\n and eax,%d' % FLAGS, 'mov eax,[regs+8]'))
        flags = [r['values'][0] for r in rows]
        self.assertEqual(flags[0], flags[2])
        self.assertEqual(flags[1], flags[3])
        self.assertNotEqual(flags[0], flags[1])
        self.assertEqual([r['values'][1] for r in rows], [39 * 349, 39 * 349, 49 * 349, 49 * 349])

    def test_site_population(self):
        kinds = [row[0] for row in self.sites.values()]
        self.assertEqual((kinds.count('cmp'), kinds.count('mov'), kinds.count('count')), (37, 10, 12))
        self.assertEqual(sorted(W.HOOK_SPANS), sorted((site, row[2]) for site, row in self.sites.items()))
        with self.assertRaises(ValueError):                      # a second application is refused
            W.verify(W._append(unfixed(index('campaign_story_width'))))


if __name__ == '__main__':
    unittest.main()
