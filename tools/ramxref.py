#!/usr/bin/env python3
"""
RAM cross reference for the Datatest-II Plus firmware.

Internal RAM (direct addresses 00h-7Fh), bit flags (20h.0-2Fh.7) and paged XRAM
(page = P1 & 1Fh, offset = low byte of DPTR F8xxh or of @R0/@R1) are collected per function.
The XRAM page and the R0/R1/DPTR values are tracked by a simple data-flow pass:
  - state at a function entry is unknown, except the page, which is "inherited" ('?')
  - MOV P1,#imm / MOV Rn,#imm / MOV DPTR,#imm set the state, INC/DEC Rn and INC DPTR update it
  - after LCALL/ACALL the R0/R1/DPTR values are unknown; the page is kept (most helpers
    restore it), unless the callee is known to switch pages
  - at merge points conflicting values become unknown
Writes disassembly/ram_xref.txt (and is imported by tools/ram_doc.py).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if hasattr(sys.modules.get('__main__'), 'FUNCS') and hasattr(sys.modules['__main__'], 'render'):
    D = sys.modules['__main__']           # imported from a running dis8031.py
else:
    import dis8031 as D

UNK = None


def succ(pc):
    n, m, o, t, k = D.code[pc]
    out = []
    if k not in ('jmp', 'ret', 'ijmp'):
        out.append(pc + n)
    if k in ('cond', 'jmp'):
        out += [x for x in t if x in D.code and x not in D.FUNCSET or x == pc]
    return [x for x in out if x in D.code and (x not in D.FUNCSET)]


def step(pc, st):
    """st = dict(P=page/'?'/None, R0, R1, DP) -> state after the instruction"""
    st = dict(st)
    n, m, o, t, k = D.code[pc]
    r = D.ROM[pc:pc + n]
    op = r[0]
    # --- P1 (page) ---
    if op == 0x75 and r[1] == 0x90:
        st['P'] = r[2] & 0x1F
    elif op == 0x05 and r[1] == 0x90:
        st['P'] = (st['P'] + 1) & 0x1F if isinstance(st['P'], int) else UNK
    elif (op == 0x85 and r[2] == 0x90) or (op in range(0x88, 0x90) and r[1] == 0x90) or \
            (op in (0xF5, 0xD0, 0x15, 0x86, 0x87) and r[1] == 0x90):
        st['P'] = UNK
    # --- R0 / R1 ---
    for reg in (0, 1):
        R = 'R%d' % reg
        if op == 0x78 + reg:
            st[R] = r[1]
        elif op == 0x08 + reg:
            st[R] = (st[R] + 1) & 0xFF if st[R] is not None else UNK
        elif op == 0x18 + reg or op == 0xD8 + reg:
            st[R] = (st[R] - 1) & 0xFF if st[R] is not None else UNK
        elif op in (0xF8 + reg, 0xA8 + reg, 0xC8 + reg):
            st[R] = UNK
        elif op in (0xF5, 0x75, 0x85, 0xD0, 0x05, 0x15) and r[1 if op != 0x85 else 2] == reg:
            st[R] = UNK                       # direct write to 00h/01h (bank 0)
    # --- DPTR ---
    if op == 0x90:
        st['DP'] = r[1] << 8 | r[2]
    elif op == 0xA3:
        st['DP'] = (st['DP'] + 1) & 0xFFFF if st['DP'] is not None else UNK
    elif (op in (0xF5, 0x75, 0x05, 0x15, 0xD0, 0x86, 0x87) or op in range(0x88, 0x90)) and r[1] in (0x82, 0x83) \
            or (op == 0x85 and r[2] in (0x82, 0x83)):
        st['DP'] = UNK
    if k == 'call':
        st['R0'] = st['R1'] = st['DP'] = UNK
        if t and t[0] in EXIT_PAGE:
            st['P'] = EXIT_PAGE[t[0]]
    return st


def meet(a, b):
    return {k: (a[k] if a[k] == b[k] else UNK) for k in a}


ENTRY_PAGE = {}     # function -> page inherited from all its callers (if they agree)
TBL_FED = set()     # functions whose table dispatchers were seen
EXIT_PAGE = {}      # function -> page selected when it returns (if fixed and not restored)


def analyse_function(entry):
    start = {'P': ENTRY_PAGE.get(entry, '?'), 'R0': UNK, 'R1': UNK, 'DP': UNK}
    IN = {entry: start}
    work = [entry]
    body = D.BODY[entry]
    while work:
        pc = work.pop()
        out = step(pc, IN[pc])
        for s in succ(pc):
            if s not in body:
                continue
            new = out if s not in IN else meet(IN[s], out)
            if s not in IN or new != IN[s]:
                IN[s] = new
                work.append(s)
    return IN


IRAM = {}      # addr -> {func: set('r','w')}
BITS = {}      # bitaddr -> {func: set}
XRAM = {}      # (page, off) -> {func: set}
XRAM_UNK = {}  # off -> {func}   page unknown
XACC = {}      # pc -> (page or None, offset) of each MOVX into the F8xx window


def add(d, key, f, mode):
    d.setdefault(key, {}).setdefault(f, set()).add(mode)


WRITE_DIRECT = {0x75, 0xF5, 0x85, 0x86, 0x87, 0x88, 0x89, 0x8A, 0x8B, 0x8C, 0x8D, 0x8E, 0x8F,
                0x05, 0x15, 0x42, 0x43, 0x52, 0x53, 0x62, 0x63, 0xD0, 0xC5, 0xD5}


def propagate_pages(rounds=6):
    """interprocedural: a function's entry page = page at all call sites, if identical"""
    for _ in range(rounds):
        seen = {}
        for f in D.FUNCS:
            IN = analyse_function(f)
            for pc, st in IN.items():
                n, m, o, t, k = D.code[pc]
                pv = st['P'] if isinstance(st['P'], int) else 'X'
                if k in ('call', 'jmp') and t and t[0] in D.FUNCSET and t[0] != f:
                    seen.setdefault(t[0], set()).add(pv)
                # table dispatch: every entry of the table inherits the dispatcher's page
                if k in ('call', 'jmp') and t and t[0] == 0x4280 and st['DP'] in D.jt_tables:
                    for e in D.jt_tables[st['DP']]:
                        if e in D.FUNCSET:
                            seen.setdefault(e, set()).add(pv)
                            TBL_FED.add(e)
                if k == 'ijmp' and st['DP'] is not None:
                    a = st['DP']
                    while a in D.code and D.code[a][1] in ('LJMP', 'AJMP', 'SJMP', 'NOP'):
                        tt = D.code[a][3]
                        for e in ([a] if a in D.FUNCSET else []) + [x for x in tt if x in D.FUNCSET]:
                            seen.setdefault(e, set()).add(pv)
                            TBL_FED.add(e)
                        a += D.code[a][0]
        changed = False
        # exit pages: page at every RET is the same constant and P1 is not saved/restored
        for f in D.FUNCS:
            IN = analyse_function(f)
            body = D.BODY[f]
            if any(D.ROM[pc] == 0xC0 and D.ROM[pc + 1] == 0x90 for pc in body):
                continue                      # PUSH P1 ... POP P1: page preserved
            rets = {step(pc, IN[pc])['P'] for pc in IN if D.code[pc][1] == 'RET'}
            if len(rets) == 1:
                v = rets.pop()
                if isinstance(v, int) and EXIT_PAGE.get(f) != v:
                    EXIT_PAGE[f] = v
                    changed = True
        for g, ps in seen.items():
            # only callers known; table/ISR-entered functions keep '?'
            nonfunc_refs = [x for x in D.xrefs.get(g, ()) if x in D.jt_tables and g not in TBL_FED]
            v = ps.pop() if len(ps) == 1 and not nonfunc_refs else None
            if isinstance(v, int) and ENTRY_PAGE.get(g) != v:
                ENTRY_PAGE[g] = v
                changed = True
        if not changed:
            break


def setx(pc, key, off):
    """record the XRAM access at pc; a resolved page is never overwritten by an unknown one"""
    pg = key if isinstance(key, int) else None
    if pc in XACC and XACC[pc][0] is not None and pg is None:
        return
    XACC[pc] = (pg, off)


def scan():
    propagate_pages()
    for f in D.FUNCS:
        IN = analyse_function(f)
        fn = D.lname(f)
        for pc in sorted(IN):
            st = IN[pc]
            n, m, o, t, k = D.code[pc]
            r = D.ROM[pc:pc + n]
            op = r[0]
            # direct addresses
            dirs = []
            if op == 0x85:
                dirs = [(r[1], 'r'), (r[2], 'w')]
            elif op in (0x75, 0xF5, 0x86, 0x87, 0x88, 0x89, 0x8A, 0x8B, 0x8C, 0x8D, 0x8E, 0x8F, 0xD0):
                dirs = [(r[1], 'w')]
            elif op in (0x05, 0x15, 0x42, 0x43, 0x52, 0x53, 0x62, 0x63, 0xC5, 0xD5):
                dirs = [(r[1], 'rw')]
            elif op in (0xE5, 0x25, 0x35, 0x45, 0x55, 0x65, 0x95, 0xB5, 0xC0, 0xA6, 0xA7) or \
                    (0xA8 <= op <= 0xAF):
                dirs = [(r[1], 'r')]
            for a, mode in dirs:
                if a < 0x80:
                    for ch in mode:
                        add(IRAM, a, fn, ch)
            # bit addresses
            if op in (0x10, 0x20, 0x30, 0xA2, 0x72, 0x82, 0xA0, 0xB0):
                if r[1] < 0x80:
                    add(BITS, r[1], fn, 'r')
                    if op == 0x10:
                        add(BITS, r[1], fn, 'w')
            if op in (0xC2, 0xD2, 0xB2, 0x92) and r[1] < 0x80:
                add(BITS, r[1], fn, 'w')
            # XRAM
            if op in (0xE0, 0xF0) and st['DP'] is not None and 0xF800 <= st['DP'] <= 0xF8FF:
                mode = 'r' if op == 0xE0 else 'w'
                key = st['P']
                setx(pc, key, st['DP'] & 0xFF)
                if key in (None, '?'):
                    add(XRAM_UNK, st['DP'] & 0xFF, fn, mode)
                else:
                    add(XRAM, (key, st['DP'] & 0xFF), fn, mode)
            if op in (0xE2, 0xE3, 0xF2, 0xF3):
                rv = st['R%d' % (op & 1)]
                mode = 'r' if op in (0xE2, 0xE3) else 'w'
                if rv is not None:
                    key = st['P']
                    setx(pc, key, rv)
                    if key in (None, '?'):
                        add(XRAM_UNK, rv, fn, mode)
                    else:
                        add(XRAM, (key, rv), fn, mode)


scan()


def fmt(d):
    return ', '.join('%s(%s)' % (f, ''.join(sorted(m))) for f, m in sorted(d.items()))


if __name__ == '__main__':
    out = ['# RAM cross reference (generated by tools/ramxref.py)',
           '# r = read, w = write. XRAM page tracked from MOV P1,#imm within the function.', '']
    out.append('## Internal RAM (direct addresses)')
    for a in sorted(IRAM):
        out.append('%02X  %s' % (a, fmt(IRAM[a])))
    out += ['', '## Bit flags']
    for a in sorted(BITS):
        out.append('%02X.%d  %s' % (0x20 + a // 8, a % 8, fmt(BITS[a])))
    out += ['', '## XRAM by page:offset']
    for p, o in sorted(XRAM):
        out.append('%02X:%02X  %s' % (p, o, fmt(XRAM[(p, o)])))
    out += ['', '## XRAM with unknown/inherited page (offset only)']
    for o in sorted(XRAM_UNK):
        out.append('??:%02X  %s' % (o, fmt(XRAM_UNK[o])))
    open(os.path.join(D.ROOT, 'disassembly', 'ram_xref.txt'), 'w').write('\n'.join(out) + '\n')
    pages = sorted({p for p, o in XRAM})
    print('iram %d, bits %d, xram %d locations on pages %s, unknown-page offsets %d'
          % (len(IRAM), len(BITS), len(XRAM), pages, len(XRAM_UNK)))
