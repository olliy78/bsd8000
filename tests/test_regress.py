"""The regression runner itself: failures, skips and empty runs must not pass."""
import pytest

import regress

XML = '<testsuites><testsuite>%s</testsuite></testsuites>'
OK = '<testcase classname="a" name="ok"/>'
BAD = '<testcase classname="a" name="bad"><failure message="x"/></testcase>'
ERR = '<testcase classname="a" name="err"><error message="x"/></testcase>'
SKIP = '<testcase classname="a" name="skip"><skipped message="no disk"/></testcase>'


@pytest.mark.parametrize("cases, allowed, code, expected", [
    ([OK], [], 0, 0), ([OK, BAD], [], 1, 1), ([OK, ERR], [], 1, 1), ([OK, SKIP], [], 0, 1), ([OK, SKIP], ["a::skip"], 0, 0),
    ([], [], 0, 1), ([OK], [], 2, 1),
])
def test_evaluate(tmp_path, cases, allowed, code, expected):
    files = []
    for i, c in enumerate(cases or [""]):
        files.append(str(tmp_path / ("%d.xml" % i)))
        (tmp_path / ("%d.xml" % i)).write_text(XML % c)
    status, text = regress.evaluate(files, allowed, code)
    assert status == expected, text
