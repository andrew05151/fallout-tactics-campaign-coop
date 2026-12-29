"""Alpha 5: one DirectPlay provider per automatic co-op transition.

Every automatic transition reopens the original TCP/IP multiplayer dialog.  Its network manager first creates a default
provider for the dialog's LAN browser (``0x636d50`` -> ``call 0x635cb0`` at ``0x636d96``), and the co-op continuation
then replaces it at once: the Host's confirmed settings destroy it and create the server (``0x4a9ad4`` / ``0x4a9b38``),
the Guest's reconnect discovery installs a provider for the retained Host address (``campaign_entry_reconnect``
``discovery_current`` -> ``0x635cb0``).  The default provider is never used, but creating it costs one NAT-helper router
search (``UPnPAnnounceResponseWaitTime``, 2.5 s) and releasing it costs the service provider's 2.5 s shutdown wait, on
both players, every transition (``poc/alpha5/ALPHA5_FOUNDATION_INVESTIGATION.md`` 2.2, 3; Fable prototype ``single2``).

Inside an automatic transition only, and only while the network manager holds no provider, the default provider is not
created.  Scope, read from the accepted layers' own records:

* Guest: reconnect role 2, state 7 (join requested), no discovery provider installed yet (``J+280`` = 0) and a retained
  Host endpoint (``J+124``): the reconnect discovery creates the provider itself on its next poll.
* Host: reconnect role 1, state 2, entry continuation in its menu step (``campaign_entry_load`` state 3), or the seamless
  Load continuation of ``campaign_seamless_load`` (its state 7, reconnect state 1 or 2): the confirmed Host settings
  create the server provider.

A manual visit to the multiplayer screen, the first Host or Join of a session, Co-op Load from the main menu and every
other state take the original path, which also clears the flag below.  ``0x7286e0`` (destroy the current provider) and
the dialog's per-frame calls (``0x728840``, ``0x728870``) already accept "no provider".

Second site.  While its flag ``+0x13d`` is set, the dialog's refresh routine (``0x4aa340``) asks the provider for the
session list (``0x728710``), which throws when there is none; its catch block then creates the default provider itself
(``0x4aa3e6``).  So the refresh routine is told "not refreshing" (its own early exit for a clear flag) only while all of
these hold: a provider was skipped (``SKIPPED``), the dialog's manager still has no provider, and the transition that
skipped it is still in the state that will create one (Guest state 7; Host state 2 or 6 with the entry continuation in
step 3 or 4, or state 1, 2 or 6 in the seamless Load continuation).  Otherwise the routine runs unchanged.

Flag lifetime (the prototype left it set after a successful Host transition).  ``SKIPPED`` is cleared when a provider is
seen by the refresh routine, when the default provider is created by the original path, and, by a check at the head of
the main pump every frame, as soon as the reconnect record is no longer in one of those states: re-latched, failed (13),
reset (0), or anything else.  A transition that fails before any provider exists therefore leaves the dialog exactly as
Hotfix 4 would (its next refresh creates the default provider).

State: four words in the reserved Alpha 5 block (``campaign_alpha5_state.PROVIDER``): the flag and three counters
(skips, refreshes held, flags cleared) that the launcher or a test can read; nothing reads the counters in the game.
"""
from tools import campaign_alpha5_state as state
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

J, N = 0x1581dc0, 0x1581c00                       # campaign_entry_reconnect.DATA, campaign_entry_load.DATA
LOAD = state.SEAMLESS                             # campaign_seamless_load state word: 7 = Load continuation running
S = state.PROVIDER                                # +0 SKIPPED, +4 skips, +8 refreshes held, +12 flags cleared
SKIPPED, SKIPS, HELD, CLEARED = S, S + 4, S + 8, S + 12
STATE_SIZE = 16
SITE, CREATE = 0x636d96, 0x635cb0                 # network manager init: call the provider creation (thiscall, ret 4)
OLD = bytes.fromhex('e815efffff')
REFRESH = 0x4aa360                                # mov al,[ebx+0x13d] in the dialog's refresh routine 0x4aa340
OLD_REFRESH = bytes.fromhex('8a833d010000')
PUMP, PREV_PUMP = 0x705370, 0x16d0000             # main pump head (jmp chain to campaign_seamless_load.pump; registers and flags preserved)
HOST, GUEST = 1, 2


def verify(raw):
    for site, old in ((SITE, OLD), (REFRESH, OLD_REFRESH)):
        at = offset(raw, site, len(old))
        if raw[at:at + len(old)] != old:
            raise ValueError(f'Exact single provider site required at {site:#x}')
    if raw[offset(raw, PUMP, 1)] != 0xe9 or hotfix.jump_target(raw, PUMP) != PREV_PUMP:
        raise ValueError('Exact main pump chain head required')
    state.verify_free(raw, S, STATE_SIZE)


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global default_provider,refresh_gate,pump
.equ J,{J:#x}
.equ N,{N:#x}
.equ LOAD,{LOAD:#x}

# eax = 1 while the reconnect record is still in a state whose continuation creates the provider itself.
# Uses eax only (flags clobbered).
in_transition:
 cmp dword ptr [J+4],{GUEST}
 jne it_host
 cmp dword ptr [J],7
 je it_yes
 jmp it_no
it_host:
 cmp dword ptr [J+4],{HOST}
 jne it_no
 cmp dword ptr [LOAD],7
 jne it_departure
 cmp dword ptr [J],1
 je it_yes
 cmp dword ptr [J],2
 je it_yes
 cmp dword ptr [J],6
 je it_yes
 jmp it_no
it_departure:
 cmp dword ptr [J],2
 je it_entry
 cmp dword ptr [J],6
 jne it_no
it_entry:
 cmp dword ptr [N],3
 je it_yes
 cmp dword ptr [N],4
 je it_yes
it_no:
 xor eax,eax
 ret
it_yes:
 mov eax,1
 ret

# In place of "call 0x635cb0" at 0x636d96.  thiscall: ecx = network manager, one stack argument (pointer to the
# caller's address String, released by the caller).  Flags are dead at the call; eax is the callee's to clobber.
default_provider:
 cmp dword ptr [ecx+4],0
 jne original
 cmp dword ptr [J+4],{GUEST}
 jne host
 cmp dword ptr [J],7
 jne original
 cmp dword ptr [J+280],0
 jne original
 cmp dword ptr [J+124],0
 je original
 jmp skip
host:
 cmp dword ptr [J+4],{HOST}
 jne original
 cmp dword ptr [LOAD],7
 jne host_departure
 cmp dword ptr [J],1
 je skip
 cmp dword ptr [J],2
 je skip
 jmp original
host_departure:
 cmp dword ptr [J],2
 jne original
 cmp dword ptr [N],3
 jne original
skip:
 lock inc dword ptr [{SKIPS:#x}]
 mov dword ptr [{SKIPPED:#x}],1
 ret 4
original:
 mov dword ptr [{SKIPPED:#x}],0
 jmp {CREATE:#x}

# In place of "mov al,[ebx+0x13d]" (ebx = the dialog, [ebx+0x100] its network manager); the original
# "test al,al" follows and sets the flags.  Only al may change.
refresh_gate:
 mov al,[ebx+0x13d]
 cmp dword ptr [{SKIPPED:#x}],0
 je gate_ret
 push ecx
 push eax
 mov ecx,[ebx+0x100]
 test ecx,ecx
 jz gate_scope
 cmp dword ptr [ecx+4],0
 jne gate_clear
gate_scope:
 call in_transition
 test eax,eax
 jz gate_clear
 pop eax
 pop ecx
 xor al,al
 lock inc dword ptr [{HELD:#x}]
 ret
gate_clear:
 mov dword ptr [{SKIPPED:#x}],0
 lock inc dword ptr [{CLEARED:#x}]
 pop eax
 pop ecx
gate_ret:
 ret

# Main pump head: clear a flag whose transition has ended (any outcome).  Every register and flag preserved.
pump:
 pushfd
 cmp dword ptr [{SKIPPED:#x}],0
 je pump_done
 push eax
 call in_transition
 test eax,eax
 jnz pump_kept
 mov dword ptr [{SKIPPED:#x}],0
 lock inc dword ptr [{CLEARED:#x}]
pump_kept:
 pop eax
pump_done:
 popfd
 jmp {PREV_PUMP:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'default_provider')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded single provider page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    address = hotfix.next_page_address(raw)
    machine, labels = build(address)
    return machine, [(SITE, b'\xe8' + hotfix.rel32(SITE, labels['default_provider'])),
                     (REFRESH, b'\xe8' + hotfix.rel32(REFRESH, labels['refresh_gate']) + b'\x90'),
                     (PUMP, b'\xe9' + hotfix.rel32(PUMP, labels['pump']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SITE, len(OLD)), (REFRESH, len(OLD_REFRESH)), (PUMP, 5))
