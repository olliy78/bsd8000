"""An independent model of the loader for small objects (plan M1.1): the layout and the values of doc/object_format.md
and ld(1), without its archives.  Also the generator of random objects for the comparison."""
import aout
from objutil import B, D, T, U, X


def even(n):
    return n + (n & 1)


def page(n):
    return (n + 4095) // 4096 * 4096


def link(files, mode="normal"):
    """[bytes of objects], mode "normal", "i" (separate I and D) or "n" (read-only text) ->
    (magic, text words, data words, bss, {external name: value})"""
    objects = [aout.read(f) for f in files]
    tsize = sum(len(o.text) for o in objects)
    dsize = sum(len(o.data) for o in objects)
    etext = tsize                       # as in V7: _etext does not count the rounding
    if mode == "n":
        tsize = page(tsize)
    dbase = {"normal": tsize, "n": tsize, "i": 0}[mode]

    # external names in the order of their first appearance; who defines them; the largest size of the commons
    order, defs, common = [], {}, {}
    torg, dorg, borg = [], [], []
    t = d = b = 0
    for k, o in enumerate(objects):
        torg.append(t)
        dorg.append(d)
        borg.append(b)
        t += len(o.text)
        d += len(o.data)
        b += o.bss
        for s in o.symbols:
            if not s.type & X:
                continue
            if s.name not in order:
                order.append(s.name)
            if s.type == X | U:
                common[s.name] = max(common.get(s.name, 0), s.value)
            else:
                assert s.name not in defs
                defs[s.name] = (k, s)
    values, csize = {}, 0
    corigin = dbase + dsize
    for name in order:
        if name not in defs and common.get(name):
            values[name] = corigin + csize
            csize += even(common[name])
    bbase = corigin + csize

    def relocated(k, value, segment):
        """a value of module k's own address space of the segment -> the address in the program"""
        o = objects[k]
        if segment == T:
            return value + torg[k]
        if segment == D:
            return value - len(o.text) + dbase + dorg[k]
        return value - len(o.text) - len(o.data) + bbase + borg[k]

    for name, (k, s) in defs.items():
        segment = s.type & aout.N_TYPE
        values[name] = relocated(k, s.value, segment) if segment in (T, D, B) else s.value
    for name in order:                  # the names the loader defines
        if name not in defs and name not in values:
            values[name] = {"_etext": etext, "_edata": dbase + dsize, "_end": bbase + b}[name]

    text, data = [], []
    for k, o in enumerate(objects):
        for words, rel, out, place in ((o.text, o.trel, text, torg[k]),
                                       (o.data, o.drel, data, dbase + dorg[k] - len(o.text))):
            for w, r in zip(aout.words(words), rel):
                segment = r & aout.R_SEG
                if segment == aout.R_TEXT:
                    w = relocated(k, w, T)
                elif segment == aout.R_DATA:
                    w = relocated(k, w, D)
                elif segment == aout.R_BSS:
                    w = relocated(k, w, B)
                elif segment == aout.R_EXT:
                    w += values[o.symbols[r >> 4].name]
                if r & aout.R_PCREL:
                    w -= place
                out.append(w & 0xffff)
    text += [0] * ((tsize - 2 * len(text)) // 2)
    magic = {"normal": aout.A_MAGIC1, "n": aout.A_MAGIC2, "i": aout.A_MAGIC3}[mode]
    return magic, text, data, b + csize, {n: v & 0xffff for n, v in values.items()}


def random_program(rnd):
    """-> [bytes of 1 to 4 objects] that link without undefined or double names"""
    count = rnd.randrange(1, 5)
    owners = []                         # (name, object, kind): kind None for a common
    for n in range(rnd.randrange(1, 14)):
        kind = rnd.choice([T, D, B, aout.N_ABS, None])
        owners.append(("_s%d_%s" % (n, "x" * rnd.randrange(28)), rnd.randrange(count), kind))
    out = []
    for k in range(count):
        ntext, ndata, bss = rnd.randrange(12), rnd.randrange(8), 2 * rnd.randrange(20)
        symbols = []
        for name, owner, kind in owners:
            if kind is None:
                if owner == k or rnd.random() < 0.5:
                    symbols.append(aout.Symbol(name, X | U, rnd.randrange(1, 40)))
                continue
            if owner != k:
                continue
            base, span = {T: (0, ntext), D: (ntext, ndata), B: (ntext + ndata, bss // 2), aout.N_ABS: (0, 30000)}[kind]
            value = rnd.randrange(30000) if kind == aout.N_ABS else 2 * (base + rnd.randrange(span + 1))
            symbols.append(aout.Symbol(name, X | kind, value))
        for name, owner, kind in owners:
            if kind is not None and owner != k and rnd.random() < 0.6:
                symbols.append(aout.Symbol(name, X | U, 0))
        for name in ("_etext", "_edata", "_end"):
            if rnd.random() < 0.2:
                symbols.append(aout.Symbol(name, X | U, 0))
        rnd.shuffle(symbols)
        symbols += [aout.Symbol("L%d" % k, T, 0), aout.Symbol("~f", T, 0)]
        externals = [i for i, s in enumerate(symbols) if s.type == X | U]

        def words(n):
            out, rel = [], []
            for _ in range(n):
                segment = rnd.choice([aout.R_ABS, aout.R_TEXT, aout.R_DATA, aout.R_BSS, aout.R_EXT])
                number = 0
                if segment == aout.R_EXT:
                    if not externals:
                        segment = aout.R_ABS
                    else:
                        number = rnd.choice(externals)
                out.append(rnd.randrange(65536))
                rel.append(aout.reloc(segment, number, rnd.random() < 0.2) if segment or rnd.random() < 0.1 else 0)
            return out, rel

        text, trel = words(ntext)
        data, drel = words(ndata)
        out.append(aout.write(aout.Object(text=aout.pack_words(text), data=aout.pack_words(data), bss=bss,
                                          symbols=symbols, trel=trel, drel=drel)))
    return out


# ---- overlays (plan M1.3, doc/object_format.md)

CALL, JP, PUSH, JPUNC = 0x5F00, 0x5E00, 0x0DF9, 0x5E08
LDR4IM, LDR1IM = 0x2104, 0x2101        # ld r4,#; ld r1,# (the thunks of ld -k)
NOVL = 15


def link_overlaid(groups, mode, kernel=False):
    """[(overlay number, 0 for the base; bytes of the object)] in the order of the command line, mode "i" or "n" ->
    (magic, base text words, [words of the 15 overlays], max_ovl, data words, bss, {external name: value}).
    kernel: ld -k, with the thunks of a kernel (at most 3 overlays, mode "i")"""
    size = 12 if kernel else 8
    ovs = [ov for ov, _ in groups]
    objects = [aout.read(f) for _, f in groups]
    order, defs, common = [], {}, {}
    torg, dorg, borg = [], [], []
    sizes = [0] * (NOVL + 1)            # text in the base [0] and in each overlay
    d = b = 0
    for k, o in enumerate(objects):
        torg.append(sizes[ovs[k]])
        dorg.append(d)
        borg.append(b)
        sizes[ovs[k]] += len(o.text)
        d += len(o.data)
        b += o.bss
        for s in o.symbols:
            if not s.type & X:
                continue
            if s.name not in order:
                order.append(s.name)
            if s.type == X | U:
                common[s.name] = max(common.get(s.name, 0), s.value)
            else:
                assert s.name not in defs
                defs[s.name] = (k, s)

    def in_overlay(name):
        """the overlay of a function of an overlay, else 0"""
        if name not in defs:
            return 0
        k, s = defs[name]
        return ovs[k] if s.type & aout.N_TYPE == T else 0

    def direct(words, rel, i):
        return i > 0 and rel[i - 1] & aout.R_SEG == 0 and (words[i - 1] == CALL or words[i - 1] & 0xfff0 == JP)

    # the thunks: (overlay, offset) in the order of their first use
    thunks = []
    for k, o in enumerate(objects):
        entries = {s.value for s in o.symbols if s.type & aout.N_TYPE == T and s.name.startswith("_")}
        for is_text, words, rel in ((True, aout.words(o.text), o.trel), (False, aout.words(o.data), o.drel)):
            for i, (w, r) in enumerate(zip(words, rel)):
                is_call = is_text and direct(words, rel, i)
                key = None
                if r & aout.R_SEG == aout.R_TEXT and ovs[k] and not is_call and not r & aout.R_PCREL and w in entries:
                    key = (ovs[k], torg[k] + w)
                elif r & aout.R_SEG == aout.R_EXT:
                    name = o.symbols[r >> 4].name
                    ov = in_overlay(name)
                    if ov and not (is_call and ov == ovs[k]):
                        dk, s = defs[name]
                        key = (ov, torg[dk] + s.value)
                if key and key not in thunks:
                    thunks.append(key)

    etext = sizes[0]                    # where the thunks begin
    tsize = page(etext + size * len(thunks))
    ovbase = tsize
    ovsize = [page(n) for n in sizes[1:]]
    max_ovl = max(ovsize)
    dbase = 0 if mode == "i" else page(ovbase + max_ovl)

    values, csize = {}, 0
    for name in order:
        if name not in defs and common.get(name):
            values[name] = dbase + d + csize
            csize += even(common[name])
    bbase = dbase + d + csize

    def origin(k):
        """the address of the text of module k"""
        return (ovbase if ovs[k] else 0) + torg[k]

    def relocated(k, value, segment):
        o = objects[k]
        if segment == T:
            return value + origin(k)
        if segment == D:
            return value - len(o.text) + dbase + dorg[k]
        return value - len(o.text) - len(o.data) + bbase + borg[k]

    def thunk(ov, off):
        return etext + size * thunks.index((ov, off))

    for name, (k, s) in defs.items():
        segment = s.type & aout.N_TYPE
        values[name] = relocated(k, s.value, segment) if segment in (T, D, B) else s.value
        if segment == T and ovs[k] and (ovs[k], torg[k] + s.value) in thunks:
            values[name] = thunk(ovs[k], torg[k] + s.value)
    for name in order:
        if name not in defs and name not in values:
            values[name] = {"_etext": etext, "_edata": dbase + d, "_end": bbase + b}[name]

    text = [[] for _ in range(NOVL + 1)]
    data = []
    for k, o in enumerate(objects):
        entries = {s.value for s in o.symbols if s.type & aout.N_TYPE == T and s.name.startswith("_")}
        for is_text, words, rel, out, place in ((True, aout.words(o.text), o.trel, text[ovs[k]], origin(k)),
                                                (False, aout.words(o.data), o.drel, data,
                                                 dbase + dorg[k] - len(o.text))):
            for i, (w, r) in enumerate(zip(words, rel)):
                is_call = is_text and direct(words, rel, i)
                segment = r & aout.R_SEG
                if segment == aout.R_TEXT:
                    if ovs[k] and not is_call and not r & aout.R_PCREL and w in entries:
                        w = thunk(ovs[k], torg[k] + w)
                    else:
                        w = relocated(k, w, T)
                elif segment == aout.R_DATA:
                    w = relocated(k, w, D)
                elif segment == aout.R_BSS:
                    w = relocated(k, w, B)
                elif segment == aout.R_EXT:
                    name = o.symbols[r >> 4].name
                    ov = in_overlay(name)
                    if ov and is_call and ov == ovs[k]:
                        dk, s = defs[name]
                        w += ovbase + torg[dk] + s.value
                    else:
                        w += values[name]
                if r & aout.R_PCREL:
                    w -= place
                out.append(w & 0xffff)
    handlers = values
    for ov, off in thunks:
        if kernel:
            text[0] += [LDR4IM, (ovbase + off) & 0xffff, LDR1IM, (ov + 4) << 8, JPUNC, handlers["kov"]]
        else:
            text[0] += [PUSH, (ovbase + off) & 0xffff, JPUNC, handlers["ovhndlr%x" % ov]]
    text[0] += [0] * ((tsize - 2 * len(text[0])) // 2)
    overlays = [t + [0] * ((n - 2 * len(t)) // 2) for t, n in zip(text[1:], ovsize)]
    magic = aout.A_MAGIC6 if mode == "i" else aout.A_MAGIC5
    return magic, text[0], overlays, max_ovl, data, b + csize, {n: v & 0xffff for n, v in values.items()}


def handlers():
    """an object that defines ovhndlr1 to ovhndlrf"""
    return aout.write(aout.Object(text=bytes(2 * NOVL), symbols=[aout.Symbol("ovhndlr%x" % k, X | T, 2 * (k - 1))
                                                                   for k in range(1, NOVL + 1)],
                                  trel=[0] * NOVL, drel=[]))


def kernel_handler():
    """an object that defines kov"""
    return aout.write(aout.Object(text=bytes(2), symbols=[aout.Symbol("kov", X | T, 0)], trel=[0], drel=[]))


def random_overlaid(rnd, kernel=False):
    """-> [(overlay, bytes)] of a random program with 1 to 15 overlays (kernel: 1 to 3) in the order of the command
    line"""
    nov = rnd.choice([1, 2, 3, 3] if kernel else [1, 2, 3, 3, 5, 15])
    ovs = [0] * rnd.randrange(3)
    for k in range(1, nov + 1):
        ovs += [k] * rnd.choice([1, 1, 2, 3])
    ovs += [0] * rnd.randrange(3)
    letters = "abcdefghijklmnopqrstuvwxyz"
    names = set()
    while len(names) < 6 * len(ovs) + 1:
        names.add("_" + "".join(rnd.choice(letters) for _ in range(rnd.randrange(3, 20))))
    names = sorted(names)
    rnd.shuffle(names)
    shapes, exported = [], []
    for k in range(len(ovs)):
        ntext, ndata, bss = rnd.randrange(4, 40), rnd.randrange(8), 2 * rnd.randrange(10)
        funcs = [(names.pop(), 2 * off, rnd.random() < 0.7)             # name, address, external
                 for off in rnd.sample(range(ntext), rnd.randrange(min(5, ntext)))]
        datum = (names.pop(), 2 * ntext) if ndata and rnd.random() < 0.6 else None
        shapes.append((ntext, ndata, bss, funcs, datum))
        exported += [(n, k) for n, _, ext in funcs if ext] + ([(datum[0], k)] if datum else [])
    out = []
    for k, (ntext, ndata, bss, funcs, datum) in enumerate(shapes):
        symbols = [aout.Symbol(n, (X | T) if ext else T, a) for n, a, ext in funcs]
        if datum:
            symbols.append(aout.Symbol(datum[0], X | D, datum[1]))
        symbols += [aout.Symbol(n, X | U, 0) for n, owner in exported if owner != k and rnd.random() < 0.6]
        rnd.shuffle(symbols)
        symbols = symbols or [aout.Symbol("L1", T, 0)]      # ld refuses an object without any
        own = {s.name for s in symbols if s.type != X | U}
        refs = [i for i, s in enumerate(symbols) if s.type == X | U]
        # a module may name its own global in a relocation word only as an external of -r: ld takes both
        refs += [i for i, s in enumerate(symbols) if s.type == X | T and s.name in own]

        def overlay_function(i):
            name = symbols[i].name
            return any(n == name and ovs[owner] for n, owner in exported) and \
                any(n == name for o in shapes for n, _, ext in o[3])

        def words(n, is_text):
            w, rel = [], []
            while len(w) < n:
                if is_text and len(w) + 2 <= n and rnd.random() < 0.3:
                    w.append(rnd.choice([CALL, CALL, JP | rnd.randrange(16)]))
                    rel.append(0)
                segment = rnd.choice([aout.R_ABS, aout.R_TEXT, aout.R_TEXT, aout.R_DATA, aout.R_BSS, aout.R_EXT,
                                      aout.R_EXT])
                value, number, pcrel = rnd.randrange(65536), 0, False
                if segment == aout.R_EXT:
                    if not refs:
                        segment = aout.R_ABS
                    else:
                        number = rnd.choice(refs)
                        if overlay_function(number):
                            value = 0
                        else:
                            pcrel = rnd.random() < 0.1
                elif segment == aout.R_TEXT:
                    value = rnd.choice([a for _, a, _ in funcs]) if funcs and rnd.random() < 0.7 else \
                        2 * rnd.randrange(ntext)
                    pcrel = rnd.random() < 0.1
                elif segment == aout.R_DATA:
                    value = 2 * (ntext + rnd.randrange(ndata + 1))
                elif segment == aout.R_BSS:
                    value = 2 * (ntext + ndata) + rnd.randrange(bss + 1)
                w.append(value)
                rel.append(aout.reloc(segment, number, pcrel))
            return w, rel

        text, trel = words(ntext, True)
        data, drel = words(ndata, False)
        out.append((ovs[k], aout.write(aout.Object(text=aout.pack_words(text), data=aout.pack_words(data), bss=bss,
                                                   symbols=symbols, trel=trel, drel=drel))))
    out.insert(rnd.randrange(ovs.index(1) + 1), (0, kernel_handler() if kernel else handlers()))
    return out
