"""Alpha 3.2 layer 34: the co-op folders of the original-map filter are matched as whole path components (Sol's second build32 caveat).

Sol High, build32 verdict (``poc/alpha32/SOL_BUILD32_VERDICT.md``): "The map filter also matches substrings, so a custom path such as ``missions/custom-alpha02-continuation/arena.mis`` loses
its remembered selection and falls back to Uphill Battle."  Layer 32 (``campaign_original_map_restore``) decides with ``original`` whether ``misc.lastMap`` names an original map: a non-empty
path that does not CONTAIN ``missions/coop/`` or ``alpha02-continuation/``.  A player's own folder whose name merely ends in one of those texts (``custom-alpha02-continuation``,
``mymissions/coop``) was treated as a co-op map: never remembered, and replaced on the next original Multiplayer entry.

Layer 32 is accepted and stays byte for byte.  This layer replaces the six bytes ``mov esi,[0x8bd9a4]`` that start its ``original`` (``0x16560ad``, called by both menu entries) with a jump to
the same routine with one difference: a folder matches only where it starts a path component, that is at the beginning of the selection or directly after a separator (``/`` or ``\\``; letter
case and separator direction are ignored as before).  The two folders, the length bound, the registers used (inside the callers' ``pushad`` frames) and the result in EAX are unchanged, so:

* every map the co-op lobbies store (``missions/coop/...``, ``missions/alpha02-continuation/...``, in any letter case or separator direction, with or without leading directories) is still
  replaced, which is what prevents the ``0x4E0848`` crash;
* a selection in a folder that only ends with one of the texts is an original map again: kept, remembered and restored.

A folder literally named ``coop`` directly under a ``missions`` folder, or literally named ``alpha02-continuation``, is the co-op installation's own folder and stays filtered.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

MAP = 0x8bd9a4                                   # the engine String of misc.lastMap
SITE, OLD = 0x16560ad, bytes.fromhex('8b35a4d98b00')            # layer 32, original: mov esi,[0x8bd9a4]
LONGEST = 1024
FOLDERS = ('missions/coop/', 'alpha02-continuation/')
CONTEXT = {
    0x1656003: bytes.fromhex('e8a5000000'),      # coop_entry: call original
    0x165601b: bytes.fromhex('e88d000000'),      # multiplayer_entry: call original
    SITE + 6: bytes.fromhex('85f67431'),         # test esi,esi ; jz og_no   (the routine this layer replaces)
}
HOOK_SPANS = ((SITE, 6),)


def verify(raw):
    at = offset(raw, SITE, len(OLD))
    if raw[at:at + len(OLD)] != OLD:
        raise ValueError('Exact accepted original-map test required')
    for address, expected in CONTEXT.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact accepted original-map bytes required at {address:#x}')
    for site in (0x1656003, 0x165601b):
        if hotfix.jump_target(raw, site) != SITE:
            raise ValueError(f'The call at {site:#x} must reach the original-map test')


def source():
    names = ''.join(f'folder_{n}:\n .asciz "{name}"\n' for n, name in enumerate(FOLDERS))
    checks = ''.join(f''' mov edi,offset folder_{n}
 call component
 test eax,eax
 jnz og_no
''' for n in range(len(FOLDERS)))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global original

# EAX = 1 when the selection is a non-empty path outside the co-op folders (layer 32's routine; a folder must start a path component).
original:
 mov esi,[{MAP:#x}]
 test esi,esi
 jz og_no
 mov ebp,[esi-4]
 test ebp,ebp
 jz og_no
 cmp ebp,{LONGEST}
 ja og_no
{checks} mov eax,1
 ret
og_no:
 xor eax,eax
 ret

# ESI = UTF-16 text of EBP characters, EDI = a lower-case ASCII folder: EAX = 1 when the text contains it at the start of a path component (letter case and the direction of
# separators ignored).
component:
 xor ebx,ebx
cp_start:
 cmp ebx,ebp
 jae cp_no
 test ebx,ebx
 jz cp_match
 movzx eax,word ptr [esi+ebx*2-2]
 cmp eax,0x2f
 je cp_match
 cmp eax,0x5c
 jne cp_next
cp_match:
 xor ecx,ecx
cp_char:
 movzx edx,byte ptr [edi+ecx]
 test edx,edx
 jz cp_yes
 lea eax,[ebx+ecx]
 cmp eax,ebp
 jae cp_next
 movzx eax,word ptr [esi+eax*2]
 cmp eax,0x5c
 jne cp_letter
 mov eax,0x2f
cp_letter:
 cmp eax,0x41
 jb cp_compare
 cmp eax,0x5a
 ja cp_compare
 add eax,0x20
cp_compare:
 cmp eax,edx
 jne cp_next
 inc ecx
 jmp cp_char
cp_next:
 inc ebx
 jmp cp_start
cp_yes:
 mov eax,1
 ret
cp_no:
 xor eax,eax
 ret

{names}'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'original')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded original-map component page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SITE, b'\xe9' + hotfix.rel32(SITE, labels['original']) + b'\x90')]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
