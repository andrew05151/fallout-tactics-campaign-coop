"""``campaign_recruiter_speech``: the talk dispatcher's recruit-master test, run as shipped bytes under qemu-i386 on the composed
product image through this layer.  The engine's string constructor and free are replaced by recording stubs (they need the Windows
heap); the actor is a fake with its own vtable.  Native evidence: ``poc/alpha4/ALPHA4_HOTFIX2_REPORT.md`` (Bunker Gamma recruiter).
"""
import struct
import unittest

from tests.layer_base import accepted_layers
from tests.layer_base import before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_recruiter_speech as L
from tools.campaign_session_lifecycle import offset

NORMAL = L.SITE + len(L.OLD)                      # test al,al : the dispatcher's own continuation
MAKE_SLOT, FREE_SLOT = 0xd1ff00, 0xd1ff04          # scratch words used only by the harness copy
PATCHES = [(L.MAKE_STRING, b'\xff\x25' + struct.pack('<I', MAKE_SLOT)), (L.FREE, b'\xff\x25' + struct.pack('<I', FREE_SLOT))]
DATA = '''
actor: .long 0
 .zero 0x1100
vtable: .zero 0x800
header: .long 0, 0, 0
chars: .zero 64
made: .long 0
literal: .long chars
codepage: .long 0
set_calls: .long 0
set_actor: .long 0
set_text: .long 0
freed: .long 0
freed_at: .long 0
is_master: .long 0
keep_reference: .long 0
'''
HELPERS = '''
fake_is_master:
 mov eax,[is_master]
 ret
fake_make:
 inc dword ptr [made]
 mov eax,[esp+4]
 mov [literal],eax
 mov eax,[esp+8]
 mov [codepage],eax
 mov dword ptr [header],1
 mov dword ptr [ecx],offset chars
 ret 8
fake_set:
 inc dword ptr [set_calls]
 mov [set_actor],ecx
 mov eax,[esp+4]
 mov eax,[eax]
 mov [set_text],eax
 mov eax,[keep_reference]
 add [header],eax
 ret 4
fake_free:
 inc dword ptr [freed]
 mov eax,[esp+4]
 mov [freed_at],eax
 ret
'''


def case(*, coop=1, context=1, master=1, keep=1, barter=0, saved=0, barter_world=0x1111):
    words = [(hex(L.COOP), coop), (hex(L.CONTEXT_WORD), context), (hex(MAKE_SLOT), 'offset fake_make'), (hex(FREE_SLOT), 'offset fake_free'),
             (hex(L.CODEPAGE), 1252), ('actor', 'offset vtable'), ('vtable+0x3f0', 'offset fake_is_master'),
             (f'vtable+{L.SET_CLICK_SPEECH:#x}', 'offset fake_set'), ('is_master', master), ('keep_reference', keep),
             (hex(L.WORLD), 0x1111), (hex(L.BARTER), barter), (hex(L.BARTER + 4), barter_world), (hex(L.BARTER + 28), saved)]
    text = ''.join(f' mov dword ptr [{a}],{v}\n' for a, v in words)
    return (text + ' mov ecx,offset actor\n mov edx,offset vtable\n mov ebx,0x33333333\n mov ebp,0x55555555\n mov esi,0x6666\n mov edi,0x7777\n'
            ' push 0xabcd\n jmp ' + hex(L.SITE) + '\n')


RECORD = (' mov eax,[made]', ' mov eax,[set_calls]', ' mov eax,[set_actor]\n sub eax,offset actor', ' mov eax,[set_text]\n sub eax,offset chars',
          ' mov eax,[literal]\n mov eax,[eax]', ' mov eax,[literal]\n mov eax,[eax+10]', ' mov eax,[codepage]', ' mov eax,[freed]',
          ' mov eax,[regs+12]', ' mov eax,[regs+20]', ' mov eax,[regs+24]', ' mov eax,[regs+28]')
NAMES = ('made', 'set_calls', 'set_actor', 'set_text', 'literal0', 'literal10', 'codepage', 'freed', 'ebx', 'ebp', 'esi', 'edi')


class RecruiterSpeech(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_recruiter_speech')
        cls.stock = before('campaign_recruiter_speech')

    def run_case(self, **form):
        row, = imgemu.run(self.image, [case(**form)], {'normal': NORMAL, 'speech': L.SPEECH_PATH}, RECORD, data=DATA, helpers=HELPERS,
                          patches=PATCHES)
        out = dict(zip(NAMES, row['values']))
        return row['exit'], row['stack'], out

    def test_the_layer_changes_one_call_and_appends_one_page(self):
        old, new = self.stock, self.image
        self.assertEqual(len(new), len(old) + 4096)
        at = offset(old, L.SITE, len(L.OLD))
        differing = [i for i in range(0x1000, len(old)) if new[i] != old[i]]
        self.assertTrue(set(differing) <= set(range(at, at + len(L.OLD))), 'only the recruit-master call and the tail size fields differ')
        self.assertIs(accepted_layers()[-21], L)
        self.assertEqual(L.HOOK_SPANS, ((L.SITE, len(L.OLD)),))

    def test_a_coop_bunker_recruiter_gets_the_greeting_and_takes_the_speech_path(self):
        exit_, stack, out = self.run_case()
        self.assertEqual(exit_, 'speech')
        self.assertEqual(stack, 4, 'the dispatcher stack is exactly as at its own branch (the pushed marker word only)')
        self.assertEqual((out['made'], out['set_calls'], out['set_actor'], out['set_text'], out['codepage'], out['freed']), (1, 1, 0, 0, 1252, 0))
        self.assertEqual(struct.pack('<I', out['literal0']), b'Recr')
        self.assertEqual(struct.pack('<I', out['literal10']), b'00_W')
        self.assertEqual((out['ebx'], out['ebp'], out['esi'], out['edi']), (0x33333333, 0x55555555, 0x6666, 0x7777))

    def test_the_temporary_string_is_freed_when_the_setter_keeps_no_reference(self):
        exit_, _, out = self.run_case(keep=0)
        self.assertEqual((exit_, out['freed']), ('speech', 1))

    def test_everything_else_keeps_the_stock_branch(self):
        for name, form in {'not a recruit master': dict(master=0), 'single player': dict(coop=0), 'not a Bunker': dict(context=0),
                           'mission context': dict(context=2),
                           'mission with a field barter holding the context at 1': dict(barter=1, saved=3),
                           'encounter field barter': dict(barter=1, saved=2), 'authored special field barter': dict(barter=1, saved=4)}.items():
            with self.subTest(name=name):
                exit_, stack, out = self.run_case(**form)
                self.assertEqual(exit_, 'normal')
                self.assertEqual((out['made'], out['set_calls']), (0, 0))
                self.assertEqual(stack, 4)
                self.assertEqual((out['ebx'], out['ebp'], out['esi'], out['edi']), (0x33333333, 0x55555555, 0x6666, 0x7777))

    def test_a_stale_or_unrelated_barter_record_does_not_disable_the_bunker_greeting(self):
        for name, form in {'record of an older World': dict(barter=1, saved=3, barter_world=0x2222),
                           'a Bunker direct barter of this World': dict(barter=1, saved=1),
                           'bound without a saved context': dict(barter=1, saved=0), 'unbound with a stale word': dict(barter=0, saved=3)}.items():
            with self.subTest(name=name):
                exit_, _, out = self.run_case(**form)
                self.assertEqual((exit_, out['set_calls']), ('speech', 1))

    def test_the_stock_branch_keeps_the_recruit_master_answer(self):
        row, = imgemu.run(self.image, [case(coop=0, master=1)], {'normal': NORMAL}, (' mov eax,[regs]\n and eax,0xff',), data=DATA,
                          helpers=HELPERS, patches=PATCHES)
        self.assertEqual(row['values'], [1])


if __name__ == '__main__':
    unittest.main()
