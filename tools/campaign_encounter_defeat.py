"""Compose the shared defeat and progression guards for a private native trial."""

import struct

from tools import campaign_encounter_return_image as travel
from tools import campaign_pe_layout as layout
from tools import campaign_runtime_rockfalls_terminal as terminal
from tools import campaign_session_lifecycle as lifecycle
from tools import campaign_unified_sources as pe
from tools import campaign_warrior_condition as warrior
from tools.campaign_freeport_debrief_patch import assemble


PARENT_SHA = warrior.IMAGE_SHA
IMAGE_SHA = 'e022b913f709405985615c63a43f75b7a4323df15d929908d1b9fcbd07a8900d'
ADDRESS = 0x161e000
SIZE = 0x3000
COMMITTED = ADDRESS + 0x2000
BOUNDARY = ADDRESS + 0x2200
ENDING = ADDRESS + 0x2700
STORY_READY = 0x15ddaf8
STORY_READY_BYTES = bytes.fromhex('833dc06fc40001')
TERMINAL_PREDECESSORS = (0x15ce850,0x15c2986,0x15c2a35,0x15c2c39)
ROUND_PREDECESSOR = 0x15c2000
RETURN_PLACEMENT = 0x1617969
RETURN_PRIOR_TICK = 0x161079c


def _jump(site, target, size):
    return b'\xe9'+struct.pack('<i',target-site-5)+b'\x90'*(size-5)


def _story_gate(defeat_guard):
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global story_gate
story_gate:
 call {defeat_guard:#x}
 test eax,eax
 jnz defeated
 .byte {','.join(map(str,STORY_READY_BYTES))}
 jmp {STORY_READY+len(STORY_READY_BYTES):#x}
defeated:
 xor eax,eax
 ret
''',ENDING,'story_gate')[0]


def _return_boundary(address, defeat_guard=None):
    return travel.exit_gate.boundary_code(address,state=travel.BOUNDARY,
        placement=RETURN_PLACEMENT,members=travel.ADDRESS,poll=travel.ADDRESS+0x2600,
        prior_tick=RETURN_PRIOR_TICK,mailbox=travel.TRANSPORT+136,rollback=travel.COORDINATOR+20,
        defeat_guard=defeat_guard)


def overlay(raw):
    """Pin the reviewed Warrior parent and add only fresh bounded RX code."""
    if pe.sha(raw)!=PARENT_SHA:
        raise ValueError('Exact reviewed Warrior test predecessor required')
    meta=layout.inspect(raw)
    last=meta['sections'][-1]
    if (last['name']!='.rtfp' or last['flags']!=0x60000020
            or last['raw_size']!=last['virtual_size'] or last['raw']+last['raw_size']!=len(raw)
            or 0x400000+meta['size_of_image']!=ADDRESS
            or 0x400000+last['rva']+last['raw_size']!=ADDRESS):
        raise ValueError('Exact executable native defeat tail required')

    old,old_labels,_=terminal.code(*TERMINAL_PREDECESSORS)
    original_boundary=travel.ADDRESS+0xc00
    old_boundary,old_boundary_labels=_return_boundary(original_boundary)
    offset=lifecycle.offset

    def require_bytes(address, expected):
        at=offset(raw,address,len(expected))
        if raw[at:at+len(expected)]!=expected:
            raise ValueError(f'Exact native defeat predecessor required at {address:#x}')
        return at

    require_bytes(terminal.ADDRESS,old)
    require_bytes(original_boundary,old_boundary)
    require_bytes(0x15dd025,b'\xe8'+struct.pack('<i',STORY_READY-0x15dd02a))
    current=bytearray(raw)
    page=bytearray(SIZE)
    hooks=[]

    def replace(site, expected, revised, label, target):
        if len(expected)!=len(revised):
            raise ValueError('Native hook must fit its existing span')
        at=require_bytes(site,expected)
        current[at:at+len(revised)]=revised
        hooks.append(dict(address=site,size=len(expected),before=expected.hex(),
                          label=label,router=target))

    def route(site, expected, label, target):
        replace(site,expected,_jump(site,target,len(expected)),label,target)

    def emit(address, machine, limit):
        if not 0<len(machine)<=limit-address or limit>ADDRESS+SIZE:
            raise ValueError(f'Bounded native defeat helper required at {address:#x}')
        page[address-ADDRESS:address-ADDRESS+len(machine)]=machine

    guard,guards=terminal.committed_progress_code(COMMITTED,boundary=travel.BOUNDARY,
                                                  handoff=travel.signal.handoff.DATA)
    relay,labels,_=terminal.code(*TERMINAL_PREDECESSORS,encounters=True,address=ADDRESS,
                                committed_guard=guards['committed_progress'])
    emit(ADDRESS,relay,COMMITTED)
    emit(COMMITTED,guard,BOUNDARY)
    for label,size in (('tick',10),('receive',7),('server_chat',7),('callback',13)):
        site=old_labels[label]
        start=site-terminal.ADDRESS
        route(site,old[start:start+size],label,labels[label])
    before,_,_=terminal.dispatch(terminal.ROUND_DISPATCH,old_labels['round'],
                                 ROUND_PREDECESSOR,0xd02000)
    after,_,_=terminal.dispatch(terminal.ROUND_DISPATCH,labels['round'],
                                ROUND_PREDECESSOR,0xd02000,encounters=True)
    replace(terminal.ROUND_DISPATCH,before.ljust(64,b'\0'),after.ljust(64,b'\0'),
            'round',labels['round'])

    boundary,boundary_labels=_return_boundary(BOUNDARY,labels['blocks_progress'])
    emit(BOUNDARY,boundary,ENDING)
    for label in ('step','tick'):
        site=old_boundary_labels[label]
        start=site-original_boundary
        route(site,old_boundary[start:start+7],'exit_'+label,boundary_labels[label])
    emit(ENDING,_story_gate(labels['blocks_progress']),ADDRESS+SIZE)
    route(STORY_READY,STORY_READY_BYTES,'story_success',ENDING)

    current+=page
    opt=struct.unpack_from('<I',raw,60)[0]+24
    for field in (8,16):
        struct.pack_into('<I',current,last['header']+field,last['raw_size']+SIZE)
    for field in (4,56):
        at=opt+field
        struct.pack_into('<I',current,at,struct.unpack_from('<I',raw,at)[0]+SIZE)
    current=bytes(current)
    layout.inspect(current)
    if pe.sha(current)!=IMAGE_SHA:
        raise ValueError('Exact native defeat trial image required')
    return current,dict(parent_sha256=PARENT_SHA,image_sha256=pe.sha(current),
        hooks=hooks,relay=labels,return_boundary=boundary_labels)
