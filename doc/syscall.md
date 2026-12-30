# System call and signal interface of the Z8001 port

Part of M2.4, fixed early because `m8krun` (M1.5) and libc (M1.6) need it.  Status: *decision*, open to the owner's review at G1.
Read in PL500: `sys/pdp/trap.c`, `machdep2.c`, `sys/sys/init_sysent.c`, `kern_fork.c`, `lib/libc/pdp/sys`, `gen/setjmp.s`; in mutos8k:
`mutos-plus/kernel/c/trap.c` and libc.

## 1. Principle

The interface is that of 2.11BSD on the PDP-11, not that of MUTOS.  Numbers, arguments, results and errors stay as in PL500, so that the
kernel's shared files (`struct a { ... } *uap = u.u_ap`) and libc change as little as possible.

| PDP-11 | Z8001 | Use |
|---|---|---|
| `sys n` | `sc #n` | the number is the low byte of the instruction, 1 to 155 |
| `r0` | r2 | first result word, error number |
| `r1` | r3 | second result word |
| `r5` | r14 | frame pointer |
| `sp` | r15 | stack pointer |
| carry in `ps` | C in the FCW | error |
| `emt` (overlay switch) | `sc #255` | outside the table; new number in r0, the old one returned in r0; MUTOS uses `sc #80H`, which is `rename` here |

r2 and rr2 are also the registers of `int` and `long` function results, so a stub does not move anything.

## 2. A call

```
_read:	sc	#3
	jp	c,x_error	! errno = r2; r2 = -1
	ret
```

* **Arguments** are where the C caller pushed them: the kernel copies `sy_narg` words from r15+2 (above the return address), as on the PDP-11.
  A `long` is two words, high word first, on both machines.  The stub makes no frame.
* **Result:** `u.u_r`: `r_val1` in r2, `r_val2` in r3.  A `long` result (`r_off`, `r_time`) has its high word in r2 on both machines, because
  the PDP-11 also stores the high word first.  r3 starts with the caller's value, as `r_val2` does.
* **Error:** C set, error number in r2, r3 unchanged.  Success: C clear.
* **Restart** (`ERESTART`): the PC goes back by 2, the length of `sc`.
* **Other registers** are unchanged after a call, r0 and r1 included.
* **`fork`, `vfork`:** the parent returns 2 bytes further (`kern_fork.c` adds `NBPW` to the PC): one `jr` stands there for the child.
  `vfork` keeps its return address in a register, since the child overwrites the stack.
* **Not carried over:** `fetchi` (153, reads instruction space for the PDP-11 debugger) and `fperr` (155) are decided in M2.4; until then `ENOSYS`
  behaviour as for an unknown number.

## 3. Signals

* `sigaction` gets the address of the trampoline as an extra first argument, as in PL500.  The kernel starts the trampoline.
* The handler's address is in **r1**: r0 cannot be used as an address register on the Z8000.
* Frame at r15 on entry, as in `sendsig`: signal number, code, pointer to the context, `struct sigcontext`.

| `struct sigcontext` | Contents |
|---|---|
| `sc_onstack`, `sc_mask` | as in PL500 |
| `sc_sp`, `sc_fp` | r15, r14 |
| `sc_r[8]` | r0 to r7; PL500 has `sc_r1`, `sc_r0`.  The handler itself saves r8 to r13 |
| `sc_pc`, `sc_ps` | PC, FCW |
| `sc_ovno` | overlay number |

* `sigreturn` accepts from the user only the condition bits C, Z, S, P/V, D and H of the FCW; anything else gives `EINVAL`.
* The floating point state is not saved, as in PL500 (`sendsig` has no code for it): a handler that computes with floating point changes the
  registers of the interrupted program.  *To be looked at again with the floating point emulation.*

## 4. `setjmp`, `longjmp`

As in PL500: `jmp_buf` is a `struct sigcontext`, `longjmp` walks back the frames (`rollback`) so that register variables have their latest values,
then calls `sigreturn`.  This works only if every frame is complete when a signal arrives.  Stubs have no frame, and `csv` sets r14 with
one instruction, so no half-made frame is visible (mutos8k had errors of this kind).

## 5. Start of a program

`execve` leaves the argument block on the stack in the form PL500 `crt0` expects; registers r0 to r7 are 0, the FCW has no condition bits set.
The entry address comes from the header.

## 6. Tests

M1.5 and M1.6: argument words of each call (script against `init_sysent.c`), 1 to 6 arguments, `long` arguments and results, error and success
flag, unchanged registers, `fork`/`vfork` return points, signal during a blocking call with and without restart, `longjmp` out of a handler
with register variables, forged `sigcontext`.  M4 runs the same programs on the kernel.
