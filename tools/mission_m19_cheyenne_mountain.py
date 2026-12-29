"""Mission 24 (M19 Cheyenne Mountain): pinned script facts, forced speech and authoring corrections.

Plain data only (imports ``mission_fix_rows`` at most): ``mission_story_quests`` builds the ``Script`` rows from ``SCRIPTS``, the story
speech layer reads ``SPEECH`` (every authored forced-speech pair of the original map; the tests compare them with the original file)
and the two authoring engines merge ``FIXES`` into their own tables through ``mission_m1620_rows`` (nothing here is applied by this
file).  ``FIXES`` is {stem: {engine: {table name: rows}}} with the engines ``'m1015'`` (``mission_m1015_fixes``) and
``'authoring'`` (``mission_authoring_fixes``) and the table names and row shapes of those modules (see ``poc/missions16-20/FOUNDATION.md``
section "Correction interface").  Unofficial Patch ledger rows of this mission: UP-19a (quartermaster stock), UP-19b (robots outside the map), UR-19b.  Written by the M19 stream (``poc/missions16-20/M19_CHEYENNE_MOUNTAIN.md``).

Example (UP-19a, a quartermaster list the original never adds; the new action goes beside an action the trigger already holds):
    FIXES = {'mission24': {'m1015': {'APPENDED': (('<trigger name>', ('Add items to QuarterMaster list', (('Tagname', 4, rows.text('mission24')), rows.END)),
                                                   ('<an action the trigger holds>', (('<key>', rows.text('<raw>')),))),)}}}
Example (UP-19b, an entity position; same ``FIELD_VALUES`` table, key the position property)
"""
from tools import mission_fix_rows as rows        # noqa: F401  (text, END, tagged, change)
from tools import mission_chain_rows as chain     # stream C's rows of the direct mission change (stdlib only)

# --- who asks "Player 1" in the original script (trigger numbers are those of the report) -----------------------------------------------
# The party shares team ``BOS`` (team 1; its only other controller, ``B_Paladin``, owns no unit).  Presence in a zone is asked of the whole
# party by the authors' own idiom ``Quantity - Team <host team> ... at <zone>`` (``mission_story_quests.PARTY_PRESENCE``): "in zone" is
# either player, "not in zone" is both players, so one player inside and the other outside cannot make a Preserve pair flap, and the
# non-repeating traps fire once for the party.  The three zone-less quantities are asked the same way by ``AUTHORING_ROWS`` below.
PARTY_PRESENCE = tuple((name, 'BOS') for name in (
    'EVENT - Player in Tur_D, arm turret',                          # [9]  Preserve pair with [10]
    'EVENT - Player out of Tur_D, disarm turret',                   # [10]
    'EVENT - Player in Tur_H, arm turret',                          # [12] Preserve pair with [13]
    'EVENT - Player out of Tur_H, disarm turret',                   # [13]
    'EVENT - player in backdoor_zone, open bunker back door',       # [17] Preserve pair with [18]
    'EVENT - player NOT in backdoor_zone, close bunker back-door',  # [18]
    'EVENT - Player enters scu_trap at C',                          # [20] one-shot traps
    'EVENT - Player enters scu_trap_upper',                         # [21]
    'EVENT - Player enters scu_trap-3_lower at C',                  # [22]
    'EVENT - Player enters Scu_Gen-H_trap',                         # [23]
    'EVENT - Player enters Scu_backdoor_trap',                      # [24]
    'EVENT - Player enters ambush_B at B',                          # [26]
    'EVENT - Player in Tur_H, set ambush as visable',               # [27] Preserve
    'EVENT - Player/s near second bridge',                          # [36] fleeing humanoid
))

SCRIPTS = {
    'mission24': dict(
        awards={
            'EVENT - nuke detonated, all BOS alive - EXP': 45950,
            'MISSION_SUCESS - nuke detonated - EXP': 183800,
        },
        exits=(),
        party_presence=PARTY_PRESENCE,
        views=('FAILURE - vehicle destroyed',)),      # the lost Nuke is shown to the Guest too (``Center View`` names Player 1)
}

SPEECH = {
    'mission24': (),
}


def _team(quantity, has):
    """``Quantity - Team BOS`` for a zone-less ``Quantity - Player`` (Player 1): the same ``has`` and ``type`` byte for byte."""
    return ('Quantity - Team', (('Team', 9, rows.text('BOS')), ('has', 18, has), ('type', 20, quantity), rows.END))


ANY = b'\x01\x00\x00\x00\x00'            # has "> 0"
NONE = b'\x02\x00\x00\x00\x00'           # has "== 0"
ALIVE = rows.text('Alive') + rows.text('awareness')
DEATHS = rows.text('Deaths') + rows.text('smallGuns')

# (trigger, operation, key, shipped raw, replacement): ``mission_authoring_fixes.REPLACED_CONDITIONS``.  The shipped condition asked Player 1
# alone, so a Guest's soldiers neither died nor lived for the script:
#   [4]  no soldier died (the 45,950 XP bonus): Deaths == 0 for the whole party;
#   [7]  success needs a living soldier (``Alive > 0``): any soldier of the party;
#   [35] -100 reputation if a soldier died: Deaths > 0 for the whole party.  Team ``Deaths`` is the authors' own query (mission22 asks it of
#        the Robots).  One trigger each, so nothing fires twice and the chain stream's rows for [7] and [4] apply to the same record.
AUTHORING_ROWS = (
    ('EVENT - nuke detonated, all BOS alive - EXP', 'Quantity - Player', 'Player', b'\x01\x01', _team(DEATHS, NONE)),
    ('MISSION_SUCESS - nuke detonated - EXP', 'Quantity - Player', 'Player', b'\x01\x01', _team(ALIVE, ANY)),
    ('LOSE REPUTATION - Any BOS dudes dead', 'Quantity - Player', 'Player', b'\x01\x01', _team(DEATHS, ANY)),
)

# UP-19a (``build_data.js``): completing the mission is meant to stock the quartermaster's ``mission24`` list (pulse grenades, 2mm EC,
# .50 cal; written in ``Mis-Main_0.bos``); no trigger ever names it.  Bunker Epsilon adds the three earlier lists the same way.
QUARTERMASTER = ('CVAR_M24_COMPLETE', ('Add items to QuarterMaster list', (('Tagname', 4, rows.text('mission24')), rows.END)),
                 ('Set Variable', (('Campaign', b'\x01'), ('Variable', rows.text('CVAR_M24_COMPLETE')), ('Value', rows.text('TRUE')))))

FIXES = {'mission24': {
    'm1015': {'REPLACED_ACTIONS': chain.FIXES['mission24']['m1015']['REPLACED_ACTIONS'],
              'APPENDED': chain.FIXES['mission24']['m1015']['APPENDED'] + (QUARTERMASTER,)},
    'authoring': {'REPLACED_CONDITIONS': AUTHORING_ROWS},
}}
