"""Execute the derived Warrior selector with original resolver and actor fixtures."""
from hashlib import sha256
from pathlib import Path
import shutil
import unittest

from tools import campaign_warrior_condition as warrior
from tests.test_campaign_runtime_roster import LOADED, execute


NATIVE = (Path(__file__).resolve().parents[1]/'poc/alpha02-goal08/work'
          /'winpe7-large-automatic-entry-native/host-game/BOS.exe')


@unittest.skipUnless(shutil.which('qemu-i386'), 'Emitted i386 execution required')
class WarriorCondition(unittest.TestCase):
    @unittest.skipUnless(NATIVE.is_file(), 'Retained exact native predecessor required')
    def test_native_candidate_only_adds_the_specific_condition_route(self):
        raw=NATIVE.read_bytes()
        result=warrior.overlay(raw)
        self.assertEqual(sha256(result).hexdigest(),warrior.IMAGE_SHA)
        offset=warrior.parent.speech.PE.offset
        before=offset(raw,warrior.SITE,len(warrior.ORIGINAL))
        machine,_=warrior.code()
        reserve=offset(raw,warrior.ADDRESS,len(machine))
        self.assertEqual(result[reserve:reserve+len(machine)],machine)
        self.assertEqual(result[before],0xe9)
        inverse=bytearray(result)
        inverse[before:before+len(warrior.ORIGINAL)]=warrior.ORIGINAL
        inverse[reserve:reserve+len(machine)]=bytes(len(machine))
        self.assertEqual(inverse,raw)

    def test_exact_bound_warrior_can_be_owned_by_either_peer(self):
        selector = f'FOTCoopWarrior:{LOADED[0]:08X}'
        for owner in (1, 38):
            for context in range(5):
                with self.subTest(owner=owner, context=context):
                    self.probe(selector, expected=True, owner=owner, context=context)
        self.probe(selector, expected=False, alive=1)

    def test_ordinary_and_unqualified_conditions_preserve_original_behavior(self):
        selector = f'FOTCoopWarrior:{LOADED[0]:08X}'
        self.probe('player', expected=True, fallback=True)
        changed_generation = f'mov word ptr [registry+{LOADED[0]>>16}*8+6],8'
        for options in ({'active':0}, {'context':5}, {'native_mp':0}, {'owner':2},
                        {'change':changed_generation}, {'comparator':1}):
            with self.subTest(options=options):
                self.probe(selector, expected=False, **options)
        self.probe(selector+'X', expected=False)
        self.probe(selector[:-1]+'Z', expected=False)

    def probe(self, selector, *, expected, owner=1, context=3, active=1, native_mp=1,
              alive=0, fallback=False, comparator=2, change=''):
        address, stub, entry, original = 0x1621000, 0x1622000, 0x1622100, 0x1622200
        machine, _ = warrior.code(address, alive=stub, original=original)
        text = ','.join(map(str,(selector+'\0').encode('utf-16-le')))
        test_alive = (f'cmp ecx,offset actor0\n jne failed\n mov eax,{alive}\n ret'
                      if not fallback else 'jmp failed')
        test_original = 'lea esp,[esp+8]\n mov eax,1\n ret' if fallback else 'jmp failed'
        fields = f'''
             .long 0,selector
             .byte {comparator}
             .long 0
             .long {len(selector)}
selector:    .byte {text}
'''
        wrapper = f'''
             push ecx
             mov ecx,offset condition
             call {address:#x}
             pop ecx
             ret
'''
        mutation = f'\n mov byte ptr [world+0x7c9],{native_mp}\n'+change+'\n'
        result = execute(owners=(owner,1,38), mutation=mutation, call_address=entry,
            good=expected, extras=(
                (warrior.COOP_ACTIVE,'enabled','aw',f'.long {active}'),
                (warrior.MAP_CONTEXT,'context','aw',f'.long {context}'),
                (0x1630000,'condition','aw','condition:'+fields),
                (address,'warrior','ax','.byte '+','.join(map(str,machine))),
                (stub,'stock_alive','ax',test_alive),
                (entry,'entry','ax',wrapper),
                (original,'stock_condition','ax',test_original),
            ))
        self.assertEqual(result.returncode,0,result.stderr)
