#!/usr/bin/env python3
"""Validate tools/comments/*.txt against the disassembly: every function entry covered,
@ADDR is a function entry, =ADDR is an instruction start. Usage: check_comments.py [-v]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dis8031 as D

verbose = '-v' in sys.argv
bad_func = [a for a in D.FUNC_TEXT if a not in D.FUNCSET and a not in D.NAMES]
bad_line = [a for a in D.LINE_TEXT if a not in D.code]
missing = [a for a in D.FUNCS if not D.FUNC_TEXT.get(a)]
long_lines = [(a, l) for a, ls in D.FUNC_TEXT.items() for l in ls if len(l) > 100]
print('functions: %d, with explanation: %d, missing: %d' % (len(D.FUNCS), len(D.FUNCS) - len(missing), len(missing)))
print('inline comments: %d (not on an instruction start: %d)' % (len(D.LINE_TEXT), len(bad_line)))
print('@ blocks not at a function entry: %d' % len(bad_func))
print('explanation lines > 100 chars: %d' % len(long_lines))
if verbose:
    for a in missing:
        print('  missing  %04X %s' % (a, D.lname(a)))
    for a in bad_line:
        print('  badline  %04X %s' % (a, D.LINE_TEXT[a]))
    for a in bad_func:
        print('  badfunc  %04X' % a)
