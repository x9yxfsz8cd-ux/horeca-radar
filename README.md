# Horeca-radar Utrecht

Een rustige kaart van nieuwe horeca in Utrecht: vergunningsaanvragen uit het Gemeenteblad, nieuwe KvK-inschrijvingen van eet- en drinkzaken, koffie- en theezaken, bakkers, slijterijen en delis, plus alle bestaande plekken uit OpenStreetMap. Trek je eigen cirkel en zie wat er in jouw buurt verandert.

**Site:** https://x9yxfsz8cd-ux.github.io/horeca-radar/

- `radar.py` haalt de openbare bronnen op (Gemeenteblad via repository.overheid.nl, Oozo, OpenStreetMap/Overpass, PDOK Locatieserver) en schrijft `docs/data.json`.
- Een GitHub Action draait dagelijks en commit de nieuwe data.
- De site (`docs/`) is statisch: MapLibre GL met OpenFreeMap-kaarten. Geen cookies, geen tracking; je gekozen cirkel blijft in je eigen browser.

Op je iPhone: open de site in Safari → Deel → Zet op beginscherm.
