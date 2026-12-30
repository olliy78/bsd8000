# The compiler: interface between `c0` and `c1`, and what the Z8001 needs

Sources read: `usr/src/lib/ccom` (PL500), `mutos-plus/userspace/c1` and `mutos8000/userspace/c0` of mutos8k (commit 9e907b8f), V7 `cmd/c`.
Everything here is *read* in these sources unless marked otherwise.

## 1. Files and passes

`c0 SOURCE TEMP1 TEMP2 [-P] [-w]` reads preprocessed C and writes two files: `TEMP1` with code and data, `TEMP2` with strings (`strflg`).
Each ends with `EOFC`.  `c1 TEMP1 TEMP2 OUTPUT` reads them one after the other.  `-P` asks for profiling calls, `-w`/`-W` suppresses warnings,
`-V` (overlays) is accepted and ignored.

## 2. Coding (`outcode` in `c04.c`)

| Letter | Written as |
|---|---|
| `B` operator | the byte, then 0376 (octal) as mark |
| `N` number | 16 bits, **low byte first**, independent of the machine |
| `S` name | `_`, up to 31 characters, a zero byte; an empty name is the zero byte alone |
| `F` text | the characters (constants with decimal point, `asm` text), a zero byte |
| `1`, `0` | the numbers 1 and 0 |

A `long` constant is `LCON`, type, **high word, low word**.  Expressions are in postfix order; operator, type, then operands of the operator itself.

## 3. Differences between PL500 and the `c1` of mutos8k

| Subject | PL500 | mutos8k `c1` | Consequence |
|---|---|---|---|
| type word | `TYPE` 017, `PTR` 020, `FUNC` 040, `ARRAY` 060, 4+2+2+... bits | `TYPE` 07, `PTR` 010, `FUNC` 020, `ARRAY` 030 | change the masks in `c1.h`, look for literal type numbers in the code tables |
| new types | `UNCHAR` 8, `UNLONG` 9, `VOID` 10 | none | section 4 |
| names | dynamic, up to 32 characters | 8 characters | not cut any more (M1.1b) |
| `SETSTK` | stack need without the save area (`-maxauto+STAUTO`) | subtracts 12 itself | drop the subtraction |
| `ASSEM` 223 | text of an `asm` statement | unknown | pass the text through |
| structure size operand of `STRASG`, `FSEL` order | as in V7 | as in V7 | none |

The operators that `c0` emits have the same numbers in both.  The clash of number 107 (`PTOI1` in the PL500 `c1`, `ZRSH` in ours) is **inside
`c1` only**; it never appears in the intermediate file.  PL500 `c1` derives these operators itself from operand types: `UDIV` 117, `UMOD` 118,
`ASUDIV` 119, `ASUMOD` 120, `ULTIMES` 121, `ULDIV` 122, `ULMOD` 123, `ULASTIMES` 124, `ULASDIV` 125, `ULASMOD` 126, `ULTOF` 127, `ULLSHIFT` 128,
`UASLSHL` 129.  All of these numbers are free in our `c1`.

## 4. New types in `c1`

* `VOID` calls: treated as `INT` whose value is not used.
* `UNCHAR`: storage as `CHAR`; a load clears the high byte instead of extending the sign.  In an expression it counts as `UNSIGN` (PL500 `degree`).
* `UNLONG`: storage and registers as `LONG`.  Differences only in multiplication (same result), division, remainder, right shift, the four
  relations of size (`c0` turns them into the `...P` operators) and conversion to and from floating point.
* `UNSIGN` division and remainder: PL500 has operators of its own.

## 5. What `c0` must know about the Z8001

mutos8k adapted its `c0` in these places; PL500 needs the same, under `#ifdef z8001`.

| Place | PDP-11 (PL500) | Z8001 |
|---|---|---|
| first automatic variable `STAUTO` | -8 (three registers, overlay number) | -12 (`csv` saves r8 to r13); the overlay number is not in the frame (M1.3) |
| register variables | `regvar` from 5, three registers | `regvar` from 14 down to 8, six registers; limit `regvar<9` in `goodreg` |
| `SETREG` (macro `SETNREG`) | tells `c1` how many registers are left | not emitted: work registers r0 to r7 are apart from the register variables |
| `char` argument on the stack | at the address of its word | in the low byte, that is address + 1; same for `unsigned char`, also when copied to a register variable |
| character constant | bytes stored into a word through a pointer (`mapch`, `ccp`) | compute the value; with two characters keep the PDP-11 value (first character in the low byte), so that shared code keeps its numbers |
| evaluation order `*cp++ = block(..., *--cp, ...)` in `build` (`c01.c`) | relies on the PDP-11 compiler | *measured:* compiled by the Z8000 compiler, `c0` drops the `FSEL` of every bit field without a message.  Written in two statements, for all machines |

mutos8k also tests for a null tree in `chkfun`; PL500 tests in `disarray`, and no failing case is known, so nothing is changed there.

State: done (M0.3a), `tests/test_c0_z8001.py`.  Without `z8001` the preprocessed text of `c0` is that of PL500, except for the correction
in the last line of the table.

### Plain `char` is signed

*Decision:* as on the PDP-11, because the shared 2.11BSD sources were written for it; `'\377'` is -1.  MUTOS 8000 has an unsigned `char`, so
`c1` has to extend the sign (M0.4).  `c0 -u` gives an unsigned plain `char` where size matters and the code allows it.

## 6. Conventions of the generated code (from mutos8k, kept)

`csv` saves r8 to r13 below the old r14; r14 is the frame pointer, first argument at `4(r14)`; r15 is the stack pointer; the caller removes the
arguments; an `int` result is in r2, `long` in rr2 (tested).

### Run time routines (M1.2)

All routines that `c1` calls are in `usr/src/lib/libc/z8001/crt/` (tested: `tests/test_helpers.py` takes the names from the sources of `c1`).
Arguments lie on the stack, the first at `2(r15)`; the caller removes them.  A `long` result is in rr2, any other in r2.  Every routine keeps
r8 to r15 (tested); r0 to r7 are scratch for `c1`, "uses" lists what is changed today.  The `a` forms take the address of the left operand,
store the result there and return it.

| Routine | Arguments | Uses | For |
|---|---|---|---|
| `csv` | none, entered with `call` | r1, r8 to r14 (the frame) | prologue: saves r8 to r14, sets r14 |
| `cret` | r14 | r5, restores r8 to r15 | epilogue |
| `_lmul`, `_ldiv`, `_lrem` | long, long | r0 to r3 | `long` `*` `/` `%` |
| `_almul`, `_aldiv`, `_alrem` | long*, long | r0 to r3, r6 | `*=` `/=` `%=` |
| `_uldiv`, `_ulrem` | u_long, u_long | r0 to r7 | `unsigned long` `/` `%` |
| `_ualdiv`, `_ualrem` | u_long*, u_long | r0 to r7 | `/=` `%=` |
| `_udiv`, `_urem` | unsigned, unsigned | r0 to r5 | `unsigned` `/` `%` |
| `_uadiv`, `_uarem` | unsigned*, unsigned | r0 to r6 | `/=` `%=` |
| `_sdivb`, `_sremb`, `_sshrb` | char*, int | r0 to r6 | `char` `/=` `%=` `>>=` |
| `_sudivb`, `_suremb`, `_sushrb` | char*, unsigned | r0 to r6 | `char` with an `unsigned` right side |
| `_udivb`, `_uremb`, `_ushrb` | u_char*, unsigned | r0 to r6 | `unsigned char` |
| `_ultof` | u_long | r2, r3, f0; result in f0 | `unsigned long` to `double` |
| `fltused` | - | nothing | referenced by modules with floating point |

* The byte routines return 16 bits that need not be the extension of the stored byte; `c1` extends the value where it is used.
* Shifts and the other conversions of `long` are inline.  A shift count above 16 for a byte is undefined, as in C.
* Division by zero and `0x80000000 / -1` are not defined.
* `cc -p`: `c1` calls `mcount` with r2 = a BSS word of the function; `mcount`, `mon.c` and the start file `mcrt0.o` are in the libc (`doc/libc.md`).
* A frame of more than 4096 bytes is touched page by page from the top right after `sub r15` (`probe()` in `c11.c`, a `ld r0,d(r14)` per 4096 bytes): the first
  access of the function could otherwise lie below the warning page of the stack, where the access cannot be repeated (`doc/plan.md`, risks).  Test:
  `tests/test_libc_objects.py`, `test_large_frames`.
* `lmul` of `c10.c` is in the table of `c1` but no source program of the tests made `c1` call `_lmul` (it multiplies inline); it is kept.

## 7. `c1` for the Z8001 (M0.4)

Base is the PL500 text of `c10.c` to `c13.c` and `c1.h` with `#ifdef z8001`; without it the preprocessed text is that of PL500 (tested).
What is machine code generation throughout is in `usr/src/lib/ccom/z8001/`, with the function names and the style of PL500:

| File | Contents |
|---|---|
| `c10.c` | `rcexpr`, `cexpr`, library calls, initial values, register handling |
| `c11.c` | addresses, branches, structure assignment, sections |
| `c13.c`, `table.s` | instruction names, branch table, code templates (`tools/cvopt.py` converts them) |
| `c14.c` | new: extension of bytes, which the PDP-11 does when it loads them; splitting of statements that run out of registers |

* Operators beyond PL500, internal to `c1`: `ZRSH`, `ASZRSH` (constant unsigned right shift), `UTOC` 130 (zero extension), bit operations 131 to 135.
* Division and long arithmetic without a fitting instruction call the routines in `usr/src/lib/libc/z8001/crt`.
* Names are written as long as `c0` passes them (31 characters and the `_`); `c2` keeps them.  `tc.name_collisions()` is still used for the two
  programs the seed `as` assembles first (`as`, `ld`).
* Error of the seed compiler, found with `as` and corrected under `z8001`: the hash `switch` divided case values of 0100000 and above as
  signed, so `case -1:` was never reached there.
* `if (p - q < 0)` uses the condition codes of the subtraction, overflow included, as on the PDP-11 (`cctab` of PL500: operator 41, `rest`).  When the
  difference does not fit into 16 bits, the branch therefore follows the true sign and not the sign of the 16-bit result.  Kept.
* Signed plain `char` costs nothing measurable: in the modules of `c0` 34 `extsb`, against 34 equally long clearing instructions for unsigned
  (text 28,922 and 28,918 bytes, *measured*).

*Measured* (tests in `tests/test_c1_*.py`): 1,181 cases (every operator with every pair of types, in random places) agree with an independent
model; three more random sets with 3,543 cases as well.  `c0` compiled with this `c1` writes the same files as before.  Faults put into
`c1` on purpose are found.

### Known problems

* `while (*p++ = *q++)` extends the byte without need; the result is right.
* As in PL500: an unsigned long constant of 2^31 and more becomes a negative `double`; `signed >> unsigned` shifts logically only where
  `c1` still sees the type of the count.  The model leaves these cases out.

## 8. `c2` for the Z8001 (M0.5)

Base is the PL500 text of `c20.c` and `c2.h` with `#ifdef z8001`: input, output, jumps, code motion, loops.  The data flow, which PL500 has in
`c21.c`, is in `usr/src/lib/c2/z8001/`: `c21.c` (registers, memory, flags) and `c22.c` (branches, lengths, lists).  Names and method are
those of PL500.  Options and statistics (`-n`) are unchanged.

* The MUTOS `c2` is not used: 13 of the 1,181 operator cases were wrong with it, and it never ends on some input.  Example of the error:
  `ldl rr4,rr2 / ld r4,r5 / ld r3,r4 / sub r2,r3` became `sub r2,r5`, but the load of rr4, and with it r5, was removed.
* Register pairs, quadruples and byte halves are kept as sets of bytes; a write to one part removes what is known of all others.
* A store through a pointer removes what is known of memory; an instruction that `c2` does not know removes everything.
* As in PL500, a second read of the same place is dropped.  `while (*p == 0) ;` still reads each time, but two reads in a row of a device
  register become one.  Drivers must not be compiled with `-O` where that matters.

*Measured* 2026-12-29: all 1,181 operator cases are right with `-O`; `c2` compiled with itself writes the same output as before on the whole
corpus; kernel (68 files) 104,474 bytes of text without, 86,706 with `-O` (MUTOS `c2`: 86,266, with errors).

While testing `c2`, two errors of `c1` were found and corrected: behind a byte comparison a condition tested only the low byte of a function
result (`c == d && f()`), and `if (l += 0)` with a `long` tested old flags (`tests/test_c1_cond.py`).

## 9. `cpp` and `cc` (M1.0)

Stage 1 contains the `cpp` of PL500 (`tc.build_cpp`): `cpp.c`, `cpc.c`, `token.c` with `-DLIBVMF -DNVMPGS=12` as in its Makefile, `libvmf`, and
from the 2.11BSD libc `bzero`, `memcpy`, `memset`, `strchr`, `strrchr`, `getopt`.  Stage 1 links it with the MUTOS seed libc;
`usr/src/lib/libc/z8001/seed` holds the headers for that and `vfprintf` and `mkstemp`.  Stages 2 and 3 link the libc of 2.11BSD and use
none of this (`doc/toolchain.md`).  The seed `cpp` cannot process it, so the host's makes a
first one, and that one processes the sources of the second.

Under `z8001`: predefined `__z8001__`, `z8001`, `__BSD2_11__`, `BSD2_11`, `unix`; 16-bit marks in the symbol tree; the output file is made with
`creat`; `include_next` and `warnings` renamed, because they are equal to other names in 8 characters (the seed tools still cut there).

`cc` (`tc.build_cc`): the pass names of PL500; `as` without `-V`; in stage 1 (`-DMUTOS_SEED`) `fork` for `vfork`.  It runs all passes under `m8krun`.

*Measured* 2026-12-29: tokens equal to those of the host's `cpp` on all 68 kernel files, identical objects; text 30,976, data 3,176, BSS
1,746 bytes; the largest input (`kern_sysctl.c`) leaves 15.5 KB of the 64 KB.

### Deviations from the behaviour of PL500

All three are errors of the original, corrected under `z8001` only:

* `cpp -i file` does not end in PL500 with `LIBVMF` (*read from the code*: null pointer for the buffer of the command line).
* `#if 0x10000` is false in PL500, because the result is cut to 16 bits.
* After `#line N`, `c0` numbers the next line N+1 in PL500, so messages for `yacc` and `lex` files are one line off.

### Known limits

* The seed `as` runs out of symbol table on `cpp.c`; `tc.py` leaves out the debug lines when it uses the seed `as`.  The `as` of BSD 8000
  takes the whole file.
* `usr/include` has links that lead out of the directory (`float.h` even to the root); `tc.include_tree()` makes a resolved copy.
* `cc`: `-pg`, `-L`, `-t0`, `-t1`, `-t2` are not tested, `-p` only by the arguments passed on.  `cpp`: `-V` is not tested.
* `cc.1` has the default directories of `-B` and `-t` the other way round than `cc.c`.  Not changed.
