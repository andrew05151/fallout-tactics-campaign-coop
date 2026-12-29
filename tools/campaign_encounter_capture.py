"""Private capture of the original Host-generated landscape encounter."""
from functools import lru_cache
import struct

from tools import campaign_bunker_mission_resume as resume
from tools import campaign_entry_capture as capture
from tools import campaign_pe_layout as layout
from tools import campaign_tactical_save_live as live
from tools import campaign_transition_alpha as transition
from tools.campaign_freeport_debrief_patch import assemble
from tools.campaign_unified_sources import sha
from tools.mission_random_encounter_continuation import LANDSCAPE_STEM


PARENT_SHA = '5e89c11ceeaa2edbe4c884e6476c812dba2f023ec09983d48fe50a339d02973b'
ADDRESS = live.tactical.ADDRESS + 3*4096
READABLE = 0x15a286e
CACHED = 'user/$$current$$/random.sav'
KIND, COMMITTED = 5, 4
EXPECTED_MODE = resume.DATA + 260
AUTHORED_MARKER_RETURN = 0x6ba756
# Follow the composed capture tick to the scope reached by its writer poll.
CAPTURE_ROUTE = (
    (0x15c4000,0xe9,0x15ce000),
    (0x15ce000,0xe9,0x15d5000),
    (0x15d5000,0xe9,0x15eb000),
    (0x15eb01e,0xe8,0x15eb1ac),
    (0x15eb1b9,0xe8,0x15eb031),
)
HOOKS = (
    ('map_selection',0x160d542,'837d2c010f85ee010000'),
    ('ack_destination',0x160d6f1,'3b5f187532'),
    ('resume_mode',0x15b413c,'837814010f8510030000'),
    ('resume_mode_value',0x15b4155,'c7051411580101000000'),
    ('resume_path',0x15b4551,'a12cdd8b00'),
    ('parked_kind',0x15b4528,'85c074228b1518115801'),
    ('capture_kind',0x15eb108,'833d1811580101'),
)


def _wide(value):
    return ','.join(map(str,value.encode('utf-16-le')))


@lru_cache(maxsize=4)
def code(*, authored=False, authored_revisits=False, warm_bunker=False, address=ADDRESS):
    if type(authored) is not bool:
        raise ValueError('Explicit native authored capture composition required')
    if type(authored_revisits) is not bool or authored_revisits and not authored:
        raise ValueError('Explicit native authored revisit capture composition required')
    if type(warm_bunker) is not bool or warm_bunker and authored and not authored_revisits:
        raise ValueError('Warm Bunker with authored encounters requires the authored revisit composition')
    width=len(LANDSCAPE_STEM)
    length=width+6
    original=transition.code()[1]
    source = f'''.intel_syntax noprefix
.section .text,"ax"
.global map_selection,ack_destination,resume_mode,resume_mode_value,resume_path,parked_kind,capture_kind
.equ R,{resume.DATA:#x}
.equ C,{capture.DATA:#x}
.equ CC,{transition.bunker.COMMITTED_CONTEXT:#x}
.equ A,0x1561000

map_selection:
 cmp dword ptr [ebp+0x2c],1
 je 0x160d54c
 cmp dword ptr [ebp+0x2c],2
 jne map_refuse
 # Actual original accept/forced landscape caller only. Manual entry and
 # special authored maps have separate native paths.
 cmp dword ptr [ebp+36],0x6bce1d
 jne map_refuse
 mov esi,[ebp+4]
 cmp esi,[A+16]
 jne map_refuse
 mov eax,esi
 mov edx,0x11e
 call {READABLE:#x}
 test eax,eax
 jz map_refuse
 cmp dword ptr [esi],0x82db04
 jne map_refuse
 mov eax,[ebp+24]
 cmp eax,[A+12]
 jne map_refuse
 cmp eax,[esi+0x14]
 jne map_refuse
 cmp dword ptr [esi+0x11a],0
 je map_refuse
 mov eax,[ebp+0x28]
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz map_refuse
 mov eax,[ebp+0x28]
 mov esi,[eax]
 call landscape_path
 test eax,eax
 jz map_refuse
 mov [R+28],eax
 mov ebx,{COMMITTED}
 jmp {original['read_ack']:#x}
map_refuse:
 jmp {original['departure_path']:#x}

ack_destination:
 # Keep every other native ACK check intact. A valid departure may next have
 # either story mission available while the native map rolls an encounter.
 cmp ebx,{COMMITTED}
 jne original_ack
 cmp dword ptr [edi+0x18],2
 je 0x160d6f6
 cmp dword ptr [edi+0x18],3
 je 0x160d6f6
 jmp {original['ack_wrong_path']:#x}
original_ack:
 cmp ebx,[edi+0x18]
 je 0x160d6f6
 jmp {original['ack_wrong_path']:#x}

resume_mode:
 cmp dword ptr [eax+0x14],1
 je 0x15b4146
 cmp dword ptr [eax+0x14],2
 jne 0x15b4456
 cmp dword ptr [CC],{COMMITTED}
 jne 0x15b4456
 jmp 0x15b4146
resume_mode_value:
 mov edx,[eax+0x14]
 mov [R+20],edx
 jmp 0x15b415f

resume_path:
 mov eax,[0x8bdd2c]
 cmp dword ptr [CC],{COMMITTED}
 jne 0x15b4556
 cmp dword ptr [eax+0x14],2
 jne path_no
 mov esi,[eax+0x10]
 call landscape_path
 test eax,eax
 jz cached_path
 cmp eax,[R+28]
 jne path_no
 mov eax,{KIND}
 ret
cached_path:
 # A cached name is valid only after this generated native World is parked.
 cmp dword ptr [R],2
 jne path_no
 cmp dword ptr [R+24],{KIND}
 jne path_no
 lea eax,[esi-4]
 mov edx,{4+2*(len(CACHED)+1)}
 call {READABLE:#x}
 test eax,eax
 jz path_no
 cmp dword ptr [esi-4],{len(CACHED)}
 jne path_no
 mov edi,offset cached
 mov ecx,{len(CACHED)+1}
 cld
 repe cmpsw
 jne path_no
 mov eax,{KIND}
 ret
path_no:
 xor eax,eax
 ret

parked_kind:
 test eax,eax
 jz 0x15b454e
 mov edx,[R+24]
 cmp edx,{KIND}
 jne 0x15b4532
 cmp eax,{KIND}
 jne 0x15b454e
 cmp dword ptr [CC],{COMMITTED}
 jne 0x15b454e
 cmp dword ptr [R+20],2
 jne 0x15b454e
 jmp 0x15b4548

capture_kind:
 cmp dword ptr [R+24],{KIND}
 jne original_capture
 cmp dword ptr [CC],{COMMITTED}
 jne 0x15eb1a9
 cmp dword ptr [R+20],2
 jne 0x15eb1a9
 mov dword ptr [C+84],{COMMITTED}
 jmp 0x15eb142
original_capture:
 cmp dword ptr [R+24],1
 jmp 0x15eb10f

# ESI is the original native String object data. Preserve it for the caller.
landscape_path:
 push esi
 lea eax,[esi-4]
 mov edx,{4+2*(length+1)}
 call {READABLE:#x}
 test eax,eax
 jz landscape_bad
 cmp dword ptr [esi-4],{length}
 jne landscape_bad
 mov edi,offset stem
 mov ecx,{width}
 cld
 repe cmpsw
 jne landscape_bad
 movzx eax,word ptr [esi]
 sub eax,48
 cmp eax,4
 ja landscape_bad
 imul eax,eax,10
 movzx edx,word ptr [esi+2]
 sub edx,48
 cmp edx,9
 ja landscape_bad
 add eax,edx
 cmp eax,1
 jb landscape_bad
 cmp eax,42
 ja landscape_bad
 add esi,4
 mov edi,offset extension
 mov ecx,5
 repe cmpsw
 jne landscape_bad
 pop esi
 ret
landscape_bad:
 pop esi
 xor eax,eax
 ret

stem: .byte {_wide(LANDSCAPE_STEM)}
extension: .byte {_wide('.mis'+chr(0))}
cached: .byte {_wide(CACHED+chr(0))}
'''
    if authored:
        source = _with_authored_capture(source)
    if authored_revisits:
        source = _with_authored_revisit_capture(source)
    if authored_revisits and warm_bunker:
        source = _with_saved_world_counter(source)
    if warm_bunker:
        source = _with_warm_bunker(source, original, authored=authored)
    return assemble(source, address, 'map_selection')


def _with_warm_bunker(source, original, authored=False):
    """Recognize the original Bunker marker inside the held warm map gate."""
    from tools import campaign_encounter_admission as encounter
    from tools.campaign_freeport_debrief_patch import replace_once

    path = resume.prior.PATHS[1]
    width = len(path)
    # The original caller has already qualified the active Host map, current
    # export and retiring session. Keep non-Bunker selections on that route.
    if authored:
        # The authored revisit already owns the mode-one marker caller. Whatever it does not accept as an
        # exact authored cache (including the original Bunker marker) reaches the warm Bunker recognizer,
        # which itself falls back to the unchanged native story route.
        source = replace_once(source, 'map_refuse:\n cmp dword ptr [ebp+0x2c],1\n je 0x160d54c',
            'map_refuse:\n cmp dword ptr [ebp+0x2c],1\n je warm_bunker_marker')
    else:
        source = replace_once(source, 'map_selection:\n cmp dword ptr [ebp+0x2c],1\n je 0x160d54c',
            '''map_selection:
 cmp dword ptr [ebp+0x2c],1
 je warm_bunker_marker''')
    source = replace_once(source, 'ack_destination:\n', f'''
ack_destination:
 cmp ebx,1
 jne inherited_destination
 # The ACK describes the next story stage. Its current export proof also
 # permits the independently selected, exact original Bunker marker.
 cmp dword ptr [edi+0x18],2
 je 0x160d6f6
 cmp dword ptr [edi+0x18],3
 je 0x160d6f6
 jmp {original['ack_wrong_path']:#x}
inherited_destination:
'''.lstrip('\n'))
    source = replace_once(source, 'resume_path:\n mov eax,[0x8bdd2c]', '''
resume_path:
 mov eax,[0x8bdd2c]
 cmp dword ptr [CC],1
 je warm_bunker_resume
'''.strip('\n'))
    return source + f'''

warm_bunker_marker:
 cmp dword ptr [{encounter.WORLD_CONTEXT:#x}],{COMMITTED}
 jne 0x160d54c
 cmp dword ptr [ebp+36],{AUTHORED_MARKER_RETURN:#x}
 jne 0x160d54c
 mov eax,[ebp+40]
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz 0x160d54c
 mov eax,[ebp+40]
 mov esi,[eax]
 call warm_bunker_path
 test eax,eax
 jz 0x160d54c
 mov ebx,1
 jmp {original['read_ack']:#x}

warm_bunker_resume:
 cmp dword ptr [eax+0x14],1
 jne path_no
 mov esi,[eax+0x10]
 call warm_bunker_path
 test eax,eax
 jz path_no
 # Keep the existing cached Bunker kind for the parked original capture.
 mov eax,2
 ret

warm_bunker_path:
 push esi
 lea eax,[esi-4]
 mov edx,{4+2*(width+1)}
 call {READABLE:#x}
 test eax,eax
 jz warm_bunker_path_done
 xor eax,eax
 cmp dword ptr [esi-4],{width}
 jne warm_bunker_path_done
 mov edi,offset warm_bunker_cached
 mov ecx,{width+1}
 cld
 repe cmpsw
 sete al
warm_bunker_path_done:
 pop esi
 ret
warm_bunker_cached:
 .byte {_wide(path+chr(0))}
'''


def _with_authored_revisit_capture(source):
    from tools.campaign_freeport_debrief_patch import replace_once

    source = replace_once(source,''' cmp dword ptr [ebp+0x2c],1
 je 0x160d54c
 cmp dword ptr [ebp+0x2c],2''',f''' cmp dword ptr [ebp+0x2c],1
 jne own_encounter_roll
 cmp dword ptr [ebp+36],{AUTHORED_MARKER_RETURN:#x}
 je map_qualified_callback
 jmp 0x160d54c
own_encounter_roll:
 cmp dword ptr [ebp+0x2c],2''')
    # At the marker return stock ESI names the location's MissionFile.
    # Resolve the child from the same live root already checked by bunker_check.
    source = replace_once(source,''' mov esi,[ebp+4]
 cmp esi,[A+16]''',''' mov esi,[ebp+4]
 cmp dword ptr [ebp+0x2c],1
 jne check_encounter_child
 mov esi,[A+16]
check_encounter_child:
 cmp esi,[A+16]''')
    source = replace_once(source,''' cmp dword ptr [esi+0x11a],0
 je map_refuse
 mov eax,[ebp+0x28]''',''' cmp dword ptr [ebp+0x2c],1
 je marker_path_argument
 cmp dword ptr [esi+0x11a],0
 je map_refuse
marker_path_argument:
 mov eax,[ebp+0x28]''')
    source = replace_once(source,''' cmp dword ptr [ebp+0x2c],3
 je map_authored_path
 call landscape_path''',''' cmp dword ptr [ebp+0x2c],3
 je map_authored_path
 cmp dword ptr [ebp+0x2c],1
 jne map_landscape_path
 call authored_cache
 jmp map_path_checked
map_landscape_path:
 call landscape_path''')
    source = replace_once(source,''' mov [R+28],eax
 mov ebx,4''',f''' mov [R+28],eax
 mov edx,[ebp+0x2c]
 mov [{EXPECTED_MODE:#x}],edx
 mov ebx,4''')
    # The original marker caller also selects M2/M3. Its inherited mode-one
    # path recognizer remains responsible for every non-authored path.
    source = replace_once(source,'map_refuse:\n','''map_refuse:
 cmp dword ptr [ebp+0x2c],1
 je 0x160d54c
''')
    source = replace_once(source,''' cmp dword ptr [eax+0x14],3
 je resumed_authored_path''',f''' mov edx,[eax+0x14]
 cmp edx,[{EXPECTED_MODE:#x}]
 jne path_no
 cmp edx,1
 je resumed_authored_cache
 cmp edx,3
 je resumed_authored_path''')
    source = replace_once(source,''' call authored_cache
authored_identity:''','''resumed_authored_cache:
 mov esi,[0x8bdd2c]
 mov esi,[esi+0x10]
 call authored_cache
authored_identity:''')
    for target in ('0x15b454e','0x15eb1a9'):
        accepted=f'capture_mode_{target[2:]}'
        source=replace_once(source,f''' cmp dword ptr [R+20],2
 je {accepted}
 cmp dword ptr [R+20],3
 jne {target}
{accepted}:''',f''' push ecx
 mov ecx,[R+20]
 cmp ecx,[{EXPECTED_MODE:#x}]
 pop ecx
 jne {target}
 cmp dword ptr [R+20],2
 je {accepted}
 cmp dword ptr [R+20],1
 je {accepted}_authored
 cmp dword ptr [R+20],3
 jne {target}
{accepted}_authored:
 cmp dword ptr [R+28],0x5401
 jb {target}
{accepted}:''')
    return source


def _with_saved_world_counter(source):
    """Alpha 3.1: let a mode-one authored revisit pass the original native capture scope.

    The stock revisit loads the saved cache, so its World counter (+0x2eb) is the saved nonzero value, unlike a
    fresh mission start. Keep every other original scope check (signed counter, pause, UI state).
    """
    from tools.campaign_freeport_debrief_patch import replace_once

    # A mode-one revisit loads the saved cache, so its World counter (+0x2eb) is the saved nonzero value,
    # unlike a fresh mission start. Keep every other original scope check (signed counter, pause, UI state).
    return replace_once(source,f''' mov dword ptr [C+84],{COMMITTED}
 jmp 0x15eb142
original_capture:''',f''' mov dword ptr [C+84],{COMMITTED}
 cmp dword ptr [R+20],1
 jne 0x15eb142
 mov esi,[0x8bc564]
 jmp 0x15eb15a
original_capture:''')


def _with_authored_capture(source):
    """Qualify the original mode-three callback and typed current World path."""
    from tools.campaign_freeport_debrief_patch import replace_once

    source = replace_once(source,''' cmp dword ptr [ebp+0x2c],2
 jne map_refuse
 # Actual original accept/forced landscape caller only. Manual entry and
 # special authored maps have separate native paths.
 cmp dword ptr [ebp+36],0x6bce1d
 jne map_refuse
''',''' cmp dword ptr [ebp+0x2c],2
 jne map_check_authored
 cmp dword ptr [ebp+36],0x6bce1d
 jne map_refuse
 jmp map_qualified_callback
map_check_authored:
 cmp dword ptr [ebp+0x2c],3
 jne map_refuse
 cmp dword ptr [ebp+36],0x6bcc98
 jne map_refuse
map_qualified_callback:
''')
    source = replace_once(source,''' mov esi,[eax]
 call landscape_path
 test eax,eax
 jz map_refuse''',''' mov esi,[eax]
 cmp dword ptr [ebp+0x2c],3
 je map_authored_path
 call landscape_path
 jmp map_path_checked
map_authored_path:
 call authored_mission
map_path_checked:
 test eax,eax
 jz map_refuse''')
    source = replace_once(source,''' cmp dword ptr [eax+0x14],2
 jne 0x15b4456
 cmp dword ptr [CC],4''',''' cmp dword ptr [eax+0x14],2
 je resume_encounter
 cmp dword ptr [eax+0x14],3
 jne 0x15b4456
resume_encounter:
 cmp dword ptr [CC],4''')
    source = replace_once(source,''' cmp dword ptr [eax+0x14],2
 jne path_no
 mov esi,[eax+0x10]
 call landscape_path''',''' cmp dword ptr [eax+0x14],3
 je resumed_authored_path
 cmp dword ptr [eax+0x14],2
 jne path_no
 mov esi,[eax+0x10]
 call landscape_path''')
    source = replace_once(source,'''path_no:
 xor eax,eax
 ret
''','''resumed_authored_path:
 mov esi,[eax+0x10]
 call authored_mission
 test eax,eax
 jnz authored_identity
 cmp dword ptr [R],2
 jne path_no
 cmp dword ptr [R+24],5
 jne path_no
 call authored_cache
authored_identity:
 test eax,eax
 jz path_no
 cmp eax,[R+28]
 jne path_no
 mov eax,5
 ret
path_no:
 xor eax,eax
 ret
''')
    for target in ('0x15b454e','0x15eb1a9'):
        accepted=f'capture_mode_{target[2:]}'
        source = replace_once(source,f''' cmp dword ptr [R+20],2
 jne {target}''',f''' cmp dword ptr [R+20],2
 je {accepted}
 cmp dword ptr [R+20],3
 jne {target}
{accepted}:''')
    mission = 'campaigns/missions/special/Mission'
    cache = 'user/$$current$$/Mission'
    return source+f'''
.global authored_mission,authored_cache
# ESI is the original wide String. EAX is the typed selection or zero.
authored_mission:
 push esi
 push ebx
 mov ebx,offset special_mission_prefix
 mov ecx,{len(mission)}
 mov edi,offset extension
 jmp authored_string
authored_cache:
 push esi
 push ebx
 mov ebx,offset special_cache_prefix
 mov ecx,{len(cache)}
 mov edi,offset saved_extension
authored_string:
 push edi
 lea eax,[esi-4]
 lea edx,[ecx*2+20]
 call {READABLE:#x}
 test eax,eax
 jz authored_bad
 lea eax,[ecx+7]
 cmp [esi-4],eax
 jne authored_bad
 mov edi,ebx
 cld
 push ecx
 sub ecx,7                       # everything before the 'M' of Mission
 repe cmpsw
 pop ecx
 jne authored_bad
 movzx eax,word ptr [esi]        # the campaign spells Z maps 'mission' and T maps 'Mission'
 or eax,0x20
 cmp eax,'m'
 jne authored_bad
 add esi,2
 add edi,2
 mov ecx,6
 repe cmpsw
 jne authored_bad
 movzx ebx,word ptr [esi]
 cmp ebx,'T'
 je authored_digits
 cmp ebx,'Z'
 jne authored_bad
authored_digits:
 movzx eax,word ptr [esi+2]
 sub eax,'0'
 cmp eax,2
 ja authored_bad
 imul eax,eax,10
 movzx edx,word ptr [esi+4]
 sub edx,'0'
 cmp edx,9
 ja authored_bad
 add eax,edx
 test eax,eax
 jz authored_bad
 cmp ebx,'T'
 jne authored_z
 cmp eax,4
 ja authored_bad
 jmp authored_suffix
authored_z:
 cmp eax,27
 ja authored_bad
 cmp eax,13
 je authored_bad
 cmp eax,18                      # Z18's own script uses team eight (the co-op seat): deferred, refused like any unsupported map
 je authored_bad
 cmp eax,19                      # Z19, Z23, Z24: original actors without 'Player Index' fail in the Host worker
 je authored_bad
 cmp eax,22                      # Z22 stalls silently in the Host worker: deferred likewise
 je authored_bad
 cmp eax,23
 je authored_bad
 cmp eax,24
 je authored_bad
authored_suffix:
 shl ebx,8
 or eax,ebx
 add esi,6
 mov edi,[esp]
 mov ecx,5
 repe cmpsw
 jne authored_bad
 jmp authored_finish
authored_bad:
 xor eax,eax
authored_finish:
 add esp,4
 pop ebx
 pop esi
 ret
special_mission_prefix: .byte {_wide(mission)}
special_cache_prefix: .byte {_wide(cache)}
saved_extension: .byte {_wide('.sav'+chr(0))}
'''


def overlay(raw):
    """Enable private native capture while entry delivery stays parked."""
    if sha(raw)!=PARENT_SHA:
        raise ValueError('Exact reviewed campaign development image required')
    meta=layout.inspect(raw)
    last=meta['sections'][-1]
    if (0x400000+meta['size_of_image']!=ADDRESS or
            last['raw']+last['raw_size']!=len(raw) or last['flags']!=0x60000020):
        raise ValueError('Exact executable page tail required')
    offset=transition.fidelity.session.lifecycle.offset
    for site,opcode,target in CAPTURE_ROUTE:
        at=offset(raw,site,5)
        if raw[at:at+5]!=bytes((opcode,))+struct.pack('<i',target-site-5):
            raise ValueError('Exact live native capture routing required')
    scratch=offset(raw,resume.DATA+28,4)
    if raw[scratch:scratch+4]!=bytes(4):
        raise ValueError('Reserved native resume receipt required')
    for label,site,hex_bytes in HOOKS:
        expected=bytes.fromhex(hex_bytes)
        at=offset(raw,site,len(expected))
        if raw[at:at+len(expected)]!=expected:
            raise ValueError('Exact original encounter route required for '+label)
    machine,symbols=code()
    if len(machine)>4096:
        raise ValueError('One bounded native encounter capture page required')
    result=bytearray(raw)
    for label,site,hex_bytes in HOOKS:
        width=len(hex_bytes)//2
        at=offset(raw,site,width)
        result[at:at+width]=b'\xe9'+struct.pack('<i',symbols[label]-site-5)+b'\x90'*(width-5)
    result+=machine+bytes(4096-len(machine))
    for field in (8,16):
        struct.pack_into('<I',result,last['header']+field,last['raw_size']+4096)
    optional=struct.unpack_from('<I',raw,60)[0]+24
    for field in (4,56):
        location=optional+field
        struct.pack_into('<I',result,location,struct.unpack_from('<I',raw,location)[0]+4096)
    result=bytes(result)
    layout.inspect(result)
    return result
