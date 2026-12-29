"""Compose existing authenticated assignment with the natural Recruits lease.

Diagnostic only. The native speech/Recruits lifecycle supplies the common held
boundary; the protocol still authenticates members and the backend still checks
the current one-to-six union, idle orders, FX and preserved character fields.
No recruitment, dismissal, new save format or automatic publication authority.
Both native views must be observed ready before diagnostic assignment input.
Early remote close/open or membership loss may require full exit; this component
does not yet implement remote UI readiness discovery or pending recovery.
"""
import re
import struct

from tools import campaign_recruits_natural as natural
from tools import campaign_recruits_assignment_ui as ui
from tools.campaign_freeport_debrief_patch import assemble

pe=natural.pe
protocol=ui.protocol
action=ui.action
view=ui.view
SOURCE_SHA='cbb62cf2cd43a2d5e5dd47f31701bb22fa50d69026f13a34f9e933cfeeedd5df'
WIRE,ACTION,UI=0x15e3000,0x15e4000,0x15e5000
MAPPING=((protocol.ADDRESS,WIRE),(action.ADDRESS,ACTION),(ui.ADDRESS,UI))


def relocate(value):
    for old,new in MAPPING:
        if old<=value<old+4096:return new+value-old
    return value


def source_at(text):
    """Relocate only the three bounded RX pages; retain RW and native targets."""
    def number(match):
        token=match.group();value=int(token,16 if token.lower().startswith('0x')else 10)
        changed=relocate(value)
        return hex(changed)if changed!=value else token
    result=[]
    for line in text.splitlines(keepends=True):
        parts=re.split(r'("(?:[^"\\]|\\.)*"|#[^\n]*)',line)
        for i in range(0,len(parts),2):
            parts[i]=re.sub(r'(?<![\w.])(?:0[xX][0-9a-fA-F]+|[0-9]+)(?!\w)',number,parts[i])
        result.append(''.join(parts))
    return ''.join(result)


def predecessor(raw,at,size,opcode):
    # All native hook RVAs in this exact parent have identity file mapping.
    i=at-pe.BASE
    if raw[i]!=opcode or raw[i+5:i+size]!=b'\x90'*(size-5):
        raise ValueError('Exact current whole-instruction hook required')
    return at+5+struct.unpack_from('<i',raw,i+1)[0]


def lifecycle(raw):
    """Recover and reproduce the complete current view/lifecycle emitters."""
    section=next(s for s in pe.sections(raw)if s.address==view.ADDRESS)
    probe=view.code(0x180000,survivor_view=True)[1]
    pos=section.raw+probe['tick_original']-view.ADDRESS
    if raw[pos:pos+2]!=b'\x9d\xe9':raise ValueError('Inherited view tick chain required')
    old_tick=probe['tick_original']+6+struct.unpack_from('<i',raw,pos+2)[0]
    machine,h=view.code(old_tick,survivor_view=True)
    if raw[section.raw:section.raw+4096]!=machine+bytes(4096-len(machine)):
        raise ValueError('Exact existing survivor view required')
    args=(h['request'],0x4d5d60,h['destroy_done'])
    readable=view.cache.code()[1]['readable']
    _,probe=natural.code(*args,0x180000,h['scope'],readable)
    last=pe.sections(raw)[-1]
    at=probe['tick_original'];pos=last.raw+at-last.address
    if raw[pos:pos+3]!=b'\x61\x9d\xe9':raise ValueError('Natural tick predecessor required')
    current_tick=at+7+struct.unpack_from('<i',raw,pos+3)[0]
    machine,n=natural.code(*args,current_tick,h['scope'],readable)
    offset=last.raw+natural.ADDRESS-last.address
    if raw[offset:offset+4096]!=machine+bytes(4096-len(machine)):
        raise ValueError('Exact existing natural lifecycle required')
    return n


def parts(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact accepted natural Recruits parent required')
    n=lifecycle(raw)
    targets={name:predecessor(raw,at,size,op)for name,at,size,op in (
        ('receive',protocol.RECEIVE,7,0xe9),('callback',protocol.CALLBACK,12,0xe9),
        ('server',protocol.SERVER_CHAT,5,0xe8),('selector',action.SELECTOR_CALL,5,0xe8),
        ('construct',ui.CONSTRUCT,5,0xe8),('profile',0x4d5f60,6,0xe9),
        ('destroy',natural.DESTROY,6,0xe9),('tick',view.TICK,6,0xe9))}
    if (targets['construct']!=n['constructed']or targets['destroy']!=n['destroy']
            or targets['tick']!=n['tick']):
        raise ValueError('Existing natural lifecycle must remain in every chain')
    if raw[ui.MODE-pe.BASE:ui.MODE-pe.BASE+7]!=ui.MODE_BYTES:
        raise ValueError('Exact complete native mode prologue required')
    with pe.capture()as emitted:
        _,ph=protocol.code(targets['receive'],0,old_callback=targets['callback'],old_server=targets['server'])
        controls,uh=ui.code(targets['profile'],targets['destroy'],targets['tick'],
            ph['scope'],ph['available'],ph['begin'],natural_active=n['active'],
            old_construct=targets['construct'])
        wire,actual=protocol.code(targets['receive'],uh['seam'],
            old_callback=targets['callback'],old_server=targets['server'])
        if ph!=actual:raise ValueError('Protocol symbols moved with seam target')
        backend,ah=action.code(targets['selector'])
    bodies=[];labels={};sources=[]
    for name,at,body,symbols in (('protocol',protocol.ADDRESS,wire,ph),
            ('action',action.ADDRESS,backend,ah),('ui',ui.ADDRESS,controls,uh)):
        matches=[s for s in emitted if s.address==at and s.machine==body]
        if len(matches)!=1:raise ValueError('One exact emitted assignment helper source required')
        source=source_at(matches[0].text)
        machine,h=assemble(source,relocate(at),matches[0].entry)
        expected={key:relocate(value)for key,value in symbols.items()}
        # Absolute .equ symbols are retained alongside code labels by nm.
        if h!=expected or len(machine)!=len(body)or len(machine)>4096:
            raise ValueError('Relocated helper must retain every symbol and instruction extent')
        bodies.append(machine+bytes(4096-len(machine)));labels[name]=h
        sources.append(dict(name=name,address=relocate(at),bytes=len(machine),
            source_sha256=pe.sha(source.encode()),machine_sha256=pe.sha(machine)))
    ph,ah,uh=(labels[x]for x in ('protocol','action','ui'))
    hooks=[dict(address=at,bytes=size,router=target,opcode=op,label='natural_assignment_'+label)
        for at,size,target,op,label in (
            (protocol.CALLBACK,12,ph['callback'],0xe9,'callback'),
            (protocol.RECEIVE,7,ph['receive'],0xe9,'receive'),
            (protocol.SERVER_CHAT,5,ph['server_chat'],0xe8,'server'),
            (action.SELECTOR_CALL,5,ah['selector'],0xe8,'selector'),
            (ui.CONSTRUCT,5,uh['constructed'],0xe8,'constructed'),
            (0x4d5f60,6,uh['profile'],0xe9,'profile'),
            (natural.DESTROY,6,uh['destroy'],0xe9,'destroy'),
            (view.TICK,6,uh['tick'],0xe9,'tick'),
            (ui.MODE,7,uh['close_guard'],0xe9,'close_guard'))]
    return b''.join(bodies),dict(targets=targets,labels=labels,natural=n,sources=sources),hooks


def transform(raw):
    body,report,hooks=parts(raw)
    sections=pe.sections(raw);last=sections[-1]
    state=next(s for s in sections if s.address==view.DATA)
    _,opt,table=pe.pe._headers(raw)
    if (last.name!='.rtfp'or last.flags!=0x60000020 or last.size!=last.raw_size
            or last.address+last.size!=WIRE or last.raw+last.raw_size!=len(raw)
            or state.flags!=0xc0000040 or state.size!=4096 or state.raw_size!=4096
            or min(s.address for s in sections if s.address>state.address)!=0xd1a000
            or struct.unpack_from('<I',raw,opt+56)[0]!=WIRE-pe.BASE):
        raise ValueError('Exact RX tail and unmapped seven-page RW reserve required')
    out=bytearray(raw);out+=body
    header=table+(len(sections)-1)*40
    for field in (8,16):struct.pack_into('<I',out,header+field,last.size+len(body))
    # Loader zero-fills the existing RW section's virtual extension. Raw bytes,
    # every existing section/file offset and natural M state remain unchanged.
    index=sections.index(state)
    struct.pack_into('<I',out,table+index*40+8,0x8000)
    struct.pack_into('<I',out,opt+4,struct.unpack_from('<I',raw,opt+4)[0]+len(body))
    struct.pack_into('<I',out,opt+56,UI-pe.BASE+4096)
    for hook in hooks:
        at,size=hook['address'],hook['bytes'];i=at-pe.BASE
        hook['previous_bytes']=raw[i:i+size].hex()
        out[i:i+size]=bytes([hook['opcode']])+struct.pack('<i',hook['router']-at-5)+b'\x90'*(size-5)
    return bytes(out),dict(report,parent_sha256=pe.sha(raw),executable_sha256=pe.sha(out),
        hooks=hooks,limits='Diagnostic natural assignment; native changed-owner Save/cold-load/next-mission '
        'acceptance remains required. Observe both views ready before diagnostic input; '
        'early peer close/open or membership loss may require exit. No automatic paired '
        'opening, actual reserve recruitment or dismissal.'),hooks
