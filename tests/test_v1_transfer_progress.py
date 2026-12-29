"""Release V1 ``campaign_transfer_progress``: the two live Guest limit sites and the two raised limits."""
import struct
import unittest

from tests import layer_base
from tools import campaign_transfer_progress as layer
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = layer_base.release_v1_images('campaign_transfer_progress')
BOUND_AT = 1000000
BACK = 0x15be752                              # any code address of the image, used as a return exit
# name, transfer state, last seen count, received count, age of the bind (ms), times out before, times out after
CASES = (
    ('moving at 30 s', 2, 4096, 8192, 30000, False, False),
    ('moving, 145 s old', 2, 1700000, 1701024, 145000, True, False),
    ('stalled 119.999 s', 2, 8192, 8192, 119999, False, False),
    ('stalled 120 s', 2, 8192, 8192, 120000, True, True),
    ('only the offer, 121 s', 1, 0, 0, 121000, True, True),
    ('first data after 121 s', 2, 0, 1024, 121000, True, False),
)


def case(site, state, last, received, age):
    return f''' mov dword ptr [{layer.TRANSFER:#x}],{state}
 mov dword ptr [{layer.LAST:#x}],{last}
 mov dword ptr [{layer.RECEIVED:#x}],{received}
 mov dword ptr [{layer.J + 212:#x}],{BOUND_AT}
 mov eax,{BOUND_AT + age}
 jmp {site:#x}'''


CURTAIN_FAILS, CURTAIN_GOES_ON = 0x163259d, 0x16325bb
NOW_AT, SENDS = 0xd2c69c, 0x15b0000 - 4          # test words: the stub clock's time; the stub send's counter
LOBBY_LOOK, CARD_DONE = 0x16d08c1, layer.LOBBY_CLOCK + 4        # the card's look at its clock, and its "raised once" word


def word(value):
    return struct.pack('<I', value)


def curtain(now, *, delivery=2, role=None, received=None, acked=None, raised=None, progress=None, lobby=None):
    """One evaluation of an up, not yet failed curtain at time ``now``; words not named keep their value from the case before."""
    text = [f' mov dword ptr [{layer.TRANSFER:#x}],{delivery}']
    for value, at in ((role, layer.TRANSFER + 4), (received, layer.RECEIVED), (acked, layer.ACKED), (raised, layer.RAISE_AT),
                      (progress, layer.PROGRESS_AT), (lobby, layer.LOBBY_CLOCK)):
        if value is not None:
            text.append(f' mov dword ptr [{at:#x}],{value}')
    if raised is not None:                                              # a new curtain: its step clock starts with it
        text.append(f' mov dword ptr [{layer.STEP_AT:#x}],{raised}\n mov dword ptr [{layer.SEEN:#x}],0')
    return '\n'.join(text) + f'\n mov eax,{now}\n jmp {layer.STEP_SITE:#x}'


def run_curtain(raw, cases):
    record = [f' mov eax,[{layer.PROGRESS_AT:#x}]', f' mov eax,[{layer.LOBBY_CLOCK:#x}]']
    return layer_base.imgemu.run(raw, cases, {'fail': CURTAIN_FAILS, 'up': CURTAIN_GOES_ON}, record)


def timeout_target(raw, site):
    at = offset(raw, site + 11, 6)
    assert raw[at:at + 2] == b'\x0f\x83'                            # jae <timed out>
    return site + 17 + struct.unpack_from('<i', raw, at + 2)[0]


class TransferProgressTest(unittest.TestCase):
    def test_both_guest_sites_now_measure_time_without_progress(self):
        for site in layer.SITES:
            exits = {'timeout': timeout_target(BEFORE, site), 'go on': site + 17}
            cases = [case(site, *c[1:5]) for c in CASES]
            record = [f' mov eax,[{layer.J + 212:#x}]']
            before = layer_base.imgemu.run(BEFORE, cases, exits, record)
            after = layer_base.imgemu.run(AFTER, cases, exits, record)
            for c, old, new in zip(CASES, before, after):
                with self.subTest(site=hex(site), case=c[0]):
                    self.assertEqual((old['exit'] == 'timeout', new['exit'] == 'timeout'), c[5:7])
                    moved = c[1] == 2 and c[2] != c[3]
                    self.assertEqual(new['values'][0], BOUND_AT + c[4] if moved else BOUND_AT)
                    self.assertEqual(new['stack'], 0)

    def test_a_slow_transfer_keeps_the_curtain_and_a_stalled_one_ends_it(self):
        for role, count, other in ((2, 'received', 'acked'), (1, 'acked', 'received')):      # Guest; Host
            with self.subTest(role=role):
                # data every 100 s for 900 s, then nothing
                cases = [curtain(1000, role=role, raised=1000, progress=0, lobby=0, **{count: 0, other: 0})]
                cases += [curtain(1000 + t * 100000, **{count: t * 4096}) for t in range(1, 10)]
                cases += [curtain(901000 + 300000), curtain(901000 + 300001)]
                done = run_curtain(AFTER, cases)
                self.assertEqual([d['exit'] for d in done], ['up'] * 11 + ['fail'])
                self.assertEqual(done[-1]['values'][0], 901000)
                # the old curtain ends the same transfer at 360 s whatever arrives
                self.assertIn('fail', [d['exit'] for d in run_curtain(BEFORE, cases[:6])])

    def test_the_host_counts_only_what_the_guest_reports(self):
        cases = [curtain(1000, role=1, raised=1000, progress=0, lobby=0, acked=0, received=0),
                 curtain(200000, received=500000), curtain(301000, received=900000), curtain(361001, received=900001)]
        done = run_curtain(AFTER, cases)
        self.assertEqual([d['values'][0] for d in done], [0] * 4)
        self.assertEqual(done[-1]['exit'], 'fail')

    def test_without_a_transfer_the_curtain_ends_as_before(self):
        for delivery in (0, 1, 3, 4, 5):
            with self.subTest(delivery=delivery):
                done = run_curtain(AFTER, [curtain(1000, delivery=delivery, role=2, raised=1000, progress=0, received=4096),
                                           curtain(301000, delivery=delivery, received=8192), curtain(301001, delivery=delivery)])
                self.assertEqual([d['exit'] for d in done], ['up', 'up', 'fail'])
        # a progress time left by an earlier curtain does not shorten or lengthen this one
        done = run_curtain(AFTER, [curtain(1000000, delivery=0, raised=1000000, progress=500000),
                                   curtain(1300000, delivery=0), curtain(1360001, delivery=0)])
        self.assertEqual([d['exit'] for d in done], ['up', 'up', 'fail'])

    def test_the_hosts_leave_card_clock_counts_from_the_last_report(self):
        done = run_curtain(AFTER, [curtain(1000, role=1, raised=1000, progress=0, lobby=2001, acked=0),
                                   curtain(50000, acked=4096), curtain(60000),
                                   curtain(70000, lobby=0, acked=8192)])
        self.assertEqual([d['values'][1] for d in done], [2001, 50000, 50000, 0])

    def test_the_leave_cards_clock_is_never_ahead_of_the_time(self):
        """The card's own look at its clock (``campaign_seamless_load``, ``J`` = 8) at the very count at which the clock was set: on
        Windows the count stands still for 10-16 ms, so that is the next pass or two (Astra finding 9)."""
        def look(now):
            return (f' mov dword ptr [{layer.TICK:#x}],offset clock\n mov dword ptr [{NOW_AT:#x}],{now}\n'
                    f' mov dword ptr [{layer.J:#x}],8\n mov eax,{LOBBY_LOOK:#x}\n call eax\n')

        def refresh(now):                                   # a report has arrived: the curtain's step routine moves the clock
            return curtain(now, role=1, acked=4096, progress=0, raised=1000)

        def fresh(clock):
            return (f' mov dword ptr [{layer.LOBBY_CLOCK:#x}],{clock}\n mov dword ptr [{CARD_DONE:#x}],0\n'
                    f' mov dword ptr [{layer.CURTAIN + 0x40:#x}],1\n')

        record = [f' mov eax,[{layer.LOBBY_CLOCK:#x}]', f' mov eax,[{CARD_DONE:#x}]']
        def play(raw, *cases):
            done = layer_base.imgemu.run(raw, list(cases), {'fail': CURTAIN_FAILS, 'up': CURTAIN_GOES_ON}, record,
                                         helpers=f'clock: mov eax,dword ptr ds:[{NOW_AT:#x}]\n ret\n')
            return [tuple(d['values']) for d in done]

        # the card's first start, then the next pass at the same count, then 120 s later
        start = (fresh(0) + look(50000), look(50000), look(169999), look(170000))
        self.assertEqual(play(AFTER, *start), [(50000, 0), (50000, 0), (50000, 0), (50000, 1)])
        self.assertEqual(play(BEFORE, *start)[1], (50001, 1))                       # the card was raised at once
        # the refresh of a report, then the card's look at the same count
        self.assertEqual(play(AFTER, fresh(2000) + refresh(60000), look(60000), look(179999), look(180000)),
                         [(60000, 0), (60000, 0), (60000, 0), (60000, 1)])
        # a count of 0 is "not running": the start is simply made again, and a refresh goes one back
        self.assertEqual(play(AFTER, fresh(0) + look(0), look(2)), [(0, 0), (2, 0)])
        self.assertEqual(play(AFTER, fresh(2000) + refresh(0), look(0)), [(0xffffffff, 0), (0xffffffff, 0)])

    def test_the_host_accepts_a_report_of_the_running_transfer_only(self):
        total = 4000000
        def frame(kind=6, delivery=2, length=layer.FRAME, nonce=7, size=total, count=12345):
            words = ((layer.T, kind), (layer.T + 4, 1), (layer.T + 8, 2), (layer.T + 12, 3), (layer.T + 16, nonce),
                     (layer.T + 44, size), (layer.T + 48, count), (layer.TRANSFER, delivery), (layer.TRANSFER + 240, length),
                     (layer.TRANSFER + 48, 1), (layer.TRANSFER + 52, 2), (layer.TRANSFER + 56, 3), (layer.TRANSFER + 60, 7),
                     (layer.TRANSFER + 68, total), (layer.ACKED, 0), (layer.REPORTS, 0))
            return ''.join(f' mov dword ptr [{at:#x}],{value}\n' for at, value in words) + f' push {BACK:#x}\n jmp 0x15be5cc'
        cases = (('report', frame(), 'back', 12345), ('other nonce', frame(nonce=8), 'refused', 0),
                 ('other size', frame(size=total + 1), 'refused', 0), ('more than the size', frame(count=total + 1), 'refused', 0),
                 ('not sending', frame(delivery=5), 'refused', 0), ('short frame', frame(length=115), 'refused', 0),
                 ('unknown type', frame(kind=7), 'refused', 0), ('acknowledgement', frame(kind=3), 'ack', 0),
                 ('hello', frame(kind=1), 'hello', 0))
        exits = {'back': BACK, 'refused': layer.REFUSED, 'ack': 0x15be5e6, 'hello': 0x15be677}
        done = layer_base.imgemu.run(AFTER, [c[1] for c in cases], exits, [f' mov eax,[{layer.ACKED:#x}]'])
        for (name, _, exit_, acked), result in zip(cases, done):
            with self.subTest(name):
                self.assertEqual((result['exit'], result['values'][0]), (exit_, acked))

    def test_the_guest_reports_every_two_seconds_while_data_arrives(self):
        def step(now, *, delivery=2, received=None):
            text = f' mov dword ptr [{layer.TICK:#x}],offset clock\n mov dword ptr [{NOW_AT:#x}],{now}\n'
            text += f' mov dword ptr [{layer.TRANSFER:#x}],{delivery}\n'
            if received is not None:
                text += f' mov dword ptr [{layer.RECEIVED:#x}],{received}\n'
            return text + f' jmp {layer.GUEST_IDLE_SITE:#x}'
        start = f' mov dword ptr [{layer.SENT:#x}],0\n mov dword ptr [{layer.SENT_AT:#x}],0\n mov dword ptr [{SENDS:#x}],0\n'
        cases = [start + step(10000, received=0), step(10020, received=1024), step(11000, received=2048), step(12020, received=3072),
                 step(14100), step(20000, delivery=3, received=9999)]
        record = [f' mov eax,[{SENDS:#x}]', f' mov eax,[{layer.T:#x}]', f' mov eax,[{layer.T + 48:#x}]', f' mov eax,[{layer.TRANSFER + 240:#x}]']
        done = layer_base.imgemu.run(AFTER, cases, {'done': layer.POLL_DONE}, record,
                                     helpers=f'clock: mov eax,dword ptr ds:[{NOW_AT:#x}]\n ret\n',
                                     patches=[(layer.SEND_ROUTINE, b'\xff\x05' + word(SENDS) + b'\xc3')])
        self.assertEqual([d['values'][0] for d in done], [0, 1, 1, 2, 2, 2])
        self.assertEqual(done[-1]['values'][1:], [layer.REPORT_TYPE, 3072, layer.FRAME])

    def test_the_carrier_and_curtain_limits_are_raised_and_nothing_else_changes(self):
        for at, old, new, *_ in layer.LIMITS:
            where = offset(BEFORE, at, 4)
            self.assertEqual((struct.unpack_from('<I', BEFORE, where)[0], struct.unpack_from('<I', AFTER, where)[0]), (old, new))
        allowed = set()
        for site, length in layer.HOOK_SPANS:
            at = offset(BEFORE, site, length)
            allowed.update(range(at, at + length))
        self.assertEqual([i for i in range(0x1000, len(BEFORE)) if BEFORE[i] != AFTER[i] and i not in allowed], [])
        with self.assertRaises(ValueError):
            layer._append(AFTER)


if __name__ == '__main__':
    unittest.main()
