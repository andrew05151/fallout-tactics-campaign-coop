"""Release V1 ``campaign_lobby_assigner_retry``: the live lobby places with the stock update, assigner and clock replaced by stubs."""
import struct
import unittest

from tests import layer_base
from tools import campaign_lobby_assigner_retry as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = layer_base.release_v1_images('campaign_lobby_assigner_retry')
NEXT = layer.LISTED_SITE + 5
CALLS, UPDATES, SEEN, NOW = 0xd2c690, 0xd2c694, 0xd2c698, 0xd2c69c          # words of the stubs (unused in this image)
BACK = 0x486100                                                              # any code address, used as an exit


def word(value):
    return struct.pack('<I', value)


def inc(address):
    return b'\xff\x05' + word(address)


# the stock list update and the two button handlers return; the assigner counts, records EBP and bumps the header count as the real one does;
# GetTickCount (through the patched import slot) returns a chosen word
STUBS = [(layer.ORIGINAL, inc(UPDATES) + b'\xc3'),
         (layer.CONFIGURE, inc(CALLS) + inc(layer.HEADERS) + b'\x89\x2d' + word(SEEN) + b'\xc3')]
HELPERS = f'''
clock: mov eax,dword ptr ds:[{NOW:#x}]
 ret
'''


def state(coop=1, status=2, running=0, same_lobby=True, controller=0, team=0, count=None, headers=5, vtable=layer.VTABLE, quiet=10000):
    kept = f''' mov dword ptr [{layer.EPOCH:#x}],{headers}
 mov dword ptr [{layer.KEPT_LOBBY:#x}],offset lobby
 mov dword ptr [{layer.COUNT:#x}],{count}
''' if count is not None else f' mov dword ptr [{layer.EPOCH:#x}],0\n mov dword ptr [{layer.COUNT:#x}],0\n'
    return f''' mov dword ptr [{layer.TICK_COUNT:#x}],offset clock
 mov dword ptr [{NOW:#x}],100000
 mov dword ptr [{layer.LAST_RUN:#x}],{100000 - quiet}
 mov dword ptr [{layer.COOP:#x}],{coop}
 mov dword ptr [{layer.STATUS:#x}],{status}
 mov dword ptr [{layer.RUNNING:#x}],{running}
 mov dword ptr [{layer.HEADERS:#x}],{headers}
 mov dword ptr [{layer.LOBBY:#x}],offset {'lobby' if same_lobby else 'other'}
 mov dword ptr [lobby],{vtable:#x}
 mov dword ptr [lobby+0x107],offset client
 mov byte ptr [client+0x10b],{controller}
 mov word ptr [client+0x138],{team}
 mov dword ptr [{CALLS:#x}],0
 mov dword ptr [{UPDATES:#x}],0
{kept}'''


def listed(**kw):
    return state(**kw) + f' mov esi,offset lobby\n mov ecx,esi\n sub esp,0x40\n jmp {layer.LISTED_SITE:#x}'


def button(site, **kw):
    return state(**kw) + f' mov ecx,offset lobby\n mov esi,0x11111111\n sub esp,0x40\n jmp {site:#x}'


RECORD = [f' mov eax,[{CALLS:#x}]', f' mov eax,[{UPDATES:#x}]', f' mov eax,[{layer.HEADERS:#x}]', f' mov eax,[{SEEN:#x}]\n sub eax,offset lobby',
          f' mov eax,[{layer.COUNT:#x}]', f' mov eax,[{layer.LAST_RUN:#x}]']


def run(raw, cases, exits=None):
    return layer_base.imgemu.run(raw, cases, exits or {'next': NEXT}, RECORD, patches=STUBS, helpers=HELPERS,
                                 data='lobby: .zero 0x200\nother: .zero 0x200\nclient: .zero 0x300\n')


class ListedTest(unittest.TestCase):
    def test_an_unassigned_player_is_assigned_again_and_the_header_count_is_kept(self):
        rows = run(AFTER, [listed(), listed(status=14), listed(controller=1), listed(controller=1, team=1), listed(count=3)])
        for row in rows:
            self.assertEqual((row['exit'], row['stack'], row['values'][1], row['values'][2]), ('next', 0x40, 1, 5))
        self.assertEqual([r['values'][0] for r in rows], [1, 1, 1, 0, 1])          # a fully assigned player is left alone
        self.assertEqual(rows[0]['values'][3], 0)                                   # EBP = the lobby
        self.assertEqual([rows[0]['values'][4], rows[4]['values'][4]], [1, 4])
        self.assertEqual(rows[0]['values'][5], 100000)                              # the run is recorded

    def test_every_guard_the_quiet_time_and_the_limit(self):
        rows = run(AFTER, [listed(coop=0), listed(coop=2), listed(status=1), listed(running=1), listed(same_lobby=False), listed(vtable=0x1234),
                           listed(quiet=layer.QUIET_MS - 1), listed(count=layer.LIMIT), listed(count=layer.LIMIT - 1), listed(quiet=layer.QUIET_MS)])
        self.assertEqual([r['values'][0] for r in rows], [0, 0, 0, 0, 0, 0, 0, 0, 1, 1])
        self.assertEqual([r['values'][1] for r in rows], [1] * len(rows))           # the list update itself always runs
        rows = run(AFTER, [listed(count=layer.LIMIT, headers=5), listed(headers=6)])   # a new header starts a new count
        self.assertEqual([r['values'][0] for r in rows], [0, 1])


class ButtonTest(unittest.TestCase):
    def test_start_and_ready_assign_first_without_the_quiet_time_and_keep_every_register(self):
        for site, target in ((layer.START_SITE, layer.START_TARGET), (layer.READY_SITE, layer.READY_TARGET)):
            exits = {'handler': target}
            rows = run(AFTER, [button(site, quiet=1), button(site, controller=38, team=8), button(site, coop=0)], exits)
            for row in rows:
                self.assertEqual((row['exit'], row['stack']), ('handler', 0x40))
            self.assertEqual([r['values'][0] for r in rows], [1, 0, 0])


class HeaderTest(unittest.TestCase):
    def test_the_header_run_records_its_time_and_still_assigns(self):
        # the site is a call followed by ``popa ; popf ; ret``: leave a matching frame so it comes back to BACK
        case = state(quiet=50000) + f' mov ebp,offset lobby\n push {BACK:#x}\n pushfd\n pushad\n jmp {layer.HEADER_SITE:#x}'
        rows = run(AFTER, [case], {'back': BACK})
        self.assertEqual((rows[0]['exit'], rows[0]['values'][0], rows[0]['values'][5]), ('back', 1, 100000))


class ImageTest(unittest.TestCase):
    def test_only_the_four_branches_change_and_nothing_is_retried_before(self):
        allowed = set()
        for site, length in layer.HOOK_SPANS:
            at = offset(BEFORE, site, length)
            allowed.update(range(at, at + length))
        self.assertEqual([i for i in range(0x1000, len(BEFORE)) if BEFORE[i] != AFTER[i] and i not in allowed], [])
        self.assertEqual([r['values'][0] for r in run(BEFORE, [listed()])], [0])


if __name__ == '__main__':
    unittest.main()
