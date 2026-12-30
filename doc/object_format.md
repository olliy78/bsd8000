# Object, archive and program files (M1.1)

Decided 2026-12-29.  Rule: the files are those of 2.11BSD PL500 (`sys/exec.h`, `a.out.h`, `nlist.h`, `ar.h`, `ranlib.h`); only what the
machine requires differs.  `ranlib`, `strip`, `size` and `nlist()` therefore keep their PL500 text;
`ld`, `nm`, `ar` and `exec.h` have small parts under `#ifdef z8001` (`doc/changed_files.txt`).

## Layout

    struct exec          16 bytes
    struct ovlhdr        32 bytes, only for E830 and E831
    text, overlays, data
    relocation words     as many bytes as text and data, unless a_flag & 1
    struct nlist[]       a_syms bytes, 8 bytes each
    string table         long length (it counts itself), then the names, each ended by a zero byte

* All numbers are big-endian, a `long` with the high word first, since the programs write their structures as they are in memory.
* A name has at most 32 characters, the `_` of C included.  Longer names are cut by `as`, without a message, as on the PDP-11.
* `n_un.n_strx` is the offset in the string table; 0: no name.  `n_ovly` is the overlay number, 0 for the base.  The values of `n_type` are
  those of PL500.

## Magic numbers

The MUTOS numbers stay: `E8` in the high byte, in the low byte the digits of the PDP-11 number.  A file of the other system is thus never
started by mistake, and the hardware tools of the project know these numbers.

| | PL500 | Z8001 |
|---|---|---|
| `A_MAGIC1` normal | 0407 | E807 |
| `A_MAGIC2` read-only text | 0410 | E810 |
| `A_MAGIC3` separate I and D | 0411 | E811 |
| `A_MAGIC4` overlay | 0405 | E805 |
| `A_MAGIC5` automatic overlays, not separate | 0430 | E830 |
| `A_MAGIC6` automatic overlays, separate | 0431 | E831 |

MUTOS files with 12-byte symbols have the same magic numbers.  They are told apart by nothing in the file; no program of the new chain reads
them.  `tools/` converts seed objects where it needs them (below).

## Relocation

One word for each word of text and data, bits as in PL500: bit 0 relative to the pc; bits 1 to 3 the segment (0 absolute, 2 text, 4 data,
6 BSS, 010 external); bits 4 to 15 the number of the external symbol.  At most 4,096 symbols per object file.

Only whole 16-bit words are relocated.  `calr`, `jr` and `djnz` are resolved by `as` and never refer to external symbols.

## Archives

`ar.h` of PL500: `!<arch>\n`, 60-byte text headers, `#1/` for long names.  The table of contents is `__.SYMDEF` as written by `ranlib` of PL500:
the length in front of its entries and the one in front of its strings count only what follows them.  A member with a long name may start at an
odd offset; the pad byte follows name plus data.

## Alignment

Text (`a_text`) is rounded to 2 bytes, for E810 and overlays to 4,096 (one page of the mapper), where the PDP-11 rounds to 64 and 8,192.
The data of E811 start at 0, those of E810 behind the rounded text.  `_etext` is the length before rounding.

## Loader

* Limits (measured with a test each): 2,000 external symbols; then `ld` uses 39,900 bytes of its data segment.  800 external references per
  object file and 350 members loaded from libraries are constants of `ld.c`.  The 68 kernel modules of `tools/kprobe.py`, without drivers
  and assembler files, have 704 external names.
* With `-r` the local symbols count for the 4,096 symbol numbers of a relocation word; `-x` drops them.
* The limit of 56 KB for data and BSS ("too big") stays: it leaves 8 KB for the stack, as on the PDP-11.
* Overlays: below.
* A text symbol defined twice is accepted without a message and the first one used: behaviour of PL500, kept.

Errors of PL500 corrected under `z8001`, each with a test that fails without the correction: `ld` and `nm` ignored the length of long member
names; `ar` and `ranlib` lost their place after a long name of odd length; `ar xu` did not skip a member it left alone; `ld` counted the bytes
of a large table of contents as words, used a stale block for the second one, and read words at odd offsets.

## Overlays (M1.2, M1.3)

Use and file format as in PL500: `ld -n|-i ... -Z a.o ... -Z b.o ... -Y libraries`, at most 15 overlays, magic E830 or E831 with
`struct ovlhdr`, `n_ovly` in the symbols, a thunk in the base for a function of an overlay; `~name` is the function itself.

* The base and each overlay are rounded to 4,096 bytes; the overlays begin behind the base, at the same address each.  The data of E831 begin at 0,
  those of E830 behind the largest overlay.  `max_ovl` is declared `int` in `ovlhdr` and has to be read as unsigned.
* A thunk (8 bytes) is made only for a function that is called from outside its overlay or whose address is taken, static functions included.
  A `call` or `jp` inside an overlay goes to the function.  `ld` knows one by the unrelocated instruction word in front of the address.
* The thunk is `push @r15,#function; jp ovhndlr<k>`.  The handler (`gen/ovhndlr.s`) keeps return address and old overlay number in a side
  table of 128 entries, keyed by the stack address of the return address; the stack of the function is that of a direct call, so compiler and
  objects are unchanged.  When the table is full the program writes "overlay stack overflow" and gets SIGIOT.
* The current overlay is known to the kernel only: `sc #255` with the new number in r0 gives the old one in r0.  A kernel saves and restores it
  around a signal handler.
* The side table is a stack in time.  The libc's `setjmp`/`_setjmp` (`z8001/gen/setjmp.s`, `_setjmp.s`) remember its top (`ovtop`); `longjmp`
  frees the entries made since then (`__ovfix`, `gen/ovfix.s`) and maps the remembered overlay, so that a `longjmp` out of a handler on an
  alternate stack works too (the stack addresses of the two stacks are unrelated).  `vfork` saves and restores `ovtop` as well.  The top and its
  base live in `gen/ovtop.s`, apart from the overlay code, so that a program without overlays does not pull in `ovhndlr.s`.
* The seed form of `setjmp`/`longjmp` in `seed/ovjmp.s` (for the tests of M1.3 on the seed libc) compares stack addresses.
* Open for M2: a kernel with overlays needs one table for each process, in the u page.
* `csv`, `cret`, `_setjmp`, `_longjmp` and `ovhndlr<k>` must be in the base (with `-k`: `kov` instead of `ovhndlr<k>`).

| Limit | Value | Message |
|---|---|---|
| overlays | 15 | (PL500) |
| base with thunks, after rounding | 61,440 bytes | `text overflow` |
| one overlay | 61,440 bytes | `text overflow: overlay` |
| base and largest overlay | 65,536 bytes | `text overflow: base and overlay` |
| data and BSS, E831 | 57,344 bytes | `too big for type e831` |
| base, overlay, data and BSS, E830 | 57,344 bytes | `too big for type e830` |
| thunks | 1,000 | `too many overlay thunks` |
| functions in one object of an overlay | 400 | `too many functions in one file` |
| nested calls through thunks at run time | 128 | `overlay stack overflow` |

### The kernel: `ld -k` (M3.2)

`ld -i -k ... -Z ...` links the kernel of the Z8001 (`design.md`, section 3).  The file format and everything above about which function gets a
thunk, `~name`, the rounding and the place of the overlays are unchanged; only the thunk and its handler differ:

| word | thunk of a function in overlay n (12 bytes) |
|---|---|
| `2104 aaaa` | `ld r4,#function` |
| `2101 ss00` | `ld r1,#segment`: ss is system segment n+4 (5, 6, 7) |
| `5E08 kkkk` | `jp kov` |

The segment is the overlay, so there is no number to remember and nothing to map.  `kov` (`sys/z8001/mch_csv.s`, in the base) keeps return
address and segment of the caller on a return stack in the u page; `_setjmp`/`_longjmp` (`mch_xxx.s`) save and restore its top.  Errors:
`-k: must stand before -Z`, `-k: needs -i and overlays, without -r`, `too many overlays for -k, max is 3`, and `kov` undefined.  Without `-k`
the output of `ld` is what it was (`tests/test_ld_overlay.py` against the model).

`ld` of stage 2 needs 23,030 bytes of text, 2,886 of data and 14,332 of BSS (*measured*, M3.2).

`tools/ovcheck.py` checks a linked program: from the functions named with `--root`/`--roots` (the interrupt level of the kernel) it follows
calls, jumps and fall through in the base and reports every way into an overlay and every indirect call or jump (the dense `switch` of `c1`
is one); `--map` prints the layout.  It needs the symbols.

## Seed files

The seed `libc.a` and `crt0.o` have the old symbols and the old archive header.  The libc of PL500 (M1.6, `doc/libc.md`, `tc.Toolset.bsd()`) replaces
them step by step; where the seed is still linked, `tools/objconv.py` converts it: names of 8 characters stay as they are.  A name longer than 8 characters that a program needs from the seed library
is given to `objconv.py` in a table (`old name`, `full name`); a missing entry shows as an undefined symbol.
`tc.Toolset.stage1()` links this way; the table for the seed library is `usr/src/lib/libc/z8001/seed/longnames`.  With `newas=False` the
images equal those of the seed `ld`, which only rounds E811 text to 256 bytes.

## Order of the work

1. `tools/aout.py`: reader and writer of both formats, `tools/objconv.py`.
2. `ld`, `nm`, `ar`, `ranlib`, `strip`, `size` of PL500; `ld` without overlay thunks (M1.3).  Steps 1 and 2 are done (M1.1a).
3. `as`: names of 32 characters and the string table.  Then `c1` and `c2` stop cutting names, and `Toolset.stage1()` uses all of them.
   Done (M1.1b).

## as

The PL500 `as` is PDP-11 assembler; `usr/src/bin/as/z8001/` is the reconstructed C assembler of MUTOS (`doc/from_mutos8k.md`).  The syntax is
that of the MUTOS compiler (`name module` ... `end name`), and for the same text the object is that of the MUTOS `as` apart from the
symbol format (*tested*: every mnemonic of its table and the output of the compiler), with one exception:

* `ldm address,register,#n` (to memory): the MUTOS `as` leaves out the address word and writes a broken object.  Corrected; our
  compiler does not write `ldm`.  The fault is still in the `as` of mutos8k.

Errors are stricter than there: division by zero, a comment or string open at the end of the file, and an overflow of the constant text end
with a message.  The listing (`-l`) and byte swapping (`-d`, `-c`) of the MUTOS `as` are removed; PL500 has neither.

Limits, constants in `as.h`, each tested at the limit and one above (`tests/test_as_limits.py`):

| Limit | Value | Message |
|---|---|---|
| space for symbol records (10 bytes and the name, even) | 30,000 bytes | `as: symbol table overflow` |
| symbols with different names in the hash table | 2,502 | `as: symbol table overflow` |
| procedures in a module | 400 | `as: too many procedures` |
| symbols in the output that a relocation word can name | 4,096 | `as: too many symbols for relocation` |
| constant text | 616 bytes | `as: constant text overflow` |
| source files | 32 | `as: too many files` |

Differences from the PL500 `as`:

* Options `-u`, `-`, `-o`, `--` as there; `-V` is accepted and ignored (overlays: M1.3).  Standard input is copied to `/tmp/atmXXXXXX`.
* A message is the file name on one line, then letter, line and text.  Letters: `u` undefined symbol, `x` syntax, `a` operand, `e`
  expression, `b` branch, `<` string or comment not closed, `g` character.  Exit status 2.  PL500 prints letter and line only.
* A label defined twice is not diagnosed (no `m`), as in the MUTOS `as`.
* One module for each run; several files are one text.
