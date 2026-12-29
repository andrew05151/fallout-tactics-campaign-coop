"""Alpha 4 layer: the Host can save on the co-op world map.

Human Beta 5 playtest: after leaving Bunker Beta every Save on the world map answered "Failed to save file" (the Bunker
and tactical Save guards refuse every Host write outside an admitted Bunker or mission World; the log shows four writer
refusals and no eligibility call).  The original game saves on the map through the same chooser and writer.

At the chooser's writer call (``0x4be496``) this layer admits the original writer when all of this holds, and otherwise
continues into the previous guard chain unchanged:

* cooperative campaign (``0x948000 == 1``), this process Hosts (flow intent 1);
* the writer's object is the campaign manager and it is on the world map: mode ``[manager+0x14] == 0`` with an empty
  current map path (the test of the automatic map save);
* the party's ownership has a departure record the launcher can bind the file to: the unified context is 1 or 4 (the
  map after a Bunker departure or an encounter return), or it is 0 and a cold-loaded world map is open
  (``campaign_cold_map_entry`` state 2).  A mission-return map (context 2 or 3, or the map after Mission 1) has no
  departure record yet and stays refused.  The record itself is the one named by the departure acknowledgment the
  launcher wrote for this process and Load (the game receives its digest only at the next travel click);
* the chosen file name does not begin with ``fotcoop`` (the automatic checkpoints are never overwritten by hand).

The layer records what the launcher needs to publish the ownership receipt in ``R = 0x1551f00``: +0 qualified calls,
+4 completed writes, +8 last writer result, +12 lineage (1 departed map, 2 cold-loaded map), +48 the chosen name (UTF-16, up to 99 characters).  No campaign byte is changed; the native writer is the only writer.
The Guest never saves.
"""
import struct

from tools import campaign_cold_map_entry as cold
from tools import campaign_coop_flow as flow
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SITE = 0x4be496                                    # the chooser's call of the campaign writer (thiscall, 5 arguments)
WRITER, MANAGER, CONTEXT, COOP = 0x6a1600, 0x8bdd2c, 0xd02000, 0x948000
FLOW = 0xd0e000                                    # campaign_coop_flow.DATA: +4 intent (1 Host, 3 Join)
COLD = 0x1561100                                   # campaign_cold_map_entry.DATA: +0 state (2: cold map open)
R, R_SIZE = 0x1551f00, 0x100
NAME_CHARS = 99
FIELDS = ('calls', 'completed', 'result', 'lineage')
HOOK_SPANS = ((SITE, 5),)
PREFIX = 'fotcoop'


def verify(raw):
    if (flow.DATA, cold.DATA) != (FLOW, COLD):
        raise ValueError('Exact flow and cold-map state pages required')
    at = offset(raw, R, R_SIZE)
    if raw[at:at + R_SIZE] != bytes(R_SIZE):
        raise ValueError('Unused map Save receipt required')
    at = offset(raw, SITE, 5)
    if raw[at] != 0xe8:
        raise ValueError(f'Exact chooser writer call required at {SITE:#x}')
    return hotfix.jump_target(raw, SITE)


def source(previous):
    compare = ''.join(f' movzx eax,word ptr [esi+{2 * i}]\n or eax,0x20\n cmp eax,{ord(c)}\n jne name_ok\n'
                      for i, c in enumerate(PREFIX))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global route
# Entered by the chooser's call: ECX = writer object, [esp+4] = its first argument (the chosen name String).
route:
 pushfd
 pushad
 cld
 cmp dword ptr [{COOP:#x}],1
 jne prior
 cmp dword ptr [{FLOW + 4:#x}],1
 jne prior
 mov ebp,[{MANAGER:#x}]
 test ebp,ebp
 jz prior
 cmp [esp+24],ebp
 jne prior
 cmp dword ptr [ebp+0x14],0
 jne prior
 mov eax,[ebp+0x10]
 test eax,eax
 jz prior
 cmp dword ptr [eax-4],0
 jne prior
 cmp word ptr [eax],0
 jne prior
 mov eax,[{CONTEXT:#x}]
 mov ebx,1
 cmp eax,1
 je named
 cmp eax,4
 je named
 test eax,eax
 jnz prior
 cmp dword ptr [{COLD:#x}],2
 jne prior
 mov ebx,2
named:
 # The chosen name: [[first argument]] = characters, [characters-4] = count.
 mov esi,[esp+40]
 test esi,esi
 jz prior
 mov esi,[esi]
 test esi,esi
 jz prior
 mov ecx,[esi-4]
 test ecx,ecx
 jz prior
 cmp ecx,{NAME_CHARS}
 ja prior
 # The base name (after the last slash or backslash) must not be a protected automatic checkpoint.
 mov edi,esi
 mov edx,ecx
 mov eax,esi
base_scan:
 cmp word ptr [eax],0x2f
 je base_here
 cmp word ptr [eax],0x5c
 jne base_next
base_here:
 lea edi,[eax+2]
base_next:
 add eax,2
 dec edx
 jnz base_scan
 push esi
 mov esi,edi
{compare} pop esi
 jmp prior
name_ok:
 pop esi
 mov [{R + 12:#x}],ebx
 mov edi,{R + 48:#x}
 push ecx
 mov ecx,{NAME_CHARS + 1}
 xor eax,eax
 rep stosw
 pop ecx
 mov edi,{R + 48:#x}
 rep movsw
 inc dword ptr [{R:#x}]
 popad
 popfd
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 push dword ptr [esp+20]
 call {WRITER:#x}
 pushfd
 push eax
 movzx eax,al
 mov [{R + 8:#x}],eax
 inc dword ptr [{R + 4:#x}]
 pop eax
 popfd
 ret 20
prior:
 popad
 popfd
 jmp {previous:#x}
'''


def build(address, previous):
    machine, labels = emitter.assemble(source(previous), address, 'route')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), previous)
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['route']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


def snapshot(memory):
    raw = memory.read(R, R_SIZE)
    result = dict(zip(FIELDS, struct.unpack_from('<4I', raw, 0)))
    name = raw[48:48 + 2 * NAME_CHARS].decode('utf-16-le', 'replace')
    result['name'] = name.split('\0', 1)[0]
    return result
