"""Run instruction sequences of a composed BOS.exe image under qemu-i386 with the WHOLE image mapped at its own addresses.

Every PE section is linked at its virtual address (raw bytes, zero-filled to its virtual size, writable and executable), so a
case may enter any function, follow every chained layer stub and read or write every private data page without listing them.
A case is a piece of assembly that prepares state and then jumps or calls into the image.  ``exits`` are addresses where
control must come back to the harness (each is overwritten in the mapped copy by an indirect jump to a handler that saves the
registers); a case that calls a function and returns simply jumps to ``{back}`` itself.  After each case the ``record``
snippets run (each leaves one value in EAX) and their values are returned, preceded by the exit name (or ``'returned'``) and
the bytes left on the stack.  At an exit the registers are in ``regs`` (EAX, ECX, EDX, EBX, ESP, EBP, ESI, EDI) and the
flags in ``kept_flags``.

Nothing here is game specific.  Import-table slots a case needs are filled by the case itself (``mov dword ptr [slot],offset
stub``); a call through an unfilled slot faults, which fails the run loudly instead of silently skipping.
"""
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

HARNESS_TEXT, HARNESS_DATA = 0x3000000, 0x3800000
REGS = ('eax', 'ecx', 'edx', 'ebx', 'esp', 'ebp', 'esi', 'edi')


def sections(raw):
    pe = struct.unpack_from('<I', raw, 60)[0]
    count = struct.unpack_from('<H', raw, pe + 6)[0]
    optional = pe + 24
    table = optional + struct.unpack_from('<H', raw, pe + 20)[0]
    base = struct.unpack_from('<I', raw, optional + 28)[0]
    out = []
    for i in range(count):
        header = table + 40 * i
        virtual_size, rva, raw_size, raw_at = struct.unpack_from('<IIII', raw, header + 8)
        out.append((base + rva, max(virtual_size, raw_size), raw_at, raw_size))
    return out


def file_offset(raw, address):
    for start, size, raw_at, raw_size in sections(raw):
        if start <= address < start + raw_size:
            return raw_at + address - start
    raise ValueError(f'{address:#x} is not file-backed')


def run(raw, cases, exits=(), record=(), *, data='', helpers='', timeout=300, patches=()):
    """``cases``: assembly strings (may use ``{back}``); ``exits``: {name: address}; ``record``: assembly snippets -> EAX;
    ``patches``: [(address, bytes)] applied to the mapped copy only.  Returns one dict per case."""
    for tool in ('as', 'ld', 'qemu-i386'):
        if shutil.which(tool) is None:
            raise AssertionError(f'{tool} is required to run the live bytes (not skipped)')
    exits = dict(exits)
    image = bytearray(raw)
    for address, new in patches:
        at = file_offset(raw, address)
        image[at:at + len(new)] = new
    for n, address in enumerate(exits.values()):
        at = file_offset(raw, address)
        image[at:at + 6] = b'\xff\x25' + struct.pack('<I', HARNESS_DATA + 4 * n)      # jmp dword ptr [table+4n]
    files, text, script = {}, '', [(HARNESS_TEXT, '.text : { *(.text) }'), (HARNESS_DATA, '.data : { *(.data) }')]
    for n, (start, size, raw_at, raw_size) in enumerate(sections(raw)):
        files[f'pe{n}.bin'] = bytes(image[raw_at:raw_at + raw_size])
        text += f'.section .pe{n},"awx"\n .incbin "pe{n}.bin"\n .zero {max(size - raw_size, 0) + 0x1000}\n'
        script.append((start, f'.pe{n} : {{ *(.pe{n}) }}'))
    width = 2 + len(record)
    body = ''
    for i, case in enumerate(cases):
        body += (f' mov dword ptr [back],offset b_{i}\n mov dword ptr [reached],99\n mov esp,offset stack_top\n'
                 + case.replace('{back}', f'b_{i}') + f'\n jmp b_{i}\nb_{i}:\n mov [kept_esp],esp\n mov esp,offset stack_low\n'
                 f' mov eax,[reached]\n mov [out+{4 * width * i}],eax\n mov eax,offset stack_top\n sub eax,[kept_esp]\n'
                 f' mov [out+{4 * width * i + 4}],eax\n')
        for k, snippet in enumerate(record):
            body += f'{snippet}\n mov [out+{4 * (width * i + 2 + k)}],eax\n'
    handlers = ''.join(
        f'arrive_{n}:\n' + ''.join(f' mov [regs+{4 * k}],{reg}\n' for k, reg in enumerate(REGS))
        + f' pushfd\n pop dword ptr [kept_flags]\n mov dword ptr [reached],{n}\n jmp dword ptr [back]\n' for n in range(len(exits)))
    table = ''.join(f' .long arrive_{n}\n' for n in range(len(exits)))
    size = 4 * width * len(cases)
    source = f'''.intel_syntax noprefix
.global _start
.section .text,"ax"
_start:
{body} mov eax,4
 mov ebx,1
 mov ecx,offset out
 mov edx,{size}
 int 0x80
 mov eax,1
 xor ebx,ebx
 int 0x80
{handlers}{helpers}
.section .data,"aw"
table:
{table} .zero 64
back: .long 0
reached: .long 99
kept_esp: .long 0
kept_flags: .long 0
regs: .zero 32
{data}
out: .zero {size + 16}
 .zero 65536
stack_low: .zero 65536
stack_top: .zero 4096
{text}'''
    linker = 'SECTIONS {\n' + ''.join(f' . = {a:#x}; {s}\n' for a, s in sorted(script)) + '}\n'
    with tempfile.TemporaryDirectory(prefix='imgemu-') as directory:
        folder = Path(directory)
        for name, content in files.items():
            (folder / name).write_bytes(content)
        (folder / 'h.s').write_text(source)
        (folder / 'link.ld').write_text(linker)
        for command in (['as', '--32', '-o', 'h.o', 'h.s'],
                        ['ld', '-m', 'elf_i386', '--no-check-sections', '-T', 'link.ld', '-e', '_start', '-o', 'h.elf', 'h.o']):
            done = subprocess.run(command, cwd=folder, capture_output=True)
            if done.returncode:
                raise AssertionError(f'{command[0]} failed: {done.stderr.decode()[:2000]}')
        done = subprocess.run(['qemu-i386', './h.elf'], cwd=folder, capture_output=True, timeout=timeout)
    if done.returncode != 0 or len(done.stdout) != size:
        raise AssertionError(f'harness failed ({done.returncode}, {len(done.stdout)} of {size} bytes): {done.stderr[:400]!r}')
    words = struct.unpack(f'<{size // 4}I', done.stdout)
    names = list(exits)
    result = []
    for i in range(len(cases)):
        row = words[width * i:width * (i + 1)]
        result.append(dict(exit=names[row[0]] if row[0] < len(names) else 'returned', stack=row[1], values=list(row[2:])))
    return result
