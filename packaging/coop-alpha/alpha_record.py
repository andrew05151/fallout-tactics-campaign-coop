#!/usr/bin/env python3
"""Resident local co-op recorder. Standard library only; no network or game commands.

Launch with --background for a recorder independent of the calling terminal.
Only the exact owned child and diagnostic DLL control words may be written.
"""
import argparse
import base64
from bisect import bisect_right
import ctypes
from datetime import datetime, timezone
import gzip
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
import zlib

HERE=Path(__file__).resolve().parent
FORMAT='fot-alpha-recording-1'
WORLD_SLOT=0x8bc564
CAPACITY,RECORD_BYTES,MAX_RECORDS=8192,1532,2000000
NATIVE_SECONDS,NATIVE_BYTES=1200,4*1024**3
MAX_LINE=128*1024
MAX_ARCHIVE_BYTES=5*1024**3
SESSION_NAME=re.compile(r'(host|guest|solo)-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}\Z')
MEMBER_NAME=re.compile(r'(manifest\.json|console\.log|(?:events|native)-[0-9]{6}\.jsonl\.gz(?:\.part)?|recovery-[0-9a-f]{12}\.(?:json|gz\.part)|marker-[0-9a-f]{12}\.json(?:\.part)?)\Z')


class Subreaper:
    """Existing child_access_probe.Subreaper: process-local Wine orphan adoption."""
    def __enter__(self):
        if os.getuid()==0 or os.getuid()!=os.geteuid():raise PermissionError('ordinary unprivileged user required')
        self.libc=ctypes.CDLL(None,use_errno=True);previous=ctypes.c_int()
        self._prctl(37,ctypes.byref(previous));self.previous=previous.value
        self._prctl(36,1);return self
    def _prctl(self,option,value):
        if self.libc.prctl(option,value,0,0,0)!=0:
            error=ctypes.get_errno();raise OSError(error,os.strerror(error))
    def __exit__(self,*unused):self._prctl(36,self.previous)


def require(ok,why):
    if not ok:raise ValueError(why)


def utc():return datetime.now(timezone.utc).isoformat()


def canonical(value):return (json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()


def sha(raw):return hashlib.sha256(raw).hexdigest()


def signature(value):return (value.st_dev,value.st_ino,value.st_size,value.st_mtime_ns,value.st_ctime_ns)


def same_open_file(path_info,handle_info):
    # Windows may return different creation times through stat and fstat.
    if os.name=='nt':return signature(path_info)[:-1]==signature(handle_info)[:-1]
    return signature(path_info)==signature(handle_info)


REPARSE_POINT=0x400
# IO_REPARSE_TAG_CLOUD and IO_REPARSE_TAG_CLOUD_1 ... _CLOUD_F (0x9000001A, 0x9000101A ... 0x9000F01A): the placeholders of the Windows
# Cloud Files sync engines (OneDrive Files On-Demand).  The nibble of 0x0000F000 selects the member of the family.
REPARSE_CLOUD,REPARSE_CLOUD_MASK=0x9000001A,0xFFFF0FFF


def redirects(info):
    """True when this path component can send a write somewhere else: a symlink, or any Windows reparse point except the Cloud Files
    family, which keeps the data at the same path (OneDrive's redirected Desktop carries one).  Symlinks, mount points (junctions),
    other name surrogates, other filter tags and a reparse point whose tag is not reported are all refused."""
    if stat.S_ISLNK(info.st_mode):return True
    if not getattr(info,'st_file_attributes',0)&REPARSE_POINT:return False
    tag=getattr(info,'st_reparse_tag',None)
    return type(tag)is not int or tag&REPARSE_CLOUD_MASK!=REPARSE_CLOUD


def safe_path(value):
    path=Path(value).absolute()
    require('..' not in path.parts and not str(path).startswith(('//','\\\\')),'Local path without traversal required')
    for p in (path,*path.parents):
        try:info=p.lstat()
        except FileNotFoundError:continue
        require(not redirects(info),'Symlink/reparse path refused: '+str(p))
    return path


def regular(path,limit=16*1024*1024):
    path=safe_path(path);before=path.stat()
    require(stat.S_ISREG(before.st_mode) and before.st_nlink==1 and before.st_size<=limit,'Bounded independent regular file required')
    with path.open('rb') as f:
        opened=os.fstat(f.fileno())
        require(same_open_file(before,opened),'File changed before open')
        raw=f.read(limit+1);require(len(raw)<=limit and signature(os.fstat(f.fileno()))==signature(opened),'File changed during read')
    require(signature(path.stat())==signature(before),'File changed after read');return raw


def document(raw):
    def pairs(values):
        result={}
        for k,v in values:
            require(k not in result,'Duplicate JSON key');result[k]=v
        return result
    require(len(raw)<=2*1024*1024,'JSON document bound')
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:require(False,'Nonfinite JSON'))


def atomic_json(path,value):
    path=safe_path(path);temp=path.with_name('.'+path.name+'-'+uuid.uuid4().hex)
    with temp.open('xb') as f:f.write(canonical(value));f.flush();os.fsync(f.fileno())
    os.replace(temp,path)


def module(name):
    spec=importlib.util.spec_from_file_location(name,HERE/(name+'.py'))
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result


LOG_FOLDER='Fallout Tactics Co-op Logs'


def log_places():
    """Where the automatic logs go, best first: the Desktop the shell reports (a OneDrive-redirected Desktop included), the profile's
    Desktop, the user profile folder and the temporary folder.  This does not inspect or log account contents."""
    if os.name=='nt':
        try:
            buffer=ctypes.create_unicode_buffer(32768)
            if ctypes.windll.shell32.SHGetFolderPathW(None,0x10,None,0,buffer)==0 and buffer.value:yield Path(buffer.value)
        except (OSError,AttributeError):pass
    yield Path.home()/'Desktop'
    yield Path.home()
    yield Path(tempfile.gettempdir())


def default_logs():
    """The log folder: ``Fallout Tactics Co-op Logs`` in the first place that is allowed (no symlink or junction in its path; a OneDrive
    Cloud Files Desktop is allowed) and can be written.  A Desktop that is missing, read-only or redirected through a link must not stop
    the game from starting: the next place is used and the launcher's console says where."""
    skipped=[]
    for place in log_places():
        try:
            folder=safe_path(place/LOG_FOLDER);folder.mkdir(parents=True,exist_ok=True)
            probe=folder/('.write-test-'+uuid.uuid4().hex)
            with probe.open('xb')as handle:handle.write(b'0')
            try:probe.unlink()
            except OSError:pass
        except (OSError,ValueError) as failure:
            skipped.append(str(place)+' ('+str(failure)[:160]+')');continue
        if skipped:
            print('Co-op: the usual log folder cannot be used: '+'; '.join(skipped)+'. Logs go to '+str(folder)+' instead.',
                  file=sys.stderr,flush=True)
        return folder
    raise OSError('No folder for the automatic logs can be written: '+'; '.join(skipped))


def publish_result(root,archive_path,status,error=None):
    """Persistent result plus an optional, non-interactive OS notification (Linux only: on Windows the launcher window reports it,
    and a hidden PowerShell process is what antivirus programs distrust)."""
    result=dict(status=status,utc=utc(),archive=str(archive_path) if archive_path else None,
                bytes=archive_path.stat().st_size if archive_path else None,error=error)
    try:atomic_json(safe_path(root/'Latest session.json'),result)
    except (OSError,ValueError) as failure:print('Co-op result status write failed: '+str(failure),file=sys.stderr,flush=True)
    if os.environ.get('FOT_ALPHA_NOTIFICATIONS','1')=='0' or os.name=='nt' or not shutil.which('notify-send'):return
    title='Fallout Tactics co-op logs ready' if archive_path else 'Fallout Tactics recording failure'
    message=(str(archive_path)+' ('+str(result['bytes'])+' bytes)' if archive_path else str(root))
    if error:message+='; '+error
    try:
        subprocess.Popen(['notify-send','--app-name=Fallout Tactics: Co-op 1.4','--expire-time=15000','--',title,message],
                         stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                         start_new_session=True,close_fds=True)
    except OSError as failure:print('Co-op notification unavailable: '+str(failure)+'; see '+str(root/'Latest session.json'),file=sys.stderr,flush=True)


class Segments:
    """Small independent gzip members; durable batches precede ring acknowledgment."""
    def __init__(self,folder,prefix,max_bytes=16*1024*1024):
        require(prefix in ('events','native'),'Fixed stream name required')
        self.folder,self.prefix,self.maximum=folder,prefix,max_bytes
        self.number,self.file,self.gz,self.size=0,None,None,0
        self.closed=[]          # (path, uncompressed bytes) of the finished segments, oldest first
        self.synced=0.0
        self.open()

    def open(self):
        self.number+=1;require(self.number<=999999,'Segment count limit')
        self.path=self.folder/f'{self.prefix}-{self.number:06}.jsonl.gz.part'
        self.file=self.path.open('xb');self.gz=gzip.GzipFile(fileobj=self.file,mode='wb',compresslevel=1,mtime=0)
        self.size=0;self.started=time.monotonic()

    def write(self,row):
        raw=canonical(row);require(len(raw)<=MAX_LINE,'Recording row too large')
        if self.size and (self.size+len(raw)>self.maximum or time.monotonic()-self.started>=60):
            self.close();self.open()
        require(self.gz.write(raw)==len(raw),'Short gzip write');self.size+=len(raw)
        return len(raw)

    # Forcing every row to disk cost about 8 ms each (worst almost a second) in the loop that also serves Loads and
    # checkpoints.  The rows always reach the operating system, so they survive a launcher crash; the disk write is
    # forced only every few seconds and at rows that matter.
    SYNC_SECONDS=3.0

    def flush(self,sync=True):
        self.gz.flush();self.file.flush()
        if sync or time.monotonic()-self.synced>=self.SYNC_SECONDS:
            os.fsync(self.file.fileno());self.synced=time.monotonic()

    def drop_oldest(self):
        """Delete the oldest finished segment; the uncompressed bytes freed, or None when there is none."""
        if not self.closed:return None
        path,size=self.closed.pop(0);path.unlink()
        return size

    def checkpoint(self):
        self.close();self.open()

    def close(self):
        if self.file is None:return
        self.gz.close();self.file.flush();os.fsync(self.file.fileno());self.file.close()
        final=self.path.with_suffix('');require(not final.exists(),'Segment collision')
        os.rename(self.path,final);self.file=self.gz=None
        self.closed.append((final,self.size))


def archive(folder,root,reason):
    """Archive only recorder-owned flat names, never game files or arbitrary paths."""
    folder=safe_path(folder);root=safe_path(root)
    require(SESSION_NAME.fullmatch(folder.name) and folder.parent==root/'sessions','Owned session path required')
    paths=[];total=0
    for path in sorted(folder.iterdir()):
        # Atomic manifest temporary files are incomplete bookkeeping, not logs.
        if path.name.startswith('.manifest.json-'):continue
        require(MEMBER_NAME.fullmatch(path.name),'Unexpected session member: '+path.name)
        info=path.lstat();require(stat.S_ISREG(info.st_mode) and info.st_nlink==1,'Archive special file refused')
        total+=info.st_size;require(total<=MAX_ARCHIVE_BYTES,'Archive input budget exceeded');paths.append(path)
    require(len(paths)<=20000,'Archive member limit')
    name=f'{folder.name}-{reason}-{uuid.uuid4().hex[:8]}.zip'
    require(re.fullmatch(r'[a-z0-9TZ-]+\.zip',name),'Archive name refused')
    final=root/name;temporary=root/(name+'.part')
    with zipfile.ZipFile(temporary,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as z:
        for path in paths:
            before=path.stat();z.write(path,folder.name+'/'+path.name)
            # console.log may advance while a live checkpoint is archived; its
            # native/event segments and atomically published manifest are fixed.
            if path.name!='console.log':require(signature(path.stat())==signature(before),'Recording changed during archive')
    with temporary.open('r+b') as f:f.flush();os.fsync(f.fileno())
    require(not final.exists(),'Archive destination collision');os.rename(temporary,final)
    print('Co-op logs: '+str(final)+' ('+str(final.stat().st_size)+' bytes)',file=sys.stderr,flush=True)
    manifest=document(regular(folder/'manifest.json',2*1024*1024))
    publish_result(root,final,manifest.get('status',reason),manifest.get('error'))
    return final


def recover_parts(folder):
    """Preserve originals; salvage only complete valid JSON rows to a NEW segment."""
    report=[]
    for path in sorted(folder.glob('*.gz.part')):
        require(MEMBER_NAME.fullmatch(path.name),'Unknown partial segment')
        if path.name.startswith('recovery-'):
            # A recovery interrupted before publication is derived evidence.
            # Keep it, and reconstruct again from the original canonical stream.
            report.append(dict(original=path.name,derived_recovery_tail_retained=True))
            continue
        # Stable destination makes recovery idempotent across an interruption
        # between successful segment publication and manifest publication.
        destination=path.with_suffix('')
        if destination.exists():
            count=size=0
            with gzip.open(destination,'rb') as existing:
                while True:
                    line=existing.readline(MAX_LINE+1)
                    if not line:break
                    require(len(line)<=MAX_LINE and line.endswith(b'\n'),'Invalid prior recovered segment')
                    document(line);count+=1;size+=len(line)
                    require(count<=MAX_RECORDS+100000 and size<=NATIVE_BYTES,'Prior recovery output limit')
            report.append(dict(original=path.name,recovered=destination.name,complete_rows=count,previously_recovered=True))
            continue
        temporary=folder/('recovery-'+uuid.uuid4().hex[:12]+'.gz.part')
        decoder=zlib.decompressobj(16+zlib.MAX_WBITS);pending=b'';count=size=0;failed=None
        with path.open('rb') as source,temporary.open('xb') as raw:
            with gzip.GzipFile(fileobj=raw,mode='wb',compresslevel=1,mtime=0) as out:
                try:
                    while True:
                        block=source.read(65536)
                        if not block:break
                        while block:
                            chunk=decoder.decompress(block,4*1024*1024);block=decoder.unconsumed_tail
                            pending+=chunk;size+=len(chunk)
                            require(size<=NATIVE_BYTES and len(pending)<=8*1024*1024,'Recovery output limit')
                            while b'\n' in pending:
                                line,pending=pending.split(b'\n',1)
                                require(len(line)<=MAX_LINE,'Recovery row limit');document(line)
                                out.write(line+b'\n');count+=1;require(count<=MAX_RECORDS+100000,'Recovery row count limit')
                except (ValueError,zlib.error,json.JSONDecodeError) as error:failed=type(error).__name__+': '+str(error)
            raw.flush();os.fsync(raw.fileno())
        require(not destination.exists(),'Recovered segment publication collision');os.rename(temporary,destination)
        report.append(dict(original=path.name,recovered=destination.name,complete_rows=count,
                           original_gzip_complete=decoder.eof,dropped_tail_bytes=len(pending),error=failed))
    return report


def linux_identity(pid):
    root=Path('/proc')/str(pid);raw=(root/'stat').read_text();fields=raw.rsplit(')',1)[1].split()
    return dict(pid=pid,starttime=int(fields[19]),ppid=int(fields[1]),state=fields[0],uid=root.stat().st_uid)


def recorder_alive(identity):
    try:
        if identity['platform']=='linux':
            actual=linux_identity(identity['pid'])
            return actual['starttime']==identity['starttime'] and actual['uid']==os.getuid() and actual['state']!='Z'
        if os.name!='nt':return False
        process=WindowsProcess(identity['pid'])
        try:return process.creation==identity['creation'] and process.alive()
        finally:process.close()
    except (OSError,ValueError,KeyError):return False


def own_identity():
    if os.name=='nt':
        p=WindowsProcess(os.getpid())
        try:return dict(platform='windows',pid=os.getpid(),creation=p.creation)
        finally:p.close()
    return dict(platform='linux',pid=os.getpid(),starttime=linux_identity(os.getpid())['starttime'])


def recover_previous(root):
    sessions=safe_path(root/'sessions');sessions.mkdir(parents=True,exist_ok=True)
    for folder in sorted(sessions.iterdir()):
        if not SESSION_NAME.fullmatch(folder.name):continue
        try:
            manifest=document(regular(folder/'manifest.json',2*1024*1024))
            if manifest.get('format')!=FORMAT:continue
            running=manifest.get('status')=='running'
            if running and recorder_alive(manifest['recorder']):continue
            if not running and not manifest.get('archive_pending'):continue
            if running:
                evidence=recover_parts(folder)
                # A crashed recorder's game may still run. Never attach or modify it.
                manifest.update(status='recorder_interrupted',recovered_utc=utc(),recovery=evidence,
                                native_coverage_complete=False,recovery_limit='No live attachment; final unacknowledged ring tail may be lost.')
            manifest['archive_pending']=True
            atomic_json(folder/'manifest.json',manifest)
            published=archive(folder,root,'recovered')
            manifest.update(archive_pending=False,last_archive=published.name)
            atomic_json(folder/'manifest.json',manifest)
        except (OSError,ValueError,KeyError,zlib.error,zipfile.BadZipFile) as error:
            print('Co-op recovery failed for '+folder.name+': '+str(error),file=sys.stderr,flush=True)


def map_span(rows,starts,address,size):
    """Same overlapping regions as the original linear predicate, indexed."""
    at=max(0,bisect_right(starts,address)-1);result=[];end=address+size
    while at<len(rows) and rows[at]['start']<end:
        row=rows[at]
        if row['end']>address:result.append(row)
        at+=1
    return result


class LinuxProcess:
    """Only a newly launched child with same-UID ancestry; no attach fallback."""
    def __init__(self,pid,app):
        self.pid,self.app=pid,app;self.identity=linux_identity(pid);self.fd=None;self._map_cache=None;self._map_starts=None;self._map_deadline=0
        self.check();self.fd=os.open(f'/proc/{pid}/mem',os.O_RDWR|os.O_CLOEXEC)

    def check(self,fresh=False):
        actual=linux_identity(self.pid)
        require(actual['starttime']==self.identity['starttime'] and actual['uid']==os.getuid()
                and actual['state']!='Z','Owned game identity changed')
        ancestor=actual
        for _ in range(64):
            if ancestor['ppid']==os.getpid():break
            require(ancestor['ppid']>1,'Game no longer has recorder ancestry')
            ancestor=linux_identity(ancestor['ppid'])
        else:raise ValueError('Owned process ancestry depth exceeded')
        path=self.app/'BOS.exe';info=path.stat()
        # Alpha 5: the same 0.1 s parsed map that readable() uses (a Wine process has thousands of mappings and check()
        # runs before every observation: 3.3 s of 8.7 s launcher work per transition).  Identity, ancestry and the
        # exact BOS.exe mapping are still checked on every call.  A control write reads the current maps (fresh=True; Sol
        # review of c4, finding 7), which also refreshes the snapshot its readable() check then uses.
        if fresh:self._map_deadline=0
        rows=self.cached_maps();matches=[r for r in rows if r['path']==str(path) and r['inode']==info.st_ino]
        require(matches and any(r['start']==0x400000 and r['offset']==0 for r in matches),'Exact child BOS mapping missing')
        return actual

    def maps(self):
        limit=2*1024*1024
        path=Path(f'/proc/{self.pid}/maps')
        # Procfs can return a short read and mappings can change before EOF.
        # Reopen after overlap so an inconsistent snapshot is never used.
        for _ in range(3):
            with path.open('rb') as mappings:
                raw=mappings.read(limit+1)
            require(len(raw)<=limit,'Process mapping bound')
            require(raw.endswith(b'\n'),'Complete process mapping lines required')
            rows=[]
            for line in raw.decode().splitlines():
                values=line.split(None,5);low,high=values[0].split('-')
                rows.append(dict(start=int(low,16),end=int(high,16),read='r' in values[1],write='w' in values[1],
                                 execute='x' in values[1],offset=int(values[2],16),inode=int(values[4]),
                                 path=values[5] if len(values)>5 else '',device=values[3]))
            if all(r['start']<r['end'] and (i==0 or rows[i-1]['end']<=r['start']) for i,r in enumerate(rows)):
                return rows
        raise ValueError('Ordered nonoverlapping process maps required')

    def cached_maps(self):
        if self._map_cache is None or time.monotonic()>=self._map_deadline:
            self._map_cache=self.maps();self._map_starts=[r['start'] for r in self._map_cache];self._map_deadline=time.monotonic()+.1
        return self._map_cache

    def readable(self,address,size):
        self.cached_maps()
        cursor=address
        for row in map_span(self._map_cache,self._map_starts,address,size):
            require(row['start']<=cursor<row['end'] and row['read'],'Unmapped/unreadable process span')
            cursor=min(row['end'],address+size)
            if cursor==address+size:return
        raise ValueError('Unmapped process span')

    def read(self,address,size):
        require(type(address) is int and type(size) is int and 0<address<address+size<=2**32 and size<=524288,'Process read bounds')
        self.readable(address,size);raw=os.pread(self.fd,size,address)
        require(len(raw)==size,'Short process read');return raw

    def _write_control(self,address,raw):
        self.check(fresh=True);self.readable(address,len(raw))
        require(os.pwrite(self.fd,raw,address)==len(raw),'Short DLL control write')

    def module(self,name):
        path=self.app/name;info=path.stat()
        rows=[r for r in self.maps() if r['path']==str(path) and r['offset']==0 and r['inode']==info.st_ino]
        require(len(rows)==1,'Unique exact diagnostic DLL mapping required');return rows[0]['start']

    def alive(self):
        try:return linux_identity(self.pid)['starttime']==self.identity['starttime'] and linux_identity(self.pid)['state']!='Z'
        except OSError:return False

    def exit_confirmed(self):
        """True only when the process is known to be gone: no /proc entry, another process under the pid, or a zombie.  A /proc read
        that failed for another reason is not a report (alive() says False for both)."""
        try:actual=linux_identity(self.pid)
        except (FileNotFoundError,ProcessLookupError):return True
        except OSError:return False
        return actual['starttime']!=self.identity['starttime'] or actual['state']=='Z'

    def close(self):
        if self.fd is not None:os.close(self.fd);self.fd=None


class WindowsProcess:
    """Native Win32 APIs; no debugging, injection, privilege change or scan attach."""
    def __init__(self,pid,app=None):
        from ctypes import wintypes as w
        self.pid,self.app=pid,app;self.k=ctypes.WinDLL('kernel32',use_last_error=True)
        specs={'OpenProcess':([w.DWORD,w.BOOL,w.DWORD],w.HANDLE),'CloseHandle':([w.HANDLE],w.BOOL),
               'ReadProcessMemory':([w.HANDLE,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_size_t,ctypes.POINTER(ctypes.c_size_t)],w.BOOL),
               'WriteProcessMemory':([w.HANDLE,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_size_t,ctypes.POINTER(ctypes.c_size_t)],w.BOOL),
               'GetExitCodeProcess':([w.HANDLE,ctypes.POINTER(w.DWORD)],w.BOOL),
               'QueryFullProcessImageNameW':([w.HANDLE,w.DWORD,w.LPWSTR,ctypes.POINTER(w.DWORD)],w.BOOL),
               'GetProcessTimes':([w.HANDLE,*[ctypes.POINTER(w.FILETIME)]*4],w.BOOL),
               'VirtualQueryEx':([w.HANDLE,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_size_t],ctypes.c_size_t),
               'CreateToolhelp32Snapshot':([w.DWORD,w.DWORD],w.HANDLE)}
        for name,(args,result) in specs.items():getattr(self.k,name).argtypes=args;getattr(self.k,name).restype=result
        access=0x1000|0x0400|0x0010|(0x0020|0x0008 if app is not None else 0)
        self.handle=self.k.OpenProcess(access,False,pid)
        if not self.handle:raise ctypes.WinError(ctypes.get_last_error())
        self.creation=self.creation_time();self.check()

    def creation_time(self):
        from ctypes import wintypes as w
        values=[w.FILETIME() for _ in range(4)]
        if not self.k.GetProcessTimes(self.handle,*[ctypes.byref(v) for v in values]):raise ctypes.WinError(ctypes.get_last_error())
        return values[0].dwLowDateTime|(values[0].dwHighDateTime<<32)

    def check(self):
        require(self.creation_time()==self.creation,'Windows process creation identity changed')
        if self.app is not None:
            from ctypes import wintypes as w
            name=ctypes.create_unicode_buffer(32768);size=w.DWORD(len(name))
            if not self.k.QueryFullProcessImageNameW(self.handle,0,name,ctypes.byref(size)):raise ctypes.WinError(ctypes.get_last_error())
            require(os.path.normcase(name.value)==os.path.normcase(str(self.app/'BOS.exe')),'Exact launched Windows image path required')

    def readable(self,address,size):
        from ctypes import wintypes as w
        class MBI(ctypes.Structure):
            _fields_=[('BaseAddress',ctypes.c_void_p),('AllocationBase',ctypes.c_void_p),('AllocationProtect',w.DWORD)]+(
                      [('PartitionId',w.WORD)] if ctypes.sizeof(ctypes.c_void_p)==8 else [])+[
                      ('RegionSize',ctypes.c_size_t),('State',w.DWORD),('Protect',w.DWORD),('Type',w.DWORD)]
        cursor=address
        for _ in range(64):
            m=MBI()
            if not self.k.VirtualQueryEx(self.handle,ctypes.c_void_p(cursor),ctypes.byref(m),ctypes.sizeof(m)):raise ctypes.WinError(ctypes.get_last_error())
            require(m.State==0x1000 and not m.Protect&0x100 and m.Protect&0xff in (2,4,8,0x20,0x40,0x80),'Uncommitted/guard/unreadable Windows span')
            end=(m.BaseAddress or 0)+m.RegionSize;require(end>cursor,'Invalid Windows memory region')
            cursor=min(end,address+size)
            if cursor==address+size:return
        raise ValueError('Windows region traversal bound')

    def read(self,address,size):
        require(type(address) is int and type(size) is int and 0<address<address+size<=2**32 and size<=524288,'Process read bounds')
        self.readable(address,size);raw=ctypes.create_string_buffer(size);count=ctypes.c_size_t()
        if not self.k.ReadProcessMemory(self.handle,ctypes.c_void_p(address),raw,size,ctypes.byref(count)):raise ctypes.WinError(ctypes.get_last_error())
        require(count.value==size,'Short Windows process read');return raw.raw

    def _write_control(self,address,raw):
        self.check();self.readable(address,len(raw));buffer=ctypes.create_string_buffer(raw);count=ctypes.c_size_t()
        if not self.k.WriteProcessMemory(self.handle,ctypes.c_void_p(address),buffer,len(raw),ctypes.byref(count)):raise ctypes.WinError(ctypes.get_last_error())
        require(count.value==len(raw),'Short Windows DLL control write')

    def module(self,name):
        from ctypes import wintypes as w
        class ENTRY(ctypes.Structure):
            _fields_=[('dwSize',w.DWORD),('th32ModuleID',w.DWORD),('th32ProcessID',w.DWORD),
                      ('GlblcntUsage',w.DWORD),('ProccntUsage',w.DWORD),('modBaseAddr',ctypes.c_void_p),
                      ('modBaseSize',w.DWORD),('hModule',w.HMODULE),('szModule',w.WCHAR*256),('szExePath',w.WCHAR*260)]
        for method in ('Module32FirstW','Module32NextW'):
            getattr(self.k,method).argtypes=[w.HANDLE,ctypes.POINTER(ENTRY)];getattr(self.k,method).restype=w.BOOL
        handle=self.k.CreateToolhelp32Snapshot(0x8|0x10,self.pid)
        require(handle not in (None,ctypes.c_void_p(-1).value),'Windows module snapshot failed')
        matches=[]
        try:
            entry=ENTRY();entry.dwSize=ctypes.sizeof(entry);ok=self.k.Module32FirstW(handle,ctypes.byref(entry))
            while ok:
                if os.path.normcase(entry.szExePath)==os.path.normcase(str(self.app/name)):matches.append(entry.modBaseAddr)
                ok=self.k.Module32NextW(handle,ctypes.byref(entry))
        finally:self.k.CloseHandle(handle)
        require(len(matches)==1,'Unique exact loaded Windows module required');return matches[0]

    def alive(self):
        from ctypes import wintypes as w
        code=w.DWORD()
        return bool(self.k.GetExitCodeProcess(self.handle,ctypes.byref(code))) and code.value==259

    def exit_confirmed(self):
        """True only when Windows reports that the process has ended: GetExitCodeProcess succeeded and the code is not STILL_ACTIVE (259).
        A failed query is not a report (alive() says False for both)."""
        from ctypes import wintypes as w
        code=w.DWORD()
        return bool(self.k.GetExitCodeProcess(self.handle,ctypes.byref(code))) and code.value!=259

    def close(self):
        if self.handle:self.k.CloseHandle(self.handle);self.handle=None


class Memory:
    """Same bounded read interface as existing campaign readers."""
    def __init__(self,process,limit=2*1024*1024,seconds=1):
        self.process,self.limit,self.used,self.deadline=process,limit,0,time.monotonic()+seconds
        self.spans=[]
    def read(self,address,count):
        require(self.used+count<=self.limit and time.monotonic()<=self.deadline,'Snapshot byte/time budget')
        raw=self.process.read(address,count);self.used+=count;self.spans.append((address,count))
        require(time.monotonic()<=self.deadline,'Snapshot deadline');return raw
    def unpack(self,fmt,address):return struct.unpack(fmt,self.read(address,struct.calcsize(fmt)))[0]
    def u32(self,address):return self.unpack('<I',address)
    def text(self,address):
        if not address:return None
        out=bytearray()
        for _ in range(65):
            value=self.read(address+len(out),2)
            if value==b'\0\0':
                result=out.decode('utf-16-le');require(all(ord(c)>=32 for c in result),'Control character in name');return result
            out.extend(value)
        raise ValueError('Bounded complete UTF16 string required')


def verify_dll_header(disk,loaded,base):
    pe=struct.unpack_from('<I',disk,60)[0];opt=pe+24;size=struct.unpack_from('<I',disk,opt+60)[0]
    require(0<size<=4096 and len(loaded)==size,'DLL header size differs')
    expected=disk[:size];at=opt+28
    if loaded==expected:return
    normalized=bytearray(loaded)
    require(struct.unpack_from('<I',loaded,at)[0]==base,'Loaded DLL base differs')
    normalized[at:at+4]=expected[at:at+4]
    require(bytes(normalized)==expected,'DLL header differs beyond permitted relocated ImageBase')


class NativeRing:
    """Exact schema17 native ring. The only process writes are validated DLL words."""
    def __init__(self,process,proof,stream,event,clock=time.monotonic):
        self.process,self.proof,self.stream,self.event,self.clock=process,proof,stream,event,clock
        self.base=process.module('hp_logger.dll');self.control_address=self.base+proof['dll_exports']['HPControl']
        self.records_address=self.base+proof['dll_exports']['HPRecords']
        self.next,self.output,self.armed,self.ever_armed=0,0,False,False
        self.bindings=[];self.world=None;self.started=None;self.metadata=None
        disk=bytes.fromhex(proof['dll_header']);pe=struct.unpack_from('<I',disk,60)[0]
        header_size=struct.unpack_from('<I',disk,pe+24+60)[0]
        verify_dll_header(disk,process.read(self.base,header_size),self.base)
        words=self.control()
        require(words[5]==1 and words[6:11]==(0,0,0,0,0) and words[26]==0,'Initialized fresh disabled native logger required')
        require(words[13]==0x2ff and words[14]==0 and 576<=words[15]<=65536 and words[16]==70 and words[17]>0,
                'Native XSTATE==0x2ff / site / provider guard refused')
        self.pid_windows=words[17]
        self.verify_hooks()

    def control(self):
        words=struct.unpack('<32I',self.process.read(self.control_address,128))
        require(words[:5]==(0x48504246,17,128,1532,8192),'Native control header changed')
        return words

    def verify_hooks(self):
        for index,site in enumerate(self.proof['native_sites']):
            address,length=site['address'],site['length'];target=self.base+self.proof['dll_thunk_rva']+index*4096
            expected=b'\xe9'+struct.pack('<I',(target-address-5)&0xffffffff)+b'\x90'*(length-5)
            require(self.process.read(address,length)==expected,'Native installed hook differs')

    def write(self,offset,value):
        require(type(offset) is int and type(value) is int and 0<=value<2**32,'DLL control word type/bound')
        words=self.control()
        if offset==24:require(value in (0,1) and (value==0 or not self.ever_armed and self.metadata is not None),'One validated native arm only')
        elif offset==104:require(self.armed is not None and words[26]<=value==self.next<=words[8]<=MAX_RECORDS,'Serialized prefix acknowledgment only')
        else:
            allowed={44:int(self.bindings[0]['actor_address'],16),48:int(self.bindings[1]['actor_address'],16),
                     72:self.bindings[0]['full_id'],76:self.bindings[0]['playerindex'],
                     80:self.bindings[1]['full_id'],84:self.bindings[1]['playerindex'],92:self.world} if len(self.bindings)==2 else {}
            require(not self.ever_armed and offset in allowed and value==allowed[offset] and words[6]==0,
                    'Only initial validated DLL actor/world bindings writable')
        self.process._write_control(self.control_address+offset,struct.pack('<I',value))

    def arm(self,snapshot):
        require(not self.ever_armed,'Native capture cannot be rearmed')
        selected=[next(a for a in snapshot['actors'] if a['name']==name) for name in ('Farsight','Stitch')]
        require([a['playerindex'] for a in selected]==[38,1],'Exact MP22 original companion assignment required')
        self.world=int(snapshot['world_pointer'],16);self.bindings=selected
        for actor,address,ident,owner in zip(selected,(44,48),(72,80),(76,84)):
            self.write(address,int(actor['actor_address'],16));self.write(ident,actor['full_id']);self.write(owner,actor['playerindex'])
        self.write(92,self.world)
        # Save provider/binding context durably before enabling any producer.
        self.metadata=dict(role=snapshot['role'],world=self.world,bindings=selected,control=list(self.control()))
        self.event(dict(kind='native_arm_context',metadata=self.metadata,
                        prearm_events_unobserved=True,World0_guaranteed=False,
                        coverage='Two bound companions; original seventy targeted sites, not all actors/AI/writers.'))
        self.write(24,1);self.ever_armed=self.armed=True;self.started=self.clock()

    def drain(self,allow_disabled=False):
        words=self.control();limit=words[8]
        require(self.next<=limit<=MAX_RECORDS and words[26]<=self.next and limit-words[26]<=CAPACITY,'Native ring reservation/readack bounds')
        require(words[17]==self.pid_windows,'Native provider identity changed')
        count=0
        while self.next<limit:
            address=self.records_address+(self.next%CAPACITY)*RECORD_BYTES
            raw=self.process.read(address,RECORD_BYTES);commit,seq,pid=struct.unpack_from('<3I',raw)
            if commit==0 or commit<self.next+1:break
            require(commit==seq==self.next+1 and pid==self.pid_windows,'Native commit/sequence/provider differs')
            require(self.process.read(address,RECORD_BYTES)==raw,'Native committed record changed during copy')
            require(struct.unpack_from('<I',raw,60)[0]==1,'Native record generation differs')
            row=dict(kind='native_raw',sequence=seq,record_b64=base64.b64encode(raw).decode('ascii'),receipt_utc=utc())
            size=len(canonical(row));require(self.output+size<=NATIVE_BYTES,'Native uncompressed output byte limit')
            self.stream.write(row);self.output+=size;self.next+=1;count+=1
        if self.next>words[26]:self.stream.flush();self.write(104,self.next)
        if not allow_disabled:
            require(words[6]==1 and not any(words[i] for i in (10,22,24,25)),
                    'Native logger disabled/overflow/identity/origin/network refusal')
        return count,words

    def stop(self,reason):
        if not self.ever_armed or not self.armed:return
        self.write(24,0);self.armed=False;deadline=self.clock()+2
        while self.control()[7] and self.clock()<deadline:time.sleep(.001)
        _,words=self.drain(allow_disabled=True)
        complete=words[7]==0 and self.next==words[8] and not any(words[i] for i in (10,22,24,25))
        self.event(dict(kind='native_coverage_end',reason=reason,control=list(words),records=self.next,
                        native_output_bytes=self.output,complete_prefix=complete,
                        whole_session_native_coverage=False,snapshots_continue=True))

    def poll(self):
        if not self.armed:return
        if self.clock()-self.started>=NATIVE_SECONDS or self.next>=MAX_RECORDS or self.output>=NATIVE_BYTES:
            self.stop('native_duration_record_or_output_bound');return
        self.drain()


def arm_when_ready(ring,value,event):
    if next(a for a in value['actors'] if a['name']=='Farsight')['playerindex']!=38:
        event(dict(kind='native_arm_waiting',reason='Farsight currently belongs to host; waiting for guest ownership',
                   snapshots_continue=True))
        return
    try:ring.arm(value)
    except (OSError,ValueError,struct.error) as failure:
        ring.ever_armed=True
        event(dict(kind='native_arm_failed',reason=str(failure),snapshots_continue=True))


def check_game_bytes(process,proof,instrumented=True):
    process.check()
    if instrumented:
        size=proof['executable_header_bytes'];require(0<size<=4096,'Bounded executable header required')
        local=regular(process.app/'BOS.exe',16*1024*1024)
        require(sha(local)==proof['executable_sha256'] and sha(local[:size])==proof['executable_header_sha256'],'Exact local executable/header differs')
        require(process.read(0x400000,size)==local[:size],'Loaded exact executable header differs')
        for window in proof['loaded_windows']:
            raw=bytes.fromhex(window['hex']);require(process.read(window['address'],len(raw))==raw,'Loaded owned code window differs')


def native_game_header(mem):
    game=mem.u32(0x8bc384);vtable=mem.u32(game) if game else None
    require(mem.u32(0x8bc384)==game and (not game or mem.u32(game)==vtable),'Native game header changed')
    return dict(pointer=hex(game),vtable=hex(vtable) if vtable is not None else None,
                admitted_mission_class=bool(game and vtable==0x801ac8))


def snapshot(process,source,role,lifecycle_only=False):
    process.check();mem=Memory(process);before_maps=process.maps() if isinstance(process,LinuxProcess) else None
    header=native_game_header(mem)
    if lifecycle_only:
        result={'native_game_header':header}
        if header['admitted_mission_class']:source.ending_state(mem,result)
    else:result=source.capture_state(mem)
    result['native_game_header']=header
    world=mem.u32(WORLD_SLOT);result.update(world_pointer=hex(world),role=role,non_atomic=True,common_phase_proven=False)
    if not lifecycle_only:result['rng_initialization_input_raw']=mem.u32(world+0x2f3)
    # The ending observer may become valid before/after the roster observer.
    if not lifecycle_only:
        try:source.ending_state(mem,result)
        except (OSError,ValueError,struct.error) as error:
            result['debrief_gap']=str(error)
            if 'debrief_readiness_raw' in result:
                result['debrief_unqualified_raw']=result.pop('debrief_readiness_raw')
    if before_maps is not None:
        after_maps=process.maps()
        # Exact mapping stability for every span read. Unrelated heap growth does
        # not license a snapshot whose actual read spans changed mappings.
        before_starts=[r['start'] for r in before_maps];after_starts=[r['start'] for r in after_maps]
        for address,count in mem.spans:
            require(map_span(before_maps,before_starts,address,count)==map_span(after_maps,after_starts,address,count),
                    'Snapshot read mapping changed')
    require(mem.u32(WORLD_SLOT)==world and native_game_header(mem)==header,'Snapshot World/game context changed');process.check()
    return dict(kind='native_lifecycle_snapshot' if lifecycle_only else 'campaign_snapshot',
                status='observed',utc=utc(),bytes_read=mem.used,**result)


def observe_membership(session,ring,value,now,state):
    header=value.get('native_game_header')
    qualified='debrief_readiness_raw' in value and not value.get('debrief_gap')
    if header and header['admitted_mission_class'] and qualified:
        state['mission_seen']=True
    outside=bool(state.get('mission_seen') and header and not header['admitted_mission_class'])
    members=value['debrief_readiness_raw'].get('client_members') if qualified else None
    # Presence differs from readiness/active flags; Done does not mean leave.
    count=len(members) if members is not None else None
    if count==2 and not outside:state['paired']=True;state['since']=None
    elif (outside or state['paired'] and count is not None and count<2) and not state['archived']:
        if state['since'] is None:state['since']=now
        if now-state['since']>=2:
            reason='mission-departure' if outside else 'membership-loss'
            if ring and ring.armed:
                try:ring.stop('observed_native_membership_loss' if not outside else 'observed_mission_class_departure')
                except (OSError,ValueError,struct.error) as failure:
                    session.event(dict(kind='native_disable_failed',reason=str(failure)))
            session.event(dict(kind='observed_native_membership_loss' if not outside else 'observed_mission_class_departure',member_count=count,
                               cause='Disconnect or normal session departure; cause not inferred'))
            session.checkpoint(reason);state['archived']=True
    else:state['since']=None


def verify_inputs(app,proof):
    image=regular(app/'BOS.exe',16*1024*1024);digest=sha(image)
    require(digest in (proof['executable_sha256'],proof['baseline_sha256']),'Exact alpha executable required')
    require(sha(regular(app/proof['mission']['path'],32*1024*1024))==proof['mission']['sha256'],'Exact normal MP22 mission required')
    locale=regular(app/'core/locale/game/characters.txt',4*1024*1024)
    require(sha(locale)=='5f0862fab8c0cb785b385dbe7eae422b69bf008755b5609fde3384635947bd9d','Exact English character locale required')
    if digest==proof['executable_sha256']:
        require(sha(regular(app/'hp_logger.dll',4*1024*1024))==proof['dll_sha256'],'Exact native logger required')
    return digest==proof['executable_sha256']


class ConsolePump:
    """Drain child output continuously, retaining at most four MiB."""
    def __init__(self,path):
        self.file=path.open('xb');self.used=0;self.truncated=False;self.error=None;self.thread=None
    def start(self,pipe):
        def drain():
            try:
                # BufferedReader.read waits for a full block while a crashed
                # game's debugger may keep the writer open. Retain available
                # diagnostics immediately, with the same four-MiB bound.
                read=getattr(pipe,'read1',pipe.read)
                while True:
                    block=read(65536)
                    if not block:break
                    keep=min(len(block),4*1024*1024-self.used)
                    if keep:self.file.write(block[:keep]);self.file.flush();self.used+=keep
                    if keep<len(block):self.truncated=True
            except OSError as error:self.error=str(error)
            finally:
                pipe.close();self.file.close()
        self.thread=threading.Thread(target=drain,name='coop-console-drain',daemon=True);self.thread.start()
    def finish(self):
        if self.thread is not None:self.thread.join(timeout=1)
        else:self.file.close()
        return dict(bytes=self.used,truncated=self.truncated,error=self.error,
                    still_draining=bool(self.thread and self.thread.is_alive()))


def launch_game(app,prefix,display,console):
    if os.name=='nt':
        require(prefix is None and display is None,'Wine options only supported on Linux')
        child=subprocess.Popen([str(app/'BOS.exe')],cwd=app,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        console.start(child.stdout)
        return child,WindowsProcess(child.pid,app)
    require(prefix is not None and display is not None and re.fullmatch(r':[0-9]+(?:\.[0-9]+)?',display),'Explicit Wine prefix and local display required')
    prefix=safe_path(prefix);require(prefix.is_dir(),'Existing separate Wine prefix required')
    env=os.environ.copy();env.update(WINEPREFIX=str(prefix),DISPLAY=display,WINEDEBUG='-all')
    before={int(p.name) for p in Path('/proc').iterdir() if p.name.isdigit()}
    child=subprocess.Popen(['/usr/bin/wine','explorer','/desktop=FalloutCoop,800x600',str(app/'BOS.exe')],cwd=app,
                           env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    console.start(child.stdout)
    deadline=time.monotonic()+60
    while time.monotonic()<deadline:
        for path in Path('/proc').iterdir():
            if not path.name.isdigit() or int(path.name) in before:continue
            process=None
            try:process=LinuxProcess(int(path.name),app);return child,process
            except (OSError,ValueError):
                if process is not None:process.close()
        time.sleep(.1)
    raise ValueError('New owned Wine BOS child did not appear within sixty seconds; game was not terminated')


class Session:
    def __init__(self,folder,root,manifest):
        self.folder,self.root,self.manifest=folder,root,manifest
        self.events=Segments(folder,'events');self.native=Segments(folder,'native')
        self.event_bytes=0;self.event_exhausted=False
        self.save()
    def save(self):atomic_json(self.folder/'manifest.json',self.manifest)
    def event(self,row,sync=True):
        row=dict(row,utc=row.get('utc',utc()))
        if self.event_bytes+len(canonical(row))>256*1024*1024:
            if not self.event_exhausted:
                self.event_exhausted=True
                self.events.write(dict(kind='snapshot_coverage_end',utc=utc(),reason='256MiB event output limit'))
                self.events.flush()
            return
        self.event_bytes+=self.events.write(row);self.events.flush(sync)
    def drop_oldest_segment(self):
        freed=self.events.drop_oldest()
        if freed is not None:self.event_bytes-=freed
        return freed
    def checkpoint(self,reason):
        self.event(dict(kind='archive_checkpoint',reason=reason))
        self.events.checkpoint();self.native.checkpoint();self.save()
        return archive(self.folder,self.root,reason)
    def finish(self,status,error=None):
        self.event(dict(kind='session_end',status=status,error=error))
        self.events.close();self.native.close()
        self.manifest.update(status=status,ended_utc=utc(),error=error,archive_pending=True);self.save()
        published=archive(self.folder,self.root,'finished')
        self.manifest.update(archive_pending=False,last_archive=published.name);self.save()
        return published


class QuietSession:
    """Debug logging off: no event stream.  Only the small session file (build, role, start, end, exit code and the last
    notable events); the folder is named and recovered like any other session."""
    def __init__(self,folder,root,manifest):
        self.folder,self.root,self.manifest=folder,root,manifest
        self.save()
    def save(self):atomic_json(self.folder/'manifest.json',self.manifest)
    def finish(self,status,error=None):
        self.manifest.update(status=status,ended_utc=utc(),error=error);self.save()


def run(app,role,logs,prefix=None,display=None,seconds=21600):
    require(role in ('host','guest') and type(seconds) is int and 1<=seconds<=21600,'Fixed role and at most six-hour recorder bound')
    app=safe_path(app);logs=safe_path(logs)
    logs.mkdir(parents=True,exist_ok=True);recover_previous(logs)
    require(app.is_dir(),'Prepared alpha app required')
    proof=document(regular(HERE/'diagnostics-manifest.json',2*1024*1024))
    require(proof.get('format')=='fot-alpha-diagnostics-1' and proof.get('xcr0_required')==0x2ff,'Exact diagnostics profile required')
    for name,digest in proof['files'].items():
        require(re.fullmatch(r'[A-Za-z0-9_.-]+',name) and sha(regular(HERE/name,4*1024*1024))==digest,'Diagnostics package checksum differs: '+name)
    instrumented=verify_inputs(app,proof)
    require(shutil.disk_usage(logs).free>=256*1024*1024,'At least256MiB free recording space required')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    folder=safe_path(logs/'sessions'/f'{role}-{stamp}-{uuid.uuid4().hex[:12]}');folder.mkdir()
    manifest=dict(format=FORMAT,build=proof['build'],role=role,run_id=folder.name,started_utc=utc(),status='running',
                  recorder=own_identity(),platform=sys.platform,executable_sha256=proof['executable_sha256'] if instrumented else proof['baseline_sha256'],
                  recorder_source_sha256=sha(regular(HERE/'alpha_record.py',1024*1024)),
                  dll_sha256=proof['dll_sha256'] if instrumented else None,
                  mission_sha256=proof['mission']['sha256'],native_windows_acceptance='UNVERIFIED',
                  limits=dict(native_records=MAX_RECORDS,native_seconds=NATIVE_SECONDS,native_uncompressed_bytes=NATIVE_BYTES,
                              recorder_seconds=seconds,snapshot_events_bytes=256*1024*1024),
                  diagnostics_manifest_sha256=sha(regular(HERE/'diagnostics-manifest.json',2*1024*1024)))
    session=Session(folder,logs,manifest);process=ring=None;status='recorder_failed';error=None;console=None;reaper=None
    print('Co-op recorder: '+str(folder)+'; automatic archives in '+str(logs),file=sys.stderr,flush=True)
    try:
        source=module('alpha_snapshot_source')
        session.event(dict(kind='session_start',build=proof['build'],role=role,instrumented=instrumented,
                           native_windows_acceptance='UNVERIFIED',limits=manifest['limits']))
        if sys.platform=='linux':
            reaper=Subreaper().__enter__()
            session.event(dict(kind='owned_wine_subreaper',enabled=True,scope='resident process only'))
        console=ConsolePump(folder/'console.log')
        child,process=launch_game(app,prefix,display,console)
        manifest['game_process']=dict(pid=process.pid,identity=process.identity if isinstance(process,LinuxProcess) else dict(creation=process.creation))
        session.save();session.event(dict(kind='game_launched',**manifest['game_process']))
        check_game_bytes(process,proof,instrumented)
        if not instrumented:session.event(dict(kind='native_unavailable',reason='Baseline c9 has no native loader',snapshots_continue=True))
        began=time.monotonic();next_snapshot=next_proof=0;membership=dict(paired=False,since=None,archived=False)
        native_pending=instrumented;native_reason=None;native_retry=0;departure_archived=False
        while process.alive() and time.monotonic()-began<seconds:
            now=time.monotonic()
            if native_pending and now>=native_retry:
                try:
                    ring=NativeRing(process,proof,session.native,session.event);native_pending=False
                    session.event(dict(kind='native_provider_ready',xcr0=0x2ff,sites=70))
                except (OSError,ValueError,struct.error) as failure:
                    native_reason=str(failure);native_retry=now+.25
                    if now-began>=10:
                        native_pending=False;session.event(dict(kind='native_unavailable',reason=native_reason,snapshots_continue=True))
            if ring and ring.armed:
                try:ring.poll()
                except (OSError,ValueError,struct.error) as failure:
                    session.event(dict(kind='native_failure',reason=str(failure),records=ring.next,snapshots_continue=True))
                    try:ring.stop('native_failure')
                    except (OSError,ValueError,struct.error) as cleanup:session.event(dict(kind='native_disable_failed',reason=str(cleanup)))
                    ring.armed=False
            if now>=next_proof:
                verify_inputs(app,proof);check_game_bytes(process,proof,instrumented)
                if ring:ring.verify_hooks()
                next_proof=now+5
            if now>=next_snapshot and not session.event_exhausted:
                if ring and ring.ever_armed and not departure_archived:
                    try:
                        current_world=struct.unpack('<I',process.read(WORLD_SLOT,4))[0]
                        if current_world!=ring.world:
                            departure_archived=True
                            if ring.armed:ring.stop('observed_world_departure')
                            session.event(dict(kind='observed_world_departure',previous_world=hex(ring.world),
                                               current_world=hex(current_world),disconnect_not_proven=True))
                            session.checkpoint('world-departure')
                    except (OSError,ValueError,struct.error) as failure:
                        session.event(dict(kind='world_departure_check_gap',reason=str(failure)))
                value={}
                try:
                    value=snapshot(process,source,role);session.event(value)
                    if ring and not ring.ever_armed:
                        arm_when_ready(ring,value,session.event)
                except (OSError,ValueError,struct.error,UnicodeError,KeyError) as failure:
                    session.event(dict(kind='snapshot_gap',reason=str(failure),native_logging_continues=bool(ring and ring.armed)))
                    try:
                        value=snapshot(process,source,role,lifecycle_only=True);session.event(value)
                    except (OSError,ValueError,struct.error,UnicodeError,KeyError) as lifecycle_failure:
                        session.event(dict(kind='lifecycle_gap',reason=str(lifecycle_failure)))
                observe_membership(session,ring,value,now,membership)
                next_snapshot=now+1
            time.sleep(.05)
        if process.alive():
            status='recorder_time_bound'
            if ring and ring.armed:ring.stop('recorder_time_bound')
            session.event(dict(kind='recording_time_bound',game_left_running=True))
        else:
            status='game_exited'
            session.event(dict(kind='game_exited',launcher_returncode=child.poll(),
                               native_tail_unavailable=bool(ring and ring.armed),
                               limits='A process crash/exit can destroy records since the last durable drain.'))
    except (Exception,KeyboardInterrupt) as failure:
        error=type(failure).__name__+': '+str(failure)
        print('Co-op recording failure: '+error+'; recordings retained at '+str(folder),file=sys.stderr,flush=True)
        if ring and ring.armed:
            try:ring.stop('recorder_failure')
            except Exception as cleanup:print('Native cleanup gap: '+str(cleanup),file=sys.stderr,flush=True)
        # No process termination, native calls or game-state cleanup.
    finally:
        if process is not None:process.close()
        if reaper is not None:
            try:reaper.__exit__()
            except OSError as failure:session.event(dict(kind='subreaper_restore_gap',reason=str(failure)))
        if console is not None:
            try:session.event(dict(kind='console_capture',**console.finish()))
            except Exception as failure:print('Console summary gap: '+str(failure),file=sys.stderr,flush=True)
        try:session.finish(status,error)
        except Exception as failure:
            print('Co-op automatic archive failed: '+str(failure)+'; ALL original recordings retained at '+str(folder),file=sys.stderr,flush=True)
            publish_result(logs,None,'archive_failed',str(failure)+'; recordings: '+str(folder))
    return 0 if status=='game_exited' else 1


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app',type=Path);parser.add_argument('--role',choices=('host','guest'),required=True)
    parser.add_argument('--logs',type=Path,default=None);parser.add_argument('--prefix',type=Path);parser.add_argument('--display')
    parser.add_argument('--seconds',type=int,default=21600);parser.add_argument('--background',action='store_true')
    args=parser.parse_args(argv);logs=default_logs() if args.logs is None else safe_path(args.logs)
    try:
        if args.app is None:
            installed=document(regular(HERE/'installed-game.json',32768))
            require(type(installed) is dict and type(installed.get('target')) is str,'installed-game.json target required')
            args.app=safe_path(installed['target'])
        if args.background:
            logs.mkdir(parents=True,exist_ok=True)
            command=[sys.executable,str(Path(__file__).resolve()),'--app',str(safe_path(args.app)),
                     '--role',args.role,'--logs',str(logs),'--seconds',str(args.seconds)]
            if args.prefix:command+=['--prefix',str(safe_path(args.prefix))]
            if args.display:command+=['--display',args.display]
            path=logs/('launcher-'+uuid.uuid4().hex+'.log')
            with path.open('xb') as output:
                options=dict(stdin=subprocess.DEVNULL,stdout=output,stderr=output,close_fds=True)
                if os.name=='nt':options['creationflags']=0x00000008|0x00000200
                else:options['start_new_session']=True
                child=subprocess.Popen(command,**options)
            print('Resident co-op recorder PID '+str(child.pid)+'. Automatic logs: '+str(logs)+'. Launcher log: '+str(path))
            return 0
        return run(args.app,args.role,logs,args.prefix,args.display,args.seconds)
    except (OSError,ValueError,KeyError,json.JSONDecodeError) as failure:
        print('Co-op recorder refused: '+str(failure),file=sys.stderr);return 1


if __name__=='__main__':raise SystemExit(main())
