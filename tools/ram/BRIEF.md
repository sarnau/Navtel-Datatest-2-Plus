# Brief: document the RAM variables and the XRAM page layout

Project: /Users/sarnau/Downloads/Instruments/RS232 Datatest II Plus  (8031 firmware, fully named and
commented). Memory model:
- Internal RAM 00h-7Fh: bank 0 (00-07), bank 2 used by the key task (10-17), bank 3 by the SCC ISR
  (18-1F), bit flags 20h-2Fh, variables 30h-63h, stack from 64h (SP=63h).
- XRAM: 8 KB battery-backed, 32 pages x 256 bytes, page = P1 & 1Fh (MOV P1,#0E0h+page), accessed
  as F8xxh via MOVX @DPTR or MOVX @R0/@R1 (P2 = F8h).

## Evidence available
- disassembly/ram_xref.txt: every internal RAM byte, bit flag and XRAM page:offset with the
  functions that read (r) / write (w) it. "??:xx" = page not resolved statically (mostly menu code
  entered via tables, which runs with page 2 selected by MENU_GOTO/KBD_KEY_TASK - verify).
- tools/names.txt (function names + descriptions; group comments in the merged sections),
  tools/comments/*.txt (detailed per-function explanations, often naming variables), docs/*.md.
- Code: `python3 tools/view.py START END` (hex), disassembly/*.asm.
- Known facts: page 2 00h.. holds the per-menu setup records (16 bytes per menu, index = 31h; copied
  from DEFAULT_SETUPS 8AF9h, 0A9h bytes); page 2 C2h/DBh = LCD line buffers; page 3 4Dh-59h / 5Ah-66h =
  SCC shadow registers (even / odd channel); page 1 54h = AA 55 signature; page 1 62h+2n task resume
  addresses, 81h+n / 91h+n task timers; page 1 A1h status-message queue; page 1 A6h beep queue;
  page 2 B0h edit mode, B7h key queue; page 8 poll station counters; pages 08h-1Fh capture ring
  buffer (3-byte records); user message buffer (page 1 00h-1Fh pointers, 20h/21h end, FFE7h full).

## Output: write ONLY tools/ram/<PART>.txt (do not edit other files, do not run dis8031.py)
Format (one item per line; '#' lines are comments):

    AREA  <id>  <title>                 starts a documentation section (id: e.g. IRAM, BITS, P02)
    | prose line(s) describing the section (layout overview, how it is used)
    IRAM  31  MENU_CUR  1  ; current menu = operating mode (0 MON,1 BERT,2 ECHO,3 POLL,6,8,9)
    BIT   20.0  F_POWERON  ; set at reset (COLD_START), cleared by MAIN_INIT
    XRAM  02:00  SETUP_MON  16  ; setup record of menu 0 (MON); see field list below
    FIELD 02:0C  MON_SHOW_SEL  1  ; bits0-1 BOTH/TD/RD, bit2 suppress char enable, ...

- IRAM addr = hex 00-7F; BIT = byte.bit with byte 20-2F; XRAM/FIELD = page:offset (2 hex digits each).
  Then NAME (UPPER_SNAKE, unique, <= 24 chars), SIZE in bytes (decimal; omit for BIT), "; description".
- For per-menu setup records use XRAM for the record and FIELD lines for each byte inside it.
  For ranges/arrays/buffers give the start and the size (e.g. XRAM 08:00 CAP_BUF 6144).
- Describe bit meanings inside bytes in the description (e.g. "bit7 TxEn ...").
- Mark unsure items with "(?)". Name every location that appears in ram_xref.txt for your part;
  skip nothing silently - if unknown, use a neutral name (e.g. P1_VAR_6C) with "(?)".
- Keep items in address order within each AREA.

Finish with a short summary (<= 10 lines): count of items, notable layout facts, open questions.
