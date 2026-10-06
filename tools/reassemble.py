#!/usr/bin/env python3
"""
Round-trip check: reassemble disassembly/*.asm with SDCC's sdas8051 and compare the result
byte for byte with the original ROM images.

The listings use Intel-style syntax (0FFh, DB/DW/DS, 20h.0 bit operands). This script
translates them to sdas8051 syntax, assembles both ROMs as one 64 KB program (they call
each other), links with sdld, and compares the Intel HEX output with DTII+ V18.ei.bin and
DTII+ V18.eE.bin.

Usage: python3 tools/reassemble.py [--keep DIR]
Needs: sdas8051 and sdld (SDCC), e.g. "brew install sdcc".
"""
import os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = [os.path.join(ROOT, 'disassembly', 'DTII+_V18_ei_0000-7FFF.asm'),
       os.path.join(ROOT, 'disassembly', 'DTII+_V18_eE_8000-FFFF.asm')]
ROMS = [os.path.join(ROOT, 'DTII+ V18.ei.bin'), os.path.join(ROOT, 'DTII+ V18.eE.bin')]

HEXNUM = re.compile(r'(?<![0-9A-Za-z_])([0-9][0-9A-Fa-f]*)[hH](?![0-9A-Za-z_])')


def hexconv(s):
    return HEXNUM.sub(lambda m: '0x%X' % int(m.group(1), 16), s)


def ram_bits(s):
    """20h.0 .. 2Fh.7 (after hexconv: 0x20.0) -> bit address 0x00..0x7F"""
    return re.sub(r'0x(2[0-9A-F])\.([0-7])', lambda m: '0x%02X' % ((int(m.group(1), 16) - 0x20) * 8 + int(m.group(2))), s)


def strip_comment(line):
    """remove ; comment, respecting "..." strings (with "" escapes)"""
    out, q, i = [], False, 0
    while i < len(line):
        c = line[i]
        if c == '"':
            if q and i + 1 < len(line) and line[i + 1] == '"':
                out.append('""')
                i += 2
                continue
            q = not q
        elif c == ';' and not q:
            break
        out.append(c)
        i += 1
    return ''.join(out).rstrip()


def db_operands(ops):
    """split DB operand list into items (strings and numbers)"""
    items, cur, q, i = [], '', False, 0
    while i < len(ops):
        c = ops[i]
        if c == '"':
            if q and i + 1 < len(ops) and ops[i + 1] == '"':
                cur += '""'
                i += 2
                continue
            q = not q
            cur += c
        elif c == ',' and not q:
            items.append(cur.strip())
            cur = ''
        else:
            cur += c
        i += 1
    if cur.strip():
        items.append(cur.strip())
    return items


def convert(lines):
    out = []
    for raw in lines:
        line = strip_comment(raw)
        if not line.strip():
            continue
        m = re.match(r'^([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$', line.strip())
        if m and not raw.startswith((' ', '\t')):
            out.append('%s:' % m.group(1))
            line = m.group(2)
            if not line.strip():
                continue
        st = line.strip()
        mm = re.match(r'^(\w+)\s*(.*)$', st)
        op, args = mm.group(1).upper(), mm.group(2)
        if op == 'ORG':
            out.append('\t.org %s' % hexconv(args))
        elif op == 'DB':
            for it in db_operands(args):
                if it.startswith('"'):
                    data = it[1:-1].replace('""', '"').encode('latin1')
                    out.append('\t.db ' + ','.join('0x%02X' % b for b in data))
                else:
                    out.append('\t.db %s' % hexconv(it))
        elif op == 'DW':
            out.append('\t.dw %s' % hexconv(args))
        elif op == 'DS':
            n = int(hexconv(args), 0)
            for i in range(0, n, 16):          # explicit FFh fill, as in the EPROM
                out.append('\t.db ' + ','.join(['0xFF'] * min(16, n - i)))
        else:
            args = re.sub(r'\bT0\b', 'P3.4', re.sub(r'\bT1\b', 'P3.5', args))   # not predefined in sdas8051
            out.append('\t%s %s' % (op, ram_bits(hexconv(args))))
    return out


def read_ihx(path):
    img = bytearray(b'\xff' * 0x10000)
    seen = bytearray(0x10000)
    base = 0
    for line in open(path):
        line = line.strip()
        if not line.startswith(':'):
            continue
        b = bytes.fromhex(line[1:])
        n, addr, typ = b[0], b[1] << 8 | b[2], b[3]
        if typ == 0:
            for i in range(n):
                a = (base + addr + i) & 0xFFFF
                img[a] = b[4 + i]
                seen[a] = 1
        elif typ == 4:
            base = (b[4] << 8 | b[5]) << 16
    return img, seen


def main():
    for tool in ('sdas8051', 'sdld'):
        if not shutil.which(tool):
            sys.exit('%s not found - install SDCC (brew install sdcc)' % tool)
    keep = sys.argv[sys.argv.index('--keep') + 1] if '--keep' in sys.argv else None
    work = keep or tempfile.mkdtemp(prefix='dtii_reasm_')
    os.makedirs(work, exist_ok=True)
    src = ['\t.module dtii_v18e', '\t.area CSEG (ABS,CODE)']
    for path in SRC:
        src += convert(open(path).read().split('\n'))
    asm = os.path.join(work, 'dtii.asm')
    open(asm, 'w').write('\n'.join(src) + '\n')
    r = subprocess.run(['sdas8051', '-plosgff', asm], capture_output=True, text=True, cwd=work)
    errs = (r.stdout + r.stderr).strip()
    if r.returncode or not os.path.exists(os.path.join(work, 'dtii.rel')):
        print(errs[:4000])
        sys.exit('assembly failed (sources in %s)' % work)
    if errs:
        print('assembler messages:\n' + errs[:2000])
    r = subprocess.run(['sdld', '-n', '-i', 'dtii.ihx', 'dtii.rel'], capture_output=True, text=True, cwd=work)
    if r.returncode or not os.path.exists(os.path.join(work, 'dtii.ihx')):
        print((r.stdout + r.stderr)[:4000])
        sys.exit('link failed (files in %s)' % work)
    img, seen = read_ihx(os.path.join(work, 'dtii.ihx'))
    rom = open(ROMS[0], 'rb').read() + open(ROMS[1], 'rb').read()
    ok = True
    for k, (lo, hi, name) in enumerate([(0, 0x8000, ROMS[0]), (0x8000, 0x10000, ROMS[1])]):
        diff = [a for a in range(lo, hi) if img[a] != rom[a]]
        missing = sum(1 for a in range(lo, hi) if not seen[a])
        print('%-18s %04X-%04X: %s (%d bytes emitted by the assembler, %d differences)'
              % (os.path.basename(name), lo, hi - 1, 'IDENTICAL' if not diff and not missing else 'MISMATCH',
                 (hi - lo) - missing, len(diff)))
        for a in diff[:20]:
            print('   %04X: rom %02X  reassembled %02X' % (a, rom[a], img[a]))
        ok &= not diff and not missing
    if not keep:
        shutil.rmtree(work, ignore_errors=True)
    else:
        open(os.path.join(work, 'dtii.bin'), 'wb').write(bytes(img))
        print('work files kept in', work)
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
