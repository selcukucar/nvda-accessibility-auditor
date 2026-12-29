"""Runs the offline test suites (NVDA is stubbed; no NVDA installation needed).

Usage: python run_tests.py
"""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SUITES = [
	["test_v4.py", "tr"], ["test_v4.py", "en"], ["test_walk.py"], ["test_widgets.py", "tr"],
	["test_live.py"], ["test_live2.py"], ["test_compare.py"], ["test_gestures.py"],
]


def main():
	failed = []
	for suite in SUITES:
		cmd = [sys.executable, "-I", "-X", "utf8", os.path.join(HERE, "tests", suite[0])] + suite[1:]
		res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
		last = (res.stdout.strip().splitlines() or [""])[-1]
		ok = res.returncode == 0
		print("%s %-22s %s" % ("OK  " if ok else "FAIL", " ".join(suite), last[:80]))
		if not ok:
			failed.append(suite)
			print(res.stdout[-2000:], res.stderr[-2000:])
	print("all suites passed" if not failed else "%d suite(s) failed" % len(failed))
	return 1 if failed else 0


if __name__ == "__main__":
	sys.exit(main())
