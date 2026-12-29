"""Regression run (stage R1): all tests except those marked guest, then a summary in work/regress/summary.txt.

Exit status 0 only when pytest succeeded, at least one test ran and every skipped test is listed in
tests/allowed_skips.txt.  Each line there is "test id (or a part of it)  # reason"."""
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "work", "regress")
ALLOWED = os.path.join(ROOT, "tests", "allowed_skips.txt")


def allowed_patterns(path=ALLOWED):
    with open(path) as f:
        lines = (line.split("#", 1)[0].strip() for line in f)
        return [line for line in lines if line]


def evaluate(junit, allowed, pytest_status):
    """-> (exit status, summary text) from the junit XML of a run."""
    passed, failed, skipped = 0, [], []
    for case in ET.parse(junit).getroot().iter("testcase"):
        name = "%s::%s" % (case.get("classname"), case.get("name"))
        if case.find("failure") is not None or case.find("error") is not None:
            failed.append(name)
        elif case.find("skipped") is not None:
            skipped.append((name, case.find("skipped").get("message", ""), any(p in name for p in allowed)))
        else:
            passed += 1
    bad = [s for s in skipped if not s[2]]
    status = 0 if pytest_status == 0 and passed and not failed and not bad else 1
    lines = ["stage R1: %s" % ("PASSED" if status == 0 else "FAILED"),
             "passed %d, failed %d, skipped %d (not allowed: %d), pytest status %d"
             % (passed, len(failed), len(skipped), len(bad), pytest_status)]
    lines += ["FAILED  " + n for n in failed]
    lines += ["SKIPPED %s%s: %s" % ("(allowed) " if ok else "", n, why) for n, why, ok in skipped]
    return status, "\n".join(lines) + "\n"


def main(argv):
    os.makedirs(OUT, exist_ok=True)
    junit = os.path.join(OUT, "junit.xml")
    for old in (junit, os.path.join(OUT, "summary.txt")):
        if os.path.exists(old):
            os.unlink(old)
    r = subprocess.run([sys.executable, "-I", "-m", "pytest", "-m", "not guest", "--junitxml=" + junit] + argv, cwd=ROOT)
    if os.path.isfile(junit):
        status, text = evaluate(junit, allowed_patterns(), r.returncode)
    else:
        status, text = 1, "stage R1: FAILED\nno test report, pytest status %d\n" % r.returncode
    with open(os.path.join(OUT, "summary.txt"), "w") as f:
        f.write(text)
    sys.stdout.write(text)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
