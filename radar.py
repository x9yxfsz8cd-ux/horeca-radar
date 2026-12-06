#!/usr/bin/env python3
"""Horeca-radar Utrecht: nieuwe en veranderende horeca in de hele gemeente Utrecht.

Bronnen (allemaal openbaar):
- Gemeenteblad Utrecht via repository.overheid.nl (SRU): horeca-, Alcoholwet-, terras- en
  exploitatievergunningen, omgevingsvergunningen met horeca.
- Oozo: nieuwe KvK-inschrijvingen per wijk, gefilterd op naam en branche.
- OpenStreetMap (Overpass): bestaande eet- en drinkplekken voor de kaart.
- PDOK Locatieserver: adressen naar coördinaten en buurtnaam.

Gebruik: python3 radar.py      schrijft state.json (geheugen) en docs/data.json (voor de site)
"""
import json, re, os, math, html, time, urllib.request, urllib.parse
from datetime import date, datetime, timedelta, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(BASE, "state.json")
SITE = os.path.join(BASE, "docs", "data.json")
UA = "horeca-radar-utrecht/1.0 (+https://github.com/x9yxfsz8cd-ux/horeca-radar)"
OOZO = ["binnenstad", "noordoost", "oost", "zuid", "zuidwest", "west", "noordwest", "overvecht", "leidsche-rijn", "vleuten-de-meern"]

HORECA_WOORDEN = re.compile(r"horeca|thee|koffiebar|restaurant|caf[eé]\b|lunchroom|eetcaf|bar\b|terras|afhaal|bezorg|pizz|snackbar|"
                            r"cafetaria|bakker|banket|patisserie|slijter|alcoholwet|drank- en horeca|exploitatievergunning|"
                            r"ijssalon|koffie|brasserie|bistro|grillroom|shoarma|sushi|wijnbar|proeflokaal", re.I)
BRANCHE_WOORDEN = re.compile(r"restaurant|caf[eé]|eetgelegenhe|horeca|maaltijd|bezorg|afhaal|cafetaria|snack|lunch|"
                             r"bakker|brood|banket|slijter|dranken|wijn|bier|catering|\bijs|koffie|thee|bar\b|kantine|"
                             r"\beten|food|pizz|traiteur|delicatess", re.I)
NAAM_WOORDEN = re.compile(r"pizz|bakker|bakery|brood|banket|patiss|caf[eé]|coffee|koffie|espresso|bistro|brasserie|restaurant|"
                          r"\bbar\b|lunch|kitchen|keuken|food|\beat\b|brew|\bbake|grill|burger|sushi|ramen|poke|kebab|shoarma|d[oö]ner|taco|wok|thai|"
                          r"indian|catering|thee|\btea\b|matcha|chai|roaster|branderij|\bijs|gelato|wijn|wine|bier|brouwerij|slijter|drank|deli|bagel|bowl|snack|friet|frites|"
                          r"tapas|pasta|trattoria|osteria|noodle|dumpling|bao|chocolat|taart|cake|donut|juice|smoothie", re.I)


def log(*a):
    print("[%s]" % datetime.now().strftime("%H:%M:%S"), *a, flush=True)


def get(url, data=None, tijd=40):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=tijd) as r:
        return r.read().decode("utf-8", "replace")


_GEO = {}
def geocode(q):
    """Alleen adressen binnen de gemeente Utrecht; anders None."""
    if q in _GEO:
        return _GEO[q]
    try:
        u = "https://api.pdok.nl/bzk/locatieserver/search/v3_1/free?rows=1&fl=weergavenaam,centroide_ll,buurtnaam&fq=gemeentenaam:Utrecht&q=" + urllib.parse.quote(q)
        d = json.loads(get(u, tijd=20))["response"]["docs"]
        if d:
            m = re.match(r"POINT\(([\d.]+) ([\d.]+)\)", d[0]["centroide_ll"])
            _GEO[q] = (float(m.group(2)), float(m.group(1)), d[0]["weergavenaam"], d[0].get("buurtnaam", ""))
            return _GEO[q]
    except Exception as e:
        log("  geocode mislukt", q, e)
    _GEO[q] = None
    return None


# ---------- 1. Gemeenteblad ----------
def bekendmakingen(sinds):
    q = ('c.product-area==officielepublicaties AND dt.creator=="Utrecht" AND dt.modified>=%s AND '
         '(cql.textAndIndexes="horeca" OR cql.textAndIndexes="alcoholwet" OR cql.textAndIndexes="terras" OR '
         'cql.textAndIndexes="restaurant" OR cql.textAndIndexes="bakkerij" OR cql.textAndIndexes="slijterij" OR '
         'cql.textAndIndexes="afhaal" OR cql.textAndIndexes="exploitatievergunning")') % sinds
    uit, start = [], 1
    while start < 1000:
        u = "https://repository.overheid.nl/sru?" + urllib.parse.urlencode(
            {"query": q, "maximumRecords": 100, "startRecord": start, "httpAccept": "application/xml"})
        t = get(u, tijd=60)
        for r in re.findall(r"<sru:record>(.*?)</sru:record>", t, re.S):
            titel = html.unescape((re.findall(r"<dcterms:title>(.*?)</dcterms:title>", r, re.S) or [""])[0])
            ident = (re.findall(r"<dcterms:identifier>(.*?)</dcterms:identifier>", r) or [""])[0]
            dt = (re.findall(r"<dt:available>(.*?)</dt:available>|<dcterms:available>(.*?)</dcterms:available>", r) or [("", "")])[0]
            datum = (dt[0] or dt[1] or (re.findall(r"<dcterms:modified>(.*?)</dcterms:modified>", r) or [""])[0])[:10]
            url = (re.findall(r"<gzd:preferredUrl>(.*?)</gzd:preferredUrl>", r) or ["https://zoek.officielebekendmakingen.nl/" + ident])[0]
            if NIET.search(titel):
                continue
            plan = bool(PLAN.search(titel)) and not HORECA_WOORDEN.search(titel)
            if not (HORECA_WOORDEN.search(titel) or plan):
                continue
            uit.append({"titel": titel, "id": ident, "datum": datum, "url": url, "plan": plan})
        n = int((re.findall(r"numberOfRecords>(\d+)<", t) or ["0"])[0])
        start += 100
        if start > n:
            break
    return uit


NIET = re.compile(r"verordening|leges|beleidsregel|beleidsprogramma|mandaat|tijdelijke exploitatievergunning|evenement|bruidsschat|vangnetregeling|"
                  r"aanwijzingsbesluit|omgevingsvisie|grens bebouwde kom|huisvesting|verkeersmaatregel|^eerste wijziging omgevingsplan$|^kennisgeving ontwerp eerste wijziging", re.I)
PLAN = re.compile(r"omgevingsplan|bestemmingsplan|projectbesluit|wijzigingsplan|uitwerkingsplan", re.I)
PLAN_RUIS = re.compile(r"\b(vaststelling|definitief|ontwerp|ontwerpwijziging|kennisgeving|voornemen|besluit|wijziging|wijzigen|omzetting|tam-|tam|"
                       r"omgevingsplan|bestemmingsplan|projectbesluit|herontwikkeling|voormalige|deel|opname|regeling|aanwijzing|monumenten|"
                       r"omgevingsvergunningen?|voor|het|de|van|en|in|op|chw|technisch|bouwen|rijksmonumentenactiviteit\w*)\b", re.I)


def plan_plek(t):
    """Probeer een plannaam ('TAM-omgevingsplan Matserterrein Croeselaan') op de kaart te zetten via straat- of buurtnamen."""
    for deel in re.split(r"[,;:'\u2018\u2019\"()]", t):
        kaal = re.sub(r"\s+", " ", PLAN_RUIS.sub(" ", deel)).strip(" -")
        if len(kaal) < 4:
            continue
        woorden = kaal.split()
        for n in range(min(3, len(woorden)), 0, -1):
            for i in range(len(woorden) - n, -1, -1):
                kandidaat = " ".join(woorden[i:i + n])
                if len(kandidaat) < 5:
                    continue
                for k in dict.fromkeys([kandidaat, re.sub(r"(gevangenis|terrein|kwartier|complex|locatie|gebied|kazerne|kavel|hof)$", "", kandidaat, flags=re.I)]):
                    g = geocode_soort(k, "(weg OR buurt OR wijk)") if len(k) >= 5 else None
                    if g:
                        return g
    return None


def geocode_soort(q, soort):
    key = soort + "|" + q
    if key in _GEO:
        return _GEO[key]
    try:
        u = ("https://api.pdok.nl/bzk/locatieserver/search/v3_1/free?rows=1&fl=weergavenaam,centroide_ll,buurtnaam,type,score&fq=gemeentenaam:Utrecht&fq=type:"
             + urllib.parse.quote(soort) + "&q=" + urllib.parse.quote(q))
        d = json.loads(get(u, tijd=20))["response"]["docs"]
        _GEO[key] = None
        if d and q.lower().split()[0] in d[0]["weergavenaam"].lower():
            m = re.match(r"POINT\(([\d.]+) ([\d.]+)\)", d[0]["centroide_ll"])
            _GEO[key] = (float(m.group(2)), float(m.group(1)), d[0]["weergavenaam"], d[0].get("buurtnaam", "") or d[0]["weergavenaam"].split(",")[0])
    except Exception as e:
        log("  geocode mislukt", q, e)
        _GEO[key] = None
    return _GEO[key]


ADRES = re.compile(r"([A-Z\'][\w\'.-]*(?:\s+[\w\'.-]+){0,5}?\s+\d+[A-Za-z]?(?:\s*(?:-|en)\s*\d+\s*[A-Za-z]{0,2})?)"
                   r"\s*,?\s*(\d{4}\s?[A-Z]{2})?\s*,?\s*(?:te\s+|in\s+)?(Utrecht|Vleuten|De Meern|Haarzuilens)\b")


MIN = re.compile(r"verlag|verwijder|vervall|beperk|niet meer|schrapp|uitsluit|kleiner|minder|verbied|verbod|afbouw", re.I)
PLUS = re.compile(r"toevoeg|mogelijk maken|maakt mogelijk|toegestaan|toestaan|realiser|vestigen|ruimte voor|uitbreid|vergrot|nieuwe horeca|plint", re.I)


def plan_richting(url):
    """Lees het besluit en kijk wat er rond 'horeca' staat: 'minder', 'meer' of 'genoemd'."""
    try:
        t = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", get(url, tijd=40))))
    except Exception:
        return "genoemd", ""
    plus = minus = 0
    zin = ""
    for m in re.finditer(r"horeca", t, re.I):
        stuk = t[max(0, m.start() - 160):m.end() + 160]
        a, b = len(MIN.findall(stuk)), len(PLUS.findall(stuk))
        minus += a; plus += b
        if not zin and (a or b):
            zin = re.sub(r"^\S*\s", "", stuk).strip()
    r = "minder" if minus > plus else ("meer" if plus > minus else "genoemd")
    return r, zin[:260]


def adres_uit_titel(t):
    """'Dorpsstraat 14, 3451BK Vleuten' -> 'Dorpsstraat 14 3451BK Vleuten'. Neemt de laatste adresachtige match."""
    ms = list(ADRES.finditer(t))
    if not ms:
        return None
    m = ms[-1]
    straat = re.sub(r"\s*(?:-|en)\s*\d+\s*[A-Za-z]{0,2}$", "", m.group(1)).strip()
    return " ".join(x for x in (straat, (m.group(2) or "").replace(" ", ""), m.group(3)) if x)


def soort_bekendmaking(t):
    tl = t.lower()
    fase = "verleend" if re.search(r"verleend|afgehandeld|besluit", tl) else ("geweigerd" if "geweigerd" in tl or "ingetrokken" in tl else "aanvraag")
    return fase, (re.findall(r"GU-Z\d{4}-\d+", t) or [None])[0]

SOORT = {"restaurant": "restaurant", "cafe": "café", "fast_food": "snackbar/afhaal", "bar": "bar", "pub": "kroeg",
         "ice_cream": "ijssalon", "biergarten": "biertuin", "bakery": "bakker", "alcohol": "slijter", "pastry": "banketbakker",
         "deli": "delicatessen", "coffee": "koffie", "tea": "thee", "confectionery": "snoep", "wine": "wijn",
         "cheese": "kaas", "chocolate": "chocolade", "beverages": "dranken"}


# ---------- 2. Oozo (KvK) ----------
def oozo_detail(pad):
    d = get("https://www.oozo.nl" + pad)
    time.sleep(0.8)
    tekst = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", d)))
    naam = re.sub(r"<[^>]+>", "", html.unescape((re.findall(r"<h1[^>]*>(.*?)</h1>", d, re.S) or [""])[0])).strip()
    branche = (re.findall(r"actief in de branche ([^.]+)\.", tekst) or [""])[0]
    m = re.search(r"Vestigingsadres (.+?), (\d{4}\s?[A-Z]{2}) Utrecht", tekst)
    return (naam, branche) + ((m.group(1), m.group(2)) if m else ("", ""))


def oozo_nieuw(gezien, wacht):
    """Nieuwe inschrijvingen. Herkenbaar als horeca -> item; anders 60 dagen wachten tot Oozo een branche toont."""
    uit = []
    for wijk in OOZO:
        try:
            t = get("https://www.oozo.nl/bedrijven/utrecht/" + wijk)
        except Exception as e:
            log("  oozo", wijk, "mislukt:", e)
            continue
        for pad, oid in list(dict.fromkeys(re.findall(r'href="(/bedrijven/utrecht/[^"]+/(\d{6,})/[^"]+)"', t)))[:60]:
            if "oozo:" + oid in gezien:
                continue
            gezien["oozo:" + oid] = date.today().isoformat()
            try:
                naam, branche, adres, pc = oozo_detail(pad)
            except Exception:
                continue
            g = geocode((adres + " " + pc).strip()) if (adres or pc) else None
            if not g:
                continue
            o = {"naam": naam, "branche": branche, "adres": g[2], "url": "https://www.oozo.nl" + pad, "oid": oid,
                 "lat": g[0], "lon": g[1], "buurt": g[3], "eerst": date.today().isoformat(), "pad": pad}
            if BRANCHE_WOORDEN.search(branche) or NAAM_WOORDEN.search(naam):
                uit.append(o)
            else:
                wacht[oid] = o
    for oid, o in list(wacht.items()):
        oud = (date.today() - date.fromisoformat(o["eerst"])).days
        if oud > 60:
            del wacht[oid]
            continue
        if oud == 0 or oud % 7:
            continue
        try:
            naam, branche, _, _ = oozo_detail(o["pad"])
        except Exception:
            continue
        if branche:
            del wacht[oid]
            if BRANCHE_WOORDEN.search(branche):
                o["branche"] = branche
                uit.append(o)
    return uit


# ---------- 3. OpenStreetMap ----------
def osm_plekken():
    q = ('[out:json][timeout:120];area["name"="Utrecht"]["boundary"="administrative"]["admin_level"="8"]->.u;('
         'nwr(area.u)["amenity"~"^(restaurant|cafe|fast_food|bar|pub|ice_cream|biergarten)$"];'
         'nwr(area.u)["shop"~"^(bakery|alcohol|pastry|deli|coffee|tea|confectionery|wine|cheese|chocolate|beverages)$"];);out center tags;')
    for host in ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"):
        try:
            d = json.loads(get(host, data=urllib.parse.urlencode({"data": q}).encode(), tijd=180))
            uit = {}
            for e in d["elements"]:
                tg = e.get("tags", {})
                lat = e.get("lat") or e.get("center", {}).get("lat")
                lon = e.get("lon") or e.get("center", {}).get("lon")
                if lat and tg.get("name"):
                    uit["osm:%s%d" % (e["type"][0], e["id"])] = {"n": tg["name"], "s": tg.get("amenity") or tg.get("shop"),
                        "a": (tg.get("addr:street", "") + " " + tg.get("addr:housenumber", "")).strip(), "lat": round(lat, 6), "lon": round(lon, 6)}
            return uit
        except Exception as e:
            log("  overpass", host, "mislukt:", e)
    return None


def main():
    st = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {}
    eerste = not st
    for k in ("items", "gezien", "osm", "kvk_wacht"):
        st.setdefault(k, {})
    sinds = (date.today() - timedelta(days=120 if eerste else (400 if "--herbekijk" in os.sys.argv else 21))).isoformat()

    try:
        bm = bekendmakingen(sinds)
        log("gemeenteblad: %d horeca-berichten sinds %s" % (len(bm), sinds))
    except Exception as e:
        bm = []
        log("gemeenteblad mislukt:", e)
    for b in bm:
        if b["id"] in st["gezien"]:
            continue
        st["gezien"][b["id"]] = date.today().isoformat()
        adr = adres_uit_titel(b["titel"])
        g = geocode(adr) if adr else None
        if not g and b["plan"]:
            g = plan_plek(b["titel"])
        if not g:
            log("  geen plek voor:", b["titel"][:90])
            continue
        fase, zaak = soort_bekendmaking(b["titel"])
        richting, zin = ("", "")
        if b["plan"]:
            fase = "plan"
            richting, zin = plan_richting(b["url"])
        key = "zaak:" + (zaak or b["id"])
        oud = st["items"].get(key) or {}
        st["items"][key] = {"bron": "Gemeenteblad", "titel": b["titel"], "adres": g[2], "buurt": g[3], "lat": g[0], "lon": g[1],
                            "fase": fase, "datum": b["datum"], "url": b["url"], "eerst": oud.get("eerst", b["datum"])}
        if richting:
            st["items"][key].update(richting=richting, uitleg=zin)

    try:
        oz = oozo_nieuw(st["gezien"], st["kvk_wacht"])
        log("oozo: %d nieuwe horeca-achtige inschrijvingen" % len(oz))
    except Exception as e:
        oz = []
        log("oozo mislukt:", e)
    for o in oz:
        st["items"]["kvk:" + o["oid"]] = {"bron": "KvK (Oozo)", "titel": o["naam"] + ((" · " + o["branche"]) if o["branche"] else ""),
            "adres": o["adres"], "buurt": o.get("buurt", ""), "lat": o["lat"], "lon": o["lon"], "fase": "ingeschreven",
            "datum": date.today().isoformat(), "url": o["url"], "eerst": o["eerst"]}

    if (date.today() - date.fromisoformat(st.get("osm_datum", "2000-01-01"))).days >= 2:
        p = osm_plekken()
        if p is not None:
            log("osm: %d plekken" % len(p))
            # Wat er sinds de vorige keer op de kaart is bijgekomen, is meestal net open.
            # Bij de allereerste keer is alles 'nieuw', dus dan niets melden.
            vorige = st.get("osm") or {}
            if vorige:
                for k, v in p.items():
                    if k in vorige or "osm:" + k in st["items"]:
                        continue
                    soort, nr = k[4], k[5:]
                    st["items"]["osm:" + k] = {"bron": "OpenStreetMap", "titel": v["n"] + " · " + SOORT.get(v["s"], v["s"]),
                        "adres": v["a"] + " Utrecht" if v["a"] else "Utrecht", "buurt": "", "lat": v["lat"], "lon": v["lon"],
                        "fase": "open", "datum": date.today().isoformat(),
                        "url": "https://www.openstreetmap.org/%s/%s" % ({"n": "node", "w": "way", "r": "relation"}[soort], nr),
                        "eerst": date.today().isoformat()}
                    log("  nieuw op de kaart:", v["n"], v["a"])
            st["osm"], st["osm_datum"] = p, date.today().isoformat()

    # Zelf gezien: zaken die nog in geen enkele bron staan (handmatig.json, één regel per zaak)
    try:
        hand = json.load(open(os.path.join(BASE, "handmatig.json"), encoding="utf-8"))
    except FileNotFoundError:
        hand = []
    for h in hand:
        key = "hand:" + re.sub(r"[^a-z0-9]+", "-", h["naam"].lower())
        if key in st["items"]:
            continue
        g = geocode(h["adres"])
        if g:
            st["items"][key] = {"bron": "Zelf gezien", "titel": h["naam"] + (" · " + h["soort"] if h.get("soort") else ""),
                "adres": g[2], "buurt": g[3], "lat": g[0], "lon": g[1], "fase": "open", "datum": h["datum"],
                "url": h.get("url", ""), "eerst": h["datum"]}

    # KvK-treffers die met de strengere woordenlijst geen horeca meer zijn, opruimen
    for k in [k for k, v in st["items"].items() if v.get("bron") == "KvK (Oozo)"]:
        naam, _, branche = st["items"][k]["titel"].partition(" · ")
        if not (BRANCHE_WOORDEN.search(branche) or NAAM_WOORDEN.search(naam)):
            log("  opgeruimd:", naam)
            del st["items"][k]

    # items ouder dan een jaar vallen weg
    grens = (date.today() - timedelta(days=365)).isoformat()
    st["items"] = {k: v for k, v in st["items"].items() if v.get("datum", "") >= grens}
    nu = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=1))).isoformat(timespec="minutes")
    st["bijgewerkt"] = nu
    json.dump(st, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    items = sorted(st["items"].values(), key=lambda v: v.get("datum", ""), reverse=True)
    os.makedirs(os.path.dirname(SITE), exist_ok=True)
    json.dump({"bijgewerkt": nu, "items": items, "plekken": list(st["osm"].values())}, open(SITE, "w", encoding="utf-8"),
              ensure_ascii=False, separators=(",", ":"))
    log("klaar: %d items, %d plekken" % (len(items), len(st["osm"])))


if __name__ == "__main__":
    main()
