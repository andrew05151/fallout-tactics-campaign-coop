"""Bounded native sleep, Normal difficulty and viewport correction overlay.

This composes the separately preserved session image. Native acceptance remains
required; the transform never changes original files or any game save.
"""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import struct

from tools import campaign_session_alpha as session
from tools import campaign_original_sleep as sleep
from tools import campaign_keyboard_focus as focus
from tools import campaign_original_equipment as equipment
from tools import campaign_recoverable_map as map_refusal
from tools import campaign_join_character_guard as join_guard
from tools import campaign_alt_refresh as alt
from tools.campaign_freeport_debrief_patch import assemble

SOURCE_SHA = session.SOURCE_SHA
PARENT_SHA = session.IMAGE_SHA
IMAGE_SHA='ef9e48a7a1fd64c3dd1b7a9b64630c040f4575df2e073641e8908c4a199ff496'
ADDRESS = 0x1608000
SLEEP_DATA = session.lifecycle.flow.DATA + 256
FOCUS_DATA = SLEEP_DATA + 32
EQUIPMENT_DATA = FOCUS_DATA + 4
DATA = session.DATA
DIFFICULTY_HOOK = 0x4b031c
DIFFICULTY_ORIGINAL = bytes.fromhex('890dc8d98b00')
HOOKS = session.HOOKS + ((sleep.HOOK, 6), (DIFFICULTY_HOOK, 6), (focus.HOOK,6),(map_refusal.HOOK,6)) + join_guard.HOOKS


@lru_cache(maxsize=1)
def controls(old_new, old_join, old_load):
    entry = ''.join(f'''
{name}:
 pushfd
 cmp dword ptr [0x948000],1
 jne {name}_continue
 mov dword ptr [0x8bd9c8],1
{name}_continue:
 popfd
 jmp {target:#x}
''' for name, target in (('new',old_new),('join',old_join),('load',old_load)))
    text = f'''.intel_syntax noprefix
.section .text,"ax"
.global difficulty,new,join,load
difficulty:
 pushfd
 cmp dword ptr [0x948000],1
 jne difficulty_original
 cmp dword ptr [{session.lifecycle.DATA+12:#x}],0
 je difficulty_original
 mov ecx,1
 mov dword ptr [eax+0xfa],1
difficulty_original:
 popfd
 mov dword ptr [0x8bd9c8],ecx
 jmp {DIFFICULTY_HOOK+6:#x}
{entry}
'''
    return assemble(text, ADDRESS + 4096, 'difficulty')


def overlay(raw):
    if hashlib.sha256(raw).hexdigest() != PARENT_SHA:
        raise ValueError('Exact session image required')
    pe = session.lifecycle.survivor.layout
    meta = pe.inspect(raw); last = meta['sections'][-1]
    if last['raw']+last['raw_size'] != len(raw) or meta['size_of_image']+0x400000 != ADDRESS:
        raise ValueError('Gap-free fidelity RX tail required')
    pos = session.lifecycle.offset
    if raw[pos(raw,SLEEP_DATA,68):pos(raw,SLEEP_DATA,68)+68] != bytes(68):
        raise ValueError('Unused private sleep diagnostics required')
    for site, expected in ((sleep.HOOK,sleep.DISPLACED),(DIFFICULTY_HOOK,DIFFICULTY_ORIGINAL),
                           (focus.HOOK,focus.DISPLACED)):
        at=pos(raw,site,len(expected))
        if raw[at:at+len(expected)] != expected:
            raise ValueError('Exact original native fidelity seam required')
    readable = alt.parent.cache.code()[1]['readable']
    gear,gs,_=equipment.code(ADDRESS+12288,EQUIPMENT_DATA,readable)
    machine,symbols,_ = sleep.code(ADDRESS,SLEEP_DATA,readable,equipment_entry=gs['initialize_actor'])
    f=session.lifecycle.flow.code()[1]
    control,cs=controls(*(session.lifecycle.branch_target(raw,f[name])
                         for name in ('new_game','join_game','load_game')))
    keyboard,ks,_=focus.code(ADDRESS+8192,FOCUS_DATA)
    out = bytearray(raw)
    out += (machine+bytes(4096-len(machine))+control+bytes(4096-len(control))
            +keyboard+bytes(4096-len(keyboard))+gear+bytes(4096-len(gear)))
    for field in (8,16):
        struct.pack_into('<I',out,last['header']+field,last['raw_size']+16384)
    optional=struct.unpack_from('<I',raw,60)[0]+24
    for field in (4,56):
        struct.pack_into('<I',out,optional+field,struct.unpack_from('<I',raw,optional+field)[0]+16384)
    at=pos(raw,sleep.HOOK,6);out[at:at+6]=sleep.detour(symbols['init_branch'])
    at=pos(raw,DIFFICULTY_HOOK,6)
    out[at:at+6]=b'\xe9'+struct.pack('<i',cs['difficulty']-DIFFICULTY_HOOK-5)+b'\x90'
    at=pos(raw,focus.HOOK,6);out[at:at+6]=focus.detour(ks['focus_reset'])
    for name,entry in (('new','new_game'),('join','join_game'),('load','load_game')):
        site=f[entry];at=pos(raw,site,5)
        out[at:at+5]=b'\xe9'+struct.pack('<i',cs[name]-site-5)
    # Retain every original viewport identity guard; extend only positive
    # dimension bounds to the game's supported resolutions through 2048x1536.
    viewport=pos(raw,alt.ADDRESS,4096)
    page=bytes(out[viewport:viewport+4096])
    for before,after in ((bytes.fromhex('3d20030000'),bytes.fromhex('3d00080000')),
                         (bytes.fromhex('3d58020000'),bytes.fromhex('3d00060000'))):
        if page.count(before)!=1:
            raise ValueError('Exact original Alt viewport dimension guard required')
        page=page.replace(before,after,1)
    out[viewport:viewport+4096]=page
    base=bytes(out);pe.inspect(base)
    result,refusal=map_refusal.overlay(base)
    result,join_browser=join_guard.overlay(result)
    return result,dict(parent_sha256=PARENT_SHA,image_sha256=hashlib.sha256(result).hexdigest(),
        base_image_sha256=hashlib.sha256(base).hexdigest(),map_refusal=refusal,join_browser=join_browser,
        sleep_data=SLEEP_DATA,sleep_symbols=symbols,control_symbols=cs,
        focus_data=FOCUS_DATA,focus_symbols=ks,
        equipment_data=EQUIPMENT_DATA,equipment_symbols=gs,
        difficulty='Normal=1',viewport_maximum=[2048,1536],
        limits='Native sleeping/wake, difficulty, resolution and campaign acceptance pending.')


def source_identity():
    files={Path(module.__file__).name:hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
           for module in (session,sleep,focus,equipment,map_refusal,join_guard)}
    files['session_identity']=session.source_identity()
    files[Path(__file__).name]=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    return hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def transform(raw):
    parent,before=session.transform(raw)
    result,after=overlay(parent)
    if hashlib.sha256(result).hexdigest()!=IMAGE_SHA:
        raise ValueError('Exact fidelity candidate differs')
    return result,dict(image_sha256=IMAGE_SHA,session=before,fidelity=after,
                       source_identity=source_identity())
