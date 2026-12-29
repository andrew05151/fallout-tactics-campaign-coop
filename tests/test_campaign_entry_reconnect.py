"""Emitted receipt/password/readiness tests; native APIs and windows are fixtures."""
from pathlib import Path
import unittest
from tools import campaign_entry_reconnect as p
from tests.test_campaign_runtime_roster import execute


def utf16(value):return '.byte '+','.join(str(b)for b in (value+'\0').encode('utf-16-le'))


def case(body,*,setup='',reset_result=1,more=(),fixture_more='',readable_code='mov eax,1\nret',native_assignment=False,
         module=None,expected_ascii='Co-op 0102030405060708090a0b0c0d0e0f10'):
    p=module or globals()['p']
    machine,h,_=p.code();c=p.host.entry.capture
    initialize=f'''
 mov dword ptr [0x948000],1
 mov dword ptr [0xd0a03c],1
 mov dword ptr [0x8bc384],0
 mov dword ptr [0x82ea44],0x192000
 mov dword ptr [{p.carrier.DATA:#x}],5
 mov dword ptr [{p.carrier.DATA+4:#x}],1
 mov dword ptr [{p.carrier.DATA+8:#x}],offset old_client
 mov dword ptr [{p.carrier.DATA+16:#x}],offset old_provider
 mov dword ptr [{p.carrier.DATA+20:#x}],offset old_server
 mov dword ptr [{p.carrier.DATA+24:#x}],42
 mov dword ptr [{p.carrier.DATA+28:#x}],332
 mov dword ptr [{p.carrier.DATA+48:#x}],0x04030201
 mov dword ptr [{p.carrier.DATA+52:#x}],0x08070605
 mov dword ptr [{p.carrier.DATA+56:#x}],0x0c0b0a09
 mov dword ptr [{p.carrier.DATA+60:#x}],0x100f0e0d
 mov dword ptr [0xd0e004],1
 mov dword ptr [0xd0e010],offset old_client
 mov dword ptr [old_server],0x825260
 mov dword ptr [old_server+0x15],offset password
 mov dword ptr [old_provider],0x832aa4
 mov dword ptr [old_provider+0x48],offset old_client
 mov dword ptr [old_provider+0x10],offset endpoint
'''+setup
    probe='''
case_entry:
 pushad
 mov [before_sp],esp
 fninit
 fldpi
 pcmpeqd xmm0,xmm0
 fxsave [before_fx]
'''+body+'''
 cmp esp,[before_sp]
 jne failed
 fxsave [after_fx]
 mov esi,offset before_fx
 mov edi,offset after_fx
 mov ecx,128
 repe cmpsd
 jne failed
 popad
 mov eax,1
 stc
 ret
'''
    fixture='''
.align 16
before_fx:.space 512
after_fx:.space 512
before_sp:.long 0
copy_calls:.long 0
token_calls:.long 0
empty_ctor_calls:.long 0
setter_calls:.long 0
old_client:.space 0x300
old_provider:.space 0x300
old_server:.space 0x300
cfg:.space 0x200
dialog:.space 0x200
edit:.space 0x200
edit_vtable:.space 0x78
.long set_text
.long 1,32,7
password:
'''+utf16('fixture')+'''
.align 4
.long 1,32,6
endpoint:
'''+utf16('TCP/IP')+'''
.align 4
.long 1,64,38
token:
'''+utf16('Co-op 0102030405060708090a0b0c0d0e0f10')+'''
expected_ascii:.asciz "'''+expected_ascii+'''"
.align 4
.long 1,0,0
retained_empty:.short 0
'''
    copy='''
 mov edx,[esp+4]
 mov eax,[edx]
 inc dword ptr [eax-12]
 push ebx
 mov ebx,[ecx]
 dec dword ptr [ebx-12]
 jz failed
 pop ebx
 mov [ecx],eax
 inc dword ptr [copy_calls]
 mov edx,0xcafebabe
 ret 4
'''
    if native_assignment:
        # Exact parent 6c8e80..6c8eb1. Native15 faulted at +0x19:
        # assignment decrements the existing destination's data-12 refcount.
        copy='.byte '+','.join(str(x) for x in bytes.fromhex(
            '568bf18b4c2408578b0183e80c8b384789388b068b3983e80c8b08'
            '498908750950e8aabfffff83c404893e8bc65f5ec20400'))
    ctor=f'''
 cmp dword ptr [esp+4],0
 jne token_ctor
 cmp dword ptr [esp+8],0
 jne failed
 mov dword ptr [ecx],offset retained_empty
 inc dword ptr [retained_empty-12]
 inc dword ptr [empty_ctor_calls]
 ret 8
token_ctor:
 cmp dword ptr [esp+4],{p.DATA+320:#x}
 jne failed
 cmp dword ptr [esp+8],0x192000
 jne failed
 push esi
 push edi
 push ecx
 mov esi,[esp+16]
 mov edi,offset expected_ascii
 mov ecx,39
 repe cmpsb
 jne failed
 pop ecx
 pop edi
 pop esi
 mov dword ptr [ecx],offset token
 inc dword ptr [token-12]
 inc dword ptr [token_calls]
 ret 8
'''
    extras=((0x410000,'case','ax',probe),(0x6c8e80,'copy','ax',copy),
        (0x6c8bf0,'ctor','ax',ctor),
        (0x6d7000,'setter','ax',f'''set_text:
 cmp ecx,offset edit
 jne failed
 cmp dword ptr [esp+4],{p.DATA+128:#x}
 jne failed
 mov eax,[esp+4]
 mov eax,[eax]
 mov [edit+4],eax
 inc dword ptr [setter_calls]
 ret 4
'''),
        (0x82ea44,'locale','aw','.long 0'),
        (0x8bc384,'game_slot','aw','.long 0'),(0x948000,'marker','aw','.space 128'),
        (0xd0a03c,'kind','aw','.long 0'),(0xd0e000,'flow','aw','.space 256'),
        (p.carrier.DATA,'delivery','aw','.space 512'),
        (c.DATA,'scratch','aw','.space 2048'),
        (p.RESET_TARGET,'reset','ax',f'mov eax,{reset_result}\nret'),
        (c.departure.cache_code()[1]['readable'],'readable','ax',readable_code),
        (p.ADDRESS,'reconnect','ax','.byte '+','.join(str(x)for x in machine)),
        (0x1600000,'fixture_extra','aw',fixture+fixture_more))+more
    return execute(mutation=initialize,call_address=0x410000,extras=extras)


class Reconnect(unittest.TestCase):
    def test_owned_slot_is_constructed_before_actual_native_string_assignment(self):
        h=p.code()[1]
        for guest in (False,True):
            setup=(f'mov dword ptr [{p.carrier.DATA:#x}],4\n'
                   f'mov dword ptr [{p.carrier.DATA+4:#x}],2\n'
                   'mov dword ptr [0xd0e004],3\n') if guest else ''
            source='endpoint' if guest else 'password'
            slot=p.DATA+(124 if guest else 128)
            body=f'''
 call {h['permit']}
 cmp dword ptr [{p.DATA:#x}],1
 jne failed
 cmp dword ptr [{slot:#x}],offset {source}
 jne failed
 cmp dword ptr [{source}-12],2
 jne failed
 cmp dword ptr [retained_empty-12],1
 jne failed
 cmp dword ptr [empty_ctor_calls],1
 jne failed
 call {h['permit']}
 cmp dword ptr [{source}-12],2
 jne failed
 cmp dword ptr [empty_ctor_calls],1
 jne failed
'''
            with self.subTest(guest=guest):
                r=case(body,setup=setup,native_assignment=True)
                self.assertEqual(r.returncode,0,r.stderr.decode())

    def test_native_permit_latches_full_nonce_and_owned_host_password_once(self):
        h=p.code()[1]
        body=f'''
 stc
 call {h['permit']}
 jnc failed
 cmp eax,1
 jne failed
 cmp dword ptr [{p.DATA:#x}],1
 jne failed
 cmp dword ptr [{p.DATA+128:#x}],offset password
 jne failed
 cmp dword ptr [{p.DATA+120:#x}],offset token
 jne failed
 cmp dword ptr [{p.DATA+16:#x}],42
 jne failed
 cmp dword ptr [{p.DATA+20:#x}],332
 jne failed
 call {h['permit']}
 cmp dword ptr [copy_calls],1
 jne failed
 cmp dword ptr [token_calls],1
 jne failed
 cmp dword ptr [{p.DATA+232:#x}],1
 jne failed
'''
        r=case(body);self.assertEqual(r.returncode,0,r.stderr.decode())

    def test_guest_latches_previous_native_endpoint_without_password_guess(self):
        h=p.code()[1]
        setup=f'''
 mov dword ptr [{p.carrier.DATA:#x}],4
 mov dword ptr [{p.carrier.DATA+4:#x}],2
 mov dword ptr [0xd0e004],3
'''
        body=f'''
 call {h['permit']}
 cmp dword ptr [{p.DATA:#x}],1
 jne failed
 cmp dword ptr [{p.DATA+4:#x}],2
 jne failed
 cmp dword ptr [{p.DATA+124:#x}],offset endpoint
 jne failed
 cmp dword ptr [{p.DATA+128:#x}],0
 jne failed
'''
        r=case(body,setup=setup);self.assertEqual(r.returncode,0,r.stderr.decode())

    def test_refused_or_ordinary_permit_cannot_create_continuation(self):
        h=p.code()[1]
        body=f'''
 call {h['permit']}
 cmp dword ptr [{p.DATA:#x}],0
 jne failed
 cmp dword ptr [copy_calls],0
 jne failed
 cmp dword ptr [token_calls],0
 jne failed
'''
        for setup,result in (('',0),('mov dword ptr [0xd0a03c],2',1),
                ('mov dword ptr [0x948000],0',1),
                (f'mov dword ptr [{p.carrier.DATA:#x}],2',1),
                ('mov dword ptr [0x8bc384],offset world',1)):
            with self.subTest(setup=setup,result=result):
                r=case(body,setup=setup,reset_result=result)
                self.assertEqual(r.returncode,0,r.stderr.decode())

    def test_snapshot_does_not_read_native_string_fields(self):
        addresses=[]
        class Memory:
            def u32(self,address):addresses.append(address);return 0
        p.snapshot(Memory())
        for offset in (120,124,128,368):self.assertNotIn(p.DATA+offset,addresses)



class HostContinuation(unittest.TestCase):
    def test_native_constructor_keeps_old_password_and_original_name_preference(self):
        h=p.code()[1]
        setup=f'''
 mov dword ptr [{p.DATA:#x}],2
 mov dword ptr [{p.DATA+4:#x}],1
 mov dword ptr [{p.DATA+16:#x}],42
 mov dword ptr [{p.DATA+20:#x}],332
 mov dword ptr [{p.DATA+120:#x}],offset token
 mov dword ptr [{p.DATA+128:#x}],offset password
 mov dword ptr [{p.host.entry.capture.DATA+8:#x}],42
 mov dword ptr [{p.host.entry.capture.DATA+24:#x}],332
 mov dword ptr [0xd0e00c],offset cfg
'''
        body=f'''
 mov ecx,offset dialog
 push offset original_name_ref
 push offset cfg
 push 0x4a9a6c
 jmp {h['host_ctor']}
after_native_ctor:
 cmp eax,offset dialog
 jne failed
 cmp dword ptr [{p.DATA:#x}],6
 jne failed
 cmp dword ptr [{p.DATA+132:#x}],1
 jne failed
 cmp dword ptr [{p.DATA+136:#x}],offset dialog
 jne failed
 cmp dword ptr [edit+4],offset password
 jne failed
 cmp dword ptr [setter_calls],1
 jne failed
 cmp dword ptr [{p.DATA+368:#x}],0
 jne failed
 cmp dword ptr [original_name_ref],offset endpoint
 jne failed
'''
        ctor=f'''
 cmp ecx,offset dialog
 jne failed
 cmp dword ptr [esp+4],offset cfg
 jne failed
 cmp dword ptr [esp+8],{p.DATA+120:#x}
 jne failed
 mov dword ptr [dialog],0x8053bc
 mov dword ptr [dialog+0x14],offset cfg
 mov dword ptr [dialog+0x104],offset edit
 mov dword ptr [edit],offset edit_vtable
 mov dword ptr [edit+4],offset empty_string
 mov eax,offset dialog
 ret 8
'''
        getter='''
 cmp ecx,offset edit
 jne failed
 mov edx,[esp+4]
 mov eax,[edit+4]
 mov [edx],eax
 inc dword ptr [eax-12]
 ret 4
'''
        release='''
 mov eax,[ecx]
 mov dword ptr [ecx],0
 dec dword ptr [eax-12]
 ret
'''
        more=((0x404a70,'getter','ax',getter),
              (0x4a9a6c,'ctor_return','ax','jmp after_native_ctor'),
              (0x4aa890,'host_ctor','ax',ctor),
              (p.host.code()[1]['scope'],'host_scope','ax','mov eax,1\nret'),
              (p.host.entry.capture.load.flow.code()[1]['release_string'],'release','ax',release))
        extra='''
.align 4
original_name_ref:.long endpoint
.long 1,8,0
empty_string:.short 0
'''
        r=case(body,setup=setup,more=more,fixture_more=extra)
        self.assertEqual(r.returncode,0,r.stderr.decode())

    def test_pending_host_without_retained_verified_password_stays_manual(self):
        h=p.code()[1]
        body=f'''
 mov dword ptr [{p.host.DATA:#x}],1
 mov dword ptr [{p.host.entry.DATA:#x}],4
 mov eax,0x12345678
 stc
 call {h['host_loop']}
 jnc failed
 cmp eax,0x12345678
 jne failed
 cmp dword ptr [manual_calls],1
 jne failed
 cmp dword ptr [automatic_calls],0
 jne failed
'''
        more=((0xd0d4b5,'manual_loop','ax','pushfd\ninc dword ptr [manual_calls]\npopfd\nret'),
              (p.host.code()[1]['loop'],'automatic_loop','ax','pushfd\ninc dword ptr [automatic_calls]\npopfd\nret'))
        r=case(body,more=more,fixture_more='manual_calls:.long 0\nautomatic_calls:.long 0\n')
        self.assertEqual(r.returncode,0,r.stderr.decode())


class NativeReadiness(unittest.TestCase):
    def test_all_ready_requires_current_two_members_in_both_native_lists(self):
        h=p.code()[1]
        setup=f'''
 mov dword ptr [old_client],0x824ec0
 mov dword ptr [old_client+0x248],offset old_server
 mov dword ptr [old_client+0x130],1
 mov dword ptr [old_client+0x142],offset client_head
 mov dword ptr [old_server+0xdb],offset server_head
 mov dword ptr [{p.carrier.DATA+12:#x}],offset cfg
 mov dword ptr [{p.carrier.DATA+180:#x}],2
 mov dword ptr [{p.carrier.DATA+184:#x}],offset peer_source
 mov dword ptr [cfg],0x802e78
 mov dword ptr [cfg+0x107],offset old_client
 mov dword ptr [cfg+0x10b],offset old_server
 mov byte ptr [client_host+9],1
 mov byte ptr [client_guest+9],1
 mov dword ptr [client_host+0x35],1
 mov dword ptr [client_guest+0x35],2
 mov byte ptr [server_host+8],1
 mov byte ptr [server_host+9],1
 mov byte ptr [server_host+0xf],1
 mov byte ptr [server_guest+8],1
 mov byte ptr [server_guest+9],1
 mov byte ptr [server_guest+0xf],1
 mov dword ptr [server_host+0x35],1
 mov dword ptr [server_guest+0x35],2
 mov dword ptr [server_guest+0x31],offset peer_source
'''
        fixture='''
.align 4
client_head:.long client_host,client_guest
client_host:.long client_guest,client_head
.space 0x38
client_guest:.long client_head,client_host
.space 0x38
server_head:.long server_host,server_guest
server_host:.long server_guest,server_head
.space 0x38
server_guest:.long server_head,server_host
.space 0x38
peer_source:.space 16
'''
        changes=(('',1),('mov byte ptr [client_guest+9],0',0),
            ('mov byte ptr [server_guest+9],0',0),
            ('mov dword ptr [server_guest+0x31],0',0),
            ('mov dword ptr [client_guest+0x35],1',0),
            ('mov dword ptr [client_guest+0x35],0x01000002',0),
            ('mov dword ptr [server_guest+0x35],3',0),
            ('mov dword ptr [client_guest+4],offset client_head',0),
            ('mov dword ptr [cfg+0x10f],1',0))
        for mutation,wanted in changes:
            with self.subTest(mutation=mutation):
                body=f'''
 call {h['all_ready']}
 cmp eax,{wanted}
 jne failed
'''
                r=case(body,setup=setup+mutation,fixture_more=fixture)
                self.assertEqual(r.returncode,0,r.stderr.decode())


class NativeLoss(unittest.TestCase):
    def test_only_exact_owned_loss_frame_is_acknowledged_once(self):
        h=p.code()[1]
        more=((0x6320ee,'loss_return','ax','jmp after_loss'),
              (0x660540,'native_dialog','ax','pushfd\ninc dword ptr [normal_dialogs]\npopfd\nret'))
        for phase,role,wanted in ((3,2,1),(0,2,0),(3,1,0)):
            setup=f'''
 mov dword ptr [{p.DATA:#x}],{phase}
 mov dword ptr [{p.DATA+4:#x}],{role}
 mov dword ptr [{p.DATA+8:#x}],offset old_client
'''
            body=f'''
 mov edi,offset old_client
 push 0
 push offset old_client+9
 push 0x6320ee
 jmp {h['loss_dialog']}
after_loss:
 add esp,8
 cmp dword ptr [{p.DATA+236:#x}],{wanted}
 jne failed
 cmp dword ptr [normal_dialogs],{1-wanted}
 jne failed
'''
            with self.subTest(phase=phase,role=role):
                r=case(body,setup=setup,more=more,fixture_more='normal_dialogs:.long 0\n')
                self.assertEqual(r.returncode,0,r.stderr.decode())

    def test_native_options_cancels_before_forwarding_original_callback(self):
        h=p.code()[1];old=p.host.entry.code()[1]['native_options']
        body=f'''
 push 0x12345678
 stc
 call {h['native_options']}
 jnc failed
 cmp dword ptr [{p.DATA+176:#x}],1
 jne failed
 cmp dword ptr [option_calls],1
 jne failed
'''
        original='''
 cmp dword ptr [esp+4],0x12345678
 jne failed
 cmp dword ptr ['''+hex(p.DATA+176)+'''],1
 jne failed
 pushfd
 inc dword ptr [option_calls]
 popfd
 stc
 ret 4
'''
        r=case(body,more=((old,'options_old','ax',original),),fixture_more='option_calls:.long 0\n')
        self.assertEqual(r.returncode,0,r.stderr.decode())


class Discovery(unittest.TestCase):
    def test_unique_exact_token_selects_native_row_and_fresh_guid(self, module=None, elapsed=1000):
        p=module or globals()['p']
        h=p.code()[1]
        setup=f'''
 mov dword ptr [{p.DATA:#x}],7
 mov dword ptr [{p.DATA+4:#x}],2
 mov dword ptr [{p.DATA+120:#x}],offset token
 mov dword ptr [{p.DATA+124:#x}],offset endpoint
 mov dword ptr [{p.DATA+280:#x}],1
 mov dword ptr [0x948008],1
 mov dword ptr [0xd0e000],1
 mov dword ptr [0xd0e004],3
 mov dword ptr [0xd0e00c],offset cfg
 mov dword ptr [0xd0e010],offset old_client
 mov dword ptr [old_client],0x824ec0
 mov dword ptr [old_client+9],0x824d34
 mov dword ptr [old_client+4],offset old_provider
 mov byte ptr [old_provider+0x18],1
 mov byte ptr [old_provider+0x1a],0
 mov byte ptr [old_provider+0x1b],0
 # The native owner field is assigned by successful Join, not TCP init.
 mov dword ptr [old_provider+0x48],0xdeadbeef
 mov dword ptr [cfg],0x805228
 mov dword ptr [cfg+0x100],offset old_client
 mov dword ptr [cfg+0x135],offset retained_empty
 inc dword ptr [retained_empty-12]
 mov dword ptr [cfg+0xb7],offset manager
 mov byte ptr [cfg+0xf7],0x30
 mov byte ptr [cfg+0xf8],1
 mov dword ptr [cfg+0x125],offset room_list
 mov dword ptr [manager+0x173],offset cfg
 mov dword ptr [room_list],0x800a68
 mov dword ptr [room_list+0x103],offset row_array
 mov dword ptr [room_list+0x107],offset row_array+8
 mov dword ptr [room_list+0x10b],offset row_array+8
 mov dword ptr [row0],0x8056e4
 mov dword ptr [row1],0x8056e4
 mov dword ptr [row0+0x134],offset desc0
 mov dword ptr [row1+0x134],offset desc1
 mov dword ptr [desc0],0x833768
 mov dword ptr [desc1],0x833768
 mov dword ptr [desc0+8],offset other_token
 mov dword ptr [desc1+8],offset token
 mov dword ptr [desc0+0x25],0x11111111
 mov dword ptr [desc1+0x25],0x22222222
 mov dword ptr [0x7fc14c],offset clock
'''
        fixture='''
.align 4
manager:.space 0x200
room_list:.space 0x200
row_array:.long row0,row1
row0:.space 0x140
row1:.space 0x140
desc0:.space 0x85
desc1:.space 0x85
.align 4
native_join_calls:.long 0
native_init_calls:.long 0
.long 1,64,38
other_token:
'''+utf16('Co-op 00000000000000000000000000000000')
        getter='''
 cmp ecx,offset room_list
 jne failed
 mov eax,[esp+4]
 cmp eax,2
 jae no_row
 mov eax,[row_array+eax*4]
 ret 4
no_row:
 xor eax,eax
 ret 4
'''
        select='''
 cmp ecx,offset room_list
 jne failed
 cmp dword ptr [esp+8],0
 jne failed
 mov eax,[esp+4]
 mov eax,[row_array+eax*4]
 mov [room_list+0x10f],eax
 ret 8
'''
        join='''
 cmp ecx,offset cfg
 jne failed
 cmp dword ptr [esp+4],0
 jne failed
 inc dword ptr [native_join_calls]
 mov byte ptr [old_client+8],1
 mov byte ptr [old_provider+0x1a],1
 mov dword ptr [old_provider+0x48],offset old_client
 ret 4
'''
        base=((0x6cdf30,'indexed_row','ax',getter),
              (0x6cded0,'select_row','ax',select),
              (0x6cde60,'selected_row','ax','mov eax,[ecx+0x10f]\nret'),
              (0x4a9820,'native_join','ax',join),
              (0x7fc14c,'clock_iat','aw','.long 0'),
              (0x6d7800,'clock_api','ax',f'clock:\nmov eax,{elapsed}\nret'))
        changes=(('',8,1),('mov dword ptr [row0],0',13,0),('mov dword ptr [desc0+8],offset token',13,0),
            ('mov byte ptr [old_provider+0x18],0',7,0),
            ('mov byte ptr [old_provider+0x1a],1',13,0),
            ('mov byte ptr [old_provider+0x1b],1',13,0),
            ('mov dword ptr [desc1+8],offset other_token',7,0),
            ('mov dword ptr [desc1+0x25],0',13,0),
            ('mov dword ptr [room_list+0x107],offset row_array+65*4\n'
             'mov dword ptr [room_list+0x10b],offset row_array+65*4',13,0))
        for mutation,state,joins in changes:
            with self.subTest(mutation=mutation):
                body=f'''
 call {h['discover']}
 cmp dword ptr [{p.DATA:#x}],{state}
 jne failed
 cmp dword ptr [{p.DATA+220:#x}],0
 jne failed
 cmp dword ptr [native_join_calls],{joins}
 jne failed
'''
                r=case(body,setup=setup+mutation,more=base,fixture_more=fixture,module=p)
                self.assertEqual(r.returncode,0,r.stderr.decode())

        # Native16: execute the previously omitted first TCP-init tick, then
        # enumerate with an unjoined Provider whose owner field is not valid yet.
        init='''
 cmp ecx,offset old_client
 jne failed
 cmp dword ptr [esp+4],offset cfg+0x135
 jne failed
 cmp dword ptr [cfg+0x135],offset endpoint
 jne failed
 inc dword ptr [native_init_calls]
 mov byte ptr [old_provider+0x18],1
 ret 4
'''
        body=f'''
 call {h['discover']}
 cmp dword ptr [{p.DATA:#x}],7
 jne failed
 cmp dword ptr [{p.DATA+280:#x}],1
 jne failed
 cmp dword ptr [{p.DATA+220:#x}],0
 jne failed
 cmp dword ptr [native_init_calls],1
 jne failed
 cmp dword ptr [native_join_calls],0
 jne failed
 cmp dword ptr [endpoint-12],2
 jne failed
 cmp dword ptr [retained_empty-12],1
 jne failed
 call {h['discover']}
 cmp dword ptr [{p.DATA:#x}],8
 jne failed
 cmp dword ptr [native_init_calls],1
 jne failed
 cmp dword ptr [native_join_calls],1
 jne failed
 cmp dword ptr [old_provider+0x48],offset old_client
 jne failed
'''
        r=case(body,setup=setup+f'mov dword ptr [{p.DATA+280:#x}],0\n',
               more=base+((0x635cb0,'native_tcp_init','ax',init),),
               fixture_more=fixture,native_assignment=True,module=p)
        self.assertEqual(r.returncode,0,r.stderr.decode())


        # ER-001: actual native indexed getter, verified from parent SHA7af5...
        # at6cdf30..6cdf68. Metadata validity alone cannot authorize its read.
        native_getter=bytes.fromhex('568b74240885f67c2a8b910301000085d2750433c0eb0b8b81070100002bc2c1f8023bf07d0d8b81030100008b04b05ec2040033c05ec20400')
        native_base=tuple((at,name,flags,('.byte '+','.join(str(b)for b in native_getter))
                          if at==0x6cdf30 else text)for at,name,flags,text in base)
        denied='cmp eax,0x3ffff000\nje vector_unreadable\nmov eax,1\nret\nvector_unreadable:\nxor eax,eax\nret'
        for mutation,state,joins in (('',8,1),(
                'mov dword ptr [room_list+0x103],0x3ffff000\n'
                'mov dword ptr [room_list+0x107],0x3ffff004\n'
                'mov dword ptr [room_list+0x10b],0x3ffff004',13,0)):
            with self.subTest(actual_getter=True,mutation=mutation):
                body=f"""
 call {h['discover']}
 cmp dword ptr [{p.DATA:#x}],{state}
 jne failed
 cmp dword ptr [{p.DATA+220:#x}],0
 jne failed
 cmp dword ptr [native_join_calls],{joins}
 jne failed
"""
                r=case(body,setup=setup+mutation,more=native_base,
                       fixture_more=fixture,readable_code=denied,module=p)
                self.assertEqual(r.returncode,0,r.stderr.decode())


class GuestReadiness(unittest.TestCase):
    def test_ready_once_only_after_new_native_delivery_identity(self):
        h=p.code()[1]
        setup=f'''
 mov dword ptr [{p.DATA:#x}],8
 mov dword ptr [{p.DATA+4:#x}],2
 mov dword ptr [{p.DATA+16:#x}],42
 mov dword ptr [{p.DATA+20:#x}],332
 mov dword ptr [{p.DATA+40:#x}],0x04030201
 mov dword ptr [{p.DATA+56:#x}],0x11111111
 mov dword ptr [{p.DATA+188:#x}],offset old_client
 mov dword ptr [{p.DATA+192:#x}],offset old_provider
 mov dword ptr [{p.carrier.DATA:#x}],4
 mov dword ptr [{p.carrier.DATA+4:#x}],2
 mov dword ptr [{p.carrier.DATA+12:#x}],offset cfg
 mov dword ptr [{p.carrier.DATA+24:#x}],43
 mov dword ptr [{p.carrier.DATA+48:#x}],0xaabbccdd
 mov dword ptr [{p.carrier.DATA+84:#x}],0x22222222
 mov dword ptr [0xd0a03c],2
 mov dword ptr [0xd0e004],3
 mov dword ptr [old_client],0x824ec0
 mov dword ptr [old_client+9],0x824d34
 mov byte ptr [old_client+8],1
 mov byte ptr [old_client+0x10b],38
 mov word ptr [old_client+0x138],8
 mov dword ptr [old_client+0x130],2
 mov dword ptr [old_client+4],offset old_provider
'''
        ready=f'''
 cmp ecx,offset cfg
 jne failed
 cmp dword ptr [esp+4],{p.DATA+304:#x}
 jne failed
 cmp byte ptr [{p.DATA+312:#x}],1
 jne failed
 inc dword ptr [ready_native_calls]
 mov byte ptr [old_client+0x104],1
 # Original native callbacks may use floating point and caller-saved regs.
 fld1
 pxor xmm0,xmm0
 mov ecx,0xdeadbeef
 mov edx,0xcafebabe
 ret 4
'''
        more=((0x7fc14c,'clock_iat','aw','.long clock'),
              (0x6d7800,'clock_api','ax','clock:\nmov eax,1000\nret'),
              (0x484ae0,'ready','ax',ready),
              (p.host.entry.code()[1]['pump'],'old_pump','ax','ret'),
              (0xd02000,'context','aw','.long 0'))
        mutations=(('',9,1),(f'mov dword ptr [{p.carrier.DATA+24:#x}],99',13,0),
                   (f'mov dword ptr [{p.carrier.DATA+28:#x}],999',13,0),
                   (f'mov dword ptr [{p.carrier.DATA:#x}],3',8,0),
                   ('mov dword ptr [old_provider+0x48],0',8,0))
        for mutation,state,wanted in mutations:
            with self.subTest(mutation=mutation):
                body=f'''
 stc
 call {h['pump']}
 jnc failed
 cmp dword ptr [{p.DATA:#x}],{state}
 jne failed
 cmp dword ptr [ready_native_calls],{wanted}
 jne failed
 call {h['pump']}
 cmp dword ptr [ready_native_calls],{wanted}
 jne failed
'''
                r=case(body,setup=setup+mutation,more=more,fixture_more='ready_native_calls:.long 0\n')
                self.assertEqual(r.returncode,0,r.stderr.decode())

class BuildManifest(unittest.TestCase):
    def test_composed_hook_ledger_preserves_prior_reports_and_exact_image(self):
        import json
        import subprocess
        root=Path(__file__).resolve().parents[1]
        work=root/'poc/alpha02-goal05/work'
        if not (work/'entry-host-v1-native13.exe').exists():
            self.skipTest('Lawful private build inputs unavailable')
        subprocess.run(['python',str(root/'poc/alpha02-goal05/build.py'),'--entry-reconnect'],
                       cwd=root,check=True,capture_output=True)
        manifest=json.loads((work/'entry-reconnect-build.json').read_text())
        self.assertEqual(manifest['entry_load'],p.host.entry.transform(
            (work/'entry-capture.exe').read_bytes())[1])
        self.assertEqual(manifest['entry_host'],p.host.transform(
            (work/'entry-load.exe').read_bytes())[1])
        self.assertEqual(manifest['entry_reconnect'],p.transform(
            (work/'entry-host.exe').read_bytes())[1])
        self.assertEqual(p.pe.sha((work/'entry-reconnect.exe').read_bytes()),
                         'e1bc41eab67678df116590051b9f6c25faccc9bb42981aacbe1ecebd4a51578b')


if __name__=='__main__':unittest.main()
