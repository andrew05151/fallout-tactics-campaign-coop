"""Release V1 crash note: the game's own filter writes it, and the launcher's decoder reads exactly those bytes."""
from hashlib import sha256
from pathlib import Path
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'packaging/alpha02'))
import alpha02_crash as crash
from tests.layer_base import release_v1_images, imgemu
from tools import campaign_crash_note as layer
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

FAULT, NEXT = 0x4df725, 0x7aa47b
STACK_WORDS = (0x11111111, 0x401000, 0x4df000, 0x2222)
FILE_WORDS = 1200

DATA = '''
record: .long 0xC0000005,0,0,0x4df725,2,0,0x28de
context: .zero 0x9c
 .long 0x11,0x22,0x33,0x44,0x55,0x66,0x77
 .long 0x4df725,0x23,0x246
fault_esp: .long 0
 .long 0x2b
pointers: .long record,context
stack_data: .long 0x11111111,0x401000,0x4df000,0x2222
 .zero 0x200
world: .zero 0x300
module_a: .zero 0x200
module_b: .zero 0x200
file_buf: .zero 0x2000
file_len: .long 0
opened: .long 0
closed: .long 0
name_buf: .zero 260
'''

# The stubs keep ESI, EDI and EBX, as the real stdcall APIs do.
HELPERS = r'''
fake_createfile:
 inc dword ptr [opened]
 push esi
 push edi
 mov esi,[esp+12]
 mov edi,offset name_buf
 call copy
 pop edi
 pop esi
 mov eax,0x55
 ret 28
fake_writefile:
 push esi
 push edi
 mov esi,[esp+16]
 mov ecx,[esp+20]
 mov edi,offset file_buf
 add edi,[file_len]
 add [file_len],ecx
 rep movsb
 pop edi
 pop esi
 mov eax,1
 ret 20
fake_close:
 inc dword ptr [closed]
 mov eax,1
 ret 4
fake_isbad:
 mov eax,1
 cmp dword ptr [esp+8],0x200
 ja 2f
 cmp dword ptr [esp+4],0x10000
 jb 2f
 xor eax,eax
2:
 ret 8
fake_tick:
 mov eax,0x1234
 ret
fake_gmh:
 mov eax,1
 ret 4
fake_gpa:
 mov edx,[esp+8]
 mov eax,offset fake_enum
 cmp byte ptr [edx+3],'E'
 je 3f
 mov eax,offset fake_base
3:
 ret 8
fake_enum:
 mov edx,[esp+8]
 mov dword ptr [edx],offset module_a
 mov dword ptr [edx+4],offset module_b
 mov edx,[esp+16]
 mov dword ptr [edx],8
 mov eax,1
 ret 16
fake_base:
 push esi
 push edi
 mov edi,[esp+20]
 mov esi,offset name_bos
 cmp dword ptr [esp+16],offset module_a
 je 4f
 mov esi,offset name_dll
4:
 call copy
 pop edi
 pop esi
 ret 16
fake_modulename:
 push esi
 push edi
 mov edi,[esp+16]
 mov esi,offset name_exe
 call copy
 pop edi
 pop esi
 mov eax,16
 ret 12
copy:
 lodsb
 stosb
 test al,al
 jnz copy
 ret
name_bos: .asciz "BOS.exe"
name_dll: .asciz "sound.dll"
name_exe: .asciz "C:\\co op\\BOS.exe"
'''

STUBS = dict(CreateFileA='fake_createfile', WriteFile='fake_writefile', CloseHandle='fake_close',
             IsBadReadPtr='fake_isbad', GetTickCount='fake_tick', GetModuleHandleA='fake_gmh',
             GetProcAddress='fake_gpa', GetModuleFileNameA='fake_modulename')


def prepare():
    fill = ''.join(f' mov dword ptr [{layer.IAT[name]:#x}],offset {stub}\n' for name, stub in STUBS.items())
    return fill + f'''
 mov dword ptr [fault_esp],offset stack_data
 mov dword ptr [module_a+0x3c],0x40
 mov dword ptr [module_a+0x90],0x2000
 mov dword ptr [module_b+0x3c],0x40
 mov dword ptr [module_b+0x90],0x1000
 mov dword ptr [{layer.COOP:#x}],1
 mov dword ptr [{layer.CONTEXT:#x}],3
 mov dword ptr [{layer.WORLD:#x}],offset world
 mov dword ptr [world+{layer.WORLD_TICK:#x}],777
 push offset pointers
 call {layer.SITE:#x}
'''


class CrashNote(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_crash_note')

    def test_one_site_and_the_stock_instructions_follow_the_note(self):
        page = hotfix.next_page_address(self.before)
        self.assertTrue(page <= hotfix.jump_target(self.after, layer.SITE) < page + hotfix.PAGE)
        self.assertEqual(self.after[offset(self.after, layer.SITE, 5) + 5:][:1],
                         self.before[offset(self.before, layer.SITE, 5) + 5:][:1])
        with self.assertRaisesRegex(ValueError, 'exception filter'):
            layer.verify(self.after)

    def test_the_game_writes_a_note_the_launcher_decodes_and_only_once(self):
        record = [f'mov eax,dword ptr [file_buf+{4*i}]' for i in range(FILE_WORDS)] + [
            'mov eax,dword ptr [file_len]', 'mov eax,dword ptr [opened]', 'mov eax,dword ptr [closed]',
            *[f'mov eax,dword ptr [name_buf+{4*i}]' for i in range(20)],
            'mov eax,dword ptr [regs+24]', 'mov eax,offset pointers']
        first = prepare()
        second = prepare()
        result = imgemu.run(self.after, [first, second], {'stock': NEXT}, record, data=DATA, helpers=HELPERS)
        values = result[0]['values']
        self.assertEqual(result[0]['exit'], 'stock')
        length, opened, closed = values[FILE_WORDS:FILE_WORDS + 3]
        name = struct.pack('<20I', *values[FILE_WORDS + 3:FILE_WORDS + 23]).split(b'\0')[0]
        self.assertEqual(name, b'C:\\co op\\core\\user\\coop-crash.bin')
        self.assertEqual(values[-2], values[-1], 'the displaced mov esi,[esp+8] must load the exception pointers')
        self.assertEqual((opened, closed), (1, 1))
        # the second crash of the process writes nothing
        self.assertEqual(result[1]['values'][FILE_WORDS + 1], 1)
        raw = struct.pack(f'<{FILE_WORDS}I', *values[:FILE_WORDS])[:length]
        note = crash.decode(raw)
        self.assertIsNotNone(note)
        self.assertEqual((note['code'], note['address'], note['param0'], note['param1']), (0xC0000005, FAULT, 0, 0x28de))
        self.assertEqual((note['edi'], note['eax'], note['eip'], note['eflags']), (0x11, 0x66, FAULT, 0x246))
        self.assertEqual((note['coop'], note['context'], note['worldtick'], note['tick']), (1, 3, 777, 0x1234))
        self.assertEqual(note['stack_bytes'], 0x200)           # 8 KiB shrunk to what is readable
        self.assertEqual([row[1:] for row in note['module_list']], [(0x2000, 'BOS.exe'), (0x1000, 'sound.dll')])
        # the emulator maps no PE header, so the game's own entry is placed where Windows puts it
        note['module_list'][0] = (0x400000, 0x1400000, 'BOS.exe')
        ranges = crash.code_ranges(self.after)
        self.assertEqual(crash.place(FAULT, note), 'BOS.exe+0xDF725')
        listed = crash.stack_code(note, ranges)
        self.assertEqual(listed[:2], ['0x00401000 BOS.exe+0x1000', '0x004DF000 BOS.exe+0xDF000'])
        text = crash.text(dict(session='host-x', role='host'), note, ranges, [], [], None)
        self.assertIn('Exception: 0xC0000005 (read of 0x000028DE) at 0x004DF725 = BOS.exe+0xDF725', text)
        self.assertIn('World tick 777', text)
        self.assertIsNone(crash.decode(raw[:-1]), 'a note still being written is not reported')


if __name__ == '__main__':
    unittest.main()
