"""``campaign_story_speech_native_close``: ``setMode``'s re-pointed jump, run as shipped bytes under qemu-i386 on the composed product
image through this layer, from the key handler's / screen toggle's return addresses into the accepted speech Done hooks.  Replaced:
``IsBadReadPtr`` (every synthetic span is readable).  Native evidence: ``poc/alpha4/ALPHA4_WINDOWS_VERIFICATION_REPORT.md``.
"""
import unittest

from tests.layer_base import accepted_layers
from tests.layer_base import before, hotfix, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_hotfix_layer as helper
from tools import campaign_story_speech_native_close as L
from tools.campaign_session_lifecycle import offset

ESCAPE, RETURN = L.KEY_RETURNS
IMPORT_BAD_READ = 0x7fc13c
DATA = '''
game: .zero 0x200
world: .zero 0x800
client: .zero 0x300
server: .zero 0x100
head: .zero 0x40
hostnode: .zero 0x40
guestnode: .zero 0x40
window: .zero 0x200
'''
HELPERS = '''
readable_stub:
 xor eax,eax
 ret 8
'''


def case(*, caller=ESCAPE, arg=0, context=3, role='host', coop=1, mode=12, shown='window', state=2, hold=1, error=0, phase=19,
         partner=(1, 1), listed=True, broken=False, partner_id=2, bunker=None, briefing=None):
    """One key press (``setMode(arg)`` called from ``caller``) in a held mission speech of the given role."""
    record = L.RECORDS.get(context, L.RECORDS[3])
    words = [(L.COOP, coop), (L.CONTEXT_WORD, context), (L.WORLD, 'offset world'), (L.GAME, 'offset game'),
             ('game+0x156', mode), ('game+0x136', f'offset {shown}'),
             (record, state), (record + 4, 'offset world'), (record + 8, 'offset game'), (record + 0x24, 'offset window'),
             (record + 0x58, hold), (record + 0x64, 0), (record + 0xa0, 'offset client'), (record + 0xa8, partner_id),
             (record + 0xac, 1 if role == 'host' else 0), (record + 0xb0, phase), (record + 0xb4, 0), (record + 0xb8, 0), (record + 0xbc, error),
             ('client', L.CLIENT_VTABLE), ('client+0x248', 'offset server' if role == 'host' else 0), ('server', L.SERVER_VTABLE), ('server+0xdb', 'offset head'),
             ('head', 'offset hostnode'), ('head+4', 'offset guestnode' if listed else 'offset hostnode'),
             ('hostnode', 'offset guestnode' if listed else 'offset head'), ('hostnode+4', 'offset head'), ('hostnode+0x35', 1),
             ('guestnode', 'offset head'), ('guestnode+4', 'offset world' if broken else 'offset hostnode'), ('guestnode+0x35', 2),
             (IMPORT_BAD_READ, 'offset readable_stub')]
    b = bunker or {}
    words += [(L.BUNKER + 4, 'offset world' if bunker is not None else 0), (L.BUNKER + 8, 'offset game' if bunker is not None else 0),
              (L.BUNKER + 0x58, b.get('hold', 1)), (L.BUNKER + 0x24, f"offset {b.get('window', 'window')}"), (L.BUNKER + 100, 0),
              (L.BUNKER + 188, b.get('error', 0)), (L.BUNKER + 600, b.get('merchant', 0)), (L.TRADE_ERROR, b.get('trade_error', 0))]
    t = briefing or {}
    words += [(L.BRIEFING, t.get('state', 3) if briefing is not None else 0), (L.BRIEFING_DONE, t.get('done', 0)), (L.BRIEFING_GAME, 'offset game')]
    text = ''.join(f' mov dword ptr [{a if isinstance(a, str) else hex(a)}],{v}\n' for a, v in words)
    text += (' mov byte ptr [world+0x7c9],1\n mov byte ptr [hostnode+8],1\n mov byte ptr [hostnode+0xf],1\n'
             f' mov byte ptr [guestnode+8],{partner[0]}\n mov byte ptr [guestnode+0xf],{partner[1]}\n')
    return (text + f' mov eax,0x11111111\n mov edx,0x22222222\n mov ebx,0x33333333\n mov ebp,0x44444444\n mov esi,0x55555555\n mov edi,0x66666666\n'
            f' mov dword ptr [esp+0x10],0xfeedf00d\n push {arg}\n push {caller:#x}\n mov ecx,offset game\n jmp {L.SITE:#x}\n')


def record_words(context=3):
    r = L.RECORDS[context]
    return (f' mov eax,[{r + 0x64:#x}]', f' mov eax,[{r + 0xb4:#x}]')


REGISTERS = (' mov eax,[regs]', ' mov eax,[regs+4]', ' mov eax,[regs+8]', ' mov eax,[regs+12]', ' mov eax,[regs+20]', ' mov eax,[regs+24]',
             ' mov eax,[regs+28]', ' mov eax,[regs+16]\n mov eax,[eax]', ' mov eax,[regs+16]\n mov eax,[eax+4]',
             ' mov eax,offset game', ' mov eax,offset window')
UNTOUCHED = [0x11111111, None, 0x22222222, 0x33333333, 0x44444444, 0x55555555, 0x66666666]


class Guard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through('campaign_story_speech_native_close')
        cls.stock = before('campaign_story_speech_native_close')
        cls.previous = helper.jump_target(cls.stock, L.SITE)

    def route(self, cases, record=REGISTERS):
        """Stop at the guard's two jump targets and at the callers it returns to when it swallows."""
        exits = {'done': L.SPEECH_DONE, 'previous': self.previous, 'escape': ESCAPE, 'return': RETURN, 'off': L.TOGGLE_OFF, 'switch': L.SWITCH}
        return imgemu.run(self.image, cases, exits, record, data=DATA, helpers=HELPERS)

    def finish(self, cases, context=3):
        """Let the speech Done router run; stop where control returns to the key handler or toggle."""
        exits = {'previous': self.previous, 'escape': ESCAPE, 'return': RETURN, 'off': L.TOGGLE_OFF, 'switch': L.SWITCH,
                 'tab': L.SCORES, 'quit': L.QUIT, 'help': L.HELP, 'after help popup': L.HELP_AFTER_POPUP}
        return imgemu.run(self.image, cases, exits, record_words(context), data=DATA, helpers=HELPERS)

    def test_the_layer_changes_one_jump_and_appends_one_page(self):
        old, new = self.stock, self.image
        self.assertEqual(len(new), len(old) + 4096)
        at = offset(old, L.SITE, 5)
        differing = [i for i in range(0x1000, len(old)) if new[i] != old[i]]
        self.assertTrue(set(differing) <= set(range(at + 1, at + 5)), 'only the jump displacement and the tail size fields differ')
        self.assertIs(accepted_layers()[-24], L)
        self.assertEqual(L.HOOK_SPANS, ((L.SITE, 5),))

    def test_escape_return_and_toggle_off_enter_the_speech_done_with_the_window(self):
        for context in (0, 2, 3):
            for role in ('host', 'guest'):
                for caller in (ESCAPE, RETURN, L.TOGGLE_OFF):
                    with self.subTest(context=context, role=role, caller=hex(caller)):
                        row, = self.route([case(context=context, role=role, caller=caller)])
                        self.assertEqual(row['exit'], 'done')
                        eax, ecx, edx, ebx, ebp, esi, edi, top, argument, game, window = row['values']
                        self.assertEqual(ecx, window, 'ECX = the speech window')
                        self.assertEqual([eax, edx, ebx, ebp, esi, edi], [v for v in UNTOUCHED if v is not None])
                        self.assertEqual((top, argument), (caller, 0), 'the stack shape of setMode(0) reaches the Done')

    def test_the_accepted_done_hook_requests_on_the_host_and_only_counts_on_the_guest(self):
        for context in (0, 2, 3):
            with self.subTest(context=context):
                host, early, guest = self.finish([case(context=context), case(context=context, phase=20), case(context=context, role='guest')], context)
                self.assertEqual([r['exit'] for r in (host, early, guest)], ['escape'] * 3)
                self.assertEqual([r['stack'] for r in (host, early, guest)], [0] * 3, 'the argument is consumed')
                self.assertEqual(host['values'], [0, 1], 'Host at the open phase: the close request is recorded')
                self.assertEqual(early['values'], [1, 0], 'Host in another phase: counted, nothing requested')
                self.assertEqual(guest['values'], [1, 0], 'Guest: counted, nothing requested')

    def test_a_screen_switch_is_swallowed_while_the_speech_holds(self):
        for role in ('host', 'guest'):
            with self.subTest(role=role):
                row, = self.finish([case(caller=L.SWITCH, arg=7, role=role)])
                self.assertEqual((row['exit'], row['stack'], row['values']), ('switch', 0, [1, 0]))

    def test_the_direct_commands_are_refused_in_a_held_mission_speech(self):
        for context in (0, 2, 3):
            for role in ('host', 'guest'):
                with self.subTest(context=context, role=role):
                    tab, quit_, help_ = self.finish([case(caller=L.SCORES, arg=14, context=context, role=role),
                                                     case(caller=L.QUIT, arg=15, context=context, role=role),
                                                     case(caller=L.HELP, arg=0, context=context, role=role)], context)
                    self.assertEqual([r['exit'] for r in (tab, quit_, help_)], ['tab', 'quit', 'after help popup'])
                    self.assertEqual([r['stack'] for r in (tab, quit_, help_)], [0, 0, 0])
                    self.assertEqual([r['values'] for r in (tab, quit_, help_)], [[1, 0]] * 3, 'counted, nothing requested')

    def test_a_refused_help_resumes_after_its_popup_with_the_text_it_took(self):
        row, = imgemu.run(self.image, [case(caller=L.HELP)], {'after help popup': L.HELP_AFTER_POPUP, 'previous': self.previous},
                          REGISTERS, data=DATA, helpers=HELPERS)
        self.assertEqual((row['exit'], row['stack']), ('after help popup', 0))
        eax, ecx, edx, ebx, ebp, esi, edi = row['values'][:7]
        self.assertEqual((eax, ebx, ebp, esi, edi), (0x11111111, 0x33333333, 0x44444444, 0x55555555, 0x66666666))
        self.assertEqual((edx, ecx), (0xfeedf00d, row['values'][9]), 'EDX = the string at [ESP+0x10], as after the popup call')

    def test_the_direct_commands_are_refused_in_a_held_bunker_dialogue_barter_or_briefing(self):
        shared = {'Bunker speech': dict(context=1, bunker={}), 'field speech': dict(context=3, state=0, bunker={}),
                  'barter': dict(context=1, mode=L.BARTER_MODE, bunker=dict(merchant=2, hold=0)),
                  'briefing': dict(context=3, state=0, mode=L.BRIEFING_MODE, briefing={})}
        for name, form in shared.items():
            with self.subTest(name=name):
                rows = self.finish([case(caller=c, arg=a, **form) for c, a in ((L.SCORES, 14), (L.QUIT, 15), (L.HELP, 0))])
                self.assertEqual([r['exit'] for r in rows], ['tab', 'quit', 'after help popup'])
                self.assertEqual([r['stack'] for r in rows], [0, 0, 0])

    def test_the_screen_openers_are_refused_in_every_held_window(self):
        shared = [dict(context=0), dict(context=2, role='guest'), dict(context=3), dict(context=1, bunker={}),
                  dict(context=1, mode=L.BARTER_MODE, bunker=dict(merchant=2, hold=0)),
                  dict(context=3, state=0, mode=L.BRIEFING_MODE, briefing={})]
        for caller in L.SCREENS:
            for form in shared:
                with self.subTest(caller=hex(caller), form=form):
                    row, = imgemu.run(self.image, [case(caller=caller, arg=4, **form)], {'refused': caller, 'previous': self.previous},
                                      REGISTERS, data=DATA, helpers=HELPERS)
                    self.assertEqual((row['exit'], row['stack']), ('refused', 0))
            for form in (dict(mode=0, state=0), dict(coop=0), dict(partner=(1, 0))):
                with self.subTest(caller=hex(caller), free=form):
                    row, = imgemu.run(self.image, [case(caller=caller, arg=4, **form)], {'previous': self.previous, 'refused': caller},
                                      REGISTERS, data=DATA, helpers=HELPERS)
                    self.assertEqual(row['exit'], 'previous')

    def test_a_barter_transaction_error_lets_the_commands_recover(self):
        for caller in (L.SCORES, L.QUIT, *L.SCREENS):
            with self.subTest(caller=hex(caller)):
                row, = imgemu.run(self.image, [case(caller=caller, context=1, mode=L.BARTER_MODE,
                                                    bunker=dict(merchant=2, hold=0, trade_error=1))],
                                  {'previous': self.previous, 'refused': caller}, REGISTERS, data=DATA, helpers=HELPERS)
                self.assertEqual(row['exit'], 'previous')

    def test_the_direct_commands_pass_when_nothing_shared_is_holding(self):
        free = {'ordinary play': dict(mode=0, state=0), 'single player': dict(coop=0, context=1, bunker={}),
                'Bunker record not holding': dict(context=1, bunker=dict(hold=0)), 'another Bunker window': dict(context=1, bunker=dict(window='world')),
                'Bunker error': dict(context=1, bunker=dict(error=1)), 'barter not open': dict(context=1, mode=L.BARTER_MODE, bunker=dict(merchant=1)),
                'briefing not armed': dict(state=0, mode=L.BRIEFING_MODE, briefing=dict(state=1)), 'briefing released': dict(state=0, mode=L.BRIEFING_MODE, briefing=dict(done=1)),
                'Pip-Boy without a briefing': dict(state=0, mode=L.BRIEFING_MODE), 'departed partner in a speech': dict(partner=(1, 0))}
        for name, form in free.items():
            for caller, arg in ((L.SCORES, 14), (L.QUIT, 15), (L.HELP, 0)):
                with self.subTest(name=name, caller=hex(caller)):
                    row, = self.route([case(caller=caller, arg=arg, **form)])
                    self.assertEqual((row['exit'], row['values'][7]), ('previous', caller))

    def test_escape_in_a_bunker_dialogue_still_reaches_the_older_guard(self):
        row, = self.route([case(context=1, bunker={})])
        self.assertEqual((row['exit'], row['values'][1]), ('previous', row['values'][9]))

    def test_everything_else_reaches_the_previous_target_unchanged(self):
        others = {'single player': case(coop=0), 'Bunker context': case(context=1), 'encounter context': case(context=4),
                  'first-mission router context 5': case(context=5), 'another screen': case(mode=0), 'another window': case(shown='world'),
                  'record idle': case(state=0), 'record arming': case(state=1), 'speech not holding': case(hold=0), 'record error': case(error=1),
                  'unrelated caller': case(caller=0x4cffec), 'Escape with a screen argument': case(arg=3), 'switch with none': case(caller=L.SWITCH, arg=0)}
        callers = {'unrelated caller': 0x4cffec, 'switch with none': L.SWITCH}
        for name, text in others.items():
            with self.subTest(name=name):
                row, = self.route([text])
                self.assertEqual(row['exit'], 'previous')
                eax, ecx, edx, ebx, ebp, esi, edi, top, argument, game, window = row['values']
                self.assertEqual([eax, edx, ebx, ebp, esi, edi], [v for v in UNTOUCHED if v is not None])
                self.assertEqual(ecx, game)
                self.assertEqual(top, callers.get(name, ESCAPE))

    def test_a_host_whose_partner_has_departed_keeps_the_stock_close(self):
        for name, form in (('inactive', dict(partner=(1, 0))), ('closing', dict(partner=(0, 1))), ('absent', dict(listed=False))):
            for caller, arg in ((ESCAPE, 0), (L.SWITCH, 7)):
                with self.subTest(name=name, caller=hex(caller)):
                    row, = self.route([case(caller=caller, arg=arg, **form)])
                    self.assertEqual(row['exit'], 'previous')

    def test_nothing_unreadable_counts_as_a_departure(self):
        for name, form in (('broken list', dict(broken=True, partner=(1, 0))), ('no partner id', dict(partner_id=0, listed=False)),
                           ('guest', dict(role='guest', listed=False))):
            with self.subTest(name=name):
                row, = self.route([case(**form)])
                self.assertEqual(row['exit'], 'done')

    def test_without_the_layer_escape_goes_on_to_close_the_window(self):
        row, = imgemu.run(self.stock, [case()], {'done': L.SPEECH_DONE, 'previous': self.previous}, record_words(), data=DATA, helpers=HELPERS)
        self.assertEqual((row['exit'], row['values']), ('previous', [0, 0]))


if __name__ == '__main__':
    unittest.main()
