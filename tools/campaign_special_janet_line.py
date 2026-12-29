"""Release V1: Janet's forced line in Z03 Deathclaw Liberation is shown in co-op, as a floating line.

``Janet Frees DC's`` is a conversation (kind-1) node forced by the script, so ``campaign_special_force_speech`` left it out:
in single player a conversation blocks the game.  Owner decision: show it as a floating line, the presentation a clicked
conversation node already has in an authored encounter; no blocking conversation is introduced, and nothing waits for it.

Two parts in one page:

* In front of the current head of the Force Speech chain (``0x684e6e``, the authored-special page): in co-op, encounter
  context, Z03, the pair (``Janet Badall``, ``Janet Frees DC's``) enters the stock body; everything else continues at that
  page with registers and flags as found.
* At the body's own kind test (``0x684f1b``): a kind-1 node takes the floating (kind-0) sequence in co-op's Z03 encounter.
  Every other map, node kind and mode keeps the stock test.

Both games run the same trigger with the same state, so both show the line and raise its speech event.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_special_force_speech as special
from tools import campaign_story_m1620_chain as chain
from tools.campaign_session_lifecycle import offset

SITE = special.SITE
EVENTS = {3: (('Janet Badall', "Janet Frees DC's"),)}
Z03 = special.Z | 3
KIND_SITE = 0x684f1b
KIND_OLD = bytes.fromhex('803e01753b')            # cmp byte ptr [esi],1 ; jne 0x684f5b (ESI = the node)
KIND_ONE, KIND_ZERO_TEST, KIND_ZERO = 0x684f20, 0x684f5b, 0x684f5f
KIND_CONTEXT = {
    0x684f20: bytes.fromhex('578d4c241ce8'),       # kind-1 sequence: push edi ; lea ecx,[esp+0x1c] ; call
    0x684f5b: bytes.fromhex('381e752b'),           # cmp [esi],bl ; jne 0x684f8a
    0x684f5f: bytes.fromhex('578d4c241ce8'),       # kind-0 sequence: push edi ; lea ecx,[esp+0x1c] ; call
}
HOOK_SPANS = ((KIND_SITE, len(KIND_OLD)),)        # the chain site 0x684e6e is already a registered span


def verify(raw):
    """The Force Speech site must enter the unchanged authored-special page; returns that page."""
    head = hotfix.jump_target(raw, SITE)
    build_head = lambda values: special.build(head, values['following'])[0]
    following = chain.recover(raw, head, build_head, ('following',))['following']
    chain.exact(raw, head, special.build(head, following)[0], 'Exact authored-special Force Speech page required')
    for address, expected in ((KIND_SITE, KIND_OLD), *KIND_CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock Force Speech node dispatch bytes required at {address:#x}')
    return head


def source(following):
    return special.source(following, EVENTS) + f'''
.global kind
kind:
 cmp byte ptr [esi],1
 jne not_one
 cmp dword ptr [{special.COOP:#x}],1
 jne one
 cmp dword ptr [{special.CONTEXT:#x}],{special.ENCOUNTER}
 jne one
 cmp dword ptr [{special.AUTHORED:#x}],{Z03:#x}
 jne one
 jmp {KIND_ZERO:#x}
one:
 jmp {KIND_ONE:#x}
not_one:
 jmp {KIND_ZERO_TEST:#x}
'''


def build(address, following):
    machine, labels = emitter.assemble(source(following), address, 'force')
    return chain.padded(machine), labels


def plan(raw):
    following = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw), following)
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['force']) + b'\x90'),
                     (KIND_SITE, b'\xe9' + hotfix.rel32(KIND_SITE, labels['kind']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
