"""Release V1: small corrections from the engineering review of the launcher (NEON_INTEGRATION1_LAUNCHER_VERDICT.md, findings 9 and 10)
and from its Windows tests."""
import ast
import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging/alpha02'))
sys.path.insert(0, str(ROOT))


def answers(*lines):
    """Run the Linux installer's text dialogue with a stand-in for Python; return the arguments of every install action."""
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        shutil.copy(ROOT / 'packaging/alpha02/install.sh', folder / 'install.sh')
        python = folder / 'python3'
        python.write_text('#!/bin/sh\n[ "$1" = -c ] && exit 0\nshift 2\nfor a in "$@"; do printf "%s|" "$a"; done >>"$CALLS"; echo >>"$CALLS"\n')
        python.chmod(0o755)
        subprocess.run(['sh', str(folder / 'install.sh')], input='\n'.join(lines) + '\n', text=True, check=True, capture_output=True,
                       env={**os.environ, 'PATH': f'{folder}:{os.environ["PATH"]}', 'CALLS': str(folder / 'calls')})
        return [line.rstrip('|').split('|') for line in (folder / 'calls').read_text().splitlines()]


class InstallDialogue(unittest.TestCase):
    def test_solo_play_lies_beside_the_co_op_folder_however_the_folder_is_typed(self):
        for typed in ('/games/ft coop', '/games/ft coop/', '/games/ft coop//'):
            calls = answers('1', '/gog/', typed, 'y', '')
            self.assertEqual(calls, [['install', '--source', '/gog', '--target', '/games/ft coop'], ['verify', '--target', '/games/ft coop'],
                                     ['install', '--source', '/gog', '--solo', '/games/ft coop Solo', '--for', '/games/ft coop']], typed)

    def test_solo_play_set_up_later_belongs_to_its_game(self):
        self.assertEqual(answers('2', '/gog', '/games/ft coop/'),
                         [['install', '--source', '/gog', '--solo', '/games/ft coop Solo', '--for', '/games/ft coop']])
        self.assertEqual(answers('2', '/gog', '', '/games/alone'), [['install', '--source', '/gog', '--solo', '/games/alone']])

    def test_a_typed_home_folder_is_the_home_folder(self):
        self.assertEqual(answers('3', '~/old/', '~/new'), [['import-saves', '--from', os.environ['HOME'] + '/old', '--target', os.environ['HOME'] + '/new']])


class Receipt(unittest.TestCase):
    def test_the_log_receipt_keeps_the_size_warning_and_drops_the_package(self):
        source = (ROOT / 'packaging/alpha02/alpha02_workers.py').read_text()           # the module itself needs the installed layout
        function = next(node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef) and node.name == 'receipt')
        space = {}
        exec(compile(ast.Module([function], []), 'receipt', 'exec'), space)
        self.assertEqual(space['receipt'](dict(status='x', warning='Save package is large', package=b'...')),
                         dict(status='x', warning='Save package is large'))


class WhatThePlayersAreTold(unittest.TestCase):
    def test_a_mission_still_being_played_is_logged_but_not_printed_and_a_real_failure_is_both(self):
        import alpha02_launch as launch
        from tools import campaign_checkpoint as checkpoint
        waiting = checkpoint.Monitor.observe_loaded_roster(Mock(result=None, mission=checkpoint.ROCKFALLS_MAP, carriage_baseline=None),
                                                           dict(role='host', startup_census={}))
        self.assertEqual((waiting['status'], waiting['reason']), ('not-published', launch.NOT_YET[0]))      # the text the worker really uses
        failure = dict(status='not-published', reason='Original story mission progression required')
        child = Mock(); child.poll.side_effect = [None, None, 0, 0, 0]
        process = Mock(); process.alive.side_effect = [True, True, False]
        workers = Mock(role='host'); reports = [waiting, failure]
        workers.service.side_effect = lambda _, report: report('loaded_checkpoint', reports.pop(0)) if reports else None
        records = Mock(watch=None, debug=False, enabled=False)
        with contextlib.redirect_stderr(io.StringIO()) as told:
            launch.supervise(child, process, workers, records, poll_seconds=0)
        self.assertEqual(told.getvalue(), 'Co-op: loaded_checkpoint: not-published; Original story mission progression required\n')
        logged = [call.args for call in records.emit.call_args_list if call.args[0] == 'loaded_checkpoint']
        self.assertEqual(logged, [('loaded_checkpoint', waiting), ('loaded_checkpoint', failure)])


if __name__ == '__main__':
    unittest.main()
