"""Malformed lists/handles and concurrent changes must not yield inventory proof."""
import struct
import unittest
from tools import campaign_inventory_reader as p

class Memory:
    def __init__(self):self.data=bytearray(0x20000);self.flip=None
    def put(self,at,fmt,*values):struct.pack_into(fmt,self.data,at-0x10000,*values)
    def read(self,at,n):
        if not 0x10000<=at<=at+n<=0x30000:raise ValueError('Unmapped fixture span')
        raw=bytes(self.data[at-0x10000:at-0x10000+n])
        if self.flip==(at,n):self.data[at-0x10000]^=1;self.flip=None
        return raw
    def u32(self,at):
        if at==0x8bc564:return 0x10000
        return struct.unpack('<I',self.read(at,4))[0]


def fixture():
    m=Memory();m.put(0x10743,'<IIIHI',0x11000,0x11020,0x11020,0,0x12000)
    m.put(0x11008,'<IHH',0x13000,0,1);m.put(0x11010,'<IHH',0x14000,0,2)
    m.put(0x13000,'<I',p.INVENTORY);m.put(0x13146,'<I',0x10001)
    m.put(0x131a9,'<II',0x15000,1);m.put(0x15000,'<III',0x15100,0x15100,0)
    m.put(0x15100,'<III',0x15000,0x15000,0x20002)
    m.put(0x14000,'<I',0x81b4e8);m.put(0x14146,'<I',0x20002);m.put(0x14152,'<I',0x16000)
    name='ammo9mm\0'.encode('utf-16-le');m.data[0x6000:0x6000+len(name)]=name
    m.put(0x141a9,'<fiiBi',0.1,7,2,1,3)
    return m

class InventoryReader(unittest.TestCase):
    def test_real_stack_fields_and_empty_inventory(self):
        m=fixture();r=p.inventory(m,0x10000,0x10001);self.assertEqual(r['items'][0]['total_count'],9);self.assertEqual(r['items'][0]['key'],'ammo9mm');self.assertEqual(r['items'][0]['value_base'],3);self.assertAlmostEqual(r['items'][0]['weight'],0.1)
        m.put(0x131ad,'<I',0);m.put(0x15000,'<III',0x15000,0x15000,0)
        self.assertEqual(p.inventory(m,0x10000,0x10001)['items'],[])
    def test_wrong_generation_and_native_identity_rejected(self):
        for at,fmt,value in ((0x1100e,'<H',2),(0x14146,'<I',99),(0x14000,'<I',0x12345678)):
            with self.subTest(at=at):
                m=fixture();m.put(at,fmt,value)
                with self.assertRaises(ValueError):p.inventory(m,0x10000,0x10001)
    def test_cycles_wrong_counts_reverse_links_and_bad_quantities_rejected(self):
        for at,value in ((0x15100,0x15100),(0x15104,0x15004),(0x131ad,2),(0x141ad,0xffffffff)):
            with self.subTest(at=at):
                m=fixture();m.put(at,'<I',value)
                with self.assertRaises(ValueError):p.inventory(m,0x10000,0x10001)
    def test_changed_inventory_and_unmapped_names_rejected(self):
        m=fixture();m.flip=(0x15100,12)
        with self.assertRaises(ValueError):p.inventory(m,0x10000,0x10001)
        m=fixture();m.put(0x14152,'<I',0xfffffff0)
        with self.assertRaises(ValueError):p.inventory(m,0x10000,0x10001)
