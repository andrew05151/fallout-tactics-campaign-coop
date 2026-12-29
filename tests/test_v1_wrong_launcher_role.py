"""Release V1: a game started with the other launcher button (``tools/campaign_wrong_launcher_role.py`` and the launcher's ``FOT_COOP_ROLE``).

The gated bytes run under qemu from the composed submenu table, with the environment query, the message box and the two string calls as stubs.
The launcher part is offline: no game, Wine or Windows API."""
import io
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_coop_flow as flow
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_wrong_launcher_role as layer
from tools.campaign_session_lifecycle import offset

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging/alpha02'))
import alpha02_launch as launch                  # noqa: E402

SEEN = 0x948f00                                  # unused tail of the co-op menu's state page: shown, parent, text, released
SUBMENU = 'submenu: .long 0x807868\nother: .long 0x807000\n'
GETENV = '''
getenv:                                      # GetEnvironmentVariableA(name, buffer, size)
 mov esi,[esp+4]
 mov edi,offset wanted
 mov ecx,14
 repe cmpsb
 jne unset
 mov esi,[value]
 test esi,esi
 jz unset
 xor eax,eax
length:
 cmp byte ptr [esi+eax],0
 je measured
 inc eax
 jmp length
measured:
 cmp eax,[esp+12]
 jae too_long
 mov edi,[esp+8]
 lea ecx,[eax+1]
 rep movsb
 ret 12
too_long:
 inc eax
 mov edi,[esp+8]
 mov dword ptr [edi],0x74736f68              # the buffer's content is undefined then: a role name must not count
 ret 12
unset:
 xor eax,eax
 ret 12
'''
ROWS = {'new': layer.NEW_ROW, 'load': layer.LOAD_ROW, 'join': layer.JOIN_ROW}


def stub(address, body):
    """Replacement bytes for one native function."""
    machine, _ = emitter.assemble('.intel_syntax noprefix\n.section .text,"ax"\n.global entry\nentry:\n' + body, address, 'entry')
    return address, machine


STUBS = [stub(layer.STRING_NEW, f' mov eax,[esp+4]\n mov [ecx],eax\n ret 8\n'),
         stub(layer.MESSAGE_BOX, f' inc dword ptr [{SEEN:#x}]\n mov eax,[esp+4]\n mov [{SEEN + 4:#x}],eax\n mov eax,[esp+8]\n'
                                 f' mov eax,[eax]\n mov [{SEEN + 8:#x}],eax\n ret\n'),
         stub(flow.code()[1]['release_string'], f' inc dword ptr [{SEEN + 12:#x}]\n ret\n')]


class Gate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before, cls.after = release_v1_images('campaign_wrong_launcher_role')
        cls.rows = layer.table(cls.after)[1]
        cls.handlers = {name: layer.table(cls.before)[1][row][1] for name, row in ROWS.items()}
        cls.labels = layer.build(cls.before, hotfix.next_page_address(cls.before))[1]

    def press(self, cases):
        """``cases``: (role value or None, button, window).  Calls the table's callback as the button's delegate does."""
        values = sorted({value for value, _, _ in cases if value is not None})
        data = SUBMENU + 'value: .long 0\nwanted: .asciz "%s"\n' % layer.VARIABLE
        data += ''.join(f'v{i}: .asciz "{value}"\n' for i, value in enumerate(values)) + '.balign 4\n'
        asm = []
        for value, button, window in cases:
            pointer = '0' if value is None else f'offset v{values.index(value)}'
            asm.append(f''' mov dword ptr [{layer.ENVIRONMENT:#x}],offset getenv
 mov dword ptr [value],{pointer}
 mov dword ptr [{SEEN:#x}],0
 mov dword ptr [{SEEN + 4:#x}],0
 mov dword ptr [{SEEN + 8:#x}],0
 mov dword ptr [{SEEN + 12:#x}],0
 mov ecx,offset {window}
 mov ebx,0x11111111
 mov esi,0x22222222
 mov edi,0x33333333
 push 0x77
 call dword ptr [{layer.BUTTONS + 8 * ROWS[button] + 4:#x}]''')
        record = [f' mov eax,[{SEEN + 4 * i:#x}]' for i in range(4)]
        record += [' mov eax,offset submenu', ' mov eax,[regs+4]', ' mov eax,[regs+12]', ' mov eax,[regs+24]', ' mov eax,[regs+28]']
        return imgemu.run(self.after, asm, self.handlers, record, patches=STUBS, helpers=GETENV, data=data)

    def outcome(self, row, button):
        """'runs' (the button's own handler, entered with the callback's frame) or the message shown instead."""
        shown, parent, text, released, submenu, ecx, ebx, esi, edi = row['values']
        if row['exit'] == button:
            self.assertEqual((shown, row['stack']), (0, 8))              # return address and the callback's argument
            self.assertEqual((ebx, esi, edi), (0x11111111, 0x22222222, 0x33333333))
            return 'runs'
        self.assertEqual((row['exit'], row['stack'], shown, released, parent), ('returned', 0, 1, 1, submenu))
        return {self.labels['text_host']: layer.HOST, self.labels['text_guest']: layer.GUEST}[text]

    def test_only_the_other_roles_buttons_are_refused_and_only_for_the_exact_value(self):
        refused = {('guest', 'new'): 'guest', ('guest', 'load'): 'guest', ('host', 'join'): 'host'}
        values = (None, '', 'host', 'guest', 'Host', 'GUEST', 'hos', 'hostx', 'guestx', 'host host', 'guest-and-more-than-fits')
        cases = [(value, button, 'submenu') for value in values for button in ROWS]
        for (value, button, _), row in zip(cases, self.press(cases)):
            self.assertEqual(self.outcome(row, button), refused.get((value, button), 'runs'), (value, button))

    def test_a_call_that_is_not_the_submenus_passes(self):
        cases = [(value, button, 'other') for value in ('host', 'guest') for button in ROWS]
        for (value, button, _), row in zip(cases, self.press(cases)):
            self.assertEqual(row['exit'], button, (value, button))

    def test_only_three_table_slots_change_so_direct_calls_and_back_are_untouched(self):
        # The automatic rejoin after an in-game Load calls join_game directly (campaign_entry_reconnect), as New and Load
        # continue at their handlers' addresses: none of them reads the submenu's table.
        self.assertEqual(len(self.after) - len(self.before), hotfix.PAGE)
        allowed = set()
        for site, size in layer.HOOK_SPANS:
            at = offset(self.before, site, size)
            allowed.update(range(at, at + size))
        changed = {i for i in range(0x1000, len(self.before)) if self.before[i] != self.after[i]}
        self.assertTrue(changed and changed <= allowed)
        before = layer.table(self.before)[1]
        self.assertEqual(self.rows[3], before[3])                                    # BACK
        self.assertEqual([row[0] for row in self.rows], [row[0] for row in before])  # the same labels
        for image in (self.after, self._moved_table()):
            with self.assertRaises(ValueError):
                layer.plan(image)

    def _moved_table(self):
        from tools import campaign_new_campaign_screen as screen
        raw = bytearray(self.before)
        at = offset(raw, screen.TABLE_PATCH, 4)
        raw[at:at + 4] = (layer.BUTTONS + 8).to_bytes(4, 'little')
        return bytes(raw)


class Launcher(unittest.TestCase):
    """The role reaches the started game and nothing else."""

    def start(self, system, role, inherited):
        environ = {'PATH': '/bin'}
        if inherited is not None:
            environ[launch.ROLE_VARIABLE] = inherited
        original = dict(environ)
        seen = {}
        child = SimpleNamespace(pid=5, stdout=io.BytesIO())
        records = mock.Mock()
        records.coop_role = role

        def wine(*_):
            seen['game'] = dict(environ)
            return child, mock.Mock()

        def windows(*_, **kwargs):
            seen['game'] = kwargs['env']
            return child

        with mock.patch.object(launch, 'os', SimpleNamespace(name=system, environ=environ)), \
                mock.patch.object(launch.r, 'launch_game', side_effect=wine), \
                mock.patch.object(launch.r, 'WindowsProcess', return_value=mock.Mock()), \
                mock.patch.object(launch.subprocess, 'Popen', side_effect=windows):
            launch.launch_owned(Path('/app'), None, None, mock.Mock(), records)
        self.assertEqual(environ, original)                     # the launcher's own environment is as before
        self.assertEqual(seen['game']['PATH'], '/bin')
        return seen['game'].get(launch.ROLE_VARIABLE)

    def test_each_co_op_start_names_its_role_and_solo_play_names_none(self):
        for system in ('nt', 'posix'):
            for inherited in (None, 'host', 'guest'):
                for role, expected in (('host', 'host'), ('guest', 'guest'), (None, None), ('solo', None)):
                    self.assertEqual(self.start(system, role, inherited), expected, (system, role, inherited))

    def test_the_variable_is_the_one_the_game_reads(self):
        self.assertEqual(launch.ROLE_VARIABLE, layer.VARIABLE)
        self.assertEqual((layer.HOST, layer.GUEST), ('host', 'guest'))                 # the launcher's --role values

    def test_the_messages_name_the_launchers_own_buttons(self):
        source = (ROOT / 'packaging/windows/src/Launcher.cs').read_text()
        for role, other in ((layer.GUEST, 'Host'), (layer.HOST, 'Guest')):
            self.assertIn(f'"Launch Co-op as {other}"', source)
            self.assertIn(f'"Launch Co-op as {other}"', layer.TEXT[role])


if __name__ == '__main__':
    unittest.main()
