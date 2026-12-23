"""Open a GitHub issue for each recent Swiss incident that no place in site/data/places.json matched.

Run by the workflow after a timed collection, with the list the collector wrote to $UNPLACED_OUT.
One issue per story, never twice: each issue carries the story's item ids, and a story whose ids
appear in any earlier issue (open or closed) is skipped. Closing an issue as "not planned" therefore
means "no place, and that is right" for good. Needs the gh CLI and GH_TOKEN (issues: write).
"""
import json
import os
import re
import subprocess
import sys
import urllib.parse

LABEL = "unplaced"
FORM = "https://github.com/Bluewal/swiss-cyber-watch/issues/new?template=correction.yml&link="
MARK = re.compile(r"<!-- ids: ([^>]*) -->")


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def main() -> int:
    path = os.environ.get("UNPLACED_OUT", "")
    if not path or not os.path.exists(path):
        print("No list of unplaced incidents.")
        return 0
    stories = json.loads(open(path, encoding="utf-8").read())
    if not stories:
        print("Every recent incident has a place.")
        return 0
    gh("label", "create", LABEL, "--color", "f0563a", "--force",
       "--description", "Swiss incident that no place in places.json matched")
    known = set()
    for issue in json.loads(gh("issue", "list", "--label", LABEL, "--state", "all", "--limit", "1000", "--json", "body")):
        for m in MARK.finditer(issue.get("body") or ""):
            known.update(m.group(1).split())
    assignee = os.environ.get("ASSIGNEE", "")
    for story in stories:
        if known.intersection(story["ids"]):
            continue
        body = (
            "Incident suisse des 30 derniers jours qu'aucun lieu de `site/data/places.json` n'a reconnu, "
            "donc absent de la carte.\n\n"
            f"- **Titre :** {story['title']}\n"
            f"- **Source :** {story['source']} — {story['link']}\n"
            + (f"- **Siège de {story['org']} :** l'IA dit « {story['seat']} », le registre du commerce dit "
               f"« {', '.join(story['register'][:5])} » ([vérifier](https://www.zefix.admin.ch/)). Rien n'est affiché en attendant.\n"
               if story.get("register") else "")
            + f"- **Corriger :** [formulaire pré-rempli]({FORM}{urllib.parse.quote(story['link'], safe='')})\n\n"
            "**À faire :**\n"
            "- L'organisation a un siège en Suisse : ajouter son nom et sa commune à `seats` dans "
            "`collector/entities.json` (ou le demander à Claude : « issue #… , siège à … »).\n"
            "- Pas de lieu, et c'est normal (une personne, une opération internationale) : fermer l'issue "
            "comme « not planned ». Elle ne reviendra pas.\n\n"
            f"<!-- ids: {' '.join(story['ids'])} -->\n"
        )
        args = ["issue", "create", "--label", LABEL, "--title", f"Sans lieu : {story['title'][:110]}", "--body", body]
        if assignee:
            args += ["--assignee", assignee]
        print(gh(*args).strip())
        known.update(story["ids"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
