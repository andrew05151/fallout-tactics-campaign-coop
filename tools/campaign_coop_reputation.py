"""Alpha 4: the original campaign reputation, military rank and recruit eligibility in a co-op campaign World (shared source of
tail layers 43-45; requirements 60 and 61, owner decision D6).

Stock ``BOS.exe`` resolves "the main character" as controller 1, unit 0, and only while the World's multiplayer flag
(``World+0x7c9``) is clear.  Co-op Worlds run with the flag set, so scripted reputation and the kill penalty are written to the
null entity, nobody is promoted as the main character and the recruit master offers every recruit regardless of rank
(``poc/alpha4/ALPHA4_ORIGINAL_MECHANICS_UNDER_COOP.md``; the dropped reward was shown natively on build36).

Each hook replaces exactly one stock test and its branch and repeats that test first, so single player (flag clear) and
competitive multiplayer (flag set, co-op word ``[0x948000]`` not 1) take their stock paths unchanged.  In co-op the main
character is the **protagonist**, found by routine ``rep_protagonist``:

1. the first unit of controller 1, then controller 38, whose ``Tag Name`` (``Entity+0x1a1``) is ``COOP_Warrior``;
2. otherwise the first unit of controller 1, then 38, whose entity template (``EntPath``, ``Entity+0x199``) is one of the
   original premade protagonists (``entities/special/prefab/...``, compared without case, either slash);
3. otherwise nobody: the hook continues with the stock rule (controller 1, unit 0).

This is the identity rule the launcher enforces for every co-op campaign (``campaign_warrior.canonical_actor``: the tagged
Warrior, else the single original premade; checkpoints with another number are refused), evaluated by both games on their own
World.  No launcher memory write is involved, and roster position decides only when neither identity exists.  Premades are
never in a recruit pool (every original pool entry is under ``entities/recruits/``).

Layers (each one reviewable behaviour, each its own page):

* 43 ``writers``: ``Add Reputation`` and the kill penalty reach the protagonist; a kill by controller 1 **or 38** qualifies.
* 44 ``rank``: ``isMainCharacter`` is true for the protagonist only (stock rank formula, certain ``Mission Complete`` step).
  The original rank getter (``vt+0x340``) also WRITES the computed name into the protagonist's ``Rank`` property on every query, so
  only the game that happened to ask (a character screen, the recruit list) changed its actor, and the shared Recruits agreement
  then refused to open (observed natively).  In co-op the getter returns the computed name without writing that cache; the
  calculation is the original one and every reader goes through the getter.
* 45 ``recruit``: the recruit master compares recruits with the protagonist.  Composed only after the rank layer.
* 46 ``promotion``: ``Mission Complete`` promotes the soldiers of both human squads (controllers 1 then 38) on both games.  Stock
  walks the LOCAL player's squad only (``0x65af20``): in co-op each game promoted its own squad, so the Host's save never counted
  a Guest soldier's mission, the protagonist's count differed between the games and the two games drew a different number of
  random promotions (observed natively: protagonist 2 on the Host, 1 on the Guest after the first Bunker entry).  The per-soldier
  rule is the original method (``vt+0x358``): the protagonist always, any other living soldier with its 25% roll.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

FLAG = 0x7c9
WORLD = 0x8bc564
COOP = 0x948000                                  # co-op mode word
CONTROLLER = 349                                 # bytes per controller record (World+0x733 vector)
HOST, GUEST = 1, 38
TAG = 'COOP_Warrior'
PREFIX = 'entities/special/prefab/'              # the original premade protagonists' templates
TEMPLATE_OFFSET, TAG_OFFSET = 0x199, 0x1a1       # wide strings of an entity (length dword before the characters)

# name: (group, address, stock bytes replaced)
SITES = {
    'action': ('writers', 0x6843c9, bytes.fromhex('389ec9070000752a')),
    'death': ('writers', 0x54ce7e, bytes.fromhex('8a87c907000084c07526')),
    'killer': ('writers', 0x54cf64, bytes.fromhex('3bd00f8509010000')),
    'is_main': ('rank', 0x56c844, bytes.fromhex('8a86c907000084c07529')),
    'rank_name': ('rank', 0x56cbbe, bytes.fromhex('81c6f10f0000')),
    'helper': ('recruit', 0x4d96c9, bytes.fromhex('8a81c907000084c07525')),
    'pool': ('recruit', 0x4d6137, bytes.fromhex('389ec9070000751e')),
    'promote': ('promotion', 0x68a4ac, bytes.fromhex('8b8802010000')),
}
GROUPS = ('writers', 'rank', 'recruit', 'promotion')
PROMOTE_SLOT = 0x358                             # Actor method called by Mission Complete for every soldier (argument 1, callee pops)
# The stock bytes at each continuation, so a moved or already-hooked image is refused.
TARGET_HEADS = {
    0x6843d1: '3bfb7426', 0x6843fb: '66895c2410', 0x684405: '8b542412',
    0x54ce88: '85ed7422', 0x54ceae: '6633ff33ed', 0x54cea5: '668b7c2418',
    0x54cf6c: '85db', 0x54d075: '33ed',
    0x56c84e: '85ff7425', 0x56c877: '6633c9', 0x56c87d: '663b8348010000',
    0x4d96d3: '85f67421', 0x4d96f8: '8b442408',
    0x4d613f: '3bfb741a', 0x4d615d: '66895c2430', 0x4d6167: '8b0d64c58b00',
    0x68a4b2: 'e8690afdff', 0x68a50f: '5f5e5bc390',
    0x56cbc4: '8d442404', 0x56cc07: '5e8b4c240c',
}
SITE_TARGETS = {
    'action': (0x6843d1, 0x6843fb, 0x684405), 'death': (0x54ce88, 0x54ceae, 0x54cea5),
    'killer': (0x54cf6c, 0x54d075), 'is_main': (0x56c84e, 0x56c877, 0x56c87d),
    'helper': (0x4d96d3, 0x4d96f8), 'pool': (0x4d613f, 0x4d615d, 0x4d6167), 'promote': (0x68a4b2, 0x68a50f),
    'rank_name': (0x56cbc4, 0x56cc07),
}


def sites(group):
    if group not in GROUPS:
        raise ValueError(f'Site group must be one of {GROUPS}')
    return tuple(name for name, (owner, _, _) in SITES.items() if owner == group)


def spans(group):
    """Loaded-image verification spans of one layer (literal data: the launcher has no assembler)."""
    return tuple((SITES[name][1], len(SITES[name][2])) for name in sites(group))


def is_stock(raw, name):
    """Whether a hook site still holds its stock bytes."""
    _, site, stock = SITES[name]
    at = offset(raw, site, len(stock))
    return raw[at:at + len(stock)] == stock


def verify(raw, group):
    """Every hook site of the group and each of its continuations still holds the stock bytes in this composed image."""
    for name in sites(group):
        _, site, stock = SITES[name]
        at = offset(raw, site, len(stock))
        if raw[at:at + len(stock)] != stock:
            raise ValueError(f'Exact stock site required: {name} at {site:#x}')       # also refuses a second application
        for target in SITE_TARGETS[name]:
            head = bytes.fromhex(TARGET_HEADS[target])
            at = offset(raw, target, len(head))
            if raw[at:at + len(head)] != head:
                raise ValueError(f'Exact stock continuation required at {target:#x} ({name})')


def source(group, *, world=WORLD, coop=COOP):
    """Assembly of one layer's page (``world`` and ``coop`` are changed only by the execution harness)."""
    co_op = f' cmp dword ptr [{coop:#x}],1\n'
    stubs = {
        'action': f'''rep_action:
 cmp byte ptr [esi+{FLAG:#x}],bl
 je 0x6843d1
{co_op} jne 0x6843fb
 call rep_protagonist
 test eax,eax
 jz 0x6843d1
 mov dword ptr [esp+0x10],eax
 jmp 0x684405
''',
        'death': f'''rep_death:
 mov al,byte ptr [edi+{FLAG:#x}]
 test al,al
 je 0x54ce88
{co_op} jne 0x54ceae
 call rep_protagonist
 test eax,eax
 jz 0x54ce88
 mov dword ptr [esp+0x18],eax
 jmp 0x54cea5
''',
        'killer': f'''rep_killer:
 cmp edx,eax
 je 0x54cf6c
 push eax
 push ecx
 mov ecx,dword ptr [{world:#x}]
 cmp byte ptr [ecx+{FLAG:#x}],0
 je rep_killer_no
{co_op} jne rep_killer_no
 mov eax,edx
 sub eax,dword ptr [ecx+0x733]
 cmp eax,{HOST * CONTROLLER}
 je rep_killer_yes
 cmp eax,{GUEST * CONTROLLER}
 je rep_killer_yes
rep_killer_no:
 pop ecx
 pop eax
 jmp 0x54d075
rep_killer_yes:
 pop ecx
 pop eax
 jmp 0x54cf6c
''',
        'is_main': f'''rep_is_main:
 mov al,byte ptr [esi+{FLAG:#x}]
 test al,al
 je 0x56c84e
{co_op} jne 0x56c877
 call rep_protagonist
 test eax,eax
 jz 0x56c84e
 mov ecx,eax
 shr eax,16
 jmp 0x56c87d
''',
        # Main-character branch of the rank getter: [esp+4] holds the freshly built rank name, [esp+0x20] the result slot.
        # Co-op: move that reference into the result and leave through the epilogue; the stored Rank is not rewritten.
        'rank_name': f'''rep_rank_name:
{co_op} jne rep_rank_stock
 mov ecx,dword ptr [{world:#x}]
 cmp byte ptr [ecx+{FLAG:#x}],1
 jne rep_rank_stock
 mov eax,dword ptr [esp+0x20]
 mov ecx,dword ptr [esp+0x4]
 mov dword ptr [eax],ecx
 jmp 0x56cc07
rep_rank_stock:
 add esi,0xff1
 jmp 0x56cbc4
''',
        'helper': f'''rep_helper:
 mov al,byte ptr [ecx+{FLAG:#x}]
 test al,al
 je 0x4d96d3
{co_op} jne 0x4d96f8
 call rep_protagonist
 test eax,eax
 jz 0x4d96d3
 mov edx,dword ptr [esp+0x8]
 mov dword ptr [edx],eax
 mov eax,edx
 pop esi
 ret 4
''',
        # Mission Complete (0x68a460) after the location update.  EAX = Game; EBX is 0; ESI/EDI are restored by the epilogue
        # at 0x68a50f, which the co-op walk jumps to after promoting both squads.  EBP must be kept.
        'promote': f'''rep_promote:
{co_op} jne rep_promote_stock
 mov edi,dword ptr [{world:#x}]
 test edi,edi
 jz rep_promote_stock
 cmp byte ptr [edi+{FLAG:#x}],1
 jne rep_promote_stock
 push ebp
 mov ebx,{HOST}
rep_promote_controller:
 mov edi,dword ptr [{world:#x}]
 mov edx,dword ptr [edi+0x733]
 test edx,edx
 jz rep_promote_advance
 mov ecx,dword ptr [edi+0x737]
 sub ecx,edx
 imul eax,ebx,{CONTROLLER}
 lea ebp,[eax+{CONTROLLER}]
 cmp ebp,ecx
 ja rep_promote_advance
 mov ebp,dword ptr [edx+eax+0x4b]
 test ebp,ebp
 jz rep_promote_advance
 mov esi,dword ptr [ebp]
rep_promote_unit:
 cmp esi,ebp
 je rep_promote_advance
 movzx eax,word ptr [esi+0xa]
 test eax,eax
 jz rep_promote_step
 mov edi,dword ptr [{world:#x}]
 mov edx,dword ptr [edi+0x743]
 mov cx,word ptr [esi+0x8]
 cmp word ptr [edx+eax*8+6],cx
 jne rep_promote_step
 mov ecx,dword ptr [edx+eax*8]
 test ecx,ecx
 jz rep_promote_step
 mov edx,dword ptr [ecx]
 push 1
 call dword ptr [edx+{PROMOTE_SLOT:#x}]
rep_promote_step:
 mov esi,dword ptr [esi]
 jmp rep_promote_unit
rep_promote_advance:
 cmp ebx,{GUEST}
 je rep_promote_done
 mov ebx,{GUEST}
 jmp rep_promote_controller
rep_promote_done:
 pop ebp
 jmp 0x68a50f
rep_promote_stock:
 mov ecx,dword ptr [eax+0x102]
 jmp 0x68a4b2
''',
        'pool': f'''rep_pool:
 cmp byte ptr [esi+{FLAG:#x}],bl
 je 0x4d613f
{co_op} jne 0x4d615d
 call rep_protagonist
 test eax,eax
 jz 0x4d613f
 mov dword ptr [esp+0x30],eax
 jmp 0x4d6167
''',
    }
    tag = ','.join(str(ord(ch)) for ch in TAG)
    prefix = ','.join(str(ord(ch)) for ch in PREFIX)
    text = '.intel_syntax noprefix\n.section .text,"ax"\n'
    for name in sites(group):
        text += f'.global rep_{name}\n' + stubs[name]
    text += f'''.global rep_protagonist
# eax = protagonist handle (index << 16 | generation) or 0.  Every other register is preserved (flags are not).
# [esp] = pass: 0 looks for the Warrior tag, 1 for an original premade template.
rep_protagonist:
 push ebx
 push ecx
 push edx
 push esi
 push edi
 push ebp
 push 0
 mov ebp,dword ptr [{world:#x}]
 test ebp,ebp
 jz rp_none
rp_pass:
 mov ebx,{HOST}
rp_controller:
 mov edx,dword ptr [ebp+0x733]
 test edx,edx
 jz rp_advance
 mov ecx,dword ptr [ebp+0x737]
 sub ecx,edx
 imul esi,ebx,{CONTROLLER}
 lea edi,[esi+{CONTROLLER}]
 cmp edi,ecx
 ja rp_advance
 mov edi,dword ptr [edx+esi+0x4b]
 test edi,edi
 jz rp_advance
 mov esi,dword ptr [edi]
rp_unit:
 cmp esi,edi
 je rp_advance
 movzx ecx,word ptr [esi+0xa]
 test ecx,ecx
 jz rp_next
 mov edx,dword ptr [ebp+0x743]
 test edx,edx
 jz rp_none
 lea edx,[edx+ecx*8]
 mov ax,word ptr [esi+0x8]
 cmp word ptr [edx+6],ax
 jne rp_next
 mov edx,dword ptr [edx]
 test edx,edx
 jz rp_next
 cmp dword ptr [esp],0
 jne rp_template
 mov edx,dword ptr [edx+{TAG_OFFSET:#x}]
 test edx,edx
 jz rp_next
 cmp dword ptr [edx-4],{len(TAG)}
 jne rp_next
 xor ecx,ecx
rp_char:
 mov ax,word ptr [edx+ecx*2]
 cmp ax,word ptr [rp_name+ecx*2]
 jne rp_next
 inc ecx
 cmp ecx,{len(TAG)}
 jb rp_char
 jmp rp_found
rp_template:
 mov edx,dword ptr [edx+{TEMPLATE_OFFSET:#x}]
 test edx,edx
 jz rp_next
 cmp dword ptr [edx-4],{len(PREFIX)}
 jbe rp_next
 xor ecx,ecx
rp_letter:
 movzx eax,word ptr [edx+ecx*2]
 cmp eax,92
 jne rp_upper
 mov eax,47
rp_upper:
 cmp eax,65
 jb rp_compare
 cmp eax,90
 ja rp_compare
 add eax,32
rp_compare:
 cmp ax,word ptr [rp_prefix+ecx*2]
 jne rp_next
 inc ecx
 cmp ecx,{len(PREFIX)}
 jb rp_letter
rp_found:
 movzx eax,word ptr [esi+0xa]
 shl eax,16
 mov ax,word ptr [esi+0x8]
 jmp rp_done
rp_next:
 mov esi,dword ptr [esi]
 jmp rp_unit
rp_advance:
 cmp ebx,{GUEST}
 je rp_passed
 mov ebx,{GUEST}
 jmp rp_controller
rp_passed:
 cmp dword ptr [esp],0
 jne rp_none
 mov dword ptr [esp],1
 jmp rp_pass
rp_none:
 xor eax,eax
rp_done:
 add esp,4
 pop ebp
 pop edi
 pop esi
 pop edx
 pop ecx
 pop ebx
 ret
.balign 2
rp_name:
 .short {tag}
rp_prefix:
 .short {prefix}
'''
    return text


def build(group, address, *, world=WORLD, coop=COOP, assemble=None):
    """(one page, labels) of a layer's native code at ``address``."""
    machine, labels = (assemble or emitter.assemble)(source(group, world=world, coop=coop), address, 'rep_protagonist')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded reputation page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def patches(group, labels):
    """[(site, bytes)]: ``jmp rel32`` to the stub, padded with ``nop`` to the replaced length."""
    return [(SITES[name][1], b'\xe9' + hotfix.rel32(SITES[name][1], labels[f'rep_{name}'])
             + b'\x90' * (len(SITES[name][2]) - 5)) for name in sites(group)]


def append(raw, group):
    verify(raw, group)
    machine, labels = build(group, hotfix.next_page_address(raw))
    return hotfix.append_page(raw, machine, patches(group, labels))
