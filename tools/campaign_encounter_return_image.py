"""Compose an offline original landscape encounter return candidate."""

import struct

from tools import campaign_encounter_exit as exit_gate
from tools import campaign_encounter_return_poll as coordinator
from tools import campaign_encounter_return_signal as signal
from tools import campaign_session_lifecycle as lifecycle
from tools import campaign_unified_sources as pe


PARENT_SHA = '79ba51c18180fb5f87c22c09ac5bbf9cc52a8a8047cef08a31cb35a8bd8e3aed'
ADDRESS, SIZE = 0x1617000, 0x5000
# Existing .btermst zero-filled extension, above all of its two raw pages.
STATE = 0x15a8000
TRANSPORT, BOUNDARY, COORDINATOR, RECOVERY, PHASE = (
    STATE + offset for offset in (0, 0x500, 0x540, 0x580, 0x5c0))
ACTIVE_MAP = 0x15dd533

ROUTES = (
    ('step', exit_gate.STEP_SITE, exit_gate.STEP_BYTES, 0xe9),
    ('tick', exit_gate.TICK_SITE, bytes.fromhex('e92148110190'), 0xe9),
    ('physical_exit', exit_gate.SITE, bytes.fromhex('e955a9190190'), 0xe9),
    ('receive', 0x632ed0, bytes.fromhex('e9a736fc0090'), 0xe9),
    ('server_chat', 0x63dc39, bytes.fromhex('e8cb89fb00'), 0xe8),
    ('callback', 0x75a49f, bytes.fromhex('e9b8bfe90090909090909090'), 0xe9),
    ('handoff', 0x6a243e, bytes.fromhex('e9bdabf300'), 0xe9),
    ('ending', 0x6a3040, bytes.fromhex('e954a4f30090'), 0xe9),
    ('selector', 0x685858, bytes.fromhex('e8baedf500'), 0xe8),
)


def compose(*, defeat_guard=None):
    """Build disjoint helper ranges and report the emitted callable symbols."""
    helpers = []

    def emit(offset, size, build, **args):
        address = ADDRESS + offset
        machine, labels, *_ = build(address, **args)
        if not 0 < len(machine) <= size:
            raise ValueError(f'Encounter return helper exceeds reserved range at {address:#x}')
        if helpers and offset < helpers[-1][0]+len(helpers[-1][1]):
            raise ValueError('Encounter return helpers overlap')
        helpers.append((offset,machine,labels))
        return labels

    members = emit(0,0x300,exit_gate.members_code)['paired_members']
    scope = emit(0x300,0x400,signal.scope_code,data=TRANSPORT,members=members)['scope']
    framing = emit(0x700,0x200,signal.code,payload=TRANSPORT+512)
    # Forward bindings use the fixed starts or symbol layouts emitted below.
    transport_address = ADDRESS+0x1000
    transport, trans = signal.transport_code(transport_address, data=TRANSPORT,
        framing=framing, scope=scope, prior_receive=0x15f657c, prior_server=0x15f6609,
        prior_callback=0x15f645c)
    poll_address = ADDRESS+0x2600
    recovery_address = ADDRESS+0x2100
    # `physical_exit`, `step`, `arm`, `preflight` and `poll` are exact helper
    # entries. Their later internal symbols come from the actual assembler.
    physical = emit(0x900,0x300,exit_gate.code,preflight=recovery_address)
    boundary = emit(0xc00,0x400,exit_gate.boundary_code,state=BOUNDARY,
        placement=physical['local_placement'],members=members,poll=poll_address,
        prior_tick=0x161079c,mailbox=TRANSPORT+136,rollback=COORDINATOR+20,
        defeat_guard=defeat_guard)
    emit(0x1000,0x1000,lambda _: (transport,trans))
    preflight = emit(0x2000,0x100,coordinator.preflight_code)['preflight']
    recovery = emit(0x2100,0x340,coordinator.recovery_code,data=RECOVERY,
        boundary=BOUNDARY,coordinator=COORDINATOR,permission=boundary['permission'])
    notify = emit(0x2440,0x1c0,coordinator.notify_code,boundary=BOUNDARY,
        transport=TRANSPORT,send=trans['send'])['notify']
    poll = emit(0x2600,0xa00,coordinator.code,data=COORDINATOR,boundary=BOUNDARY,
        transport=TRANSPORT,scope=scope,validate=framing['validate'],send=trans['send'],
        preflight=preflight)
    if recovery['arm'] != recovery_address or poll['poll'] != poll_address:
        raise ValueError('Encounter return forward bindings moved')
    previous = dict(handoff=0x15dd000,writer=0x15a03a5,ending=0x15dd499,
                    selector=0x15e4617,active_map=ACTIVE_MAP)
    terminal = emit(0x3000,0x2000,exit_gate.handoff_code,phase=PHASE,
        placement=physical['local_placement'],members=members,permission=recovery['qualified'],
        reject=recovery['reject'],previous=previous,notify=notify)
    page = bytearray(SIZE)
    for offset,machine,_ in helpers:
        page[offset:offset+len(machine)] = machine
    return bytes(page), physical | boundary | trans | terminal, helpers


def overlay(raw):
    """Verify the exact parent and emit an uninstalled private test image."""
    if pe.sha(raw) != PARENT_SHA:
        raise ValueError('Exact reviewed eight-frame encounter parent required')
    _, optional, table = pe.pe._headers(raw)
    sections = pe.sections(raw)
    last = sections[-1]
    if (last.name != '.rtfp' or last.flags != 0x60000020 or last.raw_size != last.size
            or last.address+last.size != ADDRESS or last.raw+last.raw_size != len(raw)
            or pe.BASE+struct.unpack_from('<I',raw,optional+56)[0] != ADDRESS):
        raise ValueError('Exact original extension allocation required')
    state = next(s for s in sections if s.name == '.btermst')
    if (state.flags != 0xc0000040 or STATE < state.address+state.raw_size
            or STATE+4096 > state.address+state.size or TRANSPORT+signal.STATE_BYTES != BOUNDARY
            or PHASE+4 > STATE+4096):
        raise ValueError('Zero-filled encounter return state required')

    page,symbols,helpers = compose()
    output = bytearray(raw)
    hooks = []

    def hook(name, address, expected, opcode):
        size = len(expected)
        at = lifecycle.offset(raw,address,size)
        if raw[at:at+size] != expected:
            raise ValueError('Exact previous encounter return route required for '+name)
        target = symbols[name]
        output[at:at+size] = (bytes([opcode])+struct.pack('<i',target-address-5)
                              +b'\x90'*(size-5))
        hooks.append(dict(name=name, address=address, size=size, before=expected.hex(), router=target))

    for name,address,expected,opcode in ROUTES:
        hook(name,address,expected,opcode)
    callers = []
    for section in sections:
        if section.flags != 0x60000020:
            continue
        machine = raw[section.raw:section.raw+section.raw_size]
        at = machine.find(b'\xe8')
        while 0 <= at < len(machine)-4:
            site = section.address+at
            expected = b'\xe8'+struct.pack('<i',ACTIVE_MAP-site-5)
            if machine[at:at+5] == expected:
                callers.append((site,expected))
            at = machine.find(b'\xe8',at+1)
    if len(callers) != 3:
        raise ValueError('Exact three original map lifetime callers required')
    for site,expected in callers:
        hook('active_map',site,expected,0xe8)

    output += page
    header = table+(len(sections)-1)*40
    for field in (8,16):
        struct.pack_into('<I',output,header+field,last.size+SIZE)
    for field in (4,56):
        start = struct.unpack_from('<I',raw,optional+field)[0]
        struct.pack_into('<I',output,optional+field,start+SIZE)
    result = bytes(output)
    pe.sections(result)
    report = dict(parent_sha256=PARENT_SHA, image_sha256=pe.sha(result), hooks=hooks,
        state=STATE, transport=TRANSPORT, boundary=BOUNDARY, coordinator=COORDINATOR,
        recovery=RECOVERY, phase=PHASE, symbols=symbols, helpers=[dict(
            address=ADDRESS+offset, size=len(machine), sha256=pe.sha(machine), symbols=labels)
            for offset,machine,labels in helpers])
    return result,report
