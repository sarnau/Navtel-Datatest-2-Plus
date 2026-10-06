#!/usr/bin/env python3
"""
dis8031.py - labelled MCS-51 (8031) disassembler for the Datatest-II Plus V18.e ROMs.

The two 27256 EPROM images form one flat 64 KB code space:
    DTII+ V18.ei.bin  -> 0x0000-0x7FFF
    DTII+ V18.eE.bin  -> 0x8000-0xFFFF

Method
  1. Recursive-descent trace from the reset/interrupt vectors.
  2. Jump tables are resolved:
       - "MOV DPTR,#tbl ... LCALL/LJMP 4280" (big-endian word table dispatcher)
       - "MOV DPTR,#tbl ... JMP @A+DPTR"     (table of LJMP/AJMP/SJMP instructions)
  3. Gaps that directly follow an unconditional transfer (RET/LJMP/SJMP...) are
     speculatively decoded as code if they decode cleanly (marked "; [heur]").
  4. Everything else is emitted as data: printable runs as DB "text",
     0xFF fill compressed, other bytes as hex DB with an ASCII comment.

Usage:  python3 dis8031.py [outdir]
"""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LO = open(os.path.join(ROOT, 'DTII+ V18.ei.bin'), 'rb').read()
HI = open(os.path.join(ROOT, 'DTII+ V18.eE.bin'), 'rb').read()
ROM = LO + HI
assert len(ROM) == 0x10000

# ---------------------------------------------------------------- symbols
SFR = {0x80: 'P0', 0x81: 'SP', 0x82: 'DPL', 0x83: 'DPH', 0x87: 'PCON', 0x88: 'TCON', 0x89: 'TMOD',
       0x8a: 'TL0', 0x8b: 'TL1', 0x8c: 'TH0', 0x8d: 'TH1', 0x90: 'P1', 0x98: 'SCON', 0x99: 'SBUF',
       0xa0: 'P2', 0xa8: 'IE', 0xb0: 'P3', 0xb8: 'IP', 0xd0: 'PSW', 0xe0: 'ACC', 0xf0: 'B'}
BITS = {0x88: 'IT0', 0x89: 'IE0', 0x8a: 'IT1', 0x8b: 'IE1', 0x8c: 'TR0', 0x8d: 'TF0', 0x8e: 'TR1',
        0x8f: 'TF1', 0x98: 'RI', 0x99: 'TI', 0x9a: 'RB8', 0x9b: 'TB8', 0x9c: 'REN', 0x9d: 'SM2',
        0x9e: 'SM1', 0x9f: 'SM0', 0xa8: 'EX0', 0xa9: 'ET0', 0xaa: 'EX1', 0xab: 'ET1', 0xac: 'ES',
        0xaf: 'EA', 0xb8: 'PX0', 0xb9: 'PT0', 0xba: 'PX1', 0xbb: 'PT1', 0xbc: 'PS',
        0xd7: 'CY', 0xd6: 'AC', 0xd5: 'F0', 0xd4: 'RS1', 0xd3: 'RS0', 0xd2: 'OV', 0xd0: 'P',
        0xb0: 'RXD', 0xb1: 'TXD', 0xb2: 'INT0', 0xb3: 'INT1', 0xb4: 'T0', 0xb5: 'T1', 0xb6: 'WR', 0xb7: 'RD'}

# external (MOVX @DPTR) hardware addresses
IO = {
    0xF900: 'LCD_CMD (HD44780 instruction write)',
    0xF901: 'LCD_DATA (HD44780 data write)',
    0xF902: 'LCD_STAT (HD44780 busy flag/address read)',
    0xFA00: 'KBD (bits0-4 key code, 10h = none)',
    0xFB00: 'OUTLATCH (LEDs/control, shadow in 2Dh)',
    0xFE03: 'SCC_INTACK (interrupt vector read)',
}
SCC_REG = {0: 'WR0/RR0 cmd/status', 1: 'WR1 int/xfer mode', 2: 'WR2/RR2 vector', 3: 'WR3/RR3 Rx params',
           4: 'WR4 Tx/Rx misc', 5: 'WR5 Tx params/DTR/RTS', 6: 'WR6 sync/addr', 7: 'WR7 sync/flag',
           8: 'WR8/RR8 data', 9: 'WR9 master int ctl', 10: 'WR10/RR10 misc', 11: 'WR11 clock mode',
           12: 'WR12/RR12 BRG TC low', 13: 'WR13/RR13 BRG TC high', 14: 'WR14 misc/DPLL',
           15: 'WR15/RR15 ext/status IE'}
for a in range(0x20):
    IO[0xFD00 + a] = 'SCC %s ch%s' % (SCC_REG[a >> 1], 'odd' if a & 1 else 'even')


def io_comment(addr):
    if addr in IO:
        return IO[addr]
    if 0xF800 <= addr <= 0xF8FF:
        return 'XRAM window, offset %02Xh' % (addr & 0xFF)
    return None


# well-known routines / entry points (names used in the listing)
NAMES = {
    0x0000: 'RESET', 0x0003: 'VEC_INT0', 0x0006: 'VEC_SOFT_0006', 0x000B: 'VEC_TIMER0',
    0x0013: 'VEC_INT1', 0x001B: 'VEC_TIMER1', 0x001E: 'COLD_START',
    0x0185: 'LCD_INIT_TBL', 0x018B: 'LCD_SHOW_MSG16', 0x01CA: 'DELAY',
    0x4262: 'COPY_CODE_TO_XRAM_N', 0x426A: 'COPY_STR0_TO_XRAM', 0x4275: 'COPY_STRFF_TO_XRAM',
    0x4280: 'JUMP_TABLE_DISPATCH', 0x42D8: 'PARSE_DECIMAL',
    0x449D: 'FIELD_EDIT_HANDLER',
    0x5121: 'ISR_INT0_SCC', 0x8240: 'SCC_VECTOR_TABLE',
    0x84C4: 'MAIN_INIT', 0x8544: 'COLD_INIT_DATA_RAM',
    0x863E: 'TASK_EXIT', 0x8671: 'SCHEDULER',
    0x875E: 'ISR_TIMER0_1MS', 0x8873: 'ISR_INT1_KEYBOARD', 0xB2BA: 'ISR_TIMER1_50MS',
    0x8AB9: 'LCD_CGRAM_GLYPHS', 0x8AF9: 'DEFAULT_SETUPS',
    0x8000: 'MSG16_TABLE', 0xFFFF: 'SOFT_RESET',
    0x983A: 'SAVE_REGS', 0x984D: 'RESTORE_REGS', 0x801D: 'VERSION_TAG_HI', 0x0010: 'VERSION_TAG_LO',
}

# additional names + one-line descriptions from tools/names.txt
#   format:  ADDR  NAME  [; description]
DESCR = {}
EXTRA_DATA = []
FILE_NAMED = set()     # addresses named in names.txt (treated as code entry points)


def load_names(path=os.path.join(HERE, 'names.txt')):
    if not os.path.exists(path):
        return
    for line in open(path):
        line = line.rstrip('\n')
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        body, _, desc = line.partition(';')
        f = body.split()
        if len(f) < 2:
            continue
        if f[0] == 'DATA':
            a, e = int(f[1], 16), int(f[2], 16)
            EXTRA_DATA.append((a, e, 'bytes'))
            if len(f) > 3:
                NAMES[a] = f[3]
            if desc.strip():
                DESCR[a] = desc.strip()
            continue
        a = int(f[0], 16)
        NAMES[a] = f[1]
        FILE_NAMED.add(a)
        if desc.strip():
            DESCR[a] = desc.strip()


load_names()


def fix_descr_refs():
    """replace SUB_xxxx / L_xxxx placeholders in descriptions by the current names"""
    for a, d in DESCR.items():
        DESCR[a] = re.sub(r'\b(?:SUB|L)_([0-9A-F]{4})\b',
                          lambda m: NAMES.get(int(m.group(1), 16), m.group(1) + 'h'), d)


fix_descr_refs()

# fixed data regions (start, end_exclusive, kind)
DATA_REGIONS = [
    (0x0010, 0x0012, 'bytes'),     # version tag "8e" inside the vector area
    (0x0185, 0x018B, 'bytes'),     # LCD init command table
    (0x8000, 0x8240, 'msg16'),     # 16-char LCD message table
    (0x8AB9, 0x8AF9, 'bytes'),     # CGRAM glyphs
    (0x8AF9, 0x8BA2, 'bytes'),     # default setups
    (0x7BC0, 0x7DE0, 'bytes'),     # code conversion tables
]
DATA_REGIONS += EXTRA_DATA

ENTRIES = [0x0000, 0x0003, 0x0006, 0x000B, 0x0013, 0x001B]


# ---------------------------------------------------------------- decoder
def d(a):
    return SFR.get(a, '%02Xh' % a) if a >= 0x80 else ('%02Xh' % a if a >= 0x0A else '%02Xh' % a)


def b(a):
    if a in BITS:
        return BITS[a]
    if a < 0x80:
        return '%02Xh.%d' % (0x20 + a // 8, a % 8)
    base = a & 0xF8
    return '%s.%d' % (SFR.get(base, '%02Xh' % base), a & 7)


def decode(pc):
    """returns (length, mnemonic, operands-format, targets, kind)
    kind: 'jmp' unconditional, 'ret', 'call', 'cond', 'ijmp', None"""
    op = ROM[pc]
    b1 = ROM[(pc + 1) & 0xFFFF]
    b2 = ROM[(pc + 2) & 0xFFFF]

    def rel(off, n):
        return (pc + n + (off - 256 if off > 127 else off)) & 0xFFFF

    lo4 = op & 0xF
    if lo4 == 1:
        t = ((op & 0xE0) << 3) | b1 | ((pc + 2) & 0xF800)
        if op & 0x10:
            return 2, 'ACALL', '{%04X}' % t, [t], 'call'
        return 2, 'AJMP', '{%04X}' % t, [t], 'jmp'
    L = lambda x: '{%04X}' % x
    T = {
        0x00: (1, 'NOP', ''), 0x03: (1, 'RR', 'A'), 0x04: (1, 'INC', 'A'), 0x13: (1, 'RRC', 'A'),
        0x14: (1, 'DEC', 'A'), 0x23: (1, 'RL', 'A'), 0x33: (1, 'RLC', 'A'),
        0x83: (1, 'MOVC', 'A,@A+PC'), 0x93: (1, 'MOVC', 'A,@A+DPTR'), 0x84: (1, 'DIV', 'AB'),
        0xA4: (1, 'MUL', 'AB'), 0xA3: (1, 'INC', 'DPTR'), 0xC4: (1, 'SWAP', 'A'), 0xD4: (1, 'DA', 'A'),
        0xE4: (1, 'CLR', 'A'), 0xF4: (1, 'CPL', 'A'), 0xC3: (1, 'CLR', 'C'), 0xD3: (1, 'SETB', 'C'),
        0xB3: (1, 'CPL', 'C'), 0xE0: (1, 'MOVX', 'A,@DPTR'), 0xF0: (1, 'MOVX', '@DPTR,A'),
        0xE2: (1, 'MOVX', 'A,@R0'), 0xE3: (1, 'MOVX', 'A,@R1'), 0xF2: (1, 'MOVX', '@R0,A'),
        0xF3: (1, 'MOVX', '@R1,A'),
        0x90: (3, 'MOV', 'DPTR,#%04Xh' % (b1 << 8 | b2)), 0x74: (2, 'MOV', 'A,#%02Xh' % b1),
        0x75: (3, 'MOV', '%s,#%02Xh' % (d(b1), b2)), 0x85: (3, 'MOV', '%s,%s' % (d(b2), d(b1))),
        0xE5: (2, 'MOV', 'A,%s' % d(b1)), 0xF5: (2, 'MOV', '%s,A' % d(b1)),
        0xC0: (2, 'PUSH', d(b1)), 0xD0: (2, 'POP', d(b1)), 0x05: (2, 'INC', d(b1)), 0x15: (2, 'DEC', d(b1)),
        0x42: (2, 'ORL', '%s,A' % d(b1)), 0x43: (3, 'ORL', '%s,#%02Xh' % (d(b1), b2)),
        0x52: (2, 'ANL', '%s,A' % d(b1)), 0x53: (3, 'ANL', '%s,#%02Xh' % (d(b1), b2)),
        0x62: (2, 'XRL', '%s,A' % d(b1)), 0x63: (3, 'XRL', '%s,#%02Xh' % (d(b1), b2)),
        0x72: (2, 'ORL', 'C,%s' % b(b1)), 0x82: (2, 'ANL', 'C,%s' % b(b1)),
        0xA0: (2, 'ORL', 'C,/%s' % b(b1)), 0xB0: (2, 'ANL', 'C,/%s' % b(b1)),
        0x92: (2, 'MOV', '%s,C' % b(b1)), 0xA2: (2, 'MOV', 'C,%s' % b(b1)), 0xB2: (2, 'CPL', b(b1)),
        0xC2: (2, 'CLR', b(b1)), 0xD2: (2, 'SETB', b(b1)), 0xC5: (2, 'XCH', 'A,%s' % d(b1)),
        0x24: (2, 'ADD', 'A,#%02Xh' % b1), 0x34: (2, 'ADDC', 'A,#%02Xh' % b1),
        0x44: (2, 'ORL', 'A,#%02Xh' % b1), 0x54: (2, 'ANL', 'A,#%02Xh' % b1),
        0x64: (2, 'XRL', 'A,#%02Xh' % b1), 0x94: (2, 'SUBB', 'A,#%02Xh' % b1),
        0x25: (2, 'ADD', 'A,%s' % d(b1)), 0x35: (2, 'ADDC', 'A,%s' % d(b1)), 0x45: (2, 'ORL', 'A,%s' % d(b1)),
        0x55: (2, 'ANL', 'A,%s' % d(b1)), 0x65: (2, 'XRL', 'A,%s' % d(b1)), 0x95: (2, 'SUBB', 'A,%s' % d(b1)),
        0x86: (2, 'MOV', '%s,@R0' % d(b1)), 0x87: (2, 'MOV', '%s,@R1' % d(b1)),
        0xA6: (2, 'MOV', '@R0,%s' % d(b1)), 0xA7: (2, 'MOV', '@R1,%s' % d(b1)),
        0x76: (2, 'MOV', '@R0,#%02Xh' % b1), 0x77: (2, 'MOV', '@R1,#%02Xh' % b1),
        0xD6: (1, 'XCHD', 'A,@R0'), 0xD7: (1, 'XCHD', 'A,@R1'),
    }
    if op in T:
        n, m, o = T[op]
        return n, m, o, [], None
    if op == 0x02:
        t = b1 << 8 | b2
        return 3, 'LJMP', L(t), [t], 'jmp'
    if op == 0x12:
        t = b1 << 8 | b2
        return 3, 'LCALL', L(t), [t], 'call'
    if op == 0x22:
        return 1, 'RET', '', [], 'ret'
    if op == 0x32:
        return 1, 'RETI', '', [], 'ret'
    if op == 0x73:
        return 1, 'JMP', '@A+DPTR', [], 'ijmp'
    if op == 0x80:
        t = rel(b1, 2)
        return 2, 'SJMP', L(t), [t], 'jmp'
    cond2 = {0x40: 'JC', 0x50: 'JNC', 0x60: 'JZ', 0x70: 'JNZ'}
    if op in cond2:
        t = rel(b1, 2)
        return 2, cond2[op], L(t), [t], 'cond'
    if op in (0x10, 0x20, 0x30):
        t = rel(b2, 3)
        return 3, {0x10: 'JBC', 0x20: 'JB', 0x30: 'JNB'}[op], '%s,%s' % (b(b1), L(t)), [t], 'cond'
    if op == 0xD5:
        t = rel(b2, 3)
        return 3, 'DJNZ', '%s,%s' % (d(b1), L(t)), [t], 'cond'
    if op == 0xB4:
        t = rel(b2, 3)
        return 3, 'CJNE', 'A,#%02Xh,%s' % (b1, L(t)), [t], 'cond'
    if op == 0xB5:
        t = rel(b2, 3)
        return 3, 'CJNE', 'A,%s,%s' % (d(b1), L(t)), [t], 'cond'
    if op >= 0x06 and lo4 >= 6:
        r = 'R%d' % (op & 7) if lo4 >= 8 else '@R%d' % (op & 1)
        g = op & 0xF0
        G = {0x00: ('INC', '%s'), 0x10: ('DEC', '%s'), 0x20: ('ADD', 'A,%s'), 0x30: ('ADDC', 'A,%s'),
             0x40: ('ORL', 'A,%s'), 0x50: ('ANL', 'A,%s'), 0x60: ('XRL', 'A,%s'), 0x90: ('SUBB', 'A,%s'),
             0xC0: ('XCH', 'A,%s'), 0xE0: ('MOV', 'A,%s'), 0xF0: ('MOV', '%s,A')}
        if g in G:
            return 1, G[g][0], G[g][1] % r, [], None
        if g == 0x70:
            return 2, 'MOV', '%s,#%02Xh' % (r, b1), [], None
        if g == 0x80:
            return 2, 'MOV', '%s,%s' % (d(b1), r), [], None
        if g == 0xA0:
            return 2, 'MOV', '%s,%s' % (r, d(b1)), [], None
        if g == 0xB0:
            t = rel(b2, 3)
            return 3, 'CJNE', '%s,#%02Xh,%s' % (r, b1, L(t)), [t], 'cond'
        if g == 0xD0 and lo4 >= 8:
            t = rel(b1, 2)
            return 2, 'DJNZ', '%s,%s' % (r, L(t)), [t], 'cond'
    return 1, None, None, [], 'bad'   # 0xA5 only


# ---------------------------------------------------------------- analysis
USED_END = {0: 0x7FA2, 1: 0xC929}       # beyond: 0xFF fill
code = {}            # addr -> decoded tuple
owner = {}           # byte addr -> instruction start
labels = {}          # addr -> kind ('sub','loc','tbl','jt')
heur = set()
jt_tables = {}       # table addr -> list of entries  (4280 word tables)
xrefs = {}


def in_data(a):
    for s, e, _ in DATA_REGIONS:
        if s <= a < e:
            return True
    return False


def valid_target(t):
    return (t < USED_END[0]) or (0x8000 <= t < USED_END[1])


def trace(start, heuristic=False):
    stack = [start]
    new = []
    while stack:
        pc = stack.pop()
        while True:
            if pc in code or not valid_target(pc) or in_data(pc):
                break
            if pc in owner:      # overlaps an existing instruction
                break
            n, m, o, t, k = decode(pc)
            if k == 'bad':
                break
            if any((pc + i) in owner or in_data(pc + i) for i in range(n)):
                break
            code[pc] = (n, m, o, t, k)
            for i in range(n):
                owner[pc + i] = pc
            if heuristic:
                heur.add(pc)
            new.append(pc)
            for x in t:
                xrefs.setdefault(x, set()).add(pc)
                labels.setdefault(x, 'sub' if k == 'call' else 'loc')
                if k == 'call':
                    labels[x] = 'sub'
                stack.append(x)
            if k in ('jmp', 'ret', 'ijmp'):
                break
            pc += n
    return new


def prev_dptr(pc, maxback=6):
    """walk back over decoded instructions to find MOV DPTR,#imm"""
    p = pc
    for _ in range(maxback):
        # find previous instruction start
        q = None
        for k in range(1, 4):
            if (p - k) in code and code[p - k][0] == k:
                q = p - k
                break
        if q is None:
            return None
        if ROM[q] == 0x90:
            return ROM[q + 1] << 8 | ROM[q + 2]
        n, m, o, t, kk = code[q]
        if kk in ('jmp', 'ret', 'call') and not (kk == 'call'):
            return None
        p = q
    return None


def looks_like_code(t, depth=6):
    pc = t
    for _ in range(depth):
        if not valid_target(pc) or in_data(pc):
            return False
        n, m, o, tt, k = decode(pc)
        if k == 'bad':
            return False
        for x in tt:
            if not valid_target(x):
                return False
        if k in ('jmp', 'ret', 'ijmp'):
            return True
        pc += n
    return True


def dptr_refs():
    return {ROM[p + 1] << 8 | ROM[p + 2] for p in code if ROM[p] == 0x90}


def resolve_tables():
    found = False
    drefs = dptr_refs()
    for pc, (n, m, o, t, k) in list(code.items()):
        # word-table dispatcher
        if m in ('LCALL', 'LJMP') and t == [0x4280]:
            tbl = prev_dptr(pc)
            if tbl is None or tbl in jt_tables:
                continue
            ents = []
            a = tbl
            while True:
                if a in owner or in_data(a) or (a != tbl and (a in labels or a in drefs or a in PRIOR_DREFS)) \
                        or a in PRIOR_CODE or (a + 1) in PRIOR_CODE or any(tbl <= x <= a + 1 for x in ents):
                    break
                w = ROM[a] << 8 | ROM[a + 1]
                if not valid_target(w) or not looks_like_code(w):
                    break
                ents.append(w)
                a += 2
                if len(ents) > 64:
                    break
            if ents:
                jt_tables[tbl] = ents
                labels[tbl] = 'tbl'
                for i in range(tbl, tbl + 2 * len(ents)):
                    owner[i] = tbl
                for w in ents:
                    labels.setdefault(w, 'loc')
                    xrefs.setdefault(w, set()).add(tbl)
                    trace(w)
                found = True
        # JMP @A+DPTR with a table of jump instructions
        if k == 'ijmp':
            tbl = prev_dptr(pc)
            if tbl is None or tbl in code:
                continue
            labels[tbl] = 'jt'
            a = tbl
            cnt = 0
            while valid_target(a) and a not in code and cnt < 64:
                n2, m2, o2, t2, k2 = decode(a)
                if m2 in ('LJMP', 'AJMP', 'SJMP'):
                    trace(a)
                elif m2 == 'NOP' and ROM[a + 1] in (0x00, 0x02):
                    trace_nop = a
                    code[a] = (n2, m2, o2, t2, k2)
                    owner[a] = a
                else:
                    break
                a += n2
                cnt += 1
            found = True
    return found


VECTORS = {0x0000, 0x0003, 0x0006, 0x000B, 0x0013, 0x001B}


def plausible_target(x):
    """branch target acceptable for heuristically decoded code"""
    if not valid_target(x) or in_data(x):
        return False
    if x < 0x1E and x not in VECTORS:
        return False
    if x in owner and owner[x] != x:     # into the middle of known code/table
        return False
    if ROM[x] == 0xFF and ROM[x + 1] == 0xFF:
        return False
    return True


def gap_heuristic():
    """decode gaps that directly follow an unconditional transfer"""
    added = False
    starts = sorted(code)
    for pc in starts:
        n, m, o, t, k = code[pc]
        if k not in ('jmp', 'ret', 'ijmp'):
            continue
        g = pc + n
        if g in owner or g in code or not valid_target(g) or in_data(g):
            continue
        # don't eat strings: require first 4 bytes not all printable
        if all(0x20 <= c < 0x7F for c in ROM[g:g + 4]):
            continue
        if ROM[g] == 0xFF and ROM[g + 1] == 0xFF:
            continue
        # tentative decode until terminator; reject on bad/out-of-range
        pc2 = g
        ok = False
        for _ in range(200):
            if pc2 in owner:
                ok = pc2 != g
                break
            if not valid_target(pc2) or in_data(pc2):
                break
            n2, m2, o2, t2, k2 = decode(pc2)
            if k2 == 'bad' or any(not plausible_target(x) for x in t2):
                break
            if any((pc2 + i) in owner for i in range(1, n2)):
                break
            if k2 in ('jmp', 'ret', 'ijmp'):
                ok = True
                break
            pc2 += n2
        if ok:
            labels.setdefault(g, 'sub')
            trace(g, heuristic=True)
            added = True
    return added


PRIOR_DREFS = set()      # DPTR immediates seen in a previous pass
PRIOR_CODE = set()       # bytes covered by instructions in a previous pass


def analyse():
    for k in (code, owner, labels, xrefs, jt_tables):
        k.clear()
    heur.clear()
    for e in ENTRIES:
        labels[e] = 'sub'
        trace(e)
    # names assigned by analysis are evidence of code: trace them unless they fall
    # inside an already decoded instruction or a declared data area
    for e in sorted(FILE_NAMED):
        if e not in owner and valid_target(e) and not in_data(e):
            labels.setdefault(e, 'sub')
            trace(e)
    while True:
        a = resolve_tables()
        b_ = gap_heuristic()
        if not a and not b_:
            break


# pass 1 discovers data references / code; pass 2 uses them to bound tables
for _ in range(3):
    analyse()
    PRIOR_DREFS = dptr_refs()
    PRIOR_CODE = {p + i for p in code for i in range(code[p][0])}

# ---------------------------------------------------------------- output
def lname(a):
    if a in NAMES:
        return NAMES[a]
    k = labels.get(a, 'loc')
    return {'sub': 'SUB_%04X', 'loc': 'L_%04X', 'tbl': 'TBL_%04X', 'jt': 'JTBL_%04X'}[k] % a


def asmhex(s):
    """make hex literals assembler-safe: FFh -> 0FFh"""
    return re.sub(r'(?<![0-9A-Za-z_])([A-F][0-9A-F]*h)(?![0-9A-Za-z_])', r'0\1', s)


def fmt_ops(o):
    def rep(mm):
        a = int(mm.group(1), 16)
        return lname(a) if (a in labels or a in NAMES) else '%04Xh' % a
    return asmhex(re.sub(r'\{([0-9A-F]{4})\}', rep, o))


# ---------------------------------------------------------------- comments
# tools/comments/*.txt:
#   @ADDR            start of the explanation block of the function at ADDR
#   | text           explanation line (printed in the function header)
#   =ADDR text       inline comment appended to the instruction at ADDR
#   # ...            ignored
FUNC_TEXT = {}       # addr -> [lines]
LINE_TEXT = {}       # addr -> text


def load_comments(d=os.path.join(HERE, 'comments')):
    import glob
    for path in sorted(glob.glob(os.path.join(d, '*.txt'))):
        cur = None
        for raw in open(path):
            line = raw.rstrip('\n')
            st = line.strip()
            if not st or st.startswith('#'):
                continue
            if st.startswith('@'):
                cur = int(st[1:5], 16)
                FUNC_TEXT.setdefault(cur, [])
            elif st.startswith('|') and cur is not None:
                FUNC_TEXT[cur].append(st[1:].strip() if st[1:2] == ' ' else st[1:])
            elif st.startswith('=') and len(st) >= 5:
                a = int(st[1:5], 16)
                txt = st[5:].strip()
                LINE_TEXT[a] = (LINE_TEXT[a] + ' / ' + txt) if a in LINE_TEXT else txt


load_comments()


def function_entries():
    subs = {a for a, k in labels.items() if k == 'sub' and a in code}
    return sorted(subs | {a for a in NAMES if a in code})


FUNCS = function_entries()
FUNCSET = set(FUNCS)


def func_body(entry):
    seen, stack = set(), [entry]
    while stack:
        pc = stack.pop()
        while pc in code and pc not in seen:
            if pc != entry and pc in FUNCSET:
                break
            seen.add(pc)
            n, m, o, t, k = code[pc]
            if k in ('cond', 'jmp'):
                stack += [x for x in t if x not in FUNCSET]
            if k in ('jmp', 'ret', 'ijmp'):
                break
            pc += n
    return seen


BODY = {a: func_body(a) for a in FUNCS}
OWNER_FUNC = {}
for _a in FUNCS:
    for _p in BODY[_a]:
        OWNER_FUNC.setdefault(_p, _a)


def func_facts(a):
    """automatic facts for the header: callers, callees, hardware, pages"""
    callers, calls, io, pages = set(), set(), set(), set()
    for x in xrefs.get(a, ()):
        if x in jt_tables:
            callers.add('table ' + lname(x))
        else:
            callers.add(lname(OWNER_FUNC.get(x, x)))
    for pc in BODY[a]:
        n, m, o, t, k = code[pc]
        if k == 'call' or (k == 'jmp' and t and t[0] in FUNCSET and t[0] != a):
            calls.add(lname(t[0]))
        r = ROM[pc:pc + n]
        if r[0] == 0x90:
            v = r[1] << 8 | r[2]
            if v >= 0xF900:
                io.add({0xF900: 'LCD', 0xF901: 'LCD', 0xF902: 'LCD', 0xFA00: 'KBD',
                        0xFB00: 'LATCH', 0xFE03: 'SCC vector'}.get(v, 'SCC' if 0xFD00 <= v <= 0xFD1F else '%04X' % v))
        if r[0] == 0x75 and r[1] == 0x90:
            pages.add('%d' % (r[2] & 0x1F))
    return sorted(callers), sorted(calls), sorted(io), sorted(pages, key=int)


def wrap(prefix, items, width=95):
    lines, cur = [], prefix
    for it in items:
        add = (', ' if cur != prefix else '') + it
        if len(cur) + len(add) > width and cur != prefix:
            lines.append(cur + ',')
            cur = ';' + ' ' * (len(prefix) - 1) + it
        else:
            cur += add
    lines.append(cur)
    return lines


def function_header(a):
    out = [';' + '=' * 94, '; %s  (%04Xh)' % (lname(a), a)]
    if a in DESCR:
        out.append('; ' + DESCR[a])
    if FUNC_TEXT.get(a):
        out.append(';')
        out += ['; ' + l if l else ';' for l in FUNC_TEXT[a]]
    callers, calls, io, pages = func_facts(a)
    facts = []
    if len(callers) > 12:
        callers = callers[:12] + ['... (%d more)' % (len(callers) - 12)]
    if callers:
        facts += wrap('; Called by: ', callers)
    if calls:
        facts += wrap('; Calls:     ', calls)
    if io:
        facts.append('; Hardware:  ' + ', '.join(io))
    if pages:
        facts.append('; RAM pages: ' + ', '.join(pages))
    if facts:
        out.append(';')
        out += facts
    out.append(';' + '=' * 94)
    return out


RAM_IRAM, RAM_BITS, RAM_XRAM, XACC = {}, {}, {}, {}


def ram_annotations_init():
    """load RAM symbols (tools/ram/*.txt) and the per-instruction XRAM access map (ramxref)"""
    global RAM_IRAM, RAM_BITS, RAM_XRAM, XACC
    sys.path.insert(0, HERE)
    import ramsyms
    _, items = ramsyms.load()
    RAM_IRAM, RAM_BITS, RAM_XRAM = ramsyms.lookup_tables(items)
    import ramxref
    XACC = ramxref.XACC


def ram_comment(pc, m, o):
    c = []
    r = ROM[pc]
    if pc in XACC:
        pg, off = XACC[pc]
        nm = RAM_XRAM.get((pg, off)) if pg is not None else None
        if nm is None and pg is None:
            cands = {RAM_XRAM[(p, off)] for p in range(32) if (p, off) in RAM_XRAM}
            nm = ('?' + '/'.join(sorted(cands))) if 0 < len(cands) <= 2 else None
        c.append('[%s:%02X]%s' % ('%02X' % pg if pg is not None else '??', off, ' ' + nm if nm else ''))
    for mm in re.finditer(r'(?<![#\w.])([0-7][0-9A-F]h)(\.\d)?', o):
        a = int(mm.group(1)[:2], 16)
        if mm.group(2):
            if 0x20 <= a <= 0x2F:
                nm = RAM_BITS.get((a - 0x20) * 8 + int(mm.group(2)[1]))
                if nm:
                    c.append(nm)
        elif a >= 0x08 and a in RAM_IRAM and not (m == 'MOV' and o.startswith('P1')):
            c.append(RAM_IRAM[a])
    return c


def comment_for(pc, n, m, o):
    c = []
    if m == 'MOV' and o.startswith('DPTR,#'):
        a = int(o[6:10], 16)
        ic = io_comment(a)
        if ic:
            c.append(ic)
        elif a in NAMES:
            c.append('-> ' + NAMES[a])
        elif a in labels:
            c.append('-> ' + lname(a))
        else:
            s = ROM[a:a + 24]
            mm = re.match(rb'[\x20-\x7e]{4,}', s)
            if mm:
                c.append('"%s"' % mm.group().decode())
    c += ram_comment(pc, m, o)
    if m == 'MOV' and o.startswith('P1,#'):
        v = int(o[4:6], 16)
        c.append('select data-RAM page %02Xh' % (v & 0x1F))
    if m == 'LCALL' and o == '{FFFF}':
        c.append('erased EPROM: FFh=MOV R7,A then PC wraps to 0000h -> reset')
    if pc in LINE_TEXT:
        c.insert(0, LINE_TEXT[pc])
    if pc in heur:
        c.append('[heur]')
    return '; ' + '; '.join(c) if c else ''


def emit_data(out, a, e):
    while a < e:
        # FF fill
        if ROM[a] == 0xFF:
            j = a
            while j < e and ROM[j] == 0xFF:
                j += 1
            if j - a >= 16:
                out.append('%-24s DS    %-34s ; %04X-%04X unused (0xFF fill)'
                           % ('', asmhex('%04Xh' % (j - a)), a, j - 1))
                a = j
                continue
        mm = re.match(rb'[\x20-\x7e]{4,}', ROM[a:e])
        if mm and not any((a + i) in labels for i in range(1, len(mm.group()))):
            s = mm.group()
            # split long strings into 48-char chunks
            for i in range(0, len(s), 48):
                part = s[i:i + 48].decode().replace('"', '""')
                out.append('%-24s DB    %-40s ; %04X' % ('', '"%s"' % part, a + i))
            a += len(s)
            continue
        j = a + 1
        while j < e and j - a < 8 and j not in labels:
            if re.match(rb'[\x20-\x7e]{4,}', ROM[j:e]) or ROM[j:j + 16] == b'\xff' * 16:
                break
            j += 1
        bs = ROM[a:j]
        asc = ''.join(chr(c) if 0x20 <= c < 0x7F else '.' for c in bs)
        out.append('%-24s DB    %-40s ; %04X  %s' % ('', ', '.join(asmhex('%02Xh' % c) for c in bs), a, asc))
        a = j


def emit_msg16(out, a, e):
    for x in range(a, e, 16):
        # printable runs as strings, anything else (e.g. 1Fh = LCD cursor code) as a byte
        parts, run = [], ''
        for c in ROM[x:x + 16]:
            if 0x20 <= c < 0x7F and c != 0x22:
                run += chr(c)
            else:
                if run:
                    parts.append('"%s"' % run)
                    run = ''
                parts.append(asmhex('%02Xh' % c))
        if run:
            parts.append('"%s"' % run)
        out.append('%-24s DB    %-40s ; %04X  msg %02Xh' % ('', ', '.join(parts), x, (x - 0x8000) >> 4))


def emit_wordtable(out, a, ents):
    for i, w in enumerate(ents):
        out.append('%-24s DW    %-40s ; %04X  [%d]' % ('', lname(w), a + 2 * i, i))


HEADER = """;=============================================================================
; Datatest-II Plus firmware V18.e  -  MCS-51 (8031) disassembly
; %s
; Generated by tools/dis8031.py (recursive trace + jump-table resolution).
; Lines marked [heur] were decoded heuristically (not reached by the trace).
; See docs/ for the hardware map and the description of the firmware.
;=============================================================================
"""


def render(lo, hi, title):
    out = [HEADER % title]
    out.append('%-24s ORG   %04Xh\n' % ('', lo))
    a = lo
    while a < hi:
        if a in jt_tables:
            out.append('\n%s:' % lname(a))
            emit_wordtable(out, a, jt_tables[a])
            a += 2 * len(jt_tables[a])
            continue
        reg = next(((s, e, k) for s, e, k in DATA_REGIONS if s <= a < e), None)
        if reg:
            s, e, k = reg
            out.append('\n%s:' % lname(a) if (a in NAMES or a in labels) else '')
            if k == 'msg16':
                emit_msg16(out, a, e)
            else:
                emit_data(out, a, e)
            a = e
            continue
        if a in code:
            n, m, o, t, k = code[a]
            if a in labels or a in NAMES:
                if labels.get(a) in ('sub', 'jt') or a in NAMES:
                    out.append('')
                if a in FUNCSET:
                    out += function_header(a)
                elif a in DESCR:
                    out.append('; %s (%04Xh): %s' % (lname(a), a, DESCR[a]))
                xr = sorted(xrefs.get(a, ()))
                xs = (' ; xref ' + ' '.join('%04X' % x for x in xr[:8]) + (' ...' if len(xr) > 8 else '')) if xr else ''
                out.append('%s:%s' % (lname(a), xs))
            hx = ROM[a:a + n].hex().upper()
            line = '    %-6s %-30s' % (m, fmt_ops(o))
            out.append('%-55s ; %04X: %-6s %s' % (line, a, hx, comment_for(a, n, m, o)[2:] if comment_for(a, n, m, o) else ''))
            if k in ('jmp', 'ret', 'ijmp'):
                out.append('')
            a += n
            continue
        # data run up to the next code / table / region / label
        e = a + 1
        while e < hi and e not in code and e not in jt_tables and not in_data(e) and e not in labels:
            e += 1
        if a in labels or a in NAMES:
            out.append('')
            if a in FUNC_TEXT:          # e.g. SOFT_RESET at FFFFh: named, explained, but data
                out.append(';' + '=' * 94)
                out.append('; %s  (%04Xh)' % (lname(a), a))
                out += ['; ' + l if l else ';' for l in FUNC_TEXT[a]]
                out.append(';' + '=' * 94)
            out.append('%s:' % lname(a))
        emit_data(out, a, e)
        a = e
    return '\n'.join(l.rstrip() for l in out) + '\n'


if __name__ == '__main__':
    ram_annotations_init()
    outdir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'disassembly')
    os.makedirs(outdir, exist_ok=True)
    open(os.path.join(outdir, 'DTII+_V18_ei_0000-7FFF.asm'), 'w').write(
        render(0x0000, 0x8000, 'DTII+ V18.ei.bin  (low EPROM, 0000h-7FFFh)'))
    open(os.path.join(outdir, 'DTII+_V18_eE_8000-FFFF.asm'), 'w').write(
        render(0x8000, 0x10000, 'DTII+ V18.eE.bin  (high EPROM, 8000h-FFFFh)'))
    # symbol / statistics summary
    cb = lambda lo, hi: sum(code[p][0] for p in code if lo <= p < hi)
    hb = lambda lo, hi: sum(code[p][0] for p in heur if lo <= p < hi)
    with open(os.path.join(outdir, 'symbols.txt'), 'w') as f:
        f.write('; label table (address  name  kind  #xrefs)\n')
        for a in sorted(set(labels) | set(NAMES)):
            f.write('%04X  %-24s %-4s %d\n' % (a, lname(a), labels.get(a, 'name'), len(xrefs.get(a, ()))))
    stats = ('low  ROM: %d code bytes (%d heuristic) of %d used\n'
             'high ROM: %d code bytes (%d heuristic) of %d used\n'
             'instructions: %d, labels: %d, word jump tables: %d\n'
             % (cb(0, 0x8000), hb(0, 0x8000), USED_END[0], cb(0x8000, 0x10000), hb(0x8000, 0x10000),
                USED_END[1] - 0x8000, len(code), len(labels), len(jt_tables)))
    open(os.path.join(outdir, 'stats.txt'), 'w').write(stats)
    print(stats)
