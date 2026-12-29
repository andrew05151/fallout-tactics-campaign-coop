"""Native map-update scope on a real cold-map episode, with departure held."""

from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from tools import campaign_cold_map_scope as scope


ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT/'poc/alpha02-goal08/work/winpe7-cold-map-reconnect-retention-tkspm5wy/BOS.exe'
CONFIRMATION = ROOT/'poc/alpha03-goal09/work/alpha3-cold-map-confirm-sonnet1/BOS-confirmation.exe'
ENTRY = scope.retention.entry
A, M, J = ENTRY.maps.DATA, ENTRY.DATA, scope.reconnect.DATA


class ColdMapScope(unittest.TestCase):
    @unittest.skipUnless(PARENT.is_file(), 'Exact private retention image required')
    def test_exact_overlay_holds_departure(self):
        raw = PARENT.read_bytes()
        out = scope.overlay(raw)
        pe = ENTRY.cold.pe
        self.assertEqual(len(out), len(raw)+ENTRY.cold.PAGE)
        end = pe.sections(raw)[-1].address+pe.sections(raw)[-1].size
        _, labels = scope.code(end)
        routes = {scope.MAP_SCOPE: 'active_map'}
        routes.update(dict.fromkeys(scope.RECONNECT_SCOPE_CALLS, 'reconnect_scope'))
        for site, label in routes.items():
            at = ENTRY.cold.lifecycle.offset(raw, site, 5)
            self.assertEqual(out[at], 0xe8)
            self.assertEqual(site+5+struct.unpack_from('<i', out, at+1)[0], labels[label])
        for _, site, old, _, _ in ENTRY.INPUTS:
            at = ENTRY.cold.lifecycle.offset(raw, site, len(bytes.fromhex(old)))
            self.assertEqual(out[at:at+6], raw[at:at+6])
        with self.assertRaisesRegex(ValueError, 'Exact native-verified'):
            scope.overlay(out)

    @unittest.skipUnless(shutil.which('qemu-i386'), '32-bit emulator required')
    def test_emitted_lease_identity_and_warm_poll_isolation(self):
        self.check_emitted_scope()

    @unittest.skipUnless(shutil.which('qemu-i386') and CONFIRMATION.is_file(),
                         '32-bit emulator and retained confirmation image required')
    def test_departure_keeps_qualified_lease_live_until_map_retires(self):
        self.check_emitted_scope(confirmation=CONFIRMATION.read_bytes())

    def check_emitted_scope(self, *, confirmation=None):
        folder = Path(tempfile.mkdtemp(prefix='cold-map-scope-'))
        self.addCleanup(shutil.rmtree, folder)
        address, readable = 0x804c000, 0x804d000
        if confirmation is not None:
            from tools import campaign_cold_map_departure as departure
            cold = ENTRY.cold
            address = departure.confirm.COLD_LIVE & -cold.PAGE
        code, labels = scope.code(address, readable=readable)
        if confirmation is not None:
            out = departure.overlay(confirmation)
            phase = labels['live_reconnect_phase']
            width = labels['live_reconnect_current']-phase
            offset = cold.lifecycle.offset(out, phase, width)
            code = code[:phase-address] + out[offset:offset+width] + code[phase-address+width:]
            (folder/'departure.bin').write_bytes(out[len(confirmation):])
        (folder/'scope.bin').write_bytes(code)
        (folder/'scope.S').write_text(rf'''
.intel_syntax noprefix
.global _start
.text
.macro check proc,value
 mov ebx,0x111
 mov esi,0x222
 mov edi,0x333
 call \proc
 cmp eax,\value
 jne fail
 cmp ebx,0x111
 jne fail
 cmp esi,0x222
 jne fail
 cmp edi,0x333
 jne fail
.endm
_start:
 check {labels['active_map']:#x},1
 check {labels['reconnect_scope']:#x},0
 mov dword ptr [{J:#x}],2
 check {labels['active_map']:#x},{int(confirmation is not None)}
 mov dword ptr [{J:#x}],3
 check {labels['active_map']:#x},0
 mov dword ptr [{J:#x}],1
 mov dword ptr [{M+4:#x}],38
 mov dword ptr [{A+4:#x}],38
 mov dword ptr [{J+4:#x}],2
 check {labels['active_map']:#x},1
 mov dword ptr [{J:#x}],2
 check {labels['active_map']:#x},{int(confirmation is not None)}
 mov dword ptr [{J+504:#x}],4
 check {labels['active_map']:#x},0
 mov dword ptr [{J+504:#x}],6
 mov dword ptr [{J:#x}],1
 mov dword ptr [{J+4:#x}],1
 check {labels['active_map']:#x},0
 mov dword ptr [{J+4:#x}],2
 mov dword ptr [{J+12:#x}],0x42
 check {labels['active_map']:#x},0
 mov dword ptr [{J+12:#x}],0x2007000
 mov dword ptr [{J+16:#x}],9
 check {labels['active_map']:#x},0
 mov dword ptr [{J+16:#x}],7
 mov dword ptr [{J+20:#x}],14
 check {labels['active_map']:#x},0
 mov dword ptr [{J+20:#x}],13
 mov dword ptr [0x2003000+0x1f1],0x2005000
 check {labels['active_map']:#x},0
 mov dword ptr [0x2003000+0x1f1],0x2004000
 mov dword ptr [0x2002000+0x14],2
 check {labels['active_map']:#x},0
 mov dword ptr [0x2002000+0x14],0
 mov dword ptr [{M:#x}],3
 check {labels['active_map']:#x},0
 mov dword ptr [{J+504:#x}],3
 check {labels['reconnect_scope']:#x},17
 mov dword ptr [old_pass],5
 check {labels['active_map']:#x},5
 xor ebx,ebx
 jmp exit
fail:
 mov ebx,1
exit:
 mov eax,1
 int 0x80
.data
old_pass:.long 0
.section .shim,"ax"
.incbin "scope.bin"
.section .prior,"ax"
 mov eax,[old_pass]
 ret
.section .ordinary,"ax"
 mov eax,17
 ret
.section .readable,"ax"
 cmp eax,0x2000000
 setae al
 movzx eax,al
 ret
''')
        state = {
            0x948000: 1, 0xd02000: 0, 0x8bc384: 0, 0x8bc564: 0x2001000,
            0x8bdd2c: 0x2002000, 0xd0e010: 0x2006000,
            M: 2, M+4: 1, M+12: 0x2006000, M+16: 7, M+20: 13,
            M+24: 0x2002000, M+28: 0x2001000, M+32: 3, M+48: 1,
            A: 2, A+4: 1, A+8: 0x2006000, A+12: 0x2003000,
            A+16: 0x2004000, A+28: 0x2001000,
            J: 1, J+4: 1, J+8: 0x2006000, J+12: 0x2007000,
            J+16: 7, J+20: 13, J+504: 6, J+508: 0,
            0x2003000: 0x82d2a8, 0x2003000+0x1f1: 0x2004000,
            0x2004000: 0x82db04, 0x2002000+0x14: 0, 0x2006000+4: 0x2007000,
        }
        pages = {}
        for at, value in sorted(state.items()):
            pages.setdefault(at & ~0xfff, []).append((at & 0xfff, value))
        placements = {'.shim': address, '.prior': scope.OLD_ACTIVE_MAP,
                      '.ordinary': scope.MAP_SCOPE, '.readable': readable}
        with (folder/'scope.S').open('a') as output:
            if confirmation is not None:
                placements['.departure'] = address+3*cold.PAGE
                output.write('.section .departure,"ax"\n.incbin "departure.bin"\n')
            for index, (page, values) in enumerate(pages.items()):
                name = f'.fixture{index}'
                placements[name] = page
                output.write(f'.section {name},"aw"\n')
                output.writelines(f'.org {offset}\n.long {value}\n' for offset, value in values)
                output.write('.org 4096\n')
        subprocess.run(['as', '--32', '-o', 'scope.o', 'scope.S'], cwd=folder, check=True)
        links = [f'--section-start={name}={at:#x}' for name, at in placements.items()]
        subprocess.run(['ld', '-m', 'elf_i386', '-o', 'probe', 'scope.o', *links],
                       cwd=folder, check=True)
        subprocess.run(['qemu-i386', './probe'], cwd=folder, check=True)
