# The network without a supervisor mode: concept and hardware verdict

State 2026-12-29.  Concept only; nothing of it is implemented in the kernel.
Hardware examined: **mutos8k `main`, commit c45dfb2e (2026-12-29)**, `em1024mmu/` (called `em/` below).  The netlist model in a5120emu is generated from
exactly these files (*measured*: the SHA-256 over netlist and `.pld` files in `core/cards/em_netz/em1024_netz.gen.h` equals the one computed from the commit, `9a67c78d...`).

Marks: *measured* (command or file), *doc* (from the documents or source text), *assumed*.  Cycles are those of the Z8000 core of a5120emu; 4,000 cycles = 1 ms at 4 MHz.

## Result

* **Software:** the network becomes a second program, linked like `netnix`, that runs in **system mode in its own segment number (2)**, with its own 64 KB text and 64 KB data.
  The CPU itself goes to segment 0 on an interrupt and returns to segment 2 with `iret`, as the PDP-11 does with its supervisor mode.
* **Hardware: no change.**  No GAL, no circuit, no Gerber data.  The mapper already has 16 segments x 16 contexts for system mode; the plan uses one context and about five segments.
* **Urgency:** the network gives no reason to hold back the order.
* A small program with both call directions, interrupts and segment traps runs on the netlist model of the board without a deviation, with worst-case delays at 4, 7.37 and 8 MHz (section 7, E1, E2).

## 1. What the supervisor mode gives 2.11BSD

*doc*: PL500 sources, `usr/src/sys`.

| Item | On the PDP-11 | Needed, or a consequence of the PDP-11 |
|---|---|---|
| Address space | `/netnix`, linked separately with I/D, loaded by `netinit()` (`sys/init_main.c:323-429`), own SISA/SDSA registers.  Symbols of the two programs are matched by `netbind` | **needed**: the kernel has no room for it (section 2) |
| Kernel data seen by the net | only through `mfkd`, `mtkd`, `cpfromkern` (`pdp/net_copy.s`) | the few accesses are needed, the form is not |
| Net data seen by the kernel | not directly; `KScall` of a net function | same |
| u area | segment 6 of both modes maps the **same** memory; the kernel passes pointers into its stack (`sabuf`, `uio`, `iovec`) and to `u` | **needed**: same address in both spaces |
| Stack | own, `NET_SSIZE` 1,024 bytes, inside the u area beside `KERN_SSIZE` 2,048 (`pdp/machparam.h:70-76`) | consequence: each mode has its own stack pointer.  The depth is needed |
| Kernel to net | `KScall(func, nbytes, args)`, `pdp/mch_KScall.s`: copies the arguments, `rtt` into supervisor mode, back by `iot` | call needed, trap not |
| Net to kernel | `SKcall`, `pdp/net_SKcall.s`, the reverse | same |
| Functions | `pdp/net_mac.h`: about 27 socket and mbuf functions downwards; `sleep`, `wakeup`, `selwakeup`, `timeout`, `malloc`, `gsignal`, `iput`, tty output, file table access upwards; at most 6 argument words | **needed** |
| Interrupts | device interrupts of net boards through `net_trap.s`; `knetisr` makes the kernel call `netintr` at `splnet` on the way out of a trap (`pdp/mch_trap.s:74-97`) | soft interrupt needed; no net boards here.  SLIP comes in through the tty driver |
| User data | `copyin`, `copyout`, `uiomove` of the net's own, previous mode user | needed |
| UNIBUS window (`mbcopyin`, `miobase`, 16 KB) | for Ethernet DMA | not needed |
| Protection | the net cannot address kernel data by accident and cannot execute privileged instructions; any trap in it is a panic "net crashed" (`pdp/trap.c:237-280`) | **not needed**: a crash of the net ends the system on the PDP-11 too.  Separate addressing is useful for finding errors, and design S keeps it |

`SUPERADD(x)` marks wait channels and callout functions of the net by an odd address; function addresses are even on the Z8001 too, so it works unchanged.

## 2. Size

*Measured* with `doc/experiments/net_gate/netprobe.py [-O]` (functions of `tools/kprobe.py`; `INET`, `SUPERVISOR`, `NLOOP` 1, `NSL` 1); compiled, not linked.

| Bytes | text | text with `-O` | data + BSS |
|---|---|---|---|
| sockets, mbufs, `sys_net.c` | 17,966 | 14,710 | 330 |
| AF_UNIX | 4,196 | 3,406 | 250 |
| `net/` with loopback, routes, raw | 6,274 | 5,036 | 138 |
| SLIP | 3,012 | 2,556 | 68 |
| `netinet/` (IP, ICMP, TCP, UDP) | 33,974 | 28,696 | 1,062 |
| checksum in C | 248 | 178 | 20 |
| **network** | **65,670** | **54,582** | **1,868** |
| kernel side (`uipc_syscalls.c`, `tty_conf.c`) | 4,658 | 4,028 | 110 |

Common variables: 36,632 bytes, of these mbufs 21,888 (170 x 128 and a spare) and clusters 13,184 (12 x 1,024 and 7 mbufs).  Network data together: **38,500 bytes**.

* **Without `-O` the text exceeds 64 KB before any assembler part.**  With `-O` about 9 KB are left after some 1.5 KB of assembler parts (*assumed*).  The network must be built with `-O`.
* With the unchanged headers `tcp_input.c`, `tcp_subr.c` and `udp_usrreq.c` do not compile (`ih_pad undefined`): the 16-bit variants stand under `#ifdef pdp11`.
  The probe switches them on in a copy: `netinet/ip_var.h`, `netinet/in_systm.h`, `net/if.h`, `h/mbuf.h`, `h/socketvar.h`, `sys/uipc_mbuf.c`.
  The byte order must **not** follow `pdp11`: `ip.h` and `tcp.h` give the correct big endian by default.  `net/netisr.h` (`setsoftnet`) needs the same treatment in the port.
* The kernel has 27,830 / 25,538 / 23,262 bytes to spare for 2 / 4 / 6 users (*doc*, `kernel_sizes.md`).  The network data does not fit.

## 3. What the board offers

*doc*, commit c45dfb2e: `em/gal/*.pld`, `em/doc/em1024_schaltung.md`, `segsel_systemdaten.md`, `takt8.md`; pins from `em/schaltung/em1024mmu.net`.

* **Mapper index:** context (4 bits), I/D, segment `SG0..3`, A15..A12: 8,192 entries of 4 KB pages.  Entry: page number, V (valid), W (writable), X (warning), 2 bits for 4 MB, 3 bits unused.
* **With MAPEN every memory cycle is mapped, in system mode too and in any segment 0 to 15**; only segments 64 and up are the table window (GAL SEGSEL, `MAPACT`; `segsel_systemdaten.md` section 3).
* Separation of code and data by CPU status (`INSTR`).  Data and stack are not separated.  System and normal mode are **not** part of the index; they differ by segment number.
* Context, MAPEN and PROTEN stand in register U503, written with `sout`, not readable.
* **Non-segmented code uses the segment of the PC for all its accesses** (*doc*, U8001 handbook 4.3; *measured* in E1).  Interrupts and traps load a segmented PC from the PSA and push the old one with its segment.

| Duration | Cycles |
|---|---|
| Change of segment with `ldctl`, `jp @rr`, `ldctl` | about 30 (*doc*, instruction table of a5120emu: 7 + 15 + 7) |
| Change of context with `sout` | 12 (*doc*, instruction table) |
| Rewrite 2 entries / 30 entries | 88 / 1,193 (*measured*, E1) |
| Overlay switch in MUTOS-plus, 6 pages, by `sc` | 630 (*doc*, `mutos-plus/doc/em1024.md` 17) |
| Process switch in MUTOS-plus, 32 entries | 1,296 (*doc*, same, 12) |

Used by the plan or by MUTOS-plus: context 0; segment 0 kernel, 1 user, 3 and 4 copy windows; pages for windows and the u page in (D,0).
**Free: contexts 1 to 15 and segments 2 and 5 to 15.**

Spare parts of the circuit: U503 has 2 unused flip-flops (outputs pins 16, 19 open, inputs 17, 18 on ground); U505/U506 have 2 unused address lines (pin 1 on ground, 26 on +5 V);
STATUS (U409) has 3 free inputs (7, 8, 11), RAMCTL (U301) one (10), all on ground.  SEGSEL and MAPCTL have no free pin; MAPCTL pin 21 is open but serves as feedback.
The board is full; "no further IC" is the owner's rule (`offen.md`).

## 4. Software designs on the unchanged board

### S (b1): own segment number in system mode -- recommended

`(I,2)` maps the net text, `(D,2)` the net data, page F of `(D,2)` the **same physical u page** as `(D,0,F)`.

* **Call:** `kscall` copies the arguments, pushes the return address, sets the segmented bit, jumps to a landing pad at a fixed address in segment 2, clears the bit there, jumps to the function.
  Return and `SKcall` are the mirror image.  No mapper write, no trap.
* **Cost** (*measured*, E1, straightforward code): `KScall` with 2 arguments 402 cycles, plain call of the same function 89, so **the gate costs 313 cycles for the round trip: 78 us at 4 MHz, 42 at 7.37, 39 at 8**.
  With an `SKcall` inside: 700 cycles in all.
* **Interrupts:** need nothing.  The PSA is in segment 0; the frame goes to `<<0>>R15`, which is the same physical page; `iret` returns to segment 2.  *Measured* at 18 consecutive points, the gate included.
  `splnet` stays a mask in the FCW, valid in both segments.
* **Stack:** one stack instead of two; R15 is valid in both segments.  Pointers into stack and `u` pass unchanged.
* **Copying:** `copyin`/`copyout`, `mfkd`/`mtkd` become segmented `ldir`/`ld` between segments 0, 1, 2.  1,024 bytes in 4,684 cycles (*measured*).  `nofault` moves into the u page, so that both programs see the same one.
* **Reentrancy:** as on the PDP-11.  `sleep` called from the net runs in the kernel on the shared stack; a `longjmp` out of it (`connect`) simply drops the net frames.
* **Sources:** C files unchanged except the `#ifdef pdp11` places of section 2.  New: gate, copy routines, `net_csv` and the loader in `netinit`.  `netbind`, `net_mac.h` and the interface stay.
* **Process switch:** the u page must be entered twice, one more table word (about 20 cycles, *assumed*).
* **Memory:** text 14 pages, data 10 pages = 24 pages: 10.5 % of the 228 free pages with 1 MB, 2.4 % of 996 with 4 MB.  Loaded only if the network is switched on.
* **Risks:** stack depth (below); text close to 64 KB; no protection against privileged instructions in the net.

**Stack depth.**  The PDP-11 has 3,072 bytes for both stacks, the u page here 4,096 - 874 = 3,222.  Frames of the Z8001 are larger (more saved registers), so the margin may be negative.
Not measured.  Remedy without hardware: a second page below (page E), aliased in the same way.

### Other designs

| | a: overlays, mbufs in the kernel | b2: own context (`sout`) | c: own process, messages | d: net code in the kernel, data by segmented access |
|---|---|---|---|---|
| Call and return | overlay switch twice: about 290 cycles for 16 KB overlays (*assumed*, from E1), more for calls between overlays | 2 x `sout`, shadow word, common gate page: about 300 (*assumed*) | 2 process switches, at least 2,600, plus messages | plain call, but every mbuf access is long |
| Interrupt in net code | interrupt code must be resident | entry must save the context and set 0, exit restore it: about 50 cycles on **every** interrupt (*assumed*); the register is not readable | none special | none special |
| Copying user data | as in the kernel | through windows: user and net are in different contexts | twice | segmented, once |
| Reentrancy | overlay number in every frame | a window between `sout` and shadow word | simple | simple |
| PL500 sources | mbuf code changed or table cut to about 64 mbufs and 4 clusters | unchanged | new interface, `sleep`/`wakeup` replaced | every mbuf and socket access; `ccom` has no segmented pointers |
| Memory | same text, 12 KB data | 24 pages and a gate page | 24 pages, u page, buffers | 24 pages |
| Main risk | **35 KB of mbufs do not fit** into 23 to 28 KB | errors at interrupt entry | speed, new design | compiler and source changes |

Rewriting the 30 entries of segment 0 at each call instead (b3) costs 2 x 1,193 cycles and is excluded by that.

**SLIP:** `slinput` is one `KScall` per received character.  At 9,600 baud: 960 x 402 = 386,000 cycles/s, 9.6 % of the CPU at 4 MHz, 4.8 % at 8 MHz, for the call alone.
Collecting characters in the kernel and passing a block removes most of it (small change in `tty_conf.c` and `if_sl.c`).  A hardware change would not: `ldir` and `csv` dominate, not the change of segment.

**Compared with the PDP-11:** same two address spaces, same interface, same automatic behaviour at interrupts.  Different: one stack; no privilege barrier; no trap needed for the return.  The time of the PDP-11 gate was not determined.

## 5. Hardware changes examined

Known reserves at 4 / 7.37 / 8 MHz in ns (*doc*, `takt8.md`): segment number to latch (Z-SN-SU) 17.1 / 9.9 / 4.6; its hold time (Z-SN-HOLD) 33 / 7.6 / 2.3; write clock (Z-CLK-W) 12.2 / 1.3 / 1.3; segment trap (Z-SEGT) 36 / 8.5 / 3.2.

| | Change | Logic and parts | Needs | Timing | Benefit | Verdict |
|---|---|---|---|---|---|---|
| H1 | More contexts: U503 outputs 16, 19 to U505/U506 A13, A14 | register bits 5 and 7; no GAL | **new PCB and Gerber data** | static lines, none | 64 instead of 16 contexts; 15 of 16 are unused | no |
| H2 | "Third mode": status line NS into the index (A13) | the table window works in system mode only, so the normal half could not be written: a multiplexer or register bit is needed too | **new PCB**, extra logic, no space | in the index path; one 5 to 7 ns gate exceeds the 4.6 ns at 8 MHz | none for S | no |
| H3 | Force context 0 in system mode | 4 AND gates in CTX0..3; SEGSEL has no free pin | **new PCB**, extra IC | as H2 | the user gets own contexts: process switch without reloading.  Possible in software (below) | no |
| H4 | Readable mapper register | buffer on the data bus | **new PCB**, extra IC | none | saves a shadow word in b2; nothing in S | no |
| H5 | "System only" bit per page (PD5..7 are free in U506) | MAPCTL needs PD5 and NS: no free input | **new PCB** and GAL | in the violation path | protects system pages in user segments; not needed, since a non-segmented user program cannot leave its segment | no |
| H6 | Rule by segment number in SEGSEL (for example segment 2 = segment 0 with other pages) | product terms are available (SG0 8 of 14, SG2 6 of 16, MAPACT 4 of 12), pins are not | **GAL only** | same delay | one table word per process switch | no; possible later |

All changes would leave MUTOS 8000 and MUTOS-plus unaffected only if the new bits are neutral after reset; H2 and H3 also change the table layout that MUTOS-plus writes.

**The wider benefits need no hardware either:**

* *Kernel overlays:* give each overlay a segment number, `(I,k)` = base and overlay k, `(D,k)` = the kernel's data pages.  The switch becomes a jump between segments (about 30 cycles instead of 88 to 630), and interrupts return to the right overlay by themselves.
  Price: entries that change (u page, windows) must be written in every copy.  To be decided in M2.2.
* *More kernel data, `copyin`/`copyout`:* own segment number, segmented `ldir`; no window.
* *Process switch:* several processes keep their entries in different segment numbers; only the u page changes.
* *Program overlays:* as in MUTOS-plus.

**Cheap provisions before ordering:** none needed.  The spare pins of U503, U409 and U301 can be reached with a wire later, as these parts are in DIP sockets (*doc*, `bom.md` lists sockets for DIP-20, -24 and -28; not checked part by part); inputs tied to ground need their pin lifted or a trace cut.
In software, register bits 5 and 7 are always written as 0, so that H1 stays possible.

## 6. Recommendation

**Design S, and no change to the hardware.**

* *No GAL change:* the only useful candidate (H6) saves one table word per process switch.  GALs are socketed and can be reprogrammed at any time, so nothing is lost by waiting.
* *No circuit change:* H1 to H5 give the network nothing it lacks.  H2 and H3 cost more than the reserve at 8 MHz.  Each requires a new layout, new Gerber data and a repeat of the 66 timing checks.

**Before ordering:** nothing is mandatory for the network; the extra check E3 (section 7) is done.  The open points of `offen.md` are independent of this.
**Decided by the owner (2026-12-30):** no GAL change; H6 stays on record as an option.  It saves one table word per process switch and does not
make the calls into the network faster.  Take it up again only if a measurement on the real board shows that the process switch needs it; then
the SEGSEL equations have to be changed, simulated on the netlist model again (section 7) and the GAL reprogrammed.  The board stays as it is.

**Can wait:** all software questions, overlay segments.

Arguments against this recommendation:

1. The board has never been built.  The proof is a model; model and board come from the same netlist and data sheets.
2. The experiment is a small program, not a kernel.  Mapped instruction fetches from a system segment other than 0 have never been used by a running system.
3. If a need for a privilege barrier in system mode appears later, it needs a new board.  The network is not such a need: the PDP-11 also stops when it crashes.
4. Text at 54.6 KB with `-O` leaves little room for growth.  Then AF_UNIX (3.4 KB) or raw sockets go, or the net gets a second text segment.
5. Two copies of the u page entry are a source of errors if one place forgets the second.  One routine must do both.

## 7. Simulation plan

| | Experiment | Expected | Counter-check | Measured | State |
|---|---|---|---|---|---|
| E1 | `doc/experiments/net_gate/gate.cpp`: both call directions, shared stack, interrupts, copy, on the model `EM` with the netlist model alongside | right results, no deviation | stack page of segment 2 mapped to another page: program must fail | cycles, timing | **done** |
| E2 | In the same program: write to a read-only and read of an invalid page from segment 2 | fault word names segment 2, handler in segment 0, return works | PROTEN off: no trap, the write goes through | fault word | **done** |
| E3 | The same for all 15 other segments (2 stands for the network elsewhere in this text), random delays, 1 and 4 MB | no deviation | as E1 | reserves | **done** 2026-12-29; as a permanent test in a5120emu open |
| E4 | Link the network with `-O` and assembler parts | text below 64 KB | build without `-O` must be refused | text, data | after M1 |
| E5 | Stack depth: fill the stack, run socket calls over loopback in the emulator | at least 256 bytes untouched | stack reduced by 512 bytes: check must report | deepest use | M7, first estimate in M2.3 |
| E6 | SLIP at 9,600 baud, per character and in blocks | no lost characters | twice the rate | CPU share | M7 |

Results (*measured*, `sh doc/experiments/net_gate/build.sh`, then `NETZ=1 EM_NETZ_ZEIT=lang,mhz=8 ./gate`; counter-checks `./gate bad`, `NOPROT=1`):

* E1: all results right; 18 of 18 interrupts taken in segment 2 and returned.  Counter-check: wrong results and a wrong stack pointer.
* E2: one trap each, fault words 0923H and 0325H (segment 2, pages 3 and 5), saved PC in segment 2, protected word unchanged, program continues.  Counter-check: no trap, word overwritten.
* Netlist model: 5,429 cycles, 0 deviations, 0 conflicts; 0 timing violations with worst-case delays (`lang`) at 4, 7.37 and 8 MHz and best-case (`kurz`) at 8 MHz.
  It notes 18 undefined reads, the identifier words of the 18 interrupts, which nobody drives in this set-up.
* E3 (`gate_all.cpp`, made by `mkall.py`; repeated and extended by a second reader): segments 1 to 15 as the network segment, each with worst-case and best-case delays at 8 MHz
  and random delays at 8 and 7.37 MHz, 60 runs; three runs with the 4 MB assembly (segments 2, 9, 15; pages of the first megabyte only).  All results right, 0 deviations.
* Not covered: normal mode, pages above 1 MB, real hardware.

**What would overturn the recommendation:**

* E4: more than 65,536 bytes of text: a second text segment or fewer protocols; still software.
* E5: more than 3,222 bytes: second stack page; still software.
* Gate above about 1,000 cycles in the real kernel: revise the gate or work in blocks; hardware would not help, as the changes of segment are only about 60 of the 313 cycles.

## 8. Reservations for M2.2

1. **Segment number 2 for the network**; not used for windows or user processes.  Segments 5 to 15 stay open for overlay segments and process slots.
2. Page F of `(D,2)` = u page; **page E in both segments kept free** for a second stack page until E5.
3. One routine writes the u page entries, for all segments that carry them.
4. Stack budget in M2.3: kernel and network together, at least 3,072 bytes.
5. `nofault` in the u page, not in kernel data.
6. A fixed place in the resident kernel text for the gate (about 128 bytes) and a fixed landing address in both programs.
7. PSA, and the segment part of the system stack pointer (R14'), always segment 0.  Interrupt code resident in segment 0.
8. Context 0 only; register bits 5 and 7 written as 0.
9. All entries of used contexts are set before MAPEN (random contents after power-on), segment 2 invalid while no network is loaded.
10. 24 physical pages from the `coremap` at start, only if the network is on.
11. A check of `knetisr` on the way out of traps, and `splnet`/`splimp` in the table of M2.5.

## 9. Option: Ethernet on the Z80 bus

Recorded 2026-12-30 on the owner's wish; not scheduled, after SLIP.  Nothing here touches the EM1024MMU board: the card is on the Z80 bus.

* **Division of the work.**  The Z80 drives the card and exchanges whole Ethernet frames with the U8001 through shared memory.  In the network
  segment a small driver (`if_*.c`) registers the interface; IP, TCP and sockets stay as they are.  PL500 has drivers for PDP-11 cards only.
* **Size.**  `netinet/if_ether.c` (ARP) with `NETHER` 1 and `-O`: 2,622 bytes of text, 94 of data and BSS, 910 of common for the ARP table
  (*measured* 2026-12-30, compiled only).  Text of the network then 57,204 bytes, without assembler parts, the driver and what `NETHER` adds to other files.
* **Speed.**  `INIR` takes 21 clock cycles per byte: at about 2.5 MHz at most 120 KB/s between card and memory, before any other work (*calculated*).

| Card | For | Against |
|---|---|---|
| KCNet (W5100 behind a PIO and an ATmega; `a5120emu/doc/design/50a_kcnet_protokoll.md`) | made for the K1520 bus; the emulator has a model, so the driver can be tested before the hardware is there | access through PIO and ATmega, probably slower; raw frames (W5100 mode MACRAW) to be checked in card and model |
| NE1000, or a clone with RTL8019AS, on an ISA adapter | plain 8-bit card, whole frames, buffer on the card | adapter needed: 32 I/O addresses in a row, wait and reset signals, interrupt without a Z80 vector (PIO or CTC, or polling); no model in the emulator; many NE2000 do not work in 8-bit slots (*assumed*) |

First steps, if taken up: check MACRAW in the KCNet model and firmware; find 4 or 32 free I/O addresses in the A5120.16; define the frame exchange with
the Z80 side; then the driver, tested in the emulator (ARP, `ping`, a TCP transfer, frame loss under load).

## Not determined

* Real stack depth, linked text size, size of the assembler parts.
* Time of the PDP-11 gate.
* Behaviour of real hardware.
* Costs marked *assumed* for designs a, b2 and c; they were not programmed because each fails on another point.
