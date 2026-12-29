"""Current Guest map-apply receipt over the existing native DirectPlay carrier.

This bounded milestone leaves all cold-map input/departure holds installed.
Receipt acceptance is not departure authority. A later departure gate must call
``confirmed`` again and qualify its fresh selection/capture separately.
"""

import struct

from tools import campaign_cold_map_scope as scope
from tools import campaign_map_updates as updates
from tools.campaign_freeport_debrief_patch import assemble


PARENT_SHA = '1b74633d2d36f6a637ff313b657523e01484cfd4b157351ecbedb10eb8acbb7d'
DATA = updates.DATA + 1024
STATE_BYTES = 1024
MAGIC = 0x434d3947  # G9MC, reserved native chat control prefix
PAYLOAD_BYTES = 108
PACKET_BYTES = 16 + PAYLOAD_BYTES
APPLY_CALL = 0x15b044a
OLD_APPLY = 0x15b052b
OLD_CALLBACK = 0x16183c8
OLD_RECEIVE = 0x1618138
OLD_SERVER = 0x16181f7
COLD_LIVE = 0x1625015


def code(address, *, readable=None, cold_live=COLD_LIVE):
    entry = scope.retention.entry
    if readable is None:
        readable = scope.handoff.cache_code()[1]['readable']
    # Use the same bounded native Provider/member validators as Load delivery.
    # The current map Client replaces the lobby-only source association.
    probe = updates.carrier.probe.source
    helpers = probe.ingress_assembly({'readable': readable})
    helpers = helpers[helpers.index('\nserver_provider:'):helpers.index('\nserver_chat:')]
    helpers = helpers.replace('P+', 'R+').replace('[S+20]', '[W+12]')
    with updates.pe.capture() as emitted:
        updates.carrier.code.cache_clear()
        updates.carrier.code(0x180000, 0x180100, 0x180200, file_handoff=True)
    carrier_source = next(s.text for s in emitted if s.address == updates.carrier.ADDRESS)
    held = carrier_source[carrier_source.index('\nauthenticated:'):
                          carrier_source.index('\ncallback:')]
    held = held.replace('Q+', 'R+').replace(
        f"{probe.view.cache.code()[1]['readable']:#x}", f'{readable:#x}')
    return assemble(f'''.intel_syntax noprefix
.section .text,"ax"
.global applied,callback,receive,server_chat,confirmed,live,header,authenticated
.equ K,{DATA:#x}
.equ R,K+512
.equ W,{updates.DATA:#x}
.equ J,{scope.reconnect.DATA:#x}

live:
 call {cold_live:#x}
 test eax,eax
 jz bad
 call {scope.MAP_SCOPE:#x}
 ret
bad:
 xor eax,eax
 ret
yes:
 mov eax,1
 ret

# Already inside the existing native tick's FX/register-preserving wrapper.
# Only a newly applied snapshot can generate a confirmation. No Provider
# callback can manufacture a GUI apply, and duplicates do not send again.
applied:
 push dword ptr [W+60]
 call {OLD_APPLY:#x}
 pop eax
 cmp eax,[W+60]
 je done
 call live
 test eax,eax
 jz done
 cmp dword ptr [W+24],38
 jne done
 cmp dword ptr [K+68],0
 jne done
 mov dword ptr [K+68],1
 mov dword ptr [K+256],{MAGIC:#x}
 mov dword ptr [K+260],1
 mov dword ptr [K+264],0
 mov eax,[W+36]
 mov [K+268],eax
 mov eax,[W+52]
 mov [K+272],eax
 mov eax,[J+16]
 mov [K+276],eax
 mov eax,[J+20]
 mov [K+280],eax
 mov esi,J+40
 mov edi,K+284
 mov ecx,20
 rep movsd
 mov dword ptr [K+240],K+256
 # The original serializer reads the character count at data pointer - 4.
 mov dword ptr [K+252],{PAYLOAD_BYTES//2}
 inc dword ptr [K+4]
 push 0
 push 0
 push K+240
 mov ecx,[W+12]
 call 0x6347f0
 mov dword ptr [K+68],0
done:
 ret

# Receipt state is historical until this read-only gate rechecks the current
# map and actual peer. It does not enable an input or invoke native travel.
confirmed:
 call live
 test eax,eax
 jz bad
 cmp dword ptr [W+24],1
 jne bad
 cmp dword ptr [K],1
 jne bad
 mov esi,W+4
 mov edi,K+40
 mov ecx,6
 # world, manager, Client, root, child, role are the map's exact local lease.
 repe cmpsd
 jne bad
 mov eax,[W+28]
 cmp eax,[K+64]
 jne bad
 mov esi,J+16
 mov edi,K+80
 mov ecx,26
 repe cmpsd
 jne bad
 mov eax,[K+28]
 mov edx,8
 call {readable:#x}
 test eax,eax
 jz bad
 mov eax,[K+28]
 mov edx,[eax+4]
 cmp edx,[K+32]
 jne bad
 mov [R+164],eax
 mov ecx,[W+32]
 mov [R+144],ecx
 call server_member
 test eax,eax
 jz bad
 mov eax,[R+120]
 cmp eax,[K+24]
 jne bad
 mov edi,[K+36]
 mov ecx,[W+32]
 call server_provider
 test eax,eax
 jz bad
 mov eax,[K+36]
 mov edx,0x54
 call {readable:#x}
 test eax,eax
 jz bad
 mov eax,[K+36]
 cmp dword ptr [eax],0x832aa4
 jne bad
 mov ecx,[W+32]
 cmp [eax+0x48],ecx
 jne bad
 mov eax,1
 ret

prefix:
 cmp ebx,20
 jb bad
 mov eax,esi
 mov edx,20
 call {readable:#x}
 test eax,eax
 jz bad
 cmp dword ptr [esi],0x12e
 jne bad
 cmp dword ptr [esi+16],{MAGIC:#x}
 jne bad
 jmp yes
header:
 call prefix
 test eax,eax
 jz bad
 cmp ebx,{PACKET_BYTES}
 jne bad
 mov eax,esi
 mov edx,{PACKET_BYTES}
 call {readable:#x}
 test eax,eax
 jz bad
 cmp dword ptr [esi+8],{PAYLOAD_BYTES//2<<16:#x}
 jne bad
 cmp dword ptr [esi+12],0
 jne bad
 jmp yes

# Native HostClient echo/direct calls cannot grant remote ingress authority.
receive:
 pushfd
 pushad
 cld
 mov esi,[esp+40]
 mov ebx,[esp+44]
 call prefix
 test eax,eax
 jz receive_prior
 inc dword ptr [K+12]
 popad
 popfd
 ret 8
receive_prior:
 popad
 popfd
 jmp {OLD_RECEIVE:#x}

callback:
 pushfd
 pushad
 cld
 # A reentered callback can revoke the outer frame but cannot acquire it.
 xor eax,eax
 mov edx,1
 lock cmpxchg [R+176],edx
 je callback_owned
 mov eax,1
 mov edx,2
 lock cmpxchg [R+176],edx
 jmp callback_prior_frame
callback_owned:
 mov dword ptr [R+148],0
 call live
 test eax,eax
 jz callback_prior
 cmp dword ptr [W+24],1
 jne callback_prior
 mov ecx,[esp+24]
 cmp ecx,[W+32]
 jne callback_prior
 mov edi,[esp]
 call server_provider
 test eax,eax
 jz callback_prior
 mov edi,[esp]
 mov eax,edi
 mov edx,0x54
 call {readable:#x}
 test eax,eax
 jz callback_prior
 cmp dword ptr [edi],0x832aa4
 jne callback_prior
 mov ecx,[esp+24]
 cmp [edi+0x48],ecx
 jne callback_prior
 mov esi,[esp+20]
 mov ebx,[esp+52]
 call header
 test eax,eax
 jz callback_prior
 cmp dword ptr [R+176],1
 jne callback_prior
 mov [R+148],esp
 mov eax,[esp]
 mov [R+152],eax
 mov [R+156],esi
 mov [R+160],ebx
 mov eax,[esp+28]
 mov [R+164],eax
 mov eax,[esp+60]
 mov [R+168],eax
 mov ecx,[esp+24]
 mov [R+172],ecx
 mov esi,esp
 sub esp,36
 mov edi,esp
 mov ecx,9
 rep movsd
 popad
 popfd
 mov esi,[ecx]
 push eax
 mov eax,[esp+56]
 push eax
 push edx
 call [esi+0x10]
 pushfd
 pushad
 cld
 mov esi,esp
 lea edi,[esp+36]
 mov ecx,9
 rep movsd
 mov dword ptr [R+148],0
 mov dword ptr [R+176],0
 add esp,36
 popad
 popfd
 jmp 0x75a4ab
callback_prior:
 mov dword ptr [R+148],0
 mov dword ptr [R+176],0
callback_prior_frame:
 popad
 popfd
 jmp {OLD_CALLBACK:#x}

server_chat:
 pushfd
 pushad
 cld
 mov esi,[esp+40]
 mov ebx,[esp+60]
 call prefix
 test eax,eax
 jz server_prior
 call live
 test eax,eax
 jz rejected
 cmp dword ptr [W+24],1
 jne rejected
 mov ecx,[esp+24]
 cmp ecx,[W+32]
 jne rejected
 mov esi,[esp+40]
 mov ebx,[esp+60]
 call header
 test eax,eax
 jz rejected
 cmp dword ptr [R+176],1
 jne rejected
 call authenticated
 test eax,eax
 jz rejected
 mov eax,[esp+44]
 test eax,eax
 jz rejected
 cmp eax,[R+164]
 jne rejected
 mov edx,8
 call {readable:#x}
 test eax,eax
 jz rejected
 mov eax,[R+164]
 mov edx,[eax+4]
 cmp edx,[R+168]
 jne rejected
 mov ecx,[W+32]
 mov [R+144],ecx
 call server_member
 test eax,eax
 jz rejected
 mov esi,[esp+40]
 add esi,16
 cmp dword ptr [esi+4],1
 jne rejected
 cmp dword ptr [esi+8],0
 jne rejected
 mov eax,[W+36]
 cmp eax,[esi+12]
 jne rejected
 mov eax,[esi+16]
 test eax,eax
 jz rejected
 cmp eax,[W+48]
 ja rejected
 cmp eax,[K+16]
 jbe consumed
 mov eax,[J+16]
 cmp eax,[esi+20]
 jne rejected
 mov eax,[J+20]
 cmp eax,[esi+24]
 jne rejected
 add esi,28
 mov edi,J+40
 mov ecx,20
 repe cmpsd
 jne rejected
 # First receipt fixes the sole current peer. Replacements must cold-load.
 cmp dword ptr [K],0
 je accept_first
 mov eax,[R+164]
 cmp eax,[K+28]
 jne rejected
 mov eax,[R+152]
 cmp eax,[K+36]
 jne rejected
 mov eax,[R+168]
 cmp eax,[K+32]
 jne rejected
 mov eax,[R+120]
 cmp eax,[K+24]
 jne rejected
 call confirmed
 test eax,eax
 jz rejected
 jmp accept
accept_first:
 cmp dword ptr [R+176],1
 jne rejected
 mov eax,[R+120]
 mov [K+24],eax
 mov eax,[R+164]
 mov [K+28],eax
 mov eax,[R+168]
 mov [K+32],eax
 mov eax,[R+152]
 mov [K+36],eax
 mov esi,W+4
 mov edi,K+40
 mov ecx,6
 rep movsd
 mov eax,[W+28]
 mov [K+64],eax
 mov esi,J+16
 mov edi,K+80
 mov ecx,26
 rep movsd
accept:
 cmp dword ptr [R+176],1
 jne rejected
 mov esi,[esp+40]
 mov eax,[esi+32]
 mov [K+16],eax
 inc dword ptr [K+8]
 mov dword ptr [K],1
 jmp consumed
rejected:
 inc dword ptr [K+12]
consumed:
 popad
 popfd
 ret 8
server_prior:
 popad
 popfd
 jmp {OLD_SERVER:#x}
{helpers}
{held}
''', address, 'applied')


def overlay(raw):
    """Append a bounded private candidate; preserve the travel/input holds."""
    cold = scope.retention.entry.cold
    if cold.pe.sha(raw) != PARENT_SHA:
        raise ValueError('Exact paired-verified cold-map scope image required')
    return _append(raw)


def _append(raw):
    cold = scope.retention.entry.cold
    sections = cold.pe.sections(raw)
    _, optional, table = cold.pe.pe._headers(raw)
    last = sections[-1]
    address = last.address + last.size
    state = cold.lifecycle.offset(raw, DATA, STATE_BYTES)
    if (last.name != '.rtfp' or last.flags != 0x60000020 or last.raw_size != last.size
            or last.raw + last.raw_size != len(raw)
            or cold.pe.BASE + struct.unpack_from('<I', raw, optional+56)[0] != address
            or any(raw[state:state+STATE_BYTES])):
        raise ValueError('Exact bounded confirmation placement/storage required')
    _, scope_labels = scope.code(address - cold.PAGE)
    machine, labels = code(address, cold_live=scope_labels['cold_live'])
    allocation = 2*cold.PAGE
    if not 0 < len(machine) <= allocation:
        raise ValueError('Bounded native confirmation overlay required')
    out = bytearray(raw)
    routes = ((APPLY_CALL, OLD_APPLY, 'applied', 0xe8),
              (updates.CALLBACK, OLD_CALLBACK, 'callback', 0xe9),
              (updates.RECEIVE, OLD_RECEIVE, 'receive', 0xe9),
              (updates.carrier.probe.SERVER_CHAT, OLD_SERVER, 'server_chat', 0xe8))
    for site, previous, label, opcode in routes:
        at = cold.lifecycle.offset(raw, site, 5)
        if raw[at:at+5] != bytes([opcode])+struct.pack('<i', previous-site-5):
            raise ValueError(f'Exact confirmation predecessor required at {site:#x}')
        out[at:at+5] = bytes([opcode])+struct.pack('<i', labels[label]-site-5)
    out += machine.ljust(allocation, b'\0')
    header = table+(len(sections)-1)*40
    for field in (8, 16):
        struct.pack_into('<I', out, header+field, last.size+allocation)
    for field in (4, 56):
        struct.pack_into('<I', out, optional+field,
                         struct.unpack_from('<I', raw, optional+field)[0]+allocation)
    out = bytes(out)
    cold.pe.sections(out)
    return out


def snapshot(memory):
    """Diagnostic history only; ``confirmed`` performs current qualification."""
    names = ('receipt_accepted', 'guest_sent', 'host_accepted', 'rejected',
             'applied_sequence')
    return dict(zip(names, struct.unpack('<5I', memory.read(DATA, 20))))
