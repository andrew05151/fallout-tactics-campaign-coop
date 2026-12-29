"""Alpha 4 layer: encounters on a mission-return world map are playable (``poc/alpha4/ALPHA4_OPUS_RETURN_ENCOUNTER_REPORT.md``
section 3).

After a mission ending the world map keeps unified context 2 or 3.  The co-op map admission handled only contexts 1, 4
and 0, so a chosen encounter ran as a stock selection and stranded both players; the two interim layers refused or
deferred it.  This layer makes such a map behave like a Bunker-departure map for encounter selections:

* N1 click (``0x161c014``): on the live Host mission-return map, a selection other than a Bunker click (mode other than
  1, or a map arrival at ``user/$$current$$/mission*``) goes to the existing departure admission (``0x160d458``), which
  checks the departure acknowledgment the launcher wrote for the mission ending and commits destination 4 (encounter).
  Unsupported selections keep its refusal messages.  Bunker clicks keep the working mission-return route.
* N2 park (``0x15b402c``): with that commit the Host's parked-World admission continues as after a Bunker departure.
* Row count (``0x161c1a3``): a mission ending counts its whole native roster, fallen soldiers included (``B+0x18``);
  the acknowledgment carries the living party, so contexts 2 and 3 compare with the living count (``B+0x54``) as the
  encounter return (context 4) already does.  Found natively: with one fallen soldier the admission answered "departure
  is not ready".
* N3 / N4 acceptance (``0x161d552`` Host, ``0x161d533`` Guest): the encounter lobby is accepted from reconnect source 2
  or 3 with target 1 (the Host additionally needs the commit), through the same ``new_binding`` authentication as an
  encounter after a Bunker departure.
* The named-special deferral (``0x6bb032``, ``0x6bcbe1``) is restored to the stock bytes, so specials behave as in the
  original game.
* Capture (``0x15eb03b``): the story-return Bunker check ends in a parked test that leaves ESI (the World) holding the
  map path when it declines, and the generic capture test that follows then refuses.  Only a mission-return departure
  reaches the end of that check for an encounter.  Found natively: the encounter's parked World was never captured
  ("Mission entry timed out").  The call now preserves ESI.
* The manual world-map Save (``campaign_map_manual_save``) also admits contexts 2 and 3: the mission ending now publishes
  the departure record its receipt binds to.

The interim guard's refusal page is left in place and no longer reached.
"""
import struct

from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_map_manual_save as map_save
from tools import campaign_return_encounter_guard as guard
from tools import campaign_return_special_deferral as deferral
from tools.campaign_session_lifecycle import offset

COOP, CONTEXT, A, R, COMMITTED = 0x948000, 0xd02000, 0x1561000, 0x1581100, 0x15a3280
SOURCE, TARGET = 0x1581fb8, 0x1581fbc
CLICK, CLICK_NEXT_OTHER, ADMIT = 0x161c014, 0x1631051, 0x160d458
PARK, PARK_PRIOR, PARK_ADMIT = 0x15b402c, 0x161c1ba, 0x15b4053
HOST_REJECT, GUEST_REJECT = 0x161d552, 0x161d533
FAIL, NEW_BINDING, HOST_ACCEPT, GUEST_ACCEPT = 0x15ec901, 0x15ecfa5, 0x15ed13f, 0x15ece4c
SAVE_CHECK_LENGTH = 10                             # cmp eax,1 ; je ; cmp eax,4 ; je inside the map Save page
MARKER_RETURN, PREFIX = 0x6ba756, 'user/$$current$$/mission'
READABLE = 0x15a286e
COUNT_SITE, COUNT_OLD = 0x161c1a3, bytes.fromhex('833d0020d00004')   # cmp [0xd02000],4 ; jne cold (cold-map layer)
LIVING, COLD_COUNT = 0x161c1b0, 0x16311c7
CAPTURE_CALL, CAPTURE_CALL_OLD, STORY_CAPTURE = 0x15eb03b, bytes.fromhex('e8ef050000'), 0x15eb62f
KEPT = {0x161d539: bytes.fromhex('e93c6effff'), 0x161d558: bytes.fromhex('e9716effff')}
HOOK_SPANS = ((CLICK, 6), (PARK, 5), (HOST_REJECT, 6), (GUEST_REJECT, 6), (deferral.AVAIL_SITE, 5),
              (deferral.ROLL_SITE, 8), (COUNT_SITE, 7), (CAPTURE_CALL, 5))


def save_check(raw):
    """Address of the map Save page's two context comparisons."""
    page = hotfix.jump_target(raw, map_save.SITE)
    at = offset(raw, page, hotfix.PAGE)
    body = raw[at:at + hotfix.PAGE]
    for index in range(len(body) - SAVE_CHECK_LENGTH):
        piece = body[index:index + SAVE_CHECK_LENGTH]
        if piece[:4] == b'\x83\xf8\x01\x74' and piece[5:9] == b'\x83\xf8\x04\x74':
            return page + index, piece
    raise ValueError('Exact map Save context comparison required')


def widened(old):
    """``cmp eax,1 ; je named ; cmp eax,4 ; je named`` becomes ``cmp eax,1 ; jb past ; cmp eax,4 ; jbe named``
    (``past`` = the instruction after this pair): contexts 1..4 are named; 0 and 5+ continue to the cold-map test,
    which refuses every context but 0, exactly as before."""
    return old[:3] + b'\x72\x05' + old[5:8] + b'\x76' + old[9:10]


def verify(raw):
    if hotfix.jump_target(raw, PARK) != PARK_PRIOR:
        raise ValueError('Exact parked-World admission jump required')
    for site in (HOST_REJECT, GUEST_REJECT):
        at = offset(raw, site, 6)
        if raw[at:at + 2] != b'\x0f\x85' or site + 6 + struct.unpack_from('<i', raw, at + 2)[0] != FAIL:
            raise ValueError(f'Exact encounter source refusal required at {site:#x}')
    for address, expected in KEPT.items():
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact acceptance continuation required at {address:#x}')
    at = offset(raw, COUNT_SITE, 13)
    if (raw[at:at + 7] != COUNT_OLD or raw[at + 7:at + 9] != b'\x0f\x85'
            or COUNT_SITE + 13 + struct.unpack_from('<i', raw, at + 9)[0] != COLD_COUNT):
        raise ValueError('Exact departure row-count branch required')
    at = offset(raw, CAPTURE_CALL, 5)
    if raw[at:at + 5] != CAPTURE_CALL_OLD:
        raise ValueError('Exact story-return capture call required')
    at = offset(raw, CLICK, 2)
    if raw[at:at + 2] != b'\x0f\x85':
        raise ValueError('Exact map admission branch required')
    for site, old in ((deferral.AVAIL_SITE, deferral.AVAIL_OLD), (deferral.ROLL_SITE, deferral.ROLL_OLD)):
        at = offset(raw, site, len(old))
        if raw[at:at + len(old)] == old:
            raise ValueError(f'The interim special deferral is expected at {site:#x}')
    return save_check(raw)


def source():
    prefix = ','.join(str(ord(c)) for c in PREFIX)
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global click,park,host_accept,guest_accept,count,story_capture
# The generic capture test that follows a declined story-return check needs ESI = World.
story_capture:
 push esi
 call {STORY_CAPTURE:#x}
 pop esi
 ret
# EAX = B+0x18 (roster count) here.  Contexts 2, 3 and 4 compare the living count instead.
count:
 cmp dword ptr [{CONTEXT:#x}],2
 jb {COLD_COUNT:#x}
 cmp dword ptr [{CONTEXT:#x}],4
 ja {COLD_COUNT:#x}
 jmp {LIVING:#x}
# Contexts other than 1 and 4.  The admission frame (EBP: +36 caller, +40 &path String, +44 mode) and ECX (map root)
# are the original ones.
click:
 cmp dword ptr [{CONTEXT:#x}],2
 jb {CLICK_NEXT_OTHER:#x}
 cmp dword ptr [{CONTEXT:#x}],3
 ja {CLICK_NEXT_OTHER:#x}
 cmp dword ptr [{A:#x}],2
 jne {CLICK_NEXT_OTHER:#x}
 cmp dword ptr [{A + 4:#x}],1
 jne {CLICK_NEXT_OTHER:#x}
 cmp ecx,[{A + 12:#x}]
 jne {CLICK_NEXT_OTHER:#x}
 cmp dword ptr [ebp+44],1
 jne {ADMIT:#x}
 cmp dword ptr [ebp+36],{MARKER_RETURN:#x}
 jne {CLICK_NEXT_OTHER:#x}
 push ecx
 call mission_cache
 pop ecx
 test eax,eax
 jz {CLICK_NEXT_OTHER:#x}
 jmp {ADMIT:#x}

# EAX=1 only for a readable, terminated user/$$current$$/mission... path of 30 or 31 characters (ASCII case folded).
mission_cache:
 push ebx
 push esi
 mov eax,[ebp+40]
 mov edx,4
 call {READABLE:#x}
 test eax,eax
 jz cache_no
 mov eax,[ebp+40]
 mov esi,[eax]
 lea eax,[esi-4]
 mov edx,{4 + 2 * 32}
 call {READABLE:#x}
 test eax,eax
 jz cache_no
 mov ecx,[esi-4]
 cmp ecx,30
 jb cache_no
 cmp ecx,31
 ja cache_no
 cmp word ptr [esi+2*ecx],0
 jne cache_no
 xor ebx,ebx
cache_prefix:
 movzx eax,word ptr [esi+2*ebx]
 lea edx,[eax-0x41]
 cmp edx,25
 ja cache_folded
 or eax,0x20
cache_folded:
 movzx edx,byte ptr [prefix+ebx]
 cmp eax,edx
 jne cache_no
 inc ebx
 cmp ebx,{len(PREFIX)}
 jb cache_prefix
 mov eax,1
 pop esi
 pop ebx
 ret
cache_no:
 xor eax,eax
 pop esi
 pop ebx
 ret

park:
 cmp dword ptr [{CONTEXT:#x}],2
 jb {PARK_PRIOR:#x}
 cmp dword ptr [{CONTEXT:#x}],3
 ja {PARK_PRIOR:#x}
 cmp dword ptr [{COMMITTED:#x}],4
 jne {PARK_PRIOR:#x}
 cmp dword ptr [{COOP:#x}],1
 jne {PARK_PRIOR:#x}
 cmp dword ptr [{R:#x}],0
 je {PARK_ADMIT:#x}
 cmp dword ptr [{R:#x}],3
 je {PARK_ADMIT:#x}
 jmp {PARK_PRIOR:#x}

# Reached for an encounter lobby whose reconnect source is neither 4 nor 1.
host_accept:
 cmp dword ptr [{SOURCE:#x}],2
 jb {FAIL:#x}
 cmp dword ptr [{SOURCE:#x}],3
 ja {FAIL:#x}
 cmp dword ptr [{TARGET:#x}],1
 jne {FAIL:#x}
 cmp dword ptr [{COMMITTED:#x}],4
 jne {FAIL:#x}
 call {NEW_BINDING:#x}
 test eax,eax
 jz {FAIL:#x}
 mov dword ptr [{TARGET:#x}],4
 jmp {HOST_ACCEPT:#x}
guest_accept:
 cmp dword ptr [{SOURCE:#x}],2
 jb {FAIL:#x}
 cmp dword ptr [{SOURCE:#x}],3
 ja {FAIL:#x}
 cmp dword ptr [{TARGET:#x}],1
 jne {FAIL:#x}
 call {NEW_BINDING:#x}
 test eax,eax
 jz {FAIL:#x}
 mov dword ptr [{TARGET:#x}],4
 jmp {GUEST_ACCEPT:#x}
prefix: .byte {prefix}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'click')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def _near(site, target):
    return b'\x0f\x85' + struct.pack('<i', target - (site + 6))


def plan(raw):
    address, old = verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(CLICK, _near(CLICK, labels['click'])),
               (COUNT_SITE, b'\xe9' + hotfix.rel32(COUNT_SITE, labels['count']) + b'\x90' * 2),
               (PARK, b'\xe9' + hotfix.rel32(PARK, labels['park'])),
               (HOST_REJECT, _near(HOST_REJECT, labels['host_accept'])),
               (GUEST_REJECT, _near(GUEST_REJECT, labels['guest_accept'])),
               (deferral.AVAIL_SITE, deferral.AVAIL_OLD), (deferral.ROLL_SITE, deferral.ROLL_OLD),
               (CAPTURE_CALL, b'\xe8' + hotfix.rel32(CAPTURE_CALL, labels['story_capture'])),
               (address, widened(old))]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
