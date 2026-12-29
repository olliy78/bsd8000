# Parts taken from mutos8k

Each part was copied once and lives here from then on.  Commits are those of the mutos8k repository.

| Here | Source there | Commit | Changes |
|---|---|---|---|
| `tools/m8krun/` | `tools/m8krun/` | `e7b89bd4bb302f470990592f2072d1d1c2886d2f` | C++ sources unchanged; `Makefile` without `fptest` (it compares with the MUTOS kernel); `m8krun.py` rewritten in English for `tools/env.py` |
| `usr/src/lib/ccom/z8001/` | `mutos-plus/userspace/c1/` | `fa076a00d8a360d28b4cc1da1e8bc5e874934979` | code templates, addressing, register rules; the C text is based on PL500 |
| `tools/cvopt.py` | `tools/userspace/cvopt_z8k.py` | `fa076a00d8a360d28b4cc1da1e8bc5e874934979` | only the conversion, in English |

The Z8000 core of `m8krun` is not copied: it comes from the emulator project at build time.
