"""Alpha 4 layer 52: the live "this is the Bunker" tests of the co-op pages accept every admitted original Bunker, not Bunker
Alpha only.

Finding (``poc/alpha4/foundation/tools/reach.py`` on Dev3, ``poc/alpha4/foundation/evidence/bunker/reach-dev3.txt``).  Instruction-level reachability from the changed
original sites shows that the composed image has exactly fourteen live references to an Alpha-Bunker path:

* thirteen string comparisons of a mission path with ``user/$$current$$/bunker01.sav`` or ``campaigns/missions/core/bunker01.mis``
  (the campaign manager's current mission ``[manager+0x10]``, or the clicked world-map location);
* one path producer, ``push "user/alpha02-continuation/bunker01.sav"`` in the World-load route (``0xa301e9``), which redirects the
  native load of the Bunker cache to the co-op staged file.

So the current-Bunker identity already exists on both games: it is the ORIGINAL campaign's current mission name.  The pages
only refuse to recognise any name but Alpha's.  The two names differ from Beta's, Gamma's, Delta's and Epsilon's in one
character (the digit), so no page needs a second copy and no identity word has to be written by the launcher.

Rule.  Each comparison loads the address of its literal with a five-byte ``mov edi,imm32`` (``mov esi,imm32`` at the map click).
That instruction becomes a five-byte ``call`` to a selector in this page, which returns in the same register the literal of the
Bunker whose digit the candidate string carries, when that digit is admitted (``ADMITTED``); otherwise Alpha's literal, so the
unchanged comparison that follows fails exactly as before.  Every other byte of each site (length tests, readability probes,
count, compare, branch) is untouched, and for an Alpha name the selector returns a byte-identical literal: Alpha behaviour is
unchanged by construction.  The route's ``push`` becomes a ``call`` that leaves the staged path of the campaign's current
Bunker on the stack.

The admitted digits equal the launcher's admitted Bunkers (``campaign_alpha4_progression.ADMITTED_BUNKERS``).  The lobby map
and the context word stay those of "the Bunker context": every Bunker opens on Bunker Alpha's lobby map and the World-load
route substitutes its staged cache.  Not covered by this layer: which destinations a departure admits (the world-map click).
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

SAV = 'user/$$current$$/bunker0{}.sav'               # the campaign's cache name of a visited Bunker (UTF-16 in the game)
MIS = 'campaigns/missions/core/bunker0{}.mis'        # the original map (first entry, and the world-map location)
STAGED = 'user/alpha02-continuation/bunker0{}.sav'   # the co-op staged cache the World-load route substitutes (ASCII)
SAV_DIGIT, MIS_DIGIT = SAV.index('{'), MIS.index('{')            # 24, 31
DIGITS = '12345'                                     # bunker01 .. bunker05 (Alpha, Beta, Gamma, Delta, Epsilon)
ADMITTED = '12'                                      # digits the predicates accept (Alpha, Beta); '1' must stay admitted

# (site, register that receives the literal, candidate register, template, Alpha literal, count of the following compare, unit)
COMPARES = (
    (0xa301d5, 'edi', 'esi', 'sav', 0xa307e5, 0x3c, 1),      # .u102   World-load route: campaign mission is the cached Bunker
    (0x15550b9, 'edi', 'esi', 'sav', 0x1555479, 0x3c, 1),    # .rtbunk shared Bunker runtime
    (0x155e11e, 'edi', 'esi', 'sav', 0x155e601, 0x3c, 1),    # .roster
    (0x155f10d, 'edi', 'esi', 'sav', 0x155f3d3, 0x3c, 1),    # .roster
    (0x158070a, 'edi', 'esi', 'mis', 0x1580769, 0x25, 2),    # .intermi current mission, original map form (answers 1)
    (0x1580727, 'edi', 'esi', 'sav', 0x15807b3, 0x1e, 2),    # .intermi current mission, cache form (answers 2)
    (0x15cd60d, 'edi', 'esi', 'mis', 0x15cd642, 0x25, 2),    # .rtfp
    (0x15cd62a, 'edi', 'esi', 'sav', 0x15cd68c, 0x1e, 2),    # .rtfp
    (0x15ea60d, 'edi', 'esi', 'mis', 0x15ea642, 0x25, 2),    # .rtfp
    (0x15ea62a, 'edi', 'esi', 'sav', 0x15ea68c, 0x1e, 2),    # .rtfp
    (0x160d25b, 'esi', 'edi', 'mis', 0x160d31d, 0x25, 2),    # .rtfp   world-map click: the clicked location is the Bunker
    (0x1626375, 'edi', 'esi', 'sav', 0x1626388, 0x1e, 2),    # .rtfp
    (0x1633639, 'edi', 'esi', 'sav', 0x163364c, 0x1e, 2),    # .rtfp
)
PUSH_SITE, PUSH_LITERAL = 0xa301e9, 0xa30762         # push offset "user/alpha02-continuation/bunker01.sav"
PUSH_NAME_SOURCE = bytes.fromhex('8b7510')           # mov esi,[ebp+0x10] at 0xa301c2: EBP is the campaign manager there
PUSH_NAME_AT = 0xa301c2
# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = tuple((site, 5) for site, *_ in COMPARES) + ((PUSH_SITE, 5),)
OPCODE = {'edi': 0xbf, 'esi': 0xbe}
COMPARE_TAIL = {1: b'\xf3\xa6', 2: b'\x66\xf3\xa7'}  # repe cmpsb / repe cmpsw (an optional cld may precede)


def wide(text):
    return (text + '\0').encode('utf-16-le')


def verify(raw):
    if '1' not in ADMITTED or any(d not in DIGITS for d in ADMITTED):
        raise ValueError('Bunker Alpha must stay admitted and every admitted digit must name an original Bunker')
    for site, register, _, template, literal, count, unit in COMPARES:
        expected = bytes([OPCODE[register]]) + struct.pack('<I', literal) + b'\xb9' + struct.pack('<I', count)
        at = offset(raw, site, len(expected) + 4)
        tail = raw[at + len(expected):at + len(expected) + 4]
        if raw[at:at + len(expected)] != expected or not (tail.startswith(COMPARE_TAIL[unit]) or tail.startswith(b'\xfc' + COMPARE_TAIL[unit])):
            raise ValueError(f'Exact Bunker name comparison required at {site:#x}')          # also refuses a second application
        name = wide((SAV if template == 'sav' else MIS).format(1))
        if count * unit != len(name):
            raise ValueError(f'Comparison length differs at {site:#x}')
        at = offset(raw, literal, len(name))
        if raw[at:at + len(name)] != name:
            raise ValueError(f'Exact Alpha Bunker literal required behind {site:#x}')
    expected = b'\x68' + struct.pack('<I', PUSH_LITERAL)
    at = offset(raw, PUSH_SITE, 5)
    name = STAGED.format(1).encode() + b'\0'
    literal = offset(raw, PUSH_LITERAL, len(name))
    source = offset(raw, PUSH_NAME_AT, len(PUSH_NAME_SOURCE))
    if (raw[at:at + 5] != expected or raw[literal:literal + len(name)] != name
            or raw[source:source + len(PUSH_NAME_SOURCE)] != PUSH_NAME_SOURCE):
        raise ValueError('Exact staged Bunker cache route required')


def source():
    def table(prefix):
        return ''.join(f' .long {prefix}_{d}\n' if d in ADMITTED else ' .long 0\n' for d in DIGITS)

    def data(prefix, template, encode):
        return ''.join(f'{prefix}_{d}: .byte ' + ','.join(map(str, encode(template.format(d)))) + '\n' for d in DIGITS if d in ADMITTED)

    def selector(name, literal, candidate, prefix, digit):
        # literal register <- the admitted Bunker literal with the candidate's digit, else Alpha's.  Flags and every other
        # register are preserved (the direction flag included).
        return f'''.global {name}
{name}:
 pushfd
 push eax
 mov {literal},offset {prefix}_1
 movzx eax,word ptr [{candidate}+{2 * digit}]
 sub eax,{ord(DIGITS[0])}
 cmp eax,{len(DIGITS)}
 jae {name}_done
 mov eax,dword ptr [{prefix}_table+eax*4]
 test eax,eax
 jz {name}_done
 mov {literal},eax
{name}_done:
 pop eax
 popfd
 ret
'''
    return f'''.intel_syntax noprefix
.section .text,"ax"
{selector('sel_sav_edi', 'edi', 'esi', 'sav', SAV_DIGIT)}{selector('sel_mis_edi', 'edi', 'esi', 'mis', MIS_DIGIT)}{selector('sel_mis_esi', 'esi', 'edi', 'mis', MIS_DIGIT)}
# Replaces `push offset staged Alpha cache`: on return the stack holds the staged cache path of the campaign's current
# Bunker (EBP = campaign manager, its mission name was just compared).  Every register and the flags are preserved.
.global stage_path
stage_path:
 xchg eax,dword ptr [esp]
 push eax
 push ecx
 pushfd
 mov ecx,offset staged_1
 mov eax,dword ptr [ebp+0x10]
 movzx eax,word ptr [eax+{2 * SAV_DIGIT}]
 sub eax,{ord(DIGITS[0])}
 cmp eax,{len(DIGITS)}
 jae stage_done
 mov eax,dword ptr [staged_table+eax*4]
 test eax,eax
 jz stage_done
 mov ecx,eax
stage_done:
 popfd
 mov eax,dword ptr [esp+8]
 mov dword ptr [esp+8],ecx
 pop ecx
 ret
.balign 4
sav_table:
{table('sav')}mis_table:
{table('mis')}staged_table:
{table('staged')}{data('sav', SAV, wide)}{data('mis', MIS, wide)}{data('staged', STAGED, lambda text: text.encode() + bytes(1))}'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'sel_sav_edi')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded Bunker identity page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(site, b'\xe8' + hotfix.rel32(site, labels[f'sel_{template}_{register}']))
               for site, register, _, template, *_ in COMPARES]
    patches.append((PUSH_SITE, b'\xe8' + hotfix.rel32(PUSH_SITE, labels['stage_path'])))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
