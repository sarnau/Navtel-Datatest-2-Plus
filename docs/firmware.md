# Navtel Datatest 2 Plus — firmware V18.e description

Addresses are CPU code addresses. Names in `CAPS` are the labels used in
[../disassembly/](../disassembly/); every routine is listed with a one-line description in
[functions.md](functions.md). Hardware details are in [hardware.md](hardware.md) and
all texts are in [strings.md](strings.md).

## 1. Layout of the 64 KB code space

| Range | ROM | Contents |
|---|---|---|
| 0000h–001Dh | ei | Reset/interrupt vectors; version tag `"8e"` at 0010h |
| 001Eh–0184h | ei | `COLD_START`: power-on self-test |
| 0185h–01DEh | ei | LCD init table, `LCD_SHOW_MSG16`, `DELAY` |
| 01DFh–0E03h | ei | POLL menu (mode 3): setup fields, validation, results, printing |
| 0E04h–15FFh | ei | `SETUP_APPLY_LINE_CONFIG`: setup record → protocol flags and SCC shadow registers; `SCC_LOAD_FROM_SHADOWS`, lead/latch start-up |
| 1600h–1FFFh | ei | User messages (definition, storage, `USER_MSG_GET_DESC`/`USER_MSG_NEXT_BYTE`), code-to-display conversion, BERT Tx ISR |
| 2000h–39B6h | ei | BERT menu (mode 1), XMIT menu (mode 9), results/printing, code mnemonic tables (33DDh…) |
| 39B7h–41FFh | ei | Per-channel SCC character I/O (Tx with LRC/BCC/CRC, Rx with parity/BCC check), number formatting (BCD, BER `0.0000e-00`) |
| 4200h–45FFh | ei | Common library: string copy, decimal parsing, `JUMP_TABLE_DISPATCH`, field editor |
| 45D4h–4FC4h | ei | POLL master/slave engine, XMIT engine and character sets |
| 513Bh–60F3h | ei | `ISR_INT0_SCC` and the per-mode SCC handlers (Ext/Status, Special Rx, BERT Rx) |
| 60F4h–6616h | ei | SCC helpers: BRG time constant, shadow register writers, Rx/Tx start/stop, MIE |
| 6617h–6A80h | ei | ECHO mode (mode 2) engine and handlers |
| 6A81h–7B9Fh | ei | MON mode (mode 0): setup, run screens, counters; SCC handlers; TIMER- and ALARM- |
| 7BA0h–7DDFh | ei | Code tables: ASCII→LCD (7BA0h), EBCDIC (7C20h), EBCD (7D20h), Baudot letters/figures (7DA0h) |
| 7DE0h–7FA1h | ei | 3-byte decimal table 9…999999; ECHO menu (IMMED/BUF'D, MESSAGE END) |
| 7FA2h–7FFFh | ei | unused (FFh) |
| 8000h–823Fh | eE | `MSG16_TABLE`: 36 fixed 16-character LCD messages |
| 8240h–84C3h | eE | `SCC_VECTOR_TABLE`, per-mode `LJMP` tables, per-menu word tables, `TASK_ENTRY_TBL` |
| 84C4h–8AB8h | eE | `MAIN_INIT`, RAM init, cooperative task scheduler, timer-0 and keypad ISRs, beeper |
| 8AB9h–8BA1h | eE | LCD glyphs, factory default setups |
| 8BA2h–9FFFh | eE | Key task and edit modes, line setup screens, INPUT (6) / OUTPUT (8) menus and data-RAM transfer, printing |
| A000h–BFFFh | eE | Setup summary/print, TRAP-, monitor capture buffer, status-message queue, LCD refresh task, MON-mode SCC handlers, INPUT/OUTPUT records, timer-1 ISR, BERT start/compare, QUICK BROWN FOX texts |
| C000h–C928h | eE | Service diagnostics (key click, interface loop-back tests, LED, RAM, ROM, master reset) |
| C929h–FFFFh | eE | unused (FFh) |

## 2. Power-on: `COLD_START` (001Eh)

1. Set PSW=0, SP=63h, flag 20h.0, enable INT1; latch FB00h ← 7Bh; P2 ← F8h; P1 ← C0h.
2. Wait until FA00h bit 5 = 0, then wait 2×`DELAY`, set P1.5, and wait 2×`DELAY` more (about 1 ms each).
3. Initialise the LCD from table 0185h. Show message 0 (`DATATEST-II PLUS`, line 1) and
   message 1 (`OPTION:    V18.e`, line 2).
4. Run the self-test **4 times**, collecting error bits in register B:

| Bit | Test | Message | Result |
|---|---|---|---|
| 0 | Version tag 0010h/0011h (low ROM) = 801Dh/801Fh (high ROM) | `VERSION UNMATCH` | halt |
| 1 | Internal RAM 08h–7Fh (skipping 20h), patterns 55h/AAh | `CPU RAM Fault` | halt |
| 2 | 8 KB data RAM, non-destructive 00/FF/55/AA per byte with interrupts off; page 0 ≠ page 8 alias test | `Data RAM Fault` | halt |
| 3 | Keypad idle: INT1 high and FA00h & 1Fh = 10h | `Keyboard Fault` | halt |
| 4 | P1.7 = 0 | `Battery Low` | warning only |

5. On a fatal error it shows the message and loops at 016Ah forever. Otherwise it shows
   `Selftest Passed` (or `Battery Low`), waits about 0.7 s (about 1.5 s when the battery is low), writes 83h to the latch, and
   jumps to `MAIN_INIT`.

There is **no ROM checksum**. The only check between the two chips is the version tag.

## 3. `MAIN_INIT` (84C4h)

1. Interrupts off. Select RAM page 1 and reset SP.
2. If `AA 55` is absent at page 1:54h, call `COLD_INIT_DATA_RAM` (8544h). This clears
   8 KB, copies the defaults from 8AF9h to page 2, and initialises page 1.
3. Clear the internal work area (8578h).
4. Load the 8 CGRAM glyphs from `LCD_CGRAM_GLYPHS` (8AB9h).
5. TMOD = 11h. Start Timer 0 with FB56h. Set the interrupt priorities, enable T0, INT0
   and INT1, then EA.
6. Initialise the state flags and enter the `SCHEDULER` (8671h).

## 4. Run-time structure

### Cooperative task scheduler

The firmware runs **16 cooperative tasks**. Interrupt handlers only set flags and move data.

- **Entry addresses** are in `TASK_ENTRY_TBL` (84A4h). The current task number is in 30h.
- **Ready flags** are 2Eh.0–7 (tasks 0–7) and 2Fh.0–7 (tasks 8–15).
- **Resume addresses** are in page 1 at 62h+2n.
- **Timers.** Each task has a 1 ms timer (page 1 81h+n) and a 128 ms timer (page 1 91h+n).
  `TASK_TICK` (task 0) counts them down and sets the ready flag of each task whose timer
  expires.
- **`SCHEDULER`** (8671h) is a chain of `JBC` instructions over the ready flags. It resumes
  each ready task at its saved address, round-robin.

| Routine | Function |
|---|---|
| `TASK_SLEEP_MS` 870Bh / `TASK_SLEEP_128MS` 8725h | Save the caller as the resume address, start the timer, return to the scheduler |
| `TASK_SUSPEND` 8715h, `TASK_YIELD` 872Dh | Suspend; `TASK_YIELD` also sets its own ready flag |
| `TASK_RESTART` 8737h, `TASK_EXIT` 863Eh (also `LCALL 0006h`) | End the task: its resume address is reset to its entry, then the scheduler continues after it |
| `TASK_SET_READY` 873Fh | Wake task A |

| Task | Entry | Function |
|---|---|---|
| 0 | 88E0h `TASK_TICK` | 1 ms tick (from timer 0): decrements the task timers |
| 1 | B8D7h `TASK_BERT_RX_COMPARE` | Compares received characters with the expected pattern and counts bit errors |
| 2 | 8A75h `TASK_DTR_DELAY` | Delayed DTR assertion (?) |
| 3 | 6617h | ECHO task loop |
| 7 | 89B2h `TASK_BEEPER` | Plays queued beeps (`BEEP_REQUEST` 8993h) on latch bit 7 |
| 8 | 8BA2h `KBD_KEY_TASK` | Key loop: dispatches on the edit mode in page 2 B0h (0 menu, 1 choice, 2 decimal, 3 hex, 4 running, 5 raw) |
| 9 | AA40h | Releases the trap output |
| 10 | 9124h `TASK_RUN_UPDATE` | Ends timed runs and updates the run display |
| 12 | 8A1Ah `TASK_KEY_REPEAT` | Auto-repeat of cursor keys |
| 13 | AA54h `TASK_LCD_REFRESH` | Copies the LCD line buffers to the display, shows queued status messages, checks the battery, auto power-off |
| 15 | 6EC7h `BERT_HDX_TASK` | Half-duplex/simplex block cycle (?) |

### Operating modes and per-menu tables

The menu number (internal RAM 31h) is also the operating mode; 32h holds 3 × mode, used as
the index into `LJMP` tables.

| Mode | Menu | Entry (843Fh) |
|---|---|---|
| 0 | MON (line monitor, counters, capture/trap) | `MON_MENU` 6A81h |
| 1 | BERT | `BERT_SETUP_MENU` 25FCh |
| 2 | ECHO | `ECHO_MENU` 7DF5h |
| 3 | POLL (poll simulator) | `POLL_MENU_ENTER` 01E8h |
| 6 | INPUT (receive a data-RAM image) | `MENU_INPUT` 92B6h |
| 8 | OUTPUT (SEND/PROG/PRINT setups and results) | `MENU_OUTPUT` 9177h |
| 9 | XMIT (characters, keyboard, user messages) | `XMIT_SETUP_MENU` 2CF7h |
| 4, 5, 7 | unused (null handlers B31Ah/B31Bh) | |

Word tables indexed by menu (dispatched through `JUMP_TABLE_DISPATCH`):

| Table | Per-menu function |
|---|---|
| 843Fh | menu entry (key handler) |
| 8467h | screen init / header line |
| 8417h | pre-run setup check |
| 83EFh | run/results screen loop |
| 842Bh | periodic run-display update (task 10) |
| 8453h | clear results |
| 847Bh | print setup |
| 848Fh | print results |

`LJMP` tables indexed by 32h:

| Table | Function |
|---|---|
| 833Eh | Tx "next character" hook |
| 835Dh | run start before the SCC is programmed |
| 837Eh | run start after SCC init |

### Interrupt handlers

- **`ISR_INT0_SCC` (5121h).** Saves the context and switches to register bank 3. Reads
  the SCC vector at FE03h, computes `RL A | (32h)` and jumps through `SCC_VECTOR_TABLE`
  (8240h).
  - The table has **8 blocks of 32 bytes, one per interrupt source**, in this order: even Tx,
    odd Tx, even Rx, odd Rx, even Ext/Status, odd Ext/Status, even Special Rx, odd Special
    Rx. WR9 = 19h selects status-high vectors.
  - Inside a block, 32h (= 3 × mode) selects one of 10 `LJMP`s, one per mode.
  - Handlers end with `WR0 ← 38h` (reset IUS) and `RETI`, usually through
    `SCC_ISR_EXIT_EVEN`/`ODD` (566Ch/567Fh).
- **`ISR_TIMER0_1MS` (875Eh).** Reloads T0 and wakes task 0. Through table 8797h it runs
  an edge/pulse-width state machine on P3.4 (T0) and P3.5 (T1), counting in 34h–36h. It
  serves the TIMER- start/stop conditions (E1/E2 marks and spaces); it may also be used for
  distortion measurement.
- **`ISR_INT1_KEYBOARD` (8873h).** Reads FA00h. Code 10h ("no key", i.e. key released)
  gets special handling with a debounce delay. Any other code goes into the key queue (page 2
  B7h, up to 4 entries; `KBD_PUSH_CODE` 88C7h), which wakes the key task. `KBD_GET_KEY`
  (8CA9h) pops keys, produces the key click and keeps a short key history.
- **`ISR_TIMER1_50MS` (B2BAh).** Reloads T1. Every 20 ticks it advances the seconds
  counters (page 3, 81h/82h…) used for elapsed time, error-free/errored seconds and
  time-outs.

### Dispatch mechanisms

| Routine | Mechanism |
|---|---|
| `JUMP_TABLE_DISPATCH` (4280h) | A = index; DPTR = table of **big-endian** 16-bit addresses. It pushes the target and executes `RET`. Used about 100 times by menus and key handling. Tables are labelled `TBL_xxxx` or by name. |
| `MOV DPTR,#tbl / JMP @A+DPTR` | Tables of `LJMP`s, e.g. the mode tables 833Eh/835Dh/837Eh and `SCC_VECTOR_TABLE`. |
| `MENU_GOTO` (4383h) / `YIELD_TO_KEY_LOOP` (441Eh) | Menu switching. The caller's return address is saved in page 2 B2h/B3h and resumed by the key task when the user acts. |
| `FIELD_EDIT_HANDLER` (449Dh) | The setup-screen field editor. DPTR points to a field descriptor (text pointer, length, …). It saves A, DPTR and the **caller's return address** in page 2 (FAh–FFh), shows the field, and dispatches keys through table 4536h. The caller's continuation is resumed later, so the code after each `LCALL 449Dh` is the "field accepted" handler. |
| `LCALL FFFFh` (9762h) | Deliberate **software reset**. FFFFh is erased (FFh = `MOV R7,A`), so the PC wraps to 0000h. |

### Library routines

| Address | Name | Function |
|---|---|---|
| 018Bh | `LCD_SHOW_MSG16` | Shows message `A>>4` from 8000h on line 1, or line 2 if A bit 1 is set |
| 01CAh | `DELAY` | 512 `DJNZ` iterations, about 0.86 ms at 14.318 MHz |
| 4262h | `COPY_CODE_TO_XRAM_N` | Copies R2 bytes from code @DPTR to XRAM @R0 |
| 426Ah | `COPY_STR0_TO_XRAM` | Copies a 00h-terminated code string to XRAM @R0 |
| 4275h | `COPY_STRFF_TO_XRAM` | Copies an FFh-terminated code string to XRAM @R0 |
| 42D8h | `PARSE_DECIMAL` | Parses ASCII digits at XRAM @R0 into R2:R3 (binary) |
| 983Ah / 984Dh | `SAVE_REGS` / `RESTORE_REGS` | Saves/restores R2, R0, P1, B, DPTR and R1 in 39h–3Eh and 48h |
| 4219h… | `BYTE_TO_HEX_XRAM`, `WORD_TO_DEC5`, `BYTE_TO_DEC3`, … | Number ↔ ASCII conversion |
| 4022h… | `CONV_BIN24_TO_BCD`, `BCD_DIVIDE`, … | BCD arithmetic for counters and the BER ratio |
| 4309h–43BBh | `DISPBUF1_CLEAR`, `DISPBUF_LOAD_2LINES`, … | LCD line buffers (page 2 C2h/DBh) |
| 455Fh–45ACh, 9737h | `PRINT_*`, `PRINT_CHAR` | Printer output (via the line interface) |
| ABEFh / AC1Ch | `MSG_QUEUE_PUSH` / `MSG_QUEUE_REMOVE` | Queue of status messages (`XMIT HOLD CTS MK`…) shown by the LCD task |
| 8993h | `BEEP_REQUEST` | Queue a beep pattern |
| 60F4h | `SCC_CALC_TC_X1` | BRG time constant = 1 843 200 / speed − 2 (variants use 115 200 and 57 600) |
| 0E04h / 145Dh | `SETUP_APPLY_LINE_CONFIG` / `SCC_LOAD_FROM_SHADOWS` | Setup record → SCC register shadows (page 3: even channel 4Dh–59h, odd 5Ah–66h) → SCC |

### Further details found while commenting the code

- **Scheduler priority.** Tasks 0–7 have fixed priority; tasks 8–15 are served round-robin.
  `TASK_EXIT` also re-enables interrupts.
- **Register bank 2.** The key task runs in register bank 2. Some setup routines read or
  write its R0–R7 by direct address (10h–17h).
- **Error codes.** `ERROR_BEEP_AND_RETURN` / `MSG_QUEUE_PUSH` codes are message-table
  indexes minus 8: code n shows MSG16 entry 8+n. For example, 0Ah = `SYN/BOP NOT FDX` and
  13h = `NO 5 LEVEL SYNC`.
- **Transmit channel.** Flag 24h.6 selects which SCC channel transmits (set = odd channel)
  and, with it, the DTE/DCE role.
- **Beep requests.** Bits 0–5 are the duration in 128 ms units, bit 6 means continuous, and
  bit 7 repeats on/off until replaced (alarm). Key auto-repeat speeds up from 248 ms to 64 ms.
- **Auto power-off.** It triggers only after a long idle period: 20 × 256 LCD refresh passes
  with no test running (22h.4 clear). The LCD task then writes FCFFh and halts.
- **Diagnostics.** An aborted diagnostic test returns through `DIAG_MENU_NEXT`, so the menu
  advances to the next item.
- **Dead code:** the TIMER flag stubs 7926h–7931h, and a block in `WARM_INIT_RAM` that would
  reset the unused menus 4, 5 and 7.
- **Probable firmware bugs.**
  - `TASK_BERT_RX_COMPARE` at B930h uses `ANL A,0Fh`, which is `ANL A,R7` in bank 1,
    where `ANL A,#0Fh` was clearly intended.
  - `TASK_LCD_REFRESH` at AB77h writes 03h to page 1 BEh with `MOVX @DPTR` where `@R0`
    was intended.
  - `TRAP_SCREEN_ACCEPT` copies page 1 5Fh into 60h.
- **RAM.** Every RAM location is documented in [ram.md](ram.md), including the per-menu
  setup records in page 2 and the SCC shadow registers in page 3. The disassembly annotates
  each XRAM access as `[page:offset] NAME`.
- **Possible hang (?).** The keypad ISR waits on flag 20h.0 when it reads code 10h, and
  `MAIN_INIT` clears that flag, so this loop may never exit.

## 5. Features (from menus, messages and code)

### Line setup

`LINE = PROTO = CLOCK = CODE = PARITY =` at A304h.

- **Duplex:** FULL, HALF or MULTI (multipoint).
- **Speeds:** separate `TX SPEED` and `RX SPEED`, entered as decimal numbers.
  - Speed 0 means external clock: `SPEED=0: INT CLK` / `SPEED=0: DCE` errors.
  - The range check at 998Ch accepts values up to 6xxxx, and rejects 1–29. *inferred*
- **Protocols:**
  - Async, with 1, 1.5 or 2 stop bits. 1.5 is not allowed with external clock (`ASYN 1.5 EXT CLK`).
  - Character sync, with sync characters, `# OF OUTSYNC`, and an option to suppress sync characters.
  - **BOP** (SDLC/HDLC), NRZ coding.
  - X.25 (`X25 NO ASYNC`).
- **Codes:** ASCII, EBCDIC, EBCD and Baudot (5-level). Tables are at 7BC0h–7DDFh; control
  mnemonics (NU SH SX EX … DL D1–D4 NK SY …) are at 33DDh.
- **Parity and block checks:**
  - Parity: ODD, EVEN, MARK, SPACE or NONE.
  - Block checks: CRC, LRC and BCC.
  - Invalid combinations are rejected with the `CRC ON …`, `LRC: ASCII ONLY`,
    `8LEVEL MK/SP PARITY` and `DISTORTN: NO BCC` messages.
- **Flow control:** RTS/CTS, X-ON/X-OFF. `XMIT HOLD CTS/DTR/CD/RTS`,
  `RECV HOLD CD/RTS` messages report a held line.

### Tests and modes

- **BERT.** Patterns 63, 511, 511T, 2047, 4095, ALT, FOX and FOXT, plus user patterns.
  Results: BITS RECD, BIT ERRS, BLKS RECD, BLK ERRS, ERFREE SEC, ERR'D SEC, SYNC LOST,
  TIME OUTS, BERT and BLERT in `0.0000e-00` notation, PAR/BCC ERRORS, FRAME ERRS and
  NO SYNC. Runs can be timed or CONTINUOUS, with optional SIMPLEX operation.
- **Transmit/print** (`XMIT-`, `USER:`).
  - Output formatting: LINE LENGTH, NEWLINE, PAGE LENGTH, FORM-FEED, # OF PADS, PAD
    CHARC and # OF PAGES.
  - Text: the "THE QUICK BROWN FOX…" message (B3EBh) or user messages (`USER-`,
    `MESSAGE NUMBER=`, `REPEAT: … TIMES`, `BUF REMAINS=`).
- **Monitor/counters.** TD/RD BYTES, FRAMES, PAR ERR, BCC ERR and FRA ERR; `TRAP-`
  conditions (ERROR, E1M/E1S, SYLOS, user); `TIMER-` and `ALARM-`; echo (`ECHO-`,
  `MESSAGE END =`); IMMED or BUF'D modes.
- **Poll simulator** (`POLL-`). MASTER or SLAVE; POLL MSG and ACK MSG; NUMBER OF STN and
  station IDs; T.O. in 100 ms units; SLAVE ID; conditional actions `IF T.O. TX usr`,
  `IF ComEr Tx usr`; `#OF CONDITIONS`; RxTxDELAY.
- **Setups and results storage** (`SETUPS-`, `RESULTS`), `SEND`, `PROG` and `PRINT`, and
  `INPUT-` / `OUTPUT-` (`INPUT FATAL ERR`, `INPUT DATA ERR`).
  - The data-RAM image is transferred as Intel-HEX-like records (`:10` + address + type +
    16 data bytes + checksum). The checksum is the two's complement of the sum of the
    bytes' **1-bit counts**, not of the byte values.
  - PROG sends the image, reads it back and compares. INPUT receives an image and reboots
    through `MAIN_INIT`.
  - Writing can be blocked by the write-protect strap (`WRITE PROTECTED STRAP E1 TO +V`,
    sensed on the T1 pin).
- **Setup copy / factory reset from the keypad:** menu key + 85h + 83h loads the defaults;
  menu key + 85h + another menu key copies a setup.
- **Monitor capture buffer:** a ring buffer of 3-byte records (status, TD char, RD char) in
  XRAM pages 08h–1Fh, with trap trigger positions (OFF/POS/CTR/PRE) and conditions.
- **Auto power-off:** the LCD task writes FCFFh and halts.
- **Key click** (`KEY CLICK:`).

## 6. Service diagnostics (C000h–C928h)

A menu-driven factory/service test, entered from the KEY CLICK screen (`DIAG_MENU_ENTER` C052h). Seven items are dispatched through table C0BCh. The strings are at C70Bh–C928h.

| Area | What it does |
|---|---|
| **INTERFACE** | Loop-back tests that need a patch plug. Prompts: `RD/RC`, `TD/TC`, `DTR TO ±V`, `DSR TO ±V`, `SQ TO ±V`, `RI TO ±V`, `E1/E2 TO ±V`, `Pn11 TO E1`, `Pn25 TO ±V`, `MK TO ±V`, `REMOVE ALL PATCH`. It drives the SCC (WR9 hardware reset, WR3/WR5 toggling of DTR/RTS) and checks RR0 and the latch. |
| **SPECIAL** | Patch-plug lead tests, including the `LED TURN RED?` / `LED TURN GREEN?` prompts |
| **DISPLAY** | LCD test |
| **KEYBOARD** | `HIT A KEY`; shows the key codes |
| **RAM** | `CPU RAM failed`, `EXT RAM failed`; a pass ends in a master reset |
| **ROM** | Shows RUNNING, then PASSED; nothing is actually tested |
| **MASTER RESET** | `ARE YOU SURE?`, then re-initialises the battery-backed RAM |
| Prompts | `READY? HIT RUN`, `COMPLETED`, `ENTER`/`CLEAR`, `INSERT ERROR`, `UNUSED` |

## 7. Disassembly coverage and open points

All 798 code entry points are named; see [functions.md](functions.md) and
`tools/names.txt`.

| ROM | Code bytes | Bytes used |
|---|---|---|
| low (ei) | 28 860 | 32 674 |
| high (eE) | 15 327 | 18 729 |

- The undecoded bytes left in the used areas are all text, field descriptors or small
  tables: field option lists such as `FF "HEX " FF "ASCII " … 0F 00`, and descriptors in
  the form (text pointer, length, …).
- The data areas identified while naming are declared as `DATA` lines in
  `tools/names.txt`.
- Only 64 bytes are still decoded heuristically (`[heur]`).

Open points:

- **Uncertain names.** Names marked "(?)" in `tools/names.txt` / `functions.md` are best
  guesses.
- **SCC channel mapping.** The counters (odd handlers update the TD counters, even ones the
  RD counters) and the status-high vector order point to: even registers = channel B = RD
  line, odd registers = channel A = TD line. But `SCC_STOP_AND_RESET` resets the even
  channel with WR9 = 80h, which is "reset channel A". The names therefore use EVEN/ODD.
- **FB00h latch.** Bit assignment is partly known: bit 7 beeper, 2Dh.5 trap output,
  2Dh.3 sync LED (?), 2Dh.4 sync lost, bits 0–4 DTE/DCE and lead drivers.
