"""A readable game that has admitted nothing yet.

A Guest Load may only change the campaign cache while the launcher can observe the game (otherwise a cancelled Load could never be given back), so tests of the Guest preparation
itself pass this observation.
"""


def quiet_game():
    return dict(episode=1, load=(0, 0, 0, bytes(16)), carrier=(0, 0, bytes(16)), receipts=(), stable=True)
