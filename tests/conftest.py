import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "m8krun"))

import env      # noqa: E402
import tc       # noqa: E402


@pytest.fixture(scope="session")
def seed():
    """the Toolset of the seed tools; skips when an external part is missing"""
    try:
        tools = tc.Toolset.seed()
        tc.m8krun.program()
    except env.Missing as e:
        pytest.skip(str(e))
    return tools


@pytest.fixture(scope="session")
def stage1(seed):
    """the seed Toolset with c0 of 2.11BSD"""
    return seed.replace(c0=tc.build_c0(seed))


@pytest.fixture(scope="session")
def c1tools(seed):
    """the seed Toolset with c0 and c1 of 2.11BSD (stage 1)"""
    return tc.Toolset.stage1()
