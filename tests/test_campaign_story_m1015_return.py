"""The preparation layer for travel from a mission-ending map to another story: its decisions, emulated on the composed
image with the preparation layers (continuations, readability and the binding check replaced by recorders).  No native
evidence here.

run (from the repository root):  python3 -m unittest tests.test_campaign_story_m1015_return
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import hotfix, imgemu, index, unfixed               # noqa: E402
from tools import campaign_mission_return_encounters as E                 # noqa: E402
from tools import campaign_story_departure as departure                   # noqa: E402
from tools import campaign_story_m1015 as wider                           # noqa: E402
from tools import campaign_story_m1015_departure as prep_departure        # noqa: E402
from tools import campaign_story_m1015_identity as prep_identity          # noqa: E402
from tools import campaign_story_m1015_lobby as prep_lobby                # noqa: E402
from tools import campaign_story_m1015_return as L                        # noqa: E402

ROOT_OBJECT = 0x4444
SLOTS = 0x3800f00
PATHS = {s.stem: s.source_path for s in wider.chosen()}
PATHS.update(near=PATHS['mission17'][:-1] + 'x', cached='user/$$current$$/mission02.sav',
             bunker='user/$$current$$/bunker01.sav', short=PATHS['mission17'][:-1])
DATA = ''.join(f' .long {len(text)}\np_{key}: .word {", ".join(str(ord(c)) for c in text)}, 0, 0, 0\ns_{key}: .long p_{key}\n'
               for key, text in PATHS.items()) + 'frame: .zero 128\nbound: .long 0\nbinds: .long 0\n'
HELPERS = '''
s_readable: mov eax,1
 ret
s_bind: inc dword ptr [binds]
 mov eax,[bound]
 ret
'''


class Return(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = unfixed(index('campaign_story_m1015_departure'))           # the product before the Track B layers
        for layer in (prep_departure, prep_identity, prep_lobby):
            raw = layer._append(raw)
        cls.old = hotfix.fixed_base(raw)
        cls.prior = L.entered(cls.old)
        cls.new = hotfix.fixed_base(L._append(raw))
        cls.now = L.entered(cls.new)

    def run_cases(self, cases, exits, record):
        patches = [(E.READABLE, b'\xff\x25' + struct.pack('<I', SLOTS + 4)),
                   (E.NEW_BINDING, b'\xff\x25' + struct.pack('<I', SLOTS))]
        prefix = (f' mov dword ptr [{SLOTS + 4:#x}],offset s_readable\n mov dword ptr [{SLOTS:#x}],offset s_bind\n'
                  ' mov dword ptr [binds],0\n')
        rows = imgemu.run(self.new, [prefix + text for text in cases.values()], exits, record, data=DATA,
                          helpers=HELPERS, patches=patches)
        return dict(zip(cases, rows))

    def test_click_admits_only_a_fresh_story_arrival_on_the_live_host_return_map(self):
        def case(path='mission17', context=3, a=2, role=1, root=ROOT_OBJECT, mode=1, caller=0x6ba756):
            return (f' mov dword ptr [{E.CONTEXT:#x}],{context}\n mov dword ptr [{E.A:#x}],{a}\n'
                    f' mov dword ptr [{E.A + 4:#x}],{role}\n mov dword ptr [{E.A + 12:#x}],{ROOT_OBJECT}\n'
                    f' mov ebp,offset frame\n mov dword ptr [frame+44],{mode}\n mov dword ptr [frame+36],{caller}\n'
                    f' mov dword ptr [frame+40],offset s_{path}\n mov ecx,{root}\n mov ebx,11\n mov esi,22\n mov edi,33\n'
                    f' jmp {self.now["click"]:#x}\n')
        admitted = {s.stem: case(path=s.stem) for s in wider.chosen()}
        admitted['after_freeport'] = case(context=2)
        other = {name: case(path=name) for name in ('near', 'cached', 'bunker', 'short')}
        other.update(guest=case(role=38), closed=case(a=3), other_root=case(root=0x5555), context1=case(context=1),
                     context4=case(context=4), encounter=case(mode=2), other_caller=case(caller=0x6ba6d4))
        rows = self.run_cases({**admitted, **other}, {'admit': E.ADMIT, 'prior': self.prior['click']},
                              ('mov eax,[regs+4]', 'mov eax,[regs+12]', 'mov eax,[regs+24]', 'mov eax,[regs+28]'))
        for name in admitted:
            self.assertEqual(rows[name]['exit'], 'admit', name)
            self.assertEqual(rows[name]['values'], [ROOT_OBJECT, 11, 22, 33], name)     # ECX, EBX, ESI, EDI kept
        for name in other:
            self.assertEqual(rows[name]['exit'], 'prior', name)

    def test_park_needs_the_committed_story(self):
        def case(context=3, committed=3, story=17, coop=1, resume=0):
            return (f' mov dword ptr [{E.CONTEXT:#x}],{context}\n mov dword ptr [{E.COMMITTED:#x}],{committed}\n'
                    f' mov dword ptr [{L.STORY:#x}],{story}\n mov dword ptr [{E.COOP:#x}],{coop}\n'
                    f' mov dword ptr [{E.R:#x}],{resume}\n jmp {self.now["park"]:#x}\n')
        admitted = {'story': case(), 'resumed': case(context=2, resume=3)}
        other = {'uncommitted': case(committed=0), 'encounter': case(committed=4), 'no_story': case(story=0),
                 'bunker_departure': case(context=1), 'encounter_return': case(context=4), 'single': case(coop=0),
                 'busy': case(resume=1)}
        rows = self.run_cases({**admitted, **other}, {'admit': E.PARK_ADMIT, 'prior': self.prior['park']}, ())
        for name in admitted:
            self.assertEqual(rows[name]['exit'], 'admit', name)
        for name in other:
            self.assertEqual(rows[name]['exit'], 'prior', name)

    def test_both_acceptances_bind_only_the_story_from_a_return_map(self):
        for role, bound, host in (('host', E.HOST_ACCEPT, True), ('guest', E.GUEST_ACCEPT, False)):
            def case(slot=3, target=1, source=3, story=17, committed=3 if host else 0, answer=1):
                return (f' mov dword ptr [bound],{answer}\n mov dword ptr [{E.TARGET:#x}],{target}\n'
                        f' mov dword ptr [{E.SOURCE:#x}],{source}\n mov dword ptr [{L.STORY:#x}],{story}\n'
                        f' mov dword ptr [{E.COMMITTED:#x}],{committed}\n mov eax,{slot}\n jmp {self.now[role]:#x}\n')
            admitted = {'story': case(), 'after_freeport': case(source=2)}
            other = {'slot4': case(slot=4), 'bunker_source': case(source=1), 'encounter_source': case(source=4),
                     'bunker_target': case(target=4), 'no_story': case(story=0)}
            if host:
                other['uncommitted'] = case(committed=0)
            rows = self.run_cases({**admitted, **other, 'refused': case(answer=0)},
                                  {'bound': bound, 'failed': E.FAIL, 'prior': self.prior[role]},
                                  (f'mov eax,[{E.TARGET:#x}]', 'mov eax,[binds]', 'mov eax,[regs]'))
            with self.subTest(role=role):
                for name in admitted:
                    self.assertEqual((rows[name]['exit'], rows[name]['values'][:2]), ('bound', [3, 1]), name)
                self.assertEqual((rows['refused']['exit'], rows['refused']['values'][:2]), ('failed', [1, 1]))
                for name in other:
                    self.assertEqual((rows[name]['exit'], rows[name]['values'][1]), ('prior', 0), name)
                self.assertEqual(rows['slot4']['values'][2], 4)                          # EAX kept for the accepted page

    def test_a_second_application_is_refused(self):
        with self.assertRaises(ValueError):
            L.plan(self.new)


if __name__ == '__main__':
    unittest.main()
