"""One rule written in three languages of the site (the collector, the dashboard, the register's pages): which headline stands
for an incident, and how many outlets report it. They run at different moments, so the rule is written three times; this
test runs the three on the same incidents, and fails the day one changes without the others."""
import json
import random
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))

from outputs import lead_item, outlet  # noqa: E402

RUN = """
import { pathToFileURL } from "node:url";
import { readFileSync } from "node:fs";
const { root, groups } = JSON.parse(readFileSync(0, "utf8"));
const { lead, outlets } = await import(pathToFileURL(root + "/functions/_lib/register.mjs").href);
const core = readFileSync(root + "/site/js/core.js", "utf8");
const page = new Function(core.slice(core.indexOf("const LANG_RANK")) + "\\nreturn clusters;")();
console.log(JSON.stringify(groups.map((g) => {
  const [c] = page(g), e = { articles: g };
  return { page: [c.latest.id, c.sources.size], register: [lead(e).id, outlets(e).length] };
})));
"""


class OneRule(unittest.TestCase):
    def test_the_same_headline_and_the_same_outlets_everywhere(self):
        rnd = random.Random(23)
        names = ["ICTjournal (news)", "ICTjournal (articles)", "Le Temps (Cyber)", "RTS", "watson", "tio.ch"]
        groups = [[{"id": f"{g}-{n}", "cluster": f"{g}", "source_name": rnd.choice(names), "title": "x",
                    "lang": rnd.choice(["fr", "en", "de", "it"]), "category": rnd.choice(["incident", "incident", "advisory", "other"]),
                    "published": f"2026-12-{day:02d}T{n:02d}:00:00Z", **({"recap": True} if rnd.random() < .2 else {})}
                   for n, day in enumerate(rnd.sample(range(1, 28), rnd.randint(1, 7)))] for g in range(200)]
        done = subprocess.run(["node", "--input-type=module", "-e", RUN], input=json.dumps({"root": str(ROOT), "groups": groups}),
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        for group, got in zip(groups, json.loads(done.stdout), strict=True):
            want = [lead_item(group)["id"], len({outlet(i) for i in group})]
            self.assertEqual((got["page"], got["register"]), (want, want), group)


if __name__ == "__main__":
    unittest.main()
