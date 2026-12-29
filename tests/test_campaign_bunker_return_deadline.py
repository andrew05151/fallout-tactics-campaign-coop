"""Exercise the original recovery timer with modeled Bunker-return state."""

from pathlib import Path
import shutil
import struct
import unittest

from tests.test_campaign_runtime_roster import execute
from tools import campaign_bunker_return_deadline as deadline


PARENT = Path(__file__).resolve().parents[1] / (
    'poc/alpha02-goal08/work/winpe7-m3-success-bunker-publication-native/host-game/BOS.exe')
TRANSITION = deadline.transition
TERMINAL = TRANSITION.bunker.DATA
CAPTURE = TRANSITION.entry.capture.DATA
ENTRY = TRANSITION.entry.DATA
RESUME = TRANSITION.resume.DATA
ADDRESS = 0x181000


def probe(*, bunker_return, committed=0, busy_offset=None):
    old, symbols = TRANSITION.code()
    begin = symbols['parked_entry_deadline']
    end = symbols['original_entry_begin'] + 12
    clock = old[begin-TRANSITION.ADDRESS:end-TRANSITION.ADDRESS]
    imported = deadline.returning.helpers()['capture'][1]['bunker_lease']
    machine, _ = deadline.code(ADDRESS)
    timed = int(bunker_return or committed != 0)
    timed_out = timed if busy_offset is None else 0
    setup = f'''
 mov dword ptr [{TERMINAL:#x}],6
 mov dword ptr [{TRANSITION.bunker.COMMITTED_CONTEXT:#x}],{committed}
 mov dword ptr [{RESUME:#x}],2
 mov dword ptr [0x948000],1
'''
    if busy_offset is not None:
        setup += f' mov dword ptr [{CAPTURE+busy_offset:#x}],1\n'
    body = f'''
 pushad
 mov dword ptr [current_time],100
 call {ADDRESS:#x}
 cmp dword ptr [{TERMINAL+0x288:#x}],{timed}
 jne failed
 cmp dword ptr [menu_exits],0
 jne failed
 mov dword ptr [current_time],90099
 call {ADDRESS:#x}
 cmp dword ptr [menu_exits],0
 jne failed
 mov dword ptr [current_time],90100
 call {ADDRESS:#x}
 cmp dword ptr [menu_exits],{timed_out}
 jne failed
 cmp dword ptr [{ENTRY:#x}],{13 if timed_out else 0}
 jne failed
 cmp dword ptr [{ENTRY+32:#x}],{8 if timed_out else 0}
 jne failed
 cmp dword ptr [{ENTRY+36:#x}],0
 jne failed
 popad
 mov eax,1
 stc
 ret
'''
    data = 'current_time: .long 0\nmenu_exits: .long 0'
    stub = f'cmp esi,offset world\n jne failed\n mov eax,{int(bunker_return)}\n ret'
    parked = TRANSITION.resume.code(0,0)[1]['parked']
    extras = (
        (ADDRESS, 'deadline', 'ax', '.byte '+','.join(map(str, machine))),
        (0x182000, 'probe', 'ax', body),
        (0x188000, 'clock_data', 'aw', data),
        (0x189000, 'read_clock', 'ax', 'read_clock: mov eax,[current_time]\n ret'),
        (begin, 'original_deadline', 'ax', '.byte '+','.join(map(str, clock))),
        (TRANSITION.PARKED_ENTRY_CHECK+7, 'normal_after_check', 'ax', 'ret'),
        (imported, 'bunker_lease', 'ax', stub),
        (parked, 'parked_lease', 'ax', 'mov eax,1\n ret'),
        (0x6c4dd0, 'allocation', 'ax', 'cmp dword ptr [esp+4],0x124\n jne failed\n mov eax,0x123400\n ret'),
        (0x6bff50, 'menu', 'ax', 'inc dword ptr [menu_exits]\n ret 4'),
        (0x7fc14c, 'clock_iat', 'aw', '.long read_clock'),
        (0x8bddb8, 'window', 'aw', '.long 0x456700'),
        (0x948000, 'enabled', 'aw', '.long 0'),
        (0xd02000, 'context', 'aw', '.long 0'),
        (TERMINAL, 'terminal', 'aw', '.zero 0x290'),
        (RESUME, 'resume', 'aw', '.long 0'),
        (CAPTURE, 'capture', 'aw', '.zero 0x80'),
        (ENTRY, 'entry', 'aw', '.zero 0x80'),
    )
    return execute(mutation=setup, call_address=0x182000, extras=extras)


class BunkerReturnDeadline(unittest.TestCase):
    @unittest.skipUnless(shutil.which('qemu-i386'), 'i386 code execution required')
    def test_qualified_return_reuses_original_timeout_and_write_guards(self):
        for options in (
                {'bunker_return': True},
                {'bunker_return': True, 'committed': 3},
                {'bunker_return': True, 'busy_offset': 36},
                {'bunker_return': True, 'busy_offset': 60},
                {'bunker_return': False},
                {'bunker_return': False, 'committed': 3}):
            with self.subTest(options=options):
                result = probe(**options)
                self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))

    @unittest.skipUnless(PARENT.is_file(), 'exact private Bunker-return PE required')
    def test_exact_overlay_preserves_original_timer_and_other_native_routes(self):
        raw = PARENT.read_bytes()
        image = deadline.overlay(raw)
        layout = TRANSITION.layout.inspect(raw)
        address = deadline.returning.pe.BASE + layout['size_of_image']
        site = TRANSITION.PARKED_ENTRY_CHECK
        offset = TRANSITION.fidelity.session.lifecycle.offset(raw, site, 7)
        self.assertEqual(image[offset+5:offset+7], raw[offset+5:offset+7])
        self.assertEqual(struct.unpack_from('<i', image, offset+1)[0]+site+5, address)
        self.assertEqual(len(image), len(raw)+4096)
        _, optional, _ = deadline.returning.pe.pe._headers(raw)
        header = layout['sections'][-1]['header']
        allowed = set()
        for at, size in ((offset,5), (optional+4,4), (optional+56,4), (header+8,4), (header+16,4)):
            allowed.update(range(at, at+size))
        self.assertLessEqual({i for i, (before, after) in enumerate(zip(raw, image)) if before != after},
                             allowed)
