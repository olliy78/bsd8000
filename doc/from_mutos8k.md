# Parts taken from mutos8k

Each part was copied once and lives here from then on.  Commits are those of the mutos8k repository.

| Here | Source there | Commit | Changes |
|---|---|---|---|
| `tools/m8krun/` | `tools/m8krun/` | `e7b89bd4bb302f470990592f2072d1d1c2886d2f` | C++ sources unchanged; `Makefile` without `fptest` (it compares with the MUTOS kernel); `m8krun.py` rewritten in English for `tools/env.py` |
| `usr/src/lib/ccom/z8001/` | `mutos-plus/userspace/c1/` | `fa076a00d8a360d28b4cc1da1e8bc5e874934979` | code templates, addressing, register rules; the C text is based on PL500 |
| `tools/cvopt.py` | `tools/userspace/cvopt_z8k.py` | `fa076a00d8a360d28b4cc1da1e8bc5e874934979` | only the conversion, in English |
| `usr/src/lib/c2/` (`#ifdef z8001`, `z8001/`) | `mutos-plus/userspace/c2/` | `549b3d273e4e3ea58cadf421a17f576b99278c4e` | syntax of the assembler lines and operator table; data flow written anew after PL500 |
| `usr/src/bin/as/z8001/` | `mutos-plus/userspace/as/` | `549b3d273e4e3ea58cadf421a17f576b99278c4e` | object format and names of this system, symbol table, options and messages of PL500 `as` (`doc/object_format.md`, "as"); the grammar unchanged |
| `usr/src/lib/libc/z8001/seed/ovjmp.s`, the side table of `gen/ovhndlr.s` | `mutos-plus/userspace/ovl/ovl.s` | `5c3ee597474c9f2a816cca569710f463a1c5a125` | entries and handler written anew for the PL500 thunks: the kernel holds the overlay number, bounds are checked before the table is written |

The Z8000 core of `m8krun` is not copied: it comes from the emulator project at build time.
