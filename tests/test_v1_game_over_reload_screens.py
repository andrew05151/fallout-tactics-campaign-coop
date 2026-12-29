"""Release V1: after CLOSE on a co-op game over, the Host's Load Campaign chooser and the Guest's Join Campaign screen open by themselves."""
import struct
import unittest

from tests import layer_base
from tools import campaign_game_over_reload_screens as screens
from tools import campaign_hotfix_layer as hotfix

BEFORE, AFTER = layer_base.release_v1_images('campaign_game_over_reload_screens')
imgemu = layer_base.imgemu

M, D, S = screens.M, screens.D, screens.S
RECORD, KIND = screens.quiet.RECORD, screens.go.GAMEOVER + 4
CLOSE, PUMP, PRESS = screens.CLOSE_SITE, screens.PUMP_SITE, screens.PRESS_SITE
CLOSE_NEXT, PRESS_NEXT = 0x637a47, screens.PRESS_NEXT
NEXT_PUMP = hotfix.jump_target(BEFORE, PUMP)


def jump(site, target):
    """Case code: overwrite ``site`` in the mapped copy with a jump to the stub."""
    return (f' mov byte ptr [{site:#x}],0xe9\n mov eax,offset {target}\n sub eax,{site + 5:#x}\n'
            f' mov dword ptr [{site + 1:#x}],eax\n')


def stubs():
    """The stock and product calls the page makes: the tick, IsBadReadPtr, open_menu and the two submenu handlers."""
    return (f' mov dword ptr [{screens.TICK:#x}],offset tick_stub\n mov dword ptr [0x7fc13c],offset readable_stub\n'
            + jump(screens.OPEN_MENU, 'open_stub') + jump(screens.LOAD, 'load_stub') + jump(screens.JOIN, 'join_stub')
            + f' mov byte ptr [{CLOSE_NEXT:#x}],0xc3\n mov byte ptr [{PRESS_NEXT:#x}],0xc3\n mov byte ptr [{NEXT_PUMP:#x}],0xc3\n')


HELPERS = f'''
tick_stub:
 mov eax,[now]
 mov ecx,0x11111111
 mov edx,0x22222222
 ret
readable_stub:
 xor eax,eax
 ret 8
open_stub:
 inc dword ptr [opens]
 mov eax,[esp+4]
 mov [open_arg],eax
 mov dword ptr [{M:#x}],1
 inc dword ptr [{M + 8:#x}]
 mov dword ptr [{D + 4:#x}],0
 mov dword ptr [{D + 8:#x}],offset submenu
 mov eax,[submenu_state]
 mov [{D:#x}],eax
 mov ecx,0x33333333
 ret 4
load_stub:
 inc dword ptr [loads]
 jmp pressed_stub
join_stub:
 inc dword ptr [joins]
pressed_stub:
 mov [press_this],ecx
 mov eax,[esp+4]
 mov [press_arg],eax
 movzx eax,byte ptr [{S:#x}]
 mov [press_stage],eax
 mov ecx,0x44444444
 ret 4
'''

DATA = '''
now: .long 100000
opens: .long 0
loads: .long 0
joins: .long 0
open_arg: .long 99
press_this: .long 0
press_arg: .long 99
press_stage: .long 99
submenu_state: .long 5
kept_ecx: .long 0
client: .zero 0x300
menu: .zero 0x200
submenu: .zero 0x200
'''


def fresh(host=1, kind=1, record=1, coop=1):
    """A co-op game over window just closed: the state the 0x637a40 chain finds."""
    zero = ''.join(f' mov dword ptr [{S + at:#x}],0\n' for at in range(0, screens.STATE_BYTES, 4))
    counters = ''.join(f' mov dword ptr [{name}],0\n' for name in ('opens', 'loads', 'joins', 'press_this', 'kept_ecx'))
    return (zero + counters + stubs()
            + ' mov dword ptr [now],100000\n mov dword ptr [submenu_state],5\n mov dword ptr [open_arg],99\n'
            + ' mov dword ptr [press_arg],99\n mov dword ptr [press_stage],99\n'
            + ' mov dword ptr [menu],0x82e060\n mov dword ptr [submenu],0x807868\n'
            + f' mov dword ptr [client+0x248],{"offset menu" if host else "0"}\n mov byte ptr [client+0x1f3],1\n'
            + f' mov dword ptr [{screens.GAME:#x}],0\n mov dword ptr [{M:#x}],{coop}\n mov dword ptr [{M + 4:#x}],7\n'
            + f' mov dword ptr [{M + 8:#x}],3\n mov dword ptr [{M + 12:#x}],2\n mov dword ptr [{M + 16:#x}],1\n'
            + f' mov dword ptr [{M + 24:#x}],0\n mov dword ptr [{D:#x}],0\n mov dword ptr [{D + 4:#x}],2\n'
            + f' mov dword ptr [{RECORD:#x}],{record}\n mov dword ptr [{KIND:#x}],{kind}\n')


def close():
    return f' mov esi,offset client\n mov eax,offset submenu\n call {CLOSE:#x}\n'


def main_menu():
    """The Main Menu that follows CLOSE is built (campaign_coop_menu's append_entry)."""
    return f' mov dword ptr [{M:#x}],0\n inc dword ptr [{M + 4:#x}]\n mov dword ptr [{M + 24:#x}],offset menu\n'


def pump(times=1):
    return f' mov ecx,0x55aa55aa\n call {PUMP:#x}\n mov [kept_ecx],ecx\n' * times


def click():
    return f' mov eax,1\n call {PRESS:#x}\n'


def later(ms):
    return f' add dword ptr [now],{ms}\n'


RECORDS = [f' mov eax,[{name}]' for name in ('opens', 'loads', 'joins')] + [
    f' movzx eax,byte ptr [{S + screens.STAGE:#x}]', f' movzx eax,byte ptr [{S + screens.OPENED:#x}]',
    f' mov eax,[{S + screens.ARMS:#x}]']


def run(*cases, record=RECORDS):
    return [row['values'] for row in imgemu.run(AFTER, list(cases), record=record, data=DATA, helpers=HELPERS)]


class Screens(unittest.TestCase):
    def test_the_host_gets_the_chooser_and_the_guest_the_join_screen_once(self):
        flow = close() + main_menu() + pump(4)
        record = RECORDS + [' mov eax,[press_this]\n sub eax,offset submenu', ' mov eax,[press_arg]', ' mov eax,[press_stage]',
                            ' mov eax,[open_arg]', ' mov eax,[kept_ecx]']
        rows = run(fresh(host=1, kind=1) + flow, fresh(host=0, kind=2) + flow, fresh(host=1, kind=2) + flow,
                   fresh(host=0, kind=1) + flow, record=record)
        host, guest = [1, 1, 0, 0, 1, 1, 0, 0, 0, 0, 0x55aa55aa], [1, 0, 1, 0, 1, 1, 0, 0, 0, 0, 0x55aa55aa]
        self.assertEqual(rows, [host, guest, host, guest])

    def test_victory_partner_left_and_other_games_arm_nothing(self):
        flow = close() + main_menu() + pump(3)
        rows = run(fresh(kind=3) + flow, fresh(kind=0) + flow, fresh(record=0) + flow, fresh(coop=0) + flow)
        self.assertEqual(rows, [[0, 0, 0, 0, 0, 0]] * 4)

    def test_it_waits_for_the_main_menu_of_this_close(self):
        record = RECORDS
        built = close() + main_menu()
        rows = run(
            fresh() + close() + pump(3),                                                        # CLOSE: still in the game's loop
            fresh() + built + f' mov dword ptr [{screens.GAME:#x}],1\n' + pump(3),              # a game is up
            fresh() + built + f' mov dword ptr [{M:#x}],1\n' + pump(3),                         # co-op mode still set
            fresh() + built + f' dec dword ptr [{M + 4:#x}]\n' + pump(3),                       # the old Main Menu only
            fresh() + built + ' mov dword ptr [menu],0x807868\n' + pump(3),                     # not a Main Menu
            fresh() + close() + pump(2) + later(9000) + main_menu() + pump(2),                  # late, but in time
            record=record)
        waiting, done = [0, 0, 0, 1, 0, 1], [1, 1, 0, 0, 1, 1]
        self.assertEqual(rows, [waiting] * 5 + [done])

    def test_the_submenu_is_pressed_only_once_it_is_ready(self):
        ready = f' mov dword ptr [{D:#x}],5\n'
        rows = run(
            fresh() + ' mov dword ptr [submenu_state],0\n' + close() + main_menu() + pump(3),
            fresh() + ' mov dword ptr [submenu_state],0\n' + close() + main_menu() + pump(3) + ready + pump(2),
            fresh() + close() + main_menu() + pump() + ' mov dword ptr [submenu],0x82e060\n' + pump(3))
        self.assertEqual(rows, [[1, 0, 0, 2, 0, 1], [1, 1, 0, 0, 1, 1], [1, 0, 0, 2, 0, 1]])

    def test_a_press_a_timeout_and_leaving_cancel(self):
        flow = close() + main_menu()
        rows = run(
            fresh() + close() + click() + main_menu() + pump(3),                                # any button press before the menu
            fresh() + flow + pump() + click() + pump(3),                                        # ... or before the screen
            fresh() + flow + f' inc dword ptr [{M + 12:#x}]\n' + pump(3),                       # a main menu button (keyboard)
            fresh() + flow + f' inc dword ptr [{M + 16:#x}]\n' + pump(3),
            fresh() + close() + later(15001) + main_menu() + pump(3),                           # 15 s without the Main Menu
            fresh() + close() + later(15000) + main_menu() + pump(3),
            fresh() + flow + pump() + f' mov dword ptr [{M:#x}],0\n' + pump(3),                 # the submenu was left
            fresh() + flow + pump() + f' mov dword ptr [{D + 4:#x}],3\n' + pump(3),             # a button of it already pressed
            fresh() + flow + pump() + f' inc dword ptr [{M + 8:#x}]\n' + pump(3))               # left and reopened
        none, opened = [0, 0, 0, 0, 0, 1], [1, 0, 0, 0, 0, 1]
        self.assertEqual(rows, [none, opened, none, none, none, [1, 1, 0, 0, 1, 1], opened, opened, opened])

    def test_three_game_overs_in_one_process(self):
        again = (f' mov dword ptr [{RECORD:#x}],1\n mov dword ptr [{M:#x}],1\n' + close() + main_menu() + pump(3))
        rows = run(fresh(host=1) + close() + main_menu() + pump(3) + again + click() + again,
                   fresh(host=0) + close() + main_menu() + pump(3) + click() + again + again)
        self.assertEqual(rows, [[3, 3, 0, 0, 3, 3], [3, 0, 3, 0, 3, 3]])

    def test_an_idle_pump_keeps_registers_and_flags_and_calls_nothing(self):
        values = {'eax': 1, 'ecx': 2, 'edx': 3, 'ebx': 4, 'ebp': 5, 'esi': 6, 'edi': 7}
        load = ''.join(f' mov {register},{value}\n' for register, value in values.items())
        keep = ''.join(f' mov [kept+{4 * n}],{register}\n' for n, register in enumerate(values))
        flags = f' pushfd\n pop eax\n and eax,{0x8d5:#x}\n mov [kept+28],eax\n'       # CF, PF, AF, ZF, SF, OF
        record = [f' mov eax,[kept+{4 * n}]' for n in range(8)] + [' mov eax,[opens]']
        cases = [fresh() + main_menu() + load + f' push {bits:#x}\n popfd\n call {PUMP:#x}\n' + keep + flags for bits in (0x8d5, 0, 1, 0x40)]
        rows = imgemu.run(AFTER, cases, record=record, data=DATA + 'kept: .zero 32\n', helpers=HELPERS)
        for bits, row in zip((0x8d5, 0, 1, 0x40), rows):
            self.assertEqual(row['values'], [*values.values(), bits, 0], hex(bits))


class Sites(unittest.TestCase):
    def test_the_close_chain_behaves_as_before_and_keeps_the_callers_registers(self):
        """The displaced chain (record cleared, lobby_close_leaves) with the arm in front: same registers and memory as the old image."""
        set_up = fresh()
        for line in stubs().splitlines(True):
            set_up = set_up.replace(line, '')                                     # the CLOSE chain calls none of them
        case = (set_up + f' mov dword ptr [{screens.TICK:#x}],offset tick_stub\n'
                + ' mov eax,offset submenu\n mov ebx,2\n mov ecx,3\n mov edx,4\n mov ebp,5\n mov edi,-1\n mov esi,offset client\n'
                + f' jmp {CLOSE:#x}\n')
        record = [' mov eax,[regs]\n sub eax,offset submenu', ' mov eax,[regs+4]', ' mov eax,[regs+8]', ' mov eax,[regs+12]',   # EAX ECX EDX EBX
                  ' mov eax,[regs+20]', ' mov eax,[regs+24]\n sub eax,offset client', ' mov eax,[regs+28]',                      # EBP ESI EDI
                  ' movzx eax,byte ptr [client+0x1f3]', f' mov eax,[{RECORD:#x}]', ' movzx eax,byte ptr [0x8bddbd]']
        results = []
        for image in (BEFORE, AFTER):
            rows = imgemu.run(image, [case], {'next': CLOSE_NEXT}, record, data=DATA, helpers=HELPERS)
            results.append((rows[0]['exit'], rows[0]['stack'], rows[0]['values']))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[1], ('next', 0, [0, 3, 4, 2, 5, 0, 0xffffffff, 0, 0, 0]))

    def test_the_button_press_stores_as_before_and_keeps_registers_and_flags(self):
        case = (f' mov byte ptr [0x8bdf91],0\n mov byte ptr [{S + screens.CLICK:#x}],0\n mov eax,1\n mov ecx,2\n mov edx,3\n mov ebx,4\n'
                f' mov ebp,5\n mov esi,6\n mov edi,7\n stc\n jmp {PRESS:#x}\n')
        record = [f' mov eax,[regs+{4 * n}]' for n in (0, 1, 2, 3, 5, 6, 7)] + [
            ' mov eax,[kept_flags]\n and eax,1', ' movzx eax,byte ptr [0x8bdf91]', f' movzx eax,byte ptr [{S + screens.CLICK:#x}]']
        rows = imgemu.run(AFTER, [case], {'next': PRESS_NEXT}, record)
        self.assertEqual((rows[0]['exit'], rows[0]['values']), ('next', [1, 2, 3, 4, 5, 6, 7, 1, 1, 1]))

    def test_only_the_three_sites_change_in_the_old_image(self):
        changed = {i for i, (a, b) in enumerate(zip(BEFORE, AFTER)) if a != b}
        sites = set()
        for site, size in screens.HOOK_SPANS:
            at = imgemu.file_offset(BEFORE, site)
            sites |= set(range(at, at + size))
        pe = struct.unpack_from('<I', BEFORE, 60)[0]
        headers = set(range(pe, struct.unpack_from('<I', BEFORE, pe + 24 + 60)[0]))       # the appended page's header fields
        self.assertEqual(screens.HOOK_SPANS, ((0x637a40, 7), (0x705370, 8), (0x726991, 7)))
        self.assertEqual(changed - sites - headers, set())
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)

    def test_a_second_application_and_a_changed_site_are_refused(self):
        with self.assertRaises(ValueError):
            screens.plan(AFTER)
        for site in (screens.PRESS_SITE, screens.PUMP_SITE, screens.CLOSE_SITE, screens.LOAD):
            image = bytearray(BEFORE)
            image[imgemu.file_offset(BEFORE, site)] ^= 0xff
            with self.assertRaises(ValueError, msg=hex(site)):
                screens.plan(bytes(image))


if __name__ == '__main__':
    unittest.main()
