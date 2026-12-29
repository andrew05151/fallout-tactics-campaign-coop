"""V1.3: the reputation in trade prices and the budget of the path search are Solo Play's in co-op (``tools/campaign_coop_trade_reputation.py``,
``tools/campaign_coop_path_budget.py``; whole image, qemu).

The reference is the untouched original in single player: the same soldiers, persons and item, the World's multiplayer flag clear.  The
co-op image in a co-op World (flag set, co-op word 1) must give the same number."""
import itertools
import struct
import unittest
from pathlib import Path

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_coop_path_budget as budget
from tools import campaign_coop_trade_reputation as trade
from tools.campaign_session_lifecycle import offset

BEFORE, PRICED = release_v1_images('campaign_coop_trade_reputation')
CAPPED_BEFORE, AFTER = release_v1_images('campaign_coop_path_budget')
STOCK = (Path(__file__).resolve().parents[1] / 'game/app/BOS.exe').read_bytes()

PRICE, COOP, WORLD, FLAG = 0x553b40, 0x948000, 0x8bc564, 0x7c9
CURRENCY_TESTS = (0x5e7ad0, 0x5e7a30)        # "is this item money": they need the game's strings; both answer no here
RECORD, UNITS_SIZE, NODE = 349, 0x4f, 16
HUMAN, COMPUTER, GUEST_RECORD, PERSON_RECORD = 2, 1, 38, 5
ACTOR, ACTORS = 0x1100, 8
# actor numbers (also the entity table's index; 0 is the null entity)
MAIN, HOST_MATE, GUEST_MATE, PERSON, ITEM = 1, 2, 3, 4, 5
NULL_REPUTATION = 700                        # whatever the null entity holds: an original multiplayer World prices with it
TAG, PREMADE = 'COOP_Warrior', 'entities/special/prefab/prefab1.ent'
DATA = (f'world: .zero 0x800\nrecords: .zero {40 * RECORD}\nslots: .zero 0x100\nactors: .zero {ACTORS * ACTOR}\n'
        f'lists: .zero {40 * 8 * NODE}\nvtable: .zero 0x900\n'
        + ''.join(f'{name}: .long {len(text)}\n{name}_text: .short ' + ','.join(str(ord(c)) for c in text) + ',0\n'
                  for name, text in (('tag', TAG), ('premade', PREMADE), ('recruit', 'entities/recruits/r1.ent'), ('other', 'Stitch'))))
HELPERS = ('value: mov eax,[ecx+0x100]\n ret\n'
           'one: mov eax,1\n ret\n'
           'no: xor eax,eax\n ret\n'
           'stock: mov eax,[ecx+0x104]\n ret 4\n')


def handle(number):
    return number << 16 | 0x100 + number if number else 0


def actor(number, owner, barter=0, reputation=0, tag=None, template='recruit', trader=0):
    at = f'actors+{number * ACTOR}'
    text = (f' mov dword ptr [{at}],offset vtable\n mov dword ptr [{at}+0x146],{handle(number)}\n mov dword ptr [{at}+0x163],{owner}\n'
            f' mov dword ptr [{at}+{0xc4d + 0x101:#x}],{barter}\n mov dword ptr [{at}+0xfed],{reputation}\n'
            f' mov dword ptr [{at}+0x199],offset {template}_text\n mov byte ptr [{at}+0x1055],{trader}\n')
    if tag:
        text += f' mov dword ptr [{at}+0x1a1],offset {tag}_text\n'
    if number:
        text += (f' mov dword ptr [slots+{number * 8}],offset {at}\n mov word ptr [slots+{number * 8 + 6}],{0x100 + number}\n')
    else:
        text += f' mov dword ptr [slots],offset {at}\n'
    return text


def squads(lists, types):
    """``lists``: {record: [actor numbers]}; ``types``: {record: player type}."""
    text = (' mov dword ptr [world+0x733],offset records\n' f' mov dword ptr [world+0x737],offset records+{40 * RECORD}\n'
            ' mov dword ptr [world+0x743],offset slots\n')
    for record in range(40):
        base, members = f'lists+{record * 8 * NODE}', lists.get(record, [])
        text += (f' mov dword ptr [records+{record * RECORD + 0x159}],{types.get(record, 0)}\n'
                 f' mov dword ptr [records+{record * RECORD + 0x4b}],offset {base}\n'
                 f' mov dword ptr [records+{record * RECORD + UNITS_SIZE}],{len(members)}\n')
        for n, number in enumerate((None, *members)):
            following = base if n == len(members) else f'{base}+{(n + 1) * NODE}'
            text += f' mov dword ptr [{base}+{n * NODE}],offset {following}\n'
            if number is not None:
                text += f' mov dword ptr [{base}+{n * NODE + 8}],{handle(number)}\n'
    return text


SLOTS = {0xdc: '0x57de00', 0x188: 'value', 0x198: 'one', 0x350: '0x56cdd0', 0x3f4: '0x57e280', 0x3fc: '0x57e2d0',
         0x4f4: 'stock', 0x57c: '0x57e1e0'}


def word(coop):
    """The co-op mode word.  The untouched original has no such memory: ``None`` writes nothing."""
    return '' if coop is None else f' mov dword ptr [{COOP:#x}],{coop}\n'


def price(*, buyer, seller, coop, multiplayer, reputation, barter=(40, 70), main_record=1, identity='tag', value=1000, held=0, trader=0, money=1):
    """One call of the original price function.  ``barter`` = (soldiers', person's).  ``identity``: how the main character is marked.
    ``money`` answers ``item->vt+0xc0``: with no, a sale of more than three in value goes the original's second, falling formula."""
    mates = {1: [HOST_MATE], GUEST_RECORD: [GUEST_MATE]}
    if main_record == 1:
        mates[1] = [MAIN, HOST_MATE] if not multiplayer else [HOST_MATE, MAIN]
    else:
        mates[GUEST_RECORD] = [GUEST_MATE, MAIN]
    tag, template = (('tag', 'recruit') if identity == 'tag' else (None, 'premade') if identity == 'premade' else (None, 'recruit'))
    if not coop and not multiplayer:                  # single player (the original, or this image with the word clear): one squad, the main character is its first unit
        mates = {1: [MAIN, HOST_MATE, GUEST_MATE]}
    text = (word(coop) + f' mov dword ptr [{WORLD:#x}],offset world\n mov byte ptr [world+{FLAG:#x}],{multiplayer}\n'
            + ''.join(f' mov dword ptr [vtable+{slot:#x}],{"offset " + target if target.isalpha() else target}\n'
                      for slot, target in {**SLOTS, 0xc0: 'one' if money else 'no'}.items())
            + squads(mates, {1: HUMAN, GUEST_RECORD: HUMAN, PERSON_RECORD: COMPUTER})
            + actor(0, 0, reputation=NULL_REPUTATION)
            + actor(MAIN, main_record if (coop or multiplayer) else 1, barter[0], reputation, tag, template)
            # a second, well known soldier who is not the main character
            + actor(HOST_MATE, 1, barter[0], -reputation // 2 - 300, 'other')
            + actor(GUEST_MATE, GUEST_RECORD if (coop or multiplayer) else 1, barter[0], -reputation // 3 + 200)
            + actor(PERSON, PERSON_RECORD, barter[1], trader=trader) + actor(ITEM, PERSON_RECORD)
            + f' mov dword ptr [actors+{ITEM * ACTOR + 0x100}],{value}\n'
            + f' mov dword ptr [actors+{PERSON * ACTOR + 0x104:#x}],{held}\n'
            + f' mov ecx,offset actors+{buyer * ACTOR}\n push {handle(ITEM)}\n push {handle(seller)}\n call {PRICE:#x}\n')
    return text


def run(image, cases):
    """The prices of the cases, in one run."""
    patches = [(at, bytes.fromhex('32c0c3')) for at in CURRENCY_TESTS]            # xor al,al ; ret
    rows = imgemu.run(image, [price(**case) + ' mov [got],eax\n' for case in cases], record=(' mov eax,[got]',),
                      data=DATA + 'got: .long 0\n', helpers=HELPERS, patches=patches)
    assert all(row['exit'] == 'returned' and row['stack'] == 0 for row in rows)
    return [struct.unpack('<i', struct.pack('<I', row['values'][0]))[0] for row in rows]


REPUTATIONS = (-1500, -1000, -400, -41, -39, -20, -19, 0, 19, 20, 39, 400, 1000, 1500)
# (buyer, seller): a soldier buys from the person, or sells to them; the trading soldier is the main character or another one
DIRECTIONS = ((HOST_MATE, PERSON), (PERSON, HOST_MATE), (GUEST_MATE, PERSON), (PERSON, GUEST_MATE), (MAIN, PERSON), (PERSON, MAIN))


def grid():
    for reputation, (buyer, seller) in itertools.product(REPUTATIONS, DIRECTIONS):
        yield dict(reputation=reputation, buyer=buyer, seller=seller)
    for reputation, barter, (buyer, seller) in itertools.product((-600, 0, 800), ((0, 0), (5, 150), (130, 20), (95, 95)), DIRECTIONS[:2]):
        yield dict(reputation=reputation, buyer=buyer, seller=seller, barter=barter)
    # a large sale (the person's price falls for large numbers), a person who is a trader (0x3f4)
    for reputation, trader, (buyer, seller) in itertools.product((-500, 0, 500), (0, 1), DIRECTIONS[:2]):
        yield dict(reputation=reputation, buyer=buyer, seller=seller, value=5000, held=20000, trader=trader)
    for reputation, value, held, trader in itertools.product((-900, 0, 900), (2, 40, 700), (0, 900), (0, 1)):
        for buyer, seller in DIRECTIONS[:2]:
            yield dict(reputation=reputation, buyer=buyer, seller=seller, value=value, held=held, trader=trader, money=0)


class TradeReputation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.grid = list(grid())
        cls.solo = run(STOCK, [dict(case, coop=None, multiplayer=0) for case in cls.grid])

    def test_the_site_was_stock_and_a_second_application_is_refused(self):
        at = offset(BEFORE, trade.SITE, len(trade.OLD))
        self.assertEqual(BEFORE[at:at + len(trade.OLD)], trade.OLD)
        self.assertEqual(PRICED[offset(PRICED, trade.SITE, 1)], 0xe9)
        with self.assertRaises(ValueError):
            trade._append(PRICED)

    def test_single_player_reputation_moves_the_price_both_ways(self):
        """The reference itself: a good name makes buying cheaper and selling dearer, and the sign of a bad one is the other."""
        by_case = {(c['reputation'], c['buyer'], c['seller']): v for c, v in zip(self.grid, self.solo) if not {'barter', 'value'} & set(c)}
        for buyer, seller in DIRECTIONS:
            prices = [by_case[reputation, buyer, seller] for reputation in (-1000, 0, 1000)]
            if seller == PERSON:
                self.assertGreater(prices[0], prices[1])
                self.assertGreater(prices[1], prices[2])
            else:
                self.assertLess(prices[0], prices[1])
                self.assertLess(prices[1], prices[2])
        # held to -1000..1000 and counted in whole twentieths
        for buyer, seller in DIRECTIONS:
            self.assertEqual(by_case[1500, buyer, seller], by_case[1000, buyer, seller])
            self.assertEqual(by_case[19, buyer, seller], by_case[0, buyer, seller])
            self.assertEqual(by_case[-19, buyer, seller], by_case[0, buyer, seller])

    def test_coop_prices_are_single_players_wherever_the_main_character_is(self):
        for main_record in (1, GUEST_RECORD):
            got = run(AFTER, [dict(case, coop=1, multiplayer=1, main_record=main_record) for case in self.grid])
            for case, expected, value in zip(self.grid, self.solo, got):
                with self.subTest(main_record=main_record, **case):
                    self.assertEqual(value, expected)

    def test_an_original_premade_without_the_tag_is_the_main_character(self):
        cases = self.grid[:len(REPUTATIONS) * len(DIRECTIONS)]
        got = run(AFTER, [dict(case, coop=1, multiplayer=1, main_record=GUEST_RECORD, identity='premade') for case in cases])
        self.assertEqual(got, self.solo[:len(cases)])

    def test_without_a_protagonist_the_single_player_rule_takes_the_hosts_first_unit(self):
        cases = [dict(reputation=r, buyer=HOST_MATE, seller=PERSON) for r in (-800, 0, 800)]
        got = run(AFTER, [dict(case, coop=1, multiplayer=1, identity='none') for case in cases])
        # record 1's first unit is HOST_MATE here, whose reputation is -r//2 - 300
        expected = run(STOCK, [dict(case, coop=None, multiplayer=0, reputation=-case['reputation'] // 2 - 300) for case in cases])
        self.assertEqual(got, expected)

    def test_before_this_layer_coop_ignored_the_reputation(self):
        got = run(BEFORE, [dict(case, coop=1, multiplayer=1) for case in self.grid])
        differing = sum(a != b for a, b in zip(got, self.solo))
        self.assertGreater(differing, len(self.grid) // 2)

    def test_ordinary_multiplayer_and_single_player_are_unchanged(self):
        for coop, multiplayer in ((0, 1), (0, 0)):
            cases = [dict(case, coop=coop, multiplayer=multiplayer) for case in self.grid]
            self.assertEqual(run(AFTER, cases), run(BEFORE, cases), (coop, multiplayer))
        self.assertEqual(run(AFTER, [dict(case, coop=0, multiplayer=0) for case in self.grid]), self.solo)


CAP, CAPPED, BONUS = 0x55d9e4, 0x55da6c, 0x55d935
FACTORS = (-1.0, 0.0, 0.25, 0.5, 0.75, 1.0, 2.5, 2.999, 3.0, 3.001, 3.5, 4.0, 4.499, 4.5, 4.501, 6.0, 100.0)
FACTOR_DATA = 'world: .zero 0x800\nframe: .zero 0x100\nmover: .zero 0x1100\npoint: .zero 16\n'


def bits(value):
    return struct.unpack('<I', struct.pack('<f', value))[0]


def factor(value, coop, multiplayer, entry=CAP):
    text = (word(coop) + f' mov dword ptr [{WORLD:#x}],offset world\n mov byte ptr [world+{FLAG:#x}],{multiplayer}\n'
            f' mov dword ptr [frame+0x80+0x14],{bits(value)}\n mov ebp,offset frame+0x80\n')
    if entry == BONUS:                     # an upright move on level ground: +1.5 twice, then the limit
        text += (' mov dword ptr [mover+0x163],-1\n mov dword ptr [mover+0x9e],0\n mov dword ptr [point+4],0\n'
                 ' mov esi,offset mover\n mov ebx,offset point\n mov al,1\n')
    return text + f' jmp {entry:#x}\n'


def factors(image, cases):
    rows = imgemu.run(image, [factor(*case) for case in cases], {'done': CAPPED}, (' mov eax,[frame+0x80+0x14]',), data=FACTOR_DATA)
    assert all(row['exit'] == 'done' for row in rows)
    return [round(struct.unpack('<f', struct.pack('<I', row['values'][0]))[0], 3) for row in rows]


def held(value, top):
    return round(max(0.5, min(value, top)), 3)


class PathBudget(unittest.TestCase):
    def test_the_site_was_stock_and_a_second_application_is_refused(self):
        at = offset(CAPPED_BEFORE, budget.SITE, len(budget.OLD))
        self.assertEqual(CAPPED_BEFORE[at:at + len(budget.OLD)], budget.OLD)
        self.assertEqual(AFTER[offset(AFTER, budget.SITE, 1)], 0xe9)
        with self.assertRaises(ValueError):
            budget._append(AFTER)

    def test_coop_holds_the_factor_to_single_players_range(self):
        solo = factors(STOCK, [(value, None, 0) for value in FACTORS])
        self.assertEqual(solo, [held(value, 4.5) for value in FACTORS])
        self.assertEqual(factors(AFTER, [(value, 1, 1) for value in FACTORS]), solo)
        self.assertEqual(factors(CAPPED_BEFORE, [(value, 1, 1) for value in FACTORS]), [held(value, 3.0) for value in FACTORS])

    def test_an_upright_level_move(self):
        cases = [(value, coop, multiplayer, BONUS) for value in (1.0, 0.0) for coop, multiplayer in ((1, 1), (0, 1), (0, 0))]
        self.assertEqual(factors(AFTER, cases), [4.0, 3.0, 4.0, 3.0, 3.0, 3.0])
        self.assertEqual(factors(CAPPED_BEFORE, cases), [3.0, 3.0, 4.0, 3.0, 3.0, 3.0])

    def test_ordinary_multiplayer_and_single_player_are_unchanged(self):
        for coop, multiplayer in ((0, 1), (0, 0)):
            cases = [(value, coop, multiplayer) for value in FACTORS]
            self.assertEqual(factors(AFTER, cases), factors(CAPPED_BEFORE, cases))


if __name__ == '__main__':
    unittest.main()
