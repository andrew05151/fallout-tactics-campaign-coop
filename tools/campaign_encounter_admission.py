"""Native map classification for the original generated encounter Load."""
from functools import lru_cache
import struct

from tools import campaign_coop_lobby as lobby
from tools import campaign_checkpoint as checkpoint
from tools import campaign_encounter_capture as capture
from tools import campaign_load_delivery as delivery
from tools import campaign_runtime_rockfalls_return as rockfalls_return
from tools.campaign_freeport_debrief_patch import assemble, replace_once
from tools.mission_random_encounter_continuation import BASE_NAME, authored_base_name


ADDRESS = capture.ADDRESS + 4096
PARENT_SHA = 'b995adde49299fe93bee330627c6a7126dfda1691f39d0e093d495e543f744f6'
CONTEXT = capture.COMMITTED
WORLD_SELECTOR_FALLBACK = 0xd004f8
WORLD_SELECTOR_CONTINUE = 0xd00500
WORLD_CONTEXT = 0xd02000
LOBBY_CONTEXT = lobby.DATA + 60
AUTHORED_LOBBY_CODE = lobby.DATA + 64
AUTHORED_LOBBY_MODE = lobby.DATA + 68
AUTHORED_HOST_PATH = lobby.DATA + 0x80
AUTHORED_WORLD_PATH = lobby.DATA + 0xc0
AUTHORED_CAM_PATH = lobby.DATA + 0x120
AUTHORED_SAVED_PATH = lobby.DATA + 0x180
HOST_CONTEXT = 0xd1b118
RECONNECT = rockfalls_return.entry.previous.reconnect.DATA
RECONNECT_SOURCE = RECONNECT + rockfalls_return.entry.previous.SOURCE_CONTEXT
RECONNECT_TARGET = RECONNECT + rockfalls_return.entry.previous.TARGET_CONTEXT
SHARED_WORLD_ROUTES = (
    # Site, existing saved-World target, normal fallback.
    (0xd00238,0xd0025a,0xd00241),
    (0xd00273,0xd00295,0xd0027c),
    (0xd002ae,0xd002c9,0xd002b7),
    (0xd002e2,0xd00305,0xd002eb),
    (0xd00358,0xd00379,0xd00361),
    (0xd0050b,0xd00526,0xd00514),
    (0xd0053f,0xd0055a,0xd00548),
    (0x15d3001,0x15d3010,0x15d300a),
)
SELECTOR_HOOKS = (
    ('lobby_encounter',0xd09159,'e91b030000'),
    ('world_encounter',WORLD_SELECTOR_FALLBACK,'61833d0020d00001'),
    ('host_context',0x15d13af,'833d18b1d100030f8548010000'),
    ('host_map',0x15d14ba,'bf2e265d01'),
    ('inbox_context',0x15bf0c4,'c7050408d20045435631'),
    ('admit_base',0xc3004b,'bf8a07c300'),
    ('admit_mode',0xc301a9,'837d14017571'),
    ('admit_cam_path',0xc301c5,'89f0ba3e000000'),
    ('admit_saved_path',0xc301e9,'686207c300'),
    ('carry_context',0x15d15e2,'833d0020d000037506'),
    ('carried_context',0x15d215d,'833d0020d000030f859e040000'),
    ('cache_path',0x15d310a,'89f0ba3e000000'),
    ('carrier_context',0x15d2143,'4883f8020f96c0'),
    ('reset_dispatch',0x15df801,'833d3ca0d000037506'),
    ('reset_context',0x15df000,'833d3ca0d000030f85c1010000'),
    ('guest_destination',0x15ece2e,'a13ca0d0003b05bc1f58010f85c2faffff'),
    ('host_destination',0x15ed121,'a13ca0d0003b05bc1f58010f85cff7ffff'),
    *((f'world_{site:x}',site,'833d0020d0000374'+f'{target-fallback:02x}')
      for site,target,fallback in SHARED_WORLD_ROUTES),
)


@lru_cache(maxsize=4)
def selectors(*, authored=False, authored_revisits=False, address=ADDRESS):
    """Keep the existing story dispatch and validate the exact staged path."""
    if type(authored) is not bool:
        raise ValueError('Explicit native authored admission composition required')
    if type(authored_revisits) is not bool or authored_revisits and not authored:
        raise ValueError('Explicit native authored revisit admission composition required')
    _, previous = lobby.code()
    path = (BASE_NAME+'\0').encode('utf-16-le')
    folded = BASE_NAME.lower().encode('utf-16-le')
    host_path = (BASE_NAME+'\0').encode('ascii')
    cached = (capture.CACHED+'\0').encode('utf-16-le')
    saved_path = b'user/alpha02-continuation/random.sav\0'
    inbox_suffix = delivery.DATA + 2052
    ordinary_magic = struct.unpack_from('<I', delivery.RECEIVE_MAGIC, 4)[0]
    encounter_magic = struct.unpack_from('<I', delivery.ENCOUNTER_RECEIVE_MAGIC, 4)[0]
    routes = ''.join(f'''
.global world_{site:x}
world_{site:x}:
 cmp dword ptr [{WORLD_CONTEXT:#x}],3
 je {target:#x}
 cmp dword ptr [{WORLD_CONTEXT:#x}],{CONTEXT}
 je {target:#x}
 jmp {fallback:#x}
''' for site,target,fallback in SHARED_WORLD_ROUTES)
    destinations = ''.join(f'''
.global {role}_destination
{role}_destination:
 mov eax,[{LOBBY_CONTEXT:#x}]
 cmp eax,[{RECONNECT_TARGET:#x}]
 je {original:#x}
 cmp eax,{CONTEXT}
 jne 0x15ec901
 cmp dword ptr [{RECONNECT_SOURCE:#x}],1
 jne 0x15ec901
 mov eax,[{RECONNECT_TARGET:#x}]
 sub eax,2
 cmp eax,1
 ja 0x15ec901
 # Pin the alternate destination only after the original new epoch, nonce,
 # package change and role binding have all been qualified.
 call 0x15ecfa5
 test eax,eax
 jz 0x15ec901
 mov dword ptr [{RECONNECT_TARGET:#x}],{CONTEXT}
 jmp {bound:#x}
''' for role,original,bound in (
        ('guest',0x15ece3f,0x15ece4c),('host',0x15ed132,0x15ed13f)))
    source = f'''.intel_syntax noprefix
.section .text,"ax"
.global lobby_encounter,world_encounter,host_context,host_map,inbox_context
.global admit_base,admit_mode,admit_cam_path,admit_saved_path,carry_context,carried_context
.global cache_path,carrier_context
.global reset_dispatch,reset_context

# The preceding native lobby helper already validated this bounded String.
# A recognized map still runs every original seat/role/team/header check.
lobby_encounter:
 cmp dword ptr [ebx-4],{len(BASE_NAME)}
 jne {previous['failed']:#x}
 mov esi,ebx
 mov edi,offset folded_path
 mov ecx,{len(BASE_NAME)}
 call {previous['equal_map']:#x}
 test eax,eax
 jz {previous['failed']:#x}
 mov dword ptr [{LOBBY_CONTEXT:#x}],{CONTEXT}
 jmp {previous['map_ready']:#x}

# Extend only the default case after all existing World path comparisons.
# Registers remain in the original selector's saved frame until world_done.
world_encounter:
 cmp dword ptr [{WORLD_CONTEXT:#x}],0
 jne world_done
 cmp dword ptr [{LOBBY_CONTEXT:#x}],{CONTEXT}
 jne world_done
 cmp dword ptr [0x948000],1
 jne world_done
 mov eax,[esp+40]
 mov edx,4
 call {capture.READABLE:#x}
 test eax,eax
 jz world_done
 mov eax,[esp+40]
 mov esi,[eax]
 mov eax,esi
 mov edx,{len(path)}
 call {capture.READABLE:#x}
 test eax,eax
 jz world_done
 mov edi,offset world_path
 mov ecx,{len(path)}
 cld
 repe cmpsb
 jne world_done
 mov dword ptr [{WORLD_CONTEXT:#x}],{CONTEXT}
world_done:
 popad
 cmp dword ptr [{WORLD_CONTEXT:#x}],1
 jmp {WORLD_SELECTOR_CONTINUE:#x}

# This is reached after the existing response size, epoch, and status checks.
# The earlier tests for existing Bunker and Freeport responses are retained.
host_context:
 cmp dword ptr [{HOST_CONTEXT:#x}],3
 je 0x15d13bc
 cmp dword ptr [{HOST_CONTEXT:#x}],{CONTEXT}
 jne 0x15d1504
 jmp 0x15d13bc

# Continue with the exact preparation's native base selection and creation.
host_map:
 cmp dword ptr [{HOST_CONTEXT:#x}],{CONTEXT}
 jne host_previous
 mov edi,offset host_path
 jmp 0x15d14db
host_previous:
 mov edi,0x15d262e
 jmp 0x15d14bf

# The existing receiver has already qualified the session and completed its
# digest-bound buffer. Preserve this context in the Windows-compatible inbox.
inbox_context:
 mov dword ptr [{inbox_suffix:#x}],{ordinary_magic:#x}
 pushfd
 cmp dword ptr [{LOBBY_CONTEXT:#x}],{CONTEXT}
 jne inbox_done
 mov dword ptr [{inbox_suffix:#x}],{encounter_magic:#x}
inbox_done:
 popfd
 jmp 0x15bf0ce

# Use the existing native campaign reader, typed admission receipt, ownership
# checks and faction restoration. The encounter changes the map paths only.
admit_base:
 mov edi,0xc3078a
 cmp dword ptr [{WORLD_CONTEXT:#x}],{CONTEXT}
 jne admit_base_done
 mov edi,offset world_path
admit_base_done:
 jmp 0xc30050

# The native CAM reader restores the original encounter mode. Keep one
# exact mode per context and leave the original location/path checks in place.
admit_mode:
 cmp dword ptr [{WORLD_CONTEXT:#x}],{CONTEXT}
 jne story_mode
 cmp dword ptr [ebp+0x14],2
 jne 0xc30220
 jmp 0xc301af
story_mode:
 cmp dword ptr [ebp+0x14],1
 jne 0xc30220
 jmp 0xc301af

admit_cam_path:
 mov eax,esi
 mov edx,0x3e
 cmp dword ptr [{WORLD_CONTEXT:#x}],{CONTEXT}
 jne 0xc301cc
 mov edx,{len(cached)}
 call 0xc30718
 test eax,eax
 jz 0xc30220
 mov edi,offset cached_path
 mov ecx,{len(cached)}
 cld
 repe cmpsb
 jne 0xc30220
 jmp 0xc301e3

admit_saved_path:
 cmp dword ptr [{WORLD_CONTEXT:#x}],{CONTEXT}
 jne admit_saved_previous
 push offset saved_path
 jmp 0xc301ee
admit_saved_previous:
 push 0xc30762
 jmp 0xc301ee

carry_context:
 cmp dword ptr [{WORLD_CONTEXT:#x}],3
 je 0x15d15eb
 cmp dword ptr [{WORLD_CONTEXT:#x}],{CONTEXT}
 je 0x15d15eb
 jmp 0x15d15f1

carried_context:
 cmp dword ptr [{WORLD_CONTEXT:#x}],3
 je 0x15d216a
 cmp dword ptr [{WORLD_CONTEXT:#x}],{CONTEXT}
 jne 0x15d2608
 jmp 0x15d216a

cache_path:
 mov eax,esi
 mov edx,0x3e
 cmp dword ptr [{WORLD_CONTEXT:#x}],{CONTEXT}
 jne 0x15d3111
 mov edx,{len(cached)}
 call 0x15d35e2
 test eax,eax
 jz 0x15d31d1
 mov edi,offset cached_path
 mov ecx,{len(cached)}
 cld
 repe cmpsb
 jne 0x15d31d1
 jmp 0x15d3131

carrier_context:
 dec eax
 cmp eax,{CONTEXT-1}
 setbe al
 jmp 0x15d214a

# The same authenticated Ready/Start hold and unused GameMain checks precede
# reuse of the existing admission/cache state.
reset_dispatch:
 cmp dword ptr [{LOBBY_CONTEXT:#x}],3
 je 0x15df80a
 cmp dword ptr [{LOBBY_CONTEXT:#x}],{CONTEXT}
 je 0x15df80a
 jmp 0x15df810

reset_context:
 cmp dword ptr [{LOBBY_CONTEXT:#x}],3
 je 0x15df00d
 cmp dword ptr [{LOBBY_CONTEXT:#x}],{CONTEXT}
 jne 0x15df1ce
 jmp 0x15df00d

{routes}
{destinations}
folded_path: .byte {','.join(map(str,folded))}
world_path: .byte {','.join(map(str,path))}
host_path: .byte {','.join(map(str,host_path))}
cached_path: .byte {','.join(map(str,cached))}
saved_path: .byte {','.join(map(str,saved_path))}
'''
    if authored:
        source = _authored_paths(_authored_lobby(source, previous))
    if authored_revisits:
        source = _authored_revisit_lobby(source)
    return assemble(source, address, 'lobby_encounter')


def _authored_revisit_lobby(source):
    """Carry the authored mode in the original lobby's exact staged filename."""
    stem=authored_base_name('MissionT01.sav').lower().split('t01')[0]
    separator=len(stem)-1
    mode=AUTHORED_LOBBY_MODE
    resume=capture.resume.DATA
    inbox_suffix=delivery.DATA+2052
    first=delivery.AUTHORED_RECEIVE_PREFIX[-1]
    revisit=delivery.AUTHORED_REVISIT_RECEIVE_PREFIX[-1]
    source=replace_once(source,f'lobby_encounter:\n mov dword ptr [{AUTHORED_LOBBY_CODE:#x}],0',
        f'lobby_encounter:\n mov dword ptr [{AUTHORED_LOBBY_CODE:#x}],0\n mov dword ptr [{mode:#x}],0')
    source=replace_once(source,f' mov ecx,{len(stem)}\n call',f' mov ecx,{separator}\n call')
    source=replace_once(source,' movzx edx,word ptr [esi]\n or edx,0x20',
        ' add esi,2\n movzx edx,word ptr [esi]\n or edx,0x20')
    source=replace_once(source,''' jnz authored_unknown
 ret
authored_unknown:''',f''' jnz authored_unknown
 cmp word ptr [ebx+{separator*2}],'-'
 je original_authored_alias
 cmp word ptr [ebx+{separator*2}],'_'
 jne authored_unknown
 mov dword ptr [{mode:#x}],1
 ret
original_authored_alias:
 mov dword ptr [{mode:#x}],3
 ret
authored_unknown:''')
    source=replace_once(source,f''' cmp dword ptr [{resume+20:#x}],3
 jne 0x15d1504
 mov eax,[{resume+28:#x}]''',f''' mov eax,[{resume+20:#x}]
 cmp eax,[{capture.EXPECTED_MODE:#x}]
 jne 0x15d1504
 cmp eax,3
 je host_authored_mode
 cmp eax,1
 jne 0x15d1504
host_authored_mode:
 mov [{mode:#x}],eax
 mov eax,[{resume+28:#x}]''')
    source=replace_once(source,f''' or eax,{first}
 mov [{inbox_suffix:#x}],eax''',f''' cmp dword ptr [{mode:#x}],1
 jne inbox_authored_fresh
 or eax,{revisit}
 jmp inbox_authored_type
inbox_authored_fresh:
 cmp dword ptr [{mode:#x}],3
 jne inbox_authored_done
 or eax,{first}
inbox_authored_type:
 mov [{inbox_suffix:#x}],eax
inbox_authored_done:''')
    source=replace_once(source,''' cmp dword ptr [ebp+0x14],3
 jne 0xc30220
 jmp 0xc301af
landscape_mode:''',f''' push eax
 mov eax,[{mode:#x}]
 cmp eax,1
 je admit_authored_mode
 cmp eax,3
 jne admit_authored_result
admit_authored_mode:
 cmp [ebp+0x14],eax
admit_authored_result:
 pop eax
 jne 0xc30220
 jmp 0xc301af
landscape_mode:''')
    source=replace_once(source,''' popad
 ret
invalid_authored_path:''',f''' cmp dword ptr [{mode:#x}],1
 jne authored_paths_done
 mov byte ptr [{AUTHORED_HOST_PATH+separator:#x}],'_'
 mov byte ptr [{AUTHORED_WORLD_PATH+2*separator:#x}],'_'
authored_paths_done:
 popad
 ret
invalid_authored_path:''')
    return source


def _authored_lobby(source, previous):
    """Derive the current authored code from the bounded native lobby path."""
    route = authored_base_name('MissionT01.sav').lower()
    stem, suffix = route.rsplit('t01',1)
    replay = f'''lobby_encounter:
 mov dword ptr [{AUTHORED_LOBBY_CODE:#x}],0
 cmp dword ptr [ebx-4],{len(BASE_NAME)}
 jne lobby_authored
 mov esi,ebx
 mov edi,offset folded_path
 mov ecx,{len(BASE_NAME)}
 call {previous['equal_map']:#x}
 test eax,eax
 jnz encounter_map_ready
lobby_authored:
 call authored_alias
 test eax,eax
 jz {previous['failed']:#x}
 call build_authored_paths
 mov [{AUTHORED_LOBBY_CODE:#x}],eax
encounter_map_ready:'''
    source = replace_once(source, f'''lobby_encounter:
 cmp dword ptr [ebx-4],{len(BASE_NAME)}
 jne {previous['failed']:#x}
 mov esi,ebx
 mov edi,offset folded_path
 mov ecx,{len(BASE_NAME)}
 call {previous['equal_map']:#x}
 test eax,eax
 jz {previous['failed']:#x}''', replay)
    tokens = [ord(code[0]) << 8 | int(code[1:])
              for code in sorted(checkpoint.SPECIAL_LOCATION_NAMES)]
    return source + f'''
.global authored_alias
# EBX is the entire native path, already bounded by the original lobby.
# Return the same finite typed code as native capture. No output on mismatch.
authored_alias:
 cmp dword ptr [ebx-4],{len(route)}
 jne authored_unknown
 mov esi,ebx
 mov edi,offset authored_stem
 mov ecx,{len(stem)}
 call {previous['equal_map']:#x}
 test eax,eax
 jz authored_unknown
 movzx edx,word ptr [esi]
 or edx,0x20
 cmp edx,'t'
 je authored_two_digits
 cmp edx,'z'
 jne authored_unknown
authored_two_digits:
 movzx eax,word ptr [esi+2]
 sub eax,'0'
 cmp eax,9
 ja authored_unknown
 imul eax,eax,10
 movzx ecx,word ptr [esi+4]
 sub ecx,'0'
 cmp ecx,9
 ja authored_unknown
 add eax,ecx
 sub edx,0x20
 shl edx,8
 or edx,eax
 add esi,6
 mov edi,offset authored_suffix
 mov ecx,{len(suffix)}
 call {previous['equal_map']:#x}
 test eax,eax
 jz authored_unknown
 mov eax,edx
 mov edi,offset authored_codes
 mov ecx,{len(tokens)}
 cld
 repne scasd
 jnz authored_unknown
 ret
authored_unknown:
 xor eax,eax
 ret
authored_stem: .byte {','.join(map(str,stem.encode('utf-16-le')))}
authored_suffix: .byte {','.join(map(str,suffix.encode('utf-16-le')))}
.balign 4
authored_codes: .long {','.join(map(str,tokens))}
'''


def _authored_paths(source):
    """Use one typed selection for the lobby, native CAM and staged World."""
    alias = authored_base_name('MissionT01.sav')
    cam = 'user/$$current$$/MissionT01.sav'
    save = 'user/alpha02-continuation/MissionT01.sav'
    resume = capture.resume.DATA
    inbox_suffix = delivery.DATA + 2052
    alias_code = AUTHORED_HOST_PATH+alias.index('T01')
    marker_type = delivery.AUTHORED_RECEIVE_PREFIX[-1]
    source = replace_once(source, ''' mov edi,offset host_path
 jmp 0x15d14db''', f''' mov edi,offset host_path
 cmp dword ptr [{resume+20:#x}],2
 je 0x15d14db
 cmp dword ptr [{resume+20:#x}],3
 jne 0x15d1504
 mov eax,[{resume+28:#x}]
 call build_authored_paths
 test eax,eax
 jz 0x15d1504
 mov edi,{AUTHORED_HOST_PATH:#x}
 jmp 0x15d14db''')
    source = replace_once(source, ' mov edx,{}\n call {:#x}\n test eax,eax\n jz world_done\n mov edi,offset world_path\n mov ecx,{}\n'.format(
        2*(len(BASE_NAME)+1), capture.READABLE, 2*(len(BASE_NAME)+1)),
        f''' cmp dword ptr [{AUTHORED_LOBBY_CODE:#x}],0
 jne authored_world_name
 mov edx,{2*(len(BASE_NAME)+1)}
 mov edi,offset world_path
 jmp compare_world_name
authored_world_name:
 mov edx,{2*(len(alias)+1)}
 mov edi,{AUTHORED_WORLD_PATH:#x}
compare_world_name:
 push edx
 push edi
 call {capture.READABLE:#x}
 pop edi
 pop ecx
 test eax,eax
 jz world_done
''')
    source = replace_once(source, ''' mov edi,offset world_path
admit_base_done:''', f''' mov edi,offset world_path
 cmp dword ptr [{AUTHORED_LOBBY_CODE:#x}],0
 je admit_base_done
 mov edi,{AUTHORED_WORLD_PATH:#x}
 # The native machine compares a fixed 98 bytes (the landscape base name); an authored alias is one
 # character shorter, so it would compare two bytes of unrelated String storage past the terminator.
 mov ecx,{2*(len(alias)+1)}
 jmp 0xc30055
admit_base_done:''')
    source = replace_once(source, f''' mov dword ptr [{inbox_suffix:#x}],{int.from_bytes(delivery.ENCOUNTER_RECEIVE_MAGIC[4:],'little'):#x}
inbox_done:''', f''' mov dword ptr [{inbox_suffix:#x}],{int.from_bytes(delivery.ENCOUNTER_RECEIVE_MAGIC[4:],'little'):#x}
 cmp dword ptr [{AUTHORED_LOBBY_CODE:#x}],0
 je inbox_done
 push eax
 mov eax,[{alias_code-1:#x}]
 and eax,0xffffff00
 or eax,{marker_type}
 mov [{inbox_suffix:#x}],eax
 pop eax
inbox_done:''')
    source = replace_once(source, ''' cmp dword ptr [ebp+0x14],2
 jne 0xc30220
 jmp 0xc301af
story_mode:''', f''' cmp dword ptr [{AUTHORED_LOBBY_CODE:#x}],0
 je landscape_mode
 cmp dword ptr [ebp+0x14],3
 jne 0xc30220
 jmp 0xc301af
landscape_mode:
 cmp dword ptr [ebp+0x14],2
 jne 0xc30220
 jmp 0xc301af
story_mode:''')
    source = replace_once(source, ''' push offset saved_path
 jmp 0xc301ee''', f''' cmp dword ptr [{AUTHORED_LOBBY_CODE:#x}],0
 jne admit_authored_saved_path
 push offset saved_path
 jmp 0xc301ee
admit_authored_saved_path:
 push {AUTHORED_SAVED_PATH:#x}
 jmp 0xc301ee''')
    random_bytes = 2*(len(capture.CACHED)+1)
    authored_bytes = 2*(len(cam)+1)
    for name, readable, refuse in (
        ('admit', 0xc30718, 0xc30220), ('cache', 0x15d35e2, 0x15d31d1)
    ):
        original = f''' mov edx,{random_bytes}
 call {readable:#x}
 test eax,eax
 jz {refuse:#x}
 mov edi,offset cached_path
 mov ecx,{random_bytes}'''
        source = replace_once(source, original, f''' cmp dword ptr [{AUTHORED_LOBBY_CODE:#x}],0
 jne {name}_authored_cam
 mov edx,{random_bytes}
 mov edi,offset cached_path
 jmp {name}_compare_cam
{name}_authored_cam:
 mov edx,{authored_bytes}
 mov edi,{AUTHORED_CAM_PATH:#x}
{name}_compare_cam:
 push edx
 push edi
 call {readable:#x}
 pop edi
 pop ecx
 test eax,eax
 jz {refuse:#x}''')

    templates = []
    fills = []
    for label, address, path, width in (
        ('host', AUTHORED_HOST_PATH, alias, 1), ('world', AUTHORED_WORLD_PATH, alias, 2),
        ('cam', AUTHORED_CAM_PATH, cam, 2), ('saved', AUTHORED_SAVED_PATH, save, 1)
    ):
        encoded = (path+'\0').encode('ascii' if width==1 else 'utf-16-le')
        templates.append(f'{label}_template: .byte '+','.join(map(str,encoded)))
        at = address+width*path.index('T01')
        fills.append(f''' mov edi,{address:#x}
 mov esi,offset {label}_template
 mov ecx,{len(encoded)}
 rep movsb
 mov eax,ebp''')
        for index in range(3):
            fills.append(f' mov byte ptr [{at+width*index:#x}],al')
            if index<2:
                fills.append(' shr eax,8')
        if label=='cam':
            # The game spells the cache of a Z map missionZ01.sav (T maps MissionT01.sav).
            fills.append(f''' cmp byte ptr [{at:#x}],'Z'
 jne cam_case_done
 mov byte ptr [{address+width*path.index('Mission'):#x}],'m'
cam_case_done:''')
    return source + f'''
.global build_authored_paths
# EAX is the typed map code. Keep the original registers and return the
# same code on success. An invalid code leaves the staging buffers alone.
build_authored_paths:
 pushad
 mov edi,offset authored_codes
 mov ecx,{len(checkpoint.SPECIAL_LOCATION_NAMES)}
 cld
 repne scasd
 jnz invalid_authored_path
 movzx ecx,ah
 movzx eax,al
 xor edx,edx
 mov ebx,10
 div ebx
 add eax,'0'
 add edx,'0'
 shl eax,8
 shl edx,16
 or ecx,eax
 or ecx,edx
 mov ebp,ecx
{chr(10).join(fills)}
 popad
 ret
invalid_authored_path:
 popad
 xor eax,eax
 ret
{chr(10).join(templates)}
'''


def overlay(raw):
    """Build the private entry candidate from the exact live-capture image."""
    if capture.sha(raw)!=PARENT_SHA:
        raise ValueError('Exact reviewed original encounter-capture image required')
    meta=capture.layout.inspect(raw)
    last=meta['sections'][-1]
    if (0x400000+meta['size_of_image']!=ADDRESS
            or last['raw']+last['raw_size']!=len(raw) or last['flags']!=0x60000020):
        raise ValueError('Exact executable encounter entry tail required')
    machine,symbols=selectors()
    if len(machine)>4096:
        raise ValueError('Bounded encounter admission page required')
    offset=capture.transition.fidelity.session.lifecycle.offset
    result=bytearray(raw)
    for label,site,original in SELECTOR_HOOKS:
        expected=bytes.fromhex(original)
        width=len(expected)
        at=offset(raw,site,width)
        if raw[at:at+width]!=expected:
            raise ValueError('Exact native encounter admission seam required for '+label)
        result[at:at+width]=b'\xe9'+struct.pack('<i',symbols[label]-site-5)+b'\x90'*(width-5)
    result+=machine+bytes(4096-len(machine))
    for field in (8,16):
        struct.pack_into('<I',result,last['header']+field,last['raw_size']+4096)
    optional=struct.unpack_from('<I',raw,60)[0]+24
    for field in (4,56):
        at=optional+field
        struct.pack_into('<I',result,at,struct.unpack_from('<I',raw,at)[0]+4096)
    result=bytes(result)
    capture.layout.inspect(result)
    return result
