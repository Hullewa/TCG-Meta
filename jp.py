"""Neue japanische Karten (englisch übersetzt) von Limitless -> jp.js. Läuft unabhängig vom großen Sammellauf."""
import html, json, re, time, urllib.request
from pathlib import Path

BASIS = "https://limitlesstcg.com/cards/jp"
BILD = "https://limitlesstcg.nyc3.cdn.digitaloceanspaces.com/tpc/{0}/{0}_{1}_R_JP_SM.png"
CACHE = Path("cache"); CACHE.mkdir(exist_ok=True)

def laden(url):
    req = urllib.request.Request(url, headers={"User-Agent": "meta-analyse/0.3"})
    with urllib.request.urlopen(req, timeout=30) as r:
        time.sleep(1)
        return r.read().decode("utf-8")

def kartentext(t, name):
    """Übersetzter Kartentext: vom Kartennamen bis 'Illustrated by'."""
    t = re.sub(r"(?s)<(script|style|title).*?</\1>", "", t)
    t = re.sub(r"</(div|p|h\d|li)>|<br\s*/?>", "\n", t)
    zeilen = [" ".join(z.split()) for z in html.unescape(re.sub(r"<[^>]*>", "", t)).split("\n")]
    zeilen = [z for z in zeilen if z]
    ende = next((i for i, z in enumerate(zeilen) if z.startswith("Illustrated")), None)
    if ende is None: return ""
    start = max((i for i in range(ende) if zeilen[i].startswith(name)), default=None)
    return "" if start is None else "\n".join(zeilen[start:ende][:25])

def karte(code, nr):
    datei = CACHE / f"jp_{code}_{nr}.json"
    if datei.exists():
        alt = json.loads(datei.read_text("utf-8"))
        if len(alt) == 3: return alt
    t = laden(f"{BASIS}/{code}/{nr}?translate=en")
    titel = html.unescape(re.search(r"<title>(.*?)</title>", t, re.S)[1]).strip()
    name = re.split(r"\s+[–|•-]\s+|\s+\(", titel)[0]
    rein = re.sub("<.*?>", " ", t)
    art = "trainer" if re.search(r"Trainer\s*-", rein) else "energy" if re.search(r"Energy\s*-", rein) else "pokemon"
    ergebnis = [name, art, kartentext(t, name)]
    datei.write_text(json.dumps(ergebnis), "utf-8")
    return ergebnis

daten = {"bilder": {}, "img": {}, "text": {}}
try:
    codes = re.findall(r'/cards/jp/([A-Za-z0-9-]+)["?]', laden(BASIS))
except Exception as e:
    print("Set-Übersicht fehlt:", e)
    codes = []
for code in [c for c in dict.fromkeys(["M7"] + codes[:6]) if c not in ("M6", "MG")]:  # M6 ist bei uns schon erschienen
    try:
        seite = laden(f"{BASIS}/{code}?translate=en")
        d = re.search(r"(\d{1,2})(?:st|nd|rd|th) (\w+) (\d{4})", seite)
        if not d or time.time() - time.mktime(time.strptime(" ".join(d.groups()), "%d %B %Y")) > 90 * 86400:
            print(code, "übersprungen (älter als 90 Tage oder ohne Datum)")
            continue
        nummern = list(dict.fromkeys(re.findall(rf"/cards/jp/{code}/(\d+)", seite)))
        for nr in nummern:
            try:
                name, art, text = karte(code, nr)
            except Exception as e:
                print("Karte übersprungen:", code, nr, e)
                continue
            key = f"{name} ({code} {nr})" if art == "pokemon" else name
            daten["bilder"][key] = [art, code, nr]
            daten["img"][key] = BILD.format(code, nr)
            if text: daten["text"][key] = text
        print("Japanisches Set:", code, len(nummern), "Karten")
    except Exception as e:
        print("Set übersprungen:", code, e)

Path("jp.js").write_text("window.JPKARTEN = " + json.dumps(daten, ensure_ascii=False) + ";", "utf-8")
print("jp.js:", len(daten["bilder"]), "Karten,", len(daten["text"]), "mit Übersetzung")
