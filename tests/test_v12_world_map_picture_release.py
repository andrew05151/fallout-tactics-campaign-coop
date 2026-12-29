"""V1.2: the reset of the campaign database releases the World Map's terrain picture instead of forgetting it."""
import struct
import unittest

from tests import layer_base
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_world_map_picture_release as layer

BEFORE, AFTER = layer_base.release_v1_images('campaign_world_map_picture_release')
imgemu = layer_base.imgemu
NEXT = layer.CLEAR_SITE + len(layer.CLEAR_OLD)
BUILT = layer.CONSTRUCT_SITE + 5
DATA = 'base: .zero 0x300\nbase2: .zero 0x300\nvtable: .zero 16\npicture: .zero 32\nfreed: .long 0\nfreed_this: .long 0\nflags: .long 0\nseen: .long 0\n'
# the picture's own release (vtable +4): counts, notes which object, and spoils every register it may
HELPERS = '''
release:
 inc dword ptr [freed]
 mov [freed_this],ecx
 mov eax,0x0bad
 mov ecx,0x0bad
 mov edx,0x0bad
 clc
 ret
at_reset:
 mov eax,[ecx+0x1a5]
 mov [seen],eax
 ret
'''


def put(where, value):
    return f' mov dword ptr [{where}],{value}\n'


def jump_to(site, label):
    return (f' mov byte ptr [{site:#x}],0xe9\n mov eax,offset {label}\n sub eax,{site + 5:#x}\n'
            f' mov dword ptr [{site + 1:#x}],eax\n')


def clean(picture):
    return (put('freed', 0) + put('freed_this', 0) + put('seen', 0) + put('vtable+4', 'offset release') + put('picture', 'offset vtable')
            + put(f'base+{layer.PICTURE:#x}', picture))


CLEAR = (' mov esi,offset base\n mov ebx,0\n mov eax,0x1111\n mov ecx,0x2222\n mov edx,0x3333\n mov edi,0x4444\n mov ebp,0x5555\n stc\n'
         f' jmp {layer.CLEAR_SITE:#x}\n')


class Release(unittest.TestCase):
    def test_the_picture_is_released_and_forgotten(self):
        record = [' mov eax,[freed]', ' mov eax,[freed_this]\n sub eax,offset picture', f' mov eax,[base+{layer.PICTURE:#x}]',
                  ' mov eax,[regs+0]', ' mov eax,[regs+4]', ' mov eax,[regs+8]', ' mov eax,[regs+12]', ' mov eax,[regs+20]',
                  ' mov eax,[regs+28]', ' mov eax,[regs+24]\n sub eax,offset base', ' mov eax,[kept_flags]\n and eax,1']
        rows = imgemu.run(AFTER, [clean('offset picture') + CLEAR], {'next': NEXT}, record, data=DATA, helpers=HELPERS)
        values = rows[0]['values']
        self.assertEqual(rows[0]['exit'], 'next')
        self.assertEqual(values[:3], [1, 0, 0])
        # EAX, ECX, EDX, EBX, EBP, EDI and ESI (the database) as they were; the carry too
        self.assertEqual(values[3:10], [0x1111, 0x2222, 0x3333, 0, 0x5555, 0x4444, 0])
        self.assertEqual(values[10], 1)

    def test_no_picture_releases_nothing(self):
        record = [' mov eax,[freed]', f' mov eax,[base+{layer.PICTURE:#x}]']
        rows = imgemu.run(AFTER, [clean(0) + CLEAR], {'next': NEXT}, record, data=DATA, helpers=HELPERS)
        self.assertEqual((rows[0]['exit'], rows[0]['values']), ('next', [0, 0]))

    def test_the_constructor_stores_zero_before_the_reset(self):
        # the never written word holds rubbish: the reset must find 0 there
        case = clean(0x0badf00d) + jump_to(layer.RESET, 'at_reset') + f' mov ecx,offset base\n jmp {layer.CONSTRUCT_SITE:#x}\n'
        rows = imgemu.run(AFTER, [case], {'built': BUILT}, [' mov eax,[seen]', ' mov eax,[freed]'], data=DATA, helpers=HELPERS)
        self.assertEqual((rows[0]['exit'], rows[0]['values']), ('built', [0, 0]))


class Sites(unittest.TestCase):
    def test_only_the_named_sites_change_and_a_second_application_is_refused(self):
        changed = {i for i, (a, b) in enumerate(zip(BEFORE, AFTER)) if a != b}
        sites = set()
        for site, size in layer.HOOK_SPANS:
            at = imgemu.file_offset(BEFORE, site)
            sites |= set(range(at, at + size))
        pe = struct.unpack_from('<I', BEFORE, 60)[0]
        headers = set(range(pe, struct.unpack_from('<I', BEFORE, pe + 24 + 60)[0]))
        self.assertEqual(changed - sites - headers, set())
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer.plan(AFTER)
        for site in (layer.CLEAR_SITE, layer.CONSTRUCT_SITE, 0x69d0bd):
            image = bytearray(BEFORE)
            image[imgemu.file_offset(BEFORE, site)] ^= 0xff
            with self.assertRaises(ValueError, msg=hex(site)):
                layer.plan(bytes(image))


if __name__ == '__main__':
    unittest.main()
