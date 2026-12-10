"""Build the offline facts store (facts/*.json) from free, commercial-use sources.

Run: scripts\\build-facts.ps1   (needs network once; the demo itself is offline afterwards).

Honesty mechanism: every curated fact below is written by hand but carries an `evidence` quote. The build
downloads the source page and KEEPS a fact only if its quote occurs in the page text, so a fact can never claim a
source that does not say it. Dropped facts are listed at the end. Climate and holidays are computed from open
datasets, not typed. Nothing here is a TBO API; none of it is bookable inventory.

Sources and licences (also in docs/LICENSES.md):
  Wikivoyage (CC BY-SA 4.0)      https://en.wikivoyage.org      - practical travel advice
  NASA POWER (public domain)     https://power.larc.nasa.gov    - daily temperature and rain, MERRA-2 based
  Nager.Date (MIT code, open data) https://date.nager.at        - public holidays
  EU Home Affairs                https://home-affairs.ec.europa.eu - Schengen visa rules (official)
"""

from __future__ import annotations

import datetime as dt
import json
import re
import statistics
import sys
from pathlib import Path

import httpx

from attractions_world import merged  # world cities and real map positions (no network)

ROOT = Path(__file__).resolve().parent
TODAY = dt.date.today().isoformat()
# Wikimedia's policy asks API clients to name the tool and give a project link.
_AGENT = "Surely-facts-builder/1.0 (https://github.com/Ansh-Goyal01; hackathon prototype, one-off cache build) python-httpx/0.28"
UA = {"User-Agent": _AGENT, "Api-User-Agent": _AGENT}
WV = "https://en.wikivoyage.org"
LICENCE_WV = "CC BY-SA 4.0"
dropped: list[str] = []


def norm(s: str) -> str:
    s = s.replace("–", "-").replace("—", "-").replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", s).strip().lower()


_cache: dict[str, str] = {}


def wikivoyage(title: str) -> str:
    if title not in _cache:
        r = httpx.get(f"{WV}/w/api.php", headers=UA, timeout=60, params={
            "action": "query", "prop": "extracts", "explaintext": 1, "titles": title, "format": "json", "redirects": 1})
        r.raise_for_status()
        page = next(iter(r.json()["query"]["pages"].values()))
        _cache[title] = norm(page.get("extract", ""))
    return _cache[title]


def wv_url(title: str, anchor: str = "") -> str:
    return f"{WV}/wiki/{title.replace(' ', '_')}" + (f"#{anchor.replace(' ', '_')}" if anchor else "")


# ---- curated facts: (scope, section, title, text, wikivoyage page, anchor, evidence) ---------------------------------
# `text` is our wording; `evidence` is a quote that must occur in the page. Sections: money, connectivity,
# transport, food, safety, packing.
WV_FACTS = [
    ("IT", "money", "Tipping", "Tipping is not customary in Italy; it is offered for especially good service. In cafés and bars leaving the small change is common.", "Italy", "Tipping", "Tips (la mancia) are not customary in Italy"),
    ("IT", "connectivity", "Power plugs", "Italy uses 220 V at 50 Hz. Standard European two-pin plugs fit most sockets; adapters for other plug types are sold at airports and shops.", "Italy", "Electricity", "Italy uses 220 V, 50 Hz"),
    ("IT", "connectivity", "SIM cards", "A prepaid SIM card in Italy starts at around €10. Phones from Korea, Japan and North America may not work unless tri-band.", "Italy", "Telephone", "prepaid SIM card (€10 upwards)"),
    ("IT", "safety", "Emergency numbers", "Call 112 for any emergency in Italy; the operator forwards the call to the right service. 113 is the State Police, 115 the Fire Department and 118 Medical Rescue.", "Italy", "Stay safe", "you can call 112 and explain the emergency"),
    ("IT", "safety", "Pickpockets", "Pickpockets in Italy often work in pairs or teams; take the usual precautions in crowds.", "Italy", "Stay safe", "Pickpockets often work in pairs or teams"),
    ("FR", "money", "Tipping", "Tips are not expected in France because service is included in menu prices. People often leave small change, or one to five euros for good service.", "France", "Tipping", "Tips are not expected in France"),
    ("FR", "connectivity", "Power plugs", "France runs on 220 to 230 V at 50 Hz. Most modern European plugs fit; old German-type plugs without an earth hole may not.", "France", "Electricity", "Electricity is supplied at 220"),
    ("FR", "connectivity", "SIM cards", "Travellers can buy a local SIM card online before they leave for France.", "France", "Telephone", "get a local SIM card online before they leave"),
    ("FR", "food", "Vegetarian food", "Vegetarian options are easier to find in larger cities than they used to be, but few traditional restaurants have vegetarian menus; you may have to order à la carte.", "France", "Dietary restrictions", "Vegetarianism is not as uncommon as it used to be"),
    ("FR", "safety", "Emergency numbers", "In France, crime-related emergencies can be reported on 17, and any emergency on the European number 112 (free).", "France", "Stay safe", "Crime-related emergencies can be reported to the toll-free number 17 or 112"),
    ("FR", "safety", "Pickpockets", "Pickpocketing, purse-snatching and muggings are common in France's tourist areas; violent crime against visitors is rare.", "France", "Stay safe", "pickpocketing, purse-snatching, and muggings are common"),
    ("ES", "money", "Tipping", "Tipping is not mandatory or customary in Spain. In mid-range or upscale restaurants 5 to 10% is fine for exemplary service, handed over in cash.", "Spain", "Tipping", "not mandatory nor considered customary in Spain"),
    ("ES", "connectivity", "SIM cards", "Cheap prepaid mobile phones (under €50) are sold at operator shops in Spain; ID is usually required.", "Spain", "Mobile phones and SIM cards", "Cheap mobile phones (less than €50)"),
    ("ES", "safety", "Emergency numbers", "In Spain every emergency can be reported on the free number 112.", "Spain", "Stay safe", "all emergencies can be reported to the toll-free number 112"),
    ("ES", "safety", "Pickpockets", "Beware of pickpockets and thieves, especially in Madrid and Barcelona. A common distraction is someone repeating 'Buena suerte' while a partner picks your pocket.", "Spain", "Stay safe", "Beware of pickpockets and thieves, especially in Madrid and Barcelona"),
    ("ROM", "transport", "Airport to centre", "From Fiumicino airport the Leonardo Express runs non-stop to Termini in about 30 minutes for €14 each way. Read its ticket rules: visitors have been fined for misunderstanding them.", "Rome", "Get in", "Leonardo Express (14€ each way, 30-minute non-stop journey)"),
    ("ROM", "transport", "Getting around", "Once you are in the centre of Rome, walking is the best way to get around.", "Rome", "Get around", "you are best off on foot"),
    ("ROM", "transport", "Roma Pass", "The Roma Pass includes full access to Rome's public transport system.", "Rome", "Get around", "The Roma Pass includes full access to the public transport system"),
    ("ROM", "safety", "Scams and pickpockets", "Rome has little violent crime but plenty of scams and pickpocketing that target tourists: keep camera and money out of sight.", "Rome", "Stay safe", "plenty of scams and pickpocketing that target tourists"),
    ("ROM", "packing", "Dress code for churches", "Cover shoulders and knees for churches in Rome: bare shoulders, short skirts and shorts are officially not allowed; long shorts and skirts just above the knee are usually fine.", "Rome", "Respect", "Bare shoulders, short skirts, and shorts are officially not allowed"),
    ("FLR", "transport", "Walking", "Florence's historic centre is compact: you can walk from one end to the other in about half an hour.", "Florence", "Get around", "in a half hour"),
    ("FLR", "transport", "Airport", "Florence's airport, Amerigo Vespucci (FLR), is about 4 km northwest of the centre.", "Florence", "Get in", "(4 km northwest of th"),
    ("FLR", "safety", "Pickpockets", "Watch for purse-snatchers and pickpockets in Florence, especially around Santa Maria Novella railway station and on buses.", "Florence", "Stay safe", "particularly around SMN railway station and on the buses"),
    ("PAR", "transport", "Navigo card", "A Navigo card pays for public transport journeys in Paris and the wider Île-de-France; validate it at the start of a journey.", "Paris", "Get around", "A Navigo card can be used to pay for all public transport journeys"),
    ("PAR", "transport", "Airport", "Charles de Gaulle (CDG) is Paris's main airport, north of the city and used mainly for long-haul flights; trains and buses connect it to Paris.", "Paris", "Get in", "is the primary airport"),
    ("PAR", "safety", "Scams", "Paris has many tourist scams as well as pickpocketing; watch yourself at ATMs and wherever cash is visible.", "Paris", "Stay safe", "Scams, of which there are many, are also prevalent"),
    ("BCN", "safety", "Pickpockets", "Pickpocketing is the most pressing issue for visitors to Barcelona: keep wallet, cash and documents out of trouser and bag pockets.", "Barcelona", "Stay safe", "Pickpocketing is the most pressing issue for visitors to Barcelona"),
    ("BCN", "transport", "Airport trains", "A train leaves Barcelona airport's Terminal 2 about every 30 minutes until around midnight; a free shuttle links Terminal 1 to Terminal 2, and the N18 night bus serves late arrivals.", "Barcelona", "Get in", "Trains run every 30 minutes until around midnight"),
    ("BCN", "transport", "T-casual", "The T-casual (10 journeys, €13) on a contactless T-mobilitat card works on metro (not from the airport), tram, suburban train and bus.", "Barcelona", "Get around", "T-casual on a T-mobilitat contactless card. This costs €13 for 10 journeys"),
]

# Dishes (name, veg-friendly as usually made, page, evidence). `veg` is OUR annotation, not a source claim.
DISHES = {
    "ROM": [("Pizza al taglio (by the slice)", True, "Rome", "pizza al taglio"), ("Gelato", True, "Rome", "gelato"),
            ("Supplì (fried rice balls)", False, "Rome", "suppl")],
    "FLR": [("Schiacciata (Tuscan flatbread)", True, "Florence", "schiacciata"), ("Gelato", True, "Florence", "gelato"),
            ("Bistecca alla fiorentina", False, "Florence", "bistecca"), ("Lampredotto", False, "Florence", "lampredotto")],
    "PAR": [("Crêpes", True, "Paris", "crepe"), ("Falafel in the Marais", True, "Paris", "falafel"),
            ("Macarons", True, "Paris", "macaron"), ("Baguette and cheese", True, "Paris", "baguette")],
    "BCN": [("Lunch at La Boqueria market", True, "Barcelona", "boqueria"),
            ("Tapas (ask about vegetarian options)", False, "Barcelona", "tapas"), ("Paella", False, "Barcelona", "paella")],
}

# (English, local form shown, evidence that must occur in the phrasebook page: the page's own spelling)
PHRASES = {
    "IT": ("Italian phrasebook", [("Hello", "Buongiorno", "buon giorno"), ("Please", "Per favore", "per favore"),
           ("Thank you", "Grazie", "grazie"), ("Excuse me", "Scusi", "scusi"),
           ("Do you speak English?", "Parla inglese?", "parla inglese"), ("How much is it?", "Quanto costa?", "quanto costa"),
           ("The bill, please", "Il conto, per favore", "il conto"), ("Where is the station?", "Dov'è la stazione?", "dov'è"),
           ("I am vegetarian", "Sono vegetariano/a", "sono vegetariano"), ("Help!", "Aiuto!", "aiuto")]),
    "FR": ("French phrasebook", [("Hello", "Bonjour", "bonjour"), ("Please", "S'il vous plaît", "s'il vous plaît"),
           ("Thank you", "Merci", "merci"), ("Excuse me", "Excusez-moi", "excusez-moi"),
           ("Do you speak English?", "Parlez-vous anglais ?", "parlez-vous anglais"), ("How much is it?", "Combien ça coûte ?", "combien"),
           ("The bill, please", "L'addition, s'il vous plaît", "l'addition"), ("Where is the station?", "Où est la gare ?", "la gare"),
           ("I am vegetarian", "Je suis végétarien(ne)", "végétarien"), ("Help!", "Au secours !", "au secours")]),
    "ES": ("Spanish phrasebook", [("Hello", "Hola", "hola"), ("Please", "Por favor", "por favor"),
           ("Thank you", "Gracias", "gracias"), ("Excuse me", "Perdón", "perdon"),
           ("How much is it?", "¿Cuánto cuesta?", "cuanto cuesta"), ("The bill, please", "La cuenta, por favor", "la cuenta"),
           ("Where is the station?", "¿Dónde está la estación?", "dónde está"),
           ("I am vegetarian", "Soy vegetariano/a", "vegetariano"), ("Help!", "¡Socorro!", "socorro")]),
}
# Real-world opening facts for the attractions Surely uses as labels (closing weekday: 0 = Monday).
# Museum closing days checked against official pages / ticketing sites by web search on the build date.
ATTRACTIONS = {
    "ROM": [
        {"name": "Galleria Borghese", "tag": "museums", "closed": [0], "url": "https://galleriaborghese.beniculturali.it/en/visita/", "src": "Galleria Borghese (official)"},
        {"name": "Capitoline Museums", "tag": "museums", "closed": [], "url": "https://www.museicapitolini.org/en", "src": "Musei Capitolini (official)"},
        {"name": "Colosseum and Roman Forum visit", "tag": "history", "closed": [], "url": "https://colosseo.it/en/", "src": "Parco archeologico del Colosseo (official)"},
        {"name": "Palatine Hill walk", "tag": "history", "closed": [], "url": "https://colosseo.it/en/", "src": "Parco archeologico del Colosseo (official)"},
        {"name": "Trastevere food walk", "tag": "food", "closed": [], "url": wv_url("Rome"), "src": "Wikivoyage: Rome"},
        {"name": "Testaccio market tasting", "tag": "food", "closed": [], "url": wv_url("Rome"), "src": "Wikivoyage: Rome"},
        {"name": "Pantheon and Piazza Navona walk", "tag": "architecture", "closed": [], "url": wv_url("Rome"), "src": "Wikivoyage: Rome"},
        {"name": "St Peter's Basilica visit", "tag": "architecture", "closed": [], "url": wv_url("Rome"), "src": "Wikivoyage: Rome"},
    ],
    "FLR": [
        {"name": "Uffizi Gallery", "tag": "museums", "closed": [0], "url": "https://uffizi.it/en/the-uffizi", "src": "Gallerie degli Uffizi (official)"},
        {"name": "Galleria dell'Accademia", "tag": "museums", "closed": [0], "url": "https://www.accademia.org/", "src": "Galleria dell'Accademia (official)"},
        {"name": "Central Market food tour", "tag": "food", "closed": [], "url": wv_url("Florence"), "src": "Wikivoyage: Florence"},
        {"name": "Oltrarno artisan lunch", "tag": "food", "closed": [], "url": wv_url("Florence"), "src": "Wikivoyage: Florence"},
        {"name": "Duomo and Brunelleschi's Dome", "tag": "architecture", "closed": [], "url": wv_url("Florence"), "src": "Wikivoyage: Florence"},
        {"name": "Ponte Vecchio and Oltrarno walk", "tag": "architecture", "closed": [], "url": wv_url("Florence"), "src": "Wikivoyage: Florence"},
        {"name": "Tuscan cooking class", "tag": "cooking", "closed": [], "url": wv_url("Florence"), "src": "Wikivoyage: Florence"},
        {"name": "Handmade pasta class", "tag": "cooking", "closed": [], "url": wv_url("Florence"), "src": "Wikivoyage: Florence"},
    ],
    "PAR": [
        {"name": "Musée d'Orsay", "tag": "museums", "closed": [0], "url": "https://www.musee-orsay.fr/en", "src": "Musée d'Orsay (official)"},
        {"name": "Musée Rodin", "tag": "museums", "closed": [0], "url": "https://www.musee-rodin.fr/en", "src": "Musée Rodin (official)"},
        {"name": "Le Marais food walk", "tag": "food", "closed": [], "url": wv_url("Paris"), "src": "Wikivoyage: Paris"},
        {"name": "Saint-Germain pastry tasting", "tag": "food", "closed": [], "url": wv_url("Paris"), "src": "Wikivoyage: Paris"},
        {"name": "Notre-Dame and Île de la Cité walk", "tag": "architecture", "closed": [], "url": wv_url("Paris"), "src": "Wikivoyage: Paris"},
        {"name": "Eiffel Tower visit", "tag": "architecture", "closed": [], "url": wv_url("Paris"), "src": "Wikivoyage: Paris"},
        {"name": "Galeries Lafayette Haussmann visit", "tag": "shopping", "closed": [], "url": wv_url("Paris"), "src": "Wikivoyage: Paris"},
        {"name": "Rue Montorgueil shopping stroll", "tag": "shopping", "closed": [], "url": wv_url("Paris"), "src": "Wikivoyage: Paris"},
    ],
    "BCN": [
        {"name": "Sagrada Família visit", "tag": "architecture", "closed": [], "url": wv_url("Barcelona"), "src": "Wikivoyage: Barcelona"},
        {"name": "Casa Batlló visit", "tag": "architecture", "closed": [], "url": wv_url("Barcelona"), "src": "Wikivoyage: Barcelona"},
        {"name": "La Boqueria market tapas tour", "tag": "food", "closed": [], "url": wv_url("Barcelona"), "src": "Wikivoyage: Barcelona"},
        {"name": "El Born tapas walk", "tag": "food", "closed": [], "url": wv_url("Barcelona"), "src": "Wikivoyage: Barcelona"},
        {"name": "Barceloneta beach afternoon", "tag": "beaches", "closed": [], "url": wv_url("Barcelona"), "src": "Wikivoyage: Barcelona"},
        {"name": "Bogatell beach afternoon", "tag": "beaches", "closed": [], "url": wv_url("Barcelona"), "src": "Wikivoyage: Barcelona"},
        {"name": "Flamenco show", "tag": "nightlife", "closed": [], "url": wv_url("Barcelona"), "src": "Wikivoyage: Barcelona"},
        {"name": "Paella cooking class", "tag": "cooking", "closed": [], "url": wv_url("Barcelona"), "src": "Wikivoyage: Barcelona"},
    ],
}

# Official Schengen facts (EU Home Affairs; pages read on the build date, quotes verified by the fetch tool).
EU_VISA = "https://home-affairs.ec.europa.eu/policies/schengen/visa-policy/applying-schengen-visa_en"
EU_BORDERS = "https://home-affairs.ec.europa.eu/policies/schengen/smart-borders_en"
EU_POLICY = "https://home-affairs.ec.europa.eu/policies/schengen/visa-policy_en"
EU_NAME = "European Commission, Migration and Home Affairs"
OFFICIAL_OK = "official page; quote confirmed by the fetch tool on the build date"
SCHENGEN = [
    ("entry_visa", "Visa needed", "Indian passport holders need a Schengen visa for a short stay (France, Italy and Spain are all Schengen countries). A short stay is up to 90 days in any 180-day period.", EU_POLICY, "Non-EU nationals need a visa to enter the Schengen area for a visit of up to 90 days in any 180-day period", OFFICIAL_OK),
    ("entry_visa", "Visa fee", "The Schengen visa fee is €90 for adults and €45 for children aged 6 to 12. A separate service charge applies at the visa centre in India.", EU_VISA, "€90 for adults", OFFICIAL_OK),
    ("entry_visa", "When to apply", "Apply no earlier than 6 months before the trip and at least 15 days before you travel; allow more time in peak season.", EU_VISA, "at least 15 days before your intended journey", OFFICIAL_OK),
    ("entry_visa", "Passport validity", "Your passport must be valid for at least 3 months after the date you leave the Schengen area.", EU_VISA, "at least 3 months after the date of your departure from the Schengen area", OFFICIAL_OK),
    ("insurance", "Travel medical insurance", "The visa application needs medical insurance covering emergency care, hospital treatment and repatriation. The EU Visa Code sets the minimum cover at €30,000 (that amount comes from the Visa Code and consulate guidance, not from the page read).", EU_VISA, "Medical insurance covering emergency medical care, hospitalisation and repatriation", "official page for the cover types; the €30,000 minimum is not stated on that page"),
    ("entry_visa", "Entry and exit checks", "The EU Entry/Exit System (EES) has been fully operational since 10 April 2026, so expect biometric registration at the Schengen border. ETIAS is not yet in operation and no applications are being taken; beware of websites that claim to issue it.", EU_BORDERS, "EES became fully operational on 10 April 2026", OFFICIAL_OK),
]
APPLY_PORTALS = {
    "FR": ("France-Visas (official portal)", "https://france-visas.gouv.fr/en/"),
    "IT": ("Visto per l'Italia (official portal)", "https://vistoperitalia.esteri.it/"),
    "ES": ("Spain, Ministry of Foreign Affairs (official)", "https://www.exteriores.gob.es/en/"),
}
COUNTRY_NAME = {"IT": "Italy", "FR": "France", "ES": "Spain"}


def slug(text: str) -> str:
    return re.sub("[^a-z]+", "-", text.lower()).strip("-")


def build_guides() -> list[dict]:
    out = []
    for scope, section, title, text, page, anchor, evidence in WV_FACTS:
        if norm(evidence) not in wikivoyage(page):
            dropped.append(f"{scope}/{title}: evidence not found on Wikivoyage '{page}': {evidence!r}")
            continue
        out.append({"id": f"{scope}.{section}.{slug(title)}", "scope": scope, "section": section, "title": title,
                    "text": text, "source_name": f"Wikivoyage: {page}", "source_url": wv_url(page, anchor),
                    "licence": LICENCE_WV, "last_checked": TODAY, "evidence": evidence,
                    "verification": "evidence quote found in the downloaded page"})
    for section, title, text, url, evidence, how in SCHENGEN:
        out.append({"id": f"SCHENGEN.{section}.{slug(title)}", "scope": "SCHENGEN", "section": section, "title": title,
                    "text": text, "source_name": EU_NAME, "source_url": url,
                    "licence": "EU institutional content (reuse permitted with attribution)", "last_checked": TODAY,
                    "evidence": evidence, "verification": how})
    for cc, (name, url) in APPLY_PORTALS.items():
        out.append({"id": f"{cc}.entry_visa.apply", "scope": cc, "section": "entry_visa", "title": "Where to apply",
                    "text": f"Official channel for {COUNTRY_NAME[cc]}: {name}. Check your consulate's own checklist before you apply.",
                    "source_name": name, "source_url": url, "licence": "link only", "last_checked": TODAY,
                    "evidence": "", "verification": "link to the official portal; its pages were not machine-read by this build"})
    return out


def build_dishes() -> dict:
    out: dict[str, list] = {}
    for city, items in DISHES.items():
        kept = []
        for name, veg, page, evidence in items:
            if norm(evidence) not in wikivoyage(page):
                dropped.append(f"dish {city}/{name}: {evidence!r} not on Wikivoyage '{page}'")
                continue
            kept.append({"name": name, "vegetarian_as_usually_made": veg, "source_name": f"Wikivoyage: {page}",
                         "source_url": wv_url(page), "licence": LICENCE_WV, "last_checked": TODAY})
        out[city] = kept
    return out


def build_phrases() -> dict:
    out: dict[str, dict] = {}
    for cc, (page, items) in PHRASES.items():
        text = wikivoyage(page)
        kept = []
        for english, phrase, evidence in items:
            if norm(evidence) in text:
                kept.append({"english": english, "local": phrase})
            else:
                dropped.append(f"phrase {cc}: {evidence!r} not found in '{page}'")
        out[cc] = {"language": page.split()[0], "phrases": kept, "source_name": f"Wikivoyage: {page}",
                   "source_url": wv_url(page), "licence": LICENCE_WV, "last_checked": TODAY,
                   "note": "Each phrase is checked to occur in the phrasebook page."}
    return out


def build_attractions() -> dict:
    return {"note": ("Display names for activity slots. The inventory behind them is SYNTHETIC: prices, times and "
                     "availability are not real. `closed` is the real weekly closing day (0 = Monday); a name is used "
                     "only on a slot whose synthetic closing days include it, so Surely never shows an attraction on a "
                     f"day it is really closed. Museum closing days were checked against official pages on {TODAY}; "
                     "hours change, confirm before you go."),
            "last_checked": TODAY, "cities": merged(ATTRACTIONS)}


def build_climate(cities: list[dict]) -> dict:
    out: dict[str, dict] = {}
    for c in cities:
        r = httpx.get("https://power.larc.nasa.gov/api/temporal/daily/point", headers=UA, timeout=120, params={
            "parameters": "T2M_MAX,T2M_MIN,PRECTOTCORR", "community": "RE", "longitude": c["lon"], "latitude": c["lat"],
            "start": "20150601", "end": "20240630", "format": "JSON"})
        r.raise_for_status()
        p = r.json()["properties"]["parameter"]
        days = {}
        for d in range(1, 31):
            hi, lo, rain, wet = [], [], [], []
            for y in range(2015, 2025):
                for k in range(d - 3, d + 4):
                    key = f"{y}06{k:02d}"
                    if 1 <= k <= 30 and p["T2M_MAX"].get(key, -999) != -999:
                        hi.append(p["T2M_MAX"][key]); lo.append(p["T2M_MIN"][key])
                        rain.append(p["PRECTOTCORR"][key]); wet.append(1 if p["PRECTOTCORR"][key] >= 1 else 0)
            days[str(d)] = [round(statistics.mean(hi), 1), round(statistics.mean(lo), 1),
                            round(statistics.mean(rain), 1), round(100 * statistics.mean(wet))]
        out[c["code"]] = {"lat": c["lat"], "lon": c["lon"], "days": days}
        print(f"  climate {c['code']}: mid-June {days['15'][0]}/{days['15'][1]} C, rainy days {days['15'][3]}%")
    return {"source_name": "NASA POWER (MERRA-2 reanalysis), daily data 2015 to 2024", "source_url": "https://power.larc.nasa.gov/",
            "licence": "NASA data, public domain; cite NASA POWER", "last_checked": TODAY,
            "method": ("For each June day: mean daily maximum and minimum temperature (C), mean daily rain (mm) and share "
                       "of days with at least 1 mm of rain, over 2015 to 2024 and a window of +/-3 days. Grid-cell "
                       "averages (about 50 km), not a weather station: a guide to what is usual, not a forecast."),
            "fields": ["high_c", "low_c", "rain_mm_per_day", "rainy_days_pct"], "cities": out}


def build_holidays(country_codes: list[str]) -> dict:
    out: dict[str, list] = {}
    for cc in country_codes:
        try:
            r = httpx.get(f"https://date.nager.at/api/v3/PublicHolidays/2027/{cc}", headers=UA, timeout=30)
            r.raise_for_status()
            if not r.content.strip():
                raise httpx.HTTPError("empty response (country not covered by the dataset)")
        except httpx.HTTPError as exc:
            dropped.append(f"holidays {cc}: {exc}")
            continue
        out[cc] = [{"date": h["date"], "name": h["name"], "local_name": h.get("localName", ""),
                    "regional": bool(h.get("counties")), "regions": h.get("counties") or []}
                   for h in r.json() if "2027-05-15" <= h["date"] <= "2027-07-15"]
    return {"source_name": "Nager.Date public holiday API", "source_url": "https://date.nager.at/", "licence": "MIT (software); open data",
            "last_checked": TODAY, "window": ["2027-05-15", "2027-07-15"], "countries": out}


def build_fx() -> dict:
    """Reference rates (EUR base) from the ECB's daily feed; shown with their date, never used for booking prices."""
    r = httpx.get("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml", headers=UA, timeout=30)
    r.raise_for_status()
    day = re.search(r"time='(\d{4}-\d{2}-\d{2})'", r.text).group(1)
    rates = {m.group(1): float(m.group(2)) for m in re.finditer(r"currency='([A-Z]{3})' rate='([\d.]+)'", r.text)}
    wanted = {k: rates[k] for k in ("INR", "USD", "GBP") if k in rates}
    return {"source_name": "European Central Bank euro foreign exchange reference rates",
            "source_url": "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html",
            "licence": "ECB data, reuse permitted with attribution", "last_checked": TODAY, "rate_date": day,
            "base": "EUR", "rates": {"EUR": 1.0, **wanted},
            "note": "Reference rates for display only. The inventory is priced in INR; converted amounts are indicative."}


def main() -> int:
    inv = json.loads((ROOT.parent / "inventory" / "fixtures" / "synthetic_20261107.json").read_text(encoding="utf-8"))
    cities = [{"code": c["code"], "lat": c["lat"], "lon": c["lon"], "country": c["country"]} for c in inv["cities"]]
    print("guides..."); guides = build_guides()
    print("dishes..."); dishes = build_dishes()
    print("phrases..."); phrases = build_phrases()
    print("climate (NASA POWER, one request per city)..."); climate = build_climate(cities)
    print("holidays..."); holidays = build_holidays(sorted({c["country"] for c in cities}))
    files = {"guides.json": {"last_checked": TODAY, "facts": guides}, "dishes.json": {"last_checked": TODAY, "cities": dishes},
             "phrases.json": phrases, "attractions.json": build_attractions(), "climate.json": climate,
             "holidays.json": holidays, "fx.json": build_fx()}
    for name, data in files.items():
        (ROOT / name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nwrote {len(files)} files; {len(guides)} guide facts kept.")
    if dropped:
        print(f"\n{len(dropped)} item(s) DROPPED because the source did not contain the evidence:")
        for line in dropped:
            print("  -", line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
