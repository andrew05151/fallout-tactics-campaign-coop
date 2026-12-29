"""V1.2 C8: ``campaign_v12_revisit`` and ``campaign_v12_revisit_ending`` on the composed image under qemu-i386.

The game's String constructor and destructor, the campaign variable getter and setter, the readability probe, the two-squad exit test, the clock
and the timer queue are stand-ins that record their calls and clobber the caller-saved registers; everything else is the image's code.  The
central proof: in a campaign **without** the story variable every changed site leaves every register, flag and word as the image before these
layers.
"""
import itertools
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_checkpoint as checkpoint
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_silent_ending as silent
from tools import campaign_story_revisit as X
from tools import campaign_v12_revisit as layer
from tools import campaign_v12_revisit_ending as ending
from tools.campaign_session_lifecycle import offset

BEFORE, ENTRY = release_v1_images('campaign_v12_revisit')
IMAGE, FINAL = release_v1_images('campaign_v12_revisit_ending', prior=('campaign_v12_revisit',))
RELEASE = layer.lifecycle.flow.code()[1]['release_string']
TEST, TEST_ADDRESS, _ = X.placement()
FAKE = 0xd2e000                                   # harness scratch: stand-in addresses, then their records
CALLS = FAKE + 0x40                               # +0 getter calls, +4 setter calls, +8 queue calls, +12 exit-test calls,
VARIABLE_PRESENT, SQUADS = FAKE + 0x60, FAKE + 0x64
SEEN_TABLE, SEEN_NAME, SEEN_VALUE = FAKE + 0x70, FAKE + 0x74, FAKE + 0x78
STANDINS = ((layer.NEW_STRING, 'new_string'), (RELEASE, 'release'), (layer.GET_VARIABLE, 'get'), (layer.SET_VARIABLE, 'set'),
            (X.READABLE, 'readable'), (X.NOW, 'now'), (X.QUEUE, 'queue'), (TEST, 'exit_test'), (X.BINDING, 'binding'))
PATCHES = tuple((address, b'\xff\x25' + struct.pack('<I', FAKE + 4 * n)) for n, (address, _) in enumerate(STANDINS))
# the String stand-ins keep the C string's address as the "String"; the getter answers with a wide counted String
HELPERS = f'''new_string:
 mov eax,[esp+4]
 mov [ecx],eax
 mov eax,ecx
 mov ecx,0xdead0001
 mov edx,0xdead0002
 ret 8
release:
 mov eax,0xdead0003
 mov ecx,0xdead0004
 mov edx,0xdead0005
 ret
get:
 inc dword ptr [{CALLS:#x}]
 mov [{SEEN_TABLE:#x}],ecx
 mov eax,[esp+8]
 mov eax,[eax]
 mov [{SEEN_NAME:#x}],eax
 mov eax,[esp+4]
 cmp dword ptr [{VARIABLE_PRESENT:#x}],0
 je get_done
 cmp dword ptr [{VARIABLE_PRESENT:#x}],2
 jne get_true
 mov ecx,[{SEEN_NAME:#x}]                  # 2: only the story variable (no Bunker Alpha entered yet)
 cmp dword ptr [ecx],0x43544f46
 jne get_done
get_true:
 mov dword ptr [eax],offset true_text
get_done:
 mov ecx,0xdead0006
 mov edx,0xdead0007
 mov eax,0xdead0008
 ret 8
set:
 inc dword ptr [{CALLS + 4:#x}]
 mov [{SEEN_TABLE:#x}],ecx
 mov eax,[esp+4]
 mov eax,[eax]
 mov [{SEEN_NAME:#x}],eax
 mov eax,[esp+8]
 mov eax,[eax]
 mov [{SEEN_VALUE:#x}],eax
 mov ecx,0xdead0009
 mov edx,0xdead000a
 ret 8
readable:
 mov eax,1
 ret
now:
 mov eax,1000
 xor edx,edx
 ret
queue:
 inc dword ptr [{CALLS + 8:#x}]
 ret 12
exit_test:
 inc dword ptr [{CALLS + 12:#x}]
 mov eax,[{SQUADS:#x}]
 mov ecx,0xdead000b
 mov edx,0xdead000c
 ret
binding:
 mov eax,1
 ret
 .long 4
true_text: .short 'T','R','U','E',0
'''
PATHS = []
LABELS = itertools.count()
DATA = '''
frame: .zero 64
pointer: .zero 4
strlen: .zero 4
chars: .zero 160
campaign: .zero 0x200
world: .zero 0x900
game: .zero 0x200
client: .zero 0x200
ack: .zero 0x40
'''


def wide(text):
    return ','.join(str(b) for b in (text + '\0').encode('utf-16-le'))


def lines(*items):
    return ''.join(' ' + item + '\n' for item in items)


def word(address, value):
    return f'mov dword ptr [{address:#x}],{value}'


def setup(*, present):
    out = [f'mov dword ptr [{FAKE + 4 * n:#x}],offset {name}' for n, (_, name) in enumerate(STANDINS)]
    out += [word(FAKE + k, 0) for k in range(0x40, 0x80, 4)] + [word(VARIABLE_PRESENT, int(present))]
    return lines(*out)


MARKED_REGISTERS = lines('mov eax,0x11111111', 'mov ecx,0x22222222', 'mov edx,0x33333333', 'mov ebx,0x44444444', 'mov esi,0x55555555',
                         'mov edi,0x66666666')
REGISTERS = [f' mov eax,[regs+{4 * n}]' for n in (0, 1, 2, 3, 4, 5, 6, 7)] + [' mov eax,[kept_flags]\n and eax,0x8d5']


def read(address):
    return f' mov eax,[{address:#x}]'


def click(path, *, present, coop=1, mode=3, caller=X.MARKER_RETURN, stale=9):
    label = f'path_{next(LABELS)}'
    PATHS.append(f'{label}: .long {len(path)}\n{label}t: .byte {wide(path)}\n')
    return setup(present=present) + lines(
        word(X.COOP, coop), word(X.STATE, stale), 'mov dword ptr [frame+36],' + hex(caller), 'mov dword ptr [frame+40],offset pointer',
        f'mov dword ptr [frame+44],{mode}', f'mov dword ptr [pointer],offset {label}t', word(layer.MANAGER, 'offset campaign'),
        'mov ebp,offset frame') + MARKED_REGISTERS + f' jmp {X.CLICK:#x}\n'


def run(image, cases, exits, record, **more):
    return imgemu.run(image, cases, exits, record, data=DATA + ''.join(PATHS) + more.get('data', ''), helpers=HELPERS, patches=PATCHES)


class Structure(unittest.TestCase):
    def test_each_layer_changes_only_its_sites_and_appends_one_page(self):
        for module, before, after in ((layer, BEFORE, ENTRY), (ending, IMAGE, FINAL)):
            spans = {offset(before, site, size) + k for site, size in module.HOOK_SPANS for k in range(size)}
            changed = {i for i in range(0x1000, len(before)) if after[i] != before[i]}
            self.assertTrue(changed and changed <= spans, (module.__name__, sorted(changed - spans)[:8]))
            self.assertEqual(len(after) - len(before), hotfix.PAGE, module.__name__)
            with self.assertRaises(ValueError):
                module._append(after)

    def test_the_rebound_ending_names_nothing_of_context_3(self):
        page = FINAL[len(IMAGE):]
        other = (silent.E, silent.E + 4, silent.E + 8, silent.E + 12, silent.E + 16, silent.E + 20, silent.BARRIER, silent.BARRIER + 28,
                 silent.BARRIER + 32)
        for address in other:
            self.assertNotIn(struct.pack('<I', address), page, hex(address))
        for address in (ending.E, ending.BARRIER, ending.BARRIER + 32):
            self.assertIn(struct.pack('<I', address), page, hex(address))


class WithoutTheVariable(unittest.TestCase):
    """The default: a campaign from before V1.2 meets today's refusal, with every register, flag and word as before."""

    def test_a_click_on_a_completed_mission_1_or_2_is_as_before(self):
        cases = [click(f'user/$$current$$/mission{n:02d}.sav', present=False, **extra)
                 for n in (1, 2, 3, 10) for extra in ({}, dict(mode=1), dict(coop=0), dict(caller=0x6bcc98))]
        record = REGISTERS + [read(X.STATE), read(CALLS + 4)]
        exits = {'classified': X.CLASSIFIED, 'other': hotfix.jump_target(release_v1_images('campaign_story_revisit')[0], X.CLICK)}
        old, new = run(BEFORE, cases, exits, record), run(ENTRY, cases, exits, record)
        self.assertEqual(old, new)
        self.assertEqual([row['exit'] for row in new[:4]], ['other'] * 4)          # Mission 1 is refused
        self.assertEqual(new[4]['exit'], 'other')                                  # and Mission 2

    def test_the_load_of_a_completed_mission_2_keeps_its_mode(self):
        cases = load_cases(present=False)
        record = [read_campaign(X.MODE)] + REGISTERS
        exits = {'ok': X.LOAD_OK, 'refused': X.LOAD_REFUSE}
        old = run(BEFORE, [case for case, _ in cases], exits, record, data=STRINGS)
        new = run(ENTRY, [case for case, _ in cases], exits, record, data=STRINGS)
        self.assertEqual(old, new)

    def test_freeport_admits_mode_1_as_before_and_mode_3_only_in_co_op(self):
        def load(mode, coop=1, path='p2'):
            return freeport_load(present=False, mode=mode, coop=coop, path=path)
        cases = [load(1), load(1, coop=0), load(2), load(0), load(3, coop=0)]
        exits = {'ok': layer.FREEPORT_OK, 'refused': layer.FREEPORT_REFUSE}
        record = [read_campaign(X.MODE)] + REGISTERS[:-1]        # the flags are dead here: both ways out begin with a move
        self.assertEqual(run(ENTRY, cases, exits, record, data=STRINGS), run(BEFORE, cases, exits, record, data=STRINGS))
        # a departure from the World Map: the manager is in mode 3 already and stays in it
        row, = run(ENTRY, [load(3)], exits, [read_campaign(X.MODE)], data=STRINGS)
        self.assertEqual((row['exit'], row['values']), ('ok', [3]))


def freeport_load(*, present, mode, coop=1, path='p2', entries=None):
    return setup(present=present) + lines(
        word(X.COOP, coop), word(layer.MANAGER, 'offset campaign'), f'mov dword ptr [campaign+{X.MODE:#x}],{mode}',
        f'mov dword ptr [campaign+{X.CURRENT:#x}],offset {path}', f'mov dword ptr [campaign+{X.LISTED:#x}],offset list',
        f'mov dword ptr [campaign+{X.LISTED_END:#x}],offset list+{4 * (len(NAMES) if entries is None else entries)}') + MARKED_REGISTERS + \
        f' mov ebp,offset campaign\n jmp {layer.FREEPORT_MODE:#x}\n'


def read_campaign(at):
    return f' mov eax,[campaign+{at:#x}]'


NAMES = {'m1': 'MISSION_NAME_01', 'm2': 'MISSION_NAME_02', 'nb': 'bunker01'}
STRINGS = ''.join(f' .long {len(text)}\n{label}: .byte {wide(text)}\n' for label, text in
                  {**NAMES, **{f'p{n}': f'user/$$current$$/mission{n:02d}.sav' for n in (1, 2, 10)}}.items()) \
    + 'list: .long ' + ','.join(NAMES) + '\n'


def load_cases(*, present):
    def load(path, mode=1, coop=1, entries=len(NAMES)):
        return setup(present=present) + lines(
            word(X.COOP, coop), word(layer.MANAGER, 'offset campaign'), f'mov dword ptr [campaign+{X.MODE:#x}],{mode}',
            f'mov dword ptr [campaign+{X.CURRENT:#x}],offset {path}', f'mov dword ptr [campaign+{X.LISTED:#x}],offset list',
            f'mov dword ptr [campaign+{X.LISTED_END:#x}],offset list+{4 * entries}') + MARKED_REGISTERS + \
            f' mov ebp,offset campaign\n jmp {X.LOAD_MODE:#x}\n'
    revisit = 3 if present else 1
    return [(load('p2'), ('ok', revisit)), (load('p2', entries=1), ('ok', 1)), (load('p2', coop=0), ('ok', 1)),
            (load('p2', mode=3), ('ok', 3)), (load('p2', mode=2), ('refused', 2)), (load('p10'), ('ok', 1))]


class StoryCampaign(unittest.TestCase):
    def test_the_click_on_mission_2_is_the_departure_to_it(self):
        cases = [click('user/$$current$$/mission02.sav', present=True),
                 click('user/$$current$$/mission02.sav', present=True, mode=1),
                 click('user/$$current$$/mission02.sav', present=True, coop=0),
                 click('campaigns/missions/core/mission02.mis', present=True)]
        record = [read(X.STATE), ' mov eax,[regs+12]', ' mov eax,[regs+4]', ' mov eax,[regs+24]', ' mov eax,[regs+28]', ' mov eax,[regs+0]',
                  read(CALLS), f' mov eax,[{SEEN_TABLE:#x}]\n sub eax,offset campaign', read(SEEN_NAME)]
        rows = run(ENTRY, cases, {'classified': X.CLASSIFIED, 'other': hotfix.jump_target(
            release_v1_images('campaign_story_revisit')[0], X.CLICK)}, record)
        self.assertEqual((rows[0]['exit'], rows[0]['values'][:6]),
                         ('classified', [2, 2, 0x22222222, 0x55555555, 0x66666666, 0x11111111]))
        self.assertEqual(rows[0]['values'][6:8], [1, layer.TABLE])          # one read, of the campaign's own variable table
        for row in rows[1:]:
            self.assertEqual((row['exit'], row['values'][1], row['values'][6]), ('other', 0x44444444, 0))

    def test_the_name_read_and_written_is_the_story_variable(self):
        self.assertEqual(checkpoint.STORY_VARIABLE, 'FOTCOOP_STORY_MISSION1')
        page = ENTRY[len(BEFORE):]
        self.assertIn(checkpoint.STORY_VARIABLE.encode() + b'\0', page)
        self.assertIn(b'TRUE\0', page)

    def test_new_campaign_writes_it_before_its_quicksave_and_no_other_save_does(self):
        hop = hotfix.jump_target(ENTRY, layer.WRITER)
        prior = hotfix.jump_target(BEFORE, layer.WRITER)

        def writer(*, writing=1, ret=layer.WRITER_NEXT, this='offset campaign'):
            return setup(present=False) + lines(
                f'mov byte ptr [{layer.new.N + layer.new.WRITING:#x}],{writing}', word(layer.MANAGER, 'offset campaign')) \
                + MARKED_REGISTERS + f' mov ecx,{this}\n push {ret:#x}\n jmp {hop:#x}\n'
        cases = [writer(), writer(writing=0), writer(ret=0x1234), writer(this='offset world')]
        record = [read(CALLS + 4), f' mov eax,[{SEEN_TABLE:#x}]\n sub eax,offset campaign',
                  f' mov eax,[{SEEN_NAME:#x}]\n mov eax,[eax]', f' mov eax,[{SEEN_VALUE:#x}]\n mov eax,[eax]',
                  ' mov eax,[regs+0]', ' mov eax,[regs+4]\n sub eax,offset campaign', ' mov eax,[regs+12]', ' mov eax,[regs+24]']
        rows = run(ENTRY, cases[:1], {'writer': prior}, record)
        self.assertEqual(rows[0]['exit'], 'writer')
        self.assertEqual(rows[0]['values'][:2], [1, layer.TABLE])
        self.assertEqual(rows[0]['values'][2:4], [int.from_bytes(b'FOTC', 'little'), int.from_bytes(b'TRUE', 'little')])
        self.assertEqual(rows[0]['values'][4:], [0x11111111, 0, 0x44444444, 0x55555555])
        quiet = run(ENTRY, cases[1:], {'writer': prior}, [read(CALLS + 4), ' mov eax,[regs+12]'])
        for row in quiet:
            self.assertEqual((row['exit'], row['values']), ('writer', [0, 0x44444444]))

    def test_the_load_of_a_completed_mission_2_is_a_revisit_again(self):
        cases = load_cases(present=True)
        record = [read_campaign(X.MODE), ' mov eax,[regs+12]', ' mov eax,[regs+24]']
        rows = run(ENTRY, [case for case, _ in cases], {'ok': X.LOAD_OK, 'refused': X.LOAD_REFUSE}, record, data=STRINGS)
        for row, (case, (out, mode)) in zip(rows, cases):
            self.assertEqual((row['exit'], row['values'][0]), (out, mode), case)
        self.assertEqual([row['values'][1:] for row in rows[:5]], [[0x44444444, 0x55555555]] * 5)


    def test_freeport_admits_a_loaded_completed_mission_2_as_a_revisit(self):
        cases = [(freeport_load(present=True, mode=1), 3), (freeport_load(present=True, mode=1, entries=1), 1),
                 (freeport_load(present=True, mode=1, path='p10'), 1)]
        rows = run(ENTRY, [case for case, _ in cases], {'ok': layer.FREEPORT_OK, 'refused': layer.FREEPORT_REFUSE},
                   [read_campaign(X.MODE), ' mov eax,[regs+12]', ' mov eax,[regs+24]'], data=STRINGS)
        for row, (case, mode) in zip(rows, cases):
            self.assertEqual((row['exit'], row['values']), ('ok', [mode, 0x44444444, 0x55555555]), case)


class MissionOne(unittest.TestCase):
    """Mission 1 entered again: the accepted story revisit, plus what it and the story layers lack for story number 1."""

    def test_the_click_needs_the_story_variable_and_bunker_alpha(self):
        path = 'user/$$current$$/mission01.sav'
        cases = [click(path, present=True), click(path, present=2), click(path, present=True, mode=1),
                 click(path, present=True, coop=0), click(path, present=True, caller=0x6bcc98)]
        record = [read(X.STATE), ' mov eax,[regs+12]', ' mov eax,[regs+4]', ' mov eax,[regs+24]', ' mov eax,[regs+28]',
                  ' mov eax,[regs+0]', read(CALLS)]
        rows = run(ENTRY, cases, {'classified': X.CLASSIFIED, 'other': hotfix.jump_target(
            release_v1_images('campaign_story_revisit')[0], X.CLICK)}, record)
        self.assertEqual((rows[0]['exit'], rows[0]['values']),
                         ('classified', [1, layer.FIRST_CLASS, 0x22222222, 0x55555555, 0x66666666, 0x11111111, 2]))
        for row in rows[1:]:
            self.assertEqual((row['exit'], row['values'][1]), ('other', 0x44444444))
        self.assertEqual(rows[1]['values'][6], 2)                          # both variables read; Alpha not entered

    def test_the_acknowledgment_takes_stage_2_to_4(self):
        prior = hotfix.jump_target(BEFORE, X.ACK)

        def ack(*, ebx=layer.FIRST_CLASS, remembered=1, stage=2):
            return lines(word(X.STATE, remembered), f'mov dword ptr [ack+0x18],{stage}', 'mov edi,offset ack', f'mov ebx,{ebx}',
                         f'jmp {X.ACK:#x}')
        cases = [ack(), ack(stage=3), ack(stage=4), ack(stage=1), ack(stage=5), ack(remembered=0)]
        exits = {'ok': X.ACK_OK, 'prior': prior}
        rows = run(ENTRY, cases, exits, [' mov eax,[regs+12]'])
        self.assertEqual([row['exit'] for row in rows[:3]], ['ok'] * 3)
        old = run(BEFORE, cases[3:], exits, [' mov eax,[regs+12]'])
        self.assertEqual([(row['exit'], row['values']) for row in rows[3:]], [(row['exit'], row['values']) for row in old])

    def test_the_commit_is_a_story_departure_to_slot_3(self):
        hop, prior = hotfix.jump_target(ENTRY, X.COMMIT), hotfix.jump_target(BEFORE, X.COMMIT)

        def commit(*, ebx=layer.FIRST_CLASS, remembered=1):
            return lines(word(X.STATE, remembered), word(X.STATE + 4, 0), word(X.STATE + 8, 0), word(X.RECEIPT + 4, 0x777),
                         word(X.RECEIPT + 0x14, 0x888), word(X.COMMITTED, 0), word(X.STORY, 9)) + MARKED_REGISTERS + \
                f' mov ebx,{ebx}\n jmp {X.COMMIT:#x}\n'
        record = [read(X.COMMITTED), read(X.STORY), read(X.STATE + 4), read(X.STATE + 8), ' mov eax,[regs+0]', ' mov eax,[regs+12]']
        exits = {'next': X.COMMIT_NEXT, 'prior': prior}
        rows = run(ENTRY, [commit()], exits, record)
        self.assertNotEqual(hop, prior)
        self.assertEqual((rows[0]['exit'], rows[0]['values']), ('next', [3, 1, 0x888, 0x777, 0x11111111, layer.FIRST_CLASS]))
        rows = run(ENTRY, [commit(remembered=3), commit(ebx=3), commit(ebx=2, remembered=2)], {'prior': prior}, record)
        for row, ebx in zip(rows, (layer.FIRST_CLASS, 3, 2)):
            self.assertEqual((row['exit'], row['values']), ('prior', [0, 9, 0, 0, 0x11111111, ebx]))

    def test_slot_3_with_story_1_is_accepted_from_a_bunker_or_an_encounter(self):
        for site, bound, role in ((X.HOST_ACCEPT, X.HOST_BOUND, 'host'), (X.GUEST_ACCEPT, X.GUEST_BOUND, 'guest')):
            prior = hotfix.jump_target(BEFORE, site)

            def accept(*, target=2, source=1, remembered=1, committed=3, story=1, coop=1):
                return setup(present=False) + lines(
                    word(X.COOP, coop), word(X.STATE, remembered), word(X.TARGET, target), word(X.SOURCE, source),
                    word(X.COMMITTED, committed), word(X.STORY, story)) + MARKED_REGISTERS + f' mov eax,3\n jmp {site:#x}\n'
            taken = [accept(), accept(source=4)]
            left = [accept(target=1), accept(target=3), accept(source=2), accept(source=3), accept(coop=0), accept(target=5)]
            if role == 'host':
                taken += [accept(target=4), accept(target=4, source=4)]
                left += [accept(remembered=0), accept(committed=2), accept(story=0), accept(story=4)]
            exits = {'bound': bound, 'prior': prior}
            record = [f' mov eax,[{X.TARGET:#x}]', ' mov eax,[regs+0]', ' mov eax,[regs+12]']
            rows = run(ENTRY, taken, exits, record)
            self.assertEqual([(row['exit'], row['values']) for row in rows], [('bound', [3, 3, 0x44444444])] * len(taken), role)
            rows = run(ENTRY, left, {'prior': prior}, record + [' mov eax,[regs+4]', ' mov eax,[regs+24]'])
            for row, case in zip(rows, left):
                self.assertEqual((row['exit'], row['values'][2]), ('prior', 0x44444444), case)

    def test_the_load_of_a_completed_mission_1_is_a_revisit_again(self):
        def load(path, present=True, entries=len(NAMES), mode=1):
            return setup(present=present) + lines(
                word(X.COOP, 1), word(layer.MANAGER, 'offset campaign'), f'mov dword ptr [campaign+{X.MODE:#x}],{mode}',
                f'mov dword ptr [campaign+{X.CURRENT:#x}],offset {path}', f'mov dword ptr [campaign+{X.LISTED:#x}],offset list',
                f'mov dword ptr [campaign+{X.LISTED_END:#x}],offset list+{4 * entries}') + MARKED_REGISTERS + \
                f' mov ebp,offset campaign\n jmp {X.LOAD_MODE:#x}\n'
        cases = [(load('p1'), 3), (load('p1', entries=0), 1), (load('p1', present=False), 1), (load('p1', present=2), 3)]
        rows = run(ENTRY, [case for case, _ in cases], {'ok': X.LOAD_OK, 'refused': X.LOAD_REFUSE},
                   [read_campaign(X.MODE), ' mov eax,[regs+12]', ' mov eax,[regs+24]'], data=STRINGS)
        for row, (case, mode) in zip(rows, cases):
            self.assertEqual((row['exit'], row['values']), ('ok', [mode, 0x44444444, 0x55555555]), case)


class Stage(unittest.TestCase):
    """The accepted sites that needed the second mission's stage: acknowledgment, lobby acceptance, Save and its label."""

    def test_the_acknowledgment_takes_stage_3_or_4(self):
        prior = hotfix.jump_target(BEFORE, X.ACK)

        def ack(*, ebx=2, remembered=2, stage=3):
            return lines(word(X.STATE, remembered), f'mov dword ptr [ack+0x18],{stage}', 'mov edi,offset ack', f'mov ebx,{ebx}',
                         f'jmp {X.ACK:#x}')
        cases = [ack(), ack(stage=4), ack(stage=2), ack(stage=5), ack(remembered=0), ack(ebx=3, remembered=3, stage=3)]
        exits = {'ok': X.ACK_OK, 'prior': prior}
        rows = run(ENTRY, cases, exits, [' mov eax,[regs+12]'])
        self.assertEqual([row['exit'] for row in rows[:2]], ['ok', 'ok'])
        old = run(BEFORE, cases[2:], exits, [' mov eax,[regs+12]'])
        self.assertEqual([(row['exit'], row['values']) for row in rows[2:]], [(row['exit'], row['values']) for row in old])

    def test_slot_2_is_accepted_from_a_bunker_or_an_encounter(self):
        for site, bound, role in ((X.HOST_ACCEPT, X.HOST_BOUND, 'host'), (X.GUEST_ACCEPT, X.GUEST_BOUND, 'guest')):
            prior = hotfix.jump_target(BEFORE, site)

            def accept(*, slot=2, target=3, source=1, remembered=2, committed=2, story=0, coop=1):
                return setup(present=False) + lines(
                    word(X.COOP, coop), word(X.STATE, remembered), word(X.TARGET, target), word(X.SOURCE, source),
                    word(X.COMMITTED, committed), word(X.STORY, story)) + MARKED_REGISTERS + f' mov eax,{slot}\n jmp {site:#x}\n'
            taken = [accept(), accept(source=4), accept(target=4), accept(target=4, source=4)]
            left = [accept(target=2), accept(target=1), accept(source=2), accept(source=3), accept(slot=3, committed=3, remembered=3),
                    accept(coop=0), accept(target=5)]
            if role == 'host':
                left += [accept(remembered=0), accept(committed=3), accept(story=4)]
            exits = {'bound': bound, 'prior': prior}
            record = [f' mov eax,[{X.TARGET:#x}]', ' mov eax,[regs+0]', ' mov eax,[regs+12]']
            rows = run(ENTRY, taken, exits, record)
            self.assertEqual([(row['exit'], row['values']) for row in rows], [('bound', [2, 2, 0x44444444])] * 4, role)
            # everything else reaches the accepted code with what it would have had (its own further way is not run here)
            entry = hotfix.jump_target(BEFORE, site)
            rows = run(ENTRY, left, {'prior': entry}, record + [' mov eax,[regs+4]', ' mov eax,[regs+24]'])
            for row, case in zip(rows, left):
                self.assertEqual((row['exit'], row['values'][2]), ('prior', 0x44444444), case)

    def test_save_and_its_label_in_a_revisit_of_mission_2(self):
        def save(*, mode, context, coop=1):
            return lines(word(X.COOP, coop), word(X.CONTEXT, context), f'mov dword ptr [campaign+{X.MODE:#x}],{mode}',
                         'mov ebp,offset campaign') + f' jmp {X.SAVE_MODE:#x}\n'
        cases = [(save(mode=3, context=2), 'next'), (save(mode=3, context=3), 'next'), (save(mode=1, context=2), 'next'),
                 (save(mode=3, context=1), 'refused'), (save(mode=3, context=2, coop=0), 'refused'), (save(mode=2, context=2), 'refused')]
        rows = run(ENTRY, [case for case, _ in cases], {'next': X.SAVE_NEXT, 'refused': X.SAVE_REFUSE}, [' mov eax,1'])
        self.assertEqual([row['exit'] for row in rows], [out for _, out in cases])

        def label(*, mode, context, coop=1):
            return lines(word(X.COOP, coop), word(X.CONTEXT, context), word(X.CAPTURING, 0), f'mov dword ptr [campaign+{X.MODE:#x}],{mode}',
                         'mov esi,offset campaign') + f' jmp {X.LABEL:#x}\n'
        cases = [(label(mode=3, context=2), 'named'), (label(mode=3, context=3), 'named'), (label(mode=1, context=2), 'named'),
                 (label(mode=3, context=1), 'other'), (label(mode=3, context=2, coop=0), 'other'), (label(mode=2, context=2), 'other')]
        rows = run(ENTRY, [case for case, _ in cases], {'named': X.LABEL_NAMED, 'other': X.LABEL_OTHER}, [' mov eax,1'])
        self.assertEqual([row['exit'] for row in rows], [out for _, out in cases])


def tick(*, context=2, mode=3, coop=1, squads=1, count=32, timer=0, handoff=0):
    return setup(present=False) + lines(
        word(SQUADS, squads), word(X.COOP, coop), word(X.CONTEXT, context), word(X.WORLD, 'offset world'), word(X.GAME, 'offset game'),
        word(X.CAMPAIGN, 'offset campaign'), word(X.HANDOFF, handoff), f'mov dword ptr [campaign+{X.MODE:#x}],{mode}',
        'mov byte ptr [world+0x7c9],1', f'mov dword ptr [world+0x2eb],{count}', f'mov dword ptr [game+{X.TIMER + 1:#x}],{timer}') \
        + MARKED_REGISTERS + ' mov esi,offset world\n push offset {back}\n jmp STEP_TARGET\n'


END_STANDINS = ((ending.CONTEXT_ROUTINE, 'context'), (ending.SAME_CONTEXT, 'yes'), (ending.SAME_MEMBERS, 'yes'), (ending.MEMBERS, 'yes'),
                (silent.PUBLISH, 'publish'), (X.NOW, 'now'), (X.QUEUE, 'queue'))
END_PATCHES = tuple((address, b'\xff\x25' + struct.pack('<I', FAKE + 4 * n)) for n, (address, _) in enumerate(END_STANDINS))
END_HELPERS = f'''context:
 mov dword ptr [{ending.BARRIER + 36:#x}],offset world
 mov dword ptr [{ending.BARRIER + 40:#x}],offset game
 mov dword ptr [{ending.BARRIER + 44:#x}],offset client
 mov dword ptr [{ending.BARRIER + 48:#x}],0x1234
 mov eax,1
 ret
yes:
 mov eax,1
 ret
publish:
 inc dword ptr [{CALLS:#x}]
 ret
now:
 mov eax,1000
 xor edx,edx
 ret
queue:
 inc dword ptr [{CALLS + 8:#x}]
 ret 12
'''


def ending_run(cases, exits, record):
    return imgemu.run(FINAL, cases, exits, record, data=DATA, helpers=END_HELPERS, patches=END_PATCHES)


def scene(*, context=2, mode=3, state=0, coop=1, host=1, partner=0, popup=0, handoff=0):
    out = [f'mov dword ptr [{FAKE + 4 * n:#x}],offset {name}' for n, (_, name) in enumerate(END_STANDINS)]
    out += [word(CALLS, 0), word(CALLS + 8, 0)]
    out += [word(ending.BARRIER + k, 0) for k in range(0, 64, 4)] + [word(silent.BARRIER + k, 0) for k in (0, 28, 32)]
    out += [word(ending.E + k, 0) for k in range(0, 24, 4)] + [word(silent.E, 0)]
    out += [word(X.COOP, coop), word(X.CONTEXT, context), word(X.WORLD, 'offset world'), word(X.GAME, 'offset game'),
            word(X.CAMPAIGN, 'offset campaign'), word(X.HANDOFF, handoff), word(silent.POPUP, popup), word(X.STORY, 0),
            f'mov dword ptr [campaign+{X.MODE:#x}],{mode}', 'mov byte ptr [world+0x7c9],1', f'mov byte ptr [client+0x10b],{host}',
            'mov byte ptr [client+0x104],1', 'mov dword ptr [game+0xfe],offset client', f'mov dword ptr [game+{X.TIMER + 1:#x}],0']
    if state:
        out += [word(ending.E, state), word(ending.E + 4, 'offset world'), word(ending.E + 8, 'offset game'),
                word(ending.BARRIER, 1), word(ending.BARRIER + 4, 'offset world'), word(ending.BARRIER + 12, 'offset client'),
                word(ending.BARRIER + 28, 1), word(ending.BARRIER + 52, partner)]
    return lines(*out)


ENDING_RECORD = [read(ending.E), f' mov eax,[campaign+{X.MODE:#x}]', read(ending.BARRIER), read(ending.BARRIER + 28),
                 read(ending.BARRIER + 32), ' movzx eax,byte ptr [client+0x104]', read(CALLS), read(CALLS + 8), read(silent.E),
                 read(silent.BARRIER)]


class Ending(unittest.TestCase):
    def test_end_mission_in_a_mission_2_revisit_admits_its_barrier(self):
        hop, prior = hotfix.jump_target(FINAL, silent.END), hotfix.jump_target(IMAGE, silent.END)
        cases = [scene() + f' jmp {hop:#x}\n', scene(mode=1) + f' jmp {hop:#x}\n', scene(popup=1) + f' jmp {hop:#x}\n']
        rows = ending_run(cases, {'prior': prior}, ENDING_RECORD)
        self.assertEqual([row['exit'] for row in rows], ['prior'] * 3)
        # admitted: record 2, campaign mode back to 1, barrier on with Done, the own record ready and published
        self.assertEqual(rows[0]['values'], [2, 1, 1, 1, 0, 3, 1, 0, 0, 0])
        # no revisit: nothing
        self.assertEqual(rows[1]['values'], [0, 1, 0, 0, 0, 1, 0, 0, 0, 0])
        # a window is open: the ending is recorded, the admission waits for the World update
        self.assertEqual(rows[2]['values'][:4], [1, 1, 0, 0])

    def test_the_world_update_retries_consents_and_arms_end_mission_again(self):
        hop, prior = hotfix.jump_target(FINAL, silent.UPDATE), hotfix.jump_target(IMAGE, silent.UPDATE)
        enter = f' mov esi,offset world\n jmp {hop:#x}\n'
        cases = [scene(state=1) + word(ending.BARRIER, 0) + '\n' + enter,       # seen, not admitted yet: admitted now
                 scene(state=2, partner=1) + enter,                              # both ready: the Host consents and arms
                 scene(state=2, partner=0) + enter,                              # the partner not ready yet
                 scene(state=2, partner=1, host=0) + enter,                      # the Guest never consents by itself
                 scene(state=2, partner=1, context=3) + enter]                   # another context: the record is dropped
        cases[1] = cases[1].replace(enter, 'mov byte ptr [client+0x104],3\n' + enter)
        cases[2] = cases[2].replace(enter, 'mov byte ptr [client+0x104],3\n' + enter)
        rows = ending_run(cases, {'prior': prior}, ENDING_RECORD)
        self.assertEqual([row['exit'] for row in rows], ['prior'] * 5)
        self.assertEqual(rows[0]['values'][:4], [2, 3, 1, 1])
        self.assertEqual((rows[1]['values'][0], rows[1]['values'][4], rows[1]['values'][7]), (3, 4, 1))
        for row in rows[2:4]:
            self.assertEqual((row['values'][4], row['values'][7]), (0, 0))
        self.assertEqual(rows[4]['values'][0], 0)

    def test_extraction_reset_and_a_leaving_partner(self):
        physical = hotfix.jump_target(FINAL, ending.QUALIFY_CALL)
        cases = [scene(state=2) + f' call {physical:#x}\n mov [ack],eax\n jmp {{back}}\n',
                 scene(state=2) + word(ending.E + 4, 0) + f'\n jmp {physical:#x}\n']
        rows = ending_run(cases, {'extraction': ending.EXTRACTION}, [' movzx eax,byte ptr [ack]'])
        self.assertEqual((rows[0]['exit'], rows[0]['values']), ('returned', [1]))
        self.assertEqual(rows[1]['exit'], 'extraction')
        reset, prior = hotfix.jump_target(FINAL, silent.RESET), hotfix.jump_target(IMAGE, silent.RESET)
        rows = ending_run([scene(state=2) + f' jmp {reset:#x}\n'], {'prior': prior}, [read(ending.E + k) for k in range(0, 24, 4)])
        self.assertEqual((rows[0]['exit'], rows[0]['values']), ('prior', [0] * 6))
        leave, prior = hotfix.jump_target(FINAL, silent.LEAVE), hotfix.jump_target(IMAGE, silent.LEAVE)
        rows = ending_run([scene(state=2) + f' mov byte ptr [client+0x104],3\n jmp {leave:#x}\n'], {'prior': prior}, ENDING_RECORD)
        self.assertEqual((rows[0]['exit'], rows[0]['values'][:6]), ('prior', [5, 3, 0, 0, 0, 1]))


class Leaving(unittest.TestCase):
    def test_both_squads_on_the_grid_end_a_mission_2_revisit_on_the_simulated_tick(self):
        target = X.STEP + 5 + struct.unpack_from('<i', ENTRY, offset(ENTRY, X.STEP, 5) + 1)[0]
        cases = [tick(), tick(squads=0), tick(count=33), tick(mode=1), tick(coop=0), tick(context=1), tick(timer=1), tick(handoff=1),
                 tick(context=3)]
        cases = [case.replace('STEP_TARGET', hex(target)) for case in cases]
        record = [f' mov eax,[game+{X.TIMER + 1:#x}]', read(CALLS + 8), read(CALLS + 12), ' mov eax,[regs+12]', ' mov eax,[regs+24]\n sub eax,offset world']
        rows = run(ENTRY, cases, {'callee': X.STEP_CALLEE}, record)
        armed = [row['values'][:3] for row in rows]
        self.assertEqual(armed[0], [1, 1, 1])
        self.assertEqual(armed[1], [0, 0, 1])
        for index in (2, 3, 4, 5, 7):
            self.assertEqual(armed[index], [0, 0, 0], index)
        self.assertEqual(armed[6], [1, 0, 0])                  # already armed: nothing again
        self.assertEqual(armed[8], [1, 1, 1])                  # context 3 is the accepted layer's: once, not twice
        for row in rows:
            self.assertEqual((row['exit'], row['values'][3:]), ('callee', [0x44444444, 0]))


if __name__ == '__main__':
    unittest.main()
