"""The crash report: decode the note the game's own exception filter wrote and put a short text beside the logs.

``tools/campaign_crash_note.py`` writes ``core/user/coop-crash.bin`` while the game is crashing.  This side watches for it
every second and at the exit, also reports one left behind by an earlier start, and reports the exit code when a crash
bypassed the filter (heap corruption and fail-fast exits).  It works with debug logging off: nothing here needs the event
stream, only the memory ring of the last notable events.
"""
from datetime import datetime, timezone
import json
import struct
import sys
import time

from alpha02_profile import r, IMAGE_SHA, BUILD_SHA
from tools import campaign_crash_note as layer
from tools import campaign_pe_layout as layout

NOTE = 'core/user/coop-crash.bin'
MAXIMUM = 64*1024
CODE = 0x20000000                       # section flag: executable
CONTEXTS = {0: 'first mission', 1: 'Bunker', 2: 'mission', 3: 'story mission', 4: 'encounter'}
FIELDS = layer.HEADER_FIELDS
HEADER = struct.Struct('<%dI' % len(FIELDS))
MODULE = struct.Struct('<II64s')
RING_LINES = 40
STACK_LINES = 32


def decode(raw):
    """The note as a dictionary, or None while it is incomplete or not one of ours."""
    if len(raw) < HEADER.size + len(layer.TRAILER):
        return None
    note = dict(zip(FIELDS, HEADER.unpack_from(raw)))
    if note['magic'] != layer.MAGIC or note['version'] != 1 or note['modules'] > layer.MAX_MODULES \
            or note['stack_bytes'] > layer.STACK_BYTES:
        return None
    size = HEADER.size + note['modules']*MODULE.size + note['stack_bytes']
    if len(raw) != size + len(layer.TRAILER) or raw[size:] != layer.TRAILER:
        return None
    note['module_list'] = []
    for index in range(note['modules']):
        base, length, name = MODULE.unpack_from(raw, HEADER.size + index*MODULE.size)
        note['module_list'].append((base, length, name.split(b'\0')[0].decode('latin-1')))
    note['stack'] = raw[size - note['stack_bytes']:size]
    return note


def code_ranges(image):
    """The executable address ranges of BOS.exe (its own sections and the co-op code pages)."""
    return [(0x400000 + s['rva'], 0x400000 + s['rva'] + s['virtual_size'])
            for s in layout.inspect(image)['sections'] if s['flags'] & CODE]


def place(address, note):
    for base, length, name in note['module_list']:
        if base <= address < base + length:
            return f'{name}+0x{address - base:X}'
    return 'outside every loaded module'


def stack_code(note, ranges):
    """Stack words that point into code: BOS.exe code sections, or another loaded module."""
    found = []
    words = struct.unpack('<%dI' % (len(note['stack'])//4), note['stack'][:len(note['stack'])//4*4])
    for value in words:
        inside = any(low <= value < high for low, high in ranges) or any(
            base != 0x400000 and base <= value < base + length for base, length, _ in note['module_list'])
        if inside:
            found.append(f'0x{value:08X} {place(value, note)}')
            if len(found) == STACK_LINES:
                break
    return found


def event_line(row):
    value = json.dumps(row.get('value'), sort_keys=True, separators=(',', ':'), default=str)
    return f"  {str(row.get('utc', ''))[11:19]} {row.get('kind')} {value[:240]}"


def text(identity, note, ranges, ring, refusals, exit_code):
    lines = ['Fallout Tactics: Co-op 1.4 crash report',
             'Written: ' + datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'),
             'Session: ' + identity['session'], 'Role: ' + identity['role'],
             'Build: image SHA-256 ' + IMAGE_SHA + ', build ' + BUILD_SHA, 'System: ' + sys.platform]
    if exit_code is not None:
        lines.append(f'Game exit code: {exit_code} (0x{exit_code & 0xffffffff:08X})')
    if note is None:
        lines.append('The game wrote no crash note (a crash that bypasses the exception filter, or a note that could not be read).')
    else:
        kind = {0: 'read of', 1: 'write to', 8: 'execute at'}.get(note['param0'], '')
        access = f' ({kind} 0x{note["param1"]:08X})' if note['code'] == 0xC0000005 and kind else ''
        # The context word only means something while the co-op word is set (Solo Play leaves both at zero).
        context = (f'context {note["context"]} ({CONTEXTS.get(note["context"], "other")})' if note['coop']
                   else 'no co-op campaign')
        lines += [f'Exception: 0x{note["code"]:08X}{access} at 0x{note["eip"]:08X} = {place(note["eip"], note)}',
                  f'Game: co-op word {note["coop"]}, {context}, World 0x{note["world"]:08X}, World tick {note["worldtick"]}',
                  'Registers: ' + ' '.join(f'{name}=0x{note[name]:08X}' for name in
                                           ('eax', 'ebx', 'ecx', 'edx', 'esi', 'edi', 'ebp', 'esp', 'eip', 'eflags'))]
        lines.append('Stack addresses in code:')
        lines += ['  ' + line for line in stack_code(note, ranges)] or ['  none']
        lines.append('Loaded modules:')
        lines += [f'  0x{base:08X}-0x{base + length:08X} {name}' for base, length, name in note['module_list']] or ['  not listed']
    lines.append('Last refusals:')
    lines += [event_line(row) for row in refusals] or ['  none']
    lines.append('Last events:')
    lines += [event_line(row) for row in list(ring)[-RING_LINES:]] or ['  none']
    return '\n'.join(lines) + '\n'


def save(logs, report, raw=None):
    """Create-only ``crashes/crash-<UTC time>.txt`` (the raw note beside it)."""
    folder = r.safe_path(logs/'crashes')
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    for number in range(1, 100):
        path = folder/f'crash-{stamp}{"" if number == 1 else "-" + str(number)}.txt'
        try:
            with path.open('x', encoding='utf-8', newline='\n') as handle:
                handle.write(report)
        except FileExistsError:
            continue
        if raw:
            path.with_suffix('.bin').write_bytes(raw)
        return path
    raise OSError('No free crash report name in ' + str(folder))


class CrashWatch:
    """Look for the game's note about once a second; report each one once and remove it."""
    PERIOD = 1.0

    def __init__(self, app, logs, identity, image, records=None):
        self.note, self.logs, self.identity, self.records = app/NOTE, logs, identity, records
        self.image = image
        self.reported = False; self.seen = None
        self.next = 0

    def poll(self, final=False, leftover=False):
        now = time.monotonic()
        if not final and now < self.next:
            return None
        self.next = now + self.PERIOD
        try:
            raw = r.regular(self.note, MAXIMUM)
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            if not final:
                return None
            raw = None
        note = decode(raw) if raw else None
        if note is None and not final:
            return None                 # still being written
        if raw and r.sha(raw) == self.seen:
            return None                 # already reported (it could not be removed)
        self.seen = r.sha(raw) if raw else None
        return self.report(note, raw, leftover=leftover)

    def exit_report(self, code):
        """The game ended abnormally and wrote no note: the exit code is what there is."""
        if not self.reported:
            return self.report(None, None, exit_code=code)

    def report(self, note, raw, *, exit_code=None, leftover=False):
        ring, refusals = (self.records.ring, self.records.refusals) if self.records is not None and not leftover else ((), ())
        identity = dict(self.identity)
        if leftover:
            identity['session'] = 'left behind by an earlier start (reported by ' + identity['session'] + ')'
        try:
            ranges = code_ranges(self.image)
        except (ValueError, KeyError, IndexError, struct.error):
            ranges = []                 # the report is still worth writing
        try:
            path = save(self.logs, text(identity, note, ranges, ring, refusals, exit_code), raw)
        except (OSError, ValueError) as error:
            print('Co-op: the game crashed, but the crash report could not be written: ' + str(error)[:240],
                  file=sys.stderr, flush=True)
            return None
        self.reported = self.reported or not leftover
        if raw:
            try:
                self.note.unlink()
            except OSError:
                pass
        print('Co-op: ' + ('an earlier start of the game crashed' if leftover else 'the game crashed')
              + '. Crash report: ' + str(path), file=sys.stderr, flush=True)
        if self.records is not None:
            self.records.emit('crash_report', dict(path=path.name, leftover=leftover, exit_code=exit_code), force=True)
        return path
