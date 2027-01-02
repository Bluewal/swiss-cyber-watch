/* The interface in French (js/lang.js loads it, for those who read the site in French only). English is the site's language and its
   text stays in the pages and the scripts; this file alone knows French. A text missing here is shown in English.
   Never translated: the headlines, the names of organisations and outlets (KEEP below). */
const WORDS = {
  // the top
  "Skip to the content": "Aller au contenu", "register": "registre", "about": "infos", "dashboard": "tableau", "fr": "en",
  "Lire le site en français": "Read the site in English",
  "Every incident since the collection started, kept for good": "Tous les incidents depuis le début de la collecte, gardés pour de bon",
  "The previous day's incidents, every morning on X": "Les incidents de la veille, chaque matin sur X",
  "loading": "chargement", "operational": "opérationnel", "degraded": "dégradé", "stale": "en retard", "no data": "pas de données", "updated": "mis à jour",
  "All sources working. Click for the list.": "Toutes les sources répondent. Cliquez pour la liste.",
  "Swiss cyber incidents from the press": "Les cyberincidents suisses, d'après la presse",
  ", updated every 30 minutes. Always sourced, no tracking.": ", toutes les 30 minutes. Toujours sourcé, sans traçage.",
  "search": "chercher", "Search the incidents": "Chercher un incident", "Close the search": "Fermer la recherche",
  "Search the incidents: a company, a place, a canton, a word of a headline": "Chercher un incident : une entreprise, un lieu, un canton, un mot du titre",
  "a company, a place, a canton…": "une entreprise, un lieu, un canton…", "company, place, canton": "entreprise, lieu, canton",
  "new to you": "nouveau pour vous", "back in the news": "de retour dans l'actu", "unconfirmed": "revendication", "ransomware": "ransomware", "claim": "non confirmée", "OFCS alert": "alerte OFCS",
  "Incidents that came since you last opened this page. Only your browser keeps that; it can be turned off on the About page.": "Les incidents arrivés depuis votre dernière visite. Seul votre navigateur le sait ; cela se désactive sur la page Infos.",
  "A ransomware claim new to you: said by a criminal group, not confirmed. Only your browser keeps what you have seen.": "Une revendication nouvelle pour vous : c'est un groupe criminel qui le dit, rien n'est confirmé. Seul votre navigateur retient ce que vous avez vu.",
  // the tiles
  "Key figures": "Chiffres clés", "reported": "", "incidents": "incidents", "critical infra": "infra critiques", "structure": "", "web attacks": "attaques web",
  "new ·": "nouveaux ·", "none in 90 days": "aucun en 90 jours", "· calm month": "· mois calme", "not in the top 100 targets": "hors des 100 pays les plus visés",
  "leak-site claims, not confirmed": "revendications, non confirmées",
  // the log
  "Reported incidents": "Incidents signalés", "Period of the incidents and the map": "Période des incidents et de la carte", "days": "jours", "d": "j", "months": "mois", "attacks": "attaques",
  "Loading the incidents.": "Chargement des incidents.", "show more": "voir plus", "show less": "réduire", "open the register": "ouvrir le registre",
  "Press reports only, not verified by this site.": "D'après la presse uniquement, sans vérification par ce site.",
  "today": "auj.", "Today": "Aujourd'hui", "yesterday": "hier", "Yesterday": "Hier", "now": "auj.", "no new incident": "aucun", "Earlier": "Plus tôt", "just now": "à l'instant",
  "new": "nouveau", "New": "Nouveau", "recap": "récap", "a recap: this article reports several incidents": "un récapitulatif : cet article parle de plusieurs incidents",
  "show the whole week": "voir toute la semaine", "copy link": "copier le lien", "link copied": "lien copié", "copy the link from the address bar": "copiez le lien depuis la barre d'adresse",
  "Link to this incident, with all its sources": "Lien vers cet incident, avec toutes ses sources",
  "The articles could not be loaded": "Les articles n'ont pas pu être chargés", "The data is late: no recent incident to show": "Les données ont du retard : aucun incident récent à montrer",
  "this incident is older than 90 days, the longest period shown": "cet incident a plus de 90 jours, la plus longue période affichée",
  "this story is not listed as a Swiss incident any more": "cet article n'est plus classé comme un incident suisse",
  // the search
  "found": "trouvés", "the register": "le registre", "Clear the search": "Effacer la recherche", "all dates": "toutes les dates", "Reading the register…": "Lecture du registre…", "Its page in the register": "Sa page dans le registre",
  "The register could not be read. Please try again in a few minutes.": "Le registre n'a pas pu être lu. Réessayez dans quelques minutes.",
  "No press report read names such an incident. It does not prove that nothing happened.": "Aucun article lu ne parle d'un tel incident. Cela ne prouve pas qu'il ne s'est rien passé.",
  "This incident will be reported.": "Cet incident sera signalé.",
  // the map
  "Where in Switzerland": "Où en Suisse", "by": "par", "head office": "siège", "HQ": "siège", "Map of Switzerland: the incidents, at the head office of the organisation hit": "Carte de la Suisse : les incidents, au siège de l'organisation touchée",
  "Each light is an incident.": "Chaque lumière est un incident.", "2 weeks old": "Il y a 2 semaines", "new · 24 h": "nouveau · 24 h", "covered again · 24 h": "de retour · 24 h",
  "tap again to see its stories": "touchez encore pour voir ses incidents", "click to see its stories": "cliquez pour voir ses incidents",
  "Data not loaded": "Données non chargées", "No place known for these incidents": "Aucun lieu connu pour ces incidents", "No place known for these incidents yet": "Pas encore de lieu connu pour ces incidents", "Nothing to place": "Rien à placer",
  // the places that have a French name of their own
  "Basel": "Bâle", "Bern": "Berne", "Biel": "Bienne", "Brig": "Brigue", "Burgdorf": "Berthoud", "Chur": "Coire", "Geneva": "Genève", "Glarus": "Glaris", "Laufen": "Laufon", "Murten": "Morat", "Schaffhausen": "Schaffhouse", "Schwyz": "Schwytz",
  "Solothurn": "Soleure", "St. Gallen": "Saint-Gall", "Thun": "Thoune", "Visp": "Viège", "Winterthur": "Winterthour", "Zug": "Zoug",
  // the reports to the authorities
  "Reported to the authorities": "Annoncé aux autorités", "by month": "par mois", "Mandatory reports of cyberattacks per month": "Annonces obligatoires de cyberattaques, par mois",
  "Mandatory for critical infrastructure.": "Obligatoire pour les infrastructures critiques.",
  "Names are not published.": "Noms non publiés.", "Source:": "Source :", "who must report, and how": "qui doit annoncer, et comment", "No data yet.": "Pas encore de données.",
  "hacking": "piratage", "data leak": "fuite de données", "credential theft": "vol d'identifiants", "malware": "logiciel malveillant", "other": "autre",
  // the type of an attack and the way in
  "DDoS": "DDoS", "other type": "autre type", "via a supplier": "via un prestataire", "its own systems": "ses propres systèmes", "not said": "non précisé", "type not said": "type non précisé",
  "type of attack": "type d'attaque", "way in": "voie d'entrée", "Type of attack": "Type d'attaque", "all types": "tous les types", "Period": "Période",
  "The type of attack is the one an article states, in the words of the federal statistics. Most first reports only say \"cyberattack\": the type is then not said, rather than guessed. Stolen data followed by a ransom demand is a data leak; ransomware means that systems were encrypted.": "Le type d'attaque est celui qu'un article indique, avec les mots de la statistique fédérale. Les premiers articles parlent souvent de « cyberattaque » sans plus : le type est alors non précisé, plutôt que deviné. Un vol de données suivi d'une demande de rançon est une fuite de données ; un ransomware veut dire que des systèmes ont été chiffrés.",
  // ransomware
  "Ransomware in Switzerland": "Ransomware en Suisse", "Weekly ransomware claims in Switzerland": "Revendications de ransomware en Suisse, par semaine",
  "Leak-site claims per week.": "Revendications publiées par semaine.", "Claimed by criminal groups, not confirmed incidents.": "Ce sont des groupes criminels qui l'affirment, pas des incidents confirmés.",
  "unusual: over twice the usual week": "inhabituel : plus du double d'habitude", "latest claims · not confirmed": "dernières · non confirmées", "sector not given": "secteur non précisé", "posted in the last 24 hours": "publié ces dernières 24 heures",
  "See who, on ransomware.live": "Voir qui, sur ransomware.live", "unknown": "inconnu",
  "Retail & E-Commerce": "Commerce", "Manufacturing": "Industrie", "Healthcare": "Santé", "Professional Services": "Services aux entreprises", "Other": "Autre", "Energy & Utilities": "Énergie", "Technology": "Technologie",
  "Transportation": "Transports", "Government & Defense": "État et défense", "Education": "Éducation", "Financial Services": "Finance", "Construction": "Construction", "Hospitality": "Hôtellerie", "Telecommunications": "Télécoms", "Agriculture and Food Production": "Agriculture et alimentation",
  // web attacks
  "Web attacks on Swiss sites": "Attaques web contre des sites suisses", "Period of the web attacks": "Période des attaques web", "usual level (90 days)": "niveau habituel (90 jours)", "unusual: over twice the usual level": "inhabituel : plus du double d'habitude",
  "Share of the web attacks blocked by Cloudflare worldwide that targeted Swiss sites.": "Part des attaques web bloquées par Cloudflare dans le monde qui visaient des sites suisses.",
  "Switzerland's daily share of web attacks mitigated by Cloudflare": "Part quotidienne de la Suisse dans les attaques web bloquées par Cloudflare",
  "most targeted": "pays le plus visé", "country": "", "outside the top 100": "hors du top 100", "no unusual day": "aucun jour inhabituel",
  // the feed and the sources
  "Feed": "Articles", "swiss-related only": "liés à la Suisse", "all sources": "toutes les sources", "grep titles…": "grep titres…", "Search titles": "Chercher dans les titres", "Category": "Catégorie", "Remove the filter": "Enlever le filtre",
  "All": "Tout", "Incidents": "Incidents", "Law enforcement": "Police et justice", "Threats & advisories": "Menaces et conseils", "Policy & government": "Politique et État", "Context": "Contexte", "Law": "Justice", "Advisory": "Conseil", "Policy": "Politique",
  "nothing matches these filters": "rien ne correspond à ces filtres", "working at the last reading": "ont répondu à la dernière lecture", "working": "répond", "not working": "ne répond pas", "unreachable": "injoignable", "disabled": "désactivée",
  "French": "Français", "German": "Allemand", "Italian": "Italien", "English": "Anglais", "Official": "Officiel", "Figures": "Chiffres",
  "The number: articles kept over the last 30 days. How they are read, labelled and grouped, and the limits:": "Le nombre : les articles gardés sur 30 jours. Comment ils sont lus, classés et regroupés, et les limites :",
  // the foot
  "built by": "créé par", "report an error": "signaler une erreur", "incidents only": "incidents seulement", "source code": "code source", "changelog": "nouveautés",
  ") · no cookies, no analytics · titles belong to their publishers": ") · sans cookies ni statistiques · les titres appartiennent à leurs éditeurs",
  "· no cookies, no analytics · titles belong to their publishers": "· sans cookies ni statistiques · les titres appartiennent à leurs éditeurs", "· titles belong to their publishers": "· les titres appartiennent à leurs éditeurs",
  "@SwissCyberWatch: daily digest and outages": "@SwissCyberWatch : le résumé du jour et les pannes",
  "Swiss Cyber Watch: cyberattacks in Switzerland, who was hit and when": "Swiss Cyber Watch : les cyberattaques en Suisse, qui et quand",
  // the register
  "The incidents reported by the Swiss press: who was hit, where, when, and by which outlets. One organisation hit is one incident. Nothing here expires.": "Les incidents signalés par la presse suisse : qui, où, quand, et dans quels médias. Une organisation touchée, c'est un incident. Rien n'est effacé avec le temps.",
  "Press reports, not verified by this site.": "D'après la presse, sans vérification par ce site.",
  "Press reports, not verified by this site. Collection started on 14 December 2026: what came before is incomplete.": "D'après la presse, sans vérification par ce site. La collecte a commencé le 14 décembre 2026 : ce qui précède est incomplet.",
  "Organisation, place or headline": "Organisation, lieu ou titre", "grep register…": "grep registre…", "all cantons": "tous les cantons", "Incidents per day": "Incidents par jour", "incident ·": "incident ·", "incidents ·": "incidents ·", "articles ·": "articles ·", "cantons": "cantons",
  "# No incident matches. The press may not have reported it, or this site missed it.": "# Aucun incident ne correspond. La presse n'en a peut-être pas parlé, ou ce site l'a manqué.",
  "organisation": "organisation", "place": "lieu", "headline": "titre", "sources": "sources", "not named": "non précisé", "canton": "canton", "first reported": "signalé", "reported by": "signalé par",
  "How to read it": "Comment le lire",
  "The date is that of the first article, not of the attack. Under \"head office\", the place is where the organisation is based: the attack is not known to have happened there.": "La date est celle du premier article, pas de l'attaque. Avec la mention « siège », le lieu est celui où l'organisation est établie : rien ne dit que l'attaque s'est passée là.",
  "Ransomware claims made by criminals are not listed: an incident enters when the press reports it. One whose organisation is not named is left out. The method is on the": "Les revendications des criminels n'y figurent pas : un incident entre quand la presse en parle. Sans nom d'organisation, il n'est pas retenu. La méthode est sur la",
  "about page": "page Infos",
  "Errors are corrected, and every correction is public. A fact reported by the press is not removed. Something wrong or missing?": "Les erreurs sont corrigées, et chaque correction est publique. Un fait rapporté par la presse n'est pas retiré. Une erreur, un oubli ?",
  "Report it": "Signalez-le", "To reuse it, naming the source:": "Pour le réutiliser, en citant la source :", "(opens in Excel),": "(s'ouvre dans Excel),",
  "(head office)": "(siège)", "Article": "Article", "Articles": "Articles", "Other incidents": "Autres incidents", "Also in the register:": "Aussi dans le registre :",
  "As reported by the press, not verified by this site. The titles are the original ones and belong to their publishers. An error?": "D'après la presse, sans vérification par ce site. Les titres sont ceux d'origine et appartiennent à leurs éditeurs. Une erreur ?",
  ": corrections are public.": " : les corrections sont publiques.", "(title not kept, at the outlet's request)": "(titre non conservé, à la demande du média)",
  "Not in the register": "Absent du registre", "Not in the register · Swiss Cyber Watch": "Absent du registre · Swiss Cyber Watch", "See the register": "Voir le registre",
  "Not found · Swiss Cyber Watch": "Introuvable · Swiss Cyber Watch", "Page not found": "Page introuvable", "404: nothing here": "404 : rien ici", "This page does not exist. The dashboard is at": "Cette page n'existe pas. Le tableau de bord est sur",
  "There is no incident at this address. It may have been corrected: an article read as an incident by mistake is taken out.": "Il n'y a pas d'incident à cette adresse. Il a peut-être été corrigé : un article pris à tort pour un incident est retiré.",
};

const MONTHS = { Jan: "janv.", Feb: "févr.", Mar: "mars", Apr: "avr.", May: "mai", Jun: "juin", Jul: "juil.", Aug: "août", Sep: "sept.", Sept: "sept.", Oct: "oct.", Nov: "nov.", Dec: "déc.",
  January: "janvier", February: "février", March: "mars", April: "avril", June: "juin", July: "juillet", August: "août", September: "septembre", October: "octobre", November: "novembre", December: "décembre" };
const DAYS = { Mon: "lun.", Tue: "mar.", Wed: "mer.", Thu: "jeu.", Fri: "ven.", Sat: "sam.", Sun: "dim." };
const M = `(?:${Object.keys(MONTHS).sort((a, b) => b.length - a.length).join("|")})`, W = `(?:${Object.keys(DAYS).join("|")})`;
const DATE = `(?:${W} )?\\d{1,2}(?:[–-]\\d{1,2})? ${M}(?: \\d{4})?`, AGE = "\\d+ min ago|\\d+ h ago|\\d+ h \\d+ min ago|yesterday|\\d+ days ago|just now";
const dates = (s) => s.replace(new RegExp(`\\b${M}\\b`, "g"), (x) => MONTHS[x]).replace(new RegExp(`\\b${W}\\b`, "g"), (x) => DAYS[x]);

// Texts with a number, a date or a name in them. $1: as written. [1]: translated in its turn.
const FORMS = [
  [`(\\d+) min ago`, "il y a $1 min"], [`(\\d+) h ago`, "il y a $1 h"], [`(\\d+) h (\\d+) min ago`, "il y a $1 h $2"], [`(\\d+) days ago`, "il y a $1 jours"],
  [`(\\d+)d(\\*?)`, "$1 j$2"], [`(\\d+) weeks`, "$1 semaines"], [`(1|21|31|41|51)st`, (m) => (m[1] === "1" ? "1er" : `${m[1]}e`)], [`(\\d+)(?:nd|rd|th)`, "$1e"],
  [`latest (${AGE})`, "dernier [1]"], [`claims · latest (${AGE})`, "dernière [1]"], [`in (${M}) · usually (\\d+)`, "en [1] · d'habitude $2"],
  [`· 1 unusual day`, "· 1 j inhabituel"], [`· (\\d+) unusual days`, "· $1 j inhabituels"], [`1 unusual day`, "1 jour inhabituel"], [`(\\d+) unusual days`, "$1 jours inhabituels"],
  [`1 new`, "1 nouveau"], [`(\\d+) new`, "$1 nouveaux"], [`\\+1 new`, "+1 nouveau"], [`\\+(\\d+) new`, "+$1 nouveaux"],
  [`1 new article since you last saw it`, "1 nouvel article depuis votre dernière visite"], [`(\\d+) new articles since you last saw it`, "$1 nouveaux articles depuis votre dernière visite"],
  [`back in the news · first reported (${DATE})`, "de retour dans l'actu · signalé le [1]"], [`(yesterday|today|Yesterday|Today) · (${DATE})`, "[1] · [2]"], [`updated (${AGE})`, "mis à jour [1]"], [`updated (${DATE})`, "mis à jour le [1]"],
  [`· (.+) · (${AGE})`, "· $1 · [2]"], [`(.+) · (${AGE})`, "$1 · [2]"], [`(.+) · (${AGE}) · first reported (${DATE})`, "$1 · [2] · signalé le [3]"],
  [`New incidents per day, last (\\d+) days`, "Nouveaux incidents par jour, $1 derniers jours"], [`(${W} \\d+): no new incident`, "[1] : aucun nouvel incident"], [`(${W} \\d+): 1 new incident`, "[1] : 1 nouvel incident"], [`(${W} \\d+): (\\d+) new incidents`, "[1] : $2 nouveaux incidents"],
  [`show 1 older`, "voir 1 plus ancien"], [`show (\\d+) older`, "voir $1 plus anciens"], [`show (\\d+) older of (\\d+)`, "voir $1 plus anciens sur $2"], [`show (\\d+) more · (\\d+) from today`, "voir $1 de plus · $2 d'aujourd'hui"], [`show the (\\d+) days`, "voir les $1 jours"],
  [`updated in the last (\\d+) days`, "mis à jour ces $1 derniers jours"], [`before the last (\\d+) days`, "avant les $1 derniers jours"], [`incomplete before (${DATE})`, "incomplet avant le [1]"],
  [`no incident here in the last (\\d+) days`, "aucun incident ici ces $1 derniers jours"], [`No Swiss incident reported in the last (\\d+) days`, "Aucun incident suisse signalé ces $1 derniers jours"], [`Show the last (\\d+) days`, "Voir les $1 derniers jours"], [`(\\d+) in the last (\\d+) days →`, "$1 ces $2 derniers jours →"],
  [`Paler days: before the collection started on (${DATE}), incomplete\\.`, "Jours plus pâles : avant le début de la collecte le [1], incomplets."],
  [`last collection (${AGE})`, "dernière collecte [1]"], [`collected (${AGE})`, "collecté [1]"], [`(\\d+) sources working`, "$1 sources répondent"], [`(\\d+) of (\\d+) sources working`, "$1 sources sur $2 répondent"],
  [`Last collection (${AGE})(?: · next: any minute)`, "Dernière collecte [1] · la suivante d'un instant à l'autre"], [`Last collection (${AGE}) · next in (\\d+) min`, "Dernière collecte [1] · la suivante dans $2 min"], [`Last collection (${AGE}) · next in (\\d+) h (\\d+)`, "Dernière collecte [1] · la suivante dans $2 h $3"], [`Last collection (${AGE})`, "Dernière collecte [1]"],
  [`Not working: (.+)\\. Click for the list\\.`, "Ne répondent pas : $1. Cliquez pour la liste."],
  [`(\\S.*) · (\\d+) of (\\d+)`, "$1 · $2 sur $3"], [`(\\d+) of (\\d+)`, "$1 sur $2"], [`Remove the (.+) filter`, "Enlever le filtre [1]"], [`place: (.+)`, "lieu : [1]"], [`(\\S.*) (AG|AI|AR|BE|BL|BS|FR|GE|GL|GR|JU|LU|NE|NW|OW|SG|SH|SO|SZ|TG|TI|UR|VD|VS|ZG|ZH)`, "[1] $2"], [`around (${DATE})`, "autour du [1]"], [`also: (.+)`, "aussi : $1"],
  [`no incidents found`, "aucun incident trouvé"], [`1 incident found`, "1 incident trouvé"], [`(\\d+) incidents found`, "$1 incidents trouvés"], [`nothing found in the (\\d+) incidents of`, "rien dans les $1 incidents du"], [`of (\\d+) in`, "sur $1 dans"], [`(\\d+) other (?:story|stories) in the feed →`, "$1 dans les autres articles →"],
  [`(.+): show its stories`, "[1] : voir ses incidents"], [`No new incident on (${W} \\d+)`, "Aucun nouvel incident le [1]"], [`No incident to place in the last (\\d+) days`, "Aucun incident à placer ces $1 derniers jours"],
  [`no article kept around (${DATE})`, "aucun article gardé autour du [1]"], [`no article kept around (${DATE}): the collection started on (${DATE})`, "aucun article gardé autour du [1] : la collecte a commencé le [2]"],
  [`in (${M})`, (m) => `en ${MONTHS[m[1]]}`], [`unusual · typical (\\d+)`, "inhabituel · d'habitude $1"], [`(\\d+) a year earlier`, "$1 un an plus tôt"], [`(\\d+) in (\\d{4})`, "$1 en $2"],
  [`all of (\\d{4}) \\((\\d+)\\)`, "toute l'année $1 ($2)"], [`((?:January|February|March|April|May|June|July|August|September|October|November|December) \\d{4}) \\((\\d+)\\)`, "[1] ($2)"],
  [`(ransomware|DDoS|malware|credential theft|data leak|hacking|other type|type not said) \\((\\d+)\\)`, "[1] ($2)"],
  [`(${M} \\d{4}): (\\d+) reports`, "[1] : $2 annonces"], [`(${M} \\d{4}): (\\d+) reports · unusual \\(over twice the typical (\\d+)\\)`, "[1] : $2 annonces · inhabituel (plus du double des $3 habituelles)"],
  [`Week of (${DATE})(?: · unusual)?: (\\d+) claims`, (m) => `Semaine du ${dates(m[1])}${/unusual/.test(m[0]) ? " · inhabituel" : ""} : ${m[2]} revendication${m[2] > 1 ? "s" : ""}`],
  [`Over 2× the median \\((\\d+)/week\\):`, "Plus de 2× la médiane ($1 par semaine) :"], [`(\\d+) claims this week`, "$1 revendications cette semaine"], [`(\\d+) claims in (\\d+) weeks`, "$1 revendications en $2 semaines"], [`· (\\d+) by`, "· $1 par"], [`· (\\d+) in 30 days by`, "· $1 en 30 jours par"],
  [`groups · (\\d+)d`, "groupes · $1 j"], [`sectors · (\\d+)d`, "secteurs · $1 j"], [`(.+)'s profile on ransomware\\.live`, "Le profil de $1 sur ransomware.live"], [`See who (.+) claims, on ransomware\\.live`, "Voir qui $1 revendique, sur ransomware.live"], [`(.+) on ransomware\\.live`, "$1 sur ransomware.live"],
  [`(${DATE}): (.+)`, (m) => `${dates(m[1])} : ${radar(m[2])}`], [`typical level: ([\\d.]+) % \\(90-day median\\)`, "niveau habituel : $1 % (médiane sur 90 jours)"], [`unusual above ([\\d.]+) % \\(twice the 90-day median\\)`, "inhabituel au-dessus de $1 % (deux fois la médiane sur 90 jours)"],
  // the register
  [`Cyberattacks in Switzerland, (\\d{4})`, "Cyberattaques en Suisse, $1"], [`Cyberattacks in Switzerland, (\\d{4}): the register · Swiss Cyber Watch`, "Cyberattaques en Suisse, $1 : le registre · Swiss Cyber Watch"],
  [`(cantons?) · last article (${DATE})`, "$1 · dernier article le [2]"], [`← register (\\d{4})`, "← registre $1"], [`← search: (.+)`, "← recherche : $1"], [`Cyber incident reported by the Swiss press on (${DATE})\\.`, "Cyberincident signalé par la presse suisse le [1]."], [`(.+): cyber incident reported on (${DATE}) · Swiss Cyber Watch`, "$1 : cyberincident signalé le [2] · Swiss Cyber Watch"],
  [`(${DATE}(?:, \\d\\d:\\d\\d)?) by (.+)`, "[1] par $2"], [`(\\d+) outlets?`, (m) => `${m[1]} média${m[1] > 1 ? "s" : ""}`], [`(\\d+) outlets?, (\\d+) languages`, (m) => `${m[1]} médias, ${m[2]} langues`],
  [`(.+) · (French|German|Italian|English)`, (m) => `${m[1]} · ${say(m[2]).toLowerCase()}`], [`(.+) · (French|German|Italian|English) · covers several incidents`, (m) => `${m[1]} · ${say(m[2]).toLowerCase()} · parle de plusieurs incidents`],
  [`(.+), show only them`, "[1], ne montrer qu'eux"], [`other years:`, "autres années :"],
  [`([\\d.]+) %`, "$1 %"],
  // a date alone, with its time or its organisation
  [`((?:January|February|March|April|May|June|July|August|September|October|November|December)) (\\d{4})`, (m) => MONTHS[m[1]][0].toUpperCase() + MONTHS[m[1]].slice(1) + ` ${m[2]}`],
  [`(${DATE}(?:,? \\d\\d:\\d\\d)?)`, (m) => dates(m[1])], [`(${W}(?: \\d+)?)`, (m) => dates(m[1])], [`(${M}(?: \\d\\d)?)`, (m) => dates(m[1])], [`(${DATE}) – (${DATE})`, "[1] – [2]"], [`(←.+, ${DATE}|.+, ${DATE} →)`, (m) => dates(m[1])],
].map(([form, to]) => [new RegExp(`^${form}$`), to]);
// A day of the web attacks: "rank 11 · 1.13 % of mitigated web attacks · unusual (…)".
const radar = (s) => s.replace("no data", "pas de données").replace(/^rank (\d+)/, "rang $1").replace("not in the top 100", "hors du top 100").replace("of mitigated web attacks", "des attaques web bloquées")
  .replace(/unusual \(over twice the typical ([\d.]+) %\)/, "inhabituel (plus du double des $1 % habituels)").replace("· unusual", "· inhabituel").replace("click to see the news around this day", "cliquez pour voir les articles autour de ce jour");

const known = new Map();
function say(text) {
  const t = text.trim();
  if (!t || !/[A-Za-z%]/.test(t)) return text;
  if (!known.has(t)) known.set(t, find(t));
  const to = known.get(t);
  if (to === null) return text;
  return to === "" ? "" : text.replace(t, () => to);  // its spaces are kept
}
function find(t) {
  if (Object.hasOwn(WORDS, t)) return typo(WORDS[t]);
  for (const [form, to] of FORMS) {
    const m = form.exec(t);
    if (!m) continue;
    return typo(typeof to === "function" ? to(m) : to.replace(/\$(\d)|\[(\d)\]/g, (x, raw, again) => (raw ? m[raw] || "" : say(m[again] || ""))));
  }
  return null;
}
// French puts a space before these marks, which must not break the line, and a comma in the decimals of a share.
const typo = (s) => s.replace(/(\d)\.(\d+ %)/g, "$1,$2").replace(/ ([:;?!»%])/g, "\u00a0$1").replace(/« /g, "«\u00a0");

// Never touched: what the press wrote, and names.
const KEEP = "[translate=no]:not(#cmdline), .t a, .title a, .inc-group li > a, .mc-title, .mc-orgs, .org, #p-new-text, #p-alert-text, .reg-month tbody a, .reg-line a, .reg-org, #sources a, option:not([value=\"\"]):not(#reg-k option):not(#reg-p option), .src, .toast .p";
// The pages that exist in French too.
const LINKS = {
  "about.html": "/a-propos", "/about": "/a-propos", "about.html#corrections": "/a-propos#corrections", "/about#corrections": "/a-propos#corrections",
  "https://www.bacs.admin.ch/en/statistics-reporting-obligation": "https://www.bacs.admin.ch/fr/statistiques-obligation-de-signaler",
  "https://www.bacs.admin.ch/en/reporting-obligation": "https://www.bacs.admin.ch/fr/obligation-de-signaler",
};
const ATTRS = ["title", "aria-label", "placeholder"];
const kept = (node) => node.closest && node.closest(KEEP);
function text(node) {
  const parent = node.parentElement;
  if (!parent || /^(SCRIPT|STYLE)$/.test(parent.tagName) || kept(parent)) return;
  const to = say(node.data);
  if (to === node.data) return;
  node.data = to;
  const row = parent.closest("tr[data-s]");  // the register is searched in French too: "genève", "berne"
  if (row) row.dataset.s += ` ${to.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()}`;
}
function attrs(node) {
  if (node.id === "p-alert") return;  // the alert's own title
  for (const a of ATTRS) {
    const v = node.getAttribute(a), to = v && say(v);
    if (v && to !== v) node.setAttribute(a, to);
  }
  if (node.tagName === "A" && Object.hasOwn(LINKS, node.getAttribute("href"))) node.href = LINKS[node.getAttribute("href")];
  if (node.id === "lang") { node.href = "?lang=en"; node.lang = "en"; node.hreflang = "en"; }
}
function all(node) {
  if (node.nodeType === 3) { text(node); return; }
  if (node.nodeType !== 1) return;
  attrs(node);
  for (const child of node.childNodes) all(child);
}
// For the scripts that measure what they draw: the French at once (js/core.js, el).
window.SAY = say;
new MutationObserver((list) => {
  for (const m of list) {
    if (m.type === "childList") m.addedNodes.forEach(all);
    else if (m.type === "characterData") text(m.target);
    else attrs(m.target);
  }
}).observe(document, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
all(document.documentElement);
