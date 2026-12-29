"""Alpha 5 Checkpoint 3 PO-27: the co-op Owner / Host / Guest assignment controls of the Recruits screen are drawn whole
(``campaign_recruits_assignment_layout``, patch only).

The composed product image runs under qemu-i386: the layer's 16-byte style sequence of the accepted constructor loop is executed with the
loop counter the constructor really uses (``EBX`` = 3, 2, 1 for the caption, Host and Guest controls), and the geometry the layer writes
into the accepted button table is checked against the art sizes of the original game's own ``gui_0.bos`` (face art of the three native
button styles) and against the stock DONE button's rectangle (read live from its widget in the native proof).  A missing toolchain or
fixture fails the test (never skipped).
"""
from pathlib import Path
import struct
import unittest
from tests.layer_base import LATER_LAYERS          # the M16-M20 and final-content preparation layers follow the accepted ones
import zipfile

from tests.layer_base import ROOT, before, imgemu, through
from tools import campaign_alpha31_hotfix as product
from tools import campaign_recruits_assignment_layout as P
from tools.campaign_session_lifecycle import offset

LAYER = 'campaign_recruits_assignment_layout'
AFTER = P.CONSTRUCT + 16                         # the accepted `lea eax,[ebp]` that follows the style sequence
DONE = (650, 555, 775, 579)                      # the stock Recruits DONE button (style 2), read from its live widget
STYLE_ART = {0: 'big', 1: 'med', 2: 'small'}     # the stock button styles: face art folders in gui_0.bos
SCREEN = (800, 600)
DATA = '''
res: .long 0
w32: .long 0
w36: .long 0
sregs: .zero 16
frame: .zero 64
'''
RECORD = [' mov eax,[res]', ' mov eax,[w32]', ' mov eax,[w36]', ' mov eax,[sregs]', ' mov eax,[sregs+4]', ' mov eax,[sregs+8]', ' mov eax,[sregs+12]']


def case(counter):
    """The constructor loop's registers at the style sequence: EBX = remaining controls, EBP = the 64-byte frame, junk in the rest."""
    return (f' mov ebx,{counter}\n lea ebp,[frame]\n mov dword ptr [frame+32],0x5a5a5a5a\n mov dword ptr [frame+36],0x6b6b6b6b\n'
            ' mov eax,0x77777777\n mov esi,0x22222222\n mov edi,0x33333333\n'
            f' call {P.CONSTRUCT:#x}\n mov [res],eax\n mov eax,[frame+32]\n mov [w32],eax\n mov eax,[frame+36]\n mov [w36],eax\n'
            ' mov [sregs],ebx\n mov [sregs+4],esi\n mov [sregs+8],edi\n mov [sregs+12],ebp\n')


def run(image, counters):
    # The accepted instruction after the sequence is the start of the stock button constructor call; the harness replaces it by
    # `pop eax ; ret`, which returns the style the sequence pushed to the case.
    rows = imgemu.run(image, [case(c) for c in counters], {}, RECORD, data=DATA, patches=[(AFTER, b'\x58\xc3')])
    return [dict(style=r['values'][0], w32=r['values'][1], w36=r['values'][2], regs=tuple(r['values'][3:7])) for r in rows]


def art_sizes():
    path = ROOT / 'game/app/core/gui_0.bos'
    if not path.is_file():
        raise AssertionError(f'The original game archive is required (not skipped): {path}')
    sizes = {}
    with zipfile.ZipFile(path) as z:
        for style, folder in STYLE_ART.items():
            data = z.read(f'gui/btn/{folder}/0.zar')
            if data[:6] != b'<za' + b'r>\0': raise AssertionError('Unexpected art header')
            sizes[style] = struct.unpack_from('<II', data, 8)
    return sizes


def table(raw):
    out = []
    for n in range(3):
        at = offset(raw, P.TABLE + P.ENTRY * n, P.ENTRY)
        text, click, field, x, y, w, h = struct.unpack_from('<7I', raw, at)
        out.append(dict(field=field, x=x, y=y, w=w, h=h))
    return out


class Composition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = before(LAYER)
        cls.image = through(LAYER)

    def test_patch_only_image_size_unchanged_and_a_second_application_is_refused(self):
        self.assertEqual(len(self.image), len(self.base))
        P.verify(self.base)
        with self.assertRaises(ValueError):
            P.verify(self.image)
        with self.assertRaises(ValueError):
            P._append(self.image)

    def test_only_the_seven_patched_ranges_change(self):
        plan = P.plan(self.base)
        self.assertEqual([(address, len(new)) for address, new in plan], [(P.CONSTRUCT, 16)] + [(P.TABLE + P.ENTRY * n + 12, 16) for n in range(3)] + [(a, len(P.blob(old))) for a, old, _ in P.TEXTS])
        covered = set()
        for address, new in plan:
            at = offset(self.image, address, len(new))
            self.assertEqual(self.image[at:at + len(new)], new)
            covered |= set(range(at, at + len(new)))
        changed = [i for i in range(len(self.base)) if self.base[i] != self.image[i]]
        headers = min(raw_at for _, _, raw_at, raw_size in imgemu.sections(self.base) if raw_size)
        outside = [i for i in changed if i not in covered]
        self.assertEqual(outside, [i for i in outside if i < headers], [hex(i) for i in outside[:8]])    # header checksum only
        self.assertLess(len(outside), 8)

    def test_each_accepted_byte_it_relies_on_is_checked(self):
        spans = [(P.CONSTRUCT, P.CONSTRUCT_OLD)] + list(P.CONTEXT.items())
        for address, expected in spans:
            for k in (0, len(expected) - 1):
                damaged = bytearray(self.base)
                damaged[offset(damaged, address + k, 1)] ^= 0x55
                with self.assertRaises(ValueError, msg=hex(address + k)):
                    P.verify(bytes(damaged))
        for address, old, _ in P.TEXTS:
            for k in (0, len(P.blob(old)) - 1):
                damaged = bytearray(self.base)
                damaged[offset(damaged, address + k, 1)] ^= 0x55
                with self.assertRaises(ValueError, msg=hex(address + k)):
                    P.verify(bytes(damaged))
        for n in range(3):
            for k in range(0, 20, 4):
                damaged = bytearray(self.base)
                damaged[offset(damaged, P.TABLE + P.ENTRY * n + 8 + k, 1)] ^= 0x55
                with self.assertRaises(ValueError, msg=f'entry {n} +{k}'):
                    P.verify(bytes(damaged))

    def test_hook_spans_are_registered_in_order_and_only_later_cp3_layers_follow(self):
        spans = product.hook_spans()
        later = product.LAYERS[product.LAYERS.index(P) + 1:]              # Alpha 5 CP3 packages append after it: WM's guest_map_arrows and refusal_reasons, DP's display_fit, PO-22's special_z22, PO-08's peer_left_screen, PO-03/07's departure_notice
        tail = sum((layer.HOOK_SPANS for layer in later), ())
        self.assertEqual(spans[len(spans) - len(tail) - len(P.HOOK_SPANS):len(spans) - len(tail)], P.HOOK_SPANS)
        self.assertEqual([layer.__name__.rsplit('.', 1)[-1] for layer in later], ['campaign_guest_map_arrows', 'campaign_refusal_reasons', 'campaign_display_fit', 'campaign_special_z22', 'campaign_peer_left_screen', 'campaign_departure_notice', 'campaign_alpha5_session_guards', 'campaign_skill_check_crit'] + list(LATER_LAYERS))

    def test_the_launcher_reads_no_assembler(self):
        text = Path(P.__file__).read_text()
        self.assertNotIn('assemble', text.split('"""', 2)[2])
        self.assertNotIn('campaign_freeport_debrief_patch', text)

    def test_the_accepted_table_is_the_clipped_geometry_and_the_new_one_fits_the_art(self):
        """The cause, from the accepted bytes: a style-0 (240 x 40 art) button in a 150 x 26 or 320 x 26 rectangle is clipped."""
        sizes = art_sizes()
        self.assertEqual(sizes, {0: (240, 40), 1: (152, 24), 2: (125, 24)})
        old = table(self.base)
        self.assertEqual([(r['w'], r['h']) for r in old], [(320, 26), (150, 26), (150, 26)])
        for rect in old:                                                      # the accepted layer builds all three with style 0
            self.assertLess(rect['h'], sizes[0][1])
        for rect, style in zip(table(self.image), (0, 1, 1)):                 # the layer's styles: caption big, Host and Guest medium
            art_w, art_h = sizes[style]
            self.assertGreaterEqual(rect['h'], art_h)
            self.assertGreaterEqual(rect['w'], art_w)
        new = table(self.image)
        self.assertEqual([(r['w'], r['h']) for r in new], [(240, 40), (152, 24), (152, 24)])

    def test_the_new_rectangles_are_on_screen_apart_from_each_other_and_from_done(self):
        rects = [(r['x'], r['y'], r['x'] + r['w'], r['y'] + r['h']) for r in table(self.image)] + [DONE]
        for l, t, r, b in rects:
            self.assertTrue(0 <= l < r <= SCREEN[0] and 0 <= t < b <= SCREEN[1])
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                a, b = rects[i], rects[j]
                self.assertTrue(a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1], (a, b))
        host, guest = rects[1], rects[2]
        self.assertEqual(guest[2], DONE[2])                                   # Guest's right edge is DONE's
        self.assertEqual(host[0], rects[0][0])                                # Host aligned with the caption bar
        self.assertEqual(host[1], guest[1])

    def test_the_shortened_captions_fit_the_bar_and_keep_their_extent(self):
        for address, old, new in P.TEXTS:
            self.assertLessEqual(len(new), 14)                                # the caption text rectangle (170 px) holds about 14 capitals
            at = offset(self.image, address, len(P.blob(old)))
            self.assertEqual(self.image[at:at + len(P.blob(old))], P.blob(new).ljust(len(P.blob(old)), b'\0'))
            self.assertEqual(len(P.blob(old)), 2 * (len(old) + 1))
        for caption in ('Owner: Guest', 'Assigning...'):
            self.assertLessEqual(len(caption), 14)                            # untouched captions

    def test_field_words_and_every_other_entry_dword_are_unchanged(self):
        for old, new in zip(table(self.base), table(self.image)):
            self.assertEqual(old['field'], new['field'])
        for n in range(3):
            a = offset(self.base, P.TABLE + P.ENTRY * n, 12)
            self.assertEqual(self.base[a:a + 12], self.image[a:a + 12])       # text, click, field


class Behaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = through(LAYER)
        cls.old = before(LAYER)

    def test_the_caption_is_style_0_and_host_and_guest_are_style_1_for_the_constructor_loop_counters(self):
        rows = run(self.image, (3, 2, 1))
        self.assertEqual([r['style'] for r in rows], [0, 1, 1])
        old = run(self.old, (3, 2, 1))
        self.assertEqual([r['style'] for r in old], [0, 0, 0])                 # the accepted layer: big style for all three

    def test_the_frame_words_are_still_cleared_and_the_loop_registers_survive(self):
        for row in run(self.image, (3, 2, 1)):
            self.assertEqual((row['w32'], row['w36']), (0, 0))
            self.assertEqual(row['regs'][1:], (0x22222222, 0x33333333, row['regs'][3]))
        rows = run(self.image, (3, 2, 1))
        self.assertEqual([row['regs'][0] for row in rows], [3, 2, 1])          # EBX is the loop counter, untouched
