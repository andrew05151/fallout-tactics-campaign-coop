"""V1.1: in co-op, a soldier's first sentry think time comes from a value both PCs share.

``SentryAI``'s initialisation (``0x53de60``) sets the first think time ``+0x171`` to the World time plus a random 0 to 1 s drawn from the World's
random state (``0x505b00`` / ``0x7084b0``, ``World+0x729``), stored at ``0x53dee3``.  On the load of a New Campaign the Host's main character is
created before the two games' random states agree, so the two PCs keep different think times for him from then on; after the first attack
his sentry behaviour orders a walk on one PC two or three ticks before the other, the two games drift apart, and the Mission 1 Success window
can stop both for good (``poc/release-v1.1/ENGINEERING_REPORT.md``, Findings).

The draw still happens, so the random stream is unchanged.  In co-op only (the co-op mode word ``[0x948000]`` is 1) the stored offset is
instead the hash of the behaviour object's own handle ``+0x146`` (index and generation, the same on both PCs; set by the base initialisation
``0x5e0850`` that ``0x53de60`` calls first), with the arithmetic of ``patch02``'s deserialisation jitter and the draw's own scale, so the
range stays 0 to 1 s.  An object without a handle keeps the drawn value.  Outside co-op the store is the original one.

The World's multiplayer byte ``+0x7c9``, which other co-op corrections also test, is deliberately not tested: it is still 0 when the first
soldier's behaviour is initialised during the map load of a New Campaign (measured: with that test, exactly one of three soldiers kept the drawn
value, and the Host and Guest think times of the Host's main character then differed).

State (not saved, nothing reads it; for tests): ``STATE`` +0 think times set from the handle, +4 co-op stores left as drawn.
"""
import struct

from tools import campaign_alpha5_state as alpha5
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

COOP, WORLD = 0x948000, 0x8bc564
TIME = 0x2f7                                        # World: clock (float seconds)
ID, THINK = 0x146, 0x171                            # behaviour object: own handle, next think time
SCALE = 0x808bb0                                    # the draw's own factor (about 1 / 32767)
SITE, OLD = 0x53dee3, bytes.fromhex('d99e71010000')  # fstp dword [esi+0x171]
NEXT = SITE + len(OLD)
MULTIPLIER, INCREMENT = 214013, 2531011             # patch02's hash of a handle
STATE, STATE_BYTES = alpha5.BLOCK + 0xaf0, 8        # 0xaf0..0xaf7, behind V11_REST
PAGES = 1
HOOK_SPANS = ((SITE, len(OLD)),)
CONTEXT_BYTES = {
    0x53de63: bytes.fromhex('e8e8290a00'),          # call 0x5e0850: the handle is stored first
    0x5e088a: bytes.fromhex('668985460100006689' '8d48010000'),     # mov [+0x146],ax ; mov [+0x148],cx
    0x53dec1: bytes.fromhex('85c97424680000803f6a00e82f7cfcff8bc8e8d8a51c00a164c58b00d880f7020000'),     # the draw, plus the clock
    NEXT: bytes.fromhex('5ec3'),                    # pop esi ; ret
    SCALE: bytes.fromhex('74000038'),              # about 1 / 32767, as the draw uses it
}


def fraction(handle):
    """The offset in seconds that a behaviour object with this handle gets (for tests)."""
    scale = struct.unpack('<f', CONTEXT_BYTES[SCALE])[0]
    return ((((handle * MULTIPLIER + INCREMENT) & 0xffffffff) >> 16) & 32767) * scale


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact stock sentry initialisation required at {address:#x}')
    alpha5.verify_free(raw, STATE, STATE_BYTES)


def source():
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global sentry_start
# ESI = the SentryAI object, ST0 = World time + drawn offset.  Every register and the flags are kept.
sentry_start:
 pushfd
 cmp dword ptr [{COOP:#x}],1
 jne store
 push eax
 mov eax,[{WORLD:#x}]
 test eax,eax
 jz left
 mov eax,[esi+{ID:#x}]
 test eax,eax
 jz left
 imul eax,eax,{MULTIPLIER}
 add eax,{INCREMENT}
 shr eax,16
 and eax,0x7fff
 fstp st(0)                                  # the drawn value is not used
 push eax
 fild dword ptr [esp]
 fmul dword ptr [{SCALE:#x}]
 pop eax
 mov eax,[{WORLD:#x}]
 fadd dword ptr [eax+{TIME:#x}]
 inc dword ptr [{STATE:#x}]
 pop eax
 jmp store
left:
 inc dword ptr [{STATE + 4:#x}]
 pop eax
store:
 popfd
 fstp dword ptr [esi+{THINK:#x}]
 jmp {NEXT:#x}
'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'sentry_start')
    if len(machine) > hotfix.PAGE:
        raise ValueError('One native page required')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def _append(raw):
    verify(raw)                                     # also refuses a second application
    machine, labels = build(hotfix.next_page_address(raw))
    patch = b'\xe9' + hotfix.rel32(SITE, labels['sentry_start']) + b'\x90' * (len(OLD) - 5)
    return hotfix.append_page(raw, machine, [(SITE, patch)])
