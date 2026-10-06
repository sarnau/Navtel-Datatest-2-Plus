# Brief: name the functions of the Datatest-II Plus V18.e firmware (8031 / MCS-51)

Project folder: /Users/sarnau/Downloads/Instruments/RS232 Datatest II Plus

## Background (read first)
- README.md, docs/hardware.md, docs/firmware.md, docs/strings.md describe the instrument
  (RS-232/datacomm line tester: BERT, poll simulator, monitor/counters, printing, setups),
  the hardware map (Zilog SCC at FD00h-FD1Fh: reg n even channel = FD00+2n, odd = FD00+2n+1;
  LCD F900/F901/F902; keypad FA00; output latch FB00; paged XRAM F800-F8FF with page = P1&1Fh)
  and known routines.
- tools/names.txt: names already assigned (core library 4200h-45FFh, PRINT_CHAR 9737h, ...).
  Built-in names are in tools/dis8031.py (NAMES dict).
- disassembly/function_digest.txt: per function: callers, callees, I/O, XRAM offsets, RAM pages,
  strings, LCD messages (msg16), tables, bit flags. Function = entry with label SUB_xxxx or a name.
- Compact disassembly viewer: `python3 tools/view.py START END` (hex addresses).
  Full listings: disassembly/*.asm. Jump tables: TBL_xxxx (word tables dispatched through
  JUMP_TABLE_DISPATCH 4280h, index in A), JTBL_xxxx (LJMP tables via JMP @A+DPTR).
- Conventions found so far: internal RAM 31h = current menu/screen number; 32h = operating mode;
  page 2 C2h.. / DBh.. = LCD line-1 / line-2 text buffers; FIELD_EDIT_HANDLER 449Dh / MENU_GOTO
  4383h / YIELD_TO_KEY_LOOP 441Eh implement the menu system (code after an LCALL to them is a
  continuation resumed later). Lines marked [heur] were decoded heuristically - if a "function"
  is clearly data (tables, strings, address lists) say so with a DATA line.

## Your task
Name every function (SUB_xxxx, and also significant L_xxxx jump-table targets such as menu or
mode handlers) whose ENTRY address lies in your assigned range. Read the code; use strings,
LCD messages, I/O registers (SCC register semantics!), callers/callees and data flow as evidence.
Work bottom-up (leaf routines first) so names of callees inform callers. You may read code outside
your range for context, but only output names for entries inside your range.

## Output
Write ONLY the file tools/names_parts/<RANGE>.txt (RANGE given below). Do not modify any other
file and do not run tools/dis8031.py (other agents work in parallel). One line per entry:

    ADDR  NAME  ; one-line description of what it does (inputs/outputs if clear)

- ADDR: 4 hex digits, no 'h'.  NAME: UPPER_SNAKE_CASE, <= 32 chars, unique, descriptive
  (prefixes encouraged: LCD_, KBD_, SCC_, ISR_, MENU_, SETUP_, BERT_, POLL_, PRINT_, MON_,
  TX_, RX_, TIMER_, DIAG_, MSG_, CNT_, CRC_, CONV_ ...). Avoid names already in tools/names.txt.
- Append " (?)" at the end of the description when the name is a best guess.
  If you cannot tell anything useful, use a structural name (e.g. SETUP_FIELD_HELPER_1A2B) - but try.
- Data mis-decoded as code:  DATA  START  END  NAME  ; description   (END exclusive)
- Group lines by sub-area with '#' comment headers. Sort by address within groups.

Finish with a short summary (<= 15 lines) in your final message: how many named, notable findings
(e.g. what a mode/table/area does), anything that contradicts the docs.
