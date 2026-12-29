"""V1.2: the "this is the story mission" comparisons accept Mission 1.

The twelve compare selectors and the staged-path producer (``campaign_story_identity``) enter this page first.  For story
word 1 a selector returns Mission 1's literal in EDI and the producer leaves Mission 1's staged cache path on the stack,
instruction for instruction as the accepted producer does; for any other word every one of them continues into the M16-M20
page with registers and flags as found.

The paths are those of the completed Mission 1 cache and the original map.  The story word tells the two apart: it is 1 only
while the lobby is Mission 1's own story lobby.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_identity as accepted
from tools import campaign_story_m1620_chain as chain
from tools import campaign_story_m1620_identity as earlier
from tools import campaign_story_set_identity as names

HOOK_SPANS = ()                  # the sites are the M10-M15 layer's: nothing new to verify
NUMBER, STORY = '01', 1
LABELS = ('sel_sav', 'sel_mis', 'stage_path')


def source(prior):
    def selector(template):
        return f'''.global sel_{template}
sel_{template}:
 pushfd
 cmp dword ptr [{accepted.lobby.STORY:#x}],{STORY}
 jne {template}_other
 mov edi,offset {template}_name
 popfd
 ret
{template}_other:
 popfd
 jmp {prior['sel_' + template]:#x}
'''

    def data(label, template, encode):
        return f'{label}: .byte ' + ','.join(map(str, encode(template.format(NUMBER)))) + '\n'

    return f'''.intel_syntax noprefix
.section .text,"ax"
{selector('sav')}{selector('mis')}
# Replaces `push offset staged Mission 3 cache`; the stack holds [return address] on entry.
.global stage_path
stage_path:
 pushfd
 cmp dword ptr [{accepted.lobby.STORY:#x}],{STORY}
 je stage
 popfd
 jmp {prior['stage_path']:#x}
stage:
 popfd
 xchg eax,dword ptr [esp]
 push eax
 push ecx
 pushfd
 mov ecx,offset staged_name
 popfd
 mov eax,dword ptr [esp+8]
 mov dword ptr [esp+8],ecx
 pop ecx
 ret
.balign 2
{data('sav_name', accepted.SAV, accepted.wide)}{data('mis_name', accepted.MIS, accepted.wide)}{data('staged_name', accepted.STAGED, lambda text: text.encode() + bytes(1))}'''


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'sel_sav')
    return chain.padded(machine), labels


def verify(raw):
    """The M16-M20 identity page, whole, entered by every site."""
    page = hotfix.jump_target(raw, accepted.COMPARES[1][0])      # a ``sav`` site: the page begins with ``sel_sav``
    older = chain.recover(raw, page, lambda prior: earlier.build(page, prior)[0], LABELS)
    machine, labels = earlier.build(page, older)
    chain.exact(raw, page, machine, 'Exact M16-M20 identity page required')
    if any(hotfix.jump_target(raw, site) != labels[name]
           for (site, _), name in zip(accepted.HOOK_SPANS, names._names())):
        raise ValueError('Exact M16-M20 identity entry points required')
    return labels


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)
    return machine, [(site, b'\xe8' + hotfix.rel32(site, labels[name]))
                     for (site, _), name in zip(accepted.HOOK_SPANS, names._names())]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
