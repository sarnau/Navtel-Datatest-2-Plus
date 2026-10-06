# Navtel Datatest 2 Plus — hardware as seen by firmware V18.e

Everything here is derived from the firmware alone; no schematic was available. Each item
is marked as **confirmed** (the code's use is unambiguous) or **inferred** (the most
plausible reading of the code).

## CPU

- **8031** (MCS-51 without internal ROM; see `sab8031a-p.pdf`). EA is tied low, so all
  code comes from the external EPROMs.
- Internal RAM in use: register banks 0 and 3 (`PSW=18h` in the INT0 handler), the
  bit-addressable area 20h–2Fh (many flags), and work variables up to 62h. The stack
  starts at **SP=63h**. *confirmed*
- **Clock (inferred).** Timer 0 is reloaded with FB57h (1193 cycles) and Timer 1 with
  16CDh (59699 cycles). Timer 1 counts 20 ticks per second. Both are exact with
  f<sub>osc</sub> = 14.31818 MHz (1.193 MHz machine cycle): 1.000 ms and 50.0 ms.

## Code memory map

| Range | Device | Contents |
|---|---|---|
| 0000h–7FFFh | `DTII+ V18.ei.bin` | Vectors, self-test, protocol and test engines, tables |
| 8000h–FFFFh | `DTII+ V18.eE.bin` | LCD message table, setup/menu code, ISRs, diagnostics |

`MOVC` reads cross freely between the two chips; for example, the self-test reads 801Dh.

## External data (MOVX) memory map

P2 is set to **F8h** at reset and never changed, so `MOVX @R0/@R1` also accesses F8xxh.

| Address | Dir | Device / function | Status |
|---|---|---|---|
| F800h–F8FFh | R/W | 8 KB battery-backed data RAM, 256-byte window, page from P1.0–P1.4 | confirmed |
| F900h | W | LCD instruction register (HD44780) | confirmed |
| F901h | W | LCD data register | confirmed |
| F902h | R | LCD busy flag (bit 7) / address counter | confirmed |
| FA00h | R | Keypad: bits 0–4 key code (10h = no key); bit 5 polled at reset (wait while 1) | confirmed |
| FB00h | W | Output latch, write-only (shadow copy in internal RAM 2Dh). Drives LEDs and line/control outputs. | inferred |
| FD00h–FD1Fh | R/W | Zilog SCC: register = A4..A1, channel = A0 | confirmed |
| FE03h | R | SCC interrupt-acknowledge / vector read (read first thing in the INT0 handler) | confirmed |

### Paged data RAM

```
  P1 = 111p pppp   (P1.0..P1.4 = page 0..31, P1.5..P1.7 kept at 1)
  MOVX @R0 / @DPTR with address F8xxh  ->  RAM[page*256 + xx]
```

- Each code path sets its own page with `MOV P1,#E0h..#FFh`. Page 1 (E1h) holds system
  state, page 2 (E2h) holds the editor/menu state, page 3 (E3h) holds the SCC channel
  shadow registers, and so on.
- **Validity marker.** Bytes `AA 55` at page 1, offset 54h. If they are missing,
  `COLD_INIT_DATA_RAM` (8544h) clears all 32 pages, copies 0A9h bytes of factory
  defaults from 8AF9h into page 2, and initialises page 1. The defaults contain several setup records with speeds of 1200,
  2400 and 300 bit/s (stored as 04B0h, 0960h and 012Ch).
- **Power-on test.** The self-test is non-destructive. It complements, reads back and
  restores every byte of the 8 KB. Separately, it checks that page 0 and page 8 are
  distinct, which proves address line A11 works (this would catch a 2 KB part fitted in
  place of an 8 KB one).
- **Write protection.** The diagnostics mention a *"WRITE PROTECTED STRAP E1 TO +V"*,
  so a hardware strap/jumper can apparently write-protect the setups.

## Zilog SCC (Z8030 / Z8530 class) at FD00h–FD1Fh

The firmware addresses every SCC register directly: register *n* of the even channel is at
**FD00h + 2n**, and of the odd channel at **FD00h + 2n + 1**. This is the Z8030 (Z-Bus,
multiplexed address/data) "shift-left" addressing, which fits the 8031's multiplexed
AD0–AD7 bus. A Z80 SIO, by contrast, has only 4 port addresses and indirect register
pointers. That rules out a SIO, so the Z80-family handbook in this folder does not cover
the part.

**Channel mapping (probable).** The two channels monitor or drive the two data leads of the
line under test. The evidence points to: **odd registers = channel A = TD (pin 2)** and
**even registers = channel B = RD (pin 3)**.
- In MON mode the odd-channel handlers increment the TD counters and the even-channel
  handlers the RD counters.
- The order of the `SCC_VECTOR_TABLE` blocks matches status-high vectors (WR9 = 19h) with
  this mapping.

One hint points the other way: `SCC_STOP_AND_RESET` resets the even channel with WR9 = 80h,
which is the "channel A reset" command. The disassembly names therefore say EVEN/ODD.

**Baud-rate generator.** `SCC_CALC_TC_X1` (60F4h) computes the time constant as
1 843 200 / speed − 2; variants use 115 200 and 57 600 for the other clock modes. That
implies a 3.6864 MHz SCC PCLK with the BRG in ×1 mode (inferred).

| Even | Odd | Register | Typical writes seen in the code |
|---|---|---|---|
| FD00 | FD01 | WR0 / RR0 | `38h` reset highest IUS (end of every ISR), `80h` reset Tx CRC, `40h` reset Rx CRC checker, `03h`; RR0 read for DCD/CTS/SYNC/break |
| FD02 | FD03 | WR1 | interrupt / transfer mode, loaded from the setup (3 bytes from RAM page 3) |
| FD06 | FD07 | WR3 / RR3 | Rx parameters, `C0h`/`C1h` = 8 bits, Rx disabled/enabled; hunt-mode bits |
| FD08 | FD09 | WR4 | clock mode, sync/async, stop bits, parity |
| FD0A | FD0B | WR5 | Tx parameters: `EAh` = DTR + 8 bits + TxEn + RTS, `60h` = all off; toggling DTR/RTS |
| FD0C | FD0D | WR6 | sync character / SDLC address (`FFh` seen) |
| FD10 | FD11 | WR8 / RR8 | transmit/receive data |
| FD12 | — | WR9 | master interrupt control, `C0h` = force hardware reset |
| FD14 | FD15 | WR10 | NRZ/NRZI/FM coding, CRC preset, idle/abort |
| FD16 | — | WR11 | clock source selection |
| FD18–FD1B | | WR12/WR13 | baud-rate-generator time constant (both channels) |
| FD1C | FD1D | WR14 | BRG/DPLL control, `20h` = DPLL "enter search mode" |
| FD1E | FD1F | WR15 | external/status interrupt enables (bit 7 break/abort IE) |

SCC interrupts arrive on **INT0**. The handler reads the vector at FE03h, rotates it left,
ORs in the current operating-mode offset (internal RAM 32h = 3 × mode) and jumps through
`SCC_VECTOR_TABLE` (8240h).
- The table has 8 blocks of 32 bytes, one per interrupt source: even Tx, odd Tx, even Rx,
  odd Rx, even Ext/Status, odd Ext/Status, even Special Rx, odd Special Rx.
- Each block holds 10 `LJMP`s, one per mode.
- The firmware keeps shadow copies of the SCC registers in RAM page 3 (even channel
  4Dh–59h, odd channel 5Ah–66h).

## LCD — 2 × 16 characters, HD44780 compatible

| Address | Function |
|---|---|
| F900h | instruction write |
| F901h | data write |
| F902h | status read (bit 7 = busy) |

- **Startup commands** (table 0185h, sent in reverse order): `38h, 38h, 01h, 06h, 0Ch`.
  That is 8-bit interface, 2 lines; clear; entry mode increment; display on with
  cursor off.
- **Messages.** `LCD_SHOW_MSG16` (018Bh) writes a 16-byte entry of the message table at
  8000h to line 1 (80h) or line 2 (C0h). See [strings.md](strings.md).
- **Custom glyphs.** `MAIN_INIT` loads 8 user glyphs (CGRAM 40h–7Fh) from 8AB9h:

```
 char 0   char 1   char 2   char 3   char 4   char 5   char 6   char 7
 .#...    .....    ..#..    .###.    #####    .###.    .###.    #####
 ..#..    .....    ..#..    .#.#.    #...#    #.#.#    #...#    #...#
 ...#.    ..#..    ..#..    .#.#.    #...#    #.#.#    #...#    ##.##
 #####    .#.#.    ..#..    .#.#.    #####    #.###    ###.#    #.#.#
 .#...    ..#..    ..#..    .#.#.    #...#    #...#    #.#.#    ##.##
 ..#..    .....    ..#..    .#.#.    #...#    #...#    #.#.#    #...#
 ...#.    .....    #####    ##.##    #####    .###.    .###.    #####
 .....    .....    .....    .....    .....    .....    .....    .....
```

What each glyph is used for is not established. Plausible readings are a waveform/arrow
mark, a small "o" (idle), a mark-to-space edge, a space pulse, a frame/box, clocks and a
pattern box.

## Keypad

- The key code is read from **FA00h bits 0–4**. **10h means no key is pressed.**
- A key press raises **INT1** (falling-edge triggered, `IT1=1`). The handler is
  `ISR_INT1_KEYBOARD` (8873h). It queues the code (page 2 B7h, up to 4 entries) for the key
  task.
- At reset the CPU waits while FA00h bit 5 = 1 before starting.
- **Self-test:** if INT1 is high (no key pressed) and the code is not 10h, it reports
  `Keyboard Fault`.

### Key map

The key map is decoded from two tables and checked against the front panel in
[`device.jpg`](../device.jpg):
- `KEY_XLAT_TBL` (8ED0h) translates each raw scan code into the key code the firmware uses.
- The diagnostic key-test table (C703h/C72Ah) gives each scan code its printed name.

The keypad has 30 scanned keys; ON/OFF is not scanned. Scan codes 10h ("no key") and 13h
are unused.

| Scan | Key (panel label) | Key code | Use in the firmware |
|---|---|---|---|
| 17h | **MON M1** | C0h | menu/mode 0 |
| 14h | **BERT M2** | C1h | menu/mode 1 |
| 16h | **ECHO M3** | C2h | menu/mode 2 |
| 15h | **POLL M4** | C3h | menu/mode 3 |
| 11h | **XMIT M5** | C9h | menu/mode 9 |
| 1Bh | 0 / LINE | `'0'` | in menu mode: duplex setup screen |
| 0Ch | 1 / LEVEL | `'1'` | character length |
| 0Dh | 2 / PROTO | `'2'` | ASYN/SYNC/BOP |
| 0Eh | 3 / CLOCK | `'3'` | INT/EXT clock |
| 0Fh | 4 / SPEED | `'4'` | TX/RX speed |
| 18h | 5 / DTE/DCE | `'5'` | DTE/DCE emulation |
| 08h | 6 / PARITY | `'6'` | parity |
| 09h | 7 / SYN | `'7'` | sync characters |
| 0Ah | 8 / CODE | `'8'` | ASCII/EBCDIC/EBCD/Baudot |
| 0Bh | 9 / RTS/CTS | `'9'` | RTS/CTS delay |
| 1Ah | A / TRAP | `'A'` | TRAP- screen |
| 04h | B / ALARM | `'B'` | ALARM- screen |
| 19h | C / TIMER | `'C'` | TIMER- screen |
| 00h | D / TEST | `'D'` | TEST (KEY CLICK screen, entry to the service diagnostics) (?) |
| 12h | E / USER | `'E'` | user messages |
| 1Dh | F / HOLD | `'F'` | hold |
| 05h | CLEAR | 83h | clear / delete (auto-repeats); menu key + ENTER + CLEAR loads the factory setup |
| 07h | INSERT ERROR | 81h | insert an error into the BERT stream |
| 06h | ▲ (up) | 86h | previous / last field |
| 1Ch | ▼ (down) | 87h | next / first field |
| 01h | ◀ (left) | 89h | cursor left (auto-repeats) |
| 03h | ▶ (right) | 88h | cursor right (auto-repeats) |
| 02h | ENTER | 85h | accept; menu key + ENTER + another menu key copies a setup; ENTER as "previous key" makes page keys jump to the start/end |
| 1Eh | HALT / RESULT | 82h | stop a run / results (the "STOP key" tested by `PRINT_CHAR` etc.) |
| 1Fh | RUN | 8Ah | start a run |

The digit and letter keys double as setup selectors: the bracket diagram under the LCD
on the panel links keys 0–4 (LINE, LEVEL, PROTO, CLOCK, SPEED) to the five fields of the
line-2 setup summary built by `SETUP_SUMMARY_TO_LINE2`, e.g. `FT-8N-A1-I-09600`.

## 8031 port pins

| Pin | Use | Status |
|---|---|---|
| P0 | multiplexed address/data bus | confirmed |
| P2 | address high byte; fixed at F8h for `MOVX @Ri` | confirmed |
| P1.0–P1.4 | data-RAM page select | confirmed |
| P1.5 | cleared at reset, set after about 2 delays; display/peripheral enable or reset release | inferred |
| P1.6 | tested and set in the service diagnostics | inferred |
| P1.7 | **battery low** input (0 = low → `Battery Low`) | confirmed |
| P3.0 RXD | general-purpose input (the on-chip UART is **not** used: SCON/SBUF are never touched) | confirmed |
| P3.1 TXD | general-purpose output: pulled low by `TRAP_TRIGGER` (trap output to the line/scope) | inferred |
| P3.4 T0, P3.5 T1 | interface lead inputs, edge-timed by the 1 ms ISR. P3.5 is the E1 lead (ALARM/TIMER conditions E1M/E1S); the write-protect strap "E1 TO +V" is also sensed via T1 | inferred |
| P3.2 INT0 | SCC interrupt | confirmed |
| P3.3 INT1 | keypad interrupt | confirmed |
| P3.6/P3.7 | WR/RD strobes | confirmed |

## Interrupts and timers

| Vector | Target | Function |
|---|---|---|
| 0000h | 001Eh `COLD_START` | reset → self-test → `MAIN_INIT` (84C4h) |
| 0003h | 5121h `ISR_INT0_SCC` | SCC interrupt, dispatched by vector and mode |
| 0006h | 863Eh `TASK_EXIT` | Not a hardware vector: a soft entry placed in the spare bytes of the INT0 slot. `LCALL/LJMP 0006h` ends the current cooperative task (see firmware.md) |
| 000Bh | 875Eh `ISR_TIMER0_1MS` | 1 ms tick: reloads T0 (+FB57h), wakes the timer task, edge/pulse timing on P3.4/P3.5 via table 8797h |
| 0013h | 8873h `ISR_INT1_KEYBOARD` | key press |
| 001Bh | B2BAh `ISR_TIMER1_50MS` | 50 ms tick: reloads T1 (+16CDh); 20 ticks = 1 s for elapsed time and error-second counters |
| 0023h | — | serial interrupt unused; the reset code continues over this vector |

- TMOD = 11h: both timers in 16-bit mode 1, reloaded by software.
- INT0 and INT1 are edge-triggered.
- **Priorities:** PX0 = 1 (SCC high), PT0 = 0, PX1 = 0.

## Output latch FB00h

The latch is write-only; the firmware keeps a copy in RAM 2Dh.

| Value | When written |
|---|---|
| `7Bh` | at reset |
| `FBh` | after the self-test |
| `83h` | before the main program and in the diagnostics |
| `83h \| 08h/10h/20h/40h` | stepped one bit at a time by the "LED TURN RED? / LED TURN GREEN?" diagnostic, so bits 3–6 at least drive the bicolour LED(s) / lead indicators |

Bits identified from the code:

| Bit | Use | Status |
|---|---|---|
| 7 | beeper (toggled by `TASK_BEEPER`) | confirmed |
| 5 (2Dh.5) | trap output, set by `TRAP_TRIGGER` | confirmed |
| 4 (2Dh.4) | set when sync is lost | inferred |
| 3 (2Dh.3) | sync/data LED | inferred |
| 0–4 | DTE/DCE selection and lead drivers, set by `LEADS_INIT_AND_START` | inferred |
| 3–6 | LED(s), stepped one bit at a time by the INTERFACE diagnostic | confirmed |
