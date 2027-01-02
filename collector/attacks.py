"""The type of an attack and the way in: what the press says of them, never a guess.

The types are those of the OFCS's own statistics (collector/mandatory.py), so that the two can be read side by side.
"unknown" is the normal answer on the first day: "Cyberangriff auf X" says that there was an attack, not which one.
The route is "supplier" when the attack went through a provider of the organisation, "direct" when an article says its
own systems were entered, "" when nothing says it.

Two readings: the AI model's, in the start of the article (ai.attack_types: ai_type, ai_route), and these rules, on the
headline alone, for every article the model has not read.
"""
from __future__ import annotations

import re
from collections import Counter

# The most specific first: it settles a tie between articles.
TYPES = ("ransomware", "ddos", "malware", "credentials", "leak", "hacking", "other", "unknown")
ROUTES = ("supplier", "direct")

# SRF opens the headlines of its ticker with "Cyberangriffe und Datenlecks – ", whatever the incident.
TICKER_RE = re.compile(r"^\s*cyberangriffe und datenlecks\s*[–—:-]\s*", re.I)

_DATA = (r"(?:\w*daten(?:s[äa]tze)?|iban-nummern|e-mail-adressen|données|noms de clients"
         r"|dati|nomi|data|profiles)")
_TAKEN = (r"(?:gestohlen|gekl?aut|klauen|stehlen|stiehlt|erbeute[nt]|entwendet|abgeflossen|abfluss|vol[ée]e?s?|dérob\w+|subtilis\w+|rubat[ie]|sottratt[ie]"
          r"|trafugat[ie]|stolen|steals?)")
_RULES = [(kind, re.compile(rule, re.I)) for kind, rule in (
    # A "ransomware group" that publishes data has stolen it: that alone does not say that anything was encrypted.
    ("ransomware", r"ransomware[- ]?(?:angriff|attacke|attack|vorfall)|(?:attaque|attacco)\w* (?:par|au|de|di|con)? ?(?:ransomware|rançongiciel)"
                   r"|verschlüsselungstrojaner|(?:daten|systeme|server|dateien) verschlüsselt|(?:données|systèmes|serveurs|fichiers) chiffré"),
    ("ddos", r"\bddos\b|überlastungsangriff|déni de service|denial[- ]of[- ]service"),
    ("malware", r"\bmalware\b|schadsoftware|logiciels? malveillant|\btrojaner\b|cheval de troie|\binfostealer"),
    ("credentials", r"konten\b.*\bgehackt|gehackte .*konten|comptes? (?:\w+ )?piratés?|(?:zugangsdaten|passwörter|mots de passe|identifiants|credenziali|passwords)\b.*" + _TAKEN),
    ("leak", r"daten(?:leck|diebstahl|klau|abfluss|panne)|(?:fuite|vols?) (?:massi\w+ )?de données|(?:fuga|furto) di dati|data (?:breach|leak|theft)"
             rf"|{_DATA}\b.*\b{_TAKEN}|\b{_TAKEN}\b.*\b{_DATA}|données .*exposées|perd des données|kundendaten (?:betroffen|veröffentlicht)"
             r"|(?:betrifft|trifft)\b.*\b(?:kunden)?daten\b|(?:gelangen an|greifen auf) \w*daten|namen und passwörter betroffen"),
    # "Gehackt", "piraté": said of the one hit. Not "Hackerangriff" or "hackers", which are only other words for a cyberattack.
    ("hacking", r"\bgehackt\b|\bpiratée?s?\b|\bhackerat[aoie]\b|\bhacked\b|dringen\b.*\bein\b|eingedrungen|unbefugte[rn]? zugriff|accès non autorisé|intrusion|accesso non autorizzato|unauthori[sz]ed access"),
)]
# The supplier is said to be the one attacked: "bei Galaxus-Servicepartner", "chez un prestataire". Never the word alone:
# "IT-Dienstleister Ti&m von Cyberangriff betroffen" is an attack on Ti&m itself.
_SUPPLIER = re.compile(r"(?i:\b(?:bei|auf|über|via|im)\s+(?:\w+ )?(?:[\w&.-]+-)?(?:dienstleister|servicepartner|zulieferer|lieferant(?:en)?|newsletter-(?:dienst|system)))\b(?! [A-Z])"
                       r"|(?i:\b(?:chez|contre|par|via) (?:un|son|leur|l'un de ses) (?:prestataire|fournisseur|sous-traitant))"
                       r"|(?i:\b(?:un|suo|di un) fornitore\b)|(?i:\b(?:at|via|through) (?:a|its|their) (?:\w+ )?(?:supplier|provider|contractor)\b)")


def of_headline(title: str) -> dict:
    """What a headline alone says: {"type", "route"}."""
    title = TICKER_RE.sub("", title or "")
    return {"type": next((kind for kind, rule in _RULES if rule.search(title)), "unknown"),
            "route": "supplier" if _SUPPLIER.search(title) else ""}


def _settle(values: list[str], order: tuple) -> str:
    """The answer most articles give, the most specific one on a tie."""
    votes = Counter(values)
    return min(votes, key=lambda v: (-votes[v], order.index(v)), default="")


def of_story(articles: list[dict]) -> dict:
    """The type and the route of an incident, from its articles. What was given by hand, else what the model read in the
    articles, else the headlines. An article that says nothing never outvotes one that does, and "hacking", true of
    nearly every attack, stands only when no article says more."""
    own = [a for a in articles if a.get("category") == "incident" and not a.get("recap")]
    out = {}
    for key, field, order, empty in (("type", "ai_type", TYPES, "unknown"), ("route", "ai_route", ROUTES, "")):
        hand = [a[field] for a in articles if field in a.get("read", {}) and a.get(field) in order]
        read = [a[field] for a in own if a.get(field) in order and a[field] != empty]
        said = [v for a in own if (v := of_headline(a["title"])[key]) != empty]
        values = hand or read or said
        if key == "type":
            values = [v for v in values if v != "hacking"] or values
        out["attack" if key == "type" else "route"] = _settle(values, order) or empty
    return out
