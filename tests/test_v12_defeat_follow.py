"""V1.2 ``campaign_defeat_follow``: the Guest's end screen follows the Host's answer by itself; the waiting box is no way out (whole image, qemu)."""
import unittest

from tests.layer_base import imgemu, release_v1_images
from tests.test_v12_defeat_question import DATA, HELPERS, clean, put, read, state
from tools import campaign_defeat_follow as layer
from tools import campaign_defeat_question as ask
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_defeat_follow')
SHOWN = (' mov byte ptr [window+0xf8],1\n mov byte ptr [window+0xf7],0x30\n' + put('window+0xb7', 'offset manager')
         + put('manager+0x173', 'offset window'))
GUEST, HOST = put('client+0x248', 0), put('client+0x248', 1)
RECORDS = ['mov eax,[boxes]', 'mov eax,[box_flags]', 'mov eax,[closed]', read(ask.ROLE), read(ask.SKIP), read(ask.COVER), read(ask.ASKING)]


def run(image, cases):
    rows = imgemu.run(image, cases, record=[' ' + line.strip() for line in RECORDS], data=DATA, helpers=HELPERS)
    assert {row['stack'] for row in rows} == {0}
    return [dict(zip('boxes flags closed role skip cover asking'.split(), row['values'])) for row in rows]


class Follow(unittest.TestCase):
    def pump(self, *setups):
        page = hotfix.jump_target(AFTER, ask.PUMP_SITE)
        prior = layer.verify(BEFORE)
        # the earlier pump hooks have their own tests: here they return at once
        stop = f' mov byte ptr [{prior:#x}],0xc3\n'
        return run(AFTER, [clean() + SHOWN + GUEST + stop + setup + f' mov eax,{page:#x}\n call eax\n' for setup in setups])

    def test_yes_closes_the_guests_screen_under_the_cover(self):
        (row,) = self.pump(state(ask.ANSWER, ask.SAY_YES))
        self.assertEqual((row['closed'], row['role'], row['cover'], row['skip'], row['boxes'], row['asking']), (1, 2, 1, 0, 0, 0))

    def test_no_is_told(self):
        (row,) = self.pump(state(ask.ANSWER, ask.SAY_NO))
        self.assertEqual((row['closed'], row['cover'], row['skip'], row['boxes'], row['flags']), (1, 0, 1, 1, 4))

    def test_nothing_happens_otherwise(self):
        yes = state(ask.ANSWER, ask.SAY_YES)
        rows = self.pump('', state(ask.LOST, 1), yes + HOST, yes + state(ask.ACK_DUE, 1), yes + state(ask.ASKING, 1), yes + state(ask.PENDING, 1),
                         yes + put(f'{ask.COOP:#x}', 0), yes + put(f'{ask.KIND:#x}', 3), yes + put(f'{ask.KIND:#x}', 0), yes + put(f'{ask.RECORD:#x}', 0),
                         yes + put('manager+0x173', 'offset client'), yes + ' mov byte ptr [window+0xf8],0\n', yes + put('window', 1))
        for n, row in enumerate(rows):
            self.assertEqual((row['closed'], row['boxes'], row['cover']), (0, 0, 0), n)


class Box(unittest.TestCase):
    def close(self, image, setup):
        return run(image, [clean() + SHOWN + GUEST + setup + f' mov ecx,offset window\n push 0\n mov eax,{ask.BUTTON_SITE:#x}\n call eax\n'])[0]

    def test_the_box_is_only_put_away(self):
        before, after = (self.close(image, put('box_answer', flag)) for image, flag in ((BEFORE, 0x10), (AFTER, 4)))
        self.assertEqual((before['flags'], before['closed'], before['skip']), (0x10, 1, 1))
        self.assertEqual((after['flags'], after['closed'], after['skip'], after['asking']), (4, 0, 0, 0))

    def test_an_answer_that_is_there_is_followed_as_before(self):
        for image in (BEFORE, AFTER):
            row = self.close(image, state(ask.ANSWER, ask.SAY_YES))
            self.assertEqual((row['closed'], row['cover'], row['boxes']), (1, 1, 0))

    def test_a_lost_session_ends_the_wait(self):
        row = self.close(AFTER, state(ask.LOST, 1))
        self.assertEqual((row['closed'], row['skip']), (1, 1))


class Structure(unittest.TestCase):
    def test_changes_its_sites_and_appends_one_page(self):
        allowed = {i for site, length in layer.HOOK_SPANS for i in range(offset(BEFORE, site, length), offset(BEFORE, site, length) + length)}
        changed = {i for i in range(0x1000, len(BEFORE)) if AFTER[i] != BEFORE[i]}
        self.assertTrue(changed and changed <= allowed)
        self.assertEqual(len(AFTER) - len(BEFORE), hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer._append(AFTER)


if __name__ == '__main__':
    unittest.main()
