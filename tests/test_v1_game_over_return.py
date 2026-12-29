"""V1.1: after a co-op game over the Host's latest save is loaded and the Guest joins the new room by itself."""
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest import mock

from tests import layer_base
from tools import campaign_game_over_return as ret
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_latest_save as latest

BEFORE, AFTER = layer_base.release_v1_images('campaign_game_over_return')
imgemu = layer_base.imgemu

M, S, B = ret.M, ret.S, ret.B
RECORD, KIND = ret.quiet.RECORD, ret.go.GAMEOVER + 4
CLOSE_NEXT = 0x637a47
NEXT_PUMP = hotfix.jump_target(BEFORE, ret.PUMP_SITE)
TICK_STUB = f' mov dword ptr [{ret.TICK:#x}],offset tick_stub\n mov dword ptr [0x7fc13c],offset readable_stub\n'
HELPERS = '''
tick_stub:
 mov eax,[tick_now]
 ret
readable_stub:
 xor eax,eax
 ret 8
'''
DATA = '''
tick_now: .long 0
client: .zero 0x300
 .long 1, 0, 3
kept_text: .short 0x61, 0x62, 0x63, 0
 .long 1, 0, 3
name_text: .short 0x61, 0x62, 0x63, 0
'''


LABELS = ret.build(hotfix.next_page_address(BEFORE), *ret.previous(BEFORE))[1]


def put(where, value):
    return f' mov dword ptr [{where}],{value}\n'


def byte(at, value):
    return f' mov byte ptr [{B + at:#x}],{value}\n'


def press(value=1):
    return f' mov byte ptr [{S + ret.screens.CLICK:#x}],{value}\n'


def jump_to(site, label):
    """Replace the function at ``site`` by a helper."""
    return (f' mov byte ptr [{site:#x}],0xe9\n mov eax,offset {label}\n sub eax,{site + 5:#x}\n'
            f' mov dword ptr [{site + 1:#x}],eax\n')


def clean():
    words = ''.join(f' mov dword ptr [{B + at:#x}],0\n' for at in range(0, ret.STATE_BYTES, 4))
    words += put('tick_now', 100000)
    return words + ''.join(f' mov dword ptr [{S + at:#x}],0\n' for at in range(0, ret.screens.STATE_BYTES, 4)) + TICK_STUB


class Close(unittest.TestCase):
    def closed(self, host, kind, coop=1):
        return (clean() + f' mov dword ptr [{M:#x}],{coop}\n mov dword ptr [{RECORD:#x}],1\n mov dword ptr [{KIND:#x}],{kind}\n'
                + f' mov dword ptr [client+0x248],{host}\n mov dword ptr [client+0x134],5\n'
                + f' mov dword ptr [{ret.rejoin.KEPT:#x}],offset kept_text\n mov dword ptr [kept_text-12],1\n'
                + ''.join(f' mov dword ptr [{B + ret.LAST_ROOM + 4 * n:#x}],{n + 1}\n' for n in range(4))
                + f' mov dword ptr [{B + ret.LAST_NAME:#x}],offset name_text\n mov dword ptr [name_text-12],1\n'
                + ' mov byte ptr [client+0x1f3],1\n mov eax,offset client\n mov ebx,2\n mov ecx,3\n mov edx,4\n mov ebp,5\n mov edi,-1\n'
                + f' mov esi,offset client\n jmp {ret.CLOSE_SITE:#x}\n')

    def test_the_host_asks_and_the_guest_keeps_room_and_password(self):
        record = [f' mov eax,[{B + ret.ASK:#x}]', f' movzx eax,byte ptr [{B + ret.HOST:#x}]',
                  f' movzx eax,byte ptr [{B + ret.GUEST:#x}]', f' mov eax,[{B + ret.COLOUR:#x}]',
                  f' mov eax,[{B + ret.GUEST_PASSWORD:#x}]\n sub eax,offset kept_text', ' mov eax,[kept_text-12]',
                  f' mov eax,[{B + ret.OLD_ROOM + 12:#x}]', f' movzx eax,byte ptr [{S + ret.screens.STAGE:#x}]']
        rows = imgemu.run(AFTER, [self.closed(1, 1), self.closed(0, 2), self.closed(1, 3), self.closed(1, 1, coop=0)],
                          {'next': CLOSE_NEXT}, record, data=DATA, helpers=HELPERS)
        self.assertEqual([(row['exit'], row['stack']) for row in rows], [('next', 0)] * 4)
        host, guest, victory, single = (row['values'] for row in rows)
        self.assertEqual(host[:4] + host[7:], [1, 1, 0, 5, 1])
        self.assertEqual(guest[:7] + guest[7:], [0, 0, 1, 5, 0, 2, 4, 1])
        self.assertEqual(victory, [0, 0, 0, 0, victory[4], 1, 0, 0])
        self.assertEqual(single, victory)          # not co-op (Solo Play, ordinary multiplayer): nothing is kept or asked


class Chooser(unittest.TestCase):
    def test_only_the_layers_own_press_takes_the_name(self):
        def case(phase, click, opened):
            return (clean() + f' mov byte ptr [{B + ret.HOST:#x}],{phase}\n mov byte ptr [{S + ret.screens.CLICK:#x}],{click}\n'
                    + f' mov byte ptr [{S + ret.screens.OPENED:#x}],{opened}\n mov dword ptr [{B + ret.NAME:#x}],offset name_text\n'
                    + f' mov eax,0x1111\n jmp {ret.CHOOSER_SITE:#x}\n')
        record = [' mov eax,[regs]\n sub eax,offset name_text', f' movzx eax,byte ptr [{B + ret.HOST:#x}]']
        rows = imgemu.run(AFTER, [case(2, 0, 1), case(2, 1, 1), case(2, 0, 0), case(0, 0, 1), case(1, 0, 1)],
                          {'taken': ret.CHOOSER_TAKEN, 'stock': ret.CHOOSER_NEXT}, record, data=DATA, helpers=HELPERS)
        self.assertEqual((rows[0]['exit'], rows[0]['stack'], rows[0]['values']), ('taken', 0, [0, 4]))
        # a player's own press, V1 not yet pressed, nothing asked, the answer not yet there: the stock chooser (push 0x183)
        self.assertEqual([(row['exit'], row['stack'], row['values'][1]) for row in rows[1:]],
                         [('stock', 4, 0), ('stock', 4, 0), ('stock', 4, 0), ('stock', 4, 1)])


class Rows(unittest.TestCase):
    """Which row of the Join screen is the Host's new room."""

    def run_rows(self, *rooms, old_name='abc', closed_at=None, passes=(100000,), pressed=False, asked=False):
        """``rooms``: (guid word, name) per row.  Returns (index selected or 9, joins, GUEST).

        ``closed_at``: the tick of the CLOSE, noted by the layer's own routine.  ``passes``: the tick of each pass of the pump.
        ``pressed``: the player pressed a mouse button.  ``asked``: every join shows the stock password prompt and fails.
        """
        data = DATA + 'cfg: .zero 0x300\npeer: .zero 0x300\nwm: .zero 0x200\nlist: .zero 0x200\nvec: .zero 64\n'
        data += 'picked: .long 9\njoins: .long 0\n .long 1, 0, 3\nold: .short 0x61, 0x62, 0x63, 0\n'
        for n, (guid, name) in enumerate(rooms):
            units = ', '.join(str(ord(c)) for c in name)
            data += f'row{n}: .zero 0x140\ndesc{n}: .zero 0x80\n .long 1, 0, {len(name)}\nname{n}: .short {units}, 0\n'
        case = clean() + put('cfg', 0x805228) + put('cfg+0x100', 'offset peer') + put('cfg+0x125', 'offset list')
        case += ' mov byte ptr [cfg+0xf8],1\n mov byte ptr [cfg+0xf7],0x30\n' + put('cfg+0xb7', 'offset wm')
        case += put('wm+0x173', 'offset cfg') + put('peer', 0x824ec0) + put('peer+9', 0x824d34) + ' mov byte ptr [peer+8],0\n'
        case += put('list', 0x800a68) + put('list+0x103', 'offset vec') + put('list+0x107', f'offset vec+{4 * len(rooms)}')
        for n, (guid, name) in enumerate(rooms):
            case += put(f'vec+{4 * n}', f'offset row{n}') + put(f'row{n}', 0x8056e4) + put(f'row{n}+0x134', f'offset desc{n}')
            case += put(f'desc{n}', 0x833768) + put(f'desc{n}+8', f'offset name{n}') + put(f'desc{n}+0x25', guid)
        case += put(f'{M:#x}', 1) + put(f'{ret.F:#x}', 1) + put(f'{ret.F + 4:#x}', 3) + put(f'{ret.F + 12:#x}', 'offset cfg')
        case += put(f'{ret.F + 16:#x}', 'offset peer')
        if closed_at is None:
            case += put(f'{B + ret.OLD_ROOM:#x}', 1) + put(f'{B + ret.OLD_NAME:#x}', 'offset old' if old_name else 0)
            case += byte(ret.GUEST, 1)
        else:
            case += put(f'{B + ret.LAST_ROOM:#x}', 1) + put(f'{B + ret.LAST_NAME:#x}', 'offset old')
            case += put(f'{ret.rejoin.KEPT:#x}', 0) + put('tick_now', closed_at) + f' call {LABELS["wait_room"]:#x}\n'
        case += f' mov byte ptr [{S + ret.screens.OPENED:#x}],1\n' + press(int(pressed))
        for site, label in {0x6cdf30: 'get_row', 0x6cded0: 'pick', 0x6cde60: 'selected', 0x4a9820: 'join'}.items():
            case += jump_to(site, label)
        case += f' mov byte ptr [{NEXT_PUMP:#x}],0xc3\n'
        for tick in passes:
            case += put('tick_now', tick) + f' call {ret.PUMP_SITE:#x}\n'
        helpers = HELPERS + '''
get_row:
 mov eax,[esp+4]
 mov eax,[vec+eax*4]
 ret 4
pick:
 mov eax,[esp+4]
 mov [picked],eax
 ret 8
selected:
 mov eax,1
 ret
join:
 inc dword ptr [joins]
''' + (byte(ret.PROMPTED, 1) if asked else '') + ' ret 4\n'
        rows = imgemu.run(AFTER, [case], {}, [' mov eax,[picked]', ' mov eax,[joins]', f' movzx eax,byte ptr [{B + ret.GUEST:#x}]'],
                          data=data, helpers=helpers)
        return tuple(rows[0]['values'])

    def test_the_first_look_is_at_once_at_every_tick_count(self):
        rooms = (2, 'abc'),
        for tick in (0, 0x7fffffff, 0x80000000, 0x90000000, 0xfffffff0):
            self.assertEqual(self.run_rows(*rooms, closed_at=tick, passes=(tick,))[1], 1, hex(tick))
        # the screen comes after the tick count has wrapped
        self.assertEqual(self.run_rows(*rooms, closed_at=0xffffffc0, passes=(0x40,))[1], 1)
        # a join that did not happen is tried again 3 s later, also when that wait crosses the wrap
        first = 0xfffffc00
        self.assertEqual(self.run_rows(*rooms, closed_at=first, passes=(first, first + 1000))[1], 1)
        self.assertEqual(self.run_rows(*rooms, closed_at=first, passes=(first, first + 1000, (first + 3600) & 0xffffffff))[1], 2)

    def test_a_press_of_the_player_ends_the_waiting(self):
        self.assertEqual(self.run_rows((2, 'abc'), pressed=True), (9, 0, 0))

    def test_after_the_stock_prompt_a_failed_join_is_not_repeated(self):
        self.assertEqual(self.run_rows((2, 'abc'), passes=(100000, 104000), asked=True), (0, 1, 0))
        self.assertEqual(self.run_rows((2, 'abc'), passes=(100000, 104000))[1], 2)

    def test_the_new_room_only(self):
        lost, a, b = 1, 2, 3
        picked = lambda *rooms, **more: self.run_rows(*rooms, **more)[:2]
        self.assertEqual(picked((lost, 'abc'), (a, 'xyz')), (9, 0))                     # the only other room, another name
        self.assertEqual(picked((a, 'xyz')), (9, 0))                                    # a stranger before the Host's room
        self.assertEqual(picked((a, 'xyz'), (b, 'abc')), (1, 1))                        # the lost room's name
        self.assertEqual(picked((a, 'abc'), (b, 'abz'), (lost, 'abc')), (0, 1))
        self.assertEqual(picked((a, 'xyz'), (b, 'qrs')), (9, 0))                        # two strangers
        self.assertEqual(picked((a, 'abc'), (b, 'abc')), (9, 0))                        # two of that name
        self.assertEqual(picked((lost, 'abc')), (9, 0))                                 # the old room is never joined
        self.assertEqual(picked((a, 'xyz'), (b, 'abc'), old_name=''), (9, 0))

    def test_the_button_says_loading_while_the_save_is_prepared(self):
        def text(label, value):
            units = ', '.join(str(ord(c)) for c in value)
            return f' .long 1, 0, {len(value)}\n{label}: .short {units}, 0\n'
        data = DATA + 'menu: .zero 0x200\n'
        for n in (0, 1):
            data += f'button{n}: .zero 0x200\nlabel{n}: .zero 0x100\n'
        data += 'seen: .long 0\ntold: .long 0\n' + text('words_back', 'BACK') + text('words_load', ret.LOAD_TEXT)
        data += text('words_loading', ret.LOADING_TEXT)
        put = lambda where, value: f' mov dword ptr [{where}],{value}\n'
        case = clean() + put('menu', ret.screens.SUBMENU_VTABLE) + put('menu+0x1c', 'offset button0')
        for n, name in enumerate(('words_back', 'words_load')):
            case += put(f'button{n}', ret.BUTTON_VTABLE) + put(f'button{n}+0x14b', f'offset label{n}')
            case += put(f'label{n}', ret.LABEL_VTABLE) + put(f'label{n}+0xeb', f'offset {name}')
        case += put('button0+0x20', 'offset button1')
        case += put(f'{M:#x}', 1) + put(f'{ret.F + 8:#x}', 'offset menu')
        for site, label in ((ret.NEW_STRING, 'string'), (ret.flow.code()[1]['release_string'], 'release'),
                            (ret.SET_TEXT_SITE, 'told_text')):
            case += (f' mov byte ptr [{site:#x}],0xe9\n mov eax,offset {label}\n sub eax,{site + 5:#x}\n'
                     f' mov dword ptr [{site + 1:#x}],eax\n')
        case += f' mov byte ptr [{NEXT_PUMP:#x}],0xc3\n'
        call = f' call {ret.PUMP_SITE:#x}\n'
        # preparing: written once, however often the pump runs
        case += put(f'{ret.LOADING:#x}', 1) + call + call
        # the label now reads it; the preparation ends and the old words come back
        case += put('label1+0xeb', 'offset words_loading') + put(f'{ret.LOADING:#x}', 3) + call + call
        helpers = HELPERS + '''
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
 movzx eax,byte ptr [eax+4]
 shl dword ptr [seen],8
 or [seen],eax
 inc dword ptr [told]
told_done:
 ret 4
'''
        rows = imgemu.run(AFTER, [case], {}, [' mov eax,[told]', ' mov eax,[seen]'], data=data, helpers=helpers)
        words = (ord(ret.LOADING_TEXT[4]) << 8) | ord(ret.LOAD_TEXT[4])
        self.assertEqual(tuple(rows[0]['values']), (2, words))


class Takeover(unittest.TestCase):
    def test_a_press_of_the_player_ends_what_was_under_way(self):
        cases = [clean() + byte(ret.HOST, phase) + byte(ret.COLOUR_PENDING, 1) + press()
                 + f' mov byte ptr [{NEXT_PUMP:#x}],0xc3\n call {ret.PUMP_SITE:#x}\n' for phase in (1, 2, 3, 4)]
        cases.append(clean() + byte(ret.COLOUR_PENDING, 1) + press()
                     + f' mov byte ptr [{NEXT_PUMP:#x}],0xc3\n call {ret.PUMP_SITE:#x}\n')
        record = [f' movzx eax,byte ptr [{B + ret.HOST:#x}]', f' movzx eax,byte ptr [{B + ret.COLOUR_PENDING:#x}]']
        rows = imgemu.run(AFTER, cases, {}, record, data=DATA, helpers=HELPERS)
        self.assertEqual([row['values'] for row in rows], [[0, 0]] * 5)

    def test_the_prompt_is_noted_only_without_a_kept_password(self):
        def case(kept):
            return (clean() + byte(ret.GUEST, 2) + ' mov byte ptr [room+0xc],1\n' + put(f'{B + ret.GUEST_PASSWORD:#x}', kept)
                    + f' mov byte ptr [{LABELS["decide_stock"]:#x}],0xc3\n mov ecx,offset room\n xor ebx,ebx\n'
                    + f' call {ret.DECIDE_SITE:#x}\n')
        record = [f' movzx eax,byte ptr [{B + ret.PROMPTED:#x}]']
        rows = imgemu.run(AFTER, [case(0)], {}, record, data=DATA + 'room: .zero 0x40\n', helpers=HELPERS)
        self.assertEqual(rows[0]['values'], [1])

    def test_a_row_without_a_description_does_not_stop_the_game(self):
        case = (clean() + put(f'{M:#x}', 1) + byte(ret.GUEST, 2) + put('row+0x134', 0) + put('frame', 'offset row')
                + ' mov ebp,offset frame+0x20\n'
                + f' jmp {ret.JOINED_SITE:#x}\n')
        record = [f' movzx eax,byte ptr [{B + ret.GUEST:#x}]', f' mov eax,[{B + ret.AUTO_JOINS:#x}]']
        rows = imgemu.run(AFTER, [case], {'next': hotfix.jump_target(BEFORE, ret.JOINED_SITE)}, record,
                          data=DATA + 'frame: .zero 0x40\nrow: .zero 0x140\n', helpers=HELPERS)
        self.assertEqual((rows[0]['exit'], rows[0]['values']), ('next', [0, 1]))


class Room(unittest.TestCase):
    """The Host's next room keeps the name of the lost one."""

    def test_the_name_is_remembered_at_ok_and_set_again(self):
        typed = (clean() + put(f'{M:#x}', 1) + put('frame+4', 'offset name_text') + put('frame+8', 'offset kept_text')
                 + put('name_text-12', 1) + put('kept_text-12', 1) + ' mov ebp,offset frame+0x20\n mov esi,offset dialog\n'
                 + f' jmp {ret.TYPED_SITE:#x}\n')
        confirm = (clean() + put(f'{M:#x}', 1) + byte(ret.HOST, 4) + put(f'{B + ret.DIALOG:#x}', 'offset dialog')
                   + put(f'{B + ret.LAST_NAME:#x}', 'offset name_text') + put(f'{B + ret.HOST_PASSWORD:#x}', 'offset kept_text')
                   + put('dialog', 0x8053bc) + ' mov byte ptr [dialog+0xf8],1\n mov byte ptr [dialog+0xf7],0x30\n'
                   + put('dialog+0xb7', 'offset wm') + put('wm+0x173', 'offset dialog')
                   + put('dialog+0x100', 'offset name_edit') + put('dialog+0x104', 'offset password_edit')
                   + put('name_edit', 'offset name_table') + put('password_edit', 'offset password_table')
                   + put('name_table+0x78', 'offset set_name') + put('password_table+0x78', 'offset set_password')
                   + jump_to(ret.END_DIALOG, 'ok') + f' mov byte ptr [{NEXT_PUMP:#x}],0xc3\n call {ret.PUMP_SITE:#x}\n')
        data = DATA + ('frame: .zero 0x40\ndialog: .zero 0x200\nwm: .zero 0x200\nname_edit: .long 0\npassword_edit: .long 0\n'
                       'name_table: .zero 0x80\npassword_table: .zero 0x80\nnamed: .long 0\npassworded: .long 0\nokayed: .long 0\n')
        helpers = HELPERS + '''
set_name:
 mov eax,[esp+4]
 mov eax,[eax]
 mov [named],eax
 ret 4
set_password:
 mov eax,[esp+4]
 mov eax,[eax]
 mov [passworded],eax
 ret 4
ok:
 inc dword ptr [okayed]
 ret 4
'''
        record = [f' mov eax,[{B + ret.LAST_NAME:#x}]\n sub eax,offset name_text', f' mov eax,[named]',
                  ' mov eax,[passworded]', ' mov eax,[okayed]']
        rows = imgemu.run(AFTER, [typed, confirm], {'next': ret.TYPED_SITE + len(ret.TYPED_OLD)}, record, data=data,
                          helpers=helpers)
        self.assertEqual(rows[0]['values'][0], 0)
        _, named, passworded, okayed = rows[1]['values']
        self.assertTrue(named and passworded and named != passworded)
        self.assertEqual(okayed, 1)


class Answers(unittest.TestCase):
    def test_a_save_that_could_not_be_read_is_told(self):
        def case(status):
            return (clean() + put(f'{M:#x}', 0) + byte(ret.HOST, 1) + put('reply+16', status) + put('reply+20', 0 if status in (2, 4) else 5)
                    + put(f'{B + ret.ASK_TICK:#x}', 100000) + put('reply+12', 100000) + put(f'{ret.CREATE_FILE:#x}', 'offset create')
                    + put(f'{ret.READ_FILE:#x}', 'offset read') + put(f'{ret.CLOSE_HANDLE:#x}', 'offset close')
                    + jump_to(ret.NEW_STRING, 'string') + f' mov byte ptr [{NEXT_PUMP:#x}],0xc3\n call {ret.PUMP_SITE:#x}\n')
        magic = latest.MAGIC
        data = DATA + (f'reply: .long {int.from_bytes(magic[:4], "little")}, {int.from_bytes(magic[4:], "little")}, 0, 0, 0, 0\n'
                       ' .ascii "a.sav"\n .zero 280\n')
        helpers = HELPERS + f'''
create:
 mov eax,7
 ret 28
read:
 push esi
 push edi
 mov edi,[esp+16]
 mov esi,offset reply
 mov ecx,{latest.ANSWER_SIZE}
 cld
 rep movsb
 mov edi,[esp+24]
 mov dword ptr [edi],{latest.ANSWER_SIZE}
 pop edi
 pop esi
 mov eax,1
 ret 20
close:
 mov eax,1
 ret 4
string:
 ret 8
'''
        record = [f' movzx eax,byte ptr [{B + ret.HOST:#x}]', f' movzx eax,byte ptr [{B + ret.SKIPPED:#x}]']
        rows = imgemu.run(AFTER, [case(status) for status in (1, 2, 3, 4, 5, 0)], {}, record, data=data, helpers=helpers)
        self.assertEqual([row['values'] for row in rows], [[2, 0], [3, 0], [2, 1], [3, 1], [1, 0], [1, 0]])

    def test_the_boxs_own_ok_is_no_takeover(self):
        case = (clean() + byte(ret.SKIPPED, 1) + press(0) + jump_to(ret.NEW_STRING, 'string') + jump_to(0x65f900, 'box')
                + jump_to(ret.flow.code()[1]['release_string'], 'release') + ' mov esi,offset wm\n'
                + f' call {LABELS["tell_skipped"]:#x}\n call {LABELS["tell_skipped"]:#x}\n')
        helpers = HELPERS + f'''
string:
 ret 8
release:
 ret
box:
 inc dword ptr [boxes]
 mov byte ptr [{S + ret.screens.CLICK:#x}],1
 ret
'''
        record = [' mov eax,[boxes]', f' movzx eax,byte ptr [{S + ret.screens.CLICK:#x}]']
        rows = imgemu.run(AFTER, [case], {}, record, data=DATA + 'wm: .zero 0x200\nboxes: .long 0\n', helpers=helpers)
        self.assertEqual(rows[0]['values'], [1, 0])


class Sites(unittest.TestCase):
    def test_only_the_named_sites_change_and_a_second_application_is_refused(self):
        changed = {i for i, (a, b) in enumerate(zip(BEFORE, AFTER)) if a != b}
        sites = set()
        for site, size in ret.HOOK_SPANS:
            at = imgemu.file_offset(BEFORE, site)
            sites |= set(range(at, at + size))
        pe = struct.unpack_from('<I', BEFORE, 60)[0]
        headers = set(range(pe, struct.unpack_from('<I', BEFORE, pe + 24 + 60)[0]))
        self.assertEqual(changed - sites - headers, set())
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            ret.plan(AFTER)
        for site in (ret.CHOOSER_SITE, ret.CHOOSER_TAKEN, ret.DIALOG_SITE, ret.TYPED_SITE, ret.CLOSE_SITE):
            image = bytearray(BEFORE)
            image[imgemu.file_offset(BEFORE, site)] ^= 0xff
            with self.assertRaises(ValueError, msg=hex(site)):
                ret.plan(bytes(image))


class LatestSave(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix='latest-save-')
        self.addCleanup(directory.cleanup)
        self.app = Path(directory.name)
        (self.app / latest.FOLDER).mkdir(parents=True)
        self.loader = type('Loader', (), {'app': self.app, 'accepted_preparation': None})()
        looking = mock.patch.object(latest, 'LOOK_SECONDS', 0.0)       # every pass looks, unless a test says otherwise
        looking.start()
        self.addCleanup(looking.stop)
        self.worker = latest.Worker(self.loader)
        self.broken = set()
        self.worker.loadable = self.loadable

    def loadable(self, name):
        if name in self.broken:
            raise ValueError('unreadable')

    def save(self, name, changed):
        path = self.app / latest.FOLDER / name
        path.write_bytes(b'x')
        os.utime(path, (changed, changed))

    def prepare(self, name, episode=1, after=None):
        """The Host's worker prepares this request (lobby Load Campaign and in-game LOAD GAME alike), as ``Workers`` runs it."""
        def serve():
            self.loader.accepted_preparation = (type('Request', (), {'selected': name})(), None)
            return 'served'
        reads = iter((episode, episode if after is None else after))

        def read():
            value = next(reads)
            if value == 'gap':
                raise OSError('the game could not be read')
            return value
        self.assertEqual(self.worker.watch(read, serve), 'served')

    def ask(self, episode, serial):
        receipt = self.worker.service(lambda: (episode, serial, 7, False))
        raw = (self.app / latest.ANSWER).read_bytes()
        magic, got, tick, status, size = struct.unpack_from('<8sIIII', raw)
        self.assertEqual((magic, got, tick, len(raw)), (latest.MAGIC, serial, 7, latest.ANSWER_SIZE))
        return receipt, status, raw[24:24 + size].decode('ascii')

    def poll(self, episode=1, defeated=False):
        """One pass of the launcher in which the game asks nothing."""
        self.assertIsNone(self.worker.service(lambda: (episode, 0, 0, defeated)))

    def test_a_loaded_campaign_ignores_a_save_with_a_time_in_the_future(self):
        # found by the final review
        self.save('mick.sav', 90)
        self.save('betty.sav', 900)                          # another campaign: the clock was ahead, or a copy kept its time
        self.worker.follow(1)
        self.load('user/save/mick.sav')
        self.assertEqual(self.ask(1, 1)[1:], (1, 'mick.sav'))

    def test_the_loaded_save_counts_however_the_game_spells_its_name(self):
        self.save("Mick's Save.SAV", 90)
        self.save('betty.sav', 900)
        self.worker.follow(1)
        self.load("user/save/mick's save.sav")
        self.assertEqual(self.ask(1, 1)[1:], (1, "Mick's Save.SAV"))

    def test_a_new_campaign_ignores_a_save_with_a_time_in_the_future(self):
        self.save('betty.sav', 5000)
        self.worker.follow(1)
        self.prepare(latest.host.START_SOURCE)
        self.assertEqual(self.ask(1, 1)[1:], (2, ''))
        self.save('start.sav', 1001)                         # New Campaign's start save
        self.assertEqual(self.ask(1, 2)[1:], (1, 'start.sav'))

    def test_the_start_save_counts_when_the_new_session_is_followed_late(self):
        self.save('betty.sav', 5000)
        self.prepare(latest.host.START_SOURCE)               # prepared, but the worker's own pass has not run yet ...
        self.save('start.sav', 1001)                         # ... when the start save is published
        self.assertEqual(self.ask(1, 1)[1:], (1, 'start.sav'))

    def test_after_the_clock_was_set_back_the_save_seen_last_is_taken(self):
        self.worker.follow(1)
        self.save('a.sav', 1100)
        self.poll()
        self.save('b.sav', 600)
        self.poll()
        self.assertEqual(self.ask(1, 1)[1:], (1, 'b.sav'))
        self.save('a.sav', 700)                              # overwritten, still "older" than it was
        self.assertEqual(self.ask(1, 2)[1:], (1, 'a.sav'))

    def test_an_older_save_overwritten_in_this_campaign_counts(self):
        self.save('a.sav', 500)
        self.worker.follow(1)
        self.assertEqual(self.ask(1, 1)[1:], (2, ''))
        self.save('a.sav', 400)
        self.assertEqual(self.ask(1, 2)[1:], (1, 'a.sav'))

    def test_a_save_written_while_a_load_is_prepared_belongs_to_the_old_course(self):
        self.save('a.sav', 500)
        self.worker.follow(1)

        def serve():
            self.save('old course.sav', 1200)
            self.loader.accepted_preparation = (type('Request', (), {'selected': 'user/save/a.sav'})(), None)
        self.worker.watch(lambda: 1, serve)
        self.assertEqual(self.ask(1, 1)[1:], (1, 'a.sav'))

    def test_a_launcher_started_late_takes_only_what_it_saw_written(self):
        self.save('betty.sav', 5000)
        self.worker = latest.Worker(self.loader)             # the game is already in a campaign
        self.worker.loadable = self.loadable
        self.assertEqual(self.ask(3, 1)[1:], (2, ''))
        self.save('new.sav', 1100)
        self.assertEqual(self.ask(3, 2)[1:], (1, 'new.sav'))

    def test_between_questions_the_folder_is_looked_at_once_a_second_and_at_the_defeat(self):
        self.worker.follow(1)
        looks = []
        saves = self.worker.saves
        self.worker.saves = lambda: looks.append(1) or saves()
        with mock.patch.object(latest, 'LOOK_SECONDS', 3600.0):
            for _ in range(5):
                self.poll()
            self.assertEqual(len(looks), 0)
            self.save('a.sav', 1100)
            self.poll(defeated=True)                          # the defeat screen is noted at once
            self.assertEqual((len(looks), list(self.worker.defeat)), (1, ['a.sav']))
            self.poll(defeated=True)
            self.assertEqual(len(looks), 1)

    def test_only_this_campaign_newest_loadable_first(self):
        self.save('older.sav', 400)
        self.save('loaded.sav', 500)
        self.save('another campaign.sav', 900)        # newer than the loaded one, written before this session
        self.worker.follow(1)                         # Load Campaign ...
        self.prepare('user/save/loaded.sav')
        self.assertEqual(self.ask(1, 1)[1:], (1, 'loaded.sav'))
        self.save('new1.sav', 1100)
        self.save('new2.sav', 1200)
        self.save('QuickSave.sav', 1300)
        self.save('notes.txt', 1400)
        self.assertEqual(self.ask(1, 2)[1:], (1, 'new2.sav'))
        self.broken = {'new2.sav'}
        receipt, status, name = self.ask(1, 3)
        self.assertEqual((status, name), (3, 'new1.sav'))                # a newer one could not be read
        self.assertIn('new2.sav: unreadable', receipt['detail'])
        self.assertIsNone(self.worker.service(lambda: (1, 3, 7, False)))        # one answer per request
        # New Campaign: nothing of the old one counts
        self.assertEqual(self.ask(2, 4)[1:], (2, ''))

    def load(self, name):
        self.prepare(name)
        self.worker.follow(1)

    def test_after_a_load_the_abandoned_course_does_not_count(self):
        self.worker.follow(1)
        self.save('a.sav', 1100)
        self.save('b.sav', 1200)
        self.assertEqual(self.ask(1, 1)[1:], (1, 'b.sav'))
        self.load('user/save/a.sav')                                    # in-game Load of A: the episode does not move
        self.assertEqual(self.ask(1, 2)[1:], (1, 'a.sav'))
        self.save('c.sav', 1400)
        self.assertEqual(self.ask(1, 3)[1:], (1, 'c.sav'))

    def test_a_transitions_own_capture_is_no_load(self):
        self.worker.follow(1)
        self.save('b.sav', 1100)
        self.load('user/alpha02-load/FOTCoopEntry-00000001-00000002-' + '0' * 32 + '.sav')
        self.assertEqual(self.ask(1, 1)[1:], (1, 'b.sav'))

    def test_an_abandoned_loads_preparation_does_not_count_for_the_next_campaign(self):
        self.save('a.sav', 500)
        self.worker.follow(1)
        self.prepare('user/save/a.sav')                     # prepared, and the worker's own pass then fails to read the game ...
        with self.assertRaises(OSError):
            self.worker.service(self.unreadable)
        # ... the player is back in the menu and starts a New Campaign
        self.assertEqual(self.ask(2, 1)[1:], (2, ''))

    def unreadable(self):
        raise OSError('the game could not be read')

    def test_a_preparation_the_menu_moved_under_is_not_bound(self):
        self.save('a.sav', 500)
        self.worker.follow(2)
        self.prepare('user/save/a.sav', episode=1, after=2)
        self.assertEqual(self.ask(2, 1)[1:], (2, ''))
        self.prepare('user/save/a.sav', episode=2, after='gap')       # the second reading failed: still this episode's Load
        self.assertEqual(self.ask(2, 2)[1:], (1, 'a.sav'))

    def test_nothing_written_after_the_defeat_screen_counts(self):
        self.worker.follow(1)
        self.save('a.sav', 1100)
        self.save('b.sav', 1200)
        self.assertIsNone(self.worker.service(lambda: (1, 0, 0, True)))       # the defeat screen is up
        self.save('late.sav', 1500)                          # written afterwards, by this clock ...
        self.save('a.sav', 1600)                             # ... an earlier one rewritten ...
        self.save('stepped back.sav', 1150)                  # ... and one written after the clock stepped back
        self.assertIsNone(self.worker.service(lambda: (1, 0, 0, True)))
        self.assertEqual(self.ask(1, 1)[1:], (1, 'b.sav'))
        self.assertEqual(self.ask(1, 2)[1:], (1, 'a.sav'))   # the next request has no defeat screen behind it

    def test_every_save_unreadable_is_said_so(self):
        self.worker.follow(1)
        self.save('a.sav', 1100)
        self.broken = {'a.sav'}
        self.assertEqual(self.ask(1, 1)[1:], (4, ''))

    def test_the_defeat_screen_is_read_from_the_game(self):
        def memory(kind, window):
            words = {latest.ASK: struct.pack('<II', 3, 4), latest.END_SCREEN: struct.pack('<II', kind, window)}
            return type('Memory', (), {'read': lambda self, at, size: words[at], 'u32': lambda self, at: 9})()
        self.assertEqual([latest.capture(memory(kind, window)) for kind, window in ((1, 5), (2, 5), (3, 5), (1, 0))],
                         [(9, 3, 4, True), (9, 3, 4, True), (9, 3, 4, False), (9, 3, 4, False)])

    def test_nothing_asked_nothing_written(self):
        self.assertIsNone(self.worker.service(lambda: (0, 0, 0, False)))
        self.assertFalse((self.app / latest.ANSWER).exists())


if __name__ == '__main__':
    unittest.main()
