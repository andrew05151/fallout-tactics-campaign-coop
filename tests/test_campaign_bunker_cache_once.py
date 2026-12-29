"""Execute the real early initializer, append seam and wrapper under i386.

The stock counter-one loop is copied unchanged except its optional CALL target.
4e22d0 is an explicit append/ordinal/empty-queue fixture, not the native allocator.
These tests establish emitted-code behavior, not native Wine/Windows acceptance.
"""
from pathlib import Path
import hashlib
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import campaign_bunker_cache_once as p
from tools import campaign_freeport_terminal_alpha as freeport
from tools import campaign_saved_world_cache_once as tactical

ROOT = Path(__file__).resolve().parents[1]
STOCK = ROOT/'game/app/BOS.exe'
SOURCE = ROOT/'poc/alpha02-goal08/work/terminal-winpe2-focus-v3-closure/candidate.exe'
TACTICAL_PARENT = (ROOT/'poc/alpha02-goal08/work/winpe7-encounter-return-integrated-v1'
                   /'host-game/BOS.exe')
LOOP, TAIL = 0x4fca46, 0x4fcaae
CACHE_REGION_BYTES = 6 * 123  # Test both the original and repeated append of three rows.


def execute(*, owners=(1,), guarded=True, mutation='', abi=None, initial_counter=0,
            freeport_load=False, tactical_context=None):
    extra = []
    if tactical_context is not None:
        context = tactical_context
        mission = {3: 'mission03.sav', 4: 'random.sav'}[context]
        admission, data = tactical.entry.ADMISSION, tactical.entry.DATA
        native = TACTICAL_PARENT.read_bytes()
        assert hashlib.sha256(native).hexdigest() == tactical.parent.IMAGE_SHA
        initializer_at = tactical.entry.PAGES['cache']
        cache_size = len(tactical.entry.code()[0]['cache'][0])
        cache_at = tactical.offset(native,initializer_at,cache_size)
        initializer = native[cache_at:cache_at+cache_size]
        wrapper_at, wrapper = tactical.ADDRESS, tactical.code()[0]
        routes_at = tactical.encounter.ADDRESS
        routes_size = len(tactical.encounter.selectors()[0])
        routes = tactical.offset(native,routes_at,routes_size)
        extra.append((routes_at,'encounter_routes',native[routes:routes+routes_size]))
    elif freeport_load:
        context, mission = 2, 'mission02.sav'
        admission, data = freeport.freeport.ADMISSION, freeport.freeport.DATA
        initializer_at, initializer = freeport.freeport.CACHE, freeport.initializer()[0]
        wrapper_at, wrapper = freeport.ADDRESS, freeport.code()[0]
    else:
        context, mission = 1, 'bunker01.sav'
        admission, data = p.ADMISSION, p.INIT
        initializer_at, initializer = p.INITIALIZER, p.initializer()[0]
        wrapper_at, wrapper = p.ADDRESS, p.code()[0]
    humans = [(owner, slot, 0) for owner, slot in zip(owners, (953, 971, 994, 976, 977))]
    # Two NPCs on one roster and one on a distant roster exercise all-Player
    # validation and native ordinals; one NPC is dead and must still be indexed.
    actors = humans + [(2, 70, 6), (2, 76, 226), (17, 85, 3)]
    groups = {owner: [] for owner in range(39)}
    for index, row in enumerate(actors):
        groups[row[0]].append((index, *row))
    code = f'''.intel_syntax noprefix
.equ I,{data:#x}
.equ D,{p.DATA:#x}
.equ S,{admission:#x}
.section .start,"ax"
.global _start
_start:
 mov [initial_sp],esp
 mov dword ptr [0x948000],1
 mov dword ptr [0xd02000],{context}
 mov dword ptr [0x8bc564],offset world
 mov dword ptr [0x8bc384],offset game
 mov dword ptr [0x8bdd2c],offset manager
 mov byte ptr [0x8bd851],1
 mov dword ptr [0x7fc13c],offset readable
 mov dword ptr [game],0x801ac8
 mov dword ptr [game+0xfe],offset client
 mov dword ptr [manager+0x10],offset map_name
 mov dword ptr [S],3
 mov dword ptr [S+16],offset world
 mov dword ptr [S+20],offset client
 mov dword ptr [S+164],3
 mov dword ptr [world+0x733],offset players
 mov dword ptr [world+0x737],offset players+39*349
 mov dword ptr [world+0x743],offset registry
 mov dword ptr [world+0x747],offset registry+1024*8
 mov byte ptr [world+0x7c9],1
 mov dword ptr [0xd1b03c],offset world
 mov dword ptr [0xd1b0a8],{len(humans)}
'''
    for index, (owner, slot, generation) in enumerate(humans):
        code += f'''
 mov dword ptr [0xd1b0b0+{index}*12],{slot*65536+generation}
 mov dword ptr [0xd1b0b4+{index}*12],{owner}
'''
    for owner, rows in groups.items():
        player, head = f'players+{owner}*349', f'nodes+{owner}*48'
        cache = f'caches+{owner}*{CACHE_REGION_BYTES}'
        code += f'''
 mov dword ptr [{player}],0x80942c
 mov dword ptr [{player}+0x3b],{owner}
 mov dword ptr [{player}+0x159],{2 if owner in (1,38) else 1}
 mov byte ptr [{player}+4],{int(owner in (1,38))}
 mov byte ptr [{player}+0x12c],{int(owner in (1,38))}
 mov dword ptr [{player}+0x4b],offset {head}
 mov dword ptr [{player}+0x4f],{len(rows)}
 mov dword ptr [{head}],offset {head}+{12 if rows else 0}
 mov dword ptr [{head}+4],offset {head}+{12*len(rows)}
 mov dword ptr [{player}+0x14d],offset {cache}
 mov dword ptr [{player}+0x151],offset {cache}
 mov dword ptr [{player}+0x155],offset {cache}
'''
        for ordinal, (index, _, slot, generation) in enumerate(rows):
            node, actor = f'{head}+{12*(ordinal+1)}', f'actors+{index}*0x1100'
            next_at = 0 if ordinal+1 == len(rows) else 12*(ordinal+2)
            code += f'''
 mov dword ptr [{node}],offset {head}+{next_at}
 mov dword ptr [{node}+4],offset {head}+{12*ordinal}
 mov dword ptr [{node}+8],{slot*65536+generation}
 mov dword ptr [registry+{slot}*8],offset {actor}
 mov word ptr [registry+{slot}*8+6],{generation}
 mov dword ptr [{actor}],0x80c1d0
 mov dword ptr [{actor}+0x146],{slot*65536+generation}
 mov dword ptr [{actor}+0x163],{owner}
 mov dword ptr [{actor}+0x281],{-5 if slot == 76 else 30}
 mov dword ptr [{actor}+0xff9],99
'''
    code += f'''
 mov dword ptr [world+0x2eb],{initial_counter}
 mov ecx,offset world
 call {initializer_at:#x}
 cmp dword ptr [I],3
 jne failed
 cmp dword ptr [I+16],1
 jne failed
 cmp dword ptr [I+48],{initial_counter}
 jne failed
 cmp dword ptr [builder_calls],{sum(bool(v) for v in groups.values())}
 jne failed
 mov dword ptr [world+0x2eb],1
 {mutation}
 mov esi,offset caches
 mov edi,offset cache_before
 mov ecx,39*{CACHE_REGION_BYTES}
 cld
 rep movsb
'''
    if abi:
        code += abi_program(abi)
    else:
        code += f'''
 mov ebp,0x11223344
 mov ebx,0x22334455
 mov edi,0x33445566
 mov esi,offset world
 call {LOOP:#x}
 cmp esp,[initial_sp]
 jne failed
 cmp ebp,0x11223344
 jne failed
 cmp ebx,0x22334455
 jne failed
 cmp edi,0x33445566
 jne failed
 cmp esi,offset world
 jne failed
 cmp dword ptr [native_test_calls],39
 jne failed
 cmp dword ptr [native_other_calls],39
 jne failed
 cmp dword ptr [tail_calls],1
 jne failed
'''
        skip = guarded and not mutation
        code += f'''
 cmp dword ptr [D],{39 if guarded else 0}
 jne failed
 cmp dword ptr [D+4],{39 if skip else 0}
 jne failed
 cmp dword ptr [D+8],{39 if guarded and not skip else 0}
 jne failed
 cmp dword ptr [builder_calls],{sum(bool(v) for v in groups.values()) + (0 if skip else 39)}
 jne failed
'''
        for owner, rows in groups.items():
            count = len(rows) * (1 if skip else 2)
            code += f'''
 mov eax,[players+{owner}*349+0x151]
 sub eax,[players+{owner}*349+0x14d]
 cmp eax,{count*123}
 jne failed
'''
            if rows:
                code += f'''
 mov esi,offset caches+{owner}*{CACHE_REGION_BYTES}
 mov edi,offset cache_before+{owner}*{CACHE_REGION_BYTES}
 mov ecx,{len(rows)*123}
 cld
 repe cmpsb
 jne failed
'''
            for ordinal, (index, _, slot, generation) in enumerate(rows):
                code += f'''
 cmp dword ptr [actors+{index}*0x1100+0xff9],{ordinal if skip else ordinal+len(rows)}
 jne failed
 cmp dword ptr [actors+{index}*0x1100+0x281],{-5 if slot == 76 else 30}
 jne failed
 cmp dword ptr [actors+{index}*0x1100+0x163],{owner}
 jne failed
 cmp dword ptr [actors+{index}*0x1100+0x146],{slot*65536+generation}
 jne failed
'''
    code += '''
 mov eax,1
 xor ebx,ebx
 int 0x80
failed:
 mov eax,1
 mov ebx,1
 int 0x80
readable:
 xor eax,eax
 ret 8
.section .native_ready,"ax"
 mov eax,1
 ret
.section .builder,"ax"
 pushfd
 pop dword ptr [builder_flags]
 cmp dword ptr [abi_active],0
 jne abi_builder
 pushad
 inc dword ptr [builder_calls]
 mov esi,ecx
 mov ecx,[esi+0x4f]
 test ecx,ecx
 jz builder_done
 mov edi,[esi+0x151]
 mov eax,edi
 sub eax,[esi+0x14d]
 xor edx,edx
 mov ebx,123
 div ebx
 mov ebx,eax
 mov ebp,[esi+0x4b]
 mov ebp,[ebp]
builder_loop:
 # Append at the prior end; never reset the vector to its beginning.
 mov eax,[ebp+8]
 mov [edi],eax
 shr eax,16
 mov edx,[registry+eax*8]
 mov [edx+0xff9],ebx
 mov dword ptr [edi+0x6c],offset child_empty
 mov dword ptr [edi+0x70],offset child_empty
 mov dword ptr [edi+0x74],offset child_empty
 add edi,123
 inc ebx
 mov ebp,[ebp]
 dec ecx
 jnz builder_loop
 mov [esi+0x151],edi
 mov [esi+0x155],edi
builder_done:
 popad
 ret
abi_builder:
 cmp ecx,offset players+349
 jne failed
 cmp eax,0x12345678
 jne failed
 cmp edx,0x23456789
 jne failed
 mov eax,[builder_flags]
 and eax,0x401
 cmp eax,0x401
 jne failed
 fnstcw [observed_cw]
 cmp word ptr [observed_cw],0x77f
 jne failed
 stmxcsr [observed_mxcsr]
 cmp dword ptr [observed_mxcsr],0x3f80
 jne failed
 pmovmskb eax,xmm0
 cmp eax,65535
 jne failed
 fstp qword ptr [observed_pi]
 cmp dword ptr [observed_pi],0x54442d18
 jne failed
 cmp dword ptr [observed_pi+4],0x400921fb
 jne failed
 pxor xmm0,xmm0
 fninit
 mov eax,0xabcdef01
 mov ecx,0x3456789a
 mov edx,0x456789ab
 cld
 clc
 ret
.section .native_test,"ax"
 cmp ecx,offset world
 jne failed
 inc dword ptr [native_test_calls]
 mov eax,1
 ret
.section .native_other,"ax"
 mov eax,edi
 imul eax,eax,349
 add eax,offset players
 cmp ecx,eax
 jne failed
 inc dword ptr [native_other_calls]
 ret
.section .loop,"ax"
 .incbin "loop.bin"
.section .tail,"ax"
 pop edi
 pop ebx
 inc dword ptr [tail_calls]
 ret
.section .initializer,"ax"
 .incbin "initializer.bin"
.section .wrapper,"ax"
 .incbin "wrapper.bin"
.section .objects,"aw"
initial_sp:.long 0
builder_calls:.long 0
native_test_calls:.long 0
native_other_calls:.long 0
tail_calls:.long 0
abi_active:.long 0
builder_flags:.long 0
observed_flags:.long 0
observed_cw:.long 0
observed_mxcsr:.long 0
observed_pi:.quad 0
initial_cw:.word 0x77f
initial_mxcsr:.long 0x3f80
world:.zero 0x800
game:.zero 0x200
manager:.zero 0x100
client:.zero 0x200
players:.zero 39*349
nodes:.zero 39*48
registry:.zero 1024*8
actors:.zero ''' + str(len(actors)*0x1100) + '''
caches:.zero 39*''' + str(CACHE_REGION_BYTES) + '''
cache_before:.zero 39*''' + str(CACHE_REGION_BYTES) + '''
child_empty:.long 0
map_name:.byte ''' + ','.join(str(v) for v in f'user/$$current$$/{mission}\0'.encode('utf-16-le')) + '\n'
    parts = [(0x100000, 'start'), (0x4e2070, 'native_other'), (0x4e22d0, 'builder'),
             (0x4f53d0, 'native_ready'), (0x4f8cf0, 'native_test'), (LOOP, 'loop'),
             (TAIL, 'tail'), (0x900000, 'objects'), (initializer_at, 'initializer'),
             (wrapper_at, 'wrapper')]
    parts.extend((address,name) for address,name,_ in extra)
    code += ''.join(f'.section .{name},"ax"\n.incbin "{name}.bin"\n' for _,name,_ in extra)
    for address, name, size in [(0x7fc13c,'read_iat',4),(0x8bc384,'game_slot',4),
            (0x8bc564,'world_slot',4),(0x8bd851,'saved',1),(0x8bdd2c,'manager_slot',4),
            (0x8bdd82,'disabled',1),(0x948000,'selected_load',4),(admission,'admission',256),
            (0xd02000,'context',4),(data,'init_data',4096),(0xd1b000,'load_data',4096),
            (p.DATA,'data',p.DATA_BYTES)]:
        parts.append((address,name))
        code += f'.section .{name},"aw"\n .zero {size}\n'
    code = code.replace('.section .read_iat,"aw"\n .zero 4',
                        '.section .read_iat,"aw"\n .long readable')
    stock = STOCK.read_bytes()
    loop = bytearray(stock[LOOP-0x400000:TAIL-0x400000])
    assert loop[p.HOOK-LOOP:p.HOOK-LOOP+5] == p.ORIGINAL
    if guarded:
        loop[p.HOOK-LOOP:p.HOOK-LOOP+5] = b'\xe8'+struct.pack('<i',wrapper_at-p.HOOK-5)
    with tempfile.TemporaryDirectory(prefix='bunker-cache-once-i386-') as directory:
        folder = Path(directory)
        for name, raw in [('loop',loop),('initializer',initializer),('wrapper',wrapper),
                          *((name,raw) for _,name,raw in extra)]:
            (folder/(name+'.bin')).write_bytes(raw)
        (folder/'case.s').write_text(code)
        (folder/'case.ld').write_text('SECTIONS {\n'+''.join(
            f'. = {address:#x}; .{name} : {{ *(.{name}) }}\n' for address,name in sorted(parts))+'}\n')
        for command in (['as','--32','-o','case.o','case.s'],
                        ['ld','-m','elf_i386','-T','case.ld','-e','_start','-o','case','case.o']):
            result = subprocess.run(command,cwd=folder,capture_output=True,text=True)
            if result.returncode:
                raise AssertionError(result.stdout+result.stderr)
        return subprocess.run(['qemu-i386',str(folder/'case')],capture_output=True,timeout=5)


def abi_program(kind):
    forward = kind == 'forward'
    return f'''
 mov dword ptr [abi_active],1
 {'mov dword ptr [0xd02000],2' if forward else ''}
 fldcw [initial_cw]
 fldpi
 pcmpeqd xmm0,xmm0
 ldmxcsr [initial_mxcsr]
 mov esi,offset world
 mov edi,1
 mov ebx,349
 mov ebp,0x55667788
 mov ecx,offset players+349
 mov edx,0x23456789
 mov eax,0x12345678
 std
 stc
 call {p.ADDRESS:#x}
 pushfd
 pop dword ptr [observed_flags]
 cmp eax,{0xabcdef01 if forward else 0x12345678}
 jne failed
 cmp ecx,{'0x3456789a' if forward else 'offset players+349'}
 jne failed
 cmp edx,{0x456789ab if forward else 0x23456789}
 jne failed
 cmp ebp,0x55667788
 jne failed
 cmp ebx,349
 jne failed
 cmp esi,offset world
 jne failed
 cmp edi,1
 jne failed
 cmp esp,[initial_sp]
 jne failed
 mov eax,[observed_flags]
 and eax,0x401
 cmp eax,{0 if forward else 0x401}
 jne failed
 cld
 pmovmskb eax,xmm0
 cmp eax,{0 if forward else 65535}
 jne failed
''' + ('' if forward else '''
 fnstcw [observed_cw]
 cmp word ptr [observed_cw],0x77f
 jne failed
 stmxcsr [observed_mxcsr]
 cmp dword ptr [observed_mxcsr],0x3f80
 jne failed
 fstp qword ptr [observed_pi]
 cmp dword ptr [observed_pi],0x54442d18
 jne failed
 cmp dword ptr [observed_pi+4],0x400921fb
 jne failed
''')


@unittest.skipUnless(shutil.which('qemu-i386') and STOCK.exists(), 'owned stock bytes and i386 executor required')
class BunkerCacheOnceExecution(unittest.TestCase):
    def test_unguarded_actual_counter_one_loop_appends_twice(self):
        result = execute(guarded=False)
        self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_guarded_survivors_ordinary_rosters_and_npcs_stay_once(self):
        for owners in [(1,), (38,), (1,1,38)]:
            for initial_counter in (0,1):
                with self.subTest(owners=owners, initial_counter=initial_counter):
                    result = execute(owners=owners, initial_counter=initial_counter)
                    self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_freeport_load_retains_one_bank_per_player_with_five_soldiers(self):
        for guarded in (False, True):
            with self.subTest(guarded=guarded):
                result = execute(owners=(1,1,38,38,38), freeport_load=True, guarded=guarded)
                self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_freeport_does_not_skip_append_without_exact_current_initialization(self):
        for mutation in ('mov dword ptr [I],0', 'mov dword ptr [S+16],0',
                         'mov dword ptr [actors+0xff9],77'):
            with self.subTest(mutation=mutation):
                result = execute(owners=(1,1,38,38,38), freeport_load=True, mutation=mutation)
                self.assertEqual(result.returncode,0,result.stderr.decode())

    @unittest.skipUnless(TACTICAL_PARENT.is_file(), 'exact encounter return parent required')
    def test_rock_falls_and_encounters_share_the_exact_first_update_guard(self):
        for context in (3,4):
            for guarded in (False,True):
                with self.subTest(context=context,guarded=guarded):
                    result = execute(owners=(1,1,38,38), tactical_context=context, guarded=guarded)
                    self.assertEqual(result.returncode,0,result.stderr.decode())
            for mutation in ('mov dword ptr [I],0', 'mov dword ptr [S+164],1',
                             'mov dword ptr [I+48],2', 'mov dword ptr [actors+0xff9],77'):
                with self.subTest(context=context,mutation=mutation):
                    result = execute(owners=(1,1,38,38), tactical_context=context, mutation=mutation)
                    self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_outside_scope_late_unready_and_invalid_postconditions_forward(self):
        for mutation in [
                'mov dword ptr [0x948000],0', 'mov dword ptr [0xd02000],2',
                'mov dword ptr [I+48],2', 'mov dword ptr [I],14',
                'mov dword ptr [I+16],0', 'mov dword ptr [S+164],1',
                'mov dword ptr [I+4],offset game',
                'mov dword ptr [actors+0xff9],7',
                f'mov dword ptr [caches+{CACHE_REGION_BYTES}+0x70],offset child_empty+4',
                'mov word ptr [registry+76*8+6],7']:
            with self.subTest(mutation=mutation):
                result = execute(mutation=mutation)
                self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_skip_preserves_registers_flags_stack_x87_sse_and_mxcsr(self):
        result = execute(abi='skip')
        self.assertEqual(result.returncode,0,result.stderr.decode())

    def test_forward_tail_preserves_input_and_native_return_semantics(self):
        result = execute(abi='forward')
        self.assertEqual(result.returncode,0,result.stderr.decode())


@unittest.skipUnless(SOURCE.exists(), 'frozen exact e399 source required')
class BunkerCacheOnceTransform(unittest.TestCase):
    def test_exact_padding_patch_preserves_headers_sections_records_and_scratch(self):
        raw = SOURCE.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),p.SOURCE_SHA)
        out, report = p.transform(raw)
        machine = p.code()[0]
        hook = p.parent.position(raw,p.HOOK,5)
        at = p.parent.position(raw,p.ADDRESS,len(machine))
        allowed = set(range(hook,hook+5)) | set(range(at,at+len(machine)))
        self.assertEqual(len(raw),len(out))
        self.assertTrue({i for i,(a,b) in enumerate(zip(raw,out)) if a != b} <= allowed)
        self.assertEqual(p.parent.layout.inspect(raw),p.parent.layout.inspect(out))
        init_at = p.parent.position(raw,p.INITIALIZER,len(p.initializer()[0]))
        self.assertEqual(out[init_at:init_at+len(p.initializer()[0])],p.initializer()[0])
        self.assertLessEqual(p.INITIALIZER+len(p.initializer()[0]),p.ADDRESS)
        self.assertLessEqual(len(machine),0x900)
        scratch = p.parent.position(raw,p.DATA,p.DATA_BYTES)
        self.assertEqual(out[scratch:scratch+p.DATA_BYTES],bytes(p.DATA_BYTES))
        self.assertEqual(out[hook:hook+5],b'\xe8'+struct.pack('<i',p.ADDRESS-p.HOOK-5))
        self.assertEqual(report['helper_bytes'],len(machine))
        with self.assertRaises(ValueError):
            p.transform(out)

    @unittest.skipUnless(TACTICAL_PARENT.is_file(), 'exact encounter return parent required')
    def test_tactical_overlay_only_changes_original_call_and_extends_executable_tail(self):
        raw = TACTICAL_PARENT.read_bytes()
        image = tactical.overlay(raw)
        self.assertEqual(len(image),len(raw)+4096)
        hook = tactical.offset(raw,p.HOOK,5)
        self.assertEqual(image[hook:hook+1],b'\xe8')
        self.assertEqual(p.HOOK+5+struct.unpack_from('<i',image,hook+1)[0],tactical.ADDRESS)
        optional = struct.unpack_from('<I',raw,60)[0]+24
        tail = tactical.layout.inspect(raw)['sections'][-1]['header']
        allowed = set(range(hook,hook+5))
        for address in (optional+4,optional+56,tail+8,tail+16):
            allowed.update(range(address,address+4))
        self.assertTrue({i for i,(a,b) in enumerate(zip(raw,image)) if a!=b} <= allowed)
        machine = tactical.code()[0]
        self.assertEqual(image[len(raw):],machine+bytes(4096-len(machine)))

    def test_exact_parent_seam_and_unused_regions_are_required(self):
        raw = SOURCE.read_bytes()
        # Bypass only the outer digest to exercise each independent refusal.
        for address in [p.HOOK,p.INITIALIZER,p.ADDRESS,p.DATA]:
            with self.subTest(address=hex(address)):
                damaged = bytearray(raw)
                damaged[p.parent.position(raw,address,1)] ^= 1
                changed = bytes(damaged)
                with patch.object(p,'SOURCE_SHA',hashlib.sha256(changed).hexdigest()):
                    with self.assertRaises(ValueError):
                        p.transform(changed)


if __name__ == '__main__':
    unittest.main()
