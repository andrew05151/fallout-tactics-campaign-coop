"""Alpha 3.2 layer 30: after a tactical Save (or a Load) the first mission's current path is its saved World; the co-op first-mission gates accept it.

Native evidence 2026-11-24 (recorder ``campaign.current_mission``): immediately after a co-op M1 Save the campaign manager's current mission changes from
``campaigns/missions/core/mission01.mis`` to ``user/$$current$$/mission01.sav`` (stock behaviour).  Five accepted first-mission gates compare only the ``.mis`` spelling, so after a Save (or after the
Co-op Load) the M1 completion handoff, its two sibling endings, the M1 story-UI predicate and one capture gate would silently decline.  Each 13-byte compare
(``mov edi,<.mis> ; mov ecx,76 ; cld ; repe cmpsb``) becomes a call into this page, which returns ZF set for either spelling and leaves ESI/EDI/ECX exactly as the original match did.
"""
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

MIS = 'campaigns/missions/core/mission01.mis'
SAV = 'user/$$current$$/mission01.sav'
SIZE = 2 * (len(MIS) + 1)                 # 76 bytes, the compared length of every gate
# site -> the .mis string it compared
SITES = {0x930118: 0x9306b2, 0x944e67: 0x944e7f, 0x15fc220: 0x15fc3dd, 0x15fdbe7: 0x9306b2, 0x15ff22c: 0x9306b2}
HOOK_SPANS = tuple((site, 13) for site in sorted(SITES))


def original(site):
    return b'\xbf' + SITES[site].to_bytes(4, 'little') + b'\xb9' + SIZE.to_bytes(4, 'little') + b'\xfc\xf3\xa6'


def verify(raw):
    for site, string in SITES.items():
        at = offset(raw, site, 13)
        if raw[at:at + 13] != original(site):
            raise ValueError(f'Exact accepted first-mission path compare required at {site:#x}')
        at = offset(raw, string, SIZE)
        if raw[at:at + SIZE] != (MIS + '\0').encode('utf-16-le'):
            raise ValueError(f'The compared first-mission path differs at {string:#x}')


def source():
    mis = ','.join(str(v) for v in (MIS + '\0').encode('utf-16-le'))
    sav = ','.join(str(v) for v in (SAV + '\0').encode('utf-16-le'))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global compare
# ESI = the manager's current-mission characters (the caller checked {SIZE} readable bytes).  Returns ZF = 1 for either first-mission spelling with the original match's ESI/EDI (a completed compare
# leaves ECX = 0 on both).
compare:
 push esi
 cld
 mov edi,offset mis_path
 mov ecx,{SIZE}
 repe cmpsb
 je matched
 mov esi,[esp]
 mov edi,offset sav_path
 mov ecx,{2 * (len(SAV) + 1)}
 repe cmpsb
 jne refused
matched:
 mov esi,[esp]
 lea esi,[esi+{SIZE}]
 mov edi,offset mis_end
refused:
 lea esp,[esp+4]
 ret
.balign 2
mis_path: .byte {mis}
mis_end:
sav_path: .byte {sav}
'''


def build(address):
    from tools.campaign_freeport_debrief_patch import assemble
    machine, symbols = assemble(source(), address, 'compare')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded first-mission path page required')
    return machine + bytes(hotfix.PAGE - len(machine)), symbols


def plan(raw):
    verify(raw)
    machine, symbols = build(hotfix.next_page_address(raw))
    patches = [(site, b'\xe8' + hotfix.rel32(site, symbols['compare']) + b'\x90' * 8) for site in sorted(SITES)]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
