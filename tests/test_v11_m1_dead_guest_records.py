"""V1.1 ``campaign_m1_dead_guest_records``: after Mission 1 with a dead Farsight the handoff goes on (whole image, qemu).

Each case enters the handoff at its hook (0x6a243e) with the three originals as the debriefing has them (Host: the main
character; Guest: Farsight and Stitch, one 123-byte record each), and runs the whole real path: the handoff, layer 25's swap,
this layer, the survivor layer and the record cache with the game's own record copy and destructor.  Only allocation, Change
Player and the tag lookup are fixtures.  The same case runs on the image with and without the layer.

run (from the repository root):  python3 -m unittest tests.test_v11_m1_dead_guest_records
"""
from functools import lru_cache
import struct
import unittest

from tests.layer_base import imgemu, release_v1_images
from tools import campaign_handoff_patch as handoff
from tools import campaign_hotfix_layer as hotfix
from tools import campaign_m1_dead_guest_records as layer
from tools import campaign_m1_survivor_handoff as survivor
from tools import campaign_pe_layout as layout
from tools.campaign_session_lifecycle import offset

BEFORE, AFTER = release_v1_images('campaign_m1_dead_guest_records')
HOOK, DONE = 0x6a243e, 0x6a2443
T, D = 0x91f0a0, 0x91f000
CACHE_DATA, H, R, STATE = 0x15a4000, survivor.DATA, layer.pair.R, layer.STATE
SLOTS = 0xd2b000                     # test only: unreferenced loader-zeroed words, the targets of the patched callees
MICK, STITCH, FARSIGHT = 0x051b0000, 0x02930012, 0x02900016
MARK = dict(mick=0x4d, farsight=0x46, stitch=0x53)
FAKES = (0x6c4dd0, 0x6c4e50, 0x685800, 0x6856b0, 0x6c8bf0, 0x6c8e80, 0x406530, 0x501d50, 0x420920)
PATCHES = tuple((address, b'\xff\x25' + struct.pack('<I', SLOTS + 4 * n)) for n, address in enumerate(FAKES))
REGISTERS = dict(ecx=0x12345678, edx=0x22334455, ebx=0x33445566, esi=0x44556677, edi=0x55667788, ebp=0x66778899)
WRITABLE = tuple((0x400000 + s['rva'], s['virtual_size']) for s in layout.inspect(BEFORE)['sections'] if s['flags'] & 0x80000000)

DATA = ''.join(f'{name}: .zero {size}\n' for name, size in (
    ('world', 0x800), ('players', 39 * 349), ('entities', 1500 * 8), ('mick', 0x1200), ('stitch', 0x1200), ('farsight', 0x1200),
    ('manager', 0x260), ('game', 0x120), ('client', 0x250), ('replicas', 8), ('own', 0x40), ('peer', 0x40),
    ('hn', 12), ('mn', 12), ('gn', 12), ('fn', 12), ('sn', 12), ('rec_host', 123), ('rec_guest', 246), ('queues', 3 * 8),
    ('map_name', 160), ('tls_block', 64), ('fpu', 108), ('heap', 16384))) + f'''
strings: .long 1,0,0
 .long 0
 .long 1,0,0
 .long 0
 .long 1,0,0
 .long 0
stitch_tag: .long 1000,0,0
stitch_text: .asciz "COOP_Stitch"
 .balign 4
farsight_tag: .long 1000,0,0
farsight_text: .asciz "COOP_Farsight"
 .balign 4
ids: .long 0,0
heap_next: .long 0
allocations: .long 0
fail_allocation: .long 0
alloc_log: .zero 256
frees: .long 0
free_log: .zero 512
double_free: .long 0
changes: .long 0
change_mode: .long 0
lookup_mode: .long 0
tls_descriptor: .long -1,tls_block,0xfffff,0x51
'''

HELPERS = '''
readable:
 mov eax,[esp+4]
 cmp eax,0x10000
 jb 1f
 xor eax,eax
 ret 8
1: mov eax,1
 ret 8
fake_new:
 inc dword ptr [allocations]
 mov eax,[allocations]
 cmp eax,[fail_allocation]
 je 1f
 mov eax,[heap_next]
 mov edx,[esp+4]
 add edx,7
 and edx,-4
 add [heap_next],edx
 mov ecx,[allocations]
 mov [alloc_log+ecx*4-4],eax
 ret
1: xor eax,eax
 ret
fake_free:
 pushad
 mov eax,[esp+36]
 test eax,eax
 jz 9f
 cmp eax,offset ids
 je 9f
 xor ecx,ecx
1: cmp ecx,[frees]
 jae 3f
 cmp [free_log+ecx*4],eax
 jne 2f
 inc dword ptr [double_free]
2: inc ecx
 jmp 1b
3: mov [free_log+ecx*4],eax
 inc dword ptr [frees]
9: popad
 ret
fake_ctor:
 mov eax,ecx
 ret
fake_snew:
 mov eax,[esp+4]
 mov edx,offset stitch_text
 cmp byte ptr [eax+5],0x53
 je 1f
 mov edx,offset farsight_text
1: mov [ecx],edx
 mov eax,ecx
 ret 8
fake_sassign:
 mov eax,[esp+4]
 mov eax,[eax]
 mov [ecx],eax
 ret 4
fake_tagbegin:
 mov eax,[esp+4]
 mov eax,[eax]
 mov [ecx],eax
 ret 4
fake_registry:
 mov eax,[esp+8]
 mov edx,0x02930012
 cmp dword ptr [esp+4],offset stitch_text
 je 1f
 mov edx,0x02900016
1: mov [ids],edx
 mov dword ptr [eax+4],offset ids
 mov dword ptr [eax+8],offset ids+4
 cmp dword ptr [lookup_mode],0
 je 2f
 mov dword ptr [eax+8],offset ids+8
2: ret 8
fake_vecfree:
 ret 8
# Native Change Player: the soldier leaves the Guest's list, enters the front of the Host's, and changes owner.  It moves no record
# and no roster index.  change_mode 1: the hit points change too (the swap must refuse).  2: the index changes (commit must refuse).
fake_change:
 inc dword ptr [changes]
 mov eax,[ecx+0xb]
 mov ecx,offset stitch
 mov edx,offset sn
 cmp eax,offset stitch_text
 je 1f
 mov ecx,offset farsight
 mov edx,offset fn
1: mov dword ptr [ecx+0x163],1
 cmp dword ptr [change_mode],1
 jne 2f
 inc dword ptr [ecx+0x281]
2: cmp dword ptr [change_mode],2
 jne 3f
 inc dword ptr [ecx+0xff9]
3: mov eax,[edx]
 mov ecx,[edx+4]
 mov [ecx],eax
 mov [eax+4],ecx
 mov eax,[hn]
 mov [edx],eax
 mov dword ptr [edx+4],offset hn
 mov [eax+4],edx
 mov [hn],edx
 dec dword ptr [players+38*349+0x4f]
 inc dword ptr [players+349+0x4f]
 ret
# ESI = start, ECX = length -> EAX = FNV-1a
fnv:
 mov eax,0x811c9dc5
1: movzx edx,byte ptr [esi]
 xor eax,edx
 imul eax,eax,0x01000193
 inc esi
 dec ecx
 jnz 1b
 ret
'''


def moves(*pairs):
    return ''.join(f' mov dword ptr [{target}],{value}\n' for target, value in pairs)


def record(address, mark, string, queue):
    return (f' mov edi,offset {address}\n mov ecx,123\n mov al,{mark}\n rep stosb\n' + moves(
        (f'{address}', '0x809434'), (f'{address}+0x20', f'offset strings+{string * 16}+12'),
        (f'{address}+0x24', f'offset strings+{string * 16}+12'), (f'{address}+0x28', f'offset strings+{string * 16}+12'),
        (f'{address}+0x6c', f'offset queues+{queue * 8}'), (f'{address}+0x70', f'offset queues+{queue * 8 + 8}'),
        (f'{address}+0x74', f'offset queues+{queue * 8 + 8}'), (f'queues+{queue * 8}', f'{0x11223300 + mark}'),
        (f'queues+{queue * 8 + 4}', f'{0x44556600 + mark}')))


def case(hp=(31, 77, 30), *, stitch_owner=38, fail_allocation=0, change_mode=0, lookup_mode=0, busy=0):
    """``hp``: main character, Stitch, Farsight."""
    mick_hp, stitch_hp, farsight_hp = hp
    swapped = stitch_owner == 1                     # an older game: Stitch has been the Host's from the start
    setup = f''' mov eax,243
 mov ebx,offset tls_descriptor
 int 0x80
 mov eax,[tls_descriptor]
 shl eax,3
 or eax,3
 mov fs,ax
 mov dword ptr [fs:0],-1
''' + ''.join(f' mov dword ptr [{SLOTS + 4 * n:#x}],offset {name}\n' for n, name in enumerate(
        ('fake_new', 'fake_free', 'fake_change', 'fake_ctor', 'fake_snew', 'fake_sassign', 'fake_tagbegin', 'fake_registry',
         'fake_vecfree')))
    setup += moves(
        ('0x7fc13c', 'offset readable'), ('0x8bc564', 'offset world'), ('0x8bc384', 'offset game'), ('0x8bdd2c', 'offset manager'),
        ('game', '0x801ac8'), ('game+0xfa', '0x801a58'), ('game+0xfe', 'offset client'), ('client', '0x824ec0'),
        ('client+9', '0x824d34'), ('client+0x130', '0x11112222'), ('client+0x142', 'offset replicas'), ('client+0x146', 2),
        ('replicas', 'offset own'), ('replicas+4', 'offset peer'), ('own', 'offset peer'), ('own+4', 'offset replicas'),
        ('peer', 'offset replicas'), ('peer+4', 'offset own'), ('own+0x35', '0x11112222'), ('peer+0x35', '0x33334444'),
        ('own+0x39', 0), ('peer+0x39', 1), (f'{D}', 1), (f'{D + 4}', 'offset world'), (f'{D + 8}', 'offset game'),
        (f'{D + 12}', 'offset client'), (f'{D + 20}', '0x11112222'), (f'{D + 24}', '0x33334444'), (f'{D + 28}', 1),
        ('0x91f080', 'offset world'), ('0x91f084', 2), ('manager+0x14', 1), ('manager+0x10', 'offset map_name'),
        ('manager+0x1cd', 1), ('manager+0x1d1', f'1+27*47'), ('world+0x2eb', 123), ('world+0x733', 'offset players'),
        ('world+0x737', 'offset players+39*349'), ('world+0x743', 'offset entities'), ('world+0x747', 'offset entities+1500*8'),
        ('entities+656*8', 'offset farsight'), ('entities+659*8', 'offset stitch'), ('entities+1307*8', 'offset mick'),
        ('players+349', '0x80942c'), ('players+349+0x159', 2), ('players+349+0x3b', 1), ('players+38*349', '0x80942c'),
        ('players+38*349+0x159', 2), ('players+38*349+0x3b', 38), ('players+349+0x4b', 'offset hn'),
        ('players+38*349+0x4b', 'offset gn'), ('mick+0x146', f'{MICK:#x}'), ('stitch+0x146', f'{STITCH:#x}'),
        ('farsight+0x146', f'{FARSIGHT:#x}'), ('mick+0x163', 1), ('stitch+0x163', stitch_owner), ('farsight+0x163', 38),
        ('mick+0x281', mick_hp), ('stitch+0x281', stitch_hp), ('farsight+0x281', farsight_hp), ('mn+8', f'{MICK:#x}'),
        ('sn+8', f'{STITCH:#x}'), ('fn+8', f'{FARSIGHT:#x}'), ('heap_next', 'offset heap'),
        ('fail_allocation', fail_allocation), ('change_mode', change_mode), ('lookup_mode', lookup_mode),
        (f'{CACHE_DATA}', busy))
    for name in ('mick', 'stitch', 'farsight'):
        setup += moves((name, '0x80c1d0'), (f'{name}+0x27d', '0x824c24'))
    setup += ''.join(f' mov byte ptr [{target}],{value}\n' for target, value in (
        ('0x8abd9d', 1), ('client+0x104', 3), ('own+8', 1), ('peer+8', 1), ('own+9', 3), ('peer+9', 3), ('own+0xf', 1),
        ('peer+0xf', 1), ('world+0x7c9', 1), ('world+0x2da', 1), ('world+0x582', 10), ('world+0x5ba', 10), ('players+349+4', 1),
        ('players+38*349+4', 1), ('players+349+0x149', 17), ('players+38*349+0x149', 18)))
    setup += ' mov word ptr [players+349+0x39],1\n mov word ptr [players+38*349+0x39],8\n'
    setup += ''.join(f' mov word ptr [entities+{slot}*8+6],{generation}\n' for slot, generation in ((656, 0x16), (659, 0x12), (1307, 0)))
    name = ''.join(f' mov byte ptr [map_name+{n}],{value}\n' for n, value in enumerate(handoff._map()) if value)
    setup += name
    host, guest = (['mn', 'sn'], ['fn']) if swapped else (['mn'], ['fn', 'sn'])
    for head, nodes in (('hn', host), ('gn', guest)):
        chain = [head] + nodes
        for n, node in enumerate(chain):
            setup += moves((node, f'offset {chain[(n + 1) % len(chain)]}'), (f'{node}+4', f'offset {chain[n - 1]}'))
    actor = dict(mn='mick', sn='stitch', fn='farsight')
    for nodes in (host, guest):
        for n, node in enumerate(nodes):
            setup += moves((f'{actor[node]}+0xff9', n))
    records = dict(mn=record('rec_host', MARK['mick'], 0, 0), fn=record('rec_guest', MARK['farsight'], 1, 1))
    stitch_at = 'rec_guest+123'
    if swapped:                                     # both of the Host's records lie together
        records['fn'] = record('rec_guest+123', MARK['farsight'], 1, 1)
        setup += record('rec_guest', MARK['mick'], 0, 0) + record('rec_guest+123', MARK['farsight'], 1, 1)
        setup += record('rec_host', MARK['stitch'], 2, 2)
        layout_pointers = ((1, 'offset heap+16000', 2), (38, 'offset rec_guest+123', 1))
        setup += record('heap+16000', MARK['mick'], 0, 0) + record('heap+16000+123', MARK['stitch'], 2, 2)
    else:
        setup += records['mn'] + records['fn'] + record(stitch_at, MARK['stitch'], 2, 2)
        layout_pointers = ((1, 'offset rec_host', 1), (38, 'offset rec_guest', 2))
    for owner, start, count in layout_pointers:
        setup += moves((f'players+{owner}*349+0x4f', count), (f'players+{owner}*349+0x14d', start),
                       (f'players+{owner}*349+0x151', f'{start}+{count * 123}'), (f'players+{owner}*349+0x155', f'{start}+{count * 123}'))
    setup += ''.join(f' mov {register},{value:#x}\n' for register, value in REGISTERS.items())
    return setup + f' stc\n jmp {HOOK:#x}\n'


def word(address):
    return f' mov eax,[{address}]'


def marks(owner):
    """The first marker bytes of a player's first two records, after how many there are."""
    return (f' mov eax,[players+{owner}*349+0x151]\n sub eax,[players+{owner}*349+0x14d]',
            f' mov edx,[players+{owner}*349+0x14d]\n movzx eax,byte ptr [edx+4]\n movzx ecx,byte ptr [edx+127]\n shl ecx,8\n or eax,ecx')


FIELDS = dict(
    T=word(T), state=word(STATE), swap=word(R), changes=word('changes'), H=word(H), step=word(H + 12), living=word(H + 24),
    cache=word(CACHE_DATA), cache_bank0=word(CACHE_DATA + 68), cache_bank1=word(CACHE_DATA + 84), cache_step=word(CACHE_DATA + 12),
    cache_host=word(CACHE_DATA + 96), cache_guest=word(CACHE_DATA + 100), cache_owner=word(CACHE_DATA + 48),
    cache_list=word(CACHE_DATA + 36),
    host_count=word('players+349+0x4f'), guest_count=word('players+38*349+0x4f'),
    host_bytes=marks(1)[0], host_marks=marks(1)[1], guest_bytes=marks(38)[0], guest_marks=marks(38)[1],
    index=' mov eax,[stitch+0xff9]\n shl eax,8\n or eax,[mick+0xff9]\n shl eax,8\n or eax,[farsight+0xff9]',
    double_free=word('double_free'), allocations=word('allocations'),
    refs=' mov eax,[strings]\n shl eax,8\n or eax,[strings+16]\n shl eax,8\n or eax,[strings+32]',
    # every allocation is either freed exactly once or now one of the players' buffers and queues
    lost=''' push ebx
 push esi
 push edi
 xor ebx,ebx
 xor edi,edi
1: cmp edi,[allocations]
 jae 6f
 mov esi,[alloc_log+edi*4]
 inc edi
 test esi,esi
 jz 1b
 xor edx,edx
2: cmp edx,[frees]
 jae 3f
 cmp [free_log+edx*4],esi
 je 1b
 inc edx
 jmp 2b
3: mov eax,[players+349+0x14d]
 cmp eax,esi
 je 1b
 mov eax,[players+38*349+0x14d]
 cmp eax,esi
 je 1b
 mov edx,[players+349+0x14d]
 mov ecx,[players+349+0x151]
 call queue_of
 test eax,eax
 jnz 1b
 mov edx,[players+38*349+0x14d]
 mov ecx,[players+38*349+0x151]
 call queue_of
 test eax,eax
 jnz 1b
 inc ebx
 jmp 1b
6: mov eax,ebx
 pop edi
 pop esi
 pop ebx''',
)
QUEUE_OF = '''
queue_of:
1: cmp edx,ecx
 jae 2f
 cmp [edx+0x6c],esi
 je 3f
 add edx,123
 jmp 1b
2: xor eax,eax
 ret
3: mov eax,1
 ret
'''
# The state outside this layer's own word: every writable section of the image, the fixture, the registers and the flags.
SAME = tuple(f' mov esi,{start:#x}\n mov ecx,{size:#x}\n call fnv' for start, size in WRITABLE) + tuple(
    f' mov esi,offset {name}\n mov ecx,{size}\n call fnv' for name, size in (
        ('world', 0x800), ('players', 39 * 349), ('entities', 1500 * 8), ('mick', 0x3600), ('rec_host', 123 + 246 + 24),
        ('strings', 48), ('heap', 16384), ('alloc_log', 256 + 4 + 512 + 8), ('hn', 60), ('manager', 0x260 + 0x120 + 0x250))
) + tuple(f' mov eax,[regs+{4 * n}]' for n in (0, 1, 2, 3, 5, 6, 7)) + (' mov eax,[kept_flags]\n and eax,0xcd5',)


def run(image, record_snippets, **options):
    done, = imgemu.run(image, [case(**options)], exits={'done': DONE}, record=record_snippets, data=DATA,
                       helpers=HELPERS + QUEUE_OF, patches=PATCHES)
    assert done['exit'] == 'done', done
    return done['values']


@lru_cache(maxsize=None)
def seen(image_name, **options):
    values = run({'before': BEFORE, 'after': AFTER}[image_name], tuple(FIELDS.values()), **options)
    return dict(zip(FIELDS, values))


HOST_M, HOST_S, GUEST_F = MARK['mick'], MARK['stitch'], MARK['farsight']
DEAD = ((31, 77, 0), (31, 77, -30), (31, 0, -2), (31, -5, 0), (0, 77, -2))       # Farsight dead; also Stitch, or the main character


class DeadFarsight(unittest.TestCase):
    def test_without_the_layer_the_case_of_the_native_runs_is_refused(self):
        got = seen('before', hp=(31, 77, -2))
        self.assertEqual({k: got[k] for k in ('T', 'H', 'step', 'living', 'cache_step', 'cache_host', 'cache_guest', 'cache_owner',
                                              'cache_list', 'host_count', 'guest_count', 'host_bytes', 'guest_bytes')},
                         dict(T=2, H=14, step=2, living=2, cache_step=0, cache_host=2, cache_guest=0, cache_owner=1, cache_list=0,
                              host_count=2, guest_count=1, host_bytes=123, guest_bytes=246))

    def test_the_records_go_with_stitch_and_the_handoff_goes_on(self):
        for hp in DEAD:
            with self.subTest(hp=hp):
                got = seen('after', hp=hp)
                self.assertEqual((got['T'], got['H'], got['state'], got['swap'], got['changes']), (3, 3, 2, 3, 1))
                self.assertEqual((got['host_count'], got['host_bytes'], got['guest_count'], got['guest_bytes']), (2, 246, 1, 123))
                self.assertEqual(got['host_marks'], HOST_S | HOST_M << 8)          # roster order: Stitch entered at the front
                self.assertEqual(got['guest_marks'] & 0xff, GUEST_F)
                self.assertEqual(got['index'], 0 << 16 | 1 << 8 | 0)               # Stitch 0, main character 1, Farsight 0
                # the survivor layer's own prepare and cancel ran on an idle transaction and left it idle
                self.assertEqual((got['cache'], got['cache_bank0'], got['cache_bank1']), (0, 0, 0))
                self.assertEqual((got['double_free'], got['lost'], got['refs']), (0, 0, 0x010101))
                self.assertGreater(got['allocations'], 0)

    def test_a_failed_prepare_moves_no_record_and_refuses_as_before(self):
        # The two record buffers, the allocations the cache checks (the game's own record copy throws instead of returning none).
        for fail in (1, 5):
            with self.subTest(fail=fail):
                got, old = seen('after', hp=(31, 77, -2), fail_allocation=fail), seen('before', hp=(31, 77, -2))
                self.assertEqual((got['state'], got['double_free'], got['lost'], got['refs']), (4, 0, 0, 0x010101))
                for key in ('T', 'H', 'step', 'host_count', 'guest_count', 'host_bytes', 'guest_bytes', 'host_marks', 'guest_marks',
                            'cache_bank0', 'cache_bank1'):
                    self.assertEqual(got[key], old[key], key)

    def test_a_refused_swap_drops_the_copies_and_refuses_as_before(self):
        for options, swap, after_state in ((dict(change_mode=1), 11, 3), (dict(lookup_mode=1), 12, 3)):
            with self.subTest(**options):
                got, old = seen('after', hp=(31, 77, -2), **options), seen('before', hp=(31, 77, -2), **options)
                self.assertEqual((got['state'], got['swap'], old['swap']), (after_state, swap, swap))
                self.assertEqual((got['cache'], got['cache_bank0'], got['cache_bank1'], got['double_free'], got['lost'], got['refs']),
                                 (0, 0, 0, 0, 0, 0x010101))
                for key in ('T', 'H', 'host_count', 'guest_count', 'host_bytes', 'guest_bytes', 'host_marks', 'guest_marks'):
                    self.assertEqual(got[key], old[key], key)

    def test_a_refused_commit_moves_no_record_and_refuses_as_before(self):
        got, old = seen('after', hp=(31, 77, -2), change_mode=2), seen('before', hp=(31, 77, -2), change_mode=2)
        self.assertEqual((got['state'], got['double_free'], got['lost'], got['refs']), (5, 0, 0, 0x010101))
        for key in ('T', 'H', 'host_count', 'guest_count', 'host_bytes', 'guest_bytes', 'host_marks', 'guest_marks'):
            self.assertEqual(got[key], old[key], key)
        self.assertEqual(got['T'], 2)


class Unchanged(unittest.TestCase):
    """Without a dead Guest's Farsight and a Guest's Stitch the whole handoff is what it was, to the byte."""

    def same(self, **options):
        old, new = run(BEFORE, SAME + (word(T), word(STATE)), **options), run(AFTER, SAME + (word(T), word(STATE)), **options)
        self.assertEqual(new, old, options)
        return new[-2]

    def test_everybody_alive(self):
        self.assertEqual(self.same(), 3)

    def test_stitch_or_the_main_character_dead_and_farsight_alive(self):
        self.assertEqual(self.same(hp=(31, 0, 30)), 3)
        self.assertEqual(self.same(hp=(31, -9, 1)), 3)
        self.assertEqual(self.same(hp=(0, 77, 30)), 3)

    def test_farsight_dead_in_a_game_where_stitch_is_the_hosts_already(self):
        self.assertEqual(self.same(hp=(31, 77, -2), stitch_owner=1), 3)

    def test_a_refused_swap_with_farsight_alive(self):
        self.same(change_mode=1)

    def test_a_busy_record_transaction_is_not_touched(self):
        self.assertEqual(self.same(hp=(31, 77, -2), busy=1), 2)


class Sites(unittest.TestCase):
    def test_three_sites_and_one_page(self):
        changed = [n for n in range(len(BEFORE)) if BEFORE[n] != AFTER[n]]
        spans = set()
        for address, size in ((layer.SITE_SWAP, 6), (layer.SITE_AFTER, 6), (layer.SITE_REFUSED, 5)):
            at = offset(BEFORE, address, size)
            spans.update(range(at, at + size))
        self.assertTrue(all(n < 0x1000 or n in spans for n in changed))
        self.assertEqual(len(AFTER), len(BEFORE) + hotfix.PAGE)
        with self.assertRaises(ValueError):
            layer.plan(AFTER)


if __name__ == '__main__':
    unittest.main()
