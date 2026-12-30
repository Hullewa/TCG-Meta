"""Lädt Turniere von Limitless und schreibt daten.js. Aufruf: python sammeln.py [Anzahl] [Mindestspieler]"""
import calendar, html, json, re, sys, time, urllib.request, urllib.error
from pathlib import Path
from html.parser import HTMLParser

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

def merken(name, neu):
    """Dauerhafte Liste aller je erfassten Turniere (id -> Angaben)."""
    datei = CACHE / f"liste_{name}.json"
    alle = json.loads(datei.read_text("utf-8")) if datei.exists() else {}
    alle.update(neu)
    datei.write_text(json.dumps(alle), "utf-8")
    return alle

def add(ziel, key, i):
    ziel.setdefault(key, [0, 0, 0])[i] += 1

def plaetze_auffuellen(standings):
    """Ausgestiegene Spieler (Drop) haben bei Limitless keinen Platz: hinter dem letzten Platz weiterzählen,
    sortiert nach Punkten, weniger Niederlagen und späterem Ausstieg."""
    def rang(x):
        r = x.get("record") or {}
        return (-(3 * r.get("wins", 0) + r.get("ties", 0)), r.get("losses", 0), -(x.get("drop") or 0), str(x.get("player")))
    letzter = max((x["placing"] for x in standings if x.get("placing")), default=0)
    for platz, x in enumerate(sorted((x for x in standings if not x.get("placing")), key=rang), letzter + 1):
        x["placing"] = platz

def verarbeite(q, standings, pairings, plaetze=16):
    plaetze_auffuellen(standings)
    for x in standings:  # Mega Lucario Z / Mega Absol Z sind eigene Decks
        d, l = x.get("deck"), x.get("decklist")
        if not d or not l: continue
        namen = [k["name"] for k in l.get("pokemon") or []]
        for mon in ("Lucario", "Absol"):
            hat_z = any(f"{mon} Z ex" in n for n in namen)
            normal = any(n == f"Mega {mon} ex" for n in namen)
            if mon in d["name"] and f"{mon} Z" not in d["name"] and hat_z and not normal:
                d = x["deck"] = {**d, "name": d["name"].replace(mon, mon + " Z", 1)}
    for x in standings:  # Metagross + Mega Stalobor ist ein eigenes Deck
        d, l = x.get("deck"), x.get("decklist")
        if not d or not l: continue
        n = " ".join(k["name"] for k in l.get("pokemon") or [])
        if "Mega Excadrill" in n and "Metagross" in n:
            x["deck"] = {**d, "name": "Mega Excadrill Metagross"}
    for x in standings:  # Katapuldra in feste Varianten aufteilen
        d, l = x.get("deck"), x.get("decklist")
        if not d or not l or "Dragapult" not in d["name"]: continue
        pk = " | ".join(k["name"] for k in l.get("pokemon") or [])
        if "Blaziken ex" in pk: name = "Dragapult Blaziken"
        elif "Dusknoir" in pk: name = "Dragapult Dusknoir"
        elif "Dudunsparce ex" in pk: name = "Dragapult Dudunsparce ex"
        elif any(k["name"] == "Crushing Hammer" for k in l.get("trainer") or []): name = "Dragapult Hammer"
        else: name = "Dragapult"
        x["deck"] = {**d, "name": name}
    for x in standings:  # Honchkrow-Listen (auch aus "Other") zusammenlegen
        d, l = x.get("deck"), x.get("decklist")
        if d and l and any("Honchkrow" in k["name"] for k in l.get("pokemon") or []):
            x["deck"] = {**d, "name": "Team Rocket Honchkrow"}
    for x in standings:  # Zuordnung nach Listeninhalt
        d, l = x.get("deck"), x.get("decklist")
        if not d or not l: continue
        name, pk = d["name"], " | ".join(k["name"] for k in l.get("pokemon") or [])
        low = name.lower()
        if "kangaskhan" in low and "talonflame" in low and "Dusknoir" in pk:
            x["deck"] = {**d, "name": "Dusknoir Talonflame"}
        elif "ogerpon" in low and "meowth" in low and not any(w in pk for w in ("Meganium", "Mega Venusaur", "Hydrapple")):
            x["deck"] = {**d, "name": "Basic Box"}
    for x in standings:  # Riffex nach Partner trennen
        d, l = x.get("deck"), x.get("decklist")
        if d and l and "Toxtricity" in d["name"]:
            n = " ".join(k["name"] for k in l.get("pokemon") or [])
            partner = "Absol" if "Absol" in n else "Sharpedo" if "Sharpedo" in n else None
            if partner: x["deck"] = {**d, "name": "Toxtricity Mega " + partner}
    top = []
    for s in sorted(standings, key=lambda x: x.get("placing") or 10**6):
        if len(top) == plaetze: break
        if not s.get("deck") or not s.get("decklist"): continue
        liste = []
        for art in ("pokemon", "trainer", "energy"):
            for k in s["decklist"].get(art) or []:
                name = f"{k['name']} ({k.get('set')} {k.get('number')})" if art == "pokemon" else k["name"]
                liste.append([k["count"], name])
        rec = s.get("record") or {}
        top.append([s.get("placing"), s.get("name") or s["player"], [rec.get("wins", 0), rec.get("losses", 0), rec.get("ties", 0)], s["deck"]["name"], liste])
    q["turniere"][-1].append(top)
    # Kennzahlen je Turnier für Trends: Deck -> [Listen,S,N,U], Karte -> Deck -> [Listen,S,N,U]
    stat = {"d": {}, "k": {}}
    for x in standings:
        if not x.get("deck") or not x.get("decklist"): continue
        deck, rec = x["deck"]["name"], x.get("record") or {}
        werte = [1, rec.get("wins", 0), rec.get("losses", 0), rec.get("ties", 0)]
        namen = {f"{k['name']} ({k.get('set')} {k.get('number')})" if art == "pokemon" else k["name"]
                 for art in ("pokemon", "trainer", "energy") for k in x["decklist"].get(art) or []}
        for ziel in [stat["d"]] + [stat["k"].setdefault(n, {}) for n in namen]:
            ziel[deck] = [i + j for i, j in zip(ziel.get(deck, [0, 0, 0, 0]), werte)]
    q["turniere"][-1].append(stat)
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
                q.setdefault("bilder", {})[name] = [art, k.get("set"), k.get("number")]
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

anzahl = int(sys.argv[1]) if len(sys.argv) > 1 else 40
minimum = int(sys.argv[2]) if len(sys.argv) > 2 else 50
quellen, seite = {}, 1
genutzt = 0
fertig = {}
while genutzt < anzahl and seite <= 20:
    liste = get(f"/tournaments?game=PTCG&format=STANDARD&limit=100&page={seite}", cache=False)
    if not liste: break
    seite += 1
    for t in liste:
        if genutzt >= anzahl: break
        if t["players"] < minimum: continue
        if t.get("format") != "STANDARD": continue  # ausschließlich Standard
        alter = time.time() - calendar.timegm(time.strptime(t["date"][:19], "%Y-%m-%dT%H:%M:%S"))
        if alter < 10 * 3600: continue  # läuft vermutlich noch
        frisch = alter < 3 * 86400  # junge Turniere bei jedem Lauf neu laden
        info = get(f"/tournaments/{t['id']}/details", cache=not frisch)
        if not info.get("decklists"): continue
        standings = get(f"/tournaments/{t['id']}/standings", cache=not frisch)
        pairings = get(f"/tournaments/{t['id']}/pairings", cache=not frisch)
        if not any(x.get("placing") == 1 for x in standings):  # gespeicherter Stand war noch nicht fertig
            standings, pairings = get(f"/tournaments/{t['id']}/standings", cache=False), get(f"/tournaments/{t['id']}/pairings", cache=False)
        if not pairings: continue
        q = quellen.setdefault("Online" if info.get("isOnline") else "Vor Ort",
                               {"turniere": [], "decks": {}, "karten": {}})
        q["turniere"].append([t["name"], t["date"][:10], t["players"]])
        verarbeite(q, standings, pairings, 48)
        genutzt += 1
        fertig[t["id"]] = t
        print(f"{genutzt}/{anzahl} {t['name']}")

for tid, t in merken("online", fertig).items():  # ältere Turniere aus dem Archiv
    if tid in fertig: continue
    try:
        info = get(f"/tournaments/{tid}/details")
        standings, pairings = get(f"/tournaments/{tid}/standings"), get(f"/tournaments/{tid}/pairings")
        if not any(x.get("placing") == 1 for x in standings):
            standings, pairings = get(f"/tournaments/{tid}/standings", cache=False), get(f"/tournaments/{tid}/pairings", cache=False)
        q = quellen.setdefault("Online" if info.get("isOnline") else "Vor Ort", {"turniere": [], "decks": {}, "karten": {}})
        q["turniere"].append([t["name"], t["date"][:10], t["players"]])
        verarbeite(q, standings, pairings, 48)
    except Exception as e:
        print("Archiv übersprungen:", tid, e)

# City Leagues (Japan): öffentliche Seiten von limitlesstcg.com, bewusst langsam abgerufen
CITY_TAGE, CITY_PLAETZE = 61, 8

NACHLADEN_TAGE, NACHLADEN_PAUSE = 4, 11 * 3600
gueltig_ab = 0  # Seiten des aktuellen Turniers, die vor diesem Zeitpunkt gespeichert wurden, gelten als vorläufig

def turnier_vom(tag):
    """Junge Turniere bis einige Tage nach dem Start neu laden, weil Ergebnisse nachgetragen werden."""
    global gueltig_ab
    gueltig_ab = calendar.timegm(time.strptime(tag, "%Y-%m-%d")) + NACHLADEN_TAGE * 86400 if tag else 0

def seite_laden(url, cache=True):
    datei = CACHE / ("html_" + re.sub(r"\W+", "_", url) + ".html")
    if cache and datei.exists():
        stand = datei.stat().st_mtime
        if "/decks/list/" in url or stand >= gueltig_ab or time.time() - stand < NACHLADEN_PAUSE:
            return datei.read_text("utf-8")
    req = urllib.request.Request(url, headers={"User-Agent": "meta-analyse/0.2 (privates Analyseprojekt)"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            text = r.read().decode("utf-8")
    except Exception as e:
        if not cache or not datei.exists(): raise
        print("Neuladen fehlgeschlagen, nutze gespeicherten Stand:", url, e)
        return datei.read_text("utf-8")
    datei.write_text(text, "utf-8")
    time.sleep(2)
    return text

class Decklisten(HTMLParser):
    """Liest Links auf /cards/SET/NR mit Text 'Anzahl Name' und die Überschriften Pokémon/Trainer/Energy."""
    def __init__(self):
        super().__init__()
        self.art, self.link, self.text = None, None, []
        self.liste = {"pokemon": [], "trainer": [], "energy": []}
    def handle_starttag(self, tag, attrs):
        m = tag == "a" and re.search(r"/cards/(?:jp/)?([A-Za-z0-9-]+)/(\w+)(?:\?.*)?$", dict(attrs).get("href") or "")
        if m: self.link, self.text = m.groups(), []
    def handle_data(self, data):
        kopf = re.match(r"\s*(Pok.mon|Trainer|Energy)\s*\(\d+\)", data)
        if kopf: self.art = {"T": "trainer", "E": "energy"}.get(kopf[1][0], "pokemon")
        if self.link: self.text.append(data.strip())
    def handle_endtag(self, tag):
        if tag != "a" or not self.link: return
        m = re.match(r"(\d+)\s+(.+)", " ".join(x for x in self.text if x))
        if m and self.art:
            self.liste[self.art].append({"count": int(m[1]), "name": m[2], "set": self.link[0], "number": self.link[1]})
        self.link = None

JP_SM = "https://limitlesstcg.nyc3.cdn.digitaloceanspaces.com/tpc/{0}/{0}_{1}_R_JP_SM.png"

def jp_karte(code, nr):
    """Englische Übersetzung einer japanischen Karte."""
    t = seite_laden(f"https://limitlesstcg.com/cards/jp/{code}/{nr}?translate=en")
    titel = html.unescape(re.search(r"<title>(.*?)</title>", t, re.S)[1])
    name = re.split(r"\s+[–|•-]\s+|\s+\(", titel.strip())[0]
    rein = re.sub("<.*?>", " ", t)
    art = "trainer" if re.search(r"Trainer\s*-", rein) else "energy" if re.search(r"Energy\s*-", rein) else "pokemon"
    return name, art

def jp_neu():
    """Alle Karten japanischer Sets der letzten 75 Tage (bei uns noch nicht erschienen)."""
    basis = "https://limitlesstcg.com/cards/jp"
    codes = list(dict.fromkeys(re.findall(r'/cards/jp/([A-Za-z0-9-]+)(?:\?[^"/]*)?"', seite_laden(basis, cache=False))))
    q = quellen.setdefault("City League JP", {"turniere": [], "decks": {}, "karten": {}})
    for code in [c for c in dict.fromkeys(["M7"] + codes[:6]) if c not in ("M6", "MG")]:  # M7 fest, neuere Sets werden erkannt
        try:
            seite = seite_laden(f"{basis}/{code}?translate=en", cache=False)
            d = re.search(r"(\d+)(?:st|nd|rd|th) (\w+) (\d{4})", seite)
            if not d or time.time() - time.mktime(time.strptime(" ".join(d.groups()), "%d %B %Y")) > 75 * 86400: continue
            for nr in dict.fromkeys(re.findall(rf"/cards/jp/{code}/(\d+)", seite)):
                try:
                    name, art = jp_karte(code, nr)
                except Exception as e:
                    print("JP-Karte übersprungen:", code, nr, e)
                    continue
                key = f"{name} ({code} {nr})" if art == "pokemon" else name
                if key in q.setdefault("bilder", {}): continue
                q["bilder"][key] = [art, code, nr]
                q["karten"].setdefault(key, {})
                q.setdefault("img", {})[key] = JP_SM.format(code, nr)
            print("Japanisches Set:", code, sum(b[1] == code for b in q.get("bilder", {}).values()), "Karten")
        except Exception as e:
            print("JP-Set übersprungen:", code, e)

def icons(t):
    a = [re.search(r'alt="([^"]+)"', i) for i in re.findall(r"<img[^>]*>", t) if "/pokemon/" in i]
    namen = [re.sub(r"^(.+?)-mega(-[xyz])?$", r"mega-\1\2", i[1].lower()) for i in a if i]
    return " ".join(namen).replace("-", " ").title()

def city_leagues():
    basis = "https://limitlesstcg.com"
    grenze = time.strftime("%Y-%m-%d", time.gmtime(time.time() - CITY_TAGE * 86400))
    ids, tage = [], {}
    for nr in range(1, 61):
        uebersicht = seite_laden(f"{basis}/tournaments/jp?page={nr}", cache=False)
        aktuell = []
        for zeile in re.findall(r"<tr.*?</tr>", uebersicht, re.S):
            tid = re.search(r"/tournaments/jp/(\d+)", zeile)
            d = re.search(r"\b(\d{1,2} [A-Z][a-z]{2} \d{2})\b", re.sub("<.*?>", " ", zeile))
            if tid and d and time.strftime("%Y-%m-%d", time.strptime(d[1], "%d %b %y")) >= grenze:
                aktuell.append(tid[1])
                tage[tid[1]] = time.strftime("%Y-%m-%d", time.strptime(d[1], "%d %b %y"))
        if not aktuell: break
        ids += [i for i in aktuell if i not in ids]
    ids = sorted(merken("city", {i: 1 for i in ids}), key=int, reverse=True)
    print("City Leagues gesamt:", len(ids))
    for tid in ids:
      try:
        turnier_vom(tage.get(tid))
        text = seite_laden(f"{basis}/tournaments/jp/{tid}")
        titel = re.search(r"<title>(.*?)\s*[–|-]\s*Limitless", text, re.S)
        standings = []
        for zeile in re.findall(r"<tr.*?</tr>", text, re.S):
            liste = re.search(r"/decks/list/jp/(\d+)", zeile)
            platz = re.search(r"<td[^>]*>\s*(\d+)", zeile)
            if not liste or not platz or int(platz[1]) > CITY_PLAETZE: continue
            spieler = re.search(r"/players/jp/\d+[^>]*>(.*?)</a>", zeile, re.S)
            deck = icons(zeile) or " ".join(re.findall(r'alt="([^"]+)"', zeile)).replace("-", " ").title() or "Andere"
            p = Decklisten()
            p.feed(seite_laden(f"{basis}/decks/list/jp/{liste[1]}"))
            if not p.liste["pokemon"]: continue
            name = html.unescape(re.sub("<.*?>", "", spieler[1])).strip() if spieler else "?"
            standings.append({"player": liste[1] + platz[1], "name": name, "placing": int(platz[1]),
                              "deck": {"name": deck}, "decklist": p.liste})
        if not standings: continue
        datum = re.search(r"(\d+)(?:st|nd|rd|th) (\w+) (\d{4})", text)
        tag = time.strftime("%Y-%m-%d", time.strptime(" ".join(datum.groups()), "%d %B %Y")) if datum else "?"
        q = quellen.setdefault("City League", {"turniere": [], "decks": {}, "karten": {}})
        q["turniere"].append([html.unescape(titel[1]).strip() if titel else "City League " + tid, tag, len(standings)])
        verarbeite(q, standings, [])
        # Variante nur mit Sets, die schon in den Online-Listen (internationale Karten) vorkommen
        bekannt = {b[1] for b in quellen.get("Online", {}).get("bilder", {}).values()} | {"M6", "MG"}
        hier = [x for x in standings if all(k["set"] in bekannt for l in x["decklist"].values() for k in l)]
        neu = [x for x in standings if x not in hier] if bekannt else []
        q3 = quellen.setdefault("City League JP", {"turniere": [], "decks": {}, "karten": {}})
        if neu:
            q3["turniere"].append([q["turniere"][-1][0], tag, len(neu)])
            verarbeite(q3, neu, [])
        if hier:
            q2 = quellen.setdefault("City League DE", {"turniere": [], "decks": {}, "karten": {}})
            q2["turniere"].append([q["turniere"][-1][0], tag, len(hier)])
            verarbeite(q2, hier, [])
        print("City League", tid, len(standings), "Listen")
      except Exception as e:
        print("Übersprungen:", tid, e)

try:
    city_leagues()
except Exception as e:
    print("City Leagues fehlen:", e)
turnier_vom(None)

# Offizielle Turniere (Regionals, Internationals, Worlds) von limitlesstcg.com, nur Standard, Masters
OFFIZIELL_TAGE, OFFIZIELL_PLAETZE = 61, 16

def labs_teilnehmer(seite, q):
    """Teilnehmerzahl (Masters) aus der Kopfzeile von Limitless Labs."""
    m = re.search(r"labs\.limitlesstcg\.com/(\d+)/standings", seite)
    if not m: return
    text = html.unescape(re.sub("<.*?>", " ", seite_laden(f"https://labs.limitlesstcg.com/{m[1]}/decks")))
    z = re.search(r"(\d[\d.,]*)\s*players", text, re.I)
    if z: q["turniere"][-1][2] = int(re.sub(r"\D", "", z[1]))
    print("Labs", m[1], "Teilnehmer:", z[1] if z else "nicht gefunden")

def labs_matchups(seite, q):
    """Deck-Matchups eines Turniers von Limitless Labs (Anzahl und Winrate je Gegner, nur Masters)."""
    m = re.search(r"labs\.limitlesstcg\.com/(\d+)/standings", seite)
    if not m: return
    basis = f"https://labs.limitlesstcg.com/{m[1]}/decks"
    anzahl = 0
    for slug in sorted(set(re.findall(rf'href="(?:https://labs\.limitlesstcg\.com)?/{m[1]}/decks/([\w-]+)"', seite_laden(basis)))):
        text = seite_laden(f"{basis}/{slug}/matchups")
        ich = icons(text.split("<table")[0]) or slug.replace("-", " ").title()
        for zeile in re.findall(r"<tr.*?</tr>", text, re.S):
            z = re.search(r"(\d+)\s+([\d.]+)\s*%", html.unescape(re.sub("<.*?>", " ", zeile)))
            gegner = icons(zeile)
            if not z or not gegner: continue
            n, siege = int(z[1]), round(int(z[1]) * float(z[2]) / 100)
            d = q["decks"].setdefault(ich, {"listen": 0, "gegen": {}})
            alt = d["gegen"].get(gegner, [0, 0, 0])
            d["gegen"][gegner] = [alt[0] + siege, alt[1] + n - siege, 0]
            anzahl += 1
    print("Labs", m[1], "Matchups:", anzahl)

START, LABS_ZEIT = time.time(), 2 * 3600  # danach nur noch Gespeichertes; Rest beim nächsten Lauf
LABS_SPIELER = 512  # beste Platzierungen pro Turnier

def labs_spieler(seite):
    """Top-Spieler von Limitless Labs: Deckliste, Platzierung, Bilanz und Matches."""
    m = re.search(r"labs\.limitlesstcg\.com/(\d+)/standings", seite)
    if not m: return []
    basis = f"https://labs.limitlesstcg.com/{m[1]}"
    ids = list(dict.fromkeys(re.findall(rf'/{m[1]}/player/(\d+)', seite_laden(basis + "/standings"))))[:LABS_SPIELER]
    arten = {re.sub(r" \([^()]*\)$", "", k): b[0] for x in quellen.values() for k, b in x.get("bilder", {}).items()}
    spieler = []
    for rang, pid in enumerate(ids, 1):
        gespeichert = (CACHE / ("html_" + re.sub(r"\W+", "_", f"{basis}/player/{pid}/decklist") + ".html")).exists()
        if time.time() - START > LABS_ZEIT:
            if not gespeichert: continue
            turnier_vom(None)  # Zeit um: gespeicherten Stand nehmen
        try:
            matches = seite_laden(f"{basis}/player/{pid}")
            liste = seite_laden(f"{basis}/player/{pid}/decklist")
        except Exception as e:
            print("Spieler übersprungen:", pid, e)
            continue
        deck = icons(matches.split("<table")[0])
        karten = {"pokemon": [], "trainer": [], "energy": []}
        for c in re.finditer(r'<a[^>]*href="[^"]*/cards/([A-Z0-9-]+)/(\w+)"[^>]*>(.*?)</a>', liste, re.S):
            alts = [html.unescape(x) for x in re.findall(r'alt="([^"]*)"', c[3])]
            namen = [x for x in alts if not x.isdigit()]
            anzahl = [int(x) for x in alts if x.isdigit()]
            if not namen or not anzahl: continue
            art = arten.get(namen[0]) or ("energy" if namen[0].endswith("Energy") else "pokemon")
            karten[art].append({"count": anzahl[0], "name": namen[0], "set": c[1], "number": c[2]})
        if not deck or not any(karten.values()): continue
        spiele = []
        for zeile in re.findall(r"<tr.*?</tr>", matches, re.S):
            erg = re.search(r">\s*(Win|Loss|Tie)\s*<", zeile)
            gegner = icons(zeile)
            if erg and gegner: spiele.append((gegner, {"Win": 0, "Loss": 1, "Tie": 2}[erg[1]]))
        titel = re.search(r"<title>\s*(.*?)\s*[•|–]", matches, re.S)
        platz = re.search(r"(\d+)(?:st|nd|rd|th) place", matches)
        bilanz = [sum(1 for _, i in spiele if i == k) for k in range(3)]
        spieler.append({"player": pid, "name": html.unescape(titel[1]) if titel else "?", "placing": int(platz[1]) if platz else rang,
                        "deck": {"name": deck}, "decklist": karten, "spiele": spiele,
                        "record": {"wins": bilanz[0], "losses": bilanz[1], "ties": bilanz[2]}})
    print("Labs", m[1], "Listen:", len(spieler), "von", len(ids))
    return spieler

def labs_matches(q, spieler):
    for s in spieler:
        deck = s["deck"]["name"]
        d = q["decks"][deck]
        namen = {f"{k['name']} ({k['set']} {k['number']})" if art == "pokemon" else k["name"]
                 for art, l in s["decklist"].items() for k in l}
        for gegner, i in s["spiele"]:
            add(d.setdefault("basis", {}), gegner, i)
            for key in namen:
                add(q["karten"][key][deck]["gegen"], gegner, i)

def offizielle_turniere():
    basis = "https://limitlesstcg.com"
    grenze = time.strftime("%Y-%m-%d", time.gmtime(time.time() - OFFIZIELL_TAGE * 86400))
    gefunden = []
    for nr in range(1, 6):
        seite, neu = seite_laden(f"{basis}/tournaments?page={nr}", cache=False), 0
        for zeile in re.findall(r"<tr.*?</tr>", seite, re.S):
            tid = re.search(r"/tournaments/(\d+)", zeile)
            d = re.search(r"\b(\d{1,2} [A-Z][a-z]{2} \d{2})\b", re.sub("<.*?>", " ", zeile))
            if not tid or not d: continue
            tag = time.strftime("%Y-%m-%d", time.strptime(d[1], "%d %b %y"))
            if tag < grenze: continue
            neu += 1
            if "standard-jp" not in zeile and "standard" in zeile:
                name = re.search(r"/tournaments/\d+[^>]*>(.*?)</a>", zeile, re.S)
                gefunden.append((tid[1], tag, html.unescape(re.sub("<.*?>", "", name[1])).strip() if name else tid[1]))
        if not neu: break
    alle = merken("offiziell", {t[0]: t for t in gefunden})
    gefunden = sorted(alle.values(), key=lambda t: t[1], reverse=True)
    print("Offizielle Turniere gesamt:", len(gefunden))
    for tid, tag, name in gefunden:
        try:
            turnier_vom(tag)
            standings = []
            turnierseite = seite_laden(f"{basis}/tournaments/{tid}")
            for zeile in re.findall(r"<tr.*?</tr>", turnierseite, re.S):
                liste = re.search(r"/decks/list/(\d+)", zeile)
                platz = re.search(r"<td[^>]*>\s*(\d+)", zeile)
                if not liste or not platz or int(platz[1]) > OFFIZIELL_PLAETZE: continue
                spieler = re.search(r"/players/\d+[^>]*>(.*?)</a>", zeile, re.S)
                icons = [re.search(r'alt="([^"]+)"', i) for i in re.findall(r"<img[^>]*>", zeile) if "/pokemon/" in i]
                deck = " ".join(i[1] for i in icons if i).replace("-", " ").title() or "Andere"
                p = Decklisten()
                p.feed(seite_laden(f"{basis}/decks/list/{liste[1]}"))
                if not p.liste["pokemon"]: continue
                standings.append({"player": tid + "-" + platz[1], "placing": int(platz[1]), "deck": {"name": deck}, "decklist": p.liste,
                                  "name": html.unescape(re.sub("<.*?>", "", spieler[1])).strip() if spieler else "?"})
            if not standings: continue
            q = quellen.setdefault("Offiziell", {"turniere": [], "decks": {}, "karten": {}})
            q["turniere"].append([name, tag, len(standings)])
            voll = []
            try:
                voll = labs_spieler(turnierseite)
            except Exception as e:
                print("Labs-Listen fehlen:", name, e)
            verarbeite(q, voll or standings, [], LABS_SPIELER)
            for x in voll:
                c = q.setdefault("bilder", {})
                for art, l in x["decklist"].items():
                    for k in l:
                        c.setdefault(f"{k['name']} ({k['set']} {k['number']})" if art == "pokemon" else k["name"], [art, k["set"], k["number"]])
            labs_matches(q, voll)
            print("Offiziell", name, len(standings), "Listen")
            try:
                labs_teilnehmer(turnierseite, q)
                labs_matchups(turnierseite, q)
            except Exception as e:
                print("Labs fehlt:", name, e)
        except Exception as e:
            print("Übersprungen:", tid, e)

try:
    offizielle_turniere()
except Exception as e:
    print("Offizielle Turniere fehlen:", e)
turnier_vom(None)

# Offizielle Turniere: offiziell/*.json mit name, date, players, standings, pairings (Format wie die API)
for datei in sorted(Path("offiziell").glob("*.json")):
    t = json.loads(datei.read_text("utf-8"))
    q = quellen.setdefault("Offiziell", {"turniere": [], "decks": {}, "karten": {}})
    q["turniere"].append([t["name"], t["date"][:10], t["players"]])
    verarbeite(q, t["standings"], t["pairings"])

def dex(pfad):
    datei = CACHE / ("dex" + pfad.replace("/", "_") + ".json")
    if datei.exists():
        return json.loads(datei.read_text("utf-8"))
    req = urllib.request.Request("https://api.tcgdex.net/v2" + pfad, headers={"User-Agent": "meta-analyse/0.1"})
    with urllib.request.urlopen(req, timeout=30) as r:
        daten = json.load(r)
    datei.write_text(json.dumps(daten), "utf-8")
    return daten

def vergleich(name):
    return re.sub(r"[^a-z0-9é]", "", name.lower())

def deutsche_namen():
    offen = {b[1] for q in quellen.values() for b in q.get("bilder", {}).values() if b[1]}
    gesucht = set(offen)
    namen = {}
    for satz in reversed(dex("/en/sets")):  # neueste zuerst
        if not offen and satz["id"] not in ("30th", "30th-c"): continue
        try:
            code = (dex("/en/sets/" + satz["id"]).get("abbreviation") or {}).get("official")
            if code not in gesucht: continue
            englisch = {str(k["localId"]): k["name"] for k in dex("/en/sets/" + satz["id"])["cards"]}
            for k in dex("/de/sets/" + satz["id"])["cards"]:
                en = englisch.get(str(k["localId"]))
                if en: namen.setdefault((code, str(k["localId"]).lstrip("0")), {})[vergleich(en)] = k["name"]
            offen.discard(code)
        except Exception as e:
            print("Übersprungen:", satz["id"], e)
    for q in quellen.values():
        q["de"] = {}
        for key, (art, code, nr) in q.get("bilder", {}).items():
            # nur übernehmen, wenn auch der englische Name passt (30C enthält Nummern doppelt)
            n = namen.get((code, str(nr).lstrip("0")), {}).get(vergleich(key.split(" (")[0]))
            if n: q["de"][key] = f"{n} ({code} {nr})" if art == "pokemon" else n
        print(f"Deutsche Namen: {len(q['de'])} von {len(q.get('bilder', {}))}")

KARTEN_ID = {}  # (Set-Kürzel, Nummer) -> TCGdex-ID

def signatur(cid):
    """KP, Fähigkeiten und Attacken: nur bei Gleichheit ist es dieselbe Karte."""
    datei = CACHE / f"sig_{cid}.json"
    if datei.exists():
        return datei.read_text("utf-8")
    req = urllib.request.Request("https://api.tcgdex.net/v2/en/cards/" + cid, headers={"User-Agent": "meta-analyse/0.3"})
    with urllib.request.urlopen(req, timeout=30) as r:
        k = json.load(r)
    s = json.dumps([k.get("hp"), [[a.get("name"), a.get("effect")] for a in k.get("abilities") or []],
                    [[a.get("name"), str(a.get("damage", "")), a.get("cost")] for a in k.get("attacks") or []]])
    datei.write_text(s, "utf-8")
    return s

def gleiche_karten():
    """Gleichnamige Pokémon aus verschiedenen Sets nur bei gleichen Attacken zusammenlegen."""
    gruppen, listen = {}, {}
    for q in quellen.values():
        for key, b in q.get("bilder", {}).items():
            if b[0] != "pokemon": continue
            gruppen.setdefault(key.rsplit(" (", 1)[0], {})[key] = (b[1], str(b[2]).lstrip("0"))
            listen[key] = listen.get(key, 0) + sum(x["listen"] for x in q["karten"].get(key, {}).values())
    gleich = {}
    for keys in gruppen.values():
        if len(keys) < 2: continue  # auch Drucke im selben Set nur bei gleichen Attacken
        klassen = {}
        for key, ref in keys.items():
            try:
                sig = signatur(KARTEN_ID[ref]) if ref in KARTEN_ID else key
            except Exception:
                sig = key
            klassen.setdefault(sig, []).append(key)
        for k in klassen.values():
            haupt = max(k, key=lambda x: listen.get(x, 0))
            for key in k:
                gleich[key] = haupt
    for q in quellen.values():
        q["gleich"] = gleich
    print("Gleichnamige Karten geprüft:", len(gleich))

def legale_karten():
    codes, pool = {}, []
    for art, kategorie in (("pokemon", "Pokemon"), ("trainer", "Trainer"), ("energy", "Energy")):
        for marke in ("H", "I", "J"):  # Standard 2026/27, nach der Rotation anpassen
            anfrage = f"/cards?category={kategorie}&regulationMark=eq:{marke}"
            de = {k["id"]: k["name"] for k in dex("/de" + anfrage)}
            for k in dex("/en" + anfrage):
                satz = k["id"].rsplit("-", 1)[0]
                if satz not in codes:
                    codes[satz] = (dex("/en/sets/" + satz).get("abbreviation") or {}).get("official") or satz
                KARTEN_ID[(codes[satz], str(k["localId"]).lstrip("0"))] = k["id"]
                pool.append((art, k, codes[satz], de.get(k["id"])))
    print("Legale Karten:", len(pool))
    basics = sorted({k["name"] for m in ("H", "I", "J") for k in dex(f"/en/cards?category=Pokemon&stage=eq:Basic&regulationMark=eq:{m}")})
    for q in quellen.values():
        q["basics"] = basics
    for q in quellen.values():
        bilder = q.setdefault("bilder", {})
        vorhanden = {(b[1], str(b[2]).lstrip("0")) for b in bilder.values() if b[0] == "pokemon"}
        q.setdefault("img", {})
        for art, k, code, name_de in pool:
            nr = str(k["localId"]).lstrip("0")
            key = f"{k['name']} ({code} {nr})" if art == "pokemon" else k["name"]
            if key in bilder or (art == "pokemon" and (code, nr) in vorhanden): continue
            bilder[key] = [art, code, nr]
            q["karten"][key] = {}
            if k.get("image"): q["img"][key] = k["image"] + "/low.webp"
            if name_de: q.setdefault("de", {})[key] = f"{name_de} ({code} {nr})" if art == "pokemon" else name_de

try:
    deutsche_namen()
except Exception as e:
    print("Keine deutschen Namen:", e)

try:
    jp_neu()
except Exception as e:
    print("Japanische Karten fehlen:", e)

try:
    legale_karten()
except Exception as e:
    print("Legale Karten fehlen:", e)

try:
    gleiche_karten()
except Exception as e:
    print("Kartenvergleich fehlt:", e)

Path("daten.js").write_text("const DATEN = " + json.dumps(quellen, ensure_ascii=False) + ";", "utf-8")
print("Fertig: index.html im Browser öffnen.")
