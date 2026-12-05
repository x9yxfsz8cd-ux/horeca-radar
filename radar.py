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
                             r"bakker|brood|banket|slijter|dranken|wijn|bier|catering|ijs|koffie|thee|bar\b|kantine|"
                             r"eten|food|pizz|traiteur|delicatess", re.I)
NAAM_WOORDEN = re.compile(r"pizz|bakker|bakery|brood|banket|patiss|caf[eé]|coffee|koffie|espresso|bistro|brasserie|restaurant|"
                          r"\bbar\b|lunch|kitchen|keuken|food|eat|grill|burger|sushi|ramen|poke|kebab|shoarma|d[oö]ner|taco|wok|thai|"
                          r"indian|catering|thee|\btea\b|matcha|chai|roaster|branderij|\bijs|gelato|wijn|wine|bier|brouw|slijter|drank|deli|bagel|bowl|snack|friet|frites|"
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
            if not HORECA_WOORDEN.search(titel) or re.search(r"verordening|leges|beleidsregel|omgevingsplan|tijdelijke exploitatievergunning|evenement", titel, re.I):
                continue
            uit.append({"titel": titel, "id": ident, "datum": datum, "url": url})
        n = int((re.findall(r"numberOfRecords>(\d+)<", t) or ["0"])[0])
        start += 100
        if start > n:
            break
    return uit


def adres_uit_titel(t):
    m = re.search(r",\s*([^,]*?\d+[A-Za-z]?(?:[-\s]\d+[A-Za-z]?)?)\s*,?\s*(\d{4}\s?[A-Z]{2})?\s*(?:in )?Utrecht", t)
    if m:
        return (m.group(1) + " " + (m.group(2) or "")).strip()
    m = re.search(r"([A-Z][\w .'-]+? \d+[A-Za-z]?)\s+in Utrecht", t)
    return m.group(1) if m else None


def soort_bekendmaking(t):
    tl = t.lower()
    fase = "verleend" if re.search(r"verleend|afgehandeld|besluit", tl) else ("geweigerd" if "geweigerd" in tl or "ingetrokken" in tl else "aanvraag")
    return fase, (re.findall(r"GU-Z\d{4}-\d+", t) or [None])[0]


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
    sinds = (date.today() - timedelta(days=120 if eerste else 21)).isoformat()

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
        g = geocode(adr + " Utrecht") if adr else None
        if not g:
            continue
        fase, zaak = soort_bekendmaking(b["titel"])
        key = "zaak:" + (zaak or b["id"])
        oud = st["items"].get(key) or {}
        st["items"][key] = {"bron": "Gemeenteblad", "titel": b["titel"], "adres": g[2], "buurt": g[3], "lat": g[0], "lon": g[1],
                            "fase": fase, "datum": b["datum"], "url": b["url"], "eerst": oud.get("eerst", b["datum"])}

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

    if (date.today() - date.fromisoformat(st.get("osm_datum", "2000-01-01"))).days >= 7:
        p = osm_plekken()
        if p is not None:
            log("osm: %d plekken" % len(p))
            st["osm"], st["osm_datum"] = p, date.today().isoformat()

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
