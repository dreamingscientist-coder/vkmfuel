#!/usr/bin/env python3
"""Downloads daily French fuel prices and saves them in fuel-history.js.
Run:  python3 update_prices.py
Parts: 1 Settings, 2 History file, 3 One day, 4 Old days, 5 Main
"""
import io, json, zipfile, urllib.request
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path

# 1. SETTINGS
URL = "https://donnees.roulez-eco.fr/opendata/jour/{}"   # {} = YYYYMMDD
HISTORY = Path(__file__).with_name("fuel-history.js")    # same folder as script
PREFIX = "window.FUEL_HISTORY = "                        # lets the HTML read it
DAYS = 14          # days to collect
FRESH_DAYS = 14    # ignore prices older than this
FUELS = {"Gazole", "SP95", "E10", "SP98", "E85", "GPLc"}


# 2. HISTORY FILE
def load():
    if not HISTORY.exists():
        return {}
    text = HISTORY.read_text(encoding="utf-8")
    return json.loads(text.removeprefix(PREFIX).rstrip().rstrip(";"))


def save(history):
    # Write a temporary file first, so a crash cannot damage the history
    temp = HISTORY.with_suffix(".tmp")
    temp.write_text(PREFIX + json.dumps(history, sort_keys=True) + ";\n", encoding="utf-8")
    temp.replace(HISTORY)


# 3. ONE DAY: download ZIP, read XML, compute min / max / average
def summarize(xml_bytes, day):
    oldest = (day - timedelta(days=FRESH_DAYS)).isoformat()
    grades, stations = {}, set()
    for station in ET.fromstring(xml_bytes).iter("pdv"):
        for price in station.iter("prix"):
            fuel = price.get("nom")
            try:
                value = float(price.get("valeur", "").replace(",", "."))
            except ValueError:
                continue
            if fuel not in FUELS or not 0 < value < 10 or price.get("maj", "")[:10] < oldest:
                continue
            g = grades.setdefault(fuel, {"min": value, "max": value, "sum": 0, "count": 0})
            g["min"], g["max"] = min(g["min"], value), max(g["max"], value)
            g["count"] += 1
            g["sum"] += value
            stations.add(station.get("id"))
    if not grades:
        raise ValueError("no usable prices in this file")
    for g in grades.values():  # average price, shown on the poster
        g["avg"] = round(g.pop("sum") / g["count"], 4)
    return {"grades": grades, "stations": len(stations)}


def download(day):
    request = urllib.request.Request(URL.format(day.strftime("%Y%m%d")),
                                     headers={"User-Agent": "PrixPlein/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    return summarize(archive.read(archive.namelist()[0]), day)


# 4. OLD DAYS: the user decides; Enter = keep
def ask_cleanup(history):
    extra = sorted(history)[:-DAYS]
    if not extra:
        return
    try:
        answer = input(f"Delete {len(extra)} day(s) older than the latest {DAYS}? (y/N) ")
    except EOFError:
        return
    if answer.strip().lower() == "y":
        for key in extra:
            del history[key]
        save(history)
        print("Old days deleted.")


# 5. MAIN
def main():
    history = load()
    yesterday = date.today() - timedelta(days=1)
    start = yesterday - timedelta(days=DAYS - 1)
    if history:  # also fill a longer gap (the site keeps 30 days)
        after_last = date.fromisoformat(max(history)) + timedelta(days=1)
        start = max(min(start, after_last), yesterday - timedelta(days=28))
    wanted = [start + timedelta(days=i) for i in range((yesterday - start).days + 1)]
    missing = [d for d in wanted if d.isoformat() not in history
               # also re-download days saved by the old version (no average)
               or any("avg" not in g for g in history[d.isoformat()]["grades"].values())]
    if not missing:
        print("Already up to date.")
    failed = 0
    for number, day in enumerate(missing, 1):
        print(f"{number}/{len(missing)}  {day} ... ", end="", flush=True)
        try:
            history[day.isoformat()] = download(day)
            save(history)  # saved after EVERY day
            print("OK")
        except Exception as error:
            failed += 1
            print(f"FAILED: {error}")
    if failed:
        print(f"{failed} day(s) failed. Run the script again later.")
    ask_cleanup(history)
    print("Done. Open (or reload) fuel-price-tracker.html")


if __name__ == "__main__":
    main()
