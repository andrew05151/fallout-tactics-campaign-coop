"""Alpha 3.1: link original authored special-encounter support (mode-3 first visit, mode-1 revisit)
onto the frozen Alpha 3 image.

Alpha 3 only admits original landscapes.  The authored variants of the capture, admission and
return-guard code already exist (``campaign_encounter_capture.code(authored=True, authored_revisits=True)``,
``campaign_encounter_admission.selectors(authored=True, authored_revisits=True)``,
``campaign_authored_encounter_admission.return_modes``).  Those were only ever composed on an older image
chain.  This overlay appends the same code as new tail pages (merged with the warm Bunker marker
recognizer) and re-routes the existing hook sites from the landscape labels, directly or through the
thin cold-map wrapper pages, to the new labels.  Landscape and warm Bunker selections keep their exact
behavior: the authored path accepts only exact authored mission or cache names; everything else falls
back to the previous logic.

Nothing here has native evidence yet: see poc/alpha31-goal10/ACTIVE_GOAL10_RECOVERY.md.
"""
from functools import lru_cache
import struct

from tools import campaign_authored_encounter_admission as authored
from tools import campaign_encounter_admission as admission
from tools import campaign_encounter_capture as capture
from tools import campaign_pe_layout as layout
from tools.campaign_session_lifecycle import offset

PAGE = 4096
SITES = ((23123266, 10),
    (23123697, 5),
    (22757692, 10),
    (22757717, 10),
    (22758737, 5),
    (22758696, 10),
    (22982920, 7),
    (23244848, 5),
    (13632760, 5),
    (23244864, 5),
    (23244886, 5),
    (23244913, 5),
    (12779595, 5),
    (12779945, 5),
    (12779973, 5),
    (12780009, 5),
    (22877666, 5),
    (22880605, 5),
    (22884618, 5),
    (23244941, 5),
    (23236770, 5),
    (22933504, 5),
    (13632056, 5),
    (13632115, 5),
    (13632174, 5),
    (13632226, 5),
    (13632344, 5),
    (13632779, 5),
    (13632831, 5),
    (22884353, 5),
    (23163815, 10),
    (23164362, 10),
    (23165442, 6),
    (23167034, 6),
    (23171578, 10))
# Cold-map wrapper pages whose fallthrough JMPs target the landscape admission labels.
WRAPPER_PAGES = (0x1629000, 0x162b000)
WARM_PAGE = 0x1626000          # warm Bunker copy of the capture code in the frozen image
SKIPPED = ('guest_destination', 'host_destination')   # stay on the landscape page, as in the original authored overlay
# Hook sites that already had a different jump layout in Alpha 3 (site -> actual first jump address).
SITE_OVERRIDE = {0x15df801: 0x15df800}


def _jump_target(raw, site):
    at = offset(raw, site, 5)
    if raw[at] != 0xe9:
        raise ValueError(f'JMP expected at {site:#x}')
    return site + 5 + struct.unpack_from('<i', raw, at + 1)[0]


def _rel(site, target):
    return struct.pack('<i', target - site - 5)


def _find_wrapper_jumps(raw, old_target):
    found = []
    for page in WRAPPER_PAGES:
        base = offset(raw, page, PAGE)
        for i in range(PAGE - 4):
            if raw[base + i] == 0xe9 and page + i + 5 + struct.unpack_from('<i', raw, base + i + 1)[0] == old_target:
                found.append(page + i)
    return found


@lru_cache(maxsize=4)
def build(address):
    """Return (machine, labels) for the combined authored page set at ``address``."""
    capture_code, capture_labels = capture.code(authored=True, authored_revisits=True, warm_bunker=True,
                                                address=address)
    guards_at = (address + len(capture_code) + 15) & ~15
    guards, guard_labels = authored.return_modes(authored_revisits=True, address=guards_at)
    admission_at = (guards_at + len(guards) + 15) & ~15
    selectors, selector_labels = admission.selectors(authored=True, authored_revisits=True, address=admission_at)
    machine = bytearray(capture_code)
    machine += bytes(guards_at - address - len(capture_code)) + guards
    machine += bytes(admission_at - address - len(machine)) + selectors
    pages = (len(machine) + PAGE - 1) // PAGE
    machine += bytes(pages * PAGE - len(machine))
    return bytes(machine), dict(capture=capture_labels, guards=guard_labels, selectors=selector_labels)


def plan(raw):
    """Every byte patch the overlay makes, as (address, new bytes, description), after verifying each predecessor."""
    meta = layout.inspect(raw)
    address = 0x400000 + meta['size_of_image']
    machine, labels = build(address)
    _, landscape_capture = capture.code()
    _, warm_capture = capture.code(warm_bunker=True, address=WARM_PAGE)
    _, landscape_selectors = admission.selectors()
    patches = []
    warm_sites = ('map_selection', 'ack_destination', 'resume_path')
    for label, site, original in capture.HOOKS:
        width = len(bytes.fromhex(original))
        expected = (warm_capture if label in warm_sites else landscape_capture)[label]
        if _jump_target(raw, site) != expected:
            raise ValueError(f'Exact Alpha 3 capture route required at {site:#x} ({label})')
        patches.append((site, b'\xe9' + _rel(site, labels['capture'][label]) + b'\x90' * (width - 5), 'capture:' + label))
    for label, site, original in admission.SELECTOR_HOOKS:
        if label in SKIPPED:
            continue
        old = landscape_selectors[label]
        width = len(bytes.fromhex(original))
        first = SITE_OVERRIDE.get(site, site)
        direct = _jump_target(raw, first)
        if direct == old:
            patches.append((first, b'\xe9' + _rel(first, labels['selectors'][label]), 'admission:' + label))
            continue
        # The hook already enters a cold-map wrapper page whose single fallthrough JMP reaches the landscape label.
        jumps = _find_wrapper_jumps(raw, old)
        if len(jumps) != 1:
            raise ValueError(f'Exact cold-map wrapper fallthrough required for {label}: {len(jumps)}')
        site = jumps[0]
        patches.append((site, b'\xe9' + _rel(site, labels['selectors'][label]), 'wrapper:' + label))
    for label, site, original, *_ in authored.REVISIT_RETURN_MODE_ROUTES:
        expected = bytes.fromhex(original)
        at = offset(raw, site, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact native encounter return mode guard required at {site:#x}')
        patches.append((site, b'\xe9' + _rel(site, labels['guards'][label]) + b'\x90' * (len(expected) - 5), 'guard:' + label))
    return machine, patches


def _check_data(raw):
    for start, size in ((admission.AUTHORED_LOBBY_CODE, admission.AUTHORED_SAVED_PATH + 64 - admission.AUTHORED_LOBBY_CODE),
                        (capture.EXPECTED_MODE, 4)):
        at = offset(raw, start, size)
        if raw[at:at + size] != bytes(size):
            raise ValueError('Original unused authored data required at %#x' % start)


def hook_spans(raw=None):
    """Loaded-image verification spans (address, width) for every patched hook site.

    Static so the installed launcher can check them without the native build toolchain; the build-time
    test asserts this table equals the sites planned for the exact curtain predecessor.
    """
    return SITES


def _append(raw):
    machine, patches = plan(raw)
    _check_data(raw)
    meta = layout.inspect(raw)
    tail = meta['sections'][-1]
    address = 0x400000 + meta['size_of_image']
    if (tail['flags'] != 0x60000020 or tail['raw'] + tail['raw_size'] != len(raw)
            or tail['raw_size'] != tail['virtual_size']
            or 0x400000 + tail['rva'] + tail['virtual_size'] != address):
        raise ValueError('Contiguous native code tail required')
    out = bytearray(raw)
    for site, data, _ in patches:
        at = offset(raw, site, len(data))
        out[at:at + len(data)] = data
    out += machine
    for field in (8, 16):
        struct.pack_into('<I', out, tail['header'] + field, tail['raw_size'] + len(machine))
    optional = struct.unpack_from('<I', raw, 60)[0] + 24
    for field in (4, 56):
        value, = struct.unpack_from('<I', out, optional + field)
        struct.pack_into('<I', out, optional + field, value + len(machine))
    result = bytes(out)
    layout.inspect(result)
    return result
