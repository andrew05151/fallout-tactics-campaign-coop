"""Static source composition for the four pinned Alpha02 development contexts.

Each saved context owns separate RX helpers and RW state. Native hooks have one
owner: a register/flags preserving router. No game-memory writes, code swapping,
new networking or campaign serialization. Private checkpoint descriptors remain
finite; this is not the finished New/Load/Join product.
"""
import re
import struct

from tools import campaign_unified_sources as sources
from tools.campaign_freeport_debrief_patch import assemble

BASE = sources.BASE
ROUTER, STATE = 0xd00000, 0xd02000
CONTEXTS = ('mission1-menu', 'bunker-barter', 'freeport', 'rockfalls')
# Whole native instruction spans taken from the accepted transformer contracts.
HOOKS = ((0x455830,6),(0x455860,5),(0x455870,5),(0x455880,8),
         (0x456f20,6),(0x457058,6),(0x477131,6),(0x47723b,5),(0x4772cc,8),
         (0x4cfea0,5),(0x4cffd0,9),(0x4d0000,7),(0x4d0ab0,7),
         (0x4e05fb,10),(0x4e8280,7),(0x4e8900,7),(0x4e9065,5),
         (0x4eb3e8,8),(0x4f51d1,6),(0x4f54c1,6),(0x4fbf76,6),(0x4fcaff,5),
         (0x5599ed,10),(0x632ed0,7),(0x636e63,5),(0x636e93,5),(0x637619,5),
         (0x638bb5,5),(0x67ee30,6),(0x684e6e,6),(0x684fb7,5),
         (0x685858,5),(0x688207,5),(0x688290,6),(0x6a243e,5),
         (0x6a2fd7,5),(0x6a3039,7),(0x6c0458,6),(0x7aa4c1,6))
CALLBACKS = (0x6c038c, 0x6c04c2)
BASE_PATHS = ('', 'missions/alpha02-continuation/Bunker-Base.mis',
              'missions/alpha02-continuation/Freeport-Base.mis',
              'missions/alpha02-continuation/RockFalls-Base.mis')


def regions(image):
    return [(s.address, s.address+max(s.size,s.raw_size))
            for s in sources.sections(image) if s.address >= 0x91f000]


def relocate(value, image, delta):
    return value+delta if any(lo <= value < hi for lo,hi in regions(image)) else value


def relocate_source(text, image, delta):
    changes = []
    def number(match):
        token = match.group()
        value = int(token, 16 if token.lower().startswith('0x') else 10)
        revised = relocate(value, image, delta)
        if revised != value:
            changes.append((value, revised))
        return hex(revised) if revised != value else token
    # Keep comments and quoted strings exact, including diagnostic path names.
    result = []
    for line in text.splitlines(keepends=True):
        pieces = re.split(r'("(?:[^"\\]|\\.)*"|#[^\n]*)', line)
        for i in range(0,len(pieces),2):
            pieces[i] = re.sub(r'(?<![\w.])(?:0[xX][0-9a-fA-F]+|[0-9]+)(?!\w)',
                               number, pieces[i])
        result.append(''.join(pieces))
    return ''.join(result), sorted(set(changes))


def branch(raw, address):
    if raw[0] not in (0xe8,0xe9) or raw[5:] != b'\x90'*(len(raw)-5):
        raise ValueError(f'Expected whole rel32 hook at {address:#x}')
    return raw[0], address+5+struct.unpack_from('<i',raw,1)[0]


def fallback(raw, address, call_hook):
    """Original instructions at a router, preserving original relative targets."""
    if raw[0] in (0xe8,0xe9):
        op,target = branch(raw,address)
        if call_hook:
            if op != 0xe8:
                raise ValueError('CALL router cannot forward an original JMP')
            return f' jmp {target:#x}\n'
        # Keep the exact original return identity when a JMP router replaces a
        # native CALL. A CALL from the router would return into helper space.
        return (f' push {address+5:#x}\n' if op == 0xe8 else '')+f' jmp {target:#x}\n'
    if len(raw) == 8 and raw[:4] == bytes.fromhex('8b4b08e8'):
        # Original speech child construction: MOV ECX,[EBX+8]; CALL rel32.
        # Both instructions must retain their native meaning after relocation.
        target = address+8+struct.unpack_from('<i',raw,4)[0]
        return f' mov ecx,[ebx+8]\n push {address+8:#x}\n jmp {target:#x}\n'
    if len(raw) == 6 and raw[:2] in (b'\x0f\x84',b'\x0f\x85'):
        target = address+6+struct.unpack_from('<i',raw,2)[0]
        return f' {"je" if raw[1] == 0x84 else "jne"} {target:#x}\n jmp {address+6:#x}\n'
    if call_hook:
        if raw[:2] != b'\xff\x15' or len(raw) != 6:
            raise ValueError('Unknown original indirect CALL')
        return f' jmp dword ptr [{struct.unpack_from("<I",raw,2)[0]:#x}]\n'
    return ' .byte '+','.join(map(str,raw))+f'\n jmp {address+len(raw):#x}\n'


def selector():
    """Read native loader's filename String before forwarding its original CALL."""
    body = f'''
 pushad
 mov dword ptr [{STATE:#x}],0
 mov eax,[esp+40]
 cmp eax,0x10000
 jb selected
 push 4
 push eax
 call dword ptr [0x7fc13c]
 test eax,eax
 jnz selected
 mov eax,[esp+40]
 mov esi,[eax]
'''
    for i,path in enumerate(BASE_PATHS[1:],1):
        size = len((path+'\0').encode('utf-16-le'))
        body += f'''
 push {size}
 push esi
 call dword ptr [0x7fc13c]
 test eax,eax
 jnz next_{i}
 push esi
 mov edi,offset path_{i}
 mov ecx,{size}
 cld
 repe cmpsb
 pop esi
 jne next_{i}
 mov dword ptr [{STATE:#x}],{i}
 jmp selected
next_{i}:
'''
    return body+'selected:\n popad\n'


def compose(baseline, builds):
    if tuple(builds) != CONTEXTS:
        raise ValueError('All four pinned source contexts, in explicit order, required')
    images = [builds[name][0] for name in CONTEXTS]
    inventories = [sources.inventory(baseline,*builds[name]) for name in CONTEXTS]
    out = bytearray(images[0])
    p,opt,table = sources.pe._headers(out)
    count = struct.unpack_from('<H',out,p+6)[0]
    source_ledger = []
    native_ledger = []

    def append(name,address,content,flags,size=None):
        nonlocal count
        size = len(content) if size is None else size
        capacity = (max(len(content),size)+4095)&~4095
        head = table+count*40
        if head+40 > struct.unpack_from('<I',out,opt+60)[0] or out[head:head+40] != bytes(40):
            raise ValueError('Unused native PE section header required')
        for s in sources.sections(out):
            if address < s.address+max(s.size,s.raw_size) and s.address < address+capacity:
                raise ValueError('Overlapping composed section '+name)
        at = len(out)
        if at%4096 or address%4096 or len(name)>8:
            raise ValueError('Aligned finite extension section required')
        out.extend(content+bytes(capacity-len(content)))
        struct.pack_into('<8sIIIIIIHHI',out,head,name.encode(),size,address-BASE,
                         capacity,at,0,0,0,0,flags)
        count += 1
        struct.pack_into('<H',out,p+6,count)
        field = 4 if flags & 0x20000000 else 8
        struct.pack_into('<I',out,opt+field,struct.unpack_from('<I',out,opt+field)[0]+capacity)
        struct.pack_into('<I',out,opt+56,max(struct.unpack_from('<I',out,opt+56)[0],address-BASE+capacity))

    for i,name in enumerate(CONTEXTS[1:],1):
        image,emitted = builds[name]
        delta = i*0x100000
        for section in sources.sections(image):
            if section.address < 0x91f000:
                continue
            original = image[section.raw:section.raw+section.raw_size]
            revised = bytearray(original)
            fragments = []
            if section.flags & 0x20000000:
                record = next(h for h in inventories[i]['helpers'] if h['address'] == section.address)
                for fragment in record['fragments']:
                    source = next(s for s in reversed(emitted) if s.address == fragment['address']
                                  and sources.sha(s.machine) == fragment['machine_sha256'])
                    address = source.address+delta
                    if source.rebuild:
                        machine = source.rebuild(address)
                        changes = []
                    else:
                        text,changes = relocate_source(source.text,image,delta)
                        machine,_ = assemble(text,address,source.entry)
                    if len(machine) != len(source.machine):
                        raise ValueError('Relocation changed helper layout')
                    offset = source.address-section.address
                    revised[offset:offset+len(machine)] = machine
                    fragments.append(dict(address=address, bytes=len(machine),
                                          source_sha256=fragment['source_sha256'],
                                          machine_sha256=sources.sha(machine), references=changes))
            elif any(original):
                expected = bytearray(len(original))
                # The accepted saved-load observer's pointer-free ring header.
                struct.pack_into('<4I',expected,0x100,0x31444c53,0,192,16)
                if section.address != 0x91f000 or original != bytes(expected):
                    raise ValueError('Initialized private writable state needs explicit relocation')
            append(f'.u{i}{len(source_ledger):02}',section.address+delta,bytes(revised),
                   section.flags, max(section.size,4096) if not section.flags & 0x20000000 else section.size)
            source_ledger.append(dict(context=name, section=section.name,
                                      original_address=section.address, address=section.address+delta,
                                      fragments=fragments))

    # Prove all native changes are accounted for before writing a router.
    allowed = {at-BASE+j for at,size in HOOKS for j in range(size)}
    allowed.update(at-BASE+j for at in CALLBACKS for j in range(4))
    for image in images:
        for s in sources.sections(baseline):
            if s.flags & 0x20000000:
                for offset in range(s.raw,s.raw+s.raw_size):
                    if image[offset] != baseline[offset] and offset not in allowed:
                        raise ValueError(f'Unowned native patch byte at file {offset:#x}')

    asm = '.intel_syntax noprefix\n.section .text,"ax"\n.global route\nroute:\n'
    for at,size in HOOKS:
        before = baseline[at-BASE:at-BASE+size]
        targets = []
        for i,image in enumerate(images):
            raw = image[at-BASE:at-BASE+size]
            if raw != before:
                op,target = branch(raw,at)
                if not any(lo <= target < hi for lo,hi in regions(image)):
                    raise ValueError('Hook target is outside qualified helper regions')
                targets.append((i,op,relocate(target,image,i*0x100000)))
        if not targets:
            continue
        if len({v[1] for v in targets}) != 1:
            raise ValueError('Mixed native CALL/JMP ownership')
        opcode = targets[0][1]
        label = f'hook_{at:x}'
        asm += f'{label}:\n pushfd\n'
        if at == 0x636e63:
            asm += selector()
        # The original menu hook is context independent and must remain usable
        # after returning from any saved mission.
        if at == 0x6c0458:
            asm += f' popfd\n jmp {targets[0][2]:#x}\n'
        else:
            for i,_,target in targets:
                asm += f' cmp dword ptr [{STATE:#x}],{i}\n je {label}_c{i}\n'
            asm += ' popfd\n'+fallback(before,at,opcode==0xe8)
            for i,_,target in targets:
                asm += f'{label}_c{i}:\n popfd\n jmp {target:#x}\n'
        native_ledger.append(dict(address=at, bytes=size, opcode=opcode, label=label,
                                  targets=[dict(context=CONTEXTS[i],address=t) for i,_,t in targets]))
    for i,path in enumerate(BASE_PATHS[1:],1):
        asm += f'path_{i}:\n .byte '+','.join(map(str,(path+'\0').encode('utf-16-le')))+'\n'
    machine,symbols = assemble(asm,ROUTER,'route')
    if len(machine)>8192:
        raise ValueError('Finite native router exceeds two RX pages')
    append('.uroute',ROUTER,machine,0x60000020)
    append('.ustate',STATE,bytes(4096),0xc0000040)
    for hook in native_ledger:
        at = hook['address']
        out[at-BASE:at-BASE+hook['bytes']] = bytes([hook['opcode']])+struct.pack(
            '<i',symbols[hook['label']]-at-5)+b'\x90'*(hook['bytes']-5)
        hook['router'] = symbols[hook['label']]
    return bytes(out),dict(status='DEVELOPMENT ONLY — runtime and workflow acceptance pending',
                           baseline_sha256=sources.sha(baseline), executable_sha256=sources.sha(out),
                           inputs={n:inventories[i]['image_sha256'] for i,n in enumerate(CONTEXTS)},
                           contexts=source_ledger,hooks=native_ledger,state_address=STATE,
                           router_address=ROUTER,router_bytes=len(machine),
                           router_sha256=sources.sha(machine),router_source_sha256=sources.sha(asm.encode())),asm
