/* The cities and ready-made trips on Explore. Every request here was checked against the synthetic inventory: each
   one returns at least one valid trip (hosted/tests/test_places.py runs every request here). A city that cannot be reached
   and left within the same day on its own (New York, Sydney, Cape Town, Kyoto, Antalya) is offered with the city it is
   usually combined with.

   Photos: the eight original cities use the app's own files; the others show the lead photograph of a Wikipedia
   article about the city's best-known sight, loaded in the browser (see usePhoto). */

export type Place = {
  code: string;
  name: string;
  country: string;
  line: string;
  /** what choosing the card asks the planner */
  request: string;
  /** short label for the card's button */
  cta: string;
  /** a local photo in /images/surely, or a Wikipedia article whose lead photo to show */
  photo?: string;
  wiki?: string;
};

const p = (code: string, name: string, country: string, line: string, request: string, cta: string,
  photo: { photo?: string; wiki?: string }): Place => ({ code, name, country, line, request, cta, ...photo });

export const PLACES: Record<string, Place> = {
  BKK: p("BKK", "Bangkok", "Thailand", "Temples, street food and night markets", "Bangkok, 4 nights, 2 adults, ₹1.5 lakh", "Plan 4 nights", { wiki: "Wat_Arun" }),
  HKG: p("HKG", "Hong Kong", "China", "Dim sum, the harbour and the Peak", "Hong Kong, 4 nights, 2 adults, ₹3 lakh", "Plan 4 nights", { wiki: "Victoria_Harbour" }),
  LON: p("LON", "London", "United Kingdom", "Museums, markets and royal history", "London, 5 nights, 2 adults, ₹3.5 lakh", "Plan 5 nights", { wiki: "Tower_Bridge" }),
  MFM: p("MFM", "Macau", "China", "Portuguese lanes, egg tarts and the Cotai Strip", "Macau, 3 nights, 2 adults, ₹2.5 lakh", "Plan 3 nights", { wiki: "Ruins_of_Saint_Paul's" }),
  IST: p("IST", "Istanbul", "Türkiye", "History, food and bazaars", "Istanbul, 5 nights, 2 adults, ₹2.5 lakh", "Plan 5 nights", { photo: "istanbul" }),
  DXB: p("DXB", "Dubai", "UAE", "Shopping, nightlife and the skyline", "Dubai, 4 nights, 2 adults, ₹2.5 lakh", "Plan 4 nights", { photo: "dubai" }),
  AYT: p("AYT", "Antalya", "Türkiye", "Turquoise beaches and Roman ruins", "Istanbul and Antalya, 7 nights, 2 adults, ₹2.5 lakh", "Plan with Istanbul", { wiki: "Kaleiçi" }),
  PAR: p("PAR", "Paris", "France", "Museums, food and architecture", "Paris, 5 nights, 2 adults, ₹2.5 lakh", "Plan 5 nights", { photo: "paris" }),
  KUL: p("KUL", "Kuala Lumpur", "Malaysia", "Street food, malls and the Petronas Towers", "Kuala Lumpur, 4 nights, 2 adults, ₹1.5 lakh", "Plan 4 nights", { wiki: "Petronas_Towers" }),
  ROM: p("ROM", "Rome", "Italy", "History, museums and food", "Rome, 5 nights, 2 adults, ₹2.5 lakh", "Plan 5 nights", { photo: "rome" }),
  FLR: p("FLR", "Florence", "Italy", "Museums, food and cooking classes", "Florence, 4 nights, 2 adults, ₹2.5 lakh", "Plan 4 nights", { photo: "florence" }),
  BCN: p("BCN", "Barcelona", "Spain", "Architecture, beaches and nightlife", "Barcelona, 5 nights, 2 adults, ₹2.5 lakh", "Plan 5 nights", { photo: "barcelona" }),
  AMS: p("AMS", "Amsterdam", "Netherlands", "Museums, canals and nightlife", "Amsterdam, 4 nights, 2 adults, ₹2.5 lakh", "Plan 4 nights", { photo: "amsterdam" }),
  PRG: p("PRG", "Prague", "Czechia", "Old Town, castle and beer halls", "Prague, 4 nights, 2 adults, ₹2.5 lakh", "Plan 4 nights", { wiki: "Charles_Bridge" }),
  VIE: p("VIE", "Vienna", "Austria", "Palaces, coffee houses and museums", "Vienna, 4 nights, 2 adults, ₹2.5 lakh", "Plan 4 nights", { wiki: "Schönbrunn_Palace" }),
  ZRH: p("ZRH", "Zurich", "Switzerland", "Lakes, the Alps and chocolate", "Zurich, 5 nights, 2 adults, ₹3.5 lakh", "Plan 5 nights", { wiki: "Lake_Zurich" }),
  JTR: p("JTR", "Santorini", "Greece", "Caldera sunsets and black-sand beaches", "Santorini, 4 nights, 2 adults, ₹3 lakh", "Plan 4 nights", { wiki: "Oia,_Greece" }),
  TYO: p("TYO", "Tokyo", "Japan", "Food, shopping and neon nights", "Tokyo, 5 nights, 2 adults, ₹3.5 lakh", "Plan 5 nights", { wiki: "Tokyo_Tower" }),
  KYO: p("KYO", "Kyoto", "Japan", "Temples, food and nature", "Tokyo and Kyoto, 7 nights, 2 adults, ₹4 lakh", "Plan with Tokyo", { photo: "kyoto" }),
  SEL: p("SEL", "Seoul", "South Korea", "Palaces, markets and K-culture", "Seoul, 5 nights, 2 adults, ₹3 lakh", "Plan 5 nights", { wiki: "Gyeongbokgung" }),
  SIN: p("SIN", "Singapore", "Singapore", "Hawker food, gardens and the bay", "Singapore, 4 nights, 2 adults, ₹2.5 lakh", "Plan 4 nights", { wiki: "Gardens_by_the_Bay" }),
  HKT: p("HKT", "Phuket", "Thailand", "Beaches, islands and Bangla Road", "Phuket, 5 nights, 2 adults, ₹1.5 lakh", "Plan 5 nights", { wiki: "Phi_Phi_Islands" }),
  DPS: p("DPS", "Bali", "Indonesia", "Beaches, temples and rice terraces", "Bali, 5 nights, 2 adults, ₹2 lakh", "Plan 5 nights", { wiki: "Pura_Ulun_Danu_Bratan" }),
  MLE: p("MLE", "Maldives", "Maldives", "Lagoons, reefs and sandbanks", "Maldives, 4 nights, 2 adults, ₹3 lakh", "Plan 4 nights", { wiki: "Maafushi" }),
  NYC: p("NYC", "New York", "United States", "Museums, Broadway and the skyline", "New York and London, 8 nights, 2 adults, ₹6 lakh", "Plan with London", { wiki: "Brooklyn_Bridge" }),
  SYD: p("SYD", "Sydney", "Australia", "The harbour, beaches and the Blue Mountains", "Singapore and Sydney, 9 nights, 2 adults, ₹5 lakh", "Plan with Singapore", { wiki: "Sydney_Opera_House" }),
  CPT: p("CPT", "Cape Town", "South Africa", "Table Mountain, penguins and wine country", "Dubai and Cape Town, 8 nights, 2 adults, ₹4.5 lakh", "Plan with Dubai", { wiki: "Table_Mountain" }),
};

/** International arrivals, 2025. Source: Euromonitor International, Top 100 City Destinations Index 2025 (press
 *  release, 5 Dec 2025). Mecca is in the ranking but not in this demo's inventory. */
export const MOST_VISITED_2025: { rank: number; name: string; millions: number; code?: string; wiki?: string }[] = [
  { rank: 1, name: "Bangkok", millions: 30.3, code: "BKK" },
  { rank: 2, name: "Hong Kong", millions: 23.2, code: "HKG" },
  { rank: 3, name: "London", millions: 22.7, code: "LON" },
  { rank: 4, name: "Macau", millions: 20.4, code: "MFM" },
  { rank: 5, name: "Istanbul", millions: 19.7, code: "IST" },
  { rank: 6, name: "Dubai", millions: 19.5, code: "DXB" },
  { rank: 7, name: "Mecca", millions: 18.7, wiki: "Masjid_al-Haram" },
  { rank: 8, name: "Antalya", millions: 18.6, code: "AYT" },
  { rank: 9, name: "Paris", millions: 18.3, code: "PAR" },
  { rank: 10, name: "Kuala Lumpur", millions: 17.3, code: "KUL" },
];
export const RANKING_SOURCE = {
  label: "Euromonitor International, Top 100 City Destinations Index 2025",
  url: "https://www.euromonitor.com/newsroom/press-releases/december-2025/euromonitor-international-unveils-worlds-top-100-city-destinations-for-2025",
};

/** Every other city in the inventory, by region. */
export const MORE_CITIES: { region: string; codes: string[] }[] = [
  { region: "Europe", codes: ["ROM", "FLR", "BCN", "AMS", "PRG", "VIE", "ZRH", "JTR"] },
  { region: "Asia and the Pacific", codes: ["TYO", "KYO", "SEL", "SIN", "HKT", "DPS", "MLE", "SYD"] },
  { region: "The Americas and Africa", codes: ["NYC", "CPT"] },
];

export type Trip = { text: string; meta: string; request: string; code: string };

export const EUROPE_TRIPS: Trip[] = [
  { text: "Rome · Florence · Barcelona", meta: "10 nights · 2 adults · ₹4 lakh", code: "FLR",
    request: "Rome, Florence and Barcelona, 10 nights, 2 adults, ₹4 lakh, museums and food" },
  { text: "Paris · Rome", meta: "6 nights · 2 adults · ₹3 lakh", code: "PAR", request: "Paris and Rome, 6 nights, 2 adults, ₹3 lakh" },
  { text: "Rome · Florence", meta: "8 nights · family of 4 · ₹5 lakh", code: "ROM", request: "Rome and Florence, 8 nights, 4 adults, ₹5 lakh" },
  { text: "Paris · Rome · Barcelona · Amsterdam", meta: "12 nights · 2 adults · ₹6 lakh", code: "AMS",
    request: "Paris, Rome, Barcelona and Amsterdam, 12 nights, 2 adults, ₹6 lakh" },
  { text: "Vienna · Prague", meta: "5 nights · 2 adults · ₹2.5 lakh", code: "PRG", request: "Vienna and Prague, 5 nights, 2 adults, ₹2.5 lakh" },
];

export const WORLD_TRIPS: Trip[] = [
  { text: "Bangkok · Phuket", meta: "6 nights · 2 adults · ₹2 lakh", code: "HKT", request: "Bangkok and Phuket, 6 nights, 2 adults, ₹2 lakh" },
  { text: "Tokyo · Kyoto", meta: "7 nights · 2 adults · ₹4 lakh", code: "KYO", request: "Tokyo and Kyoto, 7 nights, 2 adults, ₹4 lakh" },
  { text: "London · Paris", meta: "7 nights · 2 adults · ₹5 lakh", code: "LON", request: "London and Paris, 7 nights, 2 adults, ₹5 lakh" },
  { text: "Maldives", meta: "4 nights · honeymoon · ₹3 lakh", code: "MLE", request: "Maldives, 4 nights, 2 adults, ₹3 lakh, beaches" },
  { text: "Hong Kong · Macau", meta: "5 nights · family of 4 · ₹4 lakh", code: "MFM", request: "Hong Kong and Macau, 5 nights, 4 adults, ₹4 lakh" },
  { text: "Istanbul · Antalya", meta: "7 nights · 2 adults · ₹2.5 lakh", code: "AYT", request: "Istanbul and Antalya, 7 nights, 2 adults, ₹2.5 lakh" },
  { text: "New York · London", meta: "8 nights · 2 adults · ₹6 lakh", code: "NYC", request: "New York and London, 8 nights, 2 adults, ₹6 lakh" },
  { text: "Singapore · Sydney", meta: "9 nights · 2 adults · ₹5 lakh", code: "SYD", request: "Singapore and Sydney, 9 nights, 2 adults, ₹5 lakh" },
  { text: "Dubai · Cape Town", meta: "8 nights · 2 adults · ₹4.5 lakh", code: "CPT", request: "Dubai and Cape Town, 8 nights, 2 adults, ₹4.5 lakh" },
  { text: "Rome · Santorini", meta: "7 nights · 2 adults · ₹4 lakh", code: "JTR", request: "Rome and Santorini, 7 nights, 2 adults, ₹4 lakh" },
];
