"""Alpha 4 layer 48: after Mission 3 the party may leave the Bunker for the landscape (no further story mission is admitted yet).

Defect (documented for Alpha 3.x, ``poc/alpha32/ALPHA32_SONNET_FOLLOWUP.md`` section 4): with Missions 1-3 complete the launcher
had no next destination, so no Bunker departure was acknowledged: the squads reached the world map but could enter nothing, the
Bunker included.  The launcher now publishes the departure with destination 4 (``campaign_freeport_departure.POST_STORY``).  Three
emitted rules only knew 2 and 3:

* the five encounter-side acceptance blocks of the departure acknowledgment (one per relocated composition): they now also
  accept 4.  The story path still compares the clicked mission (2 or 3) with the acknowledged value, so every story marker is
  refused with the existing "destination is unavailable" message, and encounters and the later Bunker return work;
* the native campaign-stage reader the Guest uses to pick the successor of a Bunker departure (``0x15d418f``): with all three
  completion variables TRUE it answered 0 (the Guest cancelled its reconnection); it now answers 4, the landscape successor.
  Every other combination, including each malformed table, keeps the original answer;
* the Guest's acceptance of the Bunker lobby after an encounter (``0x1628024``, warm Bunker re-entry): it required the stored
  story destination to be 2 or 3 and cancelled the transition with 4 (found natively: "Transition problem" on the Guest while the
  Host waited).  It now admits 2 to 4; the following binding and the other conditions are unchanged.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

ACCEPTED = 0x160d6f6                     # acknowledgment accepted (shared continuation of every block)
WRONG = 0x160d728                        # "destination is unavailable"
# address of the block's `cmp dword ptr [edi+0x18],3` ; je ACCEPTED ; jmp WRONG (15 bytes)
ACK_SITES = (0x1613097, 0x1626097, 0x16260b5, 0x1633101, 0x163311f)
ACK_SIZE = 15
STAGE_SITE = 0x15d418f                   # cmp dword ptr [esp+0x14],3
STAGE_SIZE = 5
STAGE_RETURN = 0x15d4198                 # mov [esp+60],eax
STAGE_BAD = 0x15d4196                    # xor eax,eax
GUEST_SITE = 0x1628024                   # cmp eax,1 (after mov eax,[target] ; sub eax,2), followed by ja <previous rule>
GUEST_OLD = bytes.fromhex('83f801')
GUEST_NEW = bytes.fromhex('83f802')
GUEST_CONTEXT = (0x162801c, bytes.fromhex('a1bc1f580183e80283f801771ce8774ffcff85c0'))
# Whole stage tail around the patched compare: mov eax,2 ; cmp [esp+20],1 ; je ; inc eax ; <site> ; je ; xor eax,eax ; mov [esp+60],eax
STAGE_CONTEXT = (0x15d4182, bytes.fromhex('b802000000837c241401740a40837c241403740231c08944243c'))
# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = tuple((site, ACK_SIZE) for site in ACK_SITES) + ((STAGE_SITE, STAGE_SIZE), (GUEST_SITE, len(GUEST_OLD)))


def ack_bytes(site):
    """The stock-composed bytes of one acceptance block."""
    import struct
    return (bytes.fromhex('837f1803') + b'\x0f\x84' + struct.pack('<i', ACCEPTED - (site + 10))
            + b'\xe9' + struct.pack('<i', WRONG - (site + 15)))


def verify(raw):
    for site in ACK_SITES:
        at = offset(raw, site - 10, 10 + ACK_SIZE)
        block = raw[at:at + 10 + ACK_SIZE]
        # preceded by the block's own `cmp dword ptr [edi+0x18],2 ; je ACCEPTED`
        before = bytes.fromhex('837f1802') + b'\x0f\x84' + (ACCEPTED - site).to_bytes(4, 'little', signed=True)
        if block[:10] != before or block[10:] != ack_bytes(site):
            raise ValueError(f'Exact departure acceptance block required at {site:#x}')     # also refuses a second application
    for (address, expected), label in ((STAGE_CONTEXT, 'campaign stage reader'), (GUEST_CONTEXT, 'Guest Bunker re-entry rule')):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError('Exact native ' + label + ' required')


def source():
    blocks = ''.join(f'''
.global ack_{index}
ack_{index}:
 cmp dword ptr [edi+0x18],3
 je {ACCEPTED:#x}
 cmp dword ptr [edi+0x18],4
 je {ACCEPTED:#x}
 jmp {WRONG:#x}
''' for index in range(len(ACK_SITES)))
    return f'''.intel_syntax noprefix
.section .text,"ax"
{blocks}
# [esp+0x14] = mask of the TRUE completion variables (M1=1, M2=2, M3=4); eax = 2 or 3 as computed so far.
.global stage_all
stage_all:
 cmp dword ptr [esp+0x14],3
 je {STAGE_RETURN:#x}
 cmp dword ptr [esp+0x14],7
 jne {STAGE_BAD:#x}
 mov eax,4
 jmp {STAGE_RETURN:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'ack_0')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded post-story departure page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(site, b'\xe9' + hotfix.rel32(site, labels[f'ack_{index}']) + b'\x90' * (ACK_SIZE - 5))
               for index, site in enumerate(ACK_SITES)]
    patches.append((STAGE_SITE, b'\xe9' + hotfix.rel32(STAGE_SITE, labels['stage_all'])))
    patches.append((GUEST_SITE, GUEST_NEW))
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
