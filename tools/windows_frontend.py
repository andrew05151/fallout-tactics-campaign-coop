#!/usr/bin/env python3
"""The Windows members of the installer package: the compiled Setup and Launcher, their artwork, the bundled Python runtime and the
released Network Helper; and the one-file Setup (the Setup program with the package ZIP appended to it).

Every input is pinned: the programs must be the ones their build record (build.json) names, built from the sources in
packaging/windows/src, the artwork must be the released files, and the runtime must be the python.org embeddable release whose SHA-256 is recorded here
(it matches the release's published SPDX record).  The only change to the runtime is its path file, so that the installed scripts
import as they do under an installed Python.
"""
from hashlib import sha256
import io
import json
from io import BytesIO
from pathlib import Path
import struct
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'packaging/alpha02'), str(ROOT)]
import alpha02_install as install

RUNTIME_ZIP = 'python-3.14.10-embed-amd64.zip'      # https://www.python.org/ftp/python/3.14.10/
RUNTIME_ZIP_SHA = '90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159'
PATH_FILE = 'python314._pth'
WINDOWS_SOURCES = ('Common.cs', 'Setup.cs', 'Launcher.cs', 'app.manifest')
# relative to coop-runtime\python: the runtime's own library, then the installed launcher folder (the script folder, which an
# installed Python searches first), then the installed game folder (the tools package)
PATHS = b'python314.zip\r\n.\r\n..\\..\\packaging\\alpha02\r\n..\\..\r\n'
HELPER_VERSION = '0.4.0'
HELPER_SHA = '2db8edc6b5e9efe429e4ab382ba5c43b9e59d880d24861fcb6365c0809c9ce49'        # of the release ZIP
ART_SHA = {
    'Fallout_Coop_Installer.png': '0430ea4d76b6eb43e392d61a064234fec4ad5908db3a81605912a8b30bb370bb',
    'Fallout_Coop_Launcher.png': '4484ceb529ca51dc0d9bbff773876ee42368fe7f41d930df812a0609fbfa5e64',
}


def pinned(path, expected):
    raw = Path(path).read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError('Pinned input differs: ' + str(path))
    return raw


def build_record(root, built):
    """build.json, after a check that it names exactly the sources that are here."""
    record = json.loads((built / 'build.json').read_text())
    present = {path.name for path in (root / 'packaging/windows/src').iterdir()}
    if set(record['sources']) != set(WINDOWS_SOURCES) or present != set(WINDOWS_SOURCES):
        raise ValueError('The build record must name exactly the Windows sources')
    for name, expected in record['sources'].items():
        pinned(root / 'packaging/windows/src' / name, expected)
    return record


def programs(root, built=None):
    built = Path(built or root / 'packaging/windows/bin')
    record = build_record(root, built)
    if set(record['programs']) != set(install.WINDOWS_PROGRAMS):
        raise ValueError('Both Windows programs required')
    return {name: pinned(built / name, record['programs'][name]['sha256']) for name in install.WINDOWS_PROGRAMS}


def runtime(release):
    archive = zipfile.ZipFile(io.BytesIO(pinned(release, RUNTIME_ZIP_SHA)))
    if sorted(archive.namelist()) != sorted(install.RUNTIME_NAMES):
        raise ValueError('Runtime release members differ from the installer list')
    prefix = install.RUNTIME_DIR + '/python/'
    return {prefix + name: PATHS if name == PATH_FILE else archive.read(name) for name in install.RUNTIME_NAMES}


def helper(release, own_build=False):
    """The Network Helper members from its release ZIP: the program unchanged, its licence notices and its version.  The released ZIP is
    pinned; ``own_build`` accepts one that you built yourself."""
    with zipfile.ZipFile(BytesIO(Path(release).read_bytes() if own_build else pinned(release, HELPER_SHA))) as archive:
        notices = ['THIRD_PARTY_NOTICES.txt'] + sorted(name for name in archive.namelist() if name.startswith('licenses/') and name[-1] != '/')
        licences = b''.join(b'\r\n==== ' + name.encode('ascii') + b' ====\r\n\r\n' + archive.read(name) for name in notices)
        program = archive.read(Path(install.HELPER).name)
    version, text = install.HELPER_NOTES
    return {install.HELPER: program, version: (HELPER_VERSION + '\r\n').encode('ascii'), text: licences}


def one_file(stub, archive):
    """The Setup program with the package ZIP appended.  The ZIP comment holds the SHA-256 of the ZIP up to its end record, which
    Setup checks before it unpacks; ZIP tools still open the file."""
    end = len(archive) - 22
    if archive[end:end + 4] != b'PK\x05\x06' or archive[-2:] != bytes(2):
        raise ValueError('A ZIP without a comment is required')
    body = archive[:end]
    return stub + body + archive[end:end + 20] + struct.pack('<H', 64) + sha256(body).hexdigest().encode('ascii')


def members(root, python_runtime, network_helper, built=None, own_helper=False):
    """{package path: bytes} for every Windows member."""
    result = programs(Path(root), built)
    for member in install.WINDOWS_ART:
        name = member.rsplit('/', 1)[1]
        result[member] = pinned(Path(root) / 'packaging/windows/art' / name, ART_SHA[name])
    result.update(runtime(python_runtime))
    result.update(helper(network_helper, own_helper))
    if set(result) != install.WINDOWS_MEMBERS:
        raise ValueError('Windows member set differs')
    return result


def released_members(root, installer, setup=None):
    """The same members, taken out of a released one-file Setup, which is a ZIP with the Setup program in front.  ``setup`` is a newer
    Setup program to use in place of the one in there.  Both programs must be the ones that build.json names for the sources."""
    with zipfile.ZipFile(installer) as archive:
        result = {name: archive.read(name) for name in sorted(install.WINDOWS_MEMBERS)}
    if setup:
        result['Fallout Tactics Co-op Setup.exe'] = Path(setup).read_bytes()
    record = build_record(Path(root), Path(root) / 'packaging/windows/bin')
    for name in install.WINDOWS_PROGRAMS:
        if sha256(result[name]).hexdigest() != record['programs'][name]['sha256']:
            raise ValueError('Not the program that build.json names: ' + name)
    return result
