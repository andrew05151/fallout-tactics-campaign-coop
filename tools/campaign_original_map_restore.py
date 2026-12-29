"""Alpha 3.2 layer 32: original Multiplayer starts from an original map again after co-op (Sol's review of build31).

The game keeps ONE map selection, ``misc.lastMap`` (the engine String at ``0x8bd9a4``, saved to ``bos.cfg``).  Every co-op lobby stores its base map there; the original Multiplayer lobby accepts
any path that exists and its Mission chooser opens in that file's folder, so after co-op it proposed a co-op base map that crashes both games when started (``0x4E0848``).

Two entry jumps of the main menu are re-pointed; nothing else changes and no co-op code reads anything new:

* **Co-op Campaign button** (``0x947110``, before the co-op submenu): if the setting names an original map, keep a reference to that String (``R`` = ``0x1551a00``, process memory).
* **Original Multiplayer button** (``0x947150``, the last jump of its callback): an original map is kept and remembered.  An empty selection or a path in a co-op folder
  (``missions/coop/``, ``alpha02-continuation/``) is replaced by the remembered String, else (a new process whose saved configuration already holds a co-op map) by the stock default the
  lobby itself uses, ``missions/assault/uphill battle.mis`` (``0x89aa0c``).  The assignment and construction are the engine's own String routines.

The co-op lobby choice, the PvP server settings (layer 10) and every other map, including a player's own mission folders, are untouched.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

MAP = 0x8bd9a4                                   # the engine String of misc.lastMap
REMEMBERED = 0x1551a00                           # zero-filled writable .bsavdat word: a held reference to the last original map String, 0 = none yet
DEFAULT_NAME = 0x89aa0c                          # the stock fallback path of the Multiplayer lobby
EMPTY, EMPTY_REFS, STRING_MAX = 0x8af7e4, 0x8af7d8, 0x82ea44
STRING_NEW, STRING_ASSIGN, FREE = 0x6c8bf0, 0x6c8e80, 0x6c4e50
COOP_SITE, COOP_NEXT = 0x947110, 0xd0d000
MULTIPLAYER_SITE, MULTIPLAYER_NEXT = 0x947150, 0x6c1ba0
LONGEST = 1024                                   # characters; a longer selection is not a map path
FOLDERS = ('missions/coop/', 'alpha02-continuation/')
SITES = ((COOP_SITE, COOP_NEXT), (MULTIPLAYER_SITE, MULTIPLAYER_NEXT))
CONTEXT = {
    DEFAULT_NAME: b'missions/assault/uphill battle.mis\0',
    STRING_ASSIGN: bytes.fromhex('568bf18b4c2408'),          # String::operator=(const String&): push esi ; mov esi,ecx ; mov ecx,[esp+8]
    STRING_NEW: bytes.fromhex('8b54240456'),                 # String(const char*, max): mov edx,[esp+4] ; push esi
    0x483514: bytes.fromhex('8b0da4d98b00'),                 # the Multiplayer lobby reads this setting: mov ecx,[0x8bd9a4]
}


def verify(raw):
    for site, target in SITES:
        at = offset(raw, site, 5)
        if raw[at] != 0xe9 or hotfix.jump_target(raw, site) != target:
            raise ValueError(f'The main-menu jump at {site:#x} must still lead to {target:#x}')
    for address, expected in CONTEXT.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock map-selection bytes required at {address:#x}')


def source():
    names = ''.join(f'folder_{n}:\n .asciz "{name}"\n' for n, name in enumerate(FOLDERS))
    checks = ''.join(f''' mov edi,offset folder_{n}
 call contains
 test eax,eax
 jnz og_no
''' for n in range(len(FOLDERS)))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global coop_entry,multiplayer_entry

# ---- the Co-op Campaign button, before any co-op screen can store its own map ----
coop_entry:
 pushfd
 pushad
 cld
 call original
 test eax,eax
 jz ce_out
 call remember
ce_out:
 popad
 popfd
 jmp {COOP_NEXT:#x}

# ---- the original Multiplayer button: ECX (the menu) and every register reach the stock callback unchanged ----
multiplayer_entry:
 pushfd
 pushad
 cld
 call original
 test eax,eax
 jz me_replace
 call remember
 jmp me_out
me_replace:
 cmp dword ptr [{REMEMBERED:#x}],0
 je me_default
 push {REMEMBERED:#x}
 mov ecx,{MAP:#x}
 call {STRING_ASSIGN:#x}
 jmp me_out
me_default:
 sub esp,4
 mov ecx,esp
 push dword ptr [{STRING_MAX:#x}]
 push {DEFAULT_NAME:#x}
 call {STRING_NEW:#x}
 mov eax,esp
 push eax
 mov ecx,{MAP:#x}
 call {STRING_ASSIGN:#x}
 mov eax,[esp]
 sub eax,12
 dec dword ptr [eax]
 jnz me_released
 push eax
 call {FREE:#x}
 add esp,4
me_released:
 add esp,4
me_out:
 popad
 popfd
 jmp {MULTIPLAYER_NEXT:#x}

# Hold a reference to the current selection in R (R starts as the engine's empty String, so the assignment can release what R held).
remember:
 cmp dword ptr [{REMEMBERED:#x}],0
 jne rm_assign
 inc dword ptr [{EMPTY_REFS:#x}]
 mov dword ptr [{REMEMBERED:#x}],{EMPTY:#x}
rm_assign:
 push {MAP:#x}
 mov ecx,{REMEMBERED:#x}
 call {STRING_ASSIGN:#x}
 ret

# EAX = 1 when the selection is a non-empty path outside the co-op folders.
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

# ESI = UTF-16 text of EBP characters, EDI = a lower-case ASCII folder: EAX = 1 when the text contains it (letter case and the direction of separators ignored).
contains:
 xor ebx,ebx
ct_start:
 cmp ebx,ebp
 jae ct_no
 xor ecx,ecx
ct_char:
 movzx edx,byte ptr [edi+ecx]
 test edx,edx
 jz ct_yes
 lea eax,[ebx+ecx]
 cmp eax,ebp
 jae ct_next
 movzx eax,word ptr [esi+eax*2]
 cmp eax,0x5c
 jne ct_letter
 mov eax,0x2f
ct_letter:
 cmp eax,0x41
 jb ct_compare
 cmp eax,0x5a
 ja ct_compare
 add eax,0x20
ct_compare:
 cmp eax,edx
 jne ct_next
 inc ecx
 jmp ct_char
ct_next:
 inc ebx
 jmp ct_start
ct_yes:
 mov eax,1
 ret
ct_no:
 xor eax,eax
 ret

{names}'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'coop_entry')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded original-map page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(site, b'\xe9' + hotfix.rel32(site, labels[label]))
                     for site, label in ((COOP_SITE, 'coop_entry'), (MULTIPLAYER_SITE, 'multiplayer_entry'))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((COOP_SITE, 5), (MULTIPLAYER_SITE, 5))
