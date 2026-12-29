#!/usr/bin/env python3
"""Offline, standard-library-only local reconstruction of the co-op alpha.

No game launch, download, registry, firewall or Wine-prefix operation occurs here.
Inputs stay read-only. Installation publishes a fresh independent game copy.
"""
import argparse
import errno
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import struct
import sys
import tempfile
import uuid
import zipfile
import zlib

FORMAT = 'fot-coop-alpha-1'
RECIPE_FORMAT = 'fot-coop-alpha-copy-1'
MISSION = 'core/missions/coop/BrahminWood-MP22-OriginalSquadLoadout.mis'
CONTROL = '.coop-alpha'
MAX_FILE = 64 * 1024 * 1024
MAX_JSON = 2 * 1024 * 1024
MAX_OPERATIONS = 20000
HEX = re.compile(r'[0-9a-f]*\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')
LOGGER_SHA = '959d776104f197a8a5cbe53548bbc14379f8e9bd79d46f56116f9adaa086f4ae'
INSTRUMENTED_SHA = '98ca9653ce744f96a7b1635f19d98132f8c7cb99b451349cc9a57b67a388b850'


def require(value, reason):
    if not value:
        raise ValueError(reason)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)+'\n').encode('ascii')


def _pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, 'Duplicate JSON key')
        result[key] = value
    return result


def document(raw):
    require(type(raw) is bytes and len(raw) <= MAX_JSON, 'JSON input exceeds bound')
    try:
        value = json.loads(raw, object_pairs_hook=_pairs,
                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Invalid JSON number')))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise ValueError('Invalid UTF-8 JSON') from error
    require(type(value) is dict, 'JSON object required')
    return value


def keys(value, expected):
    require(type(value) is dict and set(value) == set(expected), 'Unexpected object fields')


def integer(value, minimum=0, maximum=MAX_FILE):
    require(type(value) is int and minimum <= value <= maximum, 'Integer outside allowed bounds')


def digest(value):
    require(type(value) is str and SHA.fullmatch(value), 'Lowercase SHA256 required')


def relative(value):
    require(type(value) is str and value and '\\' not in value and ':' not in value,
            'Safe relative POSIX path required')
    path = PurePosixPath(value)
    require(not path.is_absolute() and all(p not in ('', '.', '..') for p in value.split('/')),
            'Traversal or absolute member path refused')
    require(all(not p.endswith((' ', '.')) for p in path.parts), 'Ambiguous Windows path refused')
    require(not any(p.split('.')[0].upper() in {'CON','PRN','AUX','NUL',
                *(f'COM{i}' for i in range(1,10)), *(f'LPT{i}' for i in range(1,10))}
                for p in path.parts), 'Reserved Windows path refused')
    return path


REPARSE_POINT = 0x400
# IO_REPARSE_TAG_CLOUD and IO_REPARSE_TAG_CLOUD_1 ... _CLOUD_F (0x9000001A, 0x9000101A ... 0x9000F01A): the placeholders of the Windows
# Cloud Files sync engines (OneDrive Files On-Demand).  The nibble of 0x0000F000 selects the member of the family.
REPARSE_CLOUD, REPARSE_CLOUD_MASK = 0x9000001A, 0xFFFF0FFF


def redirects(info):
    """True when this path component can send a write somewhere else: a symlink, or any Windows reparse point except the Cloud Files
    family, which keeps the data at the same path.  Symlinks, mount points (junctions), other name surrogates, other filter tags and a
    reparse point whose tag is not reported are all refused."""
    if stat.S_ISLNK(info.st_mode):
        return True
    if not getattr(info, 'st_file_attributes', 0) & REPARSE_POINT:
        return False
    tag = getattr(info, 'st_reparse_tag', None)
    return type(tag) is not int or tag & REPARSE_CLOUD_MASK != REPARSE_CLOUD


def checked_path(value):
    path = Path(value)
    require(path.is_absolute() and '..' not in path.parts and not str(path).startswith(('\\\\','//')),
            'Use explicit absolute local paths without traversal or UNC')
    for current in (path, *path.parents):
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        require(not redirects(info), 'Symlink or reparse path refused: '+str(current))
    return path


def independent(*values):
    paths = [checked_path(p) for p in values]
    for i, left in enumerate(paths):
        a = os.path.normcase(os.path.abspath(left))
        for right in paths[i+1:]:
            b = os.path.normcase(os.path.abspath(right))
            common = os.path.commonpath((a, b)) if os.path.splitdrive(a)[0] == os.path.splitdrive(b)[0] else ''
            require(common not in (a, b), 'Source, output and package roots must be separate and not nested')
    return paths


def signature(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def same_open_file(path_info, handle_info):
    # Windows can report different creation times for stat and fstat on the same file.
    if os.name == 'nt':
        return signature(path_info)[:-1] == signature(handle_info)[:-1]
    return signature(path_info) == signature(handle_info)


def regular(path, limit=MAX_FILE):
    path = checked_path(path)
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_size <= limit,
            'Expected bounded independent regular file: '+str(path))
    with path.open('rb') as handle:
        opened = os.fstat(handle.fileno())
        require(same_open_file(before, opened), 'Input changed before open')
        raw = handle.read(limit+1)
        require(len(raw) <= limit and signature(os.fstat(handle.fileno())) == signature(opened),
                'Input grew or changed during read')
    require(signature(path.lstat()) == signature(before), 'Input path changed during read')
    return raw


def hash_file(path):
    path = checked_path(path)
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1, 'Independent regular file required')
    result = hashlib.sha256()
    with path.open('rb') as handle:
        opened = os.fstat(handle.fileno())
        require(same_open_file(before, opened), 'Input changed before hash')
        while True:
            block = handle.read(1024*1024)
            if not block:
                break
            result.update(block)
        require(signature(os.fstat(handle.fileno())) == signature(opened), 'Input changed during hash')
    require(signature(path.lstat()) == signature(before), 'Input path changed during hash')
    return before.st_size, result.hexdigest()


def validate_recipe(value):
    keys(value, ('format','kind','sources','operations','output','limits'))
    require(value['format'] == RECIPE_FORMAT and value['kind'] in ('binary','mission'), 'Unknown recipe format')
    limits = value['limits']
    keys(limits, ('max_insert_bytes','max_total_insert_bytes'))
    maximum = 128 if value['kind'] == 'mission' else 8192
    integer(limits['max_insert_bytes'], 1, maximum)
    integer(limits['max_total_insert_bytes'], 1, 16384)
    sources = value['sources']
    require(type(sources) is dict and 1 <= len(sources) <= 32, 'Bounded source dictionary required')
    for name, entry in sources.items():
        require(type(name) is str and re.fullmatch(r'[a-z][a-z0-9_-]{0,40}',name), 'Invalid source ID')
        keys(entry, ('path','file_bytes','file_sha256','member','encoding','bytes','sha256'))
        relative(entry['path']); integer(entry['file_bytes'],1); digest(entry['file_sha256'])
        if entry['member'] is not None:
            relative(entry['member'])
        require(entry['encoding'] in ('raw','world-zlib'), 'Unknown source encoding')
        integer(entry['bytes'],1); digest(entry['sha256'])
    output = value['output']
    keys(output, ('bytes','sha256','payload_bytes','payload_sha256','header_hex'))
    integer(output['bytes'],1); integer(output['payload_bytes'],1)
    digest(output['sha256']); digest(output['payload_sha256'])
    header = output['header_hex']
    require(type(header) is str and HEX.fullmatch(header) and len(header) <= 128 and len(header)%2 == 0,
            'Invalid output header')
    if value['kind'] == 'mission':
        require(len(bytes.fromhex(header)) == 19 and bytes.fromhex(header).startswith(b'<world>\x0070\0'),
                'Expected version70 world header')
        require(struct.unpack_from('<II', bytes.fromhex(header),11) == (output['payload_bytes'],)*2,
                'World header length mismatch')
    else:
        require(header == '' and output['bytes'] == output['payload_bytes']
                and output['sha256'] == output['payload_sha256'], 'Binary output metadata mismatch')
    operations = value['operations']
    require(type(operations) is list and 1 <= len(operations) <= MAX_OPERATIONS, 'Operation bound exceeded')
    total = literals = 0
    for operation in operations:
        require(type(operation) is dict and len(operation) == 1, 'Exactly one operation required')
        if 'copy' in operation:
            copy = operation['copy']
            require(type(copy) is list and len(copy) == 3 and type(copy[0]) is str and copy[0] in sources,
                    'Unknown copy source')
            integer(copy[1]); integer(copy[2],1)
            require(copy[1]+copy[2] <= sources[copy[0]]['bytes'], 'Copy exceeds source')
            total += copy[2]
        elif 'insert' in operation:
            encoded = operation['insert']
            require(type(encoded) is str and HEX.fullmatch(encoded) and len(encoded)%2 == 0,
                    'Invalid insertion encoding')
            size = len(encoded)//2
            require(1 <= size <= limits['max_insert_bytes'], 'Insertion exceeds short-literal bound')
            literals += size; total += size
        else:
            raise ValueError('Unknown operation')
        require(total <= output['payload_bytes'] and literals <= limits['max_total_insert_bytes'],
                'Output or total insertion bound exceeded')
    require(total == output['payload_bytes'], 'Operation output length mismatch')
    return value


def source_dictionary(source_root, recipe):
    root = checked_path(source_root)
    require(root.is_dir(), 'Source game directory required')
    cache, result = {}, {}
    for name, entry in recipe['sources'].items():
        path = root.joinpath(*relative(entry['path']).parts)
        cache_key = (str(path), entry['file_bytes'], entry['file_sha256'])
        if cache_key not in cache:
            raw = regular(path)
            require(len(raw) == entry['file_bytes'] and sha(raw) == entry['file_sha256'],
                    'Wrong source version or changed input: '+entry['path'])
            cache[cache_key] = raw
        raw = cache[cache_key]
        if entry['member'] is not None:
            import io
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                matches = [i for i in archive.infolist() if i.filename == entry['member']]
                require(len(matches) == 1 and not matches[0].is_dir() and not matches[0].flag_bits & 1,
                        'Expected unique unencrypted owned archive member')
                require(0 < matches[0].file_size <= MAX_FILE, 'Archive member exceeds bound')
                with archive.open(matches[0]) as handle:
                    raw = handle.read(MAX_FILE+1)
                require(len(raw) == matches[0].file_size, 'Archive member length mismatch')
        if entry['encoding'] == 'world-zlib':
            require(len(raw) >= 25 and raw[:8] == b'<world>\0', 'Original world/zlib file required')
            require(struct.unpack_from('<II',raw,11) == (entry['bytes'],)*2, 'Source world lengths differ')
            decoder = zlib.decompressobj()
            raw = decoder.decompress(raw[19:], entry['bytes']+1)
            require(decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail,
                    'Truncated, trailing or oversized source zlib data')
        require(len(raw) == entry['bytes'] and sha(raw) == entry['sha256'],
                'Local source payload/member identity differs: '+name)
        result[name] = raw
    return result


def stored_zlib(payload):
    out = bytearray(b'\x78\x01')
    for at in range(0,len(payload),65535):
        block = payload[at:at+65535]
        out.append(int(at+len(block) == len(payload)))
        out.extend(struct.pack('<HH',len(block),65535-len(block))); out.extend(block)
    out.extend(struct.pack('>I',zlib.adler32(payload)&0xffffffff))
    return bytes(out)


def reconstruct(source_root, recipe):
    """Read exact legitimate local sources and return a verified output in memory."""
    recipe = validate_recipe(document(recipe) if type(recipe) is bytes else recipe)
    sources = source_dictionary(source_root, recipe)
    output = bytearray()
    for operation in recipe['operations']:
        if 'copy' in operation:
            name, at, count = operation['copy']; output.extend(sources[name][at:at+count])
        else:
            output.extend(bytes.fromhex(operation['insert']))
    expected = recipe['output']
    require(len(output) == expected['payload_bytes'] and sha(output) == expected['payload_sha256'],
            'Reconstructed payload checksum differs')
    raw = bytes(output) if recipe['kind'] == 'binary' else bytes.fromhex(expected['header_hex'])+stored_zlib(output)
    require(len(raw) == expected['bytes'] and sha(raw) == expected['sha256'], 'Final output checksum differs')
    return raw


def load_package(package_root):
    root = checked_path(package_root)
    manifest = document(regular(root/'alpha-manifest.json', MAX_JSON))
    required = {'format','package_id','source_commit','source_executable','mission','images','build_sources','limits'}
    require(set(manifest) in (required,required|{'diagnostics_manifest_sha256'}), 'Unexpected manifest fields')
    require(manifest['format'] == FORMAT and manifest['package_id'] == 'tactics-coop-alpha-01', 'Unknown package')
    require(type(manifest['source_commit']) is str and re.fullmatch(r'[0-9a-f]{40}',manifest['source_commit']), 'Source commit required')
    source = manifest['source_executable']; keys(source, ('bytes','sha256'))
    integer(source['bytes'],1); digest(source['sha256'])
    require(type(manifest['images']) is dict and 'baseline' in manifest['images'] and len(manifest['images']) <= 4,
            'Baseline image and bounded optional image profiles required')
    require('mission' not in manifest['images'], 'Reserved mission image profile refused')
    recipes = {}
    for name, entry in [('mission',manifest['mission']), *manifest['images'].items()]:
        require(type(name) is str and re.fullmatch(r'[a-z][a-z0-9_-]{0,40}',name), 'Invalid image profile')
        keys(entry, ('recipe','recipe_sha256','bytes','sha256','path'))
        rel = relative(entry['recipe']); require(len(rel.parts) == 1 and rel.suffix == '.json','Flat JSON recipe required')
        digest(entry['recipe_sha256']); digest(entry['sha256']); integer(entry['bytes'],1)
        require(entry['path'] == (MISSION if name == 'mission' else 'BOS.exe'), 'Unexpected publication path')
        raw = regular(root/entry['recipe'], MAX_JSON)
        require(sha(raw) == entry['recipe_sha256'], 'Package recipe checksum differs')
        recipe = validate_recipe(document(raw))
        require(recipe['kind'] == ('mission' if name == 'mission' else 'binary'), 'Wrong recipe kind')
        require((recipe['output']['bytes'],recipe['output']['sha256']) == (entry['bytes'],entry['sha256']),
                'Recipe and manifest output identities differ')
        recipes[name] = recipe
    if 'instrumented' in manifest['images']:
        diagnostics_info(root,manifest)
    return manifest, recipes


def diagnostics_info(package_root,manifest):
    """Only the fixed, source-reviewed logger can accompany this alpha image."""
    root=checked_path(package_root)
    digest(manifest.get('diagnostics_manifest_sha256'))
    raw=regular(root/'diagnostics-manifest.json',MAX_JSON)
    require(sha(raw)==manifest['diagnostics_manifest_sha256'],'Diagnostics manifest checksum differs')
    proof=document(raw)
    require(proof.get('format')=='fot-alpha-diagnostics-1'
            and proof.get('source_executable_sha256')==manifest['images']['baseline']['sha256']
            and proof.get('instrumented_executable_sha256')==manifest['images']['instrumented']['sha256']
            and proof['instrumented_executable_sha256']==INSTRUMENTED_SHA,'Diagnostics executable identity differs')
    logger=proof.get('logger');keys(logger,('filename','bytes','sha256'))
    require(logger['filename']=='hp_logger.dll' and logger['sha256']==LOGGER_SHA,'Unknown diagnostic DLL refused')
    integer(logger['bytes'],1,4*1024*1024)
    dll=regular(root/'hp_logger.dll',4*1024*1024)
    require((len(dll),sha(dll))==(logger['bytes'],logger['sha256']),'Diagnostic DLL checksum differs')
    files=proof.get('files')
    require(type(files)is dict and files.get('hp_logger.dll')==logger['sha256']
            and files.get(manifest['images']['instrumented']['recipe'])==manifest['images']['instrumented']['recipe_sha256'],
            'Diagnostics file and recipe provenance differs')
    return dict(bytes=logger['bytes'],sha256=logger['sha256']),dll


def inventory(root):
    root = checked_path(root)
    require(root.is_dir(), 'Existing source directory required')
    entries, names = [], set()
    for folder, directories, files in os.walk(root, followlinks=False):
        for name in sorted(directories+files):
            path = checked_path(Path(folder)/name)
            rel = path.relative_to(root).as_posix(); relative(rel)
            require(rel.split('/')[0].casefold() != CONTROL, 'Existing alpha control directory refused')
            require(rel.casefold() not in names, 'Case-colliding source names refused')
            names.add(rel.casefold())
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                continue
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, 'Special or hardlinked source input refused')
            entries.append((rel, info.st_size, signature(info)))
    require(any(p == 'BOS.exe' for p,_,_ in entries), 'Source BOS.exe required')
    require(not any(p.casefold() == MISSION.casefold() for p,_,_ in entries), 'Existing alpha mission refused')
    return sorted(entries)


def write_new(path, raw):
    path = checked_path(path)
    with path.open('xb') as handle:
        handle.write(raw); handle.flush(); os.fsync(handle.fileno())
    require(regular(path, max(MAX_FILE,len(raw))) == raw, 'Published readback differs')


def publish_new(path, raw):
    """A new file that appears only when it is whole.  A disk that fills up must not leave a cut file under the final name, which every later run would take for
    the real one.  Written beside it under a temporary name, flushed and read back, then renamed; an existing file is never replaced."""
    path = checked_path(path)
    temporary = path.parent/('.coop-'+uuid.uuid4().hex[:12]+'.tmp')
    try:
        write_new(temporary, raw)
        if os.name == 'nt':
            os.rename(temporary, path)                                  # refuses an existing destination
        else:
            try: os.link(temporary, path)                               # so does a link; a POSIX rename would replace
            except OSError as error:
                if error.errno not in (errno.EPERM, errno.EOPNOTSUPP): raise
                os.close(os.open(path, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o666))      # no hard links here: the name is taken first (refused if it exists)
                try: os.rename(temporary, path)
                except OSError: os.unlink(path); raise
    finally:
        temporary.unlink(missing_ok=True)


def _replace(path, raw, expected_sha):
    path = checked_path(path)
    require(sha(regular(path)) == expected_sha, 'Modified replacement target refused')
    temporary = path.parent/('.alpha-replace-'+uuid.uuid4().hex)
    try:
        write_new(temporary,raw)
        require(sha(regular(path)) == expected_sha, 'Replacement target changed')
        os.replace(temporary,path)
        require(regular(path) == raw, 'Replacement readback differs')
    finally:
        if temporary.exists():
            temporary.unlink()


def remove_tree(path):
    """shutil.rmtree that also removes read-only files: the copy of the original game keeps the Windows read-only attribute of its files,
    and rmtree refuses those (which would also hide the error that made the installation clean up)."""
    def writable(function, name, error):
        os.chmod(name, stat.S_IWRITE | stat.S_IREAD)
        function(name)
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=writable)
    else:
        shutil.rmtree(path, onerror=writable)


def publish_directory(stage,target):
    """Atomically publish without replacing even a concurrently created directory."""
    if os.name=='nt':
        os.rename(stage,target)
    elif sys.platform.startswith('linux'):
        import ctypes
        library=ctypes.CDLL(None,use_errno=True)
        rename=getattr(library,'renameat2',None)
        require(rename is not None,'Atomic no-replace directory publication is unavailable')
        rename.argtypes=(ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint)
        rename.restype=ctypes.c_int
        if rename(-100,os.fsencode(stage),-100,os.fsencode(target),1)!=0:
            error=ctypes.get_errno()
            raise OSError(error,os.strerror(error),str(target))
    else:
        raise ValueError('Atomic fresh-copy publication is supported on Windows and Linux')


def install(source_root, target_root, package_root, image='instrumented'):
    source, target, package = independent(source_root,target_root,package_root)
    require(not target.exists() and target.parent.is_dir(), 'Fresh output and existing output parent required')
    manifest, recipes = load_package(package)
    require(image in manifest['images'], 'Unknown image profile')
    original = regular(source/'BOS.exe')
    require((len(original),sha(original)) == (manifest['source_executable']['bytes'],manifest['source_executable']['sha256']),
            'Only the pinned pristine GOG BOS.exe is supported')
    entries = inventory(source)
    logger,dll=diagnostics_info(package,manifest) if image=='instrumented' else (None,None)
    if logger is not None:
        require(not any(name.casefold()=='hp_logger.dll' for name,_,_ in entries),
                'Existing source diagnostic DLL refused; no user DLL is overwritten')
    required = sum(size for _,size,_ in entries)+manifest['mission']['bytes']+manifest['images'][image]['bytes']+16*1024*1024
    require(shutil.disk_usage(target.parent).free >= required, 'Insufficient free space for independent game copy')
    native = reconstruct(source,recipes[image]); mission = reconstruct(source,recipes['mission'])
    stage = Path(tempfile.mkdtemp(prefix='.coop-alpha-stage-',dir=target.parent))
    stage_identity = (stage.stat().st_dev,stage.stat().st_ino)
    published = False
    try:
        for rel, size, stamp in entries:
            old = source.joinpath(*relative(rel).parts)
            require(signature(old.lstat()) == stamp, 'Source changed during installation: '+rel)
            destination = stage.joinpath(*relative(rel).parts)
            destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(old,destination,follow_symlinks=False)
            require(hash_file(old) == hash_file(destination) and signature(old.lstat()) == stamp,
                    'Source/copy verification differs: '+rel)
        # Preserve empty source directories too.
        for folder, directories, _ in os.walk(source,followlinks=False):
            checked_path(folder)
            for name in directories:
                old = checked_path(Path(folder)/name)
                (stage/old.relative_to(source)).mkdir(parents=True,exist_ok=True)
        require(inventory(source) == entries, 'Source tree changed during installation')
        control = stage/CONTROL; control.mkdir()
        write_new(control/'original-BOS.exe',original)
        _replace(stage/'BOS.exe',native,sha(original))
        destination = stage.joinpath(*relative(MISSION).parts); destination.parent.mkdir(parents=True,exist_ok=True)
        write_new(destination,mission)
        if dll is not None:write_new(stage/'hp_logger.dll',dll)
        ownership = dict(format=FORMAT,package_id=manifest['package_id'],source_commit=manifest['source_commit'],
                         image=image,state='active',original=manifest['source_executable'],
                         executable=manifest['images'][image]['sha256'],mission=manifest['mission']['sha256'],logger=logger)
        write_new(control/'ownership.json',canonical(ownership))
        require(regular(source/'BOS.exe') == original, 'Original executable changed')
        require(not target.exists(), 'Output appeared before publication')
        publish_directory(stage,target); published = True
        return dict(status='installed',target=str(target),image=image,source_bytes=sum(n for _,n,_ in entries),
                    executable_sha256=sha(native),mission_sha256=sha(mission),original_source_unchanged=True)
    finally:
        if not published and stage.exists():
            require((stage.stat().st_dev,stage.stat().st_ino) == stage_identity, 'Staging directory identity changed')
            remove_tree(stage)


def owned(target_root,package_root):
    target,package = independent(target_root,package_root)
    manifest,recipes = load_package(package)
    ownership = document(regular(target/CONTROL/'ownership.json',32768))
    keys(ownership,('format','package_id','source_commit','image','state','original','executable','mission','logger'))
    require(ownership['format'] == FORMAT and ownership['package_id'] == manifest['package_id']
            and ownership['source_commit'] == manifest['source_commit'] and ownership['image'] in manifest['images']
            and ownership['state'] in ('active','rolled_back') and ownership['original'] == manifest['source_executable']
            and ownership['executable'] == manifest['images'][ownership['image']]['sha256']
            and ownership['mission'] == manifest['mission']['sha256'], 'Unknown or altered ownership record')
    expected_logger=diagnostics_info(package,manifest)[0] if ownership['image']=='instrumented' else None
    require(ownership['logger']==expected_logger,'Unknown logger ownership record')
    backup = regular(target/CONTROL/'original-BOS.exe')
    require((len(backup),sha(backup)) == (ownership['original']['bytes'],ownership['original']['sha256']),
            'Original executable backup differs')
    return target,manifest,ownership,backup


def verify(target_root,package_root):
    target,manifest,ownership,backup = owned(target_root,package_root)
    current = sha(regular(target/'BOS.exe'))
    expected = ownership['executable'] if ownership['state'] == 'active' else sha(backup)
    require(current == expected, 'Installed executable differs')
    mission = target.joinpath(*relative(MISSION).parts)
    if ownership['state'] == 'active':
        require(sha(regular(mission)) == ownership['mission'], 'Installed alpha mission differs')
        if ownership['logger'] is not None:
            require(hash_file(target/'hp_logger.dll')==(ownership['logger']['bytes'],ownership['logger']['sha256']),
                    'Installed diagnostic DLL differs')
    else:
        require(not mission.exists(), 'Unexpected alpha mission after rollback')
    return dict(status='verified',state=ownership['state'],image=ownership['image'],target=str(target),
                executable_sha256=current,limits='Checks alpha-owned files only; user saves/configs may change normally.')


def rollback(target_root,package_root):
    target,manifest,ownership,backup = owned(target_root,package_root)
    current = sha(regular(target/'BOS.exe'))
    if ownership['state']=='rolled_back':
        require(current==sha(backup),'Executable changed after completed rollback')
        return dict(status='already_rolled_back',target=str(target),preserved='Completed rollback does not remove later user files.')
    require(current in (ownership['executable'],sha(backup)), 'Unknown/modified executable; rollback refused')
    mission = target.joinpath(*relative(MISSION).parts)
    if mission.exists():
        require(sha(regular(mission)) == ownership['mission'], 'Unknown/modified mission; rollback refused')
    else:
        checked_path(mission)
    logger=target/'hp_logger.dll'
    if ownership['logger'] is not None:
        checked_path(logger)
        if logger.exists():
            require(hash_file(logger)==(ownership['logger']['bytes'],ownership['logger']['sha256']),
                    'Unknown/modified diagnostic DLL; rollback refused')
    # A repeat or interrupted rollback may already have restored BOS.exe.
    if current != sha(backup):
        _replace(target/'BOS.exe',backup,current)
    if mission.exists():
        require(sha(regular(mission)) == ownership['mission'], 'Mission changed before removal')
        mission.unlink()
    if ownership['logger'] is not None and logger.exists():
        require(hash_file(logger)==(ownership['logger']['bytes'],ownership['logger']['sha256']),
                'Diagnostic DLL changed before removal')
        logger.unlink()
    ownership['state'] = 'rolled_back'
    record = target/CONTROL/'ownership.json'
    _replace(record,canonical(ownership),sha(regular(record,32768)))
    return dict(status='rolled_back',target=str(target),preserved='All saves, configs, other maps, new files and game copy retained.')


def remembered_target(package_root):
    record=document(regular(checked_path(package_root)/'installed-game.json',32768))
    keys(record,('target',));require(type(record['target'])is str,'Installed target path required')
    return checked_path(record['target'])


def remember_target(package_root,target_root):
    path=checked_path(package_root)/'installed-game.json'
    raw=canonical(dict(target=str(checked_path(target_root))))
    if path.exists():
        remembered_target(package_root)
        _replace(path,raw,sha(regular(path,32768)))
    else:write_new(path,raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('install','verify','rollback'))
    parser.add_argument('--source-root',type=Path)
    parser.add_argument('--target-root',type=Path)
    parser.add_argument('--package-root',type=Path,default=Path(__file__).absolute().parent)
    parser.add_argument('--image',default='instrumented')
    parser.add_argument('--interactive',action='store_true',help='Prompt for source and fresh output paths')
    parser.add_argument('--remember-install',action='store_true',help='Save the installed target for the packaged launchers')
    args = parser.parse_args(argv)
    try:
        if args.action == 'install':
            if args.interactive:
                if args.source_root is None:args.source_root=Path(input('Original GOG game folder (absolute path): ').strip().strip('"'))
                if args.target_root is None:args.target_root=Path(input('New co-op game folder (must not exist): ').strip().strip('"'))
            require(args.source_root is not None,'--source-root is required for install')
            require(args.target_root is not None,'--target-root is required for install')
            result = install(args.source_root,args.target_root,args.package_root,args.image)
            if args.remember_install:remember_target(args.package_root,args.target_root)
        else:
            if args.target_root is None:args.target_root=remembered_target(args.package_root)
            if args.action == 'verify': result = verify(args.target_root,args.package_root)
            else: result = rollback(args.target_root,args.package_root)
        print(json.dumps(result,sort_keys=True)); return 0
    except (OSError,ValueError,zipfile.BadZipFile,zlib.error) as error:
        print('Alpha refused: '+str(error),file=sys.stderr); return 1


if __name__ == '__main__':
    raise SystemExit(main())
