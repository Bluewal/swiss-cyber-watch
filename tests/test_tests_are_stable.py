"""The rule behind every other test file: a test may not read the published data or the clock.

The tests run before each collection (.github/workflows/collect.yml). A test that reads site/data or compares
with today's date can fail on a run where no code changed, and then stops every collection until someone
fixes it: on 21.12.2026 a check on the committed week block left the site stale for 4 hours. Such checks
belong after the collection (collect.py: check_week, health_problems, security_txt_problems), which report
to healthchecks.io without stopping anything. python3 -m unittest tests.test_tests_are_stable"""
import re
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
# Written by the collector on every run. places.json is edited by hand and stays readable.
PUBLISHED = re.compile(r'"site"\s*/\s*"data"\s*/\s*"(?!places\.json)|site/data/(?!places\.json)')
CLOCK = re.compile(r"datetime\.now\(|\.utcnow\(|date\.today\(|time\.time\(")
# A date taken relative to now, for test items the code must see as recent: the outcome does not depend on it.
ALLOWED = "# clock: relative"


class TestsAreStable(unittest.TestCase):
    def test_no_test_reads_published_data_or_the_clock(self):
        found = []
        for path in sorted(TESTS.glob("test_*.py")):
            if path.name == Path(__file__).name:
                continue
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if PUBLISHED.search(line) or (CLOCK.search(line) and ALLOWED not in line):
                    found.append(f"{path.name}:{n}: {line.strip()}")
        self.assertEqual(found, [], "a test reads the published data or the clock (see this file's docstring)")


if __name__ == "__main__":
    unittest.main()
