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

def karte(code, nr):
    datei = CACHE / f"jp_{code}_{nr}.json"
    if datei.exists():
        return json.loads(datei.read_text("utf-8"))
    t = laden(f"{BASIS}/{code}/{nr}?translate=en")
    titel = html.unescape(re.search(r"<title>(.*?)</title>", t, re.S)[1]).strip()
    name = re.split(r"\s+[–|•-]\s+|\s+\(", titel)[0]
    rein = re.sub("<.*?>", " ", t)
    art = "trainer" if re.search(r"Trainer\s*-", rein) else "energy" if re.search(r"Energy\s*-", rein) else "pokemon"
    datei.write_text(json.dumps([name, art]), "utf-8")
    return [name, art]

daten = {"bilder": {}, "img": {}}
try:
    codes = re.findall(r'/cards/jp/([A-Za-z0-9-]+)["?]', laden(BASIS))
except Exception as e:
    print("Set-Übersicht fehlt:", e)
    codes = []
for code in dict.fromkeys(["M7"] + codes[:6]):
    try:
        seite = laden(f"{BASIS}/{code}?translate=en")
        d = re.search(r"(\d{1,2})(?:st|nd|rd|th) (\w+) (\d{4})", seite)
        if not d or time.time() - time.mktime(time.strptime(" ".join(d.groups()), "%d %B %Y")) > 90 * 86400:
            print(code, "übersprungen (älter als 90 Tage oder ohne Datum)")
            continue
        nummern = list(dict.fromkeys(re.findall(rf"/cards/jp/{code}/(\d+)", seite)))
        for nr in nummern:
            try:
                name, art = karte(code, nr)
            except Exception as e:
                print("Karte übersprungen:", code, nr, e)
                continue
            key = f"{name} ({code} {nr})" if art == "pokemon" else name
            daten["bilder"][key] = [art, code, nr]
            daten["img"][key] = BILD.format(code, nr)
        print("Japanisches Set:", code, len(nummern), "Karten")
    except Exception as e:
        print("Set übersprungen:", code, e)

Path("jp.js").write_text("window.JPKARTEN = " + json.dumps(daten, ensure_ascii=False) + ";", "utf-8")
print("jp.js:", len(daten["bilder"]), "Karten")
