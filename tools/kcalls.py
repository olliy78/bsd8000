"""The calls between the modules of the kernel: which module goes into which overlay, and how deep the return
stack of the overlays can get (doc/design.md, section 8, question 2).

  python3 -I tools/kcalls.py [BUILD]              report of the distribution of the Makefile
  python3 -I tools/kcalls.py --propose [BUILD]    search for a distribution with few calls through thunks

BUILD (default work/kernel/src/sys/BSD8000) is a directory in which ./mk kernel has compiled the objects.

A call goes through a thunk when the callee lies in an overlay and the caller does not lie in the same one, or
when it is made through a pointer (ld gives a function of an overlay the address of its thunk).  The sites of
indirect calls and what they can reach are listed in INDIRECT; a function with an indirect call that is not
listed there is an error."""
import argparse
import collections
import glob
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "m8krun"))
import aout     # noqa: E402
import kbuild   # noqa: E402
import ovcheck  # noqa: E402

# what a function with a `call @r` can reach: names of tables in the data (their function pointers) and of
# functions
INDIRECT = {
    "cnwrite": ["linesw"], "cnioctl": ["linesw"], "cnread": ["linesw"],
    "main": ["bdevsw", "cdevsw"],
    "softclock": ["schedcpu", "schedpaging", "roundrobin", "wakeup", "selwakeup", "logwakeup", "ttrstrt",
                  "endtsleep", "unselect", "realitexpire"],
    "fioctl": ["inodeops", "pipeops"], "closef": ["inodeops", "pipeops"],
    "rwuio": ["inodeops", "pipeops"], "ioctl": ["inodeops", "pipeops"], "selscan": ["inodeops", "pipeops"],
    "rwip": ["cdevsw", "bdevsw"], "ino_ioctl": ["cdevsw"], "ino_select": ["cdevsw"], "closei": ["cdevsw", "bdevsw"],
    "openi": ["cdevsw", "bdevsw"],
    "fill_from_u": ["fill_eproc", "fill_text"],
    "ttywait": ["ttstart", "cnstart"], "ttyrubo": ["linesw"], "ttyblock": ["cnstart"], "ttyunblock": ["cnstart"],
    "ttstart": ["cnstart"], "ttioctl": ["linesw", "cdevsw", "cnstart"], "ttymodem": ["cdevsw"],
    "ttyinput": ["cnstart"],
    "syread": ["cdevsw"], "sywrite": ["cdevsw"], "syioctl": ["cdevsw"], "syselect": ["cdevsw"],
    "incore": ["bdevsw"], "breada": ["bdevsw"], "bwrite": ["bdevsw"],
    "partition_check": ["bdevsw"], "writedisklabel": ["bdevsw"],
    "mountfs": ["bdevsw", "cdevsw"], "unmount1": ["bdevsw"],
    "swap": ["bdevsw"], "swkill": ["bdevsw"], "physio": ["bdevsw", "mdstrategy"],
    "bread": ["bdevsw"], "readdisklabel": ["bdevsw", "mdstrategy"], "syopen": ["cdevsw"], "ttyflush": ["cdevsw", "linesw"],
    "__sysctl": ["kern_sysctl", "hw_sysctl", "vm_sysctl", "fs_sysctl", "cpu_sysctl", "debug_sysctl"],
}
# what the functions still to be written will call (assumed), so that the chains of the finished kernel count
FUTURE = {
    "syscall": ["sysent", "psignal", "postsig", "issig", "setrq", "swtch"],
    "trap": ["grow", "psignal", "issig", "postsig", "setrq", "swtch"],
    "clkstart": [], "cnrint": ["ttyinput", "ttymodem"], "cnxint": ["ttstart", "wakeup", "selwakeup"],
    "startup": ["mapinit"],
    "boot": ["sync", "bflush", "printf"],
    "mdstrategy": ["biodone", "disksort"],
    "cnstart": ["wakeup", "selwakeup", "timeout", "ttrstrt"],
}
# the entries of an interrupt
INTERRUPTS = ["hardclock", "cnrint", "cnxint", "biodone"]
ROOTS = ["main", "syscall", "trap", "panic"]


class Module:
    def __init__(self, path):
        self.name = os.path.basename(path)
        with open(path, "rb") as f:
            o = aout.read(f.read())
        self.obj = o
        self.text = len(o.text)
        # the functions: "_name" in the text, static ones without N_EXT ("~name" is not an address)
        starts = {}
        for s in o.symbols:
            if s.type & aout.N_TYPE == aout.N_TEXT and s.name[:1] == "_":
                starts[s.value] = s.name[1:]
        self.starts = sorted(starts.items())
        self.exports = {s.name[1:] for s in o.symbols
                        if s.type & aout.N_EXT and s.type & aout.N_TYPE == aout.N_TEXT and s.name[:1] == "_"}

    def function(self, at):
        name = "?"              # text before the first name
        for value, n in self.starts:
            if value > at:
                break
            name = n
        return name

    def references(self):
        """-> [(caller, callee name, callee is local, is a call)] of the text, [(table, name)] of the data,
        [functions with an indirect call]"""
        o = self.obj
        text, indirect, data = [], [], []
        words = aout.words(o.text)
        for i, rel in enumerate(o.trel or []):
            call = i > 0 and words[i - 1] == 0x5F00
            if rel & aout.R_SEG == aout.R_EXT:
                name = o.symbols[rel >> 4].name
                if name[:1] == "_":
                    text.append((self.function(2 * i), name[1:], False, call))
            elif rel & aout.R_SEG == aout.R_TEXT and not rel & aout.R_PCREL:
                at = words[i]
                for value, n in self.starts:
                    if value == at:
                        text.append((self.function(2 * i), n, True, call))
        starts = ovcheck.decode(o.text) if o.text else {}
        for i, x in enumerate(words):
            if 2 * i in starts and (x & 0xff0f) in (0x1f00, 0x5f00) and x & 0xf0 and not (o.trel and o.trel[i]):
                indirect.append(self.function(2 * i))
        tables = sorted((s.value - len(o.text), s.name[1:]) for s in o.symbols
                        if s.type & aout.N_TYPE == aout.N_DATA and s.name[:1] == "_")
        words = aout.words(o.data)
        for i, rel in enumerate(o.drel or []):
            table = None
            for value, n in tables:
                if value <= 2 * i:
                    table = n
            if rel & aout.R_SEG == aout.R_EXT:
                name = o.symbols[rel >> 4].name
                if name[:1] == "_":
                    data.append((table, name[1:]))
            elif rel & aout.R_SEG == aout.R_TEXT:
                for value, n in self.starts:
                    if value == words[i]:
                        data.append((table, n))
        return text, data, sorted(set(indirect))


class Graph:
    def __init__(self, build):
        self.modules = {}
        for path in sorted(glob.glob(os.path.join(build, "*.o"))):
            if os.path.basename(path) not in ("genassym.o", "checksys.o"):
                m = Module(path)
                self.modules[m.name] = m
        self.where = {}                 # function -> module; a local one is "module:name"
        for m in self.modules.values():
            for n in m.exports:
                self.where[n] = m.name
        self.edges = []                 # (caller, callee, direct call)
        tables = collections.defaultdict(set)
        indirect = {}
        for m in self.modules.values():
            text, data, ind = m.references()
            for caller, callee, local, call in text:
                c = self.key(m, caller)
                if local and callee not in m.exports:
                    target = self.key(m, callee)
                elif callee in self.where:
                    target = callee
                else:
                    continue            # a datum
                self.edges.append((c, target, call))
            for table, name in data:
                if name in self.where:
                    tables[table].add(name)
            for f in ind:
                indirect[self.key(m, f)] = f
        self.tables = tables
        missing = sorted(f for f in indirect.values() if f not in INDIRECT)
        if missing:
            raise ValueError("indirect calls not listed in INDIRECT: %s" % " ".join(missing))
        for key, f in indirect.items():
            for target in self.reach(INDIRECT[f]):
                self.edges.append((key, target, None))
        for f, targets in FUTURE.items():
            if f in self.where:
                for target in self.reach(targets):
                    self.edges.append((f, target, None))
        # address taken: an argument of timeout() and the like
        self.taken = {t for c, t, call in self.edges if call is False}
        for names in tables.values():
            self.taken |= names

    def key(self, module, name):
        return name if name in module.exports else module.name + ":" + name

    def module_of(self, key):
        return key.split(":")[0] if ":" in key else self.where[key]

    def reach(self, names):
        out = set()
        for n in names:
            if n in self.tables:
                out |= self.tables[n]
            elif n in self.where:
                out.add(n)
        return out

    def thunked(self, region):
        """{function that needs a thunk} for region = {module: 0 base, 1..3 overlay}"""
        out = set()
        for c, t, call in self.edges:
            if call is None or ":" in t:
                continue
            r = region.get(self.module_of(t), 0)
            if r and region.get(self.module_of(c), 0) != r:
                out.add(t)
        out |= {t for t in self.taken if ":" not in t and region.get(self.module_of(t), 0)}
        return out

    def sites(self, region):
        """call sites in the text that go through a thunk"""
        n = 0
        for c, t, call in self.edges:
            if call and ":" not in t:
                r = region.get(self.module_of(t), 0)
                n += bool(r and region.get(self.module_of(c), 0) != r)
        return n

    def depth(self, region, roots):
        """an upper bound of the entries of the return stack in use in any chain of calls from `roots` -> (n, the
        functions on the way that are entered through a thunk).  Recursion: every function of a cycle counts once."""
        thunk = self.thunked(region)
        succ = collections.defaultdict(set)
        for c, t, call in self.edges:
            r = region.get(self.module_of(t), 0)
            cost = int(bool(r) and (call is not True and t in thunk or region.get(self.module_of(c), 0) != r))
            succ[c].add((t, cost))
        # strongly connected components (Tarjan, iterative)
        index, low, stack, on, comp = {}, {}, [], set(), {}
        components = []
        for start in list(succ):
            if start in index:
                continue
            work = [(start, iter(sorted(succ[start])))]
            index[start] = low[start] = len(index)
            stack.append(start)
            on.add(start)
            while work:
                node, it = work[-1]
                for t, _ in it:
                    if t not in index:
                        index[t] = low[t] = len(index)
                        stack.append(t)
                        on.add(t)
                        work.append((t, iter(sorted(succ.get(t, ())))))
                        break
                    if t in on:
                        low[node] = min(low[node], index[t])
                else:
                    work.pop()
                    if work:
                        low[work[-1][0]] = min(low[work[-1][0]], low[node])
                    if low[node] == index[node]:
                        members = []
                        while True:
                            x = stack.pop()
                            on.discard(x)
                            comp[x] = len(components)
                            members.append(x)
                            if x == node:
                                break
                        components.append(members)
        # the components come out leaves first
        best = []
        for k, members in enumerate(components):
            inside = sorted({t for x in members for t, cost in succ.get(x, ()) if cost and comp[t] == k})
            out, via = 0, []
            for x in members:
                for t, cost in succ.get(x, ()):
                    j = comp[t]
                    if j != k and best[j][0] + cost > out:
                        out, via = best[j][0] + cost, ([t] if cost else []) + best[j][1]
            best.append((out + len(inside), inside + via))
        results = []
        for root in roots:
            if root in comp:
                n, path = best[comp[root]]
                # the entry of the root itself, when it lies in an overlay
                entry = int(bool(region.get(self.module_of(root), 0)))
                results.append((n + entry, ([root] if entry else []) + path))
        return max(results) if results else (0, [])


def regions(kernel):
    region = {o: 0 for o in kernel.link if o.endswith(".o")}
    for k, names in enumerate(kernel.overlays, 1):
        region.update({o: k for o in names})
    return region


THUNK = 12
# modules that stay in the base: traps, scheduling, clock, buffers, the terminal, printf, swapping (design,
# section 3) and the machine dependent ones
BASE = ["kern_synch.o", "kern_clock.o", "ufs_bio.o", "tty.o", "subr_prf.o", "vm_swap.o", "vm_swp.o"]


def propose(graph, kernel, base_limit, overlay_limit, seed=1, rounds=60):
    """-> (region, sites, thunks): local search over the modules of sys/sys"""
    movable = [o for o in kernel.base + [x for v in kernel.overlays for x in v]
               if o not in BASE and graph.modules[o].text]
    fixed = {o: 0 for o in graph.modules}

    # the calls by module: of each global function the modules that call it, with the number of call sites
    callers = collections.defaultdict(collections.Counter)
    for c, t, call in graph.edges:
        if call is not None and ":" not in t:
            callers[t][graph.module_of(c)] += bool(call)
    functions = [(graph.module_of(t), list(n.items()), t in graph.taken) for t, n in callers.items()]
    functions += [(graph.module_of(t), [], True) for t in graph.taken if ":" not in t and t not in callers]
    texts = [(o, m.text) for o, m in graph.modules.items()]

    def cost(region):
        size = [0, 0, 0, 0]
        for o, n in texts:
            size[region[o]] += n
        thunks = sites = 0
        for module, users, taken in functions:
            r = region[module]
            if not r:
                continue
            outside = taken
            for user, count in users:
                if region[user] != r:
                    outside = True
                    sites += count
            thunks += bool(outside)
        size[0] += thunks * THUNK
        over = max(0, size[0] - base_limit) + sum(max(0, s - overlay_limit) for s in size[1:])
        return over * 100 + sites * 10 + thunks, size

    rnd = random.Random(seed)
    best = None
    for _ in range(rounds):
        region = dict(fixed)
        for o in movable:
            region[o] = rnd.randrange(4)
        value = cost(region)[0]
        while True:
            moves = [(o, r) for o in movable for r in range(4) if r != region[o]]
            moves += [(a, b) for i, a in enumerate(movable) for b in movable[i + 1:] if region[a] != region[b]]
            rnd.shuffle(moves)
            for a, b in moves:
                new = dict(region)
                if isinstance(b, int):
                    new[a] = b
                else:
                    new[a], new[b] = region[b], region[a]
                v = cost(new)[0]
                if v < value:
                    region, value = new, v
                    break
            else:
                break
        if best is None or value < best[0]:
            best = (value, region)
    return best[1], graph.sites(best[1]), len(graph.thunked(best[1]))


def report(graph, region):
    size = [0, 0, 0, 0]
    for o, m in graph.modules.items():
        size[region.get(o, 0)] += m.text
    thunk = graph.thunked(region)
    lines = ["base %d + %d thunks %d = %d; overlays %d %d %d" % (size[0], len(thunk), len(thunk) * THUNK,
                                                                size[0] + len(thunk) * THUNK, *size[1:]),
             "call sites through a thunk: %d of %d" % (graph.sites(region), sum(1 for e in graph.edges if e[2]))]
    for title, roots in (("system", ROOTS), ("interrupt", INTERRUPTS)):
        n, path = graph.depth(region, roots)
        lines.append("return stack, %s: at most %d entries: %s" % (title, n, " ".join(path)))
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kcalls.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("build", nargs="?", default=os.path.join(HERE, os.pardir, "work", "kernel", "src", "sys",
                                                            "BSD8000"))
    ap.add_argument("--propose", action="store_true")
    ap.add_argument("--base-limit", type=int, default=30000)
    ap.add_argument("--overlay-limit", type=int, default=22000)
    a = ap.parse_args(argv)
    kernel = kbuild.Kernel(os.path.abspath(a.build))
    graph = Graph(a.build)
    region = regions(kernel)
    if a.propose:
        region, _, _ = propose(graph, kernel, a.base_limit, a.overlay_limit)
        for k in range(4):
            print("%s=%s" % ("BASE" if not k else "OV%d" % k,
                             " ".join(o for o in region if region[o] == k and o in kernel.base
                                      + [x for v in kernel.overlays for x in v])))
    sys.stdout.write(report(graph, region))
    return 0


if __name__ == "__main__":
    sys.exit(main())
