"""Private M1 campaign image: original story, squad sharing and save observation.

The accepted Horus/Elder/Shaman story page stays exact. One RX page contains the
existing transfer routine and original-writer result observer; writable state
stays in their existing RW pages. This changes no mission/balance data by itself.
"""
from functools import lru_cache
import struct
from tools import campaign_horus_shared_presentation as story
from tools import campaign_friendly_transfer as transfer
from tools import campaign_checkpoint_patch as writer

ADDRESS,RAW_OFFSET=0x946000,0x520000
DATA=story.DATA


def assembly():
    source=transfer.assembly()
    start='\ntransfer_gate:\n';end='\n.org 0xe00'
    if source.count(start)!=1 or source.count(end)!=1:raise ValueError('Exact accepted M1 transfer body required')
    extra=source[source.index(start):source.index(end)]
    observer=writer.ASM
    prefix='.intel_syntax noprefix\n.section .text,"ax"\n.global save_result\n'
    if not observer.startswith(prefix):raise ValueError('Exact accepted native writer observer required')
    return f'.intel_syntax noprefix\n.section .text,"ax"\n.equ D,{DATA:#x}\n.global transfer_gate\n'+extra+'\n.org 0x200\n'+observer[len(prefix):]


@lru_cache(maxsize=1)
def code():
    result=story.previous.previous.close.previous.previous.previous.assemble(assembly(),ADDRESS,'transfer_gate')
    if len(result[0])>4096:raise ValueError('Finite combined RX page exceeded')
    return result


def transform(raw):
    out=bytearray(story.transform(raw));machine,symbols=code()
    pe,opt,table=story.previous.previous.image_previous.previous.previous._headers(out)
    count=struct.unpack_from('<H',out,pe+6)[0];header=table+count*40
    if (count!=11 or len(out)!=RAW_OFFSET or out[header:header+40]!=bytes(40)
            or header+40>struct.unpack_from('<I',out,opt+60)[0]
            or struct.unpack_from('<I',out,opt+56)[0]!=ADDRESS-0x400000):
        raise ValueError('Exact accepted story image layout and spare header required')
    for at,expected,label,opcode in ((transfer.HOOK,transfer.DISPLACED,'transfer_gate',b'\xe9'),
                                    (writer.HOOK,writer.DISPLACED,'save_result',b'\xe8')):
        offset=at-0x400000
        if out[offset:offset+len(expected)]!=expected:raise ValueError('Exact native transfer/save site required')
        out[offset:offset+len(expected)]=opcode+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(len(expected)-5)
    out+=machine+bytes(4096-len(machine))
    struct.pack_into('<8sIIIIIIHHI',out,header,b'.m1coop',len(machine),ADDRESS-0x400000,
                     4096,RAW_OFFSET,0,0,0,0,0x60000020)
    struct.pack_into('<H',out,pe+6,count+1)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',out,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+56,ADDRESS-0x400000+4096)
    # Existing dbsync RW section already covers the save-observer status.
    if struct.unpack_from('<I',out,table+6*40+8)[0]<writer.STATUS-0x91f000+8:
        raise ValueError('Existing RW observer state must remain mapped')
    return bytes(out)
