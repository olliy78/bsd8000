"""Helpers of the tests of cpp: run it on a set of files, split preprocessed text into tokens, preprocess a kernel file
with our cpp and with the one of the host."""
import os
import re
import subprocess

import kprobe
import tc

TOKEN = re.compile(rb'''\s+|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|[A-Za-z_]\w*|\.?\d(?:[eEpP][+-]|[\w.])*'''
                   rb'''|\.\.\.|<<=|>>=|->|\+\+|--|<<|>>|<=|>=|==|!=|&&|\|\||[-+*/%&^|]=|##|.''', re.S)


def tokens(text):
    """-> the preprocessing tokens of preprocessed text, without line markers and white space"""
    body = b"\n".join(line for line in text.split(b"\n") if not re.match(rb"\s*#\s*(\d|line\b|ident\b)", line))
    return [t for t in TOKEN.findall(body) if not t.isspace()]


def run(cpp, directory, files, args=("t.c",), include=None):
    """write `files` {name: text} into `directory` and run cpp there -> (status, output with messages)"""
    for name, text in files.items():
        path = os.path.join(str(directory), name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(text.encode("latin-1") if isinstance(text, str) else text)
    return tc.run_guest(cpp, list(args), str(directory), include)


def out(cpp, directory, text, *options, **files):
    """preprocess `text` -> the tokens of the result, joined with one blank; the run must succeed"""
    status, output = run(cpp, directory, dict({"t.c": text}, **files), list(options) + ["t.c"])
    assert status == 0, output
    return b" ".join(tokens(output.encode("latin-1"))).decode("latin-1")


# what cpp of PL500 predefines in its default (ANSI) mode and the host has to be told
PREDEFINED = ("__BSD2_11__=1", "BSD2_11=1", "__z8001__=1")


def host_kernel(name, include, traditional):
    """the preprocessed text of the kernel file `name` by the host's cpp, with the options of kprobe.preprocess"""
    cmd = ["cc", "-E", "-undef", "-nostdinc", "-w"] + ["-I" + d for d in kprobe.INCLUDES] + ["-I" + include]
    cmd += ["-traditional-cpp"] if traditional else ["-std=c99"]
    cmd += ["-D" + d for d in kprobe.DEFINES + PREDEFINED]
    r = subprocess.run(cmd + [os.path.join("..", name)], cwd=kprobe.place(name)[1], capture_output=True, check=True)
    return r.stdout


def our_kernel(cpp_tools, name, path, traditional):
    options = ["-t"] if traditional else []
    top, config = kprobe.place(name)
    tc.preprocess_tree(os.path.join("..", name), path, cpp_tools, config, top, kprobe.INCLUDES, kprobe.DEFINES, options)
    return tc._read(path)
