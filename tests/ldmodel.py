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
