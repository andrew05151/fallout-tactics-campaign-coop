"""Release V1: the waiting banner no longer lets only four pictures a second through.

While a co-op game waits, the loading-curtain page's frame routine (``0x16320d2``) draws the screen only when 250 ms have passed since its
last picture, and SKIPS every other screen refresh in between: with any banner up, the whole game showed 4 pictures a second.  The limit is
the only one in added code that hides frames (the loading curtain, the ending, popup and message reports keep their own unrelated
intervals).  It becomes 16 ms (about 60 pictures a second).  Display only: nothing in the simulation or on the wire changes.  Four bytes in
place (``0x16320e5``, the immediate of ``cmp edx,250``), no page.
"""
from tools.campaign_session_lifecycle import offset

SITE = 0x16320e5
OLD_MS, NEW_MS = 250, 16
OLD, NEW = OLD_MS.to_bytes(4, 'little'), NEW_MS.to_bytes(4, 'little')
PAGES = 0
HOOK_SPANS = ((SITE, len(OLD)),)
# GetTickCount - last picture ; cmp edx,<limit> ; jb skip ; mov [last],eax
CONTEXT_BYTES = {0x16320db: bytes.fromhex('89c22b15a4005401' '81fa'), SITE + 4: bytes.fromhex('7256a3a4005401')}


def verify(raw):
    for address, expected in ((SITE, OLD), *CONTEXT_BYTES.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact waiting banner picture limit required at {address:#x}')


def _append(raw):
    verify(raw)
    at = offset(raw, SITE, len(OLD))
    return raw[:at] + NEW + raw[at + len(OLD):]
