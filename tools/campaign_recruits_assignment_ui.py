"""PRIVATE startup-Bunker original Recruits assignment controls.

Uses original native buttons/delegates/text and the separately reviewed native
agreement/backend. The experimental seam is LIMITED to the pinned admitted
saved-Bunker start at tick738 and its original three IDs, before gameplay input.
This is not a general noncombat/queued-input guard or public recruitment feature.
The owned supervisor must pin the original saved fixture and withhold gameplay
inputs until both windows are ready. No code is included in the default build.

The opt-in natural_active argument replaces only that startup predicate with
the independently qualified natural lifecycle. The composing diagnostic must
still wait for BOTH original views before enabling test inputs; remote UI-ready
discovery, automatic paired opening and membership-loss recovery are pending.

Pending agreement/backend states block the original Game mode setter BEFORE
retiring its current Recruits window. Process exit remains the failure recovery;
membership-loss recovery and natural synchronized opening are not implemented.
"""
from functools import lru_cache
import struct

from tools import campaign_recruits_assignment_protocol as protocol
from tools.campaign_freeport_debrief_patch import assemble

action=protocol.action
view=action.view
pe=view.pe
ADDRESS,DATA=0xd17000,0xd19000
SOURCE_SHA='d264c77f0fddbc7c3597e4fa1957330f9fa41cbd3cd9435f5916e38165c69972'
IDS=(63635456,62455808,65142784)
MODE=0x471ad0
MODE_BYTES=bytes.fromhex('6aff680a307c00')
CONSTRUCT=0x4d680e


@lru_cache(maxsize=4)
def code(old_profile,old_destroy,old_tick,scope,available,request,*,
         natural_active=None,old_construct=0x4d5d60):
    if natural_active is not None and (type(natural_active)is not int or
            not 0x10000<=natural_active<0x2000000):
        raise ValueError('Bounded qualified natural lifecycle predicate required')
    c=action.cache.code()[1]
    # Native6c8bf0 widens a narrow string. Retain each old literal's full extent
    # so all instructions, delegates, authority hooks and symbol addresses stay
    # byte-identical to the accepted ownership experiment.
    text={name:((value.removeprefix('Assign ')if name.startswith('assign_')else value)+'\0')
          .encode('ascii').ljust(2*(len(value)+1),b'\0')for name,value in (
        ('unavailable','Assignment unavailable'),('owner_host','Owner: Host'),
        ('owner_guest','Owner: Guest'),('waiting','Assigning...'),
        ('refused','Assignment refused'),('stopped','Assignment stopped'),
        ('assign_host','Assign Host'),('assign_guest','Assign Guest'))}
    asm=f'''.intel_syntax noprefix
.section .text,"ax"
.global constructed,profile,destroy,tick,close_guard,seam,host_click,guest_click,refresh
.equ U,{DATA:#x}
.equ V,{view.DATA:#x}
.equ Q,{protocol.DATA:#x}
.equ A,{action.DATA:#x}

# Original constructor CALL4d680e has one argument and native profile SEH frame.
constructed:
 push dword ptr [esp+4]
 call {old_construct:#x}
 pushfd
 pushad
 cld
 cmp dword ptr [V],2
 jne construct_return
 cmp ebp,[V+8]
 jne construct_return
 cmp dword ptr [ebp],0x808bc0
 jne construct_return
 cmp dword ptr [U],0
 jne construct_return
 mov dword ptr [U],1
 mov [U+4],ebp
 mov dword ptr [U+8],0
 mov dword ptr [U+12],0
 mov dword ptr [U+16],0
 mov dword ptr [U+20],0
 mov dword ptr [U+24],0
 mov dword ptr [U+28],0
 mov dword ptr [U+44],0xffffffff
 mov dword ptr [U+60],0
 sub esp,64
 mov ebp,esp
 mov esi,[U+4]
 mov edi,offset buttons
 mov ebx,3
make_button:
 push 0x15b
 call 0x6c4dd0
 add esp,4
 test eax,eax
 jz construct_failed
 mov [ebp+40],eax
 push dword ptr [0x82ea44]
 push dword ptr [edi]
 lea ecx,[ebp]
 call 0x6c8bf0
 push 0
 push dword ptr [edi+4]
 lea eax,[ebp+4]
 push eax
 mov ecx,esi
 call 0x4d8ff0
 mov eax,[edi+12]
 mov [ebp+24],eax
 mov eax,[edi+16]
 mov [ebp+28],eax
 mov dword ptr [ebp+32],0
 mov dword ptr [ebp+36],0
 push 0
 lea eax,[ebp]
 push eax
 lea eax,[ebp+4]
 push eax
 lea eax,[ebp+24]
 push eax
 push esi
 mov ecx,[ebp+40]
 call 0x65bcb0
 mov [ebp+40],eax
 mov edx,[edi+8]
 mov [U+edx],eax
 inc dword ptr [U+28]
 # All new controls start disabled, including a partial construction.
 push 0
 mov ecx,eax
 call 0x6d1350
 mov eax,[edi+20]
 mov [ebp+44],eax
 mov eax,[edi+24]
 mov [ebp+48],eax
 lea eax,[ebp+44]
 push eax
 mov ecx,[ebp+40]
 call 0x6c6600
 mov ecx,[ebp+4]
 test ecx,ecx
 jz no_delegate
 lea eax,[ebp+4]
 push eax
 call 0x6c7d40
no_delegate:
 lea ecx,[ebp]
 call release_string
 add edi,28
 dec ebx
 jnz make_button
 mov dword ptr [U],2
 mov eax,[V+16]
 call refresh
 # Game publishes its current-window pointer only after this constructor.
 mov dword ptr [U+52],1
 jmp construct_cleanup
construct_failed:
 mov dword ptr [U],13
 inc dword ptr [U+32]
construct_cleanup:
 add esp,64
construct_return:
 popad
 popfd
 ret 4

release_string:
 mov eax,[ecx]
 mov dword ptr [ecx],0
 sub eax,12
 dec dword ptr [eax]
 jnz string_done
 push eax
 call 0x6c4e50
 add esp,4
string_done:
 ret

# EAX=new UI selection; never edits Actor selection or original profile frame.
profile:
 pushfd
 pushad
 cmp dword ptr [U],2
 jne profile_return
 cmp esi,[U+4]
 jne profile_return
 mov eax,[esp+68]
 call refresh
profile_return:
 popad
 popfd
 jmp {old_profile:#x}

refresh:
 pushfd
 pushad
 cld
 cmp dword ptr [U],2
 jne refresh_return
 cmp dword ptr [V],2
 jne refresh_return
 mov edx,[V+8]
 cmp edx,[U+4]
 jne refresh_return
 mov [U+20],eax
 inc dword ptr [U+40]
 mov edx,[Q]
 mov [U+44],edx
 mov edx,[A+40]
 mov [U+76],edx
 mov dword ptr [U+24],0
 mov ecx,[V+12]
 dec ecx
 cmp ecx,5
 ja owner_unknown
 inc ecx
 xor ebx,ebx
find_owner:
 cmp eax,[V+128+ebx*4]
 je owner_found
 inc ebx
 cmp ebx,ecx
 jb find_owner
 jmp owner_unknown
owner_found:
 mov eax,[V+192+ebx*4]
 mov [U+24],eax
owner_unknown:
 mov edi,offset unavailable
 mov ebx,1000
 mov eax,[Q]
 cmp eax,14
 je caption_stopped
 cmp eax,13
 je caption_refused
 cmp eax,0
 je caption_owner
 cmp eax,4
 jne caption_waiting
caption_owner:
 cmp dword ptr [U+24],1
 je caption_host
 cmp dword ptr [U+24],38
 jne caption_ready
 mov edi,offset owner_guest
 mov ebx,38
 jmp caption_ready
caption_host:
 mov edi,offset owner_host
 mov ebx,1
 jmp caption_ready
caption_waiting:
 mov edi,offset waiting
 mov ebx,1001
 jmp caption_ready
caption_refused:
 mov edi,offset refused
 mov ebx,1013
 jmp caption_ready
caption_stopped:
 mov edi,offset stopped
 mov ebx,1014
caption_ready:
 cmp ebx,[U+60]
 je caption_unchanged
 mov eax,[U+16]
 mov edx,0x15b
 call {c['readable']:#x}
 test eax,eax
 jz caption_unchanged
 mov eax,[U+16]
 mov eax,[eax+0x14b]
 mov edx,0x102
 call {c['readable']:#x}
 test eax,eax
 jz caption_unchanged
 sub esp,4
 push dword ptr [0x82ea44]
 push edi
 lea ecx,[esp+8]
 call 0x6c8bf0
 mov eax,[U+16]
 mov ecx,[eax+0x14b]
 # Native text constructor/draw use String+EB. FA is a style DWORD.
 add ecx,0xeb
 push esp
caption_assign:
 call repaint_string
 mov ecx,esp
 call release_string
 add esp,4
 mov [U+60],ebx
caption_unchanged:
 mov dword ptr [U+56],0
 call {available:#x}
 test eax,eax
 jz buttons_ready
 call {scope:#x}
 test eax,eax
 jz buttons_ready
 cmp dword ptr [Q+116],1
 jne buttons_ready
 mov dword ptr [U+56],1
buttons_ready:
 xor eax,eax
 cmp dword ptr [U+56],1
 jne host_enabled
 cmp dword ptr [U+24],38
 sete al
host_enabled:
 push eax
 mov ecx,[U+8]
 call 0x6d1350
 xor eax,eax
 cmp dword ptr [U+56],1
 jne guest_enabled
 cmp dword ptr [U+24],1
 sete al
guest_enabled:
 push eax
 mov ecx,[U+12]
 call 0x6d1350
 mov dword ptr [U+52],0
refresh_return:
 popad
 popfd
 ret

host_click:
 pushfd
 pushad
 mov edx,1
 jmp clicked
guest_click:
 pushfd
 pushad
 mov edx,38
clicked:
 cmp dword ptr [U],2
 jne click_refused
 mov eax,[esp+24]
 cmp eax,[U+4]
 jne click_refused
 mov ecx,eax
 mov eax,[V+16]
 call {request:#x}
 test eax,eax
 jz click_refused
 inc dword ptr [U+36]
 jmp click_refresh
click_refused:
 inc dword ptr [U+32]
click_refresh:
 mov dword ptr [U+52],1
 mov eax,[V+16]
 call refresh
 popad
 popfd
 ret 4
no_click:
 ret 4

tick:
 pushfd
 pushad
 cmp dword ptr [U],2
 jne tick_return
 cmp dword ptr [V],2
 jne tick_return
 cmp esi,[V+4]
 jne tick_return
 mov eax,[0x8bc384]
 test eax,eax
 jz tick_return
 mov edx,[U+4]
 cmp [eax+0x122],edx
 jne tick_return
 mov eax,[V+16]
 cmp eax,[U+20]
 jne tick_refresh
 mov edx,[Q]
 cmp edx,[U+44]
 jne tick_refresh
 # A full exchange can complete between two GUI frames with Q==4 at both.
 mov edx,[A+40]
 cmp edx,[U+76]
 jne tick_refresh
 cmp dword ptr [U+52],1
 jne tick_return
tick_refresh:
 call refresh
tick_return:
 popad
 popfd
 jmp {old_tick:#x}

# Guard the shared native mode setter, not just one Done button/callback ABI.
close_guard:
 pushfd
 pushad
 mov eax,[U+4]
 test eax,eax
 jz close_original
 cmp ecx,[0x8bc384]
 jne close_original
 cmp [ecx+0x122],eax
 jne close_original
 cmp dword ptr [Q],0
 je close_backend
 cmp dword ptr [Q],4
 je close_backend
 cmp dword ptr [Q],13
 jne close_blocked
close_backend:
 cmp dword ptr [A],0
 je close_original
 cmp dword ptr [A],3
 je close_original
 cmp dword ptr [A],13
 je close_original
close_blocked:
 inc dword ptr [U+64]
 popad
 popfd
 ret 4
close_original:
 popad
 popfd
 .byte '''+','.join(str(x)for x in MODE_BYTES)+f'''
 jmp {MODE+len(MODE_BYTES):#x}

destroy:
 pushfd
 cmp edi,[U+4]
 jne destroy_return
 mov dword ptr [U],0
 mov dword ptr [U+4],0
 mov dword ptr [U+8],0
 mov dword ptr [U+12],0
 mov dword ptr [U+16],0
 mov dword ptr [U+52],0
destroy_return:
 popfd
 jmp {old_destroy:#x}

# EXPERIMENTAL startup fixture, not a general combat/packet-drain predicate.
# It remains true through both prepare and commit; owners may change1<->38.
seam:
 pushfd
 pushad
 cmp dword ptr [U],2
 jne seam_no
 cmp dword ptr [V],2
 jne seam_no
 cmp ecx,[0x8bc564]
 jne seam_no
 cmp ecx,[V+4]
 jne seam_no
 cmp dword ptr [ecx+0x2eb],738
 jne seam_no
 cmp dword ptr [V+12],3
 jne seam_no
'''
    if natural_active is None:
        for i,ident in enumerate(IDS):
            asm+=f' cmp dword ptr [V+128+{i}*4],{ident}\n jne seam_no\n'
    else:
        startup=''' cmp dword ptr [ecx+0x2eb],738
 jne seam_no
 cmp dword ptr [V+12],3
 jne seam_no
'''
        if asm.count(startup)!=1:raise ValueError('Exact private startup seam required')
        asm=asm.replace(startup,f''' call {natural_active:#x}
 test eax,eax
 jz seam_no
 mov eax,[V+12]
 dec eax
 cmp eax,5
 ja seam_no
''',1)
    asm+=f'''
 mov eax,[U+4]
 cmp eax,[V+8]
 jne seam_no
 mov edx,[0x8bc384]
 test edx,edx
 jz seam_no
 cmp dword ptr [edx+0x156],8
 jne seam_no
 cmp [edx+0x122],eax
 jne seam_no
 mov dword ptr [esp+28],1
 jmp seam_done
seam_no:
 mov dword ptr [esp+28],0
seam_done:
 popad
 popfd
 ret

.balign 4
buttons:
 .long unavailable,no_click,16,450,480,320,26
 .long assign_host,host_click,8,450,516,150,26
 .long assign_guest,guest_click,12,620,516,150,26
'''
    for name,blob in text.items():
        asm+=name+':\n .byte '+','.join(str(x)for x in blob)+'\n'
    # Append without moving any previously accepted entry/delegate/data label.
    # Same String assignment ABI; only its existing Owner-label call is routed
    # here. Repaint the native text child after its value changes, as original
    # WText style setters and WButton enable updates do through virtual+0x0c.
    asm+='''
repaint_string:
 push ecx
 push dword ptr [esp+8]
 call 0x6c8e80
 pushfd
 pushad
 mov ecx,[esp+36]
 sub ecx,0xeb
 call 0x6c7260
 popad
 popfd
 add esp,4
 ret 4
'''
    machine,symbols=assemble(asm,ADDRESS,'constructed')
    if len(machine)>4096:raise ValueError('Private native controls exceed one RX page')
    return machine,symbols


def build_parts(raw):
    if pe.sha(raw)!=SOURCE_SHA:raise ValueError('Exact private auto-open native view required')
    targets={}
    for name,at in (('receive',protocol.RECEIVE),('profile',0x4d5f60),
                    ('destroy',0x4d68dd),('tick',view.TICK)):
        pos=at-pe.BASE
        if raw[pos]!=0xe9:raise ValueError('Existing composed JMP owner required')
        targets[name]=at+5+struct.unpack_from('<i',raw,pos+1)[0]
    pos=action.SELECTOR_CALL-pe.BASE
    if raw[pos]!=0xe8:raise ValueError('Existing native selector CALL required')
    selector=action.SELECTOR_CALL+5+struct.unpack_from('<i',raw,pos+1)[0]
    if selector!=0xd0061b:raise ValueError('Exact preserved selector chain required')
    if raw[MODE-pe.BASE:MODE-pe.BASE+7]!=MODE_BYTES:
        raise ValueError('Exact complete native mode setter prologue required')
    if raw[CONSTRUCT-pe.BASE:CONSTRUCT-pe.BASE+5]!=bytes.fromhex('e84df5ffff'):
        raise ValueError('Exact original constructor profile CALL required')
    if raw[protocol.CALLBACK-pe.BASE:protocol.CALLBACK-pe.BASE+12]!=bytes.fromhex('8b31508b4424145052ff5610'):
        raise ValueError('Exact complete original Provider callback required')
    if raw[protocol.SERVER_CHAT-pe.BASE:protocol.SERVER_CHAT-pe.BASE+5]!=bytes.fromhex('e862050000'):
        raise ValueError('Exact original Server chat CALL required')
    _,ph=protocol.code(targets['receive'],0)
    ui,uh=code(targets['profile'],targets['destroy'],targets['tick'],
               ph['scope'],ph['available'],ph['begin'])
    wire,actual=protocol.code(targets['receive'],uh['seam'])
    if ph!=actual:raise ValueError('Protocol symbol locations changed with seam target')
    backend,ah=action.code(selector)
    sections=((b'.raxp',protocol.ADDRESS,wire,0x60000020),
              (b'.raxa',action.ADDRESS,backend,0x60000020),
              (b'.raxd',action.DATA,bytes(4096),0xc0000040),
              (b'.raxu',ADDRESS,ui,0x60000020),
              (b'.raxq',protocol.DATA,bytes(4096),0xc0000040),
              (b'.raxs',DATA,bytes(4096),0xc0000040))
    hooks=((protocol.CALLBACK,12,ph['callback'],0xe9,'callback'),
           (protocol.RECEIVE,5,ph['receive'],0xe9,'receive'),
           (protocol.SERVER_CHAT,5,ph['server_chat'],0xe8,'server_chat'),
           (action.SELECTOR_CALL,5,ah['selector'],0xe8,'selector'),
           (CONSTRUCT,5,uh['constructed'],0xe8,'constructed'),
           (0x4d5f60,6,uh['profile'],0xe9,'profile'),
           (0x4d68dd,6,uh['destroy'],0xe9,'destroy'),
           (view.TICK,6,uh['tick'],0xe9,'tick'),
           (MODE,7,uh['close_guard'],0xe9,'close_guard'))
    return sections,hooks,dict(targets=targets,ui=uh,protocol=ph,action=ah)


def transform(raw):
    sections,hooks,_=build_parts(raw)
    h,opt,table=pe.pe._headers(raw);count=struct.unpack_from('<H',raw,h+6)[0]
    first=table+count*40
    if (len(raw)%4096 or first+240>struct.unpack_from('<I',raw,opt+60)[0]
            or raw[first:first+240]!=bytes(240)
            or struct.unpack_from('<I',raw,opt+56)[0]>protocol.ADDRESS-pe.BASE):
        raise ValueError('Six unused headers and disjoint bounded RX/RW pages required')
    out=bytearray(raw)
    for i,(name,at,body,flags)in enumerate(sections):
        if len(body)>4096:raise ValueError('Finite private assignment helper page exceeded')
        start=len(out);out+=body+bytes(4096-len(body))
        struct.pack_into('<8sIIIIIIHHI',out,first+i*40,name,len(body),at-pe.BASE,
                         4096,start,0,0,0,0,flags)
    struct.pack_into('<H',out,h+6,count+6)
    for field in (4,8):struct.pack_into('<I',out,opt+field,struct.unpack_from('<I',raw,opt+field)[0]+3*4096)
    struct.pack_into('<I',out,opt+56,DATA-pe.BASE+4096)
    for at,size,target,opcode,label in hooks:
        out[at-pe.BASE:at-pe.BASE+size]=bytes([opcode])+struct.pack('<i',target-at-5)+b'\x90'*(size-5)
    return bytes(out)


def snapshot(mem):
    names=('status','screen','host_button','guest_button','owner_button','selected','owner',
           'widgets','refusals','requests','refreshes','last_protocol','reserved48','dirty',
           'host_enabled','caption','blocked_modes','reserved68','reserved72','last_commit')
    result=dict(zip(names,[mem.u32(DATA+4*i)for i in range(len(names))]))
    result['protocol']=dict(zip(('state','world','screen','epoch','sequence','client',
        'last_guest_sequence','provider','reserved32','completed','refusals','parks',
        'host_member','guest_member','guest_source','guest_dpid','active_frame'),
        [mem.u32(protocol.DATA+4*i)for i in range(17)]))
    result['transaction']=[mem.u32(protocol.DATA+128+4*i)for i in range(9)]
    result['backend']=dict(zip(('state','world','id','destination','tick','old_owner',
        'actor','count','fingerprint','prepares','commits','action','selector_phase',
        'vector','refusals','parks'),[mem.u32(action.DATA+4*i)for i in range(16)]))
    result['view_owners']=[mem.u32(view.DATA+192+4*i)for i in range(6)]
    widgets={}
    for name in ('host_button','guest_button','owner_button'):
        at=result[name]
        if not at:continue
        child=mem.u32(at+0x14b)
        widgets[name]=dict(address=at,enabled=mem.read(at+0x102,1)[0],
            rectangle=[mem.u32(at+x)for x in (0xc3,0xc7,0xcb,0xcf)],
            caption=mem.text(mem.u32(child+0xeb))if child else None)
    result['widgets_native']=widgets
    world=mem.u32(0x8bc564)
    if world:
        observation=dict(tick=mem.u32(world+0x2eb),actors=[],fx=[])
        for i in range(min(mem.u32(view.DATA+12),6)):
            actor=mem.u32(view.DATA+160+4*i)
            if not actor:continue
            head=mem.u32(actor+0x1062)
            observation['actors'].append(dict(id=mem.u32(actor+0x146),owner=mem.u32(actor+0x163),
                hp=struct.unpack('<i',mem.read(actor+0x281,4))[0],action=mem.text(mem.u32(actor+0xf8e)),
                orders=mem.u32(actor+0x1066),order_head=head,
                links=[mem.u32(head),mem.u32(head+4)]if head else None))
        begin=mem.u32(world+0x743);end=mem.u32(world+0x747)
        if not begin or not begin<=end<=begin+8192*8 or (end-begin)%8:
            observation['gap']='Bounded native registry required for assignment observation'
            result['guard_observation']=observation
            return result
        for at in range(begin,end,8):
            obj=mem.u32(at)
            if obj and mem.u32(obj)==0x80ec10:
                observation['fx'].append(dict(id=mem.u32(obj+0x146),kind=mem.u32(obj+0x1a5),
                    retired=mem.read(obj+0x141,1)[0]))
        result['guard_observation']=observation
    return result
