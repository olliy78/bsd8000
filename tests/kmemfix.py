"""Shared by tests/test_kernel_memory*.py: the stage 2 tools, the kernel with the memory disk, the library."""
import os

import pytest

import env
import kmem
import libcutil
import tc

DATA = os.path.join(env.ROOT, "tests", "data", "kernel")


class Built:
    def __init__(self, directory):
        self.dir = str(directory)
        self.tools = tc.build_toolchain(os.path.join(self.dir, "chain"), stages=2).tools
        self.kernel = kmem.kernel(os.path.join(self.dir, "k"), self.tools)
        self.lib = libcutil.Libc(os.path.join(self.dir, "lib"))

    def symbol(self, name):
        return kmem.symbol(self.kernel[1], name)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("kmem"))
