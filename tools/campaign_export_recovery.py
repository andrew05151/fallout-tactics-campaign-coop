"""Create-only, byte-verified preservation of the native campaign cache.

A backup is evidence, never a synthesized save or an automatic Load candidate.
Prelaunch preservation runs before the native game can clear $$current$$ and
fails closed on IO/identity errors. Successful campaign publication stays separate.
"""
import json
import os
from pathlib import Path
import tempfile
import struct

from tools import campaign_alpha4_progression as progression
from tools import campaign_checkpoint as c
from tools.campaign_load_payload import MAX_PACKAGE

NAMES=('save.cam','mission01.sav','bunker01.sav','mission02.sav','mission03.sav',
       *progression.BUNKER_CACHES[1:],*(m.cache for m in progression.MISSIONS[3:]if m.supported))
MAX_TOTAL_BYTES=10*1024*1024      # unchanged: a Bunker cache is far below the existing per-set budget


def preserve(source,root,*,reason):
    source=Path(source).absolute();root=Path(root).absolute()
    if source.is_symlink():raise ValueError('Native cache directory symlink refused')
    if not source.exists():return dict(status='no-native-cache')
    c.directory(source)
    if root==source or root in source.parents or source in root.parents:
        raise ValueError('Separate immutable recovery storage required')
    files={};signatures={};remaining=MAX_TOTAL_BYTES
    for name in NAMES:
        path=source/name
        if not path.exists()and not path.is_symlink():continue
        files[name],signatures[name]=c.read(path,min(remaining,MAX_PACKAGE))
        remaining-=len(files[name])
    if not files:return dict(status='no-native-cache')
    # Each member must still be the exact regular-file generation read above.
    for name,raw in files.items():
        again,signature=c.read(source/name,len(raw))
        if again!=raw or signature!=signatures[name]:
            raise ValueError('Native cache changed during recovery preservation')
    identities={name:dict(sha256=c.sha(raw),bytes=len(raw))for name,raw in files.items()}
    identity=c.sha(c.encoded(identities));name='native-cache-'+identity
    c.directory(root,create=True);target=root/name
    manifest=dict(schema='fot-native-cache-recovery-1',identity=identity,files=identities,
        limits='Unchanged native cache backup; not a selectable save, mission completion or Load acceptance.')
    if target.exists():
        c.directory(target)
        if c.read(target/'manifest.json')[0]!=c.encoded(manifest):
            raise ValueError('Existing recovery identity differs')
    else:
        with tempfile.TemporaryDirectory(prefix='.native-cache-',dir=root)as temporary:
            stage=Path(temporary)/name;stage.mkdir()
            for member,raw in files.items():c.write(stage/member,raw)
            c.write(stage/'manifest.json',c.encoded(manifest));c.sync_directory(stage)
            # No destination replacement: an identical concurrent recovery is
            # verified below; a nonempty existing directory cannot be replaced.
            try:os.rename(stage,target)
            except FileExistsError:pass
        c.sync_directory(root)
    for member,raw in files.items():
        if c.read(target/member,len(raw))[0]!=raw:
            raise ValueError('Native recovery backup verification failed')
    if c.read(target/'manifest.json')[0]!=c.encoded(manifest):
        raise ValueError('Native recovery manifest verification failed')
    return dict(status='preserved-native-cache',path=str(target),identity=identity,
                reason=reason,files=identities,limits=manifest['limits'])


def acknowledge(app,episode,world):
    """Publish only a local native-cache-preserved receipt; grants no Load."""
    from tools import campaign_load_host as host
    pid=episode.get('native_pid');serial=episode.get('episode')
    if any(type(v)is not int or not 0<v<=0xffffffff for v in(pid,serial,world)):
        raise ValueError('Actual process/episode/World required for recovery acknowledgment')
    raw=struct.pack('<5I',0x50584541,1,pid,serial,world)
    host._directory(Path(app),'core/user/alpha02-load',create=True)
    host._replace(Path(app),'core/user/alpha02-load/session-export-preserved.bin',raw)
    return dict(native_pid=pid,episode=serial,world=world)
