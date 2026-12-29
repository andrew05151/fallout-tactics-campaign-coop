"""Alpha 3.2 layer 18: the co-op Host Options dialog shows only what a co-op Host may change (Bandwidth and Violence).

Owner requirement (Nov 24): the Host could still edit competitive multiplayer settings (Game Points, game time, respawn, XP, ...) in the Options dialog.  Hotfix 3 layer 10
already forces the co-op policy when Done is pressed (``campaign_coop_setup.LOCKED``), so those edits silently reverted; the controls were still drawn and editable.  Opus report J
(``poc/alpha32/opus/J_REPORT.md``) mapped the dialog (ctor ``0x488fb0``, object members at dlg+0x15d..0x1e9, settings block S at dlg+0x105 = Server+0x31):
* every control class shares Hide/Show/SetVisible at vtable +0x20/+0x24/+0x28 (``0x6c6310``/``0x6c6320``/``0x6c6330``); hidden widgets are skipped by drawing, hit-testing and event
  broadcast and keep their values, exactly how stock hides Respawn Delay and Points Limit; captions are separate widgets created immediately BEFORE their control (caption =
  ``[control+0x20]``); the stock "enable" call ``0x6d1350`` only exists for push buttons, so greying is not available (Hotfix 3's note was wrong for these classes);
* the stock layout refresh ``0x48f110`` runs at the end of the constructor (return ``0x48e386``) and after every checkbox, turn-mode, turn-time and DEFAULT change, and it re-Shows some
  of these widgets, so the hide must run after every call;
* DEFAULT (``0x48eef0``) resets S directly (``0x654ae0``), so Done must keep re-applying the server's values.

1. **Hide after every refresh.**  The first 7 bytes of ``0x48f110`` (``push -1; push 0x7c6901``) become a jump to ``opts_refresh``: in co-op mode (``[0x948000]==1``) and only for the Host's
   server dialog (``[[dlg+0x101]] == 0x825260``) it runs the stock body, then hides every competitive or campaign-rule control (Game Points, Team Observer, Allow XP, Custom Characters,
   Max Squad Members, Number of Games, Respawning, Game Time Limit and its value, Squad Select Time, Points Limit, Line of Sight) and the tactical values that must keep their current setting
   (turn mode, time of day, the Friendly Fire and AP Regeneration sliders), and on the first refresh also their captions.  The Friendly Fire and AP Regeneration captions and value labels stay,
   so the Host sees them as read-outs (25% and 100% in the shipped configuration).  Bandwidth and Violence stay fully adjustable.  Every other case runs the relocated stock prologue.
2. **Done keeps the server's values.**  The existing jump at ``0x48ee80`` (layer 10's ``done_clamp``) is re-pointed at ``done_pre``: in the same co-op Host case the dialog's 0x58-byte S block is
   overwritten with the server's (``Server+0x31``) except Bandwidth (S+4) and Violence (S+0x40), then layer 10's clamp (still the backstop for the policy fields) and the native Done run.
   DEFAULT or any stale hidden-control state can therefore no longer change a hidden field, and the lobby's difficulty (S+8, owned by the lobby dropdown) is preserved.
The Guest never gets this dialog.  Original Multiplayer (``[0x948000] != 1``) and every non-server dialog take the stock instructions unchanged.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP = 0x948000
SERVER_VTABLE = 0x825260
REFRESH, REFRESH_BACK, FIRST_REFRESH_RETURN = 0x48f110, 0x48f117, 0x48e386
REFRESH_OLD = bytes.fromhex('6aff6801697c00')                   # push -1 ; push 0x7c6901
DONE_SITE = 0x48ee80
CAPTION_VTABLE, UNIT_VTABLE = 0x8000dc, 0x8024dc
S_FROM_DIALOG, SERVER_FROM_S, S_WORDS = 0x105, 0x31, 0x16
BANDWIDTH_DIALOG, VIOLENCE_DIALOG = 0x109, 0x145                # S+4 and S+0x40 inside the dialog
# dialog members hidden every refresh (competitive / campaign-rule controls, then the tactical values that keep their setting)
HIDE_MEMBERS = (0x181, 0x189, 0x18d, 0x1e1, 0x185, 0x1e5, 0x1c9, 0x1dd, 0x1a1, 0x1d9, 0x1b5, 0x1e9, 0x1c1, 0x1c5, 0x16d,
                0x171, 0x199, 0x1a5, 0x15d,
                0x1cd, 0x1d5, 0x1d1, 0x1a9)       # the Turn Time Limit group (caption, checkbox, "secs", spinner): stock shows it when the Host's configured turn mode is not 0 (Sol, round 1)
# members whose caption widget ([control+0x20], vtable 0x8000dc) is hidden on the first refresh; the FF (+0x17d) and AP (+0x175/+0x179) captions and labels stay
CAPTION_OF = (0x181, 0x171, 0x189, 0x18d, 0x1e1, 0x185, 0x1e5, 0x1c9, 0x1dd, 0x1b5)
SECS_LABEL_OF = 0x1b5                                           # the squad-select "secs" label is the spinner's next sibling ([control+0x24], vtable 0x8024dc)
CONTEXT = {
    0x48f117: bytes.fromhex('64a100000000'),                    # mov eax,fs:0 (the stock body after the displaced prologue)
    0x48e381: bytes.fromhex('e88a0d0000'),                      # call 0x48f110 (constructor-time refresh) ; returns to 0x48e386
}


def verify(raw):
    for address, expected in ((REFRESH, REFRESH_OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock Options refresh bytes required at {address:#x}')
    hotfix.jump_target(raw, DONE_SITE)                          # layer 10's done_clamp jump must already be in place


def source(old_done):
    hide = ''
    for n, off in enumerate(HIDE_MEMBERS):
        hide += f''' mov ecx,[esi+{off:#x}]
 test ecx,ecx
 jz h{n}
 mov eax,[ecx]
 call [eax+0x20]
h{n}:
'''
    captions = ''
    for n, off in enumerate(CAPTION_OF):
        captions += f''' mov ecx,[esi+{off:#x}]
 test ecx,ecx
 jz c{n}
 mov ecx,[ecx+0x20]
 test ecx,ecx
 jz c{n}
 cmp dword ptr [ecx],{CAPTION_VTABLE:#x}
 jne c{n}
 mov eax,[ecx]
 call [eax+0x20]
c{n}:
'''
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global opts_refresh,done_pre
# ECX = dialog, [esp] = caller.  The stock body ends in a plain ret and preserves ESI.
opts_refresh:
 cmp dword ptr [{COOP:#x}],1
 jne refresh_stock
 mov eax,[ecx+0x101]
 test eax,eax
 jz refresh_stock
 cmp dword ptr [eax],{SERVER_VTABLE:#x}
 jne refresh_stock
 push esi
 mov esi,ecx
 call refresh_stock
{hide} cmp dword ptr [esp+4],{FIRST_REFRESH_RETURN:#x}
 jne refresh_out
{captions} mov ecx,[esi+{SECS_LABEL_OF:#x}]
 test ecx,ecx
 jz secs_done
 mov ecx,[ecx+0x24]
 test ecx,ecx
 jz secs_done
 cmp dword ptr [ecx],{UNIT_VTABLE:#x}
 jne secs_done
 mov eax,[ecx]
 call [eax+0x20]
secs_done:
refresh_out:
 pop esi
 ret
refresh_stock:
 push -1
 push 0x7c6901
 jmp {REFRESH_BACK:#x}
# Done: ECX = dialog.  Overwrite the dialog's settings block with the server's, keeping only Bandwidth and Violence, then layer 10's clamp.
done_pre:
 cmp dword ptr [{COOP:#x}],1
 jne done_old
 mov eax,[ecx+0x101]
 test eax,eax
 jz done_old
 cmp dword ptr [eax],{SERVER_VTABLE:#x}
 jne done_old
 push esi
 push edi
 push dword ptr [ecx+{BANDWIDTH_DIALOG:#x}]
 push dword ptr [ecx+{VIOLENCE_DIALOG:#x}]
 push ecx
 lea esi,[eax+{SERVER_FROM_S:#x}]
 lea edi,[ecx+{S_FROM_DIALOG:#x}]
 mov ecx,{S_WORDS:#x}
 cld
 rep movsd
 pop ecx
 pop eax
 mov [ecx+{VIOLENCE_DIALOG:#x}],eax
 pop eax
 mov [ecx+{BANDWIDTH_DIALOG:#x}],eax
 pop edi
 pop esi
done_old:
 jmp {old_done:#x}
'''


def build(address, old_done):
    machine, labels = emitter.assemble(source(old_done), address, 'opts_refresh')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Options lock page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    old_done = hotfix.jump_target(raw, DONE_SITE)
    machine, labels = build(hotfix.next_page_address(raw), old_done)
    return machine, [(REFRESH, b'\xe9' + hotfix.rel32(REFRESH, labels['opts_refresh']) + b'\x90\x90'),
                     (DONE_SITE, b'\xe9' + hotfix.rel32(DONE_SITE, labels['done_pre']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constant (the launcher has no assembler); verified against the layer in the tests.  The Done site is already a span of layer 10.
HOOK_SPANS = ((REFRESH, 7),)
