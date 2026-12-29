"""Validate the Windows image envelope; repair only the pinned N7 section gaps.

The original section RVAs, raw data, flags, entry point and directories stay
exact. Extending VirtualSize makes each intervening tail loader-zero-filled.
This is not a relinker or a gameplay transform.
"""
import hashlib
import struct

SOURCE_SHA = '338cb40a31eeb912e4bd2ebae4d31f7f3b315dbccf7e5a2daa9f805060344fc6'
IMAGE_SHA = '1986ac67991176efd3195820cd22d176d1e0571711f8b4849e3e3b1d97e17e23'


def require(value, message):
    if not value: raise ValueError('Windows PE: '+message)


def inspect(raw, *, adjacent=True):
    require(len(raw)>=64 and raw[:2]==b'MZ', 'DOS header required')
    pe=struct.unpack_from('<I',raw,60)[0]
    require(64<=pe<=len(raw)-24 and raw[pe:pe+4]==b'PE\0\0','PE signature required')
    machine,count,_,_,_,opt_size,flags=struct.unpack_from('<HHIIIHH',raw,pe+4)
    opt=pe+24;table=opt+opt_size
    require(machine==0x14c and flags&2 and not flags&0x2000,'i386 executable required')
    require(1<=count<=96 and opt_size==224 and table+40*count<=len(raw),'section table bounds')
    require(struct.unpack_from('<H',raw,opt)[0]==0x10b,'PE32 optional header required')
    entry=struct.unpack_from('<I',raw,opt+16)[0]
    alignment,file_alignment=struct.unpack_from('<II',raw,opt+32)
    size,headers=struct.unpack_from('<II',raw,opt+56)
    require(alignment==4096 and file_alignment==4096,'supported original alignments required')
    require(table+40*count<=headers<=len(raw) and headers%file_alignment==0,'header extent')
    require(size%alignment==0 and size>headers,'image extent')
    rows=[];gaps=[];expected=(headers+alignment-1)&-alignment;raw_end=headers
    for i in range(count):
        at=table+40*i
        name,virtual,rva,raw_size,offset,_,_,_,_,section_flags=struct.unpack_from('<8sIIIIIIHHI',raw,at)
        name=name.rstrip(b'\0').decode('ascii')
        require(rva%alignment==0 and rva>=expected,'unordered/overlapping virtual sections')
        if rva!=expected:gaps.append(dict(before=name,start=expected,end=rva))
        require(offset%file_alignment==0 and raw_size%file_alignment==0,'raw section alignment')
        require(offset>=raw_end and offset+raw_size<=len(raw),'raw section extent/overlap')
        end=(rva+max(virtual,raw_size)+alignment-1)&-alignment
        require(end<=size and end>rva,'virtual section extent')
        rows.append(dict(name=name,header=at,virtual_size=virtual,rva=rva,
                         raw_size=raw_size,raw=offset,flags=section_flags))
        expected=end;raw_end=offset+raw_size
    require(expected==size,'SizeOfImage differs from final section extent')
    require(any(s['flags']&0x20000000 and s['rva']<=entry<s['rva']+s['raw_size'] for s in rows),
            'entry point outside executable file-backed section')
    # Validate every standard data-directory range. Security is a file offset;
    # all other directories must lie in one existing, file-backed section.
    require(struct.unpack_from('<I',raw,opt+92)[0]==16,'standard directory count required')
    directories=[]
    for i in range(16):
        address,length=struct.unpack_from('<II',raw,opt+96+8*i)
        if not address and not length:continue
        require(bool(address) and bool(length),'partial data directory')
        if i==4:require(address+length<=len(raw),'certificate file extent')
        else:require(any(s['rva']<=address and address+length<=s['rva']+s['raw_size'] for s in rows),
                     'data directory outside file-backed section')
        directories.append(dict(index=i,address=address,bytes=length))
    if adjacent:require(not gaps,'nonadjacent sections: '+str(len(gaps)))
    return dict(machine=machine,optional_magic=0x10b,section_count=count,
                entry_rva=entry,size_of_image=size,section_alignment=alignment,
                file_alignment=file_alignment,sections=rows,gaps=gaps,directories=directories)


def transform(raw):
    require(hashlib.sha256(raw).hexdigest()==SOURCE_SHA,'exact frozen N7 input required')
    before=inspect(raw,adjacent=False);out=bytearray(raw);changes=[]
    for row,next_row in zip(before['sections'],before['sections'][1:]):
        end=(row['rva']+max(row['virtual_size'],row['raw_size'])+4095)&-4096
        if end<next_row['rva']:
            new=next_row['rva']-row['rva'];at=row['header']+8
            struct.pack_into('<I',out,at,new)
            changes.append(dict(section=row['name'],offset=at,
                                before=row['virtual_size'],after=new))
    result=bytes(out);inspect(result)
    require(hashlib.sha256(result).hexdigest()==IMAGE_SHA,'exact corrected image required')
    return result,dict(parent_image_sha256=SOURCE_SHA,image_sha256=IMAGE_SHA,
        header_changes=changes,changed_bytes=sum(a!=b for a,b in zip(raw,result)),
        section_payloads_unchanged=True,entry_rvas_flags_directories_unchanged=True)
