"""V1.2: the co-op menu says that the latest save is being looked for, from the start of the wait."""
import struct
import unittest

from tests import layer_base
from tools import campaign_game_over_return as ret
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_return_finding_word as layer

BEFORE, AFTER = layer_base.release_v1_images('campaign_return_finding_word')
imgemu = layer_base.imgemu
B, ASKING = layer.B, layer.ASKING
NEXT_PUMP = hotfix.jump_target(BEFORE, ret.PUMP_SITE)          # the return layer's pump: stubbed, or left in the chain


def text(label, value):
    units = ', '.join(str(ord(c)) for c in value)
    return f' .long 1, 0, {len(value)}\n{label}: .short {units}, 0\n'


DATA = 'menu: .zero 0x200\n'
for n in (0, 1):
    DATA += f'button{n}: .zero 0x200\nlabel{n}: .zero 0x100\n'
DATA += 'told: .long 0\nseen: .long 0\ntick_now: .long 100000\n'
DATA += text('words_back', 'BACK') + text('words_load', ret.LOAD_TEXT) + text('words_finding', layer.FINDING_TEXT)
DATA += text('words_loading', ret.LOADING_TEXT)
# the label's setter is replaced by one that stores the matching UTF-16 words and notes which they are: 1 FINDING, 2 LOADING, 3 LOAD
HELPERS = '''
string:
 mov eax,[esp+4]
 mov [ecx],eax
 ret 8
release:
 ret
told_text:
 cmp ecx,offset label1
 jne told_done
 mov eax,[esp+4]
 mov eax,[eax]
 mov edx,1
 mov ecx,offset words_finding
 cmp byte ptr [eax+1],'I'
 je told_it
 mov edx,2
 mov ecx,offset words_loading
 cmp byte ptr [eax+4],'I'
 je told_it
 mov edx,3
 mov ecx,offset words_load
told_it:
 mov [label1+0xeb],ecx
 shl dword ptr [seen],8
 or [seen],edx
 inc dword ptr [told]
told_done:
 ret 4
tick_stub:
 mov eax,[tick_now]
 ret
readable_stub:
 xor eax,eax
 ret 8
'''
READABLE_IMPORT = 0x7fc13c
FINDING, LOADING, LOAD = 1, 2, 3


def put(where, value):
    return f' mov dword ptr [{where}],{value}\n'


def clean(menu=True, words='words_load'):
    case = put(f'{B:#x}', 0) + put('told', 0) + put('seen', 0) + f' mov byte ptr [{ASKING:#x}],0\n'
    case += put('menu', ret.screens.SUBMENU_VTABLE) + put('menu+0x1c', 'offset button0')
    for n, name in enumerate(('words_back', words)):
        case += put(f'button{n}', ret.BUTTON_VTABLE) + put(f'button{n}+0x14b', f'offset label{n}')
        case += put(f'label{n}', ret.LABEL_VTABLE) + put(f'label{n}+0xeb', f'offset {name}')
    case += put('button0+0x20', 'offset button1')
    case += put(f'{ret.M:#x}', 1 if menu else 0) + put(f'{ret.F + 8:#x}', 'offset menu')
    for site, label in ((ret.NEW_STRING, 'string'), (ret.flow.code()[1]['release_string'], 'release'),
                        (ret.SET_TEXT_SITE, 'told_text')):
        case += (f' mov byte ptr [{site:#x}],0xe9\n mov eax,offset {label}\n sub eax,{site + 5:#x}\n'
                 f' mov dword ptr [{site + 1:#x}],eax\n')
    return case + put(f'{READABLE_IMPORT:#x}', 'offset readable_stub') + f' mov byte ptr [{NEXT_PUMP:#x}],0xc3\n'


def asking(value):
    return f' mov byte ptr [{ASKING:#x}],{value}\n'


PUMP = f' call {ret.PUMP_SITE:#x}\n'
RECORD = [' mov eax,[told]', ' mov eax,[seen]', f' movzx eax,byte ptr [{B:#x}]']


def run(*cases):
    return [row['values'] for row in imgemu.run(AFTER, list(cases), {}, RECORD, data=DATA, helpers=HELPERS)]


class Word(unittest.TestCase):
    def test_it_is_written_once_while_the_answer_is_awaited_and_taken_back(self):
        rows = run(clean() + PUMP,                                                      # nothing asked
                   clean() + asking(1) + PUMP + PUMP + PUMP,                            # asked: written once
                   clean() + asking(1) + PUMP + asking(2) + PUMP + PUMP,                # the answer: LOAD CAMPAIGN again
                   clean() + asking(1) + PUMP + asking(0) + PUMP,                       # a press of the player, or too long
                   clean() + asking(1) + PUMP + asking(3) + PUMP)                       # no save
        self.assertEqual(rows[0], [0, 0, 0])
        self.assertEqual(rows[1], [1, FINDING, 1])
        for row in rows[2:]:
            self.assertEqual(row, [2, FINDING << 8 | LOAD, 0])

    def test_without_the_co_op_menu_nothing_is_written_or_kept(self):
        rows = run(clean(menu=False) + asking(1) + PUMP,
                   clean() + asking(1) + PUMP + put(f'{ret.M:#x}', 0) + PUMP,           # the menu went away
                   clean(words='words_loading') + asking(1) + PUMP)                     # no LOAD CAMPAIGN to change
        self.assertEqual(rows[0], [0, 0, 0])
        self.assertEqual(rows[1], [1, FINDING, 0])
        self.assertEqual(rows[2], [0, 0, 0])


class WithTheReturnLayer(unittest.TestCase):
    """Both layers in the chain: the return layer's own words still follow."""

    def test_the_loading_word_follows_the_finding_word(self):
        # the return layer's pump runs for real; the pump behind it is stubbed
        behind = hotfix.jump_target(layer_base.release_v1_images('campaign_game_over_return')[0], ret.PUMP_SITE)
        case = clean().replace(f' mov byte ptr [{NEXT_PUMP:#x}],0xc3\n', f' mov byte ptr [{behind:#x}],0xc3\n')
        case += ''.join(put(f'{ret.B + at:#x}', 0) for at in range(0, ret.STATE_BYTES, 4))
        case += ''.join(put(f'{ret.S + at:#x}', 0) for at in range(0, ret.screens.STATE_BYTES, 4))
        case += put(f'{ret.TICK:#x}', 'offset tick_stub') + put(f'{ret.LOADING:#x}', 0)
        # asking: an answer not due yet, so the return layer's own pass only looks at the time
        case += asking(1) + put(f'{ret.B + ret.ASK_TICK:#x}', 100000) + put(f'{ret.B + ret.SCAN:#x}', 100000) + PUMP + PUMP
        # answered and being prepared
        case += asking(4) + put(f'{ret.LOADING:#x}', 1) + PUMP + PUMP
        # prepared
        case += put(f'{ret.LOADING:#x}', 3) + asking(0) + PUMP + PUMP
        rows = run(case)
        # FINDING, LOAD (this layer), LOADING (the return layer), LOAD (the return layer)
        self.assertEqual(rows[0][:2], [4, FINDING << 24 | LOAD << 16 | LOADING << 8 | LOAD])


class Sites(unittest.TestCase):
    def test_only_the_named_site_changes_and_a_second_application_is_refused(self):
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
        image = bytearray(BEFORE)
        image[imgemu.file_offset(BEFORE, ret.SET_TEXT_SITE)] ^= 0xff
        with self.assertRaises(ValueError):
            layer.plan(bytes(image))


if __name__ == '__main__':
    unittest.main()
