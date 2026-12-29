#!/usr/bin/env python3
"""Experimental PATCH01: fresh working-copy BOS generation and verified rollback.

Standalone Python3.9+ standard library only. Never launches a game or writes
the source installation. Use an exclusive local working copy with games closed.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import tempfile

SOURCE_SHA = 'c5b91fe56ef8de118ce22ccd5e6512f217ca16c8b8758ea14c626229eb5a4e40'
TARGET_SHA = '45aeb6952f41d2a49325f0a91866729d2103c56798ab0695d6ba5290f5d874b5'
DESCRIPTOR_SHA = '9f9dc6144a77c415df59d6d37642078c70357f8020f6cecf7f534bcd167ed870'
SIZE, OFFSET, CONTEXT_OFFSET = 5345342, 0x16bbc6, 0x16bbb0
CONTEXT = bytes.fromhex('a164c58b008a880b03000084c975088a44241384c0743f8b168bceff928004000084c0750cc7868102000000000000eb256884c78b0053e814fb0b0068d8c78b00538886a6100000e803fb0b0083c4108886a7100000')


def require(value, reason):
    if not value:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def checked_path(value):
    path = Path(value)
    require(path.is_absolute() and '..' not in path.parts and not str(path).startswith(('//', '\\\\')),
            'Use explicit absolute local paths without traversal/UNC components')
    for item in (path, *path.parents):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        require(not stat.S_ISLNK(info.st_mode) and not getattr(info, 'st_file_attributes', 0) & 0x400,
                'Symlink/reparse path refused: '+str(item))
    return path


def _signature(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def protect_repository_destination(path):
    # Works from the extracted standalone package too, independent of script location.
    for project in path.parents:
        if (project/'POC_STATUS.md').is_file():
            protected = project/'game'
            require(path != protected and protected not in path.parents, 'Immutable repository game tree refused')


def read_regular(value, limit=SIZE):
    path = checked_path(value)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    fd = os.open(path, flags)
    try:
        before = os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and 0 <= before.st_size <= limit,
                'Expected bounded independent regular file')
        with os.fdopen(fd, 'rb', closefd=False) as source:
            raw = source.read(limit+1)
        require(len(raw) == before.st_size and _signature(os.fstat(fd)) == _signature(before),
                'File changed during bounded read')
        require(_signature(checked_path(path).stat()) == _signature(before), 'File path identity changed')
        return raw
    finally:
        os.close(fd)


def descriptor(path=None):
    if path is None:
        here = Path(__file__).absolute().parent
        path = here/'patch01.json'
        if not path.exists():
            path = here.parent/'packaging/patch01/patch01.json'
    raw = read_regular(path, 4096).replace(b'\r\n', b'\n')
    require(sha(raw) == DESCRIPTOR_SHA, 'Pinned PATCH01 descriptor differs')
    return json.loads(raw)


def transform(raw, reverse=False):
    require(type(reverse) is bool, 'Explicit transform direction required')
    require(len(raw) == SIZE and sha(raw) == (TARGET_SHA if reverse else SOURCE_SHA),
            'Only the pinned GOG BOS executable is supported')
    require(raw[:2] == b'MZ', 'Pinned MZ signature')
    pe = struct.unpack_from('<I', raw, 60)[0]
    require(pe == 272 and raw[pe:pe+4] == b'PE\0\0'
            and struct.unpack_from('<HH', raw, pe+4) == (0x14c, 5)
            and struct.unpack_from('<H', raw, pe+24)[0] == 0x10b
            and struct.unpack_from('<I', raw, pe+52)[0] == 0x400000, 'Pinned PE32 layout')
    expected = bytearray(CONTEXT)
    if reverse:
        expected[OFFSET-CONTEXT_OFFSET] = 0x1a
    require(raw[CONTEXT_OFFSET:CONTEXT_OFFSET+len(CONTEXT)] == expected
            and raw[OFFSET] == (0x1a if reverse else 0x3f), 'Pinned patch offset/context differs')
    result = bytearray(raw)
    result[OFFSET] = 0x3f if reverse else 0x1a
    require(result[:OFFSET] == raw[:OFFSET] and result[OFFSET+1:] == raw[OFFSET+1:]
            and sha(result) == (SOURCE_SHA if reverse else TARGET_SHA), 'One-byte output verification failed')
    return bytes(result)


def roots(source_root, work_root):
    source, work = checked_path(source_root), checked_path(work_root)
    a, b = os.path.normcase(str(source)), os.path.normcase(str(work))
    try:
        common = os.path.commonpath((a, b))
    except ValueError:  # Separate Windows drive roots are disjoint.
        common = None
    require(common not in (a, b), 'Source and working roots must differ and must not be nested')
    protect_repository_destination(work)
    for root in (source, work):
        require(root.is_dir() and checked_path(root/'core').is_dir(), 'Expected existing independent game copy with core directory')
    return checked_path(source/'BOS.exe'), checked_path(work/'BOS.exe')


def atomic_write(raw, destination, replace_sha=None):
    """Publish a complete file. Fresh apply never overwrites; rollback replaces
    only the exact known candidate. Caller owns/exclusively uses the directory.
    """
    destination = checked_path(destination)
    protect_repository_destination(destination)
    require(destination.parent.is_dir(), 'Destination directory must already exist')
    if replace_sha is None:
        require(not destination.exists(), 'Existing output refused; apply never overwrites')
    else:
        require(sha(read_regular(destination)) == replace_sha, 'Unknown/modified rollback target refused')
    fd, name = tempfile.mkstemp(prefix='.patch01-', dir=destination.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, 'wb') as output:
            output.write(raw);output.flush();os.fsync(output.fileno())
        require(read_regular(temporary, max(SIZE, len(raw))) == raw, 'Staged output readback differs')
        checked_path(destination)
        if replace_sha is None:
            if os.name == 'nt':
                os.rename(temporary, destination)  # Windows rename refuses an existing destination.
            else:
                os.link(temporary, destination, follow_symlinks=False)
                temporary.unlink()
        else:
            require(sha(read_regular(destination)) == replace_sha, 'Rollback target changed before replace')
            os.replace(temporary, destination)
        require(read_regular(destination, max(SIZE, len(raw))) == raw, 'Published output readback differs')
    finally:
        if temporary.exists():
            checked_path(temporary).unlink()


def apply(source_root, work_root, rollback=False):
    require(type(rollback) is bool, 'Explicit rollback mode required')
    descriptor()
    source, target = roots(source_root, work_root)
    original = read_regular(source)
    candidate = transform(original)
    if rollback:
        current = read_regular(target)
        require(transform(current, reverse=True) == original, 'Rollback/source comparison differs')
        output, previous = original, TARGET_SHA
    else:
        require(not target.exists(), 'Existing output refused; use a fresh copy without BOS.exe')
        output, previous = candidate, None
    require(read_regular(source) == original, 'Source changed before publication')
    atomic_write(output, target, replace_sha=previous)
    require(read_regular(source) == original, 'Source changed after publication')
    require(sha(read_regular(target)) == (SOURCE_SHA if rollback else TARGET_SHA), 'Final output identity differs')
    return dict(action='restored_original' if rollback else 'created_candidate', source=str(source), destination=str(target),
                bytes=SIZE, source_sha256_before=SOURCE_SHA, source_sha256_after=SOURCE_SHA,
                output_sha256=SOURCE_SHA if rollback else TARGET_SHA, changed_file_offset=hex(OFFSET),
                experimental=True, windows_runtime_verified=False, universal_synchronization_fix=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('apply', 'rollback'))
    parser.add_argument('--source-root', type=Path, required=True)
    parser.add_argument('--work-root', type=Path, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(apply(args.source_root, args.work_root, args.action == 'rollback'), sort_keys=True))
    except (OSError, ValueError) as error:
        parser.exit(1, 'PATCH01 refused: '+str(error)+'\n')


if __name__ == '__main__':
    main()
