"""Run c2 on a piece of assembler text."""
import os
import resource

import tc

HEAD = "X cret PR;\nG _f PR\n~~f:\nE\n"
TAIL = "end _f\n"


def run(c2, directory, text, args=(), cpu=60):
    """-> (output text, messages) of `c2` on `text`.  The limit is CPU time: the machine may be loaded."""
    os.makedirs(str(directory), exist_ok=True)
    with open(os.path.join(str(directory), "in.s"), "w") as f:
        f.write(text)
    old = resource.getrlimit(resource.RLIMIT_CPU)
    # the limit is inherited by the guest; the own CPU time of this process stays far below the soft limit
    used = int(sum(resource.getrusage(resource.RUSAGE_SELF)[:2]))
    resource.setrlimit(resource.RLIMIT_CPU, (used + cpu, old[1]))
    try:
        status, messages = tc.run_guest(c2, list(args) + ["in.s", "out.s"], str(directory), timeout=1200)
    finally:
        resource.setrlimit(resource.RLIMIT_CPU, old)
    assert status == 0, "c2: status %s %s" % (status, messages[-500:])
    with open(os.path.join(str(directory), "out.s"), encoding="latin-1") as f:
        return f.read(), messages


def body(c2, directory, lines):
    """-> the lines c2 makes of the function body `lines` (a string, one instruction per line, ';' starts no comment);
    a label "L1" that closes the body is part of it"""
    text, _ = run(c2, directory, HEAD + lines.strip("\n") + "\n" + TAIL)
    out = text.split("\n")
    start = out.index("E") + 1
    end = out.index("end\t_f")
    return "\n".join(out[start:end])


def asm(text):
    """'ld r2,_x / ret' -> the lines as c2 writes them"""
    out = []
    for line in text.split("/"):
        line = line.strip()
        if " " in line and not line.startswith(("~", "!")):
            word, rest = line.split(" ", 1)
            line = word + "\t" + rest.strip().replace(" ", "\t")
        out.append(line)
    return "\n".join(out)
