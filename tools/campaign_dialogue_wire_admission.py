"""Alpha 3.3 layer 42: a shared-dialogue tick agreement names the dialogue it belongs to on the wire, so a packet of an earlier dialogue cannot act in a replacement.

Defect (Sol, build35 verdict, "the wire admission remains a caveat"; installed-byte probe): layer 38's ``AGR1`` payload carries speaker, NPC, serial and counters but no conversation
identity.  The Guest accepts ``AGREE`` when ``serial >= G+68``, and ``forget`` zeroes ``G+68`` on every rebinding, so the previous dialogue's authenticated ``AGREE`` is new again in a
replacement dialogue with the same speaker, NPC and Client: at the same tick it makes the Guest barter-ready without any agreement of this dialogue; ahead of the Guest's tick it arms a
catch-up.  No live stale delivery was observed.

Correction, two re-pointed instructions of layer 38's page and one new page; every earlier page is otherwise unchanged:

* the payload's last word (packet ``+44``, always zero before) carries the sender's shared dialogue admission count ``D+260``, which the presentation page increments once per admitted
  shared speech window on both games (the natural Recruits workflow already requires it to be equal on both: ``campaign_recruits_workflow``'s peer fingerprint hashes it);
* the receiver, Host and Guest alike, consumes and counts a partner packet whose word differs from its own ``D+260``, after the existing envelope, Client, dialogue-health and sender
  tests and before any serial or tick is read.  The serial rules are unchanged: an ``AGREE`` that arrives before the Guest has presented the new dialogue is refused by the existing
  health test and the Host's resend (every second, ten times) is answered.

Both games need this build, as for every layer: an older peer sends zero, which never equals an admitted dialogue's count.

Limit: the count restarts when the dialogue state is cleared (New, Join or Load; a replaced GameMain).  Those replace the native Client and session, which layer 38 and the transport
already separate; the word does not identify a dialogue across sessions.

``G+176`` (inside layer 38's scratch, unused before) counts the packets refused by this test.
"""
from tools import campaign_dialogue_tick_agreement as agreement
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

D, G = agreement.D, agreement.G
ADMISSION = D + 260                      # shared dialogue admissions (campaign_repeated_presentation.prepare_admission)
SENT_WORD = G + 132                      # last payload word of the send view: packet +44
WIRE_OFFSET = 44
STALE = G + 176                          # partner packets of another admission
PAGE38 = 0x165c000                       # layer 38's page in the composed image
RECEIVE_LABEL = 0x165c3f7                # its receive entry, the live target of the chat receive head
REJECTED = 0x165c60d                     # its "count and consume" exit
SEND_SITE = 0x165c268                    # send: mov dword ptr [G+132],0
SEND_OLD = bytes.fromhex('c705841e550100000000')
SEND_NEXT = SEND_SITE + len(SEND_OLD)
CHECK_SITE = 0x165c47e                   # receive, partner packet, before the role split: mov eax,[D+160]
CHECK_OLD = bytes.fromhex('a1a050a400')
CHECK_NEXT = CHECK_SITE + len(CHECK_OLD)
CONTEXT = {
    SEND_SITE - 5: bytes.fromhex('a3801e5501'),                               # mov [G+128],eax (the sender's counter word)
    SEND_NEXT: bytes.fromhex('c705601e5501681e5501'),                         # mov dword ptr [G+96],G+104 (the send view)
    CHECK_SITE - 12: bytes.fromhex('3b05a850a4000f858f010000'),               # cmp eax,[D+168] ; jne rejected
    CHECK_NEXT: bytes.fromhex('83b848020000000f851c010000'),                  # cmp dword ptr [eax+0x248],0 ; jne host_receive
    REJECTED: bytes.fromhex('ff05541e5501619dc20800'),                        # inc [G+84] ; popad ; popfd ; ret 8
}
# Literal constant (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = ((SEND_SITE, len(SEND_OLD)), (CHECK_SITE, len(CHECK_OLD)))


def previous(raw):
    """Verify that layer 38's live page is the one patched here, byte for byte at both sites and around them."""
    def read(address, size):
        at = offset(raw, address, size)
        return raw[at:at + size]
    for address, expected in ((SEND_SITE, SEND_OLD), (CHECK_SITE, CHECK_OLD), *CONTEXT.items()):
        if read(address, len(expected)) != expected:
            raise ValueError(f'Exact layer 38 agreement bytes required at {address:#x}')          # also refuses a second application
    if read(agreement.RECEIVE_SITE, 1) != b'\xe9' or hotfix.jump_target(raw, agreement.RECEIVE_SITE) != RECEIVE_LABEL:
        raise ValueError('The live chat receive head must enter this agreement page')
    if any(read(STALE, 4)):
        raise ValueError('Zero-filled refusal counter required')


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global send_admission,check_admission

# The sender's last payload word: this dialogue's admission (flags and registers unchanged).
send_admission:
 push dword ptr [{ADMISSION:#x}]
 pop dword ptr [{SENT_WORD:#x}]
 jmp {SEND_NEXT:#x}

# A partner packet (ESI = packet, inside the receiver's pushfd+pushad): only this dialogue's admission may reach the role code.
check_admission:
 mov eax,[esi+{WIRE_OFFSET}]
 cmp eax,[{ADMISSION:#x}]
 je same_dialogue
 inc dword ptr [{STALE:#x}]
 jmp {REJECTED:#x}
same_dialogue:
 mov eax,[{D + 160:#x}]
 jmp {CHECK_NEXT:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'send_admission')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded dialogue admission page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    previous(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    return machine, [(SEND_SITE, b'\xe9' + hotfix.rel32(SEND_SITE, labels['send_admission']) + b'\x90' * (len(SEND_OLD) - 5)),
                     (CHECK_SITE, b'\xe9' + hotfix.rel32(CHECK_SITE, labels['check_admission']))]


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)
