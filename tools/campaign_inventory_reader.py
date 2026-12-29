"""Read-only, bounded native Inventory/Collectable observations.

Use only with C9/derived images pinned by the existing owned supervisor.
The caller supplies its guarded process reader; this module opens no
process, writes no game memory and invokes no native method. Layouts are grounded
in the installed engine and FTSE Inventory/Collectable references. An unchanged
re-read qualifies one inventory observation, not a whole-frame/peer comparison.
"""
import math
import struct

INVENTORY=0x818af8
# Native Collectable subclasses from the local FTSE entity headers.
ITEM_TYPES={
    0x80ca88: 'VehicleController',
    0x81b4e8: 'Ammo',
    0x81bd44: 'Armour',
    0x81c5a0: 'Book',
    0x81ce10: 'Consumable',
    0x81d674: 'Geiger',
    0x81ded0: 'GenericItem',
    0x81e72c: 'Holodisk',
    0x81ef88: 'Keys',
    0x81f7e4: 'Lockpick',
    0x820040: 'RepairObject',
    0x82089c: 'SkillConsumable',
    0x8210f8: 'Trap',
    0x821958: 'TrapTrigger',
    0x8221b4: 'VehicleWeapon',
    0x822a04: 'Weapon',
    0x823288: 'CaptureInvItem',
}


def inventory(mem,world,ident,*,limit=256):
    """Resolve stable handles, exact circular links and native stack quantities."""
    if type(world) is not int or not 0x10000<=world<2**32-0x800:
        raise ValueError('Bounded native World required')
    if type(ident) is not int or not 0<ident<2**32 or type(limit) is not int or not 1<=limit<=512:
        raise ValueError('Bounded inventory identity/read limit required')
    checks={}
    def read(at,n):
        if type(at) is not int or not 0x10000<=at<2**32 or not 0<n<=512 or at+n>2**32:
            raise ValueError('Bounded native inventory span required')
        raw=mem.read(at,n)
        if len(raw)!=n:raise ValueError('Truncated native inventory span')
        old=checks.setdefault((at,n),raw)
        if raw!=old:raise ValueError('Inventory changed during observation')
        return raw
    def u32(at):return struct.unpack('<I',read(at,4))[0]
    header=read(world+0x743,18)
    begin,end,cap,_,dummy=struct.unpack('<IIIHI',header)
    if not (0x10000<=begin<=end<=cap<2**32 and (end-begin)%8==0 and
            (cap-begin)%8==0 and 0<(end-begin)//8<=65536 and (cap-begin)//8<=65536 and dummy):
        raise ValueError('Native inventory registry bounds differ')
    def entity(full_id):
        slot,generation=full_id>>16,full_id&0xffff
        if not slot or slot*8+8>end-begin:raise ValueError('Inventory entity outside native registry')
        at,_,actual=struct.unpack('<IHH',read(begin+slot*8,8))
        if not at or at==dummy or generation!=actual or u32(at+0x146)!=full_id:
            raise ValueError('Inventory entity generation/identity differs')
        return at
    def name(at):
        ptr=u32(at+0x152);raw=bytearray()
        for i in range(97):
            unit=read(ptr+2*i,2)
            if unit==b'\0\0':return bytes(raw).decode('utf-16-le')
            if i==96:break
            raw+=unit
        raise ValueError('Bounded terminated native item key required')
    counter_before=mem.u32(world+0x2eb)
    at=entity(ident)
    if u32(at)!=INVENTORY:raise ValueError('Native Inventory object required')
    sentinel=u32(at+0x1a9);count=u32(at+0x1ad)
    if count>limit:raise ValueError('Native inventory item limit exceeded')
    first,tail,_=struct.unpack('<III',read(sentinel,12))
    node=first;prior=sentinel;seen=set();ids=set();items=[]
    for _ in range(count):
        if node==sentinel or node in seen:raise ValueError('Native inventory cycle/count differs')
        seen.add(node);nxt,prev,item=struct.unpack('<III',read(node,12))
        if prev!=prior or item in ids:raise ValueError('Native inventory links/item uniqueness differ')
        ids.add(item);obj=entity(item);vtable=u32(obj)
        if vtable not in ITEM_TYPES:raise ValueError(f'Unsupported native Collectable vtable {vtable:#x}')
        raw=read(obj+0x1a5,21)
        weight=struct.unpack_from('<f',raw,4)[0]
        qty,nonloot=struct.unpack_from('<ii',raw,8)
        value=struct.unpack_from('<i',raw,17)[0]
        if not (0<=qty<=10**9 and 0<=nonloot<=10**9 and qty+nonloot>0 and
                math.isfinite(weight) and 0<=weight<=10**6 and value>=0):
            raise ValueError('Native Collectable quantities/weight/value differ')
        items.append(dict(full_id=item,key=name(obj),kind=ITEM_TYPES[vtable],
                          count=qty,nonlootable_count=nonloot,total_count=qty+nonloot,
                          weight=weight,value_base=value))
        prior,node=node,nxt
    if node!=sentinel or prior!=tail:
        raise ValueError('Native inventory terminal links/count differ')
    if mem.u32(0x8bc564)!=world or any(mem.read(a,n)!=raw for (a,n),raw in checks.items()):
        raise ValueError('Native inventory changed during final re-read')
    return dict(inventory_full_id=ident,entry_count=count,items=items,
                world_counter_before=counter_before,world_counter_after=mem.u32(world+0x2eb),
                limits='Stable re-read of one inventory only; no equipped/loaded-ammo/currency semantics or peer/frame synchronization claim.')
