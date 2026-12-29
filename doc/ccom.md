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
| names | dynamic, up to 32 characters | 8 characters | *M1.1*; until then cut to 8 with a collision report |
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
* Division and long arithmetic without a fitting instruction call the routines in `usr/src/lib/libc/z8001/gen`.
* Names keep their length inside `c1` and are cut to 8 characters on output until M1.1; `tc.name_collisions()` reports names that become equal.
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
