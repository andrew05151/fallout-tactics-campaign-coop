"""Release V1: the sound slot is stopped before its data is released (``tools/campaign_sound_stop_order.py``)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_sound_stop_order as layer
from tools.campaign_session_lifecycle import offset

END_SAMPLE, END_3D, AUTO = 0x7fc2e0, 0x7fc2dc, 0x7fc2a4          # the import slots the routine calls through
ORDER = f'''.intel_syntax noprefix
.section .text,"ax"
.global stop
stop:
 push esi
 mov esi,ecx
 mov eax,[esi+0x1c]
 test eax,eax
 je three
 push eax
 call dword ptr ds:[{END_SAMPLE:#x}]
three:
 mov eax,[esi+0x20]
 test eax,eax
 je release
 push eax
 call dword ptr ds:[{END_3D:#x}]
 mov ecx,[esi+0x20]
 push 0
 push ecx
 call dword ptr ds:[{AUTO:#x}]
release:
 mov ecx,[esi+0x18]
 test ecx,ecx
 je out
 mov eax,[ecx]
 call dword ptr [eax+4]
 mov dword ptr [esi+0x18],0
out:
 pop esi
 ret
'''
HELPERS = '''
note:
 push ecx
 mov ecx,[logn]
 mov [log+ecx*4],eax
 inc dword ptr [logn]
 pop ecx
 ret
s_end: mov eax,[esp+4]
 or eax,0x100
 call note
 ret 4
s_end3: mov eax,[esp+4]
 or eax,0x300
 call note
 ret 4
s_auto: mov eax,[esp+4]
 shl eax,4
 or eax,[esp+8]
 or eax,0x4000
 call note
 ret 8
r_rel: mov eax,0x900
 call note
 ret
'''
DATA = '''
log: .zero 64
logn: .long 0
keep: .zero 16
res: .long vt
vt: .long 0,r_rel
slot: .zero 0x40
'''
END_SAMPLE_CALL, END_3D_CALL, AUTO_OFF, RELEASE = 0x105, 0x307, 0x4070, 0x900


def case(memory, sample, sample3d):
    clear = ''.join(f' mov dword ptr [log+{4 * i}],0\n' for i in range(8))
    return clear + f''' mov dword ptr [logn],0
 mov dword ptr [{END_SAMPLE:#x}],offset s_end
 mov dword ptr [{END_3D:#x}],offset s_end3
 mov dword ptr [{AUTO:#x}],offset s_auto
 mov dword ptr [slot+0x18],{'offset res' if memory else 0}
 mov dword ptr [slot+0x1c],{sample}
 mov dword ptr [slot+0x20],{sample3d}
 mov ebx,0x11
 mov esi,0x22
 mov edi,0x33
 mov ebp,0x44
 mov ecx,offset slot
 call {layer.SITE:#x}
 mov [keep],ebx
 mov [keep+4],esi
 mov [keep+8],edi
 mov [keep+12],ebp
'''


CASES = (('2D sample', 1, 5, 0, [END_SAMPLE_CALL, RELEASE]), ('3D sample', 1, 0, 7, [END_3D_CALL, AUTO_OFF, RELEASE]),
         ('both', 1, 5, 7, [END_SAMPLE_CALL, END_3D_CALL, AUTO_OFF, RELEASE]), ('no data', 0, 5, 0, [END_SAMPLE_CALL]),
         ('data only', 1, 0, 0, [RELEASE]), ('empty slot', 0, 0, 0, []))


class SoundStopOrder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_sound_stop_order')

    def bytes_at(self, raw):
        at = offset(raw, layer.SITE, 64)
        return raw[at:at + 64]

    def test_only_the_64_bytes_change_and_they_are_the_stock_instructions_in_the_new_order(self):
        self.assertEqual(self.bytes_at(self.before), layer.OLD)
        self.assertEqual(len(self.after), len(self.before))
        self.assertEqual([i for i in range(len(self.before)) if self.before[i] != self.after[i] and not
                          offset(self.before, layer.SITE, 64) <= i < offset(self.before, layer.SITE, 64) + 64], [])
        machine, _ = emitter.assemble(ORDER, layer.SITE, 'stop')
        self.assertEqual(self.bytes_at(self.after), machine)
        with self.assertRaises(ValueError):
            layer._append(self.after)

    def test_both_stop_calls_come_before_the_release_and_registers_survive(self):
        record = [f' mov eax,[log+{4 * i}]' for i in range(4)] + [' mov eax,[slot+0x18]'] + [f' mov eax,[keep+{4 * i}]' for i in range(4)]
        cases = [case(memory, sample, sample3d) for _, memory, sample, sample3d, _ in CASES]
        rows = imgemu.run(self.after, cases, record=record, data=DATA, helpers=HELPERS)
        for (name, memory, _, _, calls), row in zip(CASES, rows):
            with self.subTest(name):
                self.assertEqual([v for v in row['values'][:4] if v], calls)
                self.assertEqual(row['values'][5:], [0x11, 0x22, 0x33, 0x44])
                self.assertEqual(row['stack'], 0)
                if memory:
                    self.assertEqual(row['values'][4], 0)         # the data pointer is cleared after the release
        old = imgemu.run(self.before, [case(1, 5, 7)], record=record, data=DATA, helpers=HELPERS)[0]
        self.assertEqual(old['values'][0], RELEASE)               # the stock order freed first: what this corrects


if __name__ == '__main__':
    unittest.main()
