"""Release V1: the game is started so that Windows does not scale it (and the mouse with it) on a screen set to 125 or 150 %."""
import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging/alpha02'))
import alpha02_launch as launch                    # noqa: E402


def layer(inherited=None, chosen=()):
    environment = {'PATH': 'x'}
    if inherited is not None: environment[launch.LAYER_VARIABLE] = inherited
    return launch.keep_unscaled(environment, list(chosen)).get(launch.LAYER_VARIABLE)


class Layer(unittest.TestCase):
    def test_added_when_nothing_is_set(self):
        self.assertEqual(layer(), 'HIGHDPIAWARE')

    def test_other_layers_stay(self):
        self.assertEqual(layer('WIN7RTM'), 'WIN7RTM HIGHDPIAWARE')
        self.assertEqual(layer(chosen=['~ WIN7RTM']), 'HIGHDPIAWARE')            # Windows merges the file's own flags itself

    def test_a_scaling_choice_of_the_user_is_left_alone(self):
        for flags in ('~ DPIUNAWARE', '~ GDIDPISCALING DPIUNAWARE', '~ HIGHDPIAWARE', '$ dpiunaware'):
            self.assertIsNone(layer(chosen=[flags]), flags)
        self.assertEqual(layer('DPIUnaware'), 'DPIUnaware')

    def test_flags_are_read_for_the_game_file_from_every_hive(self):
        asked, only_32bit = [], False

        class Key:
            def __init__(self, hive): self.hive = hive
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def open_key(hive, path, reserved, access):
            if hive == 'machine' and access & (0x100 if only_32bit else 0x200): raise OSError('no such key')
            return Key(hive)

        def value(key, name):
            asked.append((key.hive, name))
            if key.hive == 'user': raise FileNotFoundError(name)
            return '~ DPIUNAWARE', 1
        fake = types.SimpleNamespace(HKEY_CURRENT_USER='user', HKEY_LOCAL_MACHINE='machine', KEY_READ=0x20019,
                                     KEY_WOW64_64KEY=0x100, KEY_WOW64_32KEY=0x200, OpenKey=open_key, QueryValueEx=value)
        with patch.dict(sys.modules, winreg=fake):
            found = launch.chosen_layers(r'C:\Games\Co-op\BOS.exe')
        self.assertEqual(found, ['~ DPIUNAWARE'])
        self.assertEqual(asked, [('user', r'C:\Games\Co-op\BOS.exe'), ('machine', r'C:\Games\Co-op\BOS.exe')])
        only_32bit = True                                                        # a flag that only the 32-bit view of the registry holds
        with patch.dict(sys.modules, winreg=fake):
            self.assertEqual(launch.chosen_layers(r'C:\Games\Co-op\BOS.exe'), ['~ DPIUNAWARE'])

    def test_only_the_game_gets_it(self):
        """``launch_owned`` on Windows: the flag is in the environment given to BOS.exe and never in the launcher's own."""
        started = []

        def popen(argv, **options):
            started.append((argv, options['env']))
            raise OSError('stop here')
        records = types.SimpleNamespace(coop_role='guest', emit=lambda *a, **k: None)
        app = Path('/nowhere/Co-op')
        for chosen, expected in (([], 'HIGHDPIAWARE'), (['~ DPIUNAWARE'], None)):
            with patch.dict(os.environ), patch.object(launch.os, 'name', 'nt'), patch.object(launch.subprocess, 'Popen', popen), \
                    patch.object(launch, 'repair_colour_depth'), patch.object(launch, 'chosen_layers', return_value=chosen) as asked:
                os.environ.pop(launch.LAYER_VARIABLE, None)
                before = dict(os.environ)
                with self.assertRaises(OSError): launch.launch_owned(app, None, None, None, records)
                self.assertEqual(dict(os.environ), before)
            argv, environment = started.pop()
            self.assertEqual(argv, [str(app / 'BOS.exe')])
            asked.assert_called_once_with(argv[0])
            self.assertEqual(environment.get(launch.LAYER_VARIABLE), expected)
            self.assertEqual(environment[launch.ROLE_VARIABLE], 'guest')


if __name__ == '__main__':
    unittest.main()
