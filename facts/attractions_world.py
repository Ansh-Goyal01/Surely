"""Attraction names and map positions for the world cities (added 2026-12-10), and map positions for the original
cities' attractions. Imported by build_facts.py; also merged straight into attractions.json (no network needed).

`closed` is the real weekly closing day (0 = Monday) as published by the operator; most entries here are open every
day. A name is only used on a synthetic activity slot whose closing days include it (see attractions.json note).
`lat`/`lon` are the real location, used to place the pin on the map. Hotels stay at illustrative positions.
"""

from __future__ import annotations


def _wv(title: str) -> str:
    return f"https://en.wikivoyage.org/wiki/{title.replace(' ', '_')}"


def _a(name: str, tag: str, lat: float, lon: float, city: str, closed: list[int] | None = None) -> dict:
    return {"name": name, "tag": tag, "closed": closed or [], "url": _wv(city), "src": f"Wikivoyage: {city}",
            "lat": lat, "lon": lon}


WORLD: dict[str, list[dict]] = {
    "BKK": [
        _a("Yaowarat (Chinatown) street-food walk", "food", 13.7406, 100.5100, "Bangkok"),
        _a("Or Tor Kor market tasting", "food", 13.7987, 100.5488, "Bangkok"),
        _a("Grand Palace and Wat Phra Kaew", "temples", 13.7500, 100.4913, "Bangkok"),
        _a("Wat Pho and the Reclining Buddha", "temples", 13.7465, 100.4930, "Bangkok"),
        _a("Chao Phraya dinner cruise", "nightlife", 13.7235, 100.5148, "Bangkok"),
        _a("Asiatique riverfront night market", "nightlife", 13.7045, 100.5033, "Bangkok"),
        _a("ICONSIAM riverside mall", "shopping", 13.7266, 100.5103, "Bangkok"),
        _a("Siam Paragon and Siam Square", "shopping", 13.7462, 100.5347, "Bangkok"),
    ],
    "HKG": [
        _a("Dim sum at a Central teahouse", "food", 22.2830, 114.1550, "Hong Kong"),
        _a("Temple Street night market food stalls", "food", 22.3060, 114.1700, "Hong Kong"),
        _a("Ladies' Market, Mong Kok", "shopping", 22.3190, 114.1710, "Hong Kong"),
        _a("Harbour City, Tsim Sha Tsui", "shopping", 22.2965, 114.1680, "Hong Kong"),
        _a("Lan Kwai Fong evening", "nightlife", 22.2810, 114.1555, "Hong Kong"),
        _a("Symphony of Lights from the harbour", "nightlife", 22.2935, 114.1717, "Hong Kong"),
        _a("Victoria Peak by the Peak Tram", "nature", 22.2759, 114.1455, "Hong Kong"),
        _a("Dragon's Back trail", "nature", 22.2400, 114.2420, "Hong Kong"),
    ],
    "LON": [
        _a("British Museum", "museums", 51.5194, -0.1270, "London"),
        _a("National Gallery", "museums", 51.5089, -0.1283, "London"),
        _a("Tower of London", "history", 51.5081, -0.0759, "London"),
        _a("Westminster Abbey", "history", 51.4994, -0.1273, "London", closed=[6]),
        _a("Covent Garden market", "shopping", 51.5117, -0.1240, "London"),
        _a("Oxford Street and Liberty", "shopping", 51.5136, -0.1404, "London"),
        _a("Borough Market tasting", "food", 51.5055, -0.0910, "London", closed=[0]),
        _a("Brick Lane and Spitalfields food walk", "food", 51.5205, -0.0716, "London"),
    ],
    "MFM": [
        _a("Ruins of St Paul's and Senado Square", "history", 22.1975, 113.5409, "Macau"),
        _a("A-Ma Temple", "history", 22.1863, 113.5310, "Macau"),
        _a("Guia Fortress and Lighthouse", "history", 22.1966, 113.5496, "Macau"),
        _a("Portuguese egg tarts in Coloane", "food", 22.1180, 113.5600, "Macau"),
        _a("Rua do Cunha snack street, Taipa", "food", 22.1532, 113.5566, "Macau"),
        _a("Macanese lunch in Taipa Village", "food", 22.1545, 113.5570, "Macau"),
        _a("Cotai Strip evening", "nightlife", 22.1440, 113.5640, "Macau"),
        _a("Macau Tower at night", "nightlife", 22.1797, 113.5369, "Macau"),
    ],
    "AYT": [
        _a("Konyaaltı beach afternoon", "beaches", 36.8710, 30.6340, "Antalya"),
        _a("Lara beach afternoon", "beaches", 36.8550, 30.8500, "Antalya"),
        _a("Kemer bay boat trip", "beaches", 36.6000, 30.5600, "Antalya"),
        _a("Kaleiçi old town and Hadrian's Gate", "history", 36.8853, 30.7085, "Antalya"),
        _a("Aspendos Roman theatre", "history", 36.9389, 31.1722, "Antalya"),
        _a("Perge ancient city", "history", 36.9600, 30.8540, "Antalya"),
        _a("Düden waterfalls", "nature", 36.8510, 30.7810, "Antalya"),
        _a("Köprülü Canyon rafting", "nature", 37.1900, 31.1700, "Antalya"),
    ],
    "KUL": [
        _a("Jalan Alor street-food night", "food", 3.1456, 101.7088, "Kuala Lumpur"),
        _a("Kampung Baru Malay breakfast", "food", 3.1650, 101.7040, "Kuala Lumpur"),
        _a("Pavilion Kuala Lumpur", "shopping", 3.1490, 101.7134, "Kuala Lumpur"),
        _a("Central Market (Pasar Seni)", "shopping", 3.1456, 101.6955, "Kuala Lumpur"),
        _a("Petronas Twin Towers skybridge", "architecture", 3.1579, 101.7116, "Kuala Lumpur", closed=[0]),
        _a("Sultan Abdul Samad Building and Merdeka Square", "architecture", 3.1486, 101.6936, "Kuala Lumpur"),
        _a("Batu Caves", "nature", 3.2379, 101.6840, "Kuala Lumpur"),
        _a("KL Forest Eco Park canopy walk", "nature", 3.1520, 101.7040, "Kuala Lumpur"),
    ],
    "TYO": [
        _a("Tsukiji Outer Market tasting", "food", 35.6655, 139.7707, "Tokyo"),
        _a("Omoide Yokocho yakitori evening", "food", 35.6930, 139.6995, "Tokyo"),
        _a("Tokyo National Museum", "museums", 35.7188, 139.7765, "Tokyo", closed=[0]),
        _a("Mori Art Museum", "museums", 35.6604, 139.7292, "Tokyo"),
        _a("Ginza department stores", "shopping", 35.6717, 139.7650, "Tokyo"),
        _a("Harajuku and Takeshita Street", "shopping", 35.6716, 139.7031, "Tokyo"),
        _a("Senso-ji, Asakusa", "temples", 35.7148, 139.7967, "Tokyo"),
        _a("Shibuya Crossing at dusk", "nightlife", 35.6595, 139.7005, "Tokyo"),
    ],
    "SEL": [
        _a("Gwangjang Market tasting", "food", 37.5700, 126.9996, "Seoul"),
        _a("Myeongdong street-food evening", "food", 37.5636, 126.9860, "Seoul"),
        _a("Dongdaemun Design Plaza and markets", "shopping", 37.5665, 127.0092, "Seoul"),
        _a("COEX Mall and Starfield Library", "shopping", 37.5125, 127.0590, "Seoul"),
        _a("Gyeongbokgung Palace", "history", 37.5796, 126.9770, "Seoul", closed=[1]),
        _a("Bukchon Hanok Village", "history", 37.5826, 126.9830, "Seoul"),
        _a("Hongdae evening", "nightlife", 37.5563, 126.9220, "Seoul"),
        _a("N Seoul Tower at night", "nightlife", 37.5512, 126.9882, "Seoul"),
    ],
    "HKT": [
        _a("Patong beach afternoon", "beaches", 7.8961, 98.2964, "Phuket"),
        _a("Kata beach afternoon", "beaches", 7.8200, 98.2980, "Phuket"),
        _a("Freedom Beach by longtail boat", "beaches", 7.8740, 98.2730, "Phuket"),
        _a("Phi Phi islands day trip", "nature", 7.7407, 98.7784, "Phuket"),
        _a("Phang Nga Bay and James Bond Island", "nature", 8.2747, 98.5010, "Phuket"),
        _a("Big Buddha viewpoint", "nature", 7.8278, 98.3128, "Phuket"),
        _a("Bangla Road evening", "nightlife", 7.8938, 98.2990, "Phuket"),
        _a("Simon Cabaret show", "nightlife", 7.8828, 98.2930, "Phuket"),
    ],
    "MLE": [
        _a("Hulhumalé beach afternoon", "beaches", 4.2150, 73.5420, "Maldives"),
        _a("Maafushi island day trip", "beaches", 3.9430, 73.4900, "Maldives"),
        _a("Sandbank picnic, South Malé Atoll", "beaches", 3.9800, 73.4000, "Maldives"),
        _a("Fihalhohi island day trip", "beaches", 3.8800, 73.4300, "Maldives"),
        _a("Banana Reef snorkelling", "nature", 4.2370, 73.5330, "Maldives"),
        _a("Sunset dolphin cruise", "nature", 4.1700, 73.4800, "Maldives"),
        _a("Manta and whale-shark trip, South Ari Atoll", "nature", 3.4800, 72.8300, "Maldives"),
        _a("Seaplane flight over the atolls", "nature", 4.1900, 73.5300, "Maldives"),
    ],
    "NYC": [
        _a("Museum of Modern Art (MoMA)", "museums", 40.7614, -73.9776, "New York City"),
        _a("American Museum of Natural History", "museums", 40.7813, -73.9740, "New York City"),
        _a("Chelsea Market tasting", "food", 40.7424, -74.0061, "New York City"),
        _a("Lower East Side deli and bagel walk", "food", 40.7222, -73.9874, "New York City"),
        _a("Fifth Avenue shopping", "shopping", 40.7580, -73.9765, "New York City"),
        _a("SoHo boutiques", "shopping", 40.7233, -74.0030, "New York City"),
        _a("Brooklyn Bridge walk", "architecture", 40.7061, -73.9969, "New York City"),
        _a("Broadway show", "nightlife", 40.7590, -73.9845, "New York City"),
    ],
    "SYD": [
        _a("Bondi to Coogee coastal walk", "beaches", -33.8915, 151.2767, "Sydney"),
        _a("Manly by ferry", "beaches", -33.7969, 151.2870, "Sydney"),
        _a("Blue Mountains day trip", "nature", -33.7320, 150.3110, "Sydney"),
        _a("Royal Botanic Garden", "nature", -33.8642, 151.2166, "Sydney"),
        _a("The Rocks food walk", "food", -33.8599, 151.2090, "Sydney"),
        _a("Sydney Fish Market tasting", "food", -33.8722, 151.1925, "Sydney"),
        _a("Sydney Opera House tour", "architecture", -33.8568, 151.2153, "Sydney"),
        _a("Harbour Bridge climb", "architecture", -33.8523, 151.2108, "Sydney"),
    ],
    "CPT": [
        _a("Table Mountain by cableway", "nature", -33.9480, 18.4030, "Cape Town"),
        _a("Cape Point and the Boulders penguins", "nature", -34.3570, 18.4970, "Cape Town"),
        _a("Kirstenbosch Botanical Garden", "nature", -33.9875, 18.4327, "Cape Town"),
        _a("Camps Bay beach afternoon", "beaches", -33.9510, 18.3770, "Cape Town"),
        _a("Clifton beaches", "beaches", -33.9380, 18.3770, "Cape Town"),
        _a("Muizenberg surf lesson", "beaches", -34.1080, 18.4700, "Cape Town"),
        _a("V&A Waterfront food market", "food", -33.9036, 18.4207, "Cape Town"),
        _a("Stellenbosch wine tasting", "food", -33.9346, 18.8610, "Cape Town"),
    ],
    "ZRH": [
        _a("Jungfraujoch day trip", "nature", 46.5475, 7.9853, "Zurich"),
        _a("Mount Rigi by cogwheel train", "nature", 47.0567, 8.4853, "Zurich"),
        _a("Lake Zurich cruise", "nature", 47.3667, 8.5430, "Zurich"),
        _a("Old Town and the Grossmünster", "architecture", 47.3700, 8.5440, "Zurich"),
        _a("Lucerne and the Chapel Bridge", "architecture", 47.0516, 8.3075, "Zurich"),
        _a("Fraumünster and its Chagall windows", "architecture", 47.3697, 8.5413, "Zurich"),
        _a("Swiss cheese fondue evening", "food", 47.3720, 8.5430, "Zurich"),
        _a("Lindt Home of Chocolate, Kilchberg", "food", 47.3170, 8.5530, "Zurich"),
    ],
    "JTR": [
        _a("Red Beach, Akrotiri", "beaches", 36.3489, 25.3940, "Santorini"),
        _a("Perissa black-sand beach", "beaches", 36.3540, 25.4770, "Santorini"),
        _a("Kamari beach afternoon", "beaches", 36.3780, 25.4820, "Santorini"),
        _a("Caldera sailing cruise", "nature", 36.4200, 25.4000, "Santorini"),
        _a("Fira to Oia caldera hike", "nature", 36.4330, 25.4140, "Santorini"),
        _a("Oia sunset", "nature", 36.4618, 25.3753, "Santorini"),
        _a("Santorini winery tasting", "food", 36.3950, 25.4580, "Santorini"),
        _a("Ammoudi Bay seafood lunch", "food", 36.4590, 25.3720, "Santorini"),
    ],
}

# real positions of the original cities' attractions, by name
COORDS: dict[str, tuple[float, float]] = {
    "Galleria Borghese": (41.9142, 12.4922), "Capitoline Museums": (41.8930, 12.4828),
    "Colosseum and Roman Forum visit": (41.8902, 12.4922), "Palatine Hill walk": (41.8892, 12.4875),
    "Trastevere food walk": (41.8897, 12.4700), "Testaccio market tasting": (41.8770, 12.4760),
    "Pantheon and Piazza Navona walk": (41.8986, 12.4769), "St Peter's Basilica visit": (41.9022, 12.4539),
    "Uffizi Gallery": (43.7678, 11.2553), "Galleria dell'Accademia": (43.7768, 11.2586),
    "Central Market food tour": (43.7764, 11.2534), "Oltrarno artisan lunch": (43.7660, 11.2480),
    "Duomo and Brunelleschi's Dome": (43.7731, 11.2560), "Ponte Vecchio and Oltrarno walk": (43.7680, 11.2531),
    "Tuscan cooking class": (43.7700, 11.2650), "Handmade pasta class": (43.7740, 11.2490),
    "Musée d'Orsay": (48.8600, 2.3266), "Musée Rodin": (48.8553, 2.3159), "Le Marais food walk": (48.8575, 2.3620),
    "Saint-Germain pastry tasting": (48.8530, 2.3330), "Notre-Dame and Île de la Cité walk": (48.8530, 2.3499),
    "Eiffel Tower visit": (48.8584, 2.2945), "Galeries Lafayette Haussmann visit": (48.8738, 2.3320),
    "Rue Montorgueil shopping stroll": (48.8650, 2.3470),
    "Sagrada Família visit": (41.4036, 2.1744), "Casa Batlló visit": (41.3917, 2.1649),
    "La Boqueria market tapas tour": (41.3818, 2.1716), "El Born tapas walk": (41.3850, 2.1830),
    "Barceloneta beach afternoon": (41.3780, 2.1925), "Bogatell beach afternoon": (41.3945, 2.2075),
    "Flamenco show": (41.3800, 2.1740), "Paella cooking class": (41.3830, 2.1800),
}


def merged(original: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """The original cities with real positions added, then the world cities."""
    out = {city: [a | ({"lat": COORDS[a["name"]][0], "lon": COORDS[a["name"]][1]} if a["name"] in COORDS else {})
                  for a in acts] for city, acts in original.items()}
    return out | WORLD


if __name__ == "__main__":  # merge into attractions.json without rebuilding the rest of the facts store
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parent / "attractions.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    original = {c: [{k: v for k, v in a.items() if k not in ("lat", "lon")} for a in acts]
                for c, acts in doc["cities"].items() if c not in WORLD}
    doc["cities"] = merged(original)
    doc["world_note"] = ("World-city names (BKK, HKG, LON, MFM, AYT, KUL, TYO, SEL, HKT, MLE, NYC, SYD, CPT, ZRH, JTR) "
                         "added 2026-12-10 from Wikivoyage city guides; closing days are the operators' published "
                         "weekly closures. `lat`/`lon` are real positions, used only to draw map pins.")
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {path.name}: {sum(len(v) for v in doc['cities'].values())} attractions in {len(doc['cities'])} cities")
