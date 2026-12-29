"""Alpha 5 Checkpoint 3 (SE): the native recognizer admits the optional special encounters whose co-op adaptation is verified.

Since Alpha 3.1 the authored-encounter recognizer (``campaign_encounter_capture`` ``authored_mission`` / ``authored_cache``, shared
by the mode-3 first visit and the mode-1 revisit through ``authored_string``) refuses Z13 and five originals the Host worker could
not adapt, so the world map answers "This destination is unavailable for the current co-op transition":

* Z13: no such encounter exists in the original game (the stock campaign ships Z01-Z12, Z14-Z27).  It stays refused.
* Z18, Z19, Z22, Z23, Z24: optional Easter-egg encounters; see ``poc/alpha5/ALPHA5_CP3_SE_FD_REPORT.md`` for each cause.  Z19, Z23 and Z24
  are admitted (their only obstacle was actors without a Player Index, adapted in the launcher's co-op copy); Z18 (its own team eight) and
  Z22 (both games fault while loading the adapted World) stay refused HERE.  Z22 was admitted later by ``campaign_special_z22`` (PO-22);
  Z13 and Z18 are the two that remain refused.  Z18 is still a legal discovered row of a campaign file
  (``campaign_checkpoint.SPECIAL_LOCATION_NAMES``) and only lacks a lobby alias base (``campaign_authored_aliases.CODES``).

The recognizer tests the map number in a chain of ``cmp eax,N`` / ``je authored_bad`` pairs (five bytes each, ``83 f8 NN 74 rel8``)
after the generic ``cmp eax,27 / ja`` range check.  This layer admits a special by turning the immediate of its pair into -1
(``83 f8 ff``), which no map number 1..27 can equal; nothing else changes, so both spellings, the revisit cache recognizer and
every other destination behave exactly as before.  The page belongs to the accepted authored-encounter overlay and is verified
by content (the literal pair bytes and their common refusal target), never by an image hash, so the layer composes with other
Checkpoint 3 layers.  The launcher has no assembler: addresses and bytes are literal constants, checked against the assembled
page in ``tests/test_alpha5_special_admit.py``.

``ADMITTED`` lists the codes whose native admission, shared adaptation and exits were observed on both games (see the report).
"""
from tools.campaign_session_lifecycle import offset

PAGE = 0x1633000                       # the authored-encounter capture page of campaign_authored_alpha31 on the curtain image
REFUSED_CHAIN = {                      # map number -> address of its ``cmp eax,N`` (83 f8 NN 74 rel8) pair in the page
    13: 0x16334f9, 18: 0x16334fe, 19: 0x1633503, 22: 0x1633508, 23: 0x163350d, 24: 0x1633512,
}
RANGE_CHECK = 0x16334f4                # cmp eax,27 ; ja authored_bad   (83 f8 1b 77 35)
RANGE_BYTES = bytes.fromhex('83f81b7735')
SUFFIX = 0x1633517                     # authored_suffix: shl ebx,8 ; or eax,ebx
SUFFIX_BYTES = bytes.fromhex('c1e30809d8')
BAD = 0x163352e                        # authored_bad: xor eax,eax
BAD_BYTES = bytes.fromhex('31c0')
ADMIT = bytes.fromhex('ff')            # the immediate of an admitted pair (-1)
ADMITTED = (19, 23, 24)                # natively verified on both games (Z19, Z23, Z24); Z18 and Z22 stay refused (see the report)
NEVER = (13,)                          # not an original encounter: the pair stays


def _pair(number):
    return bytes((0x83, 0xf8, number, 0x74))


def verify(raw):
    """The recognizer's exact accepted refusal chain (every pair as the overlay emits it), or ``ValueError``."""
    for address, expected in ((RANGE_CHECK, RANGE_BYTES), (SUFFIX, SUFFIX_BYTES), (BAD, BAD_BYTES)):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact authored recognizer context required at {address:#x}')
    for number, address in REFUSED_CHAIN.items():
        at = offset(raw, address, 5)
        if raw[at:at + 4] != _pair(number) or address + 5 + raw[at + 4] != BAD:
            raise ValueError(f'Exact authored recognizer refusal of map {number} required at {address:#x}')


def plan(raw):
    if ADMITTED != tuple(sorted(set(ADMITTED))) or set(ADMITTED) - set(REFUSED_CHAIN) or set(ADMITTED) & set(NEVER):
        raise ValueError('Admitted specials must be refused ones and never Z13')
    verify(raw)
    return [(REFUSED_CHAIN[number] + 2, ADMIT) for number in ADMITTED]


def _append(raw):
    out = bytearray(raw)
    for address, data in plan(raw):
        at = offset(raw, address, len(data))
        out[at:at + len(data)] = data
    return bytes(out)


HOOK_SPANS = tuple((REFUSED_CHAIN[number] + 2, 1) for number in ADMITTED)
