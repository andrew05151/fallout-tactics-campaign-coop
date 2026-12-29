#!/usr/bin/env python3
"""Run the existing launcher for the graphical Fallout Co-op Launcher, writing its console output to a file.

usage: alpha02_gui_session.py LOG_FILE <alpha02_launch.py arguments>
The graphical program has no console, so what StartHost.cmd / StartGuest.cmd would show there is appended to LOG_FILE by this process
itself.  Nothing passes back through the graphical program: closing it cannot break this output or stop the session.  The file is only a
copy of the console (the session keeps its own logs), so failing to open or write it never reaches the session that supervises the game.
"""
import io
import sys
import traceback


class ConsoleCopy(io.TextIOBase):
    """stdout and stderr of the session: what can be written is kept, the rest is dropped without an error."""
    encoding = 'utf-8'

    def __init__(self, path):
        self.lost = 0
        try: self.file = open(path, 'a', encoding='utf-8', errors='backslashreplace', buffering=1)
        except OSError: self.file = None; self.lost = 1

    def writable(self): return True

    def write(self, text):
        if self.file is None: self.lost += 1
        else:
            try: self.file.write(text)
            except (OSError, ValueError): self.lost += 1
        return len(text)

    def flush(self):
        if self.file is not None:
            try: self.file.flush()
            except (OSError, ValueError): self.lost += 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2: return 2
    copy = sys.stdout = sys.stderr = ConsoleCopy(argv[0])
    # The installed game folder stays as installed: no __pycache__ beside the scripts, whatever flags started this process.
    sys.dont_write_bytecode = True
    try:
        import alpha02_launch
        code = alpha02_launch.main(argv[1:])
    except SystemExit as stop:
        code = exit_code(stop.code)
    except BaseException:
        traceback.print_exc()
        code = 1
    close(copy, code)
    return code


def exit_code(value):
    """The process status a SystemExit carries: None is success, an integer is itself, a message (printed, as Python would) is 1."""
    if value is None: return 0
    if type(value) is int: return value
    print(value, file=sys.stderr, flush=True)
    return 1


def close(copy, code):
    """The end of this start's log.  The session is named again from the launcher's own record, so a line lost earlier cannot hide
    which session's archive this was; and the closing line the graphical launcher looks for is written only when nothing was lost,
    so it reports a log with a gap as incomplete."""
    folder = getattr(sys.modules.get('alpha02_launch'), 'LAST', {}).get('session_folder')
    if folder: print('Session folder: ' + folder, flush=True)
    if copy.lost:
        print('Launcher log incomplete: ' + str(copy.lost) + ' writes were lost.  Session result ' + str(code)
              + '; the session keeps its own logs.', flush=True)
    else:
        print('Launcher session exit code ' + str(code), flush=True)


if __name__ == '__main__': raise SystemExit(main())
