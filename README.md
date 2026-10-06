# Navtel Datatest 2 Plus — firmware V18.e

This folder holds the firmware ROM images of the **Navtel Datatest 2 Plus** ("DATATEST-II
PLUS" on its display), a portable RS-232 / datacomm line tester. It also holds a
reverse-engineering write-up and a fully named and commented disassembly of that firmware.

![Navtel Datatest 2 Plus with the V.35 BERT adapter in the lid](device.jpg)

The photo shows the unit with the optional **V.35 BERT adapter** in the lid. The front
panel has:

- **Breakout box:**
  - DCE and DTE DB-25 connectors.
  - 24 patch jacks and DIP switches for pins 1–25.
  - Bicolour LEDs for the main leads: TD/RD, RTS/CTS, DSR/DTR, CD, TC/RC/XTC, SQ and RI.
- **Test jacks:** +V/−V and E1/E2.
- **Status LEDs:** SYNC, SYNC LOSS, TRAP, INSERT ERROR and MK/SP.
- **LCD:** 2×16 characters.
- **Keypad:** 31 keys.
  - Mode keys MON, BERT, ECHO, POLL and XMIT.
  - A hex pad whose keys double as setup keys: LINE, LEVEL, PROTO, CLOCK, SPEED, DTE/DCE,
    PARITY, SYN, CODE, RTS/CTS, TRAP, ALARM, TIMER, TEST, USER and HOLD.
  - CLEAR, INSERT ERROR, the four arrows, ENTER, HALT/RESULT and RUN.
  - ON/OFF.

The panel layout matches the firmware: [docs/hardware.md](docs/hardware.md) has the decoded
key map.

Inside, the instrument is built around an **8031 (MCS-51)** CPU and a **Zilog SCC** serial
controller. Setups and results are kept in **8 KB of battery-backed RAM**.

## Contents

| Path | What it is |
|---|---|
| `device.jpg` | Photo of the instrument (front panel and V.35 BERT adapter) |
| `DTII+ V18.ei.bin` | Low EPROM (27256, 32 KB), CPU code space 0000h–7FFFh |
| `DTII+ V18.eE.bin` | High EPROM (27256, 32 KB), CPU code space 8000h–FFFFh |
| `sab8031a-p.pdf` | Siemens SAB 8031A datasheet (the CPU) |
| `Z80_Family_Product_Specifications_Handbook_Feb84.pdf` | Zilog Z80 family handbook. The firmware actually drives a **Z8030/Z8530 SCC**, which this handbook does not document (see [docs/hardware.md](docs/hardware.md)). |
| [docs/hardware.md](docs/hardware.md) | Memory map, I/O devices, SCC register map, LCD, keyboard, data RAM, port pins, interrupts, timing |
| [docs/firmware.md](docs/firmware.md) | Boot and self-test, main init, interrupt handlers, dispatch mechanisms, data tables, feature set, service diagnostics |
| [docs/strings.md](docs/strings.md) | The 16-character LCD message table and every string in both ROMs, with addresses |
| [docs/ram.md](docs/ram.md) | Internal RAM map (register banks, every bit flag, variables, stack) and the XRAM page layout: per-menu setup records, system state, SCC shadow registers, counters, buffers — with the functions that use each location |
| [docs/functions.md](docs/functions.md) | Index of all 798 named routines and entry points, with one-line descriptions, grouped by area |
| [disassembly/](disassembly/) | Labelled, commented disassembly (`.asm`) of both ROMs: every function has a header explaining what it does, its inputs/outputs, callers, callees and hardware use, plus about 2,900 inline comments. Also a symbol table (`symbols.txt`), per-function digest (`function_digest.txt`) and statistics |
| [tools/dis8031.py](tools/dis8031.py) | The 8031 disassembler that generated `disassembly/` |
| [tools/names.txt](tools/names.txt) | **Function names and descriptions** (plus `DATA` ranges) used by the disassembler; the master list |
| [tools/names_parts/](tools/names_parts/) | Per-address-range naming work that `merge_names.py` folds into `names.txt` |
| [tools/comments/](tools/comments/) | Function explanations and inline comments, one file per address range (format in `tools/comments/BRIEF.md`) |
| [tools/ram/](tools/ram/) | RAM symbols and descriptions (`IRAM`/`BIT`/`XRAM`/`FIELD` lines, format in `tools/ram/BRIEF.md`) |
| [tools/ramxref.py](tools/ramxref.py) | RAM cross reference with XRAM page tracking → `disassembly/ram_xref.txt` |
| [tools/ram_doc.py](tools/ram_doc.py) | Generator for `docs/ram.md` |
| [tools/reassemble.py](tools/reassemble.py) | Round-trip check: reassembles `disassembly/*.asm` with SDCC's `sdas8051` and compares the result with both ROM images byte for byte |
| [tools/check_comments.py](tools/check_comments.py) | Checks that every function has an explanation and every inline comment sits on an instruction |
| [tools/strings.py](tools/strings.py) | Generator for `docs/strings.md` |
| [tools/function_index.py](tools/function_index.py) | Generator for `docs/functions.md` |
| [tools/digest.py](tools/digest.py) | Generator for `disassembly/function_digest.txt` (callers, callees, I/O, RAM, strings per function) |
| [tools/merge_names.py](tools/merge_names.py) | Validates `tools/names_parts/*.txt` and merges them into `names.txt` |
| [tools/view.py](tools/view.py) | Compact view of an address range of the disassembly: `python3 tools/view.py 4280 42A0` |

## ROM images

| File | Range | Size | SHA-256 | CRC-32 |
|---|---|---|---|---|
| `DTII+ V18.ei.bin` | 0000h–7FFFh | 32768 | `a6ca4980c8c73bf17ce59772c7b4918d69753590a81f7fa8b1a4ba9662d19c69` | `cf5b6d14` |
| `DTII+ V18.eE.bin` | 8000h–FFFFh | 32768 | `4a5d51f352036aa58782aeac80435915e272778c40724a8a80fe8986a2aee699` | `c31e2a54` |

- The `.ei` image holds the reset and interrupt vectors, so it is the **low** ROM.
- Low ROM usage: 0000h–7FA1h. Only 5Eh bytes of 0xFF fill remain at 7FA2h.
- High ROM usage: 8000h–C928h (about 18.3 KB). The rest, C929h–FFFFh, is 0xFF fill.
- The firmware never verifies a checksum.
- **The two ROMs must be a matching pair.** The self-test compares the version tag
  `"8e"` at 0010h (low ROM) with the same tag at 801Dh (inside `"OPTION:    V18.e"` in
  the high ROM). On a mismatch it shows **`VERSION UNMATCH`** and halts.

## Quick facts

- **CPU:** 8031, no internal ROM. The timer reload values give exactly 1 ms and
  50 ms ticks with a **14.31818 MHz** crystal; that clock is inferred, not confirmed.
- **Serial engine:** Zilog SCC (Z8030-style register access), two channels at
  FD00h–FD1Fh. The interrupt vector is read from FE03h. It provides async, sync,
  BOP/HDLC (X.25), CRC, a baud-rate generator and a DPLL.
- **Display:** HD44780-type 2×16 LCD at F900h–F902h, with 8 custom glyphs.
- **Keypad:** read at FA00h, raises INT1.
- **Data RAM:** 8 KB battery-backed, 32 pages of 256 bytes. It appears at
  F800h–F8FFh; P1.0–P1.4 select the page. Valid contents are marked by `AA 55`.
- **The 8031's own UART is not used.**

## Regenerating the outputs

To rename a routine, edit `tools/names.txt` (format `ADDR  NAME  ; description`), then
regenerate. Run the commands from this folder, in this order:

```bash
python3 tools/merge_names.py --write
```

```bash
python3 tools/dis8031.py
```

```bash
python3 tools/digest.py
```

```bash
python3 tools/function_index.py
```

```bash
python3 tools/strings.py
```

```bash
python3 tools/ramxref.py
```

```bash
python3 tools/ram_doc.py
```

```bash
python3 tools/check_comments.py -v
```

Then confirm that the listings still reproduce the ROMs exactly (needs SDCC, `brew install sdcc`):

```bash
python3 tools/reassemble.py
```

`reassemble.py` translates the Intel-style listings to `sdas8051` syntax, assembles both ROMs
as one 64 KB program, links them, and compares the result with `DTII+ V18.ei.bin` and
`DTII+ V18.eE.bin`. It currently reports **IDENTICAL** for both: all 65 536 bytes match, and
every jump, call and table entry is assembled from its label.

Comments live in `tools/comments/*.txt`. Each file uses three kinds of line:

| Line | Meaning |
|---|---|
| `@ADDR` | starts the explanation block of the function at ADDR |
| `\| text` | one line of that explanation |
| `=ADDR text` | inline comment on the instruction at ADDR |

The disassembler merges these comments into the listing whenever you regenerate it.

The tools need only Python 3. Do not edit `names.txt` below the first `# ====` line by
hand: `merge_names.py --write` rebuilds that part from `tools/names_parts/`, so make
changes there in the part files.

How the disassembler works:

- It traces the code from the vectors and from every address named in `names.txt`.
- It resolves the firmware's jump tables.
- It treats `DATA` ranges in `names.txt` as data.
- It decodes a few remaining gaps after unconditional jumps or returns heuristically; those
  lines are marked `[heur]`.
