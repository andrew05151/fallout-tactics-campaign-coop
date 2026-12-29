"""Run the original terrain path qualification from the native capture image."""
import unittest

from tests.test_campaign_runtime_roster import execute
from tools import campaign_encounter_capture as capture
from tools.mission_random_encounter_continuation import SOURCE_PATTERN


class EncounterCapture(unittest.TestCase):
    def test_native_path_gate_matches_only_original_landscape_paths(self):
        prefix=capture.LANDSCAPE_STEM
        for suffix, identity in (('01.mis',1),('09.mis',9),('19.mis',19),('42.mis',42),
                                 ('00.mis',0),('43.mis',0),('01.MIS',0),('001.mis',0),
                                 ('0\0.mis',0),('01.sav',0)):
            with self.subTest(suffix=suffix):
                path=prefix+suffix
                self.assertEqual(bool(SOURCE_PATTERN.fullmatch(path)),bool(identity))
                self.probe(path,identity)

    def test_typed_authored_paths_share_the_native_selection_word(self):
        mission='campaigns/missions/special/Mission'
        cache='user/$$current$$/Mission'
        for code,selection in (('T01',0x5401),('T02',0x5402),('T04',0x5404),
                               ('Z27',0x5a1b),('T00',0),('T05',0),('Z13',0),
                               ('Z28',0),('X02',0),('t02',0),('T2',0),('T002',0)):
            with self.subTest(code=code):
                self.probe(mission+code+'.mis',selection,gate='authored_mission')
                self.probe(cache+code+'.sav',selection,gate='authored_cache')
        self.probe(cache+'T02.sav',0,gate='authored_mission')
        self.probe(mission+'T02.mis',0,gate='authored_cache')

    def test_original_marker_is_the_only_mode_one_authored_capture_route(self):
        marker=capture.AUTHORED_MARKER_RETURN
        cached='user/$$current$$/Mission'
        fresh='campaigns/missions/special/Mission'
        cases=(
            (1,marker,cached+'T01.sav',1,0x5401),
            (1,marker,cached+'Z07.sav',1,0x5a07),
            (1,marker,fresh+'T01.mis',0,0),
            (1,marker,cached+'Z13.sav',0,0),
            (1,marker,cached+'Z28.sav',0,0),
            (1,marker,'user/save/MissionT01.sav',0,0),
            *((1,marker,path,-(2+i%2),0) for i,path in enumerate(capture.resume.PATHS)),
            (1,0x6bcc98,cached+'T01.sav',0,0),
            (1,0x6bcc98,'campaigns/missions/core/mission03.mis',-3,0),
            (3,marker,fresh+'T01.mis',0,0),
            (3,0x6bcc98,fresh+'T01.mis',3,0x5401),
            (2,0x6bce1d,capture.LANDSCAPE_STEM+'03.mis',2,3),
        )
        machine,symbols=capture.code(authored=True,authored_revisits=True)
        original,native=capture.transition.code()
        original=bytearray(original)
        for label,result in (('read_ack',b'\x89\xd8\xc3'),('departure_path',b'\x31\xc0\xc3')):
            start=native[label]-capture.transition.ADDRESS
            original[start:start+len(result)]=result
        original_readable=capture.transition.fidelity.alt.parent.cache.code()[1]['readable']
        for mode,caller,path,expected,selection in cases:
            with self.subTest(mode=mode,caller=hex(caller),path=path):
                destination=capture.COMMITTED if expected>0 else -expected
                probe=f'''
 pushad
 mov ebp,offset frame
 mov dword ptr [ebp+4],offset {"choice" if mode==1 else "game"}
 mov dword ptr [ebp+24],42
 mov dword ptr [ebp+36],{caller:#x}
 mov dword ptr [ebp+40],offset choice
 mov dword ptr [ebp+44],{mode}
 mov dword ptr [0x1561010],offset game
 mov dword ptr [0x156100c],42
 mov dword ptr [game],0x82db04
 mov dword ptr [game+0x14],42
 mov dword ptr [game+0x11a],{int(mode!=1)}
 call {symbols['map_selection']:#x}
 cmp eax,{destination}
 jne rejected
 cmp dword ptr [{capture.EXPECTED_MODE:#x}],{expected if expected>0 else 0}
 jne rejected
 cmp dword ptr [{capture.resume.DATA+28:#x}],{selection}
 jne rejected
 popad
 mov eax,1
 stc
 ret
rejected:
 popad
 xor eax,eax
 clc
 ret
'''
                choices='.long '+str(len(path))+'\npath: .byte '+','.join(
                    map(str,(path+'\0').encode('utf-16-le')))
                result=execute(call_address=0x181000,extras=(
                    (capture.ADDRESS,'capture','ax','.byte '+','.join(map(str,machine))),
                    (0x181000,'test_entry','ax',probe),
                    (0x182000,'map_state','aw','frame: .space 48\ngame: .space 288\nchoice: .long path\n'+choices),
                    (0x1561000,'map_lease','aw','.space 32'),
                    (capture.resume.DATA,'resume','aw','.space 264'),
                    (capture.READABLE,'readable_original','ax','mov eax,1\nret'),
                    (original_readable,'readable_story','ax','mov eax,1\nret'),
                    (capture.transition.ADDRESS,'destinations','ax','.byte '+','.join(map(str,original)))))
                self.assertEqual(result.returncode,0,result.stderr.decode())

    def probe(self,path,identity,*,gate='landscape_path'):
        machine,symbols=capture.code(authored=gate!='landscape_path')
        probe=f'''
 pushad
 mov esi,offset path
 call {symbols[gate]:#x}
 cmp esi,offset path
 jne failed
 cmp eax,{identity}
 jne failed
 popad
 mov eax,1
 stc
 ret
'''
        data='.long '+str(len(path))+'\npath: .byte '+','.join(map(str,(path+'\0').encode('utf-16-le')))
        result=execute(call_address=0x181000,extras=(
            (capture.ADDRESS,'capture','ax','.byte '+','.join(map(str,machine))),
            (0x181000,'test_entry','ax',probe),
            (0x182000,'native_path','aw',data),
            (capture.READABLE,'readable_original','ax','mov eax,1\nret')))
        self.assertEqual(result.returncode,0,result.stderr.decode())
