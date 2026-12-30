"""Build commands of 2.11BSD PL500 with the libc of the Z8001 (plan M1.6): the sources of usr/src unchanged, compiled and
linked by the tools of tc.Toolset.bsd(); yacc is built the same way and run under m8krun."""
import glob
import os
import re
import shutil

import libcutil
import tc

SRC = libcutil.SRC
# name -> (directory below usr/src, [sources]); a source ".y" goes through yacc
COMMANDS = {
    "echo": ("bin", ["echo.c"]), "cat": ("bin", ["cat.c"]), "cp": ("bin", ["cp.c"]), "mv": ("bin", ["mv.c"]),
    "ls": ("bin/ls", ["ls.c", "stat_flags.c"]), "rm": ("bin", ["rm.c"]), "kill": ("bin", ["kill.c"]), "pwd": ("bin", ["pwd.c"]),
    "grep": ("bin", ["grep.c"]), "egrep": ("usr.bin", ["egrep.y"]), "sort": ("usr.bin", ["sort.c"]),
    "wc": ("ucb", ["wc.c"]), "test": ("bin/test", ["test.c", "operators.c"]), "expr": ("bin", ["expr.y"]),
    "date": ("bin", ["date.c"]), "sed": ("bin/sed", ["sed0.c", "sed1.c"]),
    "make": ("bin/make", ["doname.c", "dosys.c", "files.c", "gram.y", "ident.c", "main.c", "misc.c"]),
    "sh": ("bin/sh", ["setbrk.c", "builtin.c", "blok.c", "stak.c", "cmd.c", "fault.c", "main.c", "word.c", "string.c",
                      "name.c", "args.c", "xec.c", "service.c", "error.c", "io.c", "print.c", "macro.c", "expand.c",
                      "ctype.c", "msg.c"]),
}
# headers that are not named *.h: tc.compile takes only those
RENAMED = {"yacc": ["dextern", "files"], "make": ["defs"]}
# headers of other directories
BORROWED = {"make": ["bin/ar/archive.h"]}


class Commands:
    def __init__(self, directory, lib=None):
        self.dir = os.path.abspath(str(directory))
        self.lib = lib or libcutil.Libc(self.dir)
        self.tools = self.lib.tools
        self.bin = os.path.join(self.dir, "bin")
        os.makedirs(self.bin, exist_ok=True)

    def sources(self, name, directory, files):
        """copy the directory of a command -> {source name: path}; headers without .h get one"""
        out = os.path.join(self.dir, "src-" + name)
        if not os.path.isdir(out):
            shutil.copytree(os.path.join(SRC, directory), out, ignore=lambda d, n: [
                e for e in n if os.path.isdir(os.path.join(d, e)) and e != "sys"])
            for other in BORROWED.get(name, []):
                shutil.copy(os.path.join(SRC, other), out)
            for header in RENAMED.get(name, []):
                os.rename(os.path.join(out, header), os.path.join(out, header + ".h"))
                for path in glob.glob(os.path.join(out, "*")):
                    with open(path, encoding="latin-1") as f:
                        text = f.read()
                    new = re.sub(r'#(\s*)include(\s*)"%s"' % header, r'#\1include\2"%s.h"' % header, text)
                    if new != text:
                        with open(path, "w", encoding="latin-1") as f:
                            f.write(new)
        return {f: os.path.join(out, f) for f in files}

    def compile(self, name, path, defines=()):
        return tc.compile(path, os.path.join(self.dir, "obj-" + name), self.tools, opt=True,
                          defines=["z8001"] + list(defines)).path

    def link(self, name, objects):
        return tc.link(objects, os.path.join(self.bin, name), self.tools, separate=True).path

    def yacc(self):
        path = os.path.join(self.bin, "yacc")
        if not os.path.exists(path):
            files = self.sources("yacc", "usr.bin/yacc", ["y1.c", "y2.c", "y3.c", "y4.c"])
            self.link("yacc", [self.compile("yacc", p) for p in files.values()])
        return path

    def grammar(self, name, path):
        """run yacc on `path` -> the path of the C source NAME_y.c beside it"""
        work = os.path.dirname(path)
        status, out = libcutil.run(self.yacc(), work, [os.path.basename(path)], timeout=300, mounts={
            "/usr/share/misc": os.path.join(SRC, "usr.bin", "yacc")})
        table = os.path.join(work, "y.tab.c")
        assert os.path.exists(table), (status, out)
        result = path[:-2] + "_y.c"
        os.rename(table, result)
        return result

    def build(self, name):
        """-> the path of the program bin/NAME"""
        path = os.path.join(self.bin, name)
        if os.path.exists(path):
            return path
        if name == "yacc":
            return self.yacc()
        directory, files = COMMANDS[name]
        objects = []
        for f, source in self.sources(name, directory, files).items():
            if f.endswith(".y"):
                source = self.grammar(name, source)
            objects.append(self.compile(name, source))
        return self.link(name, objects)
