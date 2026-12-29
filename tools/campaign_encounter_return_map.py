"""Carry an original encounter export into the existing map departure guard."""

import struct

from tools import campaign_bunker_handoff as terminal
from tools import campaign_bunker_mission_resume as resume
from tools import campaign_checkpoint as checkpoint
from tools import campaign_encounter_admission as admission
from tools import campaign_encounter_return_image as image
from tools import campaign_encounter_return_signal as signal
from tools import campaign_freeport_departure as departure
from tools import campaign_pe_layout as layout
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble
from tools.mission_random_encounter_continuation import _authored_history


SELECT, SELECT_BYTES = 0x160d047, bytes.fromhex('833d0020d000010f8404040000')
COUNT, COUNT_BYTES = 0x160d6d6, bytes.fromhex('a118305a01')
RESUME = 0x15b402c
RESUME_BYTES = bytes.fromhex('833d00115801000f851d040000833d00809400010f8510040000833d0020d000010f8503040000')
REARM, REARM_BYTES = 0x15b4188, bytes.fromhex('ff0504115801c705001158010a000000')
PARENT_SHA = 'eaed20cad89ebc6b46045b0cb66d1cf730bd1543c4f1af7fe4f4ade12693590f'
IMAGE_SHA = 'dd1bc143fd1801c65aef7f1f767419fa05ff8c11900a18d6e38e4f39fbe1c89b'
ADDRESS = image.ADDRESS + image.SIZE


def supports_receipt(image_sha):
    """Return profiles with the same qualified native return data layout."""
    return image_sha in checkpoint.ENCOUNTER_RETURN_IMAGES


def snapshot(memory, *, phase, boundary, transport):
    """Read only private native departure evidence from the owned process."""
    if memory.u32(admission.WORLD_CONTEXT) != admission.CONTEXT:
        return None
    d = memory.read(boundary,32)
    t = memory.read(transport,176)
    p = memory.u32(phase)
    stage, world, game, client, sequence, epoch, step, polling = struct.unpack('<8I',d)
    if stage != 3 or polling or p != 2 or not all((world,game,client,sequence,epoch,step)):
        return None
    words = struct.unpack('<44I',t)
    if ((words[0],words[1],words[2],words[4],words[5],words[19],words[29],words[43]) !=
            (1,world,game,1,client,epoch,step,0)):
        return None
    receipt = signal.handoff.snapshot(memory,barrier_data=phase-32)
    if ((receipt['world'],receipt['game'],receipt['client'],receipt['tick']) != (world,game,client,step)
            or receipt['manager'] != words[18]
            or (memory.u32(0x8bc564),memory.u32(0x8bc384),memory.u32(0x8bdd2c)) !=
                (world,game,receipt['manager'])):
        return None
    if (memory.u32(admission.WORLD_CONTEXT) != admission.CONTEXT
            or memory.read(boundary,32) != d or memory.read(transport,176) != t
            or memory.u32(phase) != p or memory.u32(signal.terminal.RESET_DATA+4) != epoch
            or memory.u32(signal.terminal.RESET_DATA+24) != sequence):
        return None
    return dict(sequence=sequence,epoch=epoch,receipt=receipt)


def survivors(prepared, exported, receipt, *, verified_base=False):
    """Check the completed native writer and its exact portable-owner binding."""
    if (receipt.get('state') not in (4,6) or receipt.get('role') != 1
            or receipt.get('terminal_phase') != 2 or receipt.get('writer_calls') != 1
            or type(receipt.get('writer_result')) is not int or receipt['writer_result'] & 255 != 1
            or receipt.get('error') != 0):
        raise ValueError('One current original Host export required for encounter departure')
    rows = receipt.get('original_roster')
    if not isinstance(rows,list) or receipt.get('count') != len(rows):
        raise ValueError('Complete encounter terminal census required')
    bound = prepared.bind_return(exported,rows,verified_base=verified_base)
    if receipt.get('living_count') != len(bound):
        raise ValueError('Native surviving census and portable encounter party differ')
    return bound


def casualties(receipt):
    """Full IDs the native terminal census reports dead (its rows are bound to the admitted party by ``survivors``)."""
    rows = receipt.get('original_roster')
    if not isinstance(rows, list) or any(not isinstance(row, dict) or type(row.get('full_id')) is not int
                                         or type(row.get('hp')) is not int for row in rows):
        raise ValueError('Complete encounter terminal census required')
    return frozenset(row['full_id'] for row in rows if row['hp'] <= 0)


def record(prepared, exported, receipt, producer, *, verified_base=False):
    """Derive a departure record after the launcher qualifies the live return."""
    bound = survivors(prepared,exported,receipt,verified_base=verified_base)
    context = departure.destination(prepared.report['campaign_prefix']['completion'])
    result = dict(schema=departure.SCHEMA, destination_context=context,
        producer=dict(producer, loaded_package_sha256=prepared.report['package_sha256'],
            writer_result=1, **{key:receipt[key] for key in (
                'world','game','client','manager','tick','writer_calls')}),
        mission01_sha256=checkpoint.sha(exported['mission01.sav']),
        encounter_return=dict(original_path=prepared.path,
            campaign_sha256=checkpoint.sha(exported['save.cam']),
            world_sha256=checkpoint.sha(exported[prepared.active_cache])),
        rows=sorted(({key:row[key] for key in ('source_native_full_id',
            'pre_terminal_owner','native_template')} for row in bound),
            key=lambda row:row['source_native_full_id']))
    departure.pin_bunkers(result, exported)
    departure.pin_stories(result, exported)
    for name in departure.history_members(context):
        result[name[:-4] + '_sha256'] = checkpoint.sha(exported[name])
    if 'warrior' in prepared.report:
        result['warrior'] = prepared.report['warrior']
    # Installed base verification authorizes the running alias, never its
    # publication as a persistent authored World.
    try:
        authored=_authored_history(exported)
    except ValueError as error:
        raise ValueError('Persistent authored World must match its original party-free cache') from error
    if authored:result['authored_history']=authored
    return departure.validate(result)


def code(address, *, phase, boundary, transport, prior_bunker=0x160d458,
         prior_other=0x160d054, waiting=0x160d730, compare=COUNT+len(COUNT_BYTES),
         resume_next=RESUME+len(RESUME_BYTES), resume_done=0x15b4456,
         rearm_next=REARM+len(REARM_BYTES), warm_bunker=False):
    """Borrow the existing departure guard only after this actual Host export.

    The map worker independently checks every returned byte and publishes the
    existing ACK. The native route keeps its Load identity and ACK checks.
    """
    first_destination = 1 if warm_bunker else 2
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global select,count,resume_return,rearm
.equ B,{terminal.DATA:#x}
.equ D,{boundary:#x}
.equ T,{transport:#x}
.equ R,{signal.terminal.RESET_DATA:#x}
.equ A,0x1561000
.equ N,{resume.DATA:#x}
.equ CC,{terminal.COMMITTED_CONTEXT:#x}
.equ CONTEXT,{admission.WORLD_CONTEXT:#x}
.equ ENCOUNTER,{admission.CONTEXT}

select:
 cmp dword ptr [CONTEXT],1
 je {prior_bunker:#x}
 cmp dword ptr [CONTEXT],ENCOUNTER
 jne {prior_other:#x}
 cmp dword ptr [A],2
 jne {prior_other:#x}
 cmp dword ptr [A+4],1
 jne {prior_other:#x}
 cmp ecx,[A+12]
 jne {prior_other:#x}
 cmp dword ptr [{phase:#x}],2
 jne {waiting:#x}
 cmp dword ptr [D],3
 jne {waiting:#x}
 cmp dword ptr [R+16],1
 jne {waiting:#x}
 mov eax,[R+4]
 cmp [D+20],eax
 jne {waiting:#x}
 cmp [T+76],eax
 jne {waiting:#x}
 cmp dword ptr [B],4
 jne {waiting:#x}
 cmp dword ptr [B+16],1
 jne {waiting:#x}
 cmp dword ptr [B+48],1
 jne {waiting:#x}
 cmp byte ptr [B+52],1
 jne {waiting:#x}
 cmp dword ptr [B+60],0
 jne {waiting:#x}
 mov eax,[D+4]
 cmp [B+4],eax
 jne {waiting:#x}
 cmp [T+4],eax
 jne {waiting:#x}
 cmp [0x8bc564],eax
 jne {waiting:#x}
 mov eax,[D+8]
 cmp [B+8],eax
 jne {waiting:#x}
 cmp [T+8],eax
 jne {waiting:#x}
 cmp [0x8bc384],eax
 jne {waiting:#x}
 mov eax,[D+12]
 cmp [B+12],eax
 jne {waiting:#x}
 cmp [T+20],eax
 jne {waiting:#x}
 cmp [R+20],eax
 jne {waiting:#x}
 mov eax,[D+24]
 cmp [B+20],eax
 jne {waiting:#x}
 cmp [T+116],eax
 jne {waiting:#x}
 cmp dword ptr [T+172],0
 jne {waiting:#x}
 cmp [T+120],eax
 je {prior_bunker:#x}
 # The first map selection starts a new departure. Retire the older
 # encounter arrival ticket once; do not reopen a committed selection.
 mov [T+120],eax
 mov dword ptr [CC],0
 mov dword ptr [B+0x288],0
 # The original writer defines only AL. Downstream native code checks
 # the entire B receipt and is shared with Bunker.
 mov dword ptr [B+52],1
 jmp {prior_bunker:#x}

count:
 mov eax,[B+24]
 cmp dword ptr [CONTEXT],ENCOUNTER
 jne {compare:#x}
 # The complete native census includes corpses. Only its independently
 # checked living cohort was exported to the portable campaign party.
 mov eax,[B+84]
 jmp {compare:#x}

resume_return:
 cmp dword ptr [CONTEXT],ENCOUNTER
 je encounter_return
 cmp dword ptr [N],0
 jne {resume_done:#x}
 cmp dword ptr [0x948000],1
 jne {resume_done:#x}
 cmp dword ptr [CONTEXT],1
 jne {resume_done:#x}
 jmp {resume_next:#x}
encounter_return:
 cmp dword ptr [0x948000],1
 jne {resume_done:#x}
 cmp dword ptr [N],0
 je retired_resume
 cmp dword ptr [N],3
 jne {resume_done:#x}
retired_resume:
 cmp dword ptr [{phase:#x}],2
 jne {resume_done:#x}
 cmp dword ptr [D],3
 jne {resume_done:#x}
 cmp dword ptr [R+16],1
 jne {resume_done:#x}
 mov eax,[R+4]
 cmp [D+20],eax
 jne {resume_done:#x}
 cmp [T+76],eax
 jne {resume_done:#x}
 mov eax,[D+24]
 cmp [B+20],eax
 jne {resume_done:#x}
 cmp [T+120],eax
 jne {resume_done:#x}
 mov eax,[CC]
 sub eax,{first_destination}
 cmp eax,{4-first_destination}
 ja {resume_done:#x}
 jmp {resume_next:#x}

rearm:
 cmp dword ptr [CONTEXT],ENCOUNTER
 jne original_arm
 # R+28 already contains the freshly chosen landscape index, when one
 # was required. Clear only the retired loop scratch, as for M2/M3.
 mov edi,N+32
 mov ecx,56
 xor eax,eax
 rep stosd
original_arm:
 inc dword ptr [N+4]
 mov dword ptr [N],10
 jmp {rearm_next:#x}
''', address, 'select')


def overlay(raw):
    if pe.sha(raw)!=PARENT_SHA:
        raise ValueError('Exact reviewed encounter return coordinator required')
    meta=layout.inspect(raw)
    last=meta['sections'][-1]
    if (last['name']!='.rtfp' or last['flags']!=0x60000020
            or last['raw']+last['raw_size']!=len(raw) or pe.BASE+meta['size_of_image']!=ADDRESS):
        raise ValueError('Exact encounter return executable tail required')
    machine, symbols=code(ADDRESS,phase=image.PHASE,boundary=image.BOUNDARY,transport=image.TRANSPORT)
    if not 0<len(machine)<=4096:
        raise ValueError('Bounded encounter map departure helper required')
    out=bytearray(raw)
    hooks=(('select',SELECT,SELECT_BYTES),('count',COUNT,COUNT_BYTES),
           ('resume_return',RESUME,RESUME_BYTES),('rearm',REARM,REARM_BYTES))
    for name,site,prior in hooks:
        at=image.lifecycle.offset(raw,site,len(prior))
        if raw[at:at+len(prior)]!=prior:
            raise ValueError('Exact current map departure '+name+' site required')
        out[at:at+len(prior)]=b'\xe9'+struct.pack('<i',symbols[name]-site-5)+b'\x90'*(len(prior)-5)
    out+=machine+bytes(4096-len(machine))
    for field in (8,16):
        struct.pack_into('<I',out,last['header']+field,last['raw_size']+4096)
    _,optional,_=pe.pe._headers(raw)
    for field in (4,56):
        struct.pack_into('<I',out,optional+field,struct.unpack_from('<I',raw,optional+field)[0]+4096)
    result=bytes(out)
    layout.inspect(result)
    if pe.sha(result)!=IMAGE_SHA:
        raise ValueError('Exact private encounter map image required')
    return result
