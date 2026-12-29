"""Alpha 3.2 layer 27: the first-mission (M1) tactical Save, live in the shipped co-op image.

The writer is the retained WinPE7 trial (``campaign_m1_tactical_save._source``: qualify the owned New-session lease, run the stock five-argument native writer once through the live RNG-preserving wrapper
``0x1612000``) re-targeted to the shipped image (Opus P/Q, ``poc/alpha32/opus``).  Differences from the trial:

* three route heads in front of the accepted tactical routes (``0x4782a0`` eligibility, ``0x482180`` callback, ``0x4be496`` writer).  Only router state 0 (M1), co-op, New-session lease state 3 with role 1
  is ours; everything else, and every gate result "untouched", continues at the previous route byte for byte (``0x16108b9`` / ``0x16108e1`` / ``0x1610909``);
* the saving Host is either the New episode (``F+128 == 1``, ``H == 0``, ``H+44 == 0``) or the Host of a loaded first mission: a context-5 Load episode (``F+136 == 1``, ``F+128 == F+132 == 0``, Load record state 3 with a context-5 response and
  lobby), ``H+44`` still the value the session lease bound (``0x91fdf0``), the substitution complete (``S == 3``) and the saving World the substituted one; the lease's World and manager, the members, the roster and every refusal below apply to both;
* refused while the synchronized briefing is armed or presenting (``0x1551400`` 1/3) and while the loading curtain is up (``0x1540040``);
* a successful write continues live (no cold-restore hold), as the shipped Freeport / Rock Falls Save does; the failure hold (changed World counter or depth) stays.

The tick hold, the AI deadline route and the RNG wrapper of the shipped tactical Save are reused unchanged (they compare the current router state with the recorded one).
"""
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

ELIGIBILITY, CALLBACK, WRITE_CALL = 0x4782a0, 0x482180, 0x4be496
PRIOR = {ELIGIBILITY: 0x16108b9, CALLBACK: 0x16108e1, WRITE_CALL: 0x1610909}
NATIVE_WRITER, PROTECTED_NAME = 0x1612000, 0x1610883
SITE_BYTES = {ELIGIBILITY: 6, CALLBACK: 6, WRITE_CALL: 5}
CONTEXT = {
    NATIVE_WRITER: bytes.fromhex('56579c8b3564c58b00'),          # the RNG-preserving native writer wrapper
    PROTECTED_NAME: bytes.fromhex('9c6089e181ec20020000'),       # the shipped protected-name wrapper
    0x1612045: bytes.fromhex('e8b6f508ff'),                      # which calls the stock writer 0x6a1600
}
BRIEFING, CURTAIN = 0x1551400, 0x1540040
# the loaded first mission (layers 28/29): the Host response and lobby context words, the lease's Load-counter snapshot and the substitution block (+0 state, +0x10 World)
RESPONSE_CONTEXT, LOBBY_CONTEXT, LOAD_SNAPSHOT, SUBSTITUTION = 0xd1b118, 0xd0a03c, 0x91fdf0, 0x91fd80
SAVED_PATH = 'user/$$current$$/mission01.sav'
HOOK_SPANS = ((ELIGIBILITY, 6), (CALLBACK, 6), (WRITE_CALL, 5))


def verify(raw):
    for site, target in PRIOR.items():
        if hotfix.jump_target(raw, site) != target:
            raise ValueError(f'The accepted tactical Save route is required at {site:#x}')
        at = offset(raw, site, SITE_BYTES[site])
        if raw[at] != (0xe8 if site == WRITE_CALL else 0xe9) or (site != WRITE_CALL and raw[at + 5] != 0x90):
            raise ValueError(f'Exact live Save hook required at {site:#x}')
    for address, expected in CONTEXT.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact live tactical Save bytes required at {address:#x}')


def source():
    from tools import campaign_m1_tactical_save as trial
    from tools.campaign_freeport_debrief_patch import replace_once
    text = trial._source(NATIVE_WRITER)
    text = replace_once(text, '.global eligibility,callback,writer,gate,native_writer\n',
                        '.global eligibility_route,callback_route,writer_route,gate,native_writer\n')
    text = replace_once(text, ''' cmp dword ptr [F+64],1
 jne gate_return
 cmp dword ptr [H],0
 jne gate_return
 cmp dword ptr [H+44],0
 jne gate_return
''', f''' cmp dword ptr [F+128],1
 jne loaded_host
 cmp dword ptr [H],0
 jne gate_return
 cmp dword ptr [H+44],0
 jne gate_return
 jmp episode_qualified
loaded_host:
 cmp dword ptr [F+128],0
 jne gate_return
 cmp dword ptr [F+132],0
 jne gate_return
 cmp dword ptr [F+136],1
 jne gate_return
 cmp dword ptr [H],3
 jne gate_return
 cmp dword ptr [{RESPONSE_CONTEXT:#x}],5
 jne gate_return
 cmp dword ptr [{LOBBY_CONTEXT:#x}],5
 jne gate_return
 mov eax,[H+44]
 cmp eax,[{LOAD_SNAPSHOT:#x}]
 mov eax,2
 jne gate_return
 cmp dword ptr [{SUBSTITUTION:#x}],3
 jne gate_return
 cmp esi,[{SUBSTITUTION + 0x10:#x}]
 jne gate_return
episode_qualified:
''')
    # After a Save the current mission is the saved World (layer 30's evidence): a second Save in the same New episode accepts either spelling.
    text = replace_once(text, ' mov edi,offset m1_path\n mov ecx,76\n repe cmpsb\n jne refused\n', f''' mov edi,offset m1_path
 mov ecx,76
 repe cmpsb
 je path_current
 mov esi,[ebp+0x10]
 mov edi,offset m1_saved_path
 mov ecx,{2 * (len(SAVED_PATH) + 1)}
 repe cmpsb
 jne refused
path_current:
''')
    text += '\nm1_saved_path: .byte ' + ','.join(str(v) for v in (SAVED_PATH + '\0').encode('utf-16-le')) + '\n'
    text = replace_once(text, 'previous_lease:\n', f''' cmp dword ptr [{BRIEFING:#x}],1
 je refused
 cmp dword ptr [{BRIEFING:#x}],3
 je refused
 cmp dword ptr [{CURTAIN:#x}],0
 jne refused
previous_lease:
''')
    text = replace_once(text, ' jz writer_failed\n mov dword ptr [D+76],1\n jmp writer_recorded', ' jz writer_failed\n jmp writer_recorded')
    # The three entries: ours only for a New M1 under the owned lease; "untouched" (0) continues at the previous route with every register intact.
    begin, end = text.index('eligibility:\n'), text.index('host_eligibility:\n')
    text = text[:begin] + '''eligibility:
 push eax
 call qualify
 cmp eax,1
 je el_host
 cmp eax,2
 je el_no
 pop eax
 jmp PRIOR_ELIGIBILITY
el_host:
 add esp,4
 jmp host_eligibility
el_no:
 add esp,4
 jmp eligibility_no
''' + text[end:]
    text = replace_once(text, '''callback:
 call qualify
 cmp eax,1
 jne callback_no
''', '''callback:
 push eax
 call qualify
 cmp eax,1
 je cb_host
 cmp eax,2
 je cb_no
 pop eax
 jmp PRIOR_CALLBACK
cb_no:
 add esp,4
 jmp callback_no
cb_host:
 add esp,4
''')
    text = replace_once(text, '''writer:
 call qualify
 cmp eax,1
 jne writer_no
''', '''writer:
 push eax
 call qualify
 cmp eax,1
 je wr_host
 cmp eax,2
 je wr_no
 pop eax
 jmp PRIOR_WRITER
wr_no:
 add esp,4
 jmp writer_no
wr_host:
 add esp,4
''')
    routes = ''
    for name, entry, prior in (('eligibility_route', 'eligibility', 'PRIOR_ELIGIBILITY'), ('callback_route', 'callback', 'PRIOR_CALLBACK'),
                               ('writer_route', 'writer', 'PRIOR_WRITER')):
        routes += f'''
{name}:
 pushfd
 cmp dword ptr [0xd02000],0
 jne {name}_prior
 cmp dword ptr [0x948000],1
 jne {name}_prior
 cmp dword ptr [Z],3
 jne {name}_prior
 cmp dword ptr [Z+4],1
 jne {name}_prior
 popfd
 jmp {entry}
{name}_prior:
 popfd
 jmp {prior}
'''
    equates = (f'.equ PRIOR_ELIGIBILITY,{PRIOR[ELIGIBILITY]:#x}\n.equ PRIOR_CALLBACK,{PRIOR[CALLBACK]:#x}\n'
               f'.equ PRIOR_WRITER,{PRIOR[WRITE_CALL]:#x}\n')
    return equates + text + routes + f'\nprotected_name:\n jmp {PROTECTED_NAME:#x}\n'


def build(address):
    from tools.campaign_freeport_debrief_patch import assemble
    machine, symbols = assemble(source(), address, 'eligibility_route')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded M1 Save page required')
    return machine + bytes(hotfix.PAGE - len(machine)), symbols


def plan(raw):
    verify(raw)
    machine, symbols = build(hotfix.next_page_address(raw))
    patches = [(ELIGIBILITY, b'\xe9' + hotfix.rel32(ELIGIBILITY, symbols['eligibility_route']) + b'\x90'),
               (CALLBACK, b'\xe9' + hotfix.rel32(CALLBACK, symbols['callback_route']) + b'\x90'),
               (WRITE_CALL, b'\xe8' + hotfix.rel32(WRITE_CALL, symbols['writer_route']))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
