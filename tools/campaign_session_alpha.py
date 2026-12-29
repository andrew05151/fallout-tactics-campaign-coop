"""WinPE4 current-session campaign candidate; native release acceptance is separate."""
import hashlib
import json
from pathlib import Path
from tools import campaign_terminal_alpha as terminal
from tools import campaign_session_lifecycle as lifecycle

SOURCE_SHA=terminal.SOURCE_SHA
IMAGE_SHA=lifecycle.IMAGE_SHA
DATA=terminal.DATA
ADDRESS=lifecycle.ADDRESS
# These are immutable inherited callbacks, not generated at runtime. The
# offline build checks their assembler symbols; Windows needs no GNU toolchain.
SESSION_HOOKS=((0xd0d2dc,5),(0xd0d30c,10),(0xd0d362,5))
HOOKS=terminal.HOOKS+SESSION_HOOKS


def source_identity():
    files={Path(module.__file__).name:hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
           for module in(terminal,lifecycle)}
    files['terminal_identity']=terminal.source_identity()
    files[Path(__file__).name]=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    return hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def transform(raw):
    generated=lifecycle.flow.code()[1]
    if SESSION_HOOKS!=tuple((generated[name],size)for name,size in
            (('new_game',5),('join_game',10),('load_game',5))):
        raise ValueError('Pinned inherited callback spans differ')
    parent,before=terminal.transform(raw)
    image,after=lifecycle.transform(parent)
    if hashlib.sha256(image).hexdigest()!=IMAGE_SHA:raise ValueError('Exact session candidate differs')
    return image,dict(image_sha256=IMAGE_SHA,terminal=before,session=after,source_identity=source_identity(),
                     limits='Independent Sol/Claude and repeated native session acceptance pending.')
