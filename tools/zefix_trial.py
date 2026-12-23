import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent/"collector"))
import zefix
from common import fetch
from stories import org_key
D = [('Abacus', 'Wittenbach'), ('Abacus Research', 'Wittenbach'), ('Abacus-Systeme', 'Wittenbach'), ('Adecco', 'Zürich'), ('Aleno', 'Zürich'), ('Axpo', 'Baden'), ('Bedag', 'Bern'), ('Bedag Informatik', 'Bern'), ('Chocolatier Läderach', 'Ennenda'), ('Chocolatier Läderach', 'Glarus'), ('Computerschule Bern', 'Bern'), ('Digitec Galaxus', 'Zürich'), ('Dolder Grand', 'Zürich'), ('FMEP', 'Sion'), ('Feldschlösschen', 'Rheinfelden'), ('Galaxus', 'Zürich'), ('Galliker', 'Altishofen'), ('GastroSuisse', 'Zürich'), ('Helsana', 'Dübendorf'), ('Helsana', 'Zürich'), ('IKEA', 'Spreitenbach'), ('Ikea', 'Spreitenbach'), ('Ikea Schweiz', 'Spreitenbach'), ('Ikea Suisse', 'Spreitenbach'), ('Infomaniak', 'Genève'), ('Interdiscount', 'Jegenstorf'), ('Interhome', 'Zürich'), ('Kinderhilfswerk Terre des hommes', 'Lausanne'), ('La Mobilière', 'Bern'), ('Lausanner Verkehrsbetriebe', 'Lausanne'), ('Les remontées mécaniques de Zermatt', 'Zermatt'), ('Les transports publics lausannois', 'Lausanne'), ('Mobiliar', 'Bern'), ('Nestle', 'Vevey'), ('Nestlé', 'Vevey'), ('NonStop Gym', 'Genève'), ('Omega', 'Biel/Bienne'), ('Pensionskasse des Bundes', 'Bern'), ('Primarschule Wilen', 'Wilen'), ('Publica', 'Bern'), ('Rhätischen Bahn', 'Chur'), ('Rolex', 'Genève'), ('SIG', 'Genève'), ('Stadt Biel', 'Biel/Bienne'), ('Swica', 'Winterthur'), ('TCS', 'Vernier'), ('TL', 'Lausanne'), ('Ti&m', 'Zürich'), ('Titlisbahnen', 'Engelberg'), ('Uni Basel', 'Basel'), ('Université de Bâle', 'Basel'), ('Vaudoise', 'Lausanne'), ('Vaudoise Assurances', 'Lausanne'), ('Visilab', 'Dietikon'), ('Visilab', 'Meyrin'), ('Zermatt Bergbahnen', 'Zermatt'), ('Zoo de Zurich', 'Zürich'), ("l'État", 'Sion'), ('tl', 'Lausanne')]
got = {}
for o, s in D:
    k = org_key(o)
    if k not in got:
        try: got[k] = zefix.seats(o, fetch)
        except Exception as e: print("R| error", o, e); continue
        time.sleep(1)
    f = got[k]; print("R|", "none" if not f else "ok" if zefix.town(s) in {zefix.town(t) for t in f} else "REFUSED", "|", o, "|", s, "|", f)
