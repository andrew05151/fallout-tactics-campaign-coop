"""Alpha 5 Checkpoint 3 PO-27: the co-op Owner / Host / Guest assignment controls of the Recruits screen are drawn whole (patch only).

Symptom (owner, both games): the assignment controls this project adds to the original Recruits screen (the ``Owner: ...`` caption bar
and the ``Host`` and ``Guest`` buttons, ``campaign_recruits_assignment_ui``) were clipped: the lower half of each bar and its label
text were cut off at the bottom, and the Host and Guest bars were cut off at the right as well.

Root cause (proved natively on Wine, report ``ALPHA5_CP3_RU_REPORT.md``).  The three controls are native ``WButton`` objects built by the
stock constructor ``0x65bcb0``.  Its last argument is the button STYLE, and the style decides the face art, the LED art and the label
rectangle:

* style 0, ``gui/btn/big``: face art 240 x 40, LED 43 x 35, label rectangle (57,2)-(227,39);
* style 1, ``gui/btn/med``: face art 152 x 24, LED 27 x 22, label rectangle (32,1)-(146,21);
* style 2, ``gui/btn/small``: face art 125 x 24, LED 27 x 22, label rectangle (32,1)-(122,21)  (the stock Recruits DONE button: style 2,
  rectangle (650,555)-(775,579), read live from its widget at ``+0xc3``).

The assignment layer passed style 0 for all three controls but gave them the rectangles of a small button: 150 x 26 for Host and Guest and
320 x 26 for the caption.  The stock widget clips its art to its rectangle, so each bar showed the top 26 of 40 art lines (the bottom rim
and the lower half of the label text are missing) and only 150 of the 240 face columns.  Nothing was wrong with the position of the
rectangles.  Separately the caption bar's text rectangle is 170 pixels wide, so the longer status captions were cut ("Assignment unavailable"
showed as "ASSIGNMENT UNAI").

Change (patch only, no new page, image size unchanged; the loaded-image spans are the 16-byte constructor sequence, the three 16-byte
geometry records of the layer's button table and the three caption texts):

* the caption bar keeps style 0 (its text rectangle is 170 wide: ``Owner: Guest`` fits) and gets the whole art, 240 x 40 at (450,478);
* the three caption texts wider than the bar's text rectangle are shortened in place (``Unavailable``, ``Refused``, ``Stopped``);
* Host and Guest become style 1, the medium button the original game uses for this width, drawn whole at 152 x 24: Host at (450,524),
  Guest at (623,524) so that its right edge, 775, is the stock DONE button's.  The three bars end at y = 518, 548 and the stock DONE
  button starts at y = 555: nothing overlaps.

The style comes from the existing loop: the constructor loop counts ``EBX`` from 3 (the caption is the first table entry) down to 1, so
the style argument is ``EBX != 3``.  The 16 bytes ``mov [ebp+32],0 ; mov [ebp+36],0 ; push 0`` become ``xor eax,eax ; mov [ebp+32],eax ;
mov [ebp+36],eax ; cmp ebx,3 ; setne al ; push eax ; nop`` (EAX is dead there, the next instruction overwrites it; no flag is read).
Everything else is the accepted assignment layer: the delegates, the click handlers, the enable and caption logic, the Host-authoritative
protocol and every stock Recruits control.  The launcher reads no assembler.
"""
import struct

from tools.campaign_session_lifecycle import offset

CONSTRUCT = 0x15e50f8                       # the accepted constructor loop of the assignment controls (relocated page 0x15e5000)
CONSTRUCT_OLD = bytes.fromhex('c7452000000000' 'c7452400000000' '6a00')        # mov [ebp+32],0 ; mov [ebp+36],0 ; push 0 (the style)
CONSTRUCT_NEW = bytes.fromhex('31c0' '894520' '894524' '83fb03' '0f95c0' '50' '90')   # xor eax,eax ; mov [ebp+32],eax ; mov [ebp+36],eax ;
#                                                                                    cmp ebx,3 ; setne al ; push eax ; nop
assert len(CONSTRUCT_OLD) == len(CONSTRUCT_NEW) == 16
CONTEXT = {
    0x15e50d8: bytes.fromhex('143b0eff6a00ff77048d45045089f1e8043feffe' '8b470c894518' '8b471089451c'),     # the string and delegate calls, the x and y reads
    0x15e5108: bytes.fromhex('8d450050' '8d450450' '8d451850' '56' '8b4d28' 'e8936b07ff' '894528'),         # lea eax,[ebp] ... push esi ; mov ecx,[ebp+40] ; call 0x65bcb0
}
TABLE = 0x15e55c4                          # three entries of seven dwords: text, click, field, x, y, width, height
ENTRY = 28
# (field word, old (x, y, w, h), new (x, y, w, h)): caption bar, Host, Guest
GEOMETRY = ((16, (450, 480, 320, 26), (450, 478, 240, 40)),
            (8, (450, 516, 150, 26), (450, 524, 152, 24)),
            (12, (620, 516, 150, 26), (623, 524, 152, 24)))
# The caption texts that do not fit the caption bar's 170-pixel text rectangle (about 14 capitals of the label font; native proof: "Assignment
# unavailable" shows as "ASSIGNMENT UNAI").  Same extent (text, NUL, zero padding), so no instruction or neighbouring string moves.
TEXTS = ((0x15e5618, 'Assignment unavailable', 'Unavailable'),
         (0x15e5692, 'Assignment refused', 'Refused'),
         (0x15e56b8, 'Assignment stopped', 'Stopped'))


def blob(text):
    return (text + '\0').encode('ascii').ljust(2 * (len(text) + 1), b'\0')


HOOK_SPANS = ((CONSTRUCT, 16),) + tuple((TABLE + ENTRY * n + 12, 16) for n in range(3)) + tuple((address, len(blob(old))) for address, old, _ in TEXTS)


def verify(raw):
    """Prove by content the accepted assignment constructor and button table, and refuse an image that already holds this layer."""
    for address, expected in ((CONSTRUCT, CONSTRUCT_OLD), *CONTEXT.items()):
        at = offset(raw, address, len(expected))
        if raw[at:at + len(expected)] != expected:
            raise ValueError(f'Exact accepted assignment-control constructor required at {address:#x}')
    for address, old, _ in TEXTS:
        at = offset(raw, address, len(blob(old)))
        if raw[at:at + len(blob(old))] != blob(old):
            raise ValueError(f'Exact accepted caption text required at {address:#x}')
    for n, (field, old, _) in enumerate(GEOMETRY):
        at = offset(raw, TABLE + ENTRY * n + 8, 20)
        if struct.unpack_from('<5I', raw, at) != (field, *old):
            raise ValueError(f'Exact accepted assignment-control geometry required in table entry {n}')


def plan(raw):
    verify(raw)
    return ([(CONSTRUCT, CONSTRUCT_NEW)] + [(TABLE + ENTRY * n + 12, struct.pack('<4I', *new)) for n, (_, _, new) in enumerate(GEOMETRY)]
            + [(address, blob(new).ljust(len(blob(old)), b'\0')) for address, old, new in TEXTS])


def _append(raw):
    out = bytearray(raw)
    for address, data in plan(raw):
        at = offset(raw, address, len(data))
        out[at:at + len(data)] = data
    return bytes(out)
