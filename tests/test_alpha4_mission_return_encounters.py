"""Layer campaign_mission_return_encounters: the click, park and acceptance decisions (shipped bytes under qemu-i386,
continuations and the binding check replaced by recorders), the restored special bytes and the widened map Save.

run (from the repository root):  python3 -m unittest tests.test_alpha4_mission_return_encounters
"""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.layer_base import imgemu, before, through                      # noqa: E402
from tools import campaign_mission_return_encounters as L                 # noqa: E402
from tools import campaign_return_special_deferral as deferral            # noqa: E402
from tools import campaign_hotfix_layer as hotfix                         # noqa: E402
from tools.campaign_session_lifecycle import offset                       # noqa: E402

M = 'campaign_mission_return_encounters'
ROOT_OBJECT = 0x4444
BIND_SLOT = 0x3800f00
PATHS = {'special': 'user/$$current$$/MissionT01.sav', 'mission': 'user/$$current$$/mission02.sav',
         'z': 'user/$$current$$/missionZ02.sav', 'bunker': 'user/$$current$$/bunker01.sav',
         'base': 'user/$$current$$/bunker02.mis'}
DATA = ''.join(f' .long {len(text)}\np_{key}: .word {", ".join(str(ord(c)) for c in text)}, 0\ns_{key}: .long p_{key}\n'
               for key, text in PATHS.items()) + 'frame: .zero 128\nbound: .long 0\nbinds: .long 0\n'
HELPERS = '''
s_readable: mov eax,1
 ret
s_bind: inc dword ptr [binds]
 mov eax,[bound]
 ret
'''


class ReturnEncounters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = before(M), through(M)

    def run_cases(self, cases, exits, record=(), patches=()):
        rows = imgemu.run(self.after, [text for _, text in cases], exits, record, data=DATA, helpers=HELPERS,
                          patches=list(patches))
        return {name: row for (name, _), row in zip(cases, rows)}

    def stubs(self):
        slot_r, slot_b = BIND_SLOT + 4, BIND_SLOT
        patches = [(L.READABLE, b'\xff\x25' + struct.pack('<I', slot_r)),
                   (L.NEW_BINDING, b'\xff\x25' + struct.pack('<I', slot_b))]
        prefix = (f' mov dword ptr [{slot_r:#x}],offset s_readable\n mov dword ptr [{slot_b:#x}],offset s_bind\n'
                  ' mov dword ptr [binds],0\n')
        return patches, prefix

    def test_click_admits_only_encounter_selections_on_a_live_host_return_map(self):
        patches, prefix = self.stubs()

        def case(context=3, a=2, role=1, root=ROOT_OBJECT, mode=2, caller=0x6bce1d, path='bunker'):
            return (prefix + f' mov dword ptr [{L.CONTEXT:#x}],{context}\n mov dword ptr [{L.A:#x}],{a}\n'
                    f' mov dword ptr [{L.A + 4:#x}],{role}\n mov dword ptr [{L.A + 12:#x}],{ROOT_OBJECT}\n'
                    f' mov ebp,offset frame\n mov dword ptr [frame+44],{mode}\n mov dword ptr [frame+36],{caller}\n'
                    f' mov dword ptr [frame+40],offset s_{path}\n mov ecx,{root}\n'
                    f' jmp {self.target(L.CLICK):#x}\n')
        admitted = (('random', case()), ('forced', case(mode=2, caller=0x6bcd14)), ('travel_special', case(mode=3, caller=0x6bcc98)),
                    ('vehicle', case(context=2, mode=4, caller=0x6ba756)),
                    ('special_revisit', case(mode=1, caller=0x6ba756, path='special')),
                    ('z_revisit', case(mode=1, caller=0x6ba756, path='z')),
                    ('mission_revisit', case(mode=1, caller=0x6ba756, path='mission')))
        stock = (('bunker', case(mode=1, caller=0x6ba756, path='bunker')), ('bunker_base', case(mode=1, caller=0x6ba756, path='base')),
                 ('other_caller', case(mode=1, caller=0x6ba6d4, path='special')), ('guest', case(role=38)),
                 ('closed', case(a=3)), ('other_root', case(root=0x5555)), ('context0', case(context=0)),
                 ('context5', case(context=5)))
        rows = self.run_cases(admitted + stock, {'admit': L.ADMIT, 'other': L.CLICK_NEXT_OTHER},
                              ('mov eax,[regs+4]',), patches)
        for name, _ in admitted:
            self.assertEqual(rows[name]['exit'], 'admit', name)
        for name, _ in stock:
            self.assertEqual(rows[name]['exit'], 'other', name)
        self.assertEqual(rows['random']['values'], [ROOT_OBJECT])          # ECX preserved
        self.assertEqual(rows['special_revisit']['values'], [ROOT_OBJECT])

    def target(self, site):
        at = offset(self.after, site, 6)
        if self.after[at] == 0x0f:
            return site + 6 + struct.unpack_from('<i', self.after, at + 2)[0]
        return hotfix.jump_target(self.after, site)

    def test_park_needs_the_committed_encounter(self):
        def case(context=3, committed=4, coop=1, resume=0):
            return (f' mov dword ptr [{L.CONTEXT:#x}],{context}\n mov dword ptr [{L.COMMITTED:#x}],{committed}\n'
                    f' mov dword ptr [{L.COOP:#x}],{coop}\n mov dword ptr [{L.R:#x}],{resume}\n jmp {self.target(L.PARK):#x}\n')
        cases = (('m3', case()), ('m2', case(context=2, resume=3)), ('uncommitted', case(committed=0)),
                 ('bunker_commit', case(committed=1)), ('not_coop', case(coop=0)), ('busy', case(resume=2)),
                 ('bunker_departure', case(context=1)), ('encounter', case(context=4)))
        rows = self.run_cases(cases, {'admit': L.PARK_ADMIT, 'prior': L.PARK_PRIOR})
        self.assertEqual({name: rows[name]['exit'] for name, _ in cases},
                         dict(m3='admit', m2='admit', uncommitted='prior', bunker_commit='prior', not_coop='prior',
                              busy='prior', bunker_departure='prior', encounter='prior'))

    def test_acceptance_from_a_mission_return_source(self):
        patches, prefix = self.stubs()

        def case(site, source=3, target=1, committed=4, bound=1):
            return (prefix + f' mov dword ptr [{L.SOURCE:#x}],{source}\n mov dword ptr [{L.TARGET:#x}],{target}\n'
                    f' mov dword ptr [{L.COMMITTED:#x}],{committed}\n mov dword ptr [bound],{bound}\n'
                    f' jmp {self.target(site):#x}\n')
        cases = []
        for role, site in (('host', L.HOST_REJECT), ('guest', L.GUEST_REJECT)):
            cases += [(f'{role}_m3', case(site)), (f'{role}_m2', case(site, source=2)),
                      (f'{role}_source5', case(site, source=5)), (f'{role}_target4', case(site, target=4)),
                      (f'{role}_unbound', case(site, bound=0)), (f'{role}_uncommitted', case(site, committed=0))]
        rows = self.run_cases(cases, {'host_ok': L.HOST_ACCEPT, 'guest_ok': L.GUEST_ACCEPT, 'fail': L.FAIL},
                              (f'mov eax,[{L.TARGET:#x}]', 'mov eax,[binds]'), patches)
        for role in ('host', 'guest'):
            for name in ('m3', 'm2'):
                row = rows[f'{role}_{name}']
                self.assertEqual((row['exit'], row['values']), (f'{role}_ok', [4, 1]), (role, name))
            for name, binds in (('source5', 0), ('target4', 0), ('unbound', 1)):
                row = rows[f'{role}_{name}']
                self.assertEqual((row['exit'], row['values'][1]), ('fail', binds), (role, name))
        self.assertEqual(rows['host_uncommitted']['exit'], 'fail')
        self.assertEqual(rows['guest_uncommitted']['exit'], 'guest_ok')   # the Guest holds no commit word

    def test_row_count_uses_the_living_party_after_a_mission(self):
        cases = [(str(c), f' mov dword ptr [{L.CONTEXT:#x}],{c}\n mov dword ptr [0x15a3018],6\n mov eax,6\n'
                          f' jmp {self.target_jmp(L.COUNT_SITE):#x}\n') for c in range(0, 6)]
        rows = imgemu.run(self.after, [t for _, t in cases], {'living': L.LIVING, 'cold': L.COLD_COUNT},
                          ('mov eax,[regs]',))
        self.assertEqual({name: row['exit'] for (name, _), row in zip(cases, rows)},
                         {'0': 'cold', '1': 'cold', '2': 'living', '3': 'living', '4': 'living', '5': 'cold'})
        self.assertTrue(all(row['values'] == [6] for row in rows))

    def target_jmp(self, site):
        return hotfix.jump_target(self.after, site)

    def test_a_declined_story_return_capture_check_keeps_the_world_register(self):
        # The parked test at the end of that check leaves ESI at the map path string; model exactly that.
        clobber = b'\xbe' + struct.pack('<I', 0x6e6705c) + b'\x31\xc0\xc3'          # mov esi,path ; xor eax,eax ; ret
        accept = b'\xbe' + struct.pack('<I', 0x6e6705c) + b'\xb8\x01\x00\x00\x00\xc3'
        case = f' mov esi,0x2fa7218\n jmp {L.CAPTURE_CALL:#x}\n'
        for image, result, expected in ((self.before, clobber, [0x6e6705c, 0]), (self.after, clobber, [0x2fa7218, 0]),
                                        (self.after, accept, [0x2fa7218, 1])):
            rows = imgemu.run(image, [case], {'next': L.CAPTURE_CALL + 5}, ('mov eax,[regs+4*6]', 'mov eax,[regs]'),
                              patches=[(L.STORY_CAPTURE, result)])
            self.assertEqual(rows[0]['exit'], 'next')
            self.assertEqual(rows[0]['values'], expected)

    def test_the_special_deferral_is_removed_and_save_widened(self):
        for site, old in ((deferral.AVAIL_SITE, deferral.AVAIL_OLD), (deferral.ROLL_SITE, deferral.ROLL_OLD)):
            self.assertEqual(self.after[offset(self.after, site, len(old)):][:len(old)], old)
        from tools import campaign_map_manual_save as save
        address, old = L.save_check(self.before)
        new = self.after[offset(self.after, address, 10):][:10]
        self.assertEqual(new, L.widened(old))
        named = address + 10 + old[9]
        cases = []
        for context in range(0, 7):
            cases.append((str(context), f' mov eax,{context}\n mov dword ptr [{save.COLD:#x}],0\n jmp {address:#x}\n'))
        rows = imgemu.run(self.after, [t for _, t in cases], {'named': named, 'after_pair': address + 10})
        exits = {name: row['exit'] for (name, _), row in zip(cases, rows)}
        self.assertEqual({k for k, v in exits.items() if v == 'named'}, {'1', '2', '3', '4'})

    def test_an_image_without_the_interim_deferral_is_refused(self):
        raw = bytearray(self.before)
        at = offset(self.before, deferral.AVAIL_SITE, 5)
        raw[at:at + 5] = deferral.AVAIL_OLD
        with self.assertRaises(ValueError):
            L.verify(bytes(raw))


if __name__ == '__main__':
    unittest.main()
