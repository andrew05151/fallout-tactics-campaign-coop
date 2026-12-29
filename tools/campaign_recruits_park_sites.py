"""Alpha 04 hotfix 3 (F2c): every remaining park-forever loop records which one it is before it parks.

The parks stay: they protect genuinely unsafe, partly committed states.  Only diagnostics are added.  The first park of a process
writes, into ``PARK`` (``0xd15f00``, zero-filled writable memory nothing else references, never saved): +0 the site id, then the
state words the Recruits parks depend on (``FIELDS``).  The launcher's recorder reads the record from outside, so a frozen game
names its own park in the log (``change_park_site``).

Site ids and owners are in ``SITES``.  A sleep park starts ``push 1000 ; call Sleep ; jmp head``; its head becomes a jump to a stub
that records and then repeats the displaced push.  The two reserves parks are ``popfd ; pause ; jmp`` spins; their entry becomes a
jump to a stub that records and spins in place.  Flags, registers and the stack are as before.
"""
from tools import campaign_freeport_debrief_patch as emitter
from tools import campaign_hotfix_layer as hotfix
from tools.campaign_session_lifecycle import offset

PARK = 0xd15f00
FIELDS = (('workflow', 0xd13300), ('protocol', 0xd18000), ('backend', 0xd16000), ('hire', 0xd12900), ('hire_stage', 0xd12970),
          ('hire_refusal_stage', 0xd129bc), ('growth', 0xd12a00), ('cleanup', 0xd13000), ('cleanup_stage', 0xd13054))
SLEEP = bytes.fromhex('68e8030000ff159cc17f00ebf3')          # push 1000 ; call [Sleep] ; jmp head
# (id, head, owner)
SLEEPS = (
    (1, 0x15f4cd9, 'recruits workflow'),
    (2, 0x15f0674, 'recruits hire'),
    (3, 0x15f6bfd, 'recruits protocol'),
    (4, 0x15f39a8, 'recruits cleanup'),
    (5, 0x15f8632, 'recruits dismissal'),
    (6, 0x15e3c95, 'assignment protocol'),
    (7, 0x15e460a, 'assignment backend'),
    (8, 0x15a0741, 'roster hold'),
    (9, 0x15cb7fa, 'roster hold (second copy)'),
    (10, 0x15dd7fa, 'roster hold (third copy)'),
    (11, 0x161a7ef, 'roster hold (fourth copy)'),
)
# (id, entry, original bytes, owner)
SPINS = (
    (12, 0x15ee0e8, bytes.fromhex('9deb00f390ebfc'), 'recruits reserves selection'),
    (13, 0x15ee14b, bytes.fromhex('9df390eb00f390ebfc'), 'recruits reserves construction'),
)
SITES = {i: owner for i, _, owner in SLEEPS} | {i: owner for i, _, _, owner in SPINS}


def verify(raw):
    for address, expected in tuple((head, SLEEP) for _, head, _ in SLEEPS) + tuple((at_, old) for _, at_, old, _ in SPINS):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact park loop required at {address:#x}')


def _record(label, site_id):
    copies = ''.join(f' mov eax,[{address:#x}]\n mov [{PARK + 4 * (n + 1):#x}],eax\n' for n, (_, address) in enumerate(FIELDS))
    return f''' pushfd
 cmp dword ptr [{PARK:#x}],0
 jne {label}_recorded
 push eax
{copies} mov dword ptr [{PARK:#x}],{site_id}
 pop eax
{label}_recorded:
 popfd
'''


def source():
    text = ''
    for site_id, head, _ in SLEEPS:
        text += f'site{site_id}:\n' + _record(f'site{site_id}', site_id) + f' push 1000\n jmp {head + 5:#x}\n'
    for site_id, _, _, _ in SPINS:
        text += f'site{site_id}:\n popfd\n' + _record(f'site{site_id}', site_id) + f'site{site_id}_spin:\n pause\n jmp site{site_id}_spin\n'
    names = ','.join(f'site{i}' for i in sorted(SITES))
    return f'''.intel_syntax noprefix
.section .text,"ax"
.global {names}
{text}'''


def build(address):
    machine, labels = emitter.assemble(source(), address, 'site1')
    if len(machine) > hotfix.PAGE:
        raise ValueError('Bounded park diagnostics page exceeded')
    return machine + bytes(hotfix.PAGE - len(machine)), labels


def plan(raw):
    verify(raw)
    machine, labels = build(hotfix.next_page_address(raw))
    patches = [(head, b'\xe9' + hotfix.rel32(head, labels[f'site{i}'])) for i, head, _ in SLEEPS]
    patches += [(at, b'\xe9' + hotfix.rel32(at, labels[f'site{i}']) + b'\x90' * (len(old) - 5)) for i, at, old, _ in SPINS]
    return machine, patches


def _append(raw):
    machine, patches = plan(raw)
    return hotfix.append_page(raw, machine, patches)


# Literal constants (the launcher has no assembler); verified against the layer in the tests.
HOOK_SPANS = tuple((head, 5) for head in (0x15f4cd9, 0x15f0674, 0x15f6bfd, 0x15f39a8, 0x15f8632, 0x15e3c95, 0x15e460a, 0x15a0741,
                                          0x15cb7fa, 0x15dd7fa, 0x161a7ef)) + ((0x15ee0e8, 7), (0x15ee14b, 9))
