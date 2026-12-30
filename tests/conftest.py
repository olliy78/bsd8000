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


@pytest.fixture(scope="session")
def newld(c1tools, tmp_path_factory):
    """the ld of 2.11BSD (plan M1.1), linked by the seed ld"""
    return tc.build_ld(c1tools, str(tmp_path_factory.mktemp("ld")))


@pytest.fixture(scope="session")
def objtools(c1tools, newld, tmp_path_factory):
    """{name: path} of ld, nm, ar, ranlib, size and strip, linked by the new ld"""
    out = str(tmp_path_factory.mktemp("objtools"))
    tools = c1tools.replace(newld=newld)
    return {name: tc.build_tool(name, tools, out) for name in tc.TOOLS}


@pytest.fixture(scope="session")
def seedtools(c1tools):
    """stage 1 with the seed as and the seed ld"""
    return tc.Toolset.stage1(newld=False)


@pytest.fixture(scope="session")
def newas(c1tools):
    """the as of BSD 8000 (plan M1.1b), built by the seed as"""
    return c1tools.as_
