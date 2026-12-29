"""Normal Recruits cache minus-one transaction; no UI or network authority.

prepare(ECX=World,EAX=removed fullID), commit(ECX=same World), cancel().
Reuse the accepted native record copies, ownership permutation, index setter
and destruction. Commit accepts exactly the prepared union minus the named
Actor; every surviving record remains exact. The caller must hold both peers,
authenticate stock dismissal and never cancel/retry after native mutation.
The existing assignment cache storage is shared, so actions must be serialized.
"""
from functools import lru_cache

from tools import campaign_assignment_cache as cache
from tools import campaign_unified_sources as pe
from tools.campaign_freeport_debrief_patch import assemble

ADDRESS,DATA=0x15fa000,cache.DATA
TARGET,ROW,MASK=1024,1028,1032


def replace_once(source,old,new):
    if source.count(old)!=1:raise ValueError('Exact accepted cache seam required: '+repr(old))
    return source.replace(old,new,1)


@lru_cache(maxsize=1)
def source():
    with pe.capture() as emitted:cache.code()
    text=next(s.text for s in emitted if s.address==cache.ADDRESS)
    text=replace_once(text,'prepare:\n pushfd\n pushad\n cld',f'''prepare:
 pushfd
 pushad
 cld
 mov [D+{TARGET}],eax''')
    text=replace_once(text,''' cmp dword ptr [D+12],0
 je failed
 # Keep exact descriptor ownership;''',f''' cmp dword ptr [D+12],2
 jb failed
 xor ebx,ebx
find_removed:
 cmp ebx,[D+12]
 jae failed
 imul eax,ebx,20
 mov eax,[D+128+eax]
 cmp eax,[D+{TARGET}]
 je removed_found
 inc ebx
 jmp find_removed
removed_found:
 mov [D+{ROW}],ebx
 mov ecx,[D+12]
 mov eax,1
 shl eax,cl
 dec eax
 btr eax,ebx
 mov [D+{MASK}],eax
 # Keep exact descriptor ownership;''')
    text=replace_once(text,'''unchanged_record:
 imul eax,ebx,20
 mov eax,[D+128+eax+8]
 call record_valid
 test eax,eax
 jz failed''',f'''unchanged_record:
 imul eax,ebx,20
 mov eax,[D+128+eax+8]
 call record_valid
 test eax,eax
 jz failed
 cmp ebx,[D+{ROW}]
 je next_unchanged_record''')
    text=replace_once(text,''' inc ebx
 cmp ebx,[D+12]
 jb unchanged_record''','''next_unchanged_record:
 inc ebx
 cmp ebx,[D+12]
 jb unchanged_record''')
    text=replace_once(text,''' # census has validated every destination before the first publication write.
 xor ebx,ebx''',''' # census has validated every destination before the first publication write.
 mov dword ptr [D],3
 xor ebx,ebx''')
    text=replace_once(text,'''cancel:
 pushfd
 pushad
 cld
 call cleanup''','''cancel:
 pushfd
 pushad
 cld
 cmp dword ptr [D],1
 jne cancel_refused
 call cleanup''')
    text=replace_once(text,'''failed:
 mov dword ptr [D],14''','''cancel_refused:
 mov dword ptr [esp+28],0
 popad
 popfd
 ret
failed:
 mov dword ptr [D],14''')
    text=replace_once(text,'''post_actor:
 xor eax,eax''',f'''post_actor:
 cmp ecx,[D+{TARGET}]
 je invalid
 xor eax,eax''')
    text=replace_once(text,''' mov eax,[D+96]
 add eax,[D+100]
 cmp eax,[D+12]
 jne invalid
 mov eax,1''',f''' mov eax,[D+96]
 add eax,[D+100]
 cmp dword ptr [D+24],0
 jne census_removed
 cmp eax,[D+12]
 jne invalid
 jmp census_complete
census_removed:
 inc eax
 cmp eax,[D+12]
 jne invalid
 mov eax,[D+40]
 cmp eax,[D+{MASK}]
 jne invalid
census_complete:
 mov eax,1''')
    return text


@lru_cache(maxsize=1)
def code():
    machine,labels=assemble(source(),ADDRESS,'prepare')
    if len(machine)>4096:raise ValueError('Bounded native cache compaction page required')
    return machine,labels
