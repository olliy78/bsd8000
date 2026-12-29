# Object, archive and program files (M1.1)

Decided 2026-12-29.  Rule: the files are those of 2.11BSD PL500 (`sys/exec.h`, `a.out.h`, `nlist.h`, `ar.h`, `ranlib.h`); only what the
machine requires differs.  `ld`, `nm`, `ar`, `ranlib`, `strip`, `size` and `nlist()` therefore keep their PL500 text.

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

`ar.h` of PL500: `!<arch>\n`, 60-byte text headers, `#1/` for long names.  The table of contents is `__.SYMDEF` as written by `ranlib` of PL500.

## Alignment

Text is rounded to 2 bytes, for E810 and overlays to 4,096 (one page of the mapper), where the PDP-11 rounds to 8,192.  The data of E811
start at 0.

## Seed files

The seed `libc.a` and `crt0.o` have the old symbols and the old archive header.  Until M1.6 the libc of PL500 replaces them, `tools/objconv.py`
converts them: names of 8 characters stay as they are.  A name longer than 8 characters that a program needs from the seed library
is given to `objconv.py` in a table (`old name`, `full name`); a missing entry shows as an undefined symbol.

## Order of the work

1. `tools/aout.py`: reader and writer of both formats, `tools/objconv.py`.
2. `ld`, `nm`, `ar`, `ranlib`, `strip`, `size` of PL500; `ld` without overlay thunks (M1.3).
3. `as`: names of 32 characters and the string table.  Then `c1` and `c2` stop cutting names, and `Toolset.stage1()` uses all of them.
