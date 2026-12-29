"""Pin the private encounter return overlay and its unchanged parent paths."""

from pathlib import Path
import struct
import unittest

from tools import campaign_encounter_return_image as image
from tools import campaign_unified_sources as pe


PARENT = (Path(__file__).resolve().parents[1]/'poc/alpha02-goal08/work'/
          'winpe7-encounter-location-eight-retest/host-game/BOS.exe')


class EncounterReturnImage(unittest.TestCase):
    def test_only_exact_parent_has_an_overlay(self):
        with self.assertRaisesRegex(ValueError, 'Exact reviewed'):
            image.overlay(b'MZ' + bytes(4094))

    @unittest.skipUnless(PARENT.is_file(), 'private exact parent image required')
    def test_parent_delta_is_limited_to_original_hooks_headers_and_rx_tail(self):
        parent = PARENT.read_bytes()
        result, report = image.overlay(parent)
        self.assertEqual(pe.sha(parent),image.PARENT_SHA)
        self.assertEqual(pe.sha(result),report['image_sha256'])
        self.assertEqual(len(result),len(parent)+image.SIZE)
        _, optional, table = pe.pe._headers(parent)
        sections = pe.sections(parent)
        last_header = table+(len(sections)-1)*40
        spans = [(last_header+8,4),(last_header+16,4),(optional+4,4),(optional+56,4)]
        mapped = {s.name:s for s in pe.sections(result)}
        self.assertEqual(mapped['.rtfp'].size,sections[-1].size+image.SIZE)
        self.assertEqual(mapped['.rtfp'].flags,0x60000020)
        self.assertEqual(mapped['.btermst'],next(s for s in sections if s.name=='.btermst'))
        for hook in report['hooks']:
            site,size = hook['address'],hook['size']
            offset = image.lifecycle.offset(parent,site,size)
            self.assertEqual(parent[offset:offset+size].hex(),hook['before'])
            self.assertEqual(site+5+struct.unpack_from('<i',result,offset+1)[0],hook['router'])
            self.assertEqual(result[offset+5:offset+size],b'\x90'*(size-5))
            self.assertTrue(image.ADDRESS <= hook['router'] < image.ADDRESS+image.SIZE)
            spans.append((offset,size))
        expected = [(h[0],h[1]) for h in image.ROUTES]
        expected += [('active_map',address) for address in (0x158052c,0x158061a,0x15b002b)]
        self.assertEqual([(h['name'],h['address']) for h in report['hooks']],expected)
        reverted = bytearray(result[:len(parent)])
        for at,size in spans:
            reverted[at:at+size] = parent[at:at+size]
        self.assertEqual(reverted,parent)
        for h in report['helpers']:
            at = len(parent)+h['address']-image.ADDRESS
            self.assertEqual(pe.sha(result[at:at+h['size']]),h['sha256'])
