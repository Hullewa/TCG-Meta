"""Lädt Turniere von Limitless und schreibt daten.js. Aufruf: python sammeln.py [Anzahl] [Mindestspieler]"""
import calendar, json, sys, time, urllib.request, urllib.error
from pathlib import Path

API = "https://play.limitlesstcg.com/api"
CACHE = Path("cache"); CACHE.mkdir(exist_ok=True)

def get(pfad, cache=True):
    datei = CACHE / (pfad.replace("/", "_").replace("?", "_").replace("&", "_") + ".json")
    if cache and datei.exists():
        return json.loads(datei.read_text("utf-8"))
    for versuch in range(5):
        try:
            req = urllib.request.Request(API + pfad, headers={"User-Agent": "meta-analyse/0.1"})
            with urllib.request.urlopen(req, timeout=30) as r:
                daten = json.load(r)
            datei.write_text(json.dumps(daten), "utf-8")
            time.sleep(1)
            return daten
        except urllib.error.HTTPError as e:
            if e.code != 429: raise
            time.sleep(30 * (versuch + 1))
    raise RuntimeError("Rate-Limit: später erneut starten")

def add(ziel, key, i):
    ziel.setdefault(key, [0, 0, 0])[i] += 1

anzahl = int(sys.argv[1]) if len(sys.argv) > 1 else 40
minimum = int(sys.argv[2]) if len(sys.argv) > 2 else 50
quellen, seite = {}, 1
genutzt = 0
while genutzt < anzahl and seite <= 20:
    liste = get(f"/tournaments?game=PTCG&format=STANDARD&limit=100&page={seite}", cache=False)
    if not liste: break
    seite += 1
    for t in liste:
        if genutzt >= anzahl: break
        if t["players"] < minimum: continue
        if time.time() - calendar.timegm(time.strptime(t["date"][:10], "%Y-%m-%d")) < 3 * 86400: continue  # evtl. noch nicht beendet
        info = get(f"/tournaments/{t['id']}/details")
        if not info.get("decklists"): continue
        standings = get(f"/tournaments/{t['id']}/standings")
        pairings = get(f"/tournaments/{t['id']}/pairings")
        if not pairings: continue
        q = quellen.setdefault("Online" if info.get("isOnline") else "Vor Ort",
                               {"turniere": [], "decks": {}, "karten": {}})
        q["turniere"].append([t["name"], t["date"][:10], t["players"]])
        spieler = {}
        for s in standings:
            if not s.get("deck") or not s.get("decklist"): continue
            deck = s["deck"]["name"]
            karten = {}
            for art in ("pokemon", "trainer", "energy"):
                for k in s["decklist"].get(art) or []:
                    name = k["name"]
                    if art == "pokemon": name += f" ({k.get('set')} {k.get('number')})"
                    karten[name] = karten.get(name, 0) + k["count"]
            spieler[s["player"]] = (deck, karten)
            d = q["decks"].setdefault(deck, {"listen": 0, "gegen": {}})
            d["listen"] += 1
            for name, n in karten.items():
                k = q["karten"].setdefault(name, {}).setdefault(deck, {"listen": 0, "kopien": 0, "gegen": {}})
                k["listen"] += 1; k["kopien"] += n
        for m in pairings:
            a, b, sieger = m.get("player1"), m.get("player2"), str(m.get("winner"))
            if a not in spieler or b not in spieler: continue
            for ich, er in ((a, b), (b, a)):
                deck, karten = spieler[ich]
                gegner = spieler[er][0]
                if sieger == ich: i = 0
                elif sieger == "0": i = 2
                else: i = 1
                add(q["decks"][deck]["gegen"], gegner, i)
                for name in karten:
                    add(q["karten"][name][deck]["gegen"], gegner, i)
        genutzt += 1
        print(f"{genutzt}/{anzahl} {t['name']}")

Path("daten.js").write_text("const DATEN = " + json.dumps(quellen, ensure_ascii=False) + ";", "utf-8")
print("Fertig: index.html im Browser öffnen.")
