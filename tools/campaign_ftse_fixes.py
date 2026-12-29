"""Alpha 04 Track A Milestone 3: selected combat and perk corrections of the original engine, restored in place.

These byte changes are those the FTSE project (https://github.com/melindil/FTSE, MIT License, Copyright (c) 2018 melindil; the licence
text ships as ``LICENSE-FTSE.txt``) publishes for defects of the stock ``BOS.exe``.  Every site, the stock bytes it replaces and the
defect were checked here against the stock disassembly; only corrections that restore the behaviour the game's own data describes are
taken, and none touches the world, saves, replication or the co-op layers (no hook span of any other layer overlaps them).  All are
deterministic functions of simulation state, so both games compute the same result.  Applied in place: no page is appended.

* ``sniper``      ``0x8a6c4c`` ``Luck`` -> ``luck``.  The Sniper hit-roll code asked for the stat ``"Luck"``; the stat lookup (``0x610120``)
                  is case-sensitive over lower-case names, found nothing and returned 0.
* ``crittables``  ``0x61c713`` ``add esi,9`` -> ``add esi,1``.  The critical-effect picker walks a row of nine percentages; the stock
                  stride of 9 jumped to the next *row* instead of the next column, so the body location never mattered.
* ``bonushth``    ``0x61300f`` ``fild [P+0x151]`` -> ``[P+0x155]``.  The melee damage multiplier ``1 + 0.15 * rank`` read the rank of the
                  neighbouring perk slot instead of Bonus HtH Damage.
* ``radres``/``poisonres``  ``0x57b544``/``0x57bd5b``.  The resistance was divided by 100 with integer arithmetic, so any resistance
                  below 100 gave 0 and reduced nothing; it now scales the damage proportionally (100 or more still gives full immunity).
* ``critinjury``  ``0x61cb84``.  The random injury location was clamped to 1..8 after a modulo that gave 0..7: 0 became 1 and the eighth
                  location never occurred.  It is now ``(r & 7) + 1``.
* ``teamplayer``  eight sites.  Team Player and Loner each began with ``xor al,al`` and so ignored the teammate scan; the periodic
                  actor update now records whether a same-team actor is nearby and uses it (the two perks stay exclusive).  The
                  seventh FTSE byte change IS taken (two sites, ``0x571f9e`` and ``0x569146``): the actor's serialised perk flags
                  (``Loner``, ``Leader``, ``Team`` at ``[actor+0xf44..0xf46]``, registered at ``0x571f9d``) used the literal ``"Team"`` that is
                  also the actor's own ``Team`` property.  Native evidence (Wine, M3 build, a Mission 6 world with Elliot and Felix_Captor):
                  without the rename an in-game save holds two ``Team`` properties in those actors' tables, which the Host's strict ownership
                  parser refuses (``Duplicate property 'Team'``, so the save cannot be Loaded in co-op); with it the same save is accepted.
                  The registration now names the flag ``TeamBonus``, a ten-byte string placed in the alignment padding after the ``ret`` at
                  ``0x569145`` (the string is read through the same pointer when the actor is saved and loaded).
* ``nightperson`` three sites.  Night Person is re-evaluated only at stock events, so it stayed on or off across the day; the periodic
                  actor update now first calls the same condition routine (``0x56f040``).  FTSE additionally removes the "unchanged"
                  early exit of that routine (``0x56f1f3``); that is not taken, because the cache it compares is refreshed when the
                  bit flips, so the early exit stays correct and the stat recompute does not run for every actor every ten seconds.

Not taken, by decision: ``enccolor`` (a cosmetic pin of the random-encounter palette, no defect established) and ``tagname`` (placement
would stop blanking actor tags, changing mission script behaviour across the validated campaign without a player-visible defect).
"""
from tools.campaign_session_lifecycle import offset

FIXES = (
    ('sniper', (
        (0x8a6c4c, '4c', '6c'),
    )),
    ('crittables', (
        (0x61c713, '09', '01'),
    )),
    ('bonushth', (
        (0x61300f, '51', '55'),
    )),
    ('radres', (
        (0x57b544, '8b8eb20c0000b81f85eb51f7e9c1fa058bc2c1e81f03d08954240cdb44240cd84c2468d86c2468d95c240c',
         '83beb20c0000647c08d90594d57f00eb14db86b20c0000d80d30078000d84c2468d86c2468d95c240c9090'),
    )),
    ('poisonres', (
        (0x57bd5b, '8b8eb60c0000b81f85eb51f7e9c1fa058bc2c1e81f03d08954240cdb44240cd84c2444d86c2444d95c240c',
         '83beb60c0000647c08d90594d57f00eb14db86b60c0000d80d30078000d84c2444d86c2444d95c240c9090'),
    )),
    ('critinjury', (
        (0x61cb84, '81e1ff7f000081e10700008079054983c9f841', '83e10741909090909090909090909090909090'),
    )),
    ('teamplayer', (
        (0x57cbb5, '88', '89'),
        (0x57ce4c, '66397cc806', 'e9b0020000'),
        (0x57ced8, '399ed20e0000747932c0', 'e9540a000090747b9090'),
        (0x57cf59, '399ed60e0000747932c0', 'eb7f399ed60e00007477'),
        (0x57d101, '909090909090909090909090909090', 'c64424140166397cc806e941fdffff'),
        (0x57d931, '909090909090909090909090909090', '8a442414399ed20e0000e99ef5ffff'),
        (0x571f9e, '28008a00', '46915600'),                           # push "Team" -> push "TeamBonus" (the perk-flag registration only)
        (0x569146, '90909090909090909090', '5465616d426f6e757300'),   # "TeamBonus\0" in padding
    )),
    ('nightperson', (
        (0x57cbab, '5355568bf1', 'e911120000'),
        (0x57ddc1, '9090909090909090909090909090', '535556518bf1e87412ffff59eb34'),
        (0x57de03, '9090909090', 'e9a8edffff'),
    )),
)
EDITS = tuple((address, bytes.fromhex(old), bytes.fromhex(new)) for _, rows in FIXES for address, old, new in rows)


def verify(raw):
    for address, old, new in EDITS:
        assert len(old) == len(new), hex(address)
        at = offset(raw, address, len(old))
        if raw[at:at + len(old)] != old:
            raise ValueError(f'Exact stock combat bytes required at {address:#x}')


def plan(raw):
    verify(raw)
    return [(address, new) for address, _, new in EDITS]


def _append(raw):
    out = bytearray(raw)
    for address, data in plan(raw):
        at = offset(raw, address, len(data))
        out[at:at + len(data)] = data
    return bytes(out)


HOOK_SPANS = tuple((address, len(old)) for address, old, _ in EDITS)
