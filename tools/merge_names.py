#!/usr/bin/env python3
"""
Merge tools/names_parts/*.txt into tools/names.txt (validated), then the caller can
regenerate the disassembly. Checks: syntax, entry is a decoded instruction start,
no clash with built-in or already assigned names (duplicates get an _<addr> suffix).
Usage: merge_names.py            (dry run, prints problems)
       merge_names.py --write    (rewrite tools/names.txt)
"""
import glob, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dis8031 as D

NAME_RE = re.compile(r'^[A-Z][A-Z0-9_]{1,40}$')


def parse(path):
    """yield (kind, addr, end, name, desc, comment_line)"""
    for ln, line in enumerate(open(path), 1):
        raw = line.rstrip('\n')
        if not raw.strip():
            continue
        if raw.lstrip().startswith('#'):
            yield ('comment', None, None, None, raw.strip(), ln)
            continue
        body, _, desc = raw.partition(';')
        f = body.split()
        if f and f[0] == 'DATA' and len(f) >= 3:
            yield ('data', int(f[1], 16), int(f[2], 16), f[3] if len(f) > 3 else None, desc.strip(), ln)
        elif len(f) >= 2 and re.fullmatch(r'[0-9A-Fa-f]{4}', f[0]):
            yield ('name', int(f[0], 16), None, f[1], desc.strip(), ln)
        else:
            yield ('bad', None, None, None, raw, ln)


def main():
    write = '--write' in sys.argv
    head = open(os.path.join(HERE, 'names.txt')).read().split('\n# ' + '=' * 80)[0]
    tmp = os.path.join(HERE, '.names_head.tmp')
    open(tmp, 'w').write(head)
    base = list(parse(tmp))
    os.remove(tmp)
    taken = {}                                   # name -> addr
    for a, n in D.NAMES.items():
        taken.setdefault(n, a)
    assigned = {a for k, a, e, n, d, l in base if k == 'name'}
    problems, sections = [], []
    for path in sorted(glob.glob(os.path.join(HERE, 'names_parts', '*.txt'))):
        part = os.path.basename(path)
        out = ['', '# ' + '=' * 80, '# from names_parts/%s' % part, '# ' + '=' * 80]
        for k, a, e, n, d, ln in parse(path):
            if k == 'comment':
                out.append(d)
                continue
            if k == 'bad':
                problems.append('%s:%d unparsable: %s' % (part, ln, d))
                continue
            if k == 'data':
                out.append('DATA  %04X  %04X  %s ; %s' % (a, e, n or '', d) if n else 'DATA  %04X  %04X ; %s' % (a, e, d))
                continue
            if a in assigned:
                problems.append('%s:%d %04X already named in names.txt, skipped (%s)' % (part, ln, a, n))
                continue
            if a not in D.code:
                problems.append('%s:%d %04X is not a decoded instruction start (%s) - kept' % (part, ln, a, n))
            if not NAME_RE.match(n):
                n2 = re.sub(r'[^A-Z0-9_]', '_', n.upper())
                problems.append('%s:%d bad name %s -> %s' % (part, ln, n, n2))
                n = n2
            if n in taken and taken[n] != a:
                n2 = '%s_%04X' % (n, a)
                problems.append('%s:%d duplicate name %s (also %04X) -> %s' % (part, ln, n, taken[n], n2))
                n = n2
            taken[n] = a
            assigned.add(a)
            out.append('%04X  %-32s ; %s' % (a, n, d))
        sections += out
    for p in problems:
        print(p)
    print('%d problems' % len(problems))
    if write:
        txt = open(os.path.join(HERE, 'names.txt')).read().rstrip('\n')
        txt = txt.split('\n# ' + '=' * 80)[0]          # drop previously merged sections
        open(os.path.join(HERE, 'names.txt'), 'w').write(txt + '\n' + '\n'.join(sections) + '\n')
        print('names.txt written')


if __name__ == '__main__':
    main()
