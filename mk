#!/usr/bin/env bash
# Entry point for tests; see "./mk help".
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

case "${1:-help}" in
test)
	shift
	exec python3 -I -m pytest -m "not system and not guest" "$@"
	;;
regress)
	shift
	exec python3 -I tools/regress.py "$@"
	;;
help | -h | --help)
	cat <<'END'
usage: ./mk COMMAND
  test [pytest args]     stage R0: host unit tests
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
