"""M16-M20 preparation layer: the "this is the story mission" comparisons accept missions 21-26.

The accepted identity page (``campaign_story_identity``) for twenty admitted numbers would need about 4500 bytes; this page is
chained in front of the M10-M15 page and knows only the six new stories.  The twelve compare selectors and the staged-path
producer enter it; for any other story word every one of them continues into the M10-M15 page with registers and flags as
found.  For a new story a selector returns that story's literal in EDI (flags and every other register preserved) and the
producer leaves that story's staged cache path on the stack, instruction for instruction as the accepted producer does.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_story_identity as accepted
from tools import campaign_story_m1015_identity as earlier
from tools import campaign_story_m1620 as wider
from tools import campaign_story_m1620_chain as chain
from tools import campaign_story_set as story_set
from tools import campaign_story_set_identity as names

HOOK_SPANS = ()                  # the sites are the M10-M15 layer's: nothing new to verify


def numbers():
    return tuple(stem[-2:] for stem in wider.NEW)


def source(prior):
    new = numbers()

    def selector(template):
        chosen = ''.join(f''' cmp dword ptr [{accepted.lobby.STORY:#x}],{int(n)}
 jne {template}_skip_{n}
 mov edi,offset {template}_{n}
 popfd
 ret
{template}_skip_{n}:
''' for n in new)
        return f'''.global sel_{template}
sel_{template}:
 pushfd
{chosen} popfd
 jmp {prior['sel_' + template]:#x}
'''

    def data(prefix, template, encode):
        return ''.join(f'{prefix}_{n}: .byte ' + ','.join(map(str, encode(template.format(n)))) + '\n' for n in new)

    staged = ''.join(f''' cmp dword ptr [{accepted.lobby.STORY:#x}],{int(n)}
 je stage_{n}
''' for n in new)
    stage = ''.join(f'''stage_{n}:
 popfd
 xchg eax,dword ptr [esp]
 push eax
 push ecx
 pushfd
 mov ecx,offset staged_{n}
 popfd
 mov eax,dword ptr [esp+8]
 mov dword ptr [esp+8],ecx
 pop ecx
 ret
''' for n in new)
    return f'''.intel_syntax noprefix
.section .text,"ax"
{selector('sav')}{selector('mis')}
# Replaces `push offset staged Mission 3 cache`; the stack holds [return address] on entry.  An unknown story word continues into
# the M10-M15 producer with the stack, registers and flags as found.
.global stage_path
stage_path:
 pushfd
{staged} popfd
 jmp {prior['stage_path']:#x}
{stage}.balign 2
{data('sav', accepted.SAV, accepted.wide)}{data('mis', accepted.MIS, accepted.wide)}{data('staged', accepted.STAGED, lambda text: text.encode() + bytes(1))}'''


def build(address, prior):
    machine, labels = emitter.assemble(source(prior), address, 'sel_sav')
    return chain.padded(machine), labels


def verify(raw):
    page, targets = story_set.entered_page(raw, accepted.HOOK_SPANS, 0xe8)
    machine, labels = accepted.build(page, earlier.admitted())
    chain.exact(raw, page, machine, 'Exact M10-M15 identity page required')
    if targets != tuple(labels[name] for name in names._names()):
        raise ValueError('Exact M10-M15 identity entry points required')
    return labels


def plan(raw):
    prior = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), prior)
    patches = [(site, b'\xe8' + hotfix.rel32(site, labels[name]))
               for (site, _), name in zip(accepted.HOOK_SPANS, names._names())]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
