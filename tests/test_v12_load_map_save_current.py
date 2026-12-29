"""V1.2: a World Map save is recognised by the empty current map of its campaign database, whatever language wrote its header."""
import struct
import unittest

from tests import layer_base
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_load_map_save_current as layer

BEFORE, AFTER = layer_base.release_v1_images('campaign_load_map_save_current')
imgemu = layer_base.imgemu
NEXT = layer.CHOICE_CALL + 5
NAME = 'user/save/Mein Spiel.sav'


def string(text):
    return struct.pack('<I', 0x80000000 | len(text)) + text.encode('utf-16-le')


def save(current='', location='Ödland', cam_name='user/$$current$$/save.cam', width=5, height=3, tail=b'rest of the database'):
    """A save as the game writes it, with a tiny World Map and two other entries in front of the campaign database."""
    head = b'<saveh>\x002\x00\x01' + string('') + string('New Save Game') + string('') + string(location) + string('Oct 13 2203.')
    thumbnail = b'<zar>\x00' + bytes(range(256)) * 3 + b'<campaign_sav'          # a near miss on purpose
    database = (b'<campaign>\x0021\x00\x01' + string('campaigns/bos.cam') + struct.pack('<II', width, height) + bytes(4 * width * height)
                + string(current) + tail)
    entries = [('user/$$current$$/bunker01.sav', b'world one'), ('user/$$current$$/save.camp', b'x' * 40), (cam_name, database)]
    body = b'<campaign_save>\x001\x00' + struct.pack('<I', len(entries))
    for name, data in entries:
        body += string(name) + struct.pack('<I', len(data)) + data
    return head + thumbnail + body


def bytes_of(label, data):
    lines = ''.join(' .byte ' + ','.join(str(b) for b in data[n:n + 32]) + '\n' for n in range(0, len(data), 32))
    return f'{label}:\n{lines}'


FILES = {
    'map': save(),
    'tactical': save(current='user/$$current$$/mission10.sav'),
    'upper': save(cam_name='user/$$current$$/SAVE.CAM'),
    'other_version': save().replace(b'<campaign>\x0021\x00\x01', b'<campaign>\x0022\x00\x01'),
    'nocam': save(cam_name='user/$$current$$/other.sav'),
    'broad': save(width=2000),
    'huge': save()[:-1].replace(struct.pack('<I', 9) + b'world one', struct.pack('<I', 0xfffffff0) + b'world one'),
    'many': save().replace(b'<campaign_save>\x001\x00' + struct.pack('<I', 3), b'<campaign_save>\x001\x00' + struct.pack('<I', 99999)),
}
PATH = b'core/' + NAME.encode('latin1') + b'\0'
DATA = ('file_at: .long 0\nfile_len: .long 0\nexists: .long 1\nstock: .long 0\nalloc_fails: .long 0\nstock_calls: .long 0\n'
        'opened: .long 0\nclosed: .long 0\nallocated: .long 0\nfreed: .long 0\nwrong: .long 0\ncount: .long 0\n'
        f'capacity: .long {len(NAME)}\nlength: .long {len(NAME)}\nchars: .short {",".join(str(ord(c)) for c in NAME)},0\n'
        # spare capacity as an appended String has it: what follows the NUL is left over from the heap
        f' .short {",".join(["0x2f", "0x41"] * 20)}\nname: .long chars\nasked: .long 0\n'
        + bytes_of('path', PATH) + ''.join(bytes_of('f_' + key, value) for key, value in FILES.items())
        + 'memory: .zero 65536\n')
HELPERS = '''
stock_stub:
 inc dword ptr [stock_calls]
 mov eax,[stock]
 ret
to_ansi:
 push esi
 push edi
 push ecx
 mov esi,[esp+24]
 mov ecx,[esp+28]
 mov [asked],ecx
 mov edi,[esp+32]
 mov eax,ecx
copy_name:
 mov dl,[esi]
 mov [edi],dl
 add esi,2
 inc edi
 loop copy_name
 pop ecx
 pop edi
 pop esi
 ret 32
create:
 push esi
 push edi
 push ecx
 mov esi,[esp+16]
 mov edi,offset path
 mov ecx,''' + str(len(PATH)) + '''
 cld
 repe cmpsb
 je same
 inc dword ptr [wrong]
same:
 pop ecx
 pop edi
 pop esi
 cmp dword ptr [exists],0
 je missing
 inc dword ptr [opened]
 mov eax,0x44
 ret 28
missing:
 mov eax,-1
 ret 28
size:
 mov eax,[file_len]
 ret 8
alloc:
 cmp dword ptr [alloc_fails],0
 jne no_memory
 inc dword ptr [allocated]
 mov eax,offset memory
 ret 16
no_memory:
 xor eax,eax
 ret 16
read:
 push esi
 push edi
 push ecx
 mov edi,[esp+20]
 mov ecx,[esp+24]
 mov eax,[esp+28]
 mov [eax],ecx
 mov esi,[file_at]
 cld
 rep movsb
 pop ecx
 pop edi
 pop esi
 mov eax,1
 ret 20
release:
 cmp dword ptr [esp+4],offset memory
 je ours
 inc dword ptr [wrong]
ours:
 inc dword ptr [freed]
 ret 12
close:
 inc dword ptr [closed]
 ret 4
'''
STUBS = ((layer.TO_ANSI, 'to_ansi'), (layer.CREATE_FILE, 'create'), (layer.FILE_SIZE, 'size'), (layer.ALLOC, 'alloc'),
         (layer.READ_FILE, 'read'), (layer.FREE, 'release'), (layer.CLOSE_HANDLE, 'close'))


def put(where, value):
    return f' mov dword ptr [{where}],{value}\n'


def clean(key, exists=1, stock=0, alloc_fails=0):
    text = ''.join(put(f'{at:#x}', f'offset {label}') for at, label in STUBS)
    text += (f' mov byte ptr [{layer.HEADER_CHOICE:#x}],0xe9\n mov eax,offset stock_stub\n sub eax,{layer.HEADER_CHOICE + 5:#x}\n'
             f' mov dword ptr [{layer.HEADER_CHOICE + 1:#x}],eax\n')
    for word, value in (('file_at', f'offset f_{key}'), ('file_len', len(FILES[key])), ('exists', exists), ('stock', stock),
                        ('alloc_fails', alloc_fails), ('stock_calls', 0), ('opened', 0), ('closed', 0), ('allocated', 0), ('freed', 0),
                        ('wrong', 0), ('asked', 0), ('capacity', len(NAME))):
        text += put(word, value)
    return text


CALL = (' mov ebx,offset name\n mov ecx,0x2222\n mov edx,0x3333\n mov esi,0x4444\n mov edi,0x5555\n mov ebp,0x6666\n'
        f' jmp {layer.CHOICE_CALL:#x}\n')
RECORD = [' mov eax,[regs+0]', ' mov eax,[regs+4]', ' mov eax,[regs+8]', ' mov eax,[regs+12]\n sub eax,offset name',
          ' mov eax,[regs+20]', ' mov eax,[regs+24]', ' mov eax,[regs+28]', ' mov eax,[opened]\n sub eax,[closed]',
          ' mov eax,[allocated]\n sub eax,[freed]', ' mov eax,[wrong]', ' mov eax,[stock_calls]', ' mov eax,[opened]']


def run(*cases):
    rows = imgemu.run(AFTER, [case + CALL for case in cases], {'next': NEXT}, RECORD, data=DATA, helpers=HELPERS)
    for row in rows:
        assert row['exit'] == 'next' and row['stack'] == 0, row
    return [row['values'] for row in rows]


class Choice(unittest.TestCase):
    def answers(self, *cases):
        rows = run(*cases)
        for row in rows:
            self.assertEqual(row[1:7], [0x2222, 0x3333, 0, 0x6666, 0x4444, 0x5555])       # only EAX changes
            self.assertEqual(row[7:10], [0, 0, 0])                                        # nothing left open or allocated
        return [row[0] for row in rows]

    def test_the_empty_current_map_is_the_world_map(self):
        self.assertEqual(self.answers(clean('map'), clean('upper'), clean('tactical')), [1, 1, 0])

    def test_the_name_is_read_by_its_length_not_its_capacity(self):
        # [name-8] is the capacity, [name-4] the length (the constructor 0x6c8c50): appending leaves spare capacity
        cases = [clean('map') + put('capacity', capacity) for capacity in (len(NAME), len(NAME) + 9, 260, 261, 0x1000)]
        rows = imgemu.run(AFTER, [case + CALL for case in cases], {'next': NEXT}, [' mov eax,[regs+0]', ' mov eax,[asked]'],
                          data=DATA, helpers=HELPERS)
        self.assertEqual([row['values'] for row in rows], [[1, len(NAME)]] * len(cases))

    def test_the_old_test_still_answers_first(self):
        rows = run(clean('tactical', stock=1))
        self.assertEqual((rows[0][0], rows[0][10], rows[0][11]), (1, 1, 0))

    def test_anything_unexpected_is_not_a_world_map_save(self):
        cases = [clean(key) for key in ('other_version', 'nocam', 'broad', 'huge', 'many')]
        cases += [clean('map', exists=0), clean('map', alloc_fails=1)]
        self.assertEqual(self.answers(*cases), [0] * len(cases))

    def test_every_cut_short_copy_ends_without_a_fault(self):
        whole = len(FILES['map'])
        needed = whole - len(b'rest of the database')
        loop = (clean('map') + put('count', 0) + ' mov ebp,0\ncut_{n}:\n mov [file_len],ebp\n push ebp\n mov ebx,offset name\n'
                f' mov byte ptr [{NEXT:#x}],0xc3\n call {layer.CHOICE_CALL:#x}\n pop ebp\n add [count],eax\n inc ebp\n'
                f' cmp ebp,{whole}\n jbe cut_{{n}}\n')
        rows = imgemu.run(AFTER, [loop.format(n=0)], {}, [' mov eax,[count]', ' mov eax,[opened]\n sub eax,[closed]',
                                                          ' mov eax,[allocated]\n sub eax,[freed]'], data=DATA, helpers=HELPERS)
        self.assertEqual(rows[0]['values'], [whole - needed + 1, 0, 0])


class Sites(unittest.TestCase):
    def test_only_the_named_call_changes_and_a_second_application_is_refused(self):
        changed = {i for i, (a, b) in enumerate(zip(BEFORE, AFTER)) if a != b}
        at = imgemu.file_offset(BEFORE, layer.CHOICE_CALL)
        pe = struct.unpack_from('<I', BEFORE, 60)[0]
        headers = set(range(pe, struct.unpack_from('<I', BEFORE, pe + 24 + 60)[0]))
        self.assertEqual(changed - set(range(at, at + 5)) - headers, set())
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer.plan(AFTER)
        image = bytearray(BEFORE)
        image[imgemu.file_offset(BEFORE, layer.HEADER_CHOICE)] ^= 0xff
        with self.assertRaises(ValueError):
            layer.plan(bytes(image))


if __name__ == '__main__':
    unittest.main()
