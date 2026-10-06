# Brief: comment the Datatest-II Plus disassembly

Project: /Users/sarnau/Downloads/Instruments/RS232 Datatest II Plus
All functions are named (tools/names.txt, docs/functions.md). Now each function needs an
explanation in the disassembly. tools/dis8031.py already prints, above every function, a header
with name, address, the one-line description from names.txt, and automatic "Called by / Calls /
Hardware / RAM pages" lines. DO NOT repeat that information. You add:

1. A short prose explanation of the function (typically 2-8 lines, more for big/central routines):
   what it does and how (algorithm/flow), inputs (registers, flags, RAM/XRAM variables, page
   expected in P1), outputs/results (registers, carry flag, RAM written), side effects (SCC
   registers written, latch bits, tasks woken), and non-obvious tricks (continuations via
   YIELD_TO_KEY_LOOP / FIELD_EDIT_HANDLER, pushed return addresses, jumps into other routines,
   computed jumps). Mark uncertain statements with "(?)".
2. Inline comments on the instructions that matter (not every line): block starts, loop heads,
   meaning of constants/bit tests/flags, SCC register values (decode them: e.g. WR5 EAh = DTR,
   Tx 8 bits, TxEn, RTS), XRAM variable meanings, branch meaning ("no key pressed -> retry"),
   table indexes. Aim for roughly 1 comment per 3-6 instructions; trivial helpers need few.
   Keep each inline comment short (<= 60 chars) - it is appended to the existing comment column.

Use the variable meanings already established in tools/names.txt headers/descriptions, the
names_parts/*.txt group comments, docs/*.md, and your own reading of the code.
Viewer: `python3 tools/view.py START END` (hex). Full listing: disassembly/*.asm.

## Output format - write ONLY tools/comments/<RANGE>.txt (do not edit other files, do not run dis8031.py)

    # comment lines are ignored
    @4280
    | Computed jump: A is doubled (carry into DPH for indexes >= 128), the
    | big-endian word at DPTR+2A is pushed low byte first, high byte second,
    | and RET "returns" into the target. Never returns to the caller.
    | In:  A = index, DPTR = table.   Out: does not return (target inherits B, R regs).
    =4281 A = 2*index, C = overflow
    =4284 index >= 128: next table page
    =428F push high byte last -> RET pops target

Rules: "@ADDR" starts a function block (ADDR = the function's entry address, 4 hex digits, as in
names.txt); "| text" lines are the explanation (keep lines <= 95 chars; use "|" alone for an
empty line); "=ADDR text" is an inline comment for the instruction starting exactly at ADDR (must
be an instruction start inside that function). Cover EVERY function entry (named code address in
names.txt) whose address is inside your RANGE, in address order. Also comment the significant
L_xxxx targets inside functions via inline comments. For DATA ranges nothing is needed.

Finish with a short summary (<= 10 lines): number of functions covered, inline comment count,
any naming errors you noticed (give ADDR, current name, better name) - do not edit names.txt.
