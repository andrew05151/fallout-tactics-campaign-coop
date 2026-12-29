"""Inventory exact emitted helpers before linking the Alpha02 private contexts.

This build-time adapter observes only this process's binutils invocations. It
does not instrument the game, alter the historical emitters or accept a partial
helper match. Each captured source must reproduce the complete final RX section.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
from pathlib import Path
import struct
import subprocess
import sys
from unittest.mock import patch
from typing import Callable

from tools import campaign_debrief_patch as pe

BASE = 0x400000


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class Section:
    name: str
    address: int
    size: int
    raw: int
    raw_size: int
    flags: int


def sections(raw):
    p, opt, table = pe._headers(raw)
    if raw[:2] != b'MZ' or raw[p:p+4] != b'PE\0\0':
        raise ValueError('Native PE image required')
    result = []
    for i in range(struct.unpack_from('<H', raw, p+6)[0]):
        name, size, rva, count, offset, _, _, _, _, flags = struct.unpack_from(
            '<8sIIIIIIHHI', raw, table+i*40)
        if offset+count > len(raw):
            raise ValueError('Section exceeds image')
        result.append(Section(name.rstrip(b'\0').decode('ascii'), BASE+rva,
                              size, offset, count, flags))
    return result


@dataclass(frozen=True)
class Source:
    address: int
    entry: str
    text: str
    machine: bytes
    rebuild: Callable[[int], bytes] | None = None


@contextmanager
def capture():
    """Single-threaded build only; always restore subprocess.run on failure."""
    original = subprocess.run
    from tools import campaign_combat_xp_patch as combat
    original_thunk = combat.thunk
    pending = {}
    sources = []

    def thunk(address=combat.ADDRESS, *, actors=combat.ACTORS, faction_base=0x571, admission_guard=None):
        machine = original_thunk(address, actors=actors, faction_base=faction_base,admission_guard=admission_guard)
        fields=(sha(Path(combat.__file__).read_bytes()), actors, faction_base)
        identity = repr(fields if admission_guard is None else fields+(admission_guard,))
        sources.append(Source(address, 'combat_xp', identity, machine,
            lambda target: original_thunk(target, actors=actors, faction_base=faction_base,admission_guard=admission_guard)))
        return machine

    def run(command, *args, **kwargs):
        # These are the existing emitters' argv lists, never shell commands.
        if isinstance(command, (list, tuple)) and command:
            cwd = Path(kwargs.get('cwd', '.')).resolve()
            name = Path(command[0]).name
            if name == 'as' and '--32' in command:
                pending[cwd] = dict(text=(cwd/command[-1]).read_text())
            elif name == 'ld' and cwd in pending and '-Ttext' in command:
                pending[cwd].update(address=int(command[command.index('-Ttext')+1], 0),
                                    entry=command[command.index('-e')+1])
        result = original(command, *args, **kwargs)
        if isinstance(command, (list, tuple)) and command:
            if name == 'objcopy' and cwd in pending and result.returncode == 0:
                item = pending.pop(cwd)
                sources.append(Source(**item, machine=(cwd/command[-1]).read_bytes()))
        return result

    # Historical lru caches otherwise hide emitted source from this invocation.
    for module_name, module in tuple(sys.modules.items()):
        if module_name.startswith('tools.campaign_'):
            for value in tuple(vars(module).values()):
                if callable(value) and hasattr(value, 'cache_clear'):
                    value.cache_clear()
    with patch.object(subprocess, 'run', run), patch.object(combat, 'thunk', thunk):
        yield sources


def inventory(baseline, image, emitted):
    """Refuse unknown RX bytes; retain only sources in the final image."""
    if sha(baseline) != pe.TARGET_SHA:
        raise ValueError('Exact accepted C9 baseline required')
    old = {s.address: s for s in sections(baseline)}
    helpers = []
    for section in sections(image):
        if section.address in old:
            before = old[section.address]
            if section.flags & 0x20000000:
                if image[section.raw:section.raw+section.raw_size] != baseline[
                        before.raw:before.raw+before.raw_size]:
                    # Native hooks are separately inventoried below. Existing
                    # executable extension bodies must never be overwritten.
                    if section.address >= 0x900000:
                        raise ValueError('Changed baseline extension: '+section.name)
            continue
        if not section.flags & 0x20000000:
            continue
        expected = image[section.raw:section.raw+section.size]
        matches = {}
        for source in emitted:
            offset = source.address-section.address
            if (0 <= offset < section.size and source.machine
                    and offset+len(source.machine) <= section.size
                    and expected[offset:offset+len(source.machine)] == source.machine):
                matches[offset] = source
        covered = bytearray(section.size)
        for offset, source in matches.items():
            covered[offset:offset+len(source.machine)] = bytes([1])*len(source.machine)
        if not matches or any(value and not covered[i] for i, value in enumerate(expected)):
            raise ValueError('No complete emitted source for '+section.name)
        helpers.append(dict(section=section.name, address=section.address, bytes=section.size,
                            machine_sha256=sha(expected), fragments=[dict(
                                address=source.address, bytes=len(source.machine), entry=source.entry,
                                source_sha256=sha(source.text.encode()),
                                machine_sha256=sha(source.machine))
                                for _, source in sorted(matches.items())]))
    # Report exact changed byte spans in original sections, without guessing
    # instruction boundaries or claiming that adjacent hooks can be chained.
    changes = []
    for section in sections(baseline):
        if not section.flags & 0x20000000:
            continue
        before = baseline[section.raw:section.raw+section.raw_size]
        after = image[section.raw:section.raw+section.raw_size]
        start = None
        for i in range(len(before)+1):
            differs = i < len(before) and before[i] != after[i]
            if differs and start is None:
                start = i
            elif not differs and start is not None:
                changes.append(dict(address=section.address+start,
                                    before=before[start:i].hex(), after=after[start:i].hex()))
                start = None
    return dict(baseline_sha256=sha(baseline), image_sha256=sha(image),
                helpers=helpers, native_changed_spans=changes)
