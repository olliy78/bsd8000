#!/usr/bin/env bash
# Entry point for tests; see "./mk help".
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

case "${1:-help}" in
test)
	shift
	exec python3 -I -m pytest -m "not system and not guest" "$@"
	;;
toolchain)
	shift
	exec python3 -I tools/tc.py toolchain "$@"
	;;
kernel)
	shift
	exec python3 -I tools/kbuild.py "$@"
	;;
commands)
	shift
	exec python3 -I tools/cmdbuild.py "$@"
	;;
regress)
	shift
	exec python3 -I tools/regress.py "$@"
	;;
help | -h | --help)
	cat <<'END'
usage: ./mk COMMAND
  test [pytest args]     stage R0: host unit tests
  toolchain [-o DIR] [-j N] [--no-cache]
                         build stage 1, 2 and 3 of the tool chain, compare 2 with 3 and install into work/toolchain
                         (doc/toolchain.md)
  kernel [-o DIR] [-j N] [--no-cache]
                         build the kernel of BSD 8000 into work/kernel/unix (doc/kernel_build.md)
  commands [-o DIR] [-j N] [--no-cache] [--image FILE [--blocks N]] [NAME...]
                         build sh and the basic commands into work/commands/root (doc/commands.md)
  regress [pytest args]  stage R1: R0 and the host system tests; summary in work/regress/summary.txt; fails on any
                         failure and on every skip that tests/allowed_skips.txt does not list
  help                   this text
END
	;;
*)
	echo "mk: unknown command '$1' (./mk help)" >&2
	exit 2
	;;
esac
