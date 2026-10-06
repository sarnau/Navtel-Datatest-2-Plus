#!/usr/bin/env python3
"""compact view of the disassembly between two addresses: view.py START END"""
import os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
lo, hi = int(sys.argv[1], 16), int(sys.argv[2], 16)
f = 'DTII+_V18_ei_0000-7FFF.asm' if lo < 0x8000 else 'DTII+_V18_eE_8000-FFFF.asm'
on = False
for line in open(os.path.join(ROOT, 'disassembly', f)):
    m = re.search(r'; ([0-9A-F]{4})(:|\s)', line)
    if m:
        a = int(m.group(1), 16)
        on = lo <= a < hi
        if a >= hi:
            break
    if not on or not line.strip() or line.startswith(';-'):
        continue
    line = re.sub(r'\s+; ([0-9A-F]{4}): [0-9A-F]+\s*', r' ;\1 ', line.rstrip())
    line = re.sub(r'paged data RAM \(page = P1 & 1Fh\), offset', 'xram', line)
    print(line.replace('    ', ' ', 1).rstrip())
