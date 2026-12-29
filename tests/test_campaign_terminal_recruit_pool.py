"""Execute the emitted boundaries with real roster/member/map validators.

Native Campaign serialization and QString allocation are explicit ABI fixtures;
these checks do not establish native serialization or paired gameplay outcomes.
"""
from pathlib import Path
import hashlib
import struct
import unittest

from tools import campaign_terminal_recruit_pool as p
from tools import campaign_bunker_cache_once as cache_once
from tools import campaign_bunker_empty_view as view
from tests import test_campaign_handoff_patch as fixture

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'poc/alpha02-goal08/work/owner-winpe1-connection-20261116/game/BOS.exe'


def execute(*,kind='pool',owner=1,dead=False,mutation='',expected=1,status=0,
            stitch_hp=24,farsight_hp=30,m1_expected=0,eligible=True,terminal_state=3,phase=1):
    helper,symbols,_=p.code();native=p.roster.code()[0]
    class Adapter:
        @staticmethod
        def code():return fixture.p.code()
        @staticmethod
        def prepare(folder,body,sections,old_symbols,case):
            (folder/'availability.bin').write_bytes(helper)
            (folder/'roster.bin').write_bytes(native)
            setup=f'''
 mov dword ptr [players+349+0x4f],2
 mov dword ptr [players+38*349+0x4f],1
 mov dword ptr [farsight+0x199],offset farsight_key
 mov dword ptr [stitch+0x199],offset stitch_key
 mov dword ptr [farsight+0x281],{farsight_hp}
 mov dword ptr [stitch+0x281],{stitch_hp}
 mov dword ptr [stitch+0x27d],0x824c24
 mov dword ptr [mick+0x27d],0x824c24
 mov dword ptr [mick+0x281],36
 mov dword ptr [manager+0x181],offset pool_head
 mov dword ptr [pool_head],offset pool_head
 mov dword ptr [pool_head+4],offset pool_head
 mov dword ptr [0x948000],1
 mov dword ptr [D+52],1
 mov dword ptr [T],{terminal_state}
 mov dword ptr [T+4],offset world
 mov dword ptr [T+8],{phase}
 mov dword ptr [{p.DATA+64:#x}],offset manager
'''
            body=body.replace(' mov [initial_sp],esp',setup+'\n mov [initial_sp],esp',1)
            body=body.replace(' cmp dword ptr [eax],0x504f4f43', '''
 cmp eax,0x8ae6e4
 je fixture_dead_ctor
 cmp eax,0x89dee0
 je fixture_remove_ctor
 cmp dword ptr [eax],0x504f4f43''',1)
            body=body.replace('free_ok:\n ret','''free_ok:
 ret
fixture_dead_ctor:
 mov dword ptr [action_refs],1
 mov dword ptr [ecx],offset dead_key
 mov eax,ecx
 ret 8
fixture_remove_ctor:
 mov dword ptr [remove_refs],1
 mov dword ptr [ecx],offset remove_key
 mov eax,ecx
 ret 8''',1)
            body=body.replace(' cmp eax,offset tag_refs', '''
 cmp eax,offset action_refs
 je free_ok
 cmp eax,offset remove_refs
 je free_ok
 cmp eax,offset tag_refs''',1)
            body=body.replace(' cmp eax,offset fixture\n jb unreadable','''
 cmp eax,0x15ff000
 jb fixture_read
 add eax,[esp+8]
 cmp eax,0x1600000
 ja unreadable
 xor eax,eax
 ret 8
fixture_read:
 cmp eax,offset fixture
 jb unreadable''',1)
            # Keep the test's complete Actor/list/registry state immutable.
            body=body.replace('fixture_end:', '''
pool_head:.space 8
record_stitch:.space 20
record_farsight:.space 20
.long 1,0,26
stitch_key:.asciz "e"
.balign 2
fixture_end:''',1)
            # Replace the deliberately minimal placeholder with real QStrings.
            body=body.replace('.long 1,0,26\nstitch_key:.asciz "e"\n.balign 2',
                qstring('stitch_key','entities/recruits/hm09.ent')+
                qstring('farsight_key','entities/recruits/hf03.ent')+
                qstring('add_key','add')+qstring('other_key','other')+
                qstring('dead_key','dead','action_refs')+
                qstring('remove_key','remove','remove_refs')+'''
key_object:.long stitch_key
action_object:.long add_key
native_calls:.long 0
native_id:.long 0
native_status:.long 0
forwarded:.long 0
saved_flags:.long 0
pi_value:.quad 0
before_actor:.space 0x3600
.long 20
stream_body:.ascii "<entity>\\0" 
.ascii "2\\0"
.long 5
.ascii "Actor"
stream_object:.long 0x7fde04,1,0,stream_body,20
''',1)
            if kind=='pool':
                ident=0x02930012 if owner==1 else 0x02900016
                key='stitch_key' if owner==1 else 'farsight_key'
                pool_setup=f'''
 mov dword ptr [0xd02000],1
 mov dword ptr [0xa1fd80],3
 mov dword ptr [0xa1fe24],3
 mov dword ptr [0xa1fd90],offset world
 mov dword ptr [0xa1fd94],offset client
 mov byte ptr [client+0x10b],{owner}
 mov byte ptr [world+0x60],1
 mov dword ptr [key_object],offset {key}
'''
                if dead or status:
                    pool_setup+=f'''
 mov dword ptr [pool_head],offset record_stitch
 mov dword ptr [pool_head+4],offset record_stitch
 mov dword ptr [record_stitch],offset pool_head
 mov dword ptr [record_stitch+4],offset pool_head
 mov dword ptr [record_stitch+8],offset stream_object
 mov dword ptr [record_stitch+12],{3 if dead else status}
 mov dword ptr [record_stitch+16],offset {key}
'''
                call=f'''
{pool_setup}
 {mutation}
 mov esi,offset farsight
 mov edi,offset before_actor
 mov ecx,0x3600/4
 cld
 rep movsd
 fldpi
 pcmpeqd xmm0,xmm0
 mov ecx,offset manager
 mov eax,0x12345678
 mov edx,0x22334455
 mov ebx,0x33445566
 mov esi,0x44556677
 mov edi,0x55667788
 mov ebp,0x66778899
 stc
 push offset action_object
 push offset key_object
 call {symbols['pool_entry']:#x}
 pushfd
 pop dword ptr [saved_flags]
 cmp esp,[initial_sp]
 jne failed
 cmp eax,0x12345678
 jne failed
 cmp ecx,offset manager
 jne failed
 cmp edx,0x22334455
 jne failed
 cmp ebx,0x33445566
 jne failed
 cmp esi,0x44556677
 jne failed
 cmp edi,0x55667788
 jne failed
 cmp ebp,0x66778899
 jne failed
 test dword ptr [saved_flags],1
 jz failed
 pmovmskb eax,xmm0
 cmp eax,65535
 jne failed
 fstp qword ptr [pi_value]
 cmp dword ptr [pi_value],0x54442d18
 jne failed
 cmp dword ptr [pi_value+4],0x400921fb
 jne failed
 cmp dword ptr [native_calls],{expected if not dead else 0}
 jne failed
 cmp dword ptr [forwarded],{int(expected==0 and not dead)}
 jne failed
'''
                if expected and not dead:call+=f'''
 cmp dword ptr [native_id],{ident}
 jne failed
 cmp dword ptr [native_status],2
 jne failed
'''
                if dead:call+=f'''
 cmp dword ptr [{p.DATA+56:#x}],1
 jne failed
 cmp dword ptr [record_stitch+12],3
 jne failed
'''
                call+='''
 mov esi,offset farsight
 mov edi,offset before_actor
 mov ecx,0x3600
 repe cmpsb
 jne failed
 cmp dword ptr [action_refs],1
 jne failed
 cmp dword ptr [remove_refs],0
'''.replace(' cmp dword ptr [remove_refs],0',f' cmp dword ptr [remove_refs],{0 if expected and not dead else 1}')+'''
 jne failed
 jmp success
'''
                begin=body.index(' mov ecx,0x12345678\n')
                end=body.index('success:\n',begin)
                body=body[:begin]+call+body[end:]
            else:
                body=body.replace(' call 0x930000',f' call {symbols["m1_entry"]:#x}')
                body=body.replace(' cmp dword ptr [T],1',f' cmp dword ptr [T],{terminal_state if not eligible else 3 if expected else 2}',1)
                body=body.replace(' cmp ebx,0x33445566\n jne failed\n','')
                body=body.replace(' jnc failed\n',' jc failed\n',1)
                body=body.replace(' mov ecx,0x12345678\n',mutation+'\n mov eax,offset game\n mov ecx,0x12345678\n',1)
                body=body.replace(' stc\n call '+hex(symbols['m1_entry']),'''
 mov esi,offset farsight
 mov edi,offset before_actor
 mov ecx,0x3600/4
 cld
 rep movsd
 mov ecx,0x12345678
 mov esi,0x44556677
 mov edi,0x55667788
 fldpi
 pcmpeqd xmm0,xmm0
 stc
 call '''+hex(symbols['m1_entry'])+'''
 pushfd
 pop dword ptr [saved_flags]
 push eax
 pmovmskb eax,xmm0
 cmp eax,65535
 jne failed
 fstp qword ptr [pi_value]
 cmp dword ptr [pi_value],0x54442d18
 jne failed
 cmp dword ptr [pi_value+4],0x400921fb
 jne failed
 pop eax''',1)
                body=body.replace(' call 0x930000',' call '+hex(symbols['m1_entry']))
                # Displaced native CMP sets carry0. Abort fixture has no native
                # epilogue, so only qualified success tests check that flag.
                if not expected:body=body.replace(' jc failed\n','',1)
                else:body=body.replace(' jc failed\n',' test dword ptr [saved_flags],1\n jnz failed\n',1)
                body=body.replace(' cmp dword ptr [T],',f'''
 cmp dword ptr [native_calls],{m1_expected}
 jne failed
 cmp dword ptr [{p.DATA:#x}],{3 if expected else 14 if eligible else 0}
 jne failed
 cmp dword ptr [T],''',1)
                body=body.replace('success:\n',f'''
 cmp dword ptr [native_calls],{m1_expected}
 jne failed
 cmp dword ptr [{p.DATA:#x}],{3 if expected else 14 if eligible else 0}
 jne failed
 mov esi,offset farsight
 mov edi,offset before_actor
 mov ecx,0x3600
 cld
 repe cmpsb
 jne failed
success:
''',1)
            body+='''
.section .availability,"ax"
.incbin "availability.bin"
.section .current_roster,"ax"
.incbin "roster.bin"
.section .availability_data,"aw"
.space 128
.section .saved_admission,"aw"
.space 256
.section .campaign_scope,"aw"
.long 0
.section .normal_marker,"aw"
.long 0
.section .native_snapshot,"ax"
 cmp ecx,offset manager
 jne failed
 mov eax,[esp+8]
 mov eax,[eax]
 cmp eax,offset dead_key
 je fixture_snapshot_dead
 cmp eax,offset remove_key
 jne failed
 mov dword ptr [native_status],2
 jmp fixture_snapshot
fixture_snapshot_dead:
 mov dword ptr [native_status],3
fixture_snapshot:
 inc dword ptr [native_calls]
 mov eax,[esp+4]
 mov [native_id],eax
 cmp eax,0x02930012
 jne fixture_farsight
 mov esi,offset record_stitch
 mov edx,offset stitch_key
 jmp fixture_record
fixture_farsight:
 cmp eax,0x02900016
 jne failed
 mov esi,offset record_farsight
 mov edx,offset farsight_key
fixture_record:
 cmp dword ptr [esi],0
 jne fixture_existing
 mov eax,[pool_head+4]
 mov [esi+4],eax
 mov [eax],esi
 mov [pool_head+4],esi
 mov dword ptr [esi],offset pool_head
fixture_existing:
 mov [esi+16],edx
 mov dword ptr [esi+8],offset stream_object
 mov eax,[native_status]
 mov [esi+12],eax
 fninit
 pxor xmm0,xmm0
 mov eax,0xdeadbeef
 mov ecx,eax
 mov edx,eax
 ret 8
.section .pool_forward,"ax"
 inc dword ptr [forwarded]
 ret 8
.section .m1_continuation,"ax"
 ret
.section .m1_abort,"ax"
 ret
'''
            sections=[(a,n)for a,n in sections if n!='resume_begin']
            sections += [(p.ADDRESS,'availability'),(p.DATA,'availability_data'),
                         (p.roster.ADDRESS,'current_roster'),(0xa1fd80,'saved_admission'),
                         (0xd02000,'campaign_scope'),(0x948000,'normal_marker'),
                         (0x6a7050,'native_snapshot'),(0x6a6b00,'pool_forward'),
                         (0x6a244b,'m1_continuation'),(0x6a2478,'m1_abort')]
            return body,sorted(sections)
    return fixture.execute(adapter=Adapter(),transfer=False)


def qstring(label,value,refs=None):
    return '.balign 4\n'+(refs+':'if refs else '')+f'.long 1,0,{len(value)}\n{label}:\n.byte '+','.join(map(str,(value+'\0').encode('utf-16le')))+'\n'


class TerminalRecruitPool(unittest.TestCase):
    def check(self,**options):
        result=execute(**options)
        self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace'))

    def test_both_active_human_owners_use_actual_native_snapshot(self):
        self.check(owner=1)
        self.check(owner=38)

    def test_existing_dead_actor_stream_is_not_readded(self):
        self.check(dead=True)
        self.check(owner=38,dead=True)

    def test_malformed_dead_records_are_never_treated_as_verified(self):
        for mutation in ('mov dword ptr [record_stitch+4],offset record_stitch',
                         'mov dword ptr [record_stitch+12],4',
                         'mov dword ptr [record_stitch+8],0',
                         'mov dword ptr [stream_object],0',
                         'mov dword ptr [stream_body-4],10',
                         'mov byte ptr [stream_body+15],88',
                         'mov dword ptr [stitch_key-12],0'):
            with self.subTest(mutation=mutation):
                # A malformed record retains original behavior. It does not
                # confer the native-dead preservation path on this overlay.
                self.check(status=3,mutation=mutation,expected=0)

    def test_all_other_actions_contexts_and_bad_rosters_forward_original(self):
        for mutation in ('mov dword ptr [0xd02000],0','mov dword ptr [0x948000],0',
                         'mov dword ptr [0xa1fd80],2','mov byte ptr [client+0x10b],2',
                         'mov byte ptr [world+0x7c9],0','mov dword ptr [action_object],offset other_key',
                         'mov dword ptr [key_object],0','mov dword ptr [sn+4],offset gn',
                         'inc word ptr [entities+659*8+6]','mov dword ptr [stitch+0x163],2',
                         'mov dword ptr [stitch_key-4],257'):
            with self.subTest(mutation=mutation):self.check(mutation=mutation,expected=0)

    def test_m1_success_serializes_actual_dead_guest_or_host_once(self):
        self.check(kind='m1',farsight_hp=0,m1_expected=1)
        self.check(kind='m1',stitch_hp=-5,m1_expected=1)
        self.check(kind='m1',stitch_hp=0,farsight_hp=-2,m1_expected=2)
        self.check(kind='m1',m1_expected=0)

    def test_m1_changed_members_map_rosters_and_key_cannot_snapshot(self):
        for mutation in ('mov byte ptr [peer+9],2','mov word ptr [map_name],88',
                         'mov dword ptr [0x91f084],3','mov dword ptr [fn+4],offset hn',
                         'inc word ptr [entities+656*8+6]',
                         'mov dword ptr [farsight+0x199],offset stitch_key'):
            with self.subTest(mutation=mutation):
                self.check(kind='m1',farsight_hp=0,mutation=mutation,expected=0,m1_expected=0)

    def test_m1_hook_does_not_handle_bunker_m2_or_m3_contexts(self):
        for context in (1,2,3):
            with self.subTest(context=context):
                self.check(kind='m1',farsight_hp=0,
                    mutation=f'mov dword ptr [0xd02000],{context}',expected=0,eligible=False)
        self.check(kind='m1',farsight_hp=0,terminal_state=2,expected=0,eligible=False)
        self.check(kind='m1',farsight_hp=0,phase=0,expected=0,eligible=False)

    @unittest.skipUnless(BASE.is_file(),'Preserved exact WinPE1 required')
    def test_transform_and_native_status_abi_are_pinned(self):
        raw=BASE.read_bytes();raw,_=p.parent.transform(raw);raw,_=view.transform(raw);raw,_=cache_once.transform(raw)
        out,report=p.transform(raw)
        self.assertEqual(hashlib.sha256(raw).hexdigest(),p.SOURCE_SHA)
        self.assertEqual(len(out),len(raw)+4096)
        self.assertEqual(p.parent.layout.inspect(out)['section_count'],89)
        self.assertFalse(p.parent.layout.inspect(out)['gaps'])
        self.assertEqual(report['helper_bytes'],len(p.code()[0]))
        original=(ROOT/'game/app/BOS.exe').read_bytes()
        # Native hire/remove2, dead3 and actual-Actor serializer call sites.
        for address,wanted in ((0x6a6d17,bytes.fromhex('c7470c02000000')),
                               (0x6a6e06,bytes.fromhex('896f0c')),
                               (0x6a73d1,bytes.fromhex('e8fa37f4ff'))):
            at=p.parent.position(original,address,len(wanted))
            self.assertEqual(original[at:at+len(wanted)],wanted)
        with self.assertRaises(ValueError):p.transform(out)
