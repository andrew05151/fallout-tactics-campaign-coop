"""Alpha 04 Hotfix 4: the launcher turns off console text selection, which would freeze its workers on Windows."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging/alpha02'))
import alpha02_launch as launch                    # noqa: E402

QUICK_EDIT, EXTENDED = 0x40, 0x80


class Console:
    def __init__(self, mode=0x1f7, readable=True, writable=True):
        self.mode, self.readable, self.writable, self.writes = mode, readable, writable, []

    def GetStdHandle(self, which):
        assert which == -10
        return 7

    def GetConsoleMode(self, handle, reference):
        assert handle == 7
        if not self.readable:
            return 0
        reference._obj.value = self.mode
        return 1

    def SetConsoleMode(self, handle, mode):
        self.writes.append(mode)
        if self.writable:
            self.mode = mode
        return int(self.writable)


class ConsoleSelection(unittest.TestCase):
    def test_turns_selection_off_and_keeps_every_other_mode_bit(self):
        console = Console(mode=0x1f7)
        self.assertEqual(launch.keep_console_responsive(console), 'disabled')
        self.assertEqual(console.mode, (0x1f7 & ~QUICK_EDIT) | EXTENDED)
        self.assertFalse(console.mode & QUICK_EDIT)

    def test_nothing_to_do_when_already_off(self):
        console = Console(mode=0x1b7 | EXTENDED)
        self.assertEqual(launch.keep_console_responsive(console), 'already-off')
        self.assertEqual(console.writes, [])

    def test_no_console_or_a_refusal_never_stops_the_launch(self):
        self.assertEqual(launch.keep_console_responsive(Console(readable=False)), 'no-console')
        self.assertEqual(launch.keep_console_responsive(Console(writable=False)), 'refused')
        self.assertEqual(launch.keep_console_responsive(object()), 'unavailable')

    @unittest.skipIf(sys.platform == 'win32', 'the real console is changed on Windows')
    def test_other_systems_are_left_alone(self):
        self.assertEqual(launch.keep_console_responsive(), 'not-windows')

    def test_the_launch_applies_it(self):
        source = (ROOT / 'packaging/alpha02/alpha02_launch.py').read_text()
        self.assertIn("records.emit('console_selection',dict(status=keep_console_responsive()))", source)


if __name__ == '__main__':
    unittest.main()
