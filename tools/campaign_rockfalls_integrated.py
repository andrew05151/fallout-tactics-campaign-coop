"""Finite M3 shared story plus original both-Done/native terminal export.

Use the existing ending helpers for the same original party and map. No second
copy of context scratch, new transport or mid-mission ownership transfer. Native
Mission03 ending/export and automatic publication require separate evidence.
"""
from functools import lru_cache
import struct
from tools import campaign_freeport_handoff_patch as ending
from tools import campaign_rockfalls_presentation as story


def binding(spec):
    story.validate(spec)
    _,_,helpers=ending.previous.code(spec,True,context='rockfalls')
    _,symbols=ending.code(spec,context='rockfalls')
    return dict(helpers=helpers,tick=symbols['tick'],q=ending.previous.DATA,
                client_slot=story.loader.STATUS+20,npc=(553,14,23),
                actors=tuple((a[2]<<16,a[3])for a in spec.actors))


@lru_cache(maxsize=2)
def code(spec):
    machine,symbols=story.emitter.assemble(story.assembly(spec,binding_override=binding(spec)),
                                        story.ADDRESS,'gate')
    if len(machine)>4096:raise ValueError('Finite integrated M3 story page exceeded')
    return machine,symbols


def transform(raw,*,profile):
    out=bytearray(ending.transform(raw,profile=profile,context='rockfalls'))
    pe,opt,table=story.original._headers(out);count=struct.unpack_from('<H',out,pe+6)[0]
    header=table+count*40
    if (count!=13 or len(out)!=0x522000 or out[header:header+80]!=bytes(80) or
            header+80>struct.unpack_from('<I',out,opt+60)[0]):
        raise ValueError('Exact M3 native terminal image and two spare headers required')
    machine,symbols=code(profile);_,old=ending.code(profile,context='rockfalls')
    for at,expected,label in story.HOOKS:
        if label=='tick':
            expected=b'\xe9'+struct.pack('<i',old['tick']-at-5)+b'\x90'
        offset=at-0x400000
        if out[offset:offset+len(expected)]!=expected:
            raise ValueError('Exact native M3 story/terminal hook required: '+label)
        opcode=b'\xe8'if label=='provider_poll'else b'\xe9'
        out[offset:offset+len(expected)]=opcode+struct.pack('<i',symbols[label]-at-5)+b'\x90'*(len(expected)-5)
    out+=machine+bytes(4096-len(machine))+bytes(4096)
    for i,name,size,address,raw_at,flags in (
            (0,b'.m3story',len(machine),story.ADDRESS,0x522000,0x60000020),
            (1,b'.m3data',4096,story.DATA,0x523000,0xc0000040)):
        struct.pack_into('<8sIIIIIIHHI',out,header+i*40,name,size,address-0x400000,
                         4096,raw_at,0,0,0,0,flags)
    struct.pack_into('<H',out,pe+6,count+2)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',out,opt+4)[0]+4096)
    struct.pack_into('<I',out,opt+8,struct.unpack_from('<I',out,opt+8)[0]+4096)
    struct.pack_into('<I',out,opt+56,story.DATA-0x400000+4096)
    return bytes(out)
