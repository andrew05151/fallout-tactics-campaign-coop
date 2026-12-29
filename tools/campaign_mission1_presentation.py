"""Private normal-MP22 Elder presentation/close experiment, with no M2 input.

Composes the accepted seed and terminal handoff. Original maps are untouched.
This admits only the first Elder presentation; general dialogue remains open.
"""
import struct

from tools import campaign_handoff_patch as previous
from tools import campaign_presentation_close_probe as close

RAW_OFFSET, DATA_RAW = 0x51e000, 0x51f000


def transform(raw):
    out=bytearray(previous.transform(raw))
    pe,opt,table=previous.previous._headers(out)
    header=table+9*40
    if (len(out)!=RAW_OFFSET or struct.unpack_from('<H',out,pe+6)[0]!=9
            or out[header:header+80]!=bytes(80)
            or header+80>struct.unpack_from('<I',out,opt+60)[0]):
        raise ValueError('Exact M1 handoff image and two unused headers required')
    machine,symbols=close.code(None,mission1=True)
    if len(machine)>4096:raise ValueError('Finite M1 presentation RX page exceeded')
    _,old=previous.code()
    hooks=((close.previous.GUARD,bytes.fromhex('0f8504010000'),'gate'),
           (close.previous.RETURN,bytes.fromhex('5f5ec20c00'),'returned'),
           (0x4fbf76,b'\xe9'+struct.pack('<i',old['tick']-0x4fbf76-5)+b'\x90','tick'),
           (0x638bb5,bytes.fromhex('e8b6fc0e00'),'provider_poll'),
           (0x4cffd0,bytes.fromhex('568bf18b0d84c38b00'),'done_gate'))
    for at,expected,label in hooks:
        offset=at-0x400000
        if out[offset:offset+len(expected)]!=expected:
            raise ValueError('Exact original M1 presentation hook required')
        opcode=b'\xe8' if label=='provider_poll' else b'\xe9'
        out[offset:offset+len(expected)]=opcode+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(len(expected)-5)
    out+=machine+bytes(4096-len(machine))+bytes(4096)
    for i,name,size,address,raw_at,flags in (
            (0,b'.stui',len(machine),close.ADDRESS,RAW_OFFSET,0x60000020),
            (1,b'.stdata',4096,close.DATA,DATA_RAW,0xc0000040)):
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,size,address-0x400000,
                         4096,raw_at,0,0,0,0,flags)
    struct.pack_into('<H',out,pe+6,11)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',out,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+8,struct.unpack_from('<I',out,opt+8)[0]+4096)
    struct.pack_into('<I',out,opt+56,close.DATA-0x400000+4096)
    return bytes(out)
