#!/usr/bin/env python3
"""Write the deterministic mod-only ZIP from a directory that holds the package manifest and its files."""
import argparse
import io
import json
from pathlib import Path
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'packaging/alpha02'));sys.path.insert(0,str(ROOT))
import alpha02_install as install
from alpha02_install import safe

def deterministic_zip(files):
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9)as archive:
        for name,raw in sorted(files.items()):
            safe.relative(name)
            info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));info.create_system=3
            info.external_attr=(0o100755 if name.endswith('.sh')else 0o100644)<<16
            archive.writestr(info,raw,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    raw=buffer.getvalue()
    with zipfile.ZipFile(io.BytesIO(raw))as archive:
        safe.require(archive.testzip()is None and set(archive.namelist())==files.keys(),'ZIP CRC/member validation failed')
    return raw


def write_archive(output, files):
    files = dict(files)
    files['SHA256SUMS'] = ''.join(
        f'{safe.sha(raw)}  {name}\n' for name, raw in sorted(files.items())
    ).encode('ascii')
    # Only authored source and bounded recipes are packaged.
    safe.require(all(name in install.WINDOWS_MEMBERS or Path(name).suffix.lower() in ('.py', '.json', '.md', '.cmd', '.sh', '.txt') or
                     Path(name).name in ('LICENSE', 'SHA256SUMS') for name in files),
                 'Non-source ZIP member refused')
    raw = deterministic_zip(files)
    safe.write_new(output, raw)
    return dict(status='built', path=str(output), bytes=len(raw), sha256=safe.sha(raw),
                members=len(files))


def pack_frozen(package_root, output, *, manifest_sha256):
    """Archive exact reviewed installer inputs using the supplied manifest identity."""
    package_root, output = safe.independent(Path(package_root).absolute(), Path(output).absolute())
    safe.require(output.suffix == '.zip' and not output.exists() and output.parent.is_dir(),
                 'Fresh ZIP and existing parent required')
    safe.digest(manifest_sha256)
    raw_manifest = safe.regular(package_root / install.MANIFEST, safe.MAX_JSON)
    safe.require(safe.sha(raw_manifest) == manifest_sha256, 'Frozen package manifest checksum differs')
    manifest = safe.document(raw_manifest)
    safe.require(manifest['format'] == install.FORMAT, 'Exact installer manifest format required')
    entries = manifest['files']
    safe.require(type(entries) is dict and 10 <= len(entries) <= install.MAX_PACKAGE_FILES, 'Package file bound')
    safe.require(len({name.casefold() for name in entries}) == len(entries), 'Case-colliding package path')
    safe.digest(manifest['image_sha256'])
    files = {install.MANIFEST: raw_manifest}
    for name, entry in entries.items():
        rel = safe.relative(name)
        allowed = name in install.WINDOWS_MEMBERS or (len(rel.parts) == 2 and rel.parts[0] == 'tools' and rel.suffix == '.py') or (
            len(rel.parts) == 3 and rel.parent.as_posix() in ('packaging/alpha02', 'packaging/coop-alpha'))
        safe.require(allowed and name not in files, 'Source-only package path required')
        safe.keys(entry, ('bytes', 'sha256'))
        safe.integer(entry['bytes'], 1, install.member_bound(name))
        safe.digest(entry['sha256'])
        raw = safe.regular(package_root / rel, entry['bytes'])
        safe.require(len(raw) == entry['bytes'] and safe.sha(raw) == entry['sha256'],
                     'Frozen package file checksum differs: ' + name)
        files[name] = raw
    result = write_archive(output, files)
    return dict(result, package_sha256=manifest_sha256, image_sha256=manifest['image_sha256'])


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package-root',type=Path,required=True,help='Directory containing the installer manifest and files')
    parser.add_argument('--package-sha256',required=True,help='Expected SHA-256 of the installer manifest')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args(argv)
    try:
        print(json.dumps(pack_frozen(args.package_root,args.output,manifest_sha256=args.package_sha256),sort_keys=True))
        return 0
    except (OSError,ValueError,KeyError)as error:
        print('Package build refused: '+str(error),file=sys.stderr);return 1


if __name__=='__main__':raise SystemExit(main())
