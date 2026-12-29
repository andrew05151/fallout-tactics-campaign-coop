"""The bounded copy matcher: express one program as copies from another plus the bytes that are new."""
from collections import defaultdict


def copy_operations(sources,target, *, block=8,max_insert=128):
    """Deterministic bounded source-aligned copies; no full proprietary records."""
    index = defaultdict(list)
    for name,raw in sources.items():
        for at in range(0,len(raw)-block+1,block):
            candidates = index[raw[at:at+block]]
            if len(candidates)<8: candidates.append((name,at))
    operations, literal = [],bytearray()
    cursor = work = 0
    def flush():
        nonlocal literal
        for at in range(0,len(literal),max_insert):
            operations.append({'insert':bytes(literal[at:at+max_insert]).hex()})
        literal = bytearray()
    while cursor<len(target):
        best_name,best_at,best_size = None,0,0
        for name,at in index.get(target[cursor:cursor+block],()):
            source = sources[name]; size=block; maximum=min(len(source)-at,len(target)-cursor)
            while size+4096<=maximum:
                work+=4096
                if work>256*1024*1024: raise ValueError('Delta generation work bound exceeded')
                if source[at+size:at+size+4096] != target[cursor+size:cursor+size+4096]: break
                size+=4096
            while size<maximum and source[at+size]==target[cursor+size]: size+=1
            if size>best_size: best_name,best_at,best_size=name,at,size
        if best_size:
            flush()
            if operations and 'copy' in operations[-1] and operations[-1]['copy'][0]==best_name and sum(operations[-1]['copy'][1:])==best_at:
                operations[-1]['copy'][2]+=best_size
            else: operations.append({'copy':[best_name,best_at,best_size]})
            cursor+=best_size
        else: literal.append(target[cursor]); cursor+=1
    flush()
    return operations
