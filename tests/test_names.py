"""The seed tools see 8 characters of a name (externals: "_" and 7 characters).  No two names of the c0 sources may
differ only behind that, or the stage 1 c0 would be silently wrong."""
import glob
import os
import re

import tc


def collisions(texts, length):
    """identifiers of the C texts (comments, strings and character constants left out) equal in `length` characters"""
    groups = {}
    for text in texts:
        text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
        text = re.sub(r'"(\\.|[^"\\\n])*"|\'(\\.|[^\'\\\n])*\'', " ", text)
        for name in re.findall(r"\b[A-Za-z_]\w*", text):
            groups.setdefault(name[:length], set()).add(name)
    return {k: sorted(v) for k, v in groups.items() if len(v) > 1}


def texts():
    files = glob.glob(os.path.join(tc.CCOM, "c0*.[ch]")) + [os.path.join(tc.CCOM, "ansi.c"), tc.MEMSET]
    assert len(files) == 9
    return [open(f, encoding="latin-1").read() for f in files]


def test_no_collisions_in_c0():
    # 7: the strictest limit, so members, locals, macros and externals are all covered
    assert collisions(texts(), 7) == {}


def test_collisions_are_found():
    probe = "int treebase_old, symbuf2; /* symbufXX */ char *s = \"symbufYY\";"
    assert collisions(texts() + [probe], 8) == {"treebase": ["treebase", "treebase_old"]}
    assert collisions([probe + " int symbuf1;"], 6)["symbuf"] == ["symbuf1", "symbuf2"]
