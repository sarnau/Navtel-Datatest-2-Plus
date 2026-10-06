#!/usr/bin/env python3
"""Per-function digest (I/O, RAM, strings, callers, callees) to support naming.
Writes disassembly/function_digest.txt"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dis8031 as D

subs = sorted({a for a, k in D.labels.items() if k == "sub" and a in D.code} | {a for a in D.NAMES if a in D.code})
subset = set(subs)
ent_of = {}


def body(entry):
    seen, stack = set(), [entry]
    while stack:
        pc = stack.pop()
        while pc in D.code and pc not in seen:
            if pc != entry and pc in subset:
                break
            seen.add(pc)
            n, m, o, t, k = D.code[pc]
            if k in ('cond', 'jmp'):
                for x in t:
                    if x not in subset:
                        stack.append(x)
            if k in ('jmp', 'ret', 'ijmp'):
                break
            pc += n
    return seen


bodies = {}
for a in subs:
    bodies[a] = body(a)
    for pc in bodies[a]:
        ent_of.setdefault(pc, a)


def fname(a):
    return D.lname(a)


def strat(a):
    m = re.match(rb'[\x20-\x7e]{3,}', D.ROM[a:a + 40])
    return m.group().decode() if m else None


out = []
for a in subs:
    B = sorted(bodies[a])
    calls, io, xr, strs, msgs, pages, bits, dirs, tails, tbls = set(), set(), set(), [], set(), set(), set(), set(), set(), set()
    reti = False
    prevA = None
    for pc in B:
        n, m, o, t, k = D.code[pc]
        raw = D.ROM[pc:pc + n]
        if k == 'call':
            for x in t:
                calls.add(fname(x))
                if x == 0x018B and prevA is not None:
                    msgs.add('%02X:"%s"' % (prevA, D.ROM[0x8000 + (prevA & 0xF0):0x8010 + (prevA & 0xF0)].decode('latin1').strip()))
        if k == 'jmp':
            for x in t:
                if x in subset and x != a:
                    tails.add(fname(x))
        if m == 'RETI':
            reti = True
        if raw[0] == 0x74:
            prevA = raw[1]
        elif raw[0] != 0x90:
            prevA = None
        if raw[0] == 0x90:
            v = raw[1] << 8 | raw[2]
            if v >= 0xF900:
                io.add('%04X' % v)
            elif v >= 0xF800:
                xr.add('%02X' % (v & 0xFF))
            elif v in D.jt_tables:
                tbls.add('TBL_%04X' % v)
            else:
                st = strat(v)
                if st:
                    strs.append('"%s"' % st[:24])
                else:
                    tbls.add('%04X' % v)
        if raw[0] == 0x75 and raw[1] == 0x90:
            pages.add('%X' % (raw[2] & 0x1F))
        if m in ('SETB', 'CLR', 'JB', 'JNB', 'JBC', 'CPL') and re.match(r'2[0-9A-F]h\.\d', o):
            bits.add(o.split(',')[0])
    callers = sorted({fname(ent_of.get(x, x)) for x in D.xrefs.get(a, ())})
    out.append('== %04X %s  instr=%d%s%s' % (a, fname(a), len(B), ' RETI' if reti else '', ' [heur]' if a in D.heur else ''))
    if a in D.DESCR:
        out.append('   desc: ' + D.DESCR[a])
    for lab, v in (('callers', callers), ('calls', sorted(calls)), ('tailjmp', sorted(tails)), ('io', sorted(io)),
                   ('xram', sorted(xr)), ('pages', sorted(pages)), ('strings', strs), ('msg16', sorted(msgs)),
                   ('tables', sorted(tbls)), ('bits', sorted(bits))):
        if v:
            out.append('   %-8s %s' % (lab + ':', ' '.join(v)[:400]))
open(os.path.join(D.ROOT, 'disassembly', 'function_digest.txt'), 'w').write('\n'.join(out) + '\n')
print(len(subs), 'functions')
