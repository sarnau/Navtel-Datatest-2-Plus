#!/usr/bin/env python3
"""Parser for tools/ram/*.txt (RAM symbol/documentation files, format in tools/ram/BRIEF.md)."""
import glob, os, re

HERE = os.path.dirname(os.path.abspath(__file__))


class Item:
    def __init__(self, kind, page, addr, bit, name, size, desc, area):
        self.kind, self.page, self.addr, self.bit = kind, page, addr, bit
        self.name, self.size, self.desc, self.area = name, size, desc, area


def load(d=os.path.join(HERE, 'ram')):
    areas, items = [], []          # areas: (id, title, [prose], [items])
    for path in sorted(glob.glob(os.path.join(d, '*.txt'))):
        cur = None
        for raw in open(path):
            line = raw.rstrip('\n')
            st = line.strip()
            if not st or st.startswith('#'):
                continue
            if st.startswith('AREA'):
                f = st.split(None, 2)
                cur = (f[1] if len(f) > 1 else '?', f[2] if len(f) > 2 else '', [], [])
                areas.append(cur)
                continue
            if st.startswith('|'):
                if cur is not None:
                    cur[2].append(st[1:].strip() if st[1:2] == ' ' else st[1:])
                continue
            body, _, desc = st.partition(';')
            f = body.split()
            if not f:
                continue
            kind = f[0]
            try:
                if kind == 'IRAM':
                    it = Item(kind, None, int(f[1], 16), None, f[2], int(f[3]) if len(f) > 3 else 1, desc.strip(), cur)
                elif kind == 'BIT':
                    b, bit = f[1].split('.')
                    it = Item(kind, None, int(b, 16), int(bit), f[2], None, desc.strip(), cur)
                elif kind in ('XRAM', 'FIELD'):
                    pg, off = f[1].split(':')
                    it = Item(kind, int(pg, 16), int(off, 16), None, f[2], int(f[3]) if len(f) > 3 and f[3].isdigit() else 1,
                              desc.strip(), cur)
                else:
                    continue
            except (ValueError, IndexError):
                print('ramsyms: cannot parse %s: %s' % (os.path.basename(path), st))
                continue
            items.append(it)
            if cur is not None:
                cur[3].append(it)
    return areas, items


def lookup_tables(items):
    """name lookups for annotation: iram[addr], bits[bitaddr], xram[(page, off)]"""
    iram, bits, xram = {}, {}, {}
    for it in items:
        if it.kind == 'IRAM':
            for i in range(it.size or 1):
                iram.setdefault(it.addr + i, it.name + ('+%d' % i if i else ''))
        elif it.kind == 'BIT':
            bits[(it.addr - 0x20) * 8 + it.bit] = it.name
        else:
            n = it.size or 1
            for i in range(min(n, 256 - it.addr)):
                key = (it.page, it.addr + i)
                # FIELD (inner) wins over XRAM (container)
                if it.kind == 'FIELD' or key not in xram:
                    xram[key] = it.name + ('+%d' % i if i else '')
    return iram, bits, xram
