"""Regression run (stage R1): all tests except those marked guest, then a summary in work/regress/summary.txt.
The test files run in parallel, one pytest process each (at most JOBS at a time); c0 is built before they start.

Exit status 0 only when pytest succeeded, at least one test ran and every skipped test is listed in
tests/allowed_skips.txt.  Each line there is "test id (or a part of it)  # reason"."""
import concurrent.futures
import glob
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


JOBS = min(4, os.cpu_count() or 1)
LONG = ("test_toolchain.py", "test_kernel.py")      # started first, so that none of them runs alone at the end
NO_TESTS = 5                # pytest: nothing selected in this file


def evaluate(junits, allowed, pytest_status):
    """-> (exit status, summary text) from the junit XML file (or files) of a run."""
    passed, failed, skipped = 0, [], []
    for case in (c for j in ([junits] if isinstance(junits, str) else junits) for c in ET.parse(j).getroot().iter("testcase")):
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


def run_file(path, argv):
    """one test file -> (path, pytest status, junit file, output)"""
    junit = os.path.join(OUT, os.path.basename(path)[:-3] + ".xml")
    r = subprocess.run([sys.executable, "-I", "-m", "pytest", "-m", "not guest", "-p", "no:cacheprovider",
                        "--junitxml=" + junit, path] + argv, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return path, r.returncode, junit, r.stdout


def prepare():
    """build c0 once; without the emulator project the tests themselves report what is missing"""
    subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "tc.py"), "c0"], cwd=ROOT, stdout=subprocess.DEVNULL)


def main(argv):
    os.makedirs(OUT, exist_ok=True)
    for old in glob.glob(os.path.join(OUT, "*.xml")) + [os.path.join(OUT, "summary.txt")]:
        if os.path.exists(old):
            os.unlink(old)
    prepare()
    files = sorted(glob.glob(os.path.join(ROOT, "tests", "test_*.py")),
                   key=lambda p: (os.path.basename(p) not in LONG, p))
    with concurrent.futures.ThreadPoolExecutor(JOBS) as pool:
        results = list(pool.map(lambda f: run_file(f, argv), files))
    lost = [os.path.basename(p) for p, _, junit, _ in results if not os.path.isfile(junit)]
    for path, code, _, text in results:
        if code not in (0, NO_TESTS):
            sys.stdout.write(text)
    worst = max((code for _, code, _, _ in results if code != NO_TESTS), default=1)
    status, text = evaluate([junit for _, _, junit, _ in results if os.path.isfile(junit)], allowed_patterns(), worst)
    if lost:
        status, text = 1, "stage R1: FAILED\nno test report from " + ", ".join(lost) + "\n" + text
    with open(os.path.join(OUT, "summary.txt"), "w") as f:
        f.write(text)
    sys.stdout.write(text)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
