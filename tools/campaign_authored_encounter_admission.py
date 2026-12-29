"""Build the isolated authored-encounter native admission over the exact test PE."""

import struct

from tools import campaign_capture_size as parent
from tools import campaign_encounter_admission as admission
from tools import campaign_encounter_capture as capture
from tools import campaign_pe_layout as layout
from tools.campaign_freeport_debrief_patch import assemble


ADDRESS = 0x161e000
PAGE = 4096
RETURN_ADDRESS = ADDRESS + 0x500
ADMISSION_ADDRESS = ADDRESS + 0x600
REVISIT_RETURN_ADDRESS = ADDRESS + 0x538
REVISIT_ADMISSION_ADDRESS = ADDRESS + 0x620
PARENT_SHA = parent.IMAGE_SHA
IMAGE_SHA = '063c55915be9fe6a7d9758ed48b7a66d4b1e54c1890f34e0fd2666d487db381b'
REVISIT_IMAGE_SHA = 'ac1385ad6652598c400eea4373dfe215953e403697c116977089b8f7e9ffd7bd'
SHARED_DEFEAT_REVISIT_SHA = '0babd4f9bb804a49f53439a4f73e65c3e1903152daa45e2ab8e96cba579ac592'
RETURN_MODE_ROUTES = (
    ('scope_mode', 0x16173a7, '837f14020f84b3000000', 'edi', 0x1617464, 0x16173b1),
    ('binding_mode', 0x16175ca, '837f14020f85a2000000', 'edi', 0x16175d4, 0x1617676),
    ('placement_mode', 0x1617a02, '83781402751b', 'eax', 0x1617a08, 0x1617a23),
    ('signal_mode', 0x161803a, '8379140275c6', 'ecx', 0x1618040, 0x1618006),
)
REVISIT_RETURN_MODE_ROUTES = RETURN_MODE_ROUTES + (
    ('commit_mode', 0x16191fa, '837814020f8534010000', 'eax', 0x1619204, 0x1619338),
)


def _jump(target, site, width):
    return b'\xe9'+struct.pack('<i',target-site-5)+b'\x90'*(width-5)


def return_modes(*, authored_revisits=False, address=None):
    """Qualify the original running encounter mode after normal pairing."""
    sections = []
    routes=REVISIT_RETURN_MODE_ROUTES if authored_revisits else RETURN_MODE_ROUTES
    for label, _, _, reg, yes, no in routes:
        if authored_revisits:
            sections.append(f'''
.global {label}
{label}:
 push edx
 mov edx,[{reg}+0x14]
 call compare_return_mode
 pop edx
 je {yes:#x}
 jmp {no:#x}
''')
            continue
        sections.append(f'''
.global {label}
{label}:
 cmp dword ptr [{admission.AUTHORED_LOBBY_CODE:#x}],0
 jne {label}_authored
 cmp dword ptr [{reg}+0x14],2
 je {yes:#x}
 jmp {no:#x}
{label}_authored:
 cmp dword ptr [{reg}+0x14],3
 je {yes:#x}
 jmp {no:#x}
''')
    if authored_revisits:
        sections.append(f'''
compare_return_mode:
 cmp dword ptr [{admission.WORLD_CONTEXT:#x}],{admission.CONTEXT}
 jne landscape_return_mode
 cmp dword ptr [{admission.AUTHORED_LOBBY_CODE:#x}],0
 jne authored_return_mode
landscape_return_mode:
 cmp edx,2
 ret
authored_return_mode:
 push eax
 mov eax,[{admission.AUTHORED_LOBBY_MODE:#x}]
 cmp eax,1
 je check_authored_return_mode
 cmp eax,3
 jne return_after_mode_check
check_authored_return_mode:
 cmp edx,eax
return_after_mode_check:
 pop eax
 ret
''')
    if address is None:
        address=REVISIT_RETURN_ADDRESS if authored_revisits else RETURN_ADDRESS
    return assemble('.intel_syntax noprefix\n.section .text,"ax"\n'+''.join(sections),address,'scope_mode')


def overlay(raw, *, authored_revisits=False):
    """Preserve warm destinations while admitting the selected authored mode."""
    if type(authored_revisits) is not bool:
        raise ValueError('Explicit native authored revisit composition required')
    parent_sha=capture.sha(raw)
    if parent_sha==PARENT_SHA:
        address=ADDRESS
        expected_sha=REVISIT_IMAGE_SHA if authored_revisits else IMAGE_SHA
    elif authored_revisits:
        from tools import campaign_encounter_defeat as defeat
        if parent_sha!=defeat.IMAGE_SHA:
            raise ValueError('Exact reviewed campaign test predecessor required')
        address=defeat.ADDRESS+defeat.SIZE
        expected_sha=SHARED_DEFEAT_REVISIT_SHA
    else:
        raise ValueError('Exact reviewed campaign test predecessor required')
    meta=layout.inspect(raw)
    last=meta['sections'][-1]
    if (0x400000+meta['size_of_image']!=address
            or 0x400000+last['rva']+last['raw_size']!=address
            or last['raw']+last['raw_size']!=len(raw) or last['flags']!=0x60000020):
        raise ValueError('Exact executable native authored tail required')
    offset=capture.transition.fidelity.session.lifecycle.offset
    start=admission.AUTHORED_LOBBY_CODE
    size=admission.AUTHORED_SAVED_PATH+64-start
    at=offset(raw,start,size)
    if raw[at:at+size]!=bytes(size):
        raise ValueError('Original unused lobby data required')
    if authored_revisits:
        at=offset(raw,capture.EXPECTED_MODE,4)
        if raw[at:at+4]!=bytes(4):
            raise ValueError('Original unused encounter selection mode required')

    result=bytearray(raw)
    machine=bytearray(PAGE)
    relocation=address-ADDRESS
    return_address=relocation+(REVISIT_RETURN_ADDRESS if authored_revisits else RETURN_ADDRESS)
    admission_address=relocation+(REVISIT_ADMISSION_ADDRESS if authored_revisits else ADMISSION_ADDRESS)
    for build,hooks,start,limit in (
        (capture.code,capture.HOOKS,address,return_address),
        (admission.selectors,admission.SELECTOR_HOOKS,admission_address,address+PAGE),
    ):
        _,old=build()
        revised,new=build(authored=True,authored_revisits=authored_revisits,address=start)
        if not 0<len(revised)<=limit-start:
            raise ValueError('Bounded authored capture and admission code required')
        machine[start-address:start-address+len(revised)]=revised
        for label,site,original in hooks:
            width=len(bytes.fromhex(original))
            at=offset(raw,site,width)
            if raw[at:at+width]!=_jump(old[label],site,width):
                raise ValueError(f'Exact native authored predecessor branch required at {site:#x}')
            if label not in ('guest_destination','host_destination'):
                result[at:at+width]=_jump(new[label],site,width)

    modes,labels=return_modes(authored_revisits=authored_revisits,address=return_address)
    if not 0<len(modes)<=admission_address-return_address:
        raise ValueError('Bounded authored encounter return guards required')
    machine[return_address-address:return_address-address+len(modes)]=modes
    routes=REVISIT_RETURN_MODE_ROUTES if authored_revisits else RETURN_MODE_ROUTES
    for label,site,original,_,_,_ in routes:
        expected=bytes.fromhex(original)
        at=offset(raw,site,len(expected))
        if raw[at:at+len(expected)]!=expected:
            raise ValueError(f'Exact native encounter return mode guard required at {site:#x}')
        result[at:at+len(expected)]=_jump(labels[label],site,len(expected))

    result+=machine
    for field in (8,16):
        struct.pack_into('<I',result,last['header']+field,last['raw_size']+PAGE)
    optional=struct.unpack_from('<I',raw,60)[0]+24
    for field in (4,56):
        at=optional+field
        struct.pack_into('<I',result,at,struct.unpack_from('<I',raw,at)[0]+PAGE)
    result=bytes(result)
    layout.inspect(result)
    if capture.sha(result)!=expected_sha:
        raise ValueError('Exact authored encounter admission image required')
    return result
