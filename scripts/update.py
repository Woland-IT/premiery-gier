#!/usr/bin/env python3
"""Aktualizuje data/games.json i data/games.csv: nadchodzące premiery gier.

Źródła (publiczne strony, bez kluczy API, sama biblioteka standardowa):
  * gry-online.pl — kalendarz premier na bieżący i następny rok
    (data, tytuł, gatunek, platformy, link),
  * Wikipedia (List of video games released in YYYY) — uzupełnienie
    ostatnich 14 dni i ewentualna rezerwa, gdy GRYOnline nie odpowie.

Jeśli któreś źródło zawiedzie, zostają jego poprzednie (mieszczące się
w oknie dat) wpisy.
"""
from __future__ import annotations

import csv
import datetime as dt
import html as htmllib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
JSON_PATH = os.path.join(DATA, "games.json")
CSV_PATH = os.path.join(DATA, "games.csv")

TZ = ZoneInfo("Europe/Warsaw")
MONTHS_AHEAD = 5  # bieżący miesiąc + 5 kolejnych ≈ 6 miesięcy
RECENT_DAYS = 14
DELAY = 1.0
UA = (
    "premiery-gier/1.0 (https://github.com/Woland-IT/premiery-gier; "
    "public game-release calendar) "
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

PLATFORM_FILTERS = [
    {"id": "pc", "name": "PC"},
    {"id": "playstation", "name": "PlayStation"},
    {"id": "xbox", "name": "Xbox"},
    {"id": "switch", "name": "Switch"},
]

# Kolejność wyświetlania skrótów platform.
PLATFORM_ORDER = [
    "PC", "PS5", "PS4", "XSX", "XONE", "Switch 2", "Switch",
    "iOS", "Android", "Linux", "macOS", "PSVR2", "Quest",
]

# token (uppercase, bez kropek) -> (skrót, grupa filtra albo None)
PLATFORM_MAP = {
    "PC": ("PC", "pc"),
    "WIN": ("PC", "pc"),
    "WINDOWS": ("PC", "pc"),
    "STEAM": ("PC", "pc"),
    "MAC": ("macOS", "pc"),
    "MACOS": ("macOS", "pc"),
    "OSX": ("macOS", "pc"),
    "OS X": ("macOS", "pc"),
    "LINUX": ("Linux", "pc"),
    "LIN": ("Linux", "pc"),
    "STEAMOS": ("Linux", "pc"),
    "PS5": ("PS5", "playstation"),
    "PS4": ("PS4", "playstation"),
    "PSVR": ("PSVR", "playstation"),
    "PSVR2": ("PSVR2", "playstation"),
    "PLAYSTATION 5": ("PS5", "playstation"),
    "PLAYSTATION 4": ("PS4", "playstation"),
    "PLAYSTATION": ("PlayStation", "playstation"),
    "XSX": ("XSX", "xbox"),
    "XSX/S": ("XSX", "xbox"),
    "XBX/S": ("XSX", "xbox"),
    "XBX": ("XSX", "xbox"),
    "XSS": ("XSX", "xbox"),
    "SERIES X": ("XSX", "xbox"),
    "SERIES X/S": ("XSX", "xbox"),
    "XBOX SERIES X": ("XSX", "xbox"),
    "XBOX SERIES S": ("XSX", "xbox"),
    "XBOX SERIES X/S": ("XSX", "xbox"),
    "XONE": ("XONE", "xbox"),
    "XBO": ("XONE", "xbox"),
    "XBOX ONE": ("XONE", "xbox"),
    "XBOX": ("Xbox", "xbox"),
    "NS2": ("Switch 2", "switch"),
    "SWITCH 2": ("Switch 2", "switch"),
    "NINTENDO SWITCH 2": ("Switch 2", "switch"),
    "NS": ("Switch", "switch"),
    "SWITCH": ("Switch", "switch"),
    "NINTENDO SWITCH": ("Switch", "switch"),
    "NINTENDO": ("Switch", "switch"),
    "IOS": ("iOS", None),
    "AND": ("Android", None),
    "ANDROID": ("Android", None),
    "DROID": ("Android", None),
    "QUEST": ("Quest", None),
    "LUNA": ("Luna", None),
}

GENRE_PL = {
    "action": "Akcji",
    "action-adventure": "Akcji",
    "action adventure": "Akcji",
    "adventure": "Przygodowe",
    "rpg": "RPG",
    "action rpg": "RPG",
    "action-rpg": "RPG",
    "tactical rpg": "RPG",
    "jrpg": "RPG",
    "role-playing": "RPG",
    "shooter": "Strzelanki",
    "fps": "Strzelanki",
    "first-person shooter": "Strzelanki",
    "third-person shooter": "Strzelanki",
    "strategy": "Strategiczne",
    "real-time strategy": "Strategiczne",
    "turn-based strategy": "Strategiczne",
    "4x": "Strategiczne",
    "simulation": "Symulacje",
    "sim": "Symulacje",
    "life simulation": "Symulacje",
    "sports": "Sportowe",
    "racing": "Wyścigi",
    "fighting": "Bijatyki",
    "platform": "Zręcznościowe",
    "platformer": "Zręcznościowe",
    "puzzle": "Logiczne",
    "horror": "Horror",
    "survival horror": "Horror",
    "survival": "Survival",
    "visual novel": "Powieść wizualna",
    "roguelike": "Roguelike",
    "roguelite": "Roguelike",
    "hack and slash": "Hack and slash",
    "mmo": "MMO",
    "mmorpg": "MMO",
    "battle royale": "Battle royale",
    "card game": "Karciane",
    "deck building": "Budowanie talii",
    "deck-building": "Budowanie talii",
    "music": "Muzyczne",
    "rhythm": "Muzyczne",
    "party": "Towarzyskie",
    "pinball": "Pinball",
    "life sim": "Symulacje",
}

MONTHS_GEN = {
    "stycznia": 1, "lutego": 2, "marca": 3, "kwietnia": 4, "maja": 5,
    "czerwca": 6, "lipca": 7, "sierpnia": 8, "września": 9,
    "października": 10, "listopada": 11, "grudnia": 12,
}
MONTHS_NOM = {
    "styczeń": 1, "luty": 2, "marzec": 3, "kwiecień": 4, "maj": 5,
    "czerwiec": 6, "lipiec": 7, "sierpień": 8, "wrzesień": 9,
    "październik": 10, "listopad": 11, "grudzień": 12,
}
MONTHS_EN = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5,
    "june": 6, "july": 7, "august": 8, "september": 9, "october": 10,
    "november": 11, "december": 12,
}
ROMAN_Q = {"i": 1, "ii": 2, "iii": 3, "iv": 4}

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def strip_tags(text: str) -> str:
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = re.sub(r"<sup[^>]*>.*?</sup>", "", text, flags=re.I | re.S)
    text = TAG_RE.sub("", text)
    text = htmllib.unescape(text)
    return WS_RE.sub(" ", text).strip()


def norm_title(title: str) -> str:
    t = title.lower()
    t = t.replace("™", "").replace("®", "").replace("©", "")
    t = re.sub(r"[’'`´]", "'", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s*[:\-–—]\s*", " ", t)
    return t


_last = [0.0]


def fetch(url: str, tries: int = 3, accept: str = "text/html,application/json;q=0.9,*/*;q=0.8") -> str:
    wait = DELAY - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    headers = {
        "User-Agent": UA,
        "Accept-Language": "pl,en;q=0.8",
        "Accept": accept,
    }
    err = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as r:
                _last[0] = time.time()
                return r.read().decode("utf-8", errors="replace")
        except Exception as e:  # noqa: BLE001
            err = e
            _last[0] = time.time()
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url}: {err}")


def parse_platforms(raw: str) -> tuple[list[str], list[str]]:
    if not raw:
        return [], []
    parts = re.split(r"\s*,\s*|\s*;\s*|\s+/\s+|\s+and\s+|\s+&\s+", raw, flags=re.I)
    labels: list[str] = []
    groups: set[str] = set()
    seen = set()
    for part in parts:
        token = WS_RE.sub(" ", part).strip()
        if not token:
            continue
        key = token.upper().replace(".", "")
        key = re.sub(r"\s+", " ", key)
        mapped = PLATFORM_MAP.get(key)
        if not mapped:
            # spróbuj bez nawiasów, np. "XSX (back-compat)"
            key2 = re.sub(r"\s*\(.*?\)\s*", "", key).strip()
            mapped = PLATFORM_MAP.get(key2)
        if mapped:
            label, group = mapped
        else:
            label, group = token, None
        if label not in seen:
            seen.add(label)
            labels.append(label)
        if group:
            groups.add(group)
    labels.sort(key=lambda x: (PLATFORM_ORDER.index(x) if x in PLATFORM_ORDER else 99, x))
    return labels, sorted(groups)


def genre_pl(raw: str) -> str:
    if not raw:
        return ""
    # bierz pierwszy gatunek, ewentualnie po przecinku / slashu
    first = re.split(r"[,/]", raw)[0].strip()
    first = first.replace("–", "-").replace("—", "-")
    return GENRE_PL.get(first.lower(), first)


def window(today: dt.date) -> tuple[dt.date, dt.date]:
    recent_from = today - dt.timedelta(days=RECENT_DAYS)
    month = today.month + MONTHS_AHEAD
    year = today.year + (month - 1) // 12
    month = (month - 1) % 12 + 1
    if month == 12:
        end = dt.date(year, 12, 31)
    else:
        end = dt.date(year, month + 1, 1) - dt.timedelta(days=1)
    return recent_from, end


def parse_gol_heading(text: str) -> dict | None:
    text = strip_tags(text).lower().replace("\xa0", " ").strip()
    text = text.replace(".", "")
    m = re.fullmatch(r"(\d{1,2})\s+([a-ząćęłńóśźż]+)\s+(\d{4})", text)
    if m and m.group(2) in MONTHS_GEN:
        year, month, day = int(m.group(3)), MONTHS_GEN[m.group(2)], int(m.group(1))
        try:
            return {"precision": "day", "date": dt.date(year, month, day).isoformat()}
        except ValueError:
            return None
    m = re.fullmatch(r"([a-ząćęłńóśźż]+)\s+(\d{4})", text)
    if m and m.group(1) in MONTHS_NOM:
        return {"precision": "month", "date": f"{int(m.group(2)):04d}-{MONTHS_NOM[m.group(1)]:02d}"}
    m = re.fullmatch(r"([ivx]+)\s+kwartał\s+(\d{4})", text)
    if m and m.group(1) in ROMAN_Q:
        return {"precision": "quarter", "date": f"{int(m.group(2)):04d}-Q{ROMAN_Q[m.group(1)]}"}
    m = re.fullmatch(r"([ivx]+)\s+połowa\s+(\d{4})", text)
    if m and m.group(1) in ROMAN_Q:
        return {"precision": "half", "date": f"{int(m.group(2)):04d}-H{ROMAN_Q[m.group(1)]}"}
    m = re.fullmatch(r"(\d{4})", text)
    if m:
        return {"precision": "year", "date": m.group(1)}
    return None


def heading_overlaps(info: dict, start: dt.date, end: dt.date) -> bool:
    prec, d = info["precision"], info["date"]
    if prec == "day":
        day = dt.date.fromisoformat(d)
        return start <= day <= end
    if prec == "month":
        y, m = map(int, d.split("-"))
        first = dt.date(y, m, 1)
        last = dt.date(y + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1) - dt.timedelta(days=1)
        return first <= end and last >= start
    if prec == "quarter":
        y, q = int(d[:4]), int(d[-1])
        first = dt.date(y, 3 * (q - 1) + 1, 1)
        lm = 3 * q
        last = dt.date(y, lm, 1).replace(day=28)  # replaced below
        last = dt.date(y + (1 if lm == 12 else 0), 1 if lm == 12 else lm + 1, 1) - dt.timedelta(days=1)
        return first <= end and last >= start
    if prec == "half":
        y, h = int(d[:4]), int(d[-1])
        first = dt.date(y, 1 if h == 1 else 7, 1)
        last = dt.date(y, 6, 30) if h == 1 else dt.date(y, 12, 31)
        return first <= end and last >= start
    if prec == "year":
        # Sam rok (np. „2027”) jest zbyt ogólny na kalendarz sześciu miesięcy.
        return False
    return False


def parse_gol_html(page: str, source_id: str) -> list[dict]:
    games = []
    # tylko treść listy — od pierwszego nagłówka daty
    first = re.search(r"<h2\b", page, re.I)
    if not first:
        return games
    page = page[first.start():]
    # obetnij typowe stopki / inne działy
    cut = re.search(r'<footer\b|<div class="foot|<nav class="p-menu', page, re.I)
    if cut:
        page = page[:cut.start()]

    current = None
    token_re = re.compile(
        r"<h2\b[^>]*>(.*?)</h2>|"
        r'<div class="enc-rel-box-c[^"]*">(.*?)</a>\s*<div class="enc-rel-eye"',
        re.I | re.S,
    )
    for m in token_re.finditer(page):
        if m.group(1) is not None:
            current = parse_gol_heading(m.group(1))
            continue
        if not current:
            continue
        block = m.group(2)
        title_m = re.search(r"<h3\b[^>]*>(.*?)</h3>", block, re.I | re.S)
        href_m = re.search(r'<a href="([^"]+)" class="link-abs"', block, re.I)
        if not title_m:
            continue
        title = strip_tags(title_m.group(1))
        if not title:
            continue
        meta = ""
        meta_m = re.search(r"<p\b[^>]*>(.*?)</p>", block, re.I | re.S)
        if meta_m:
            meta = strip_tags(meta_m.group(1))
        early = "wczesny dostęp" in meta.lower()
        estimated = "data estymowana" in meta.lower() or "estymowan" in meta.lower()
        # "Wczesny dostęp, Gatunek, PC, PS5" albo "Gatunek, PC"
        bits = [b.strip() for b in meta.split(",") if b.strip()]
        flags = {"wczesny dostęp", "data estymowana", "estymowana"}
        bits = [b for b in bits if b.lower() not in flags]
        genre = ""
        plat_raw = ""
        if bits:
            # pierwsze nie-platformowe słowo to gatunek
            def is_plat(tok: str) -> bool:
                k = tok.upper().replace(".", "")
                return k in PLATFORM_MAP or k.split()[0] in PLATFORM_MAP
            if bits and not is_plat(bits[0]):
                genre = bits[0]
                plat_raw = ", ".join(bits[1:])
            else:
                plat_raw = ", ".join(bits)
        platforms, groups = parse_platforms(plat_raw)
        href = href_m.group(1) if href_m else ""
        if href and href.startswith("/"):
            href = "https://www.gry-online.pl" + href
        games.append({
            "date": current["date"],
            "date_precision": current["precision"],
            "estimated": estimated,
            "title": title,
            "platforms": platforms,
            "platform_ids": groups,
            "genre": genre,
            "early_access": early,
            "url": href,
            "source": source_id,
        })
    return games


def source_gry_online(today: dt.date, start: dt.date, end: dt.date) -> list[dict]:
    urls = ["https://www.gry-online.pl/gry/daty-premier/"]
    if end.year > today.year:
        urls.append("https://www.gry-online.pl/gry/daty-premier/nastepny-rok/")
    games = []
    for url in urls:
        log(f"Pobieram {url}")
        page = fetch(url)
        chunk = parse_gol_html(page, "gry-online")
        log(f"  wpisy z tej strony: {len(chunk)}")
        if not chunk:
            raise RuntimeError(f"brak wpisów na {url}")
        games.extend(chunk)
    out = []
    for g in games:
        info = {"precision": g["date_precision"], "date": g["date"]}
        if heading_overlaps(info, start, end):
            out.append(g)
    return out


def parse_wiki_date(cell: str, year: int) -> dict | None:
    text = strip_tags(cell).replace("\xa0", " ").strip()
    if not text or text in {"\u2014", "\u2013", "-", "TBA", "TBD"}:
        return None
    # "November 19" / "19 November" / "November 19, 2026"
    m = re.search(
        r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})"
        r"(?:,?\s*(\d{4}))?",
        text,
        re.I,
    )
    if not m:
        m = re.search(
            r"(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)"
            r"(?:,?\s*(\d{4}))?",
            text,
            re.I,
        )
        if m:
            month = MONTHS_EN[m.group(2).lower()]
            day = int(m.group(1))
            y = int(m.group(3)) if m.group(3) else year
        else:
            return None
    else:
        month = MONTHS_EN[m.group(1).lower()]
        day = int(m.group(2))
        y = int(m.group(3)) if m.group(3) else year
    try:
        return {"precision": "day", "date": dt.date(y, month, day).isoformat()}
    except ValueError:
        return None


def parse_wiki_table(html: str, year: int, start: dt.date, end: dt.date, only_recent: bool) -> list[dict]:
    games = []
    # wiersze tabel z listą gier
    for tr in re.finditer(r"<tr\b[^>]*>(.*?)</tr>", html, re.I | re.S):
        row = tr.group(1)
        if re.search(r"<th\b", row, re.I):
            continue
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.I | re.S)
        if len(cells) < 3:
            continue
        info = parse_wiki_date(cells[0], year)
        if not info:
            continue
        day = dt.date.fromisoformat(info["date"])
        if not (start <= day <= end):
            continue
        if only_recent and day >= dt.date.today():  # filtered later with today
            pass
        title_html = cells[1]
        title = strip_tags(title_html)
        # obetnij dopiski regionalne typu "(WW)", "(JP)"
        title = re.sub(r"\s*\((WW|JP|NA|EU|PAL|AU)\)\s*$", "", title, flags=re.I).strip()
        if not title:
            continue
        platforms, groups = parse_platforms(strip_tags(cells[2]))
        # typ (Original/Port/…) bywa 3., gatunek 4. — w znanej tabeli: date, title, platforms, type, genre
        genre_raw = ""
        if len(cells) >= 5:
            genre_raw = strip_tags(cells[4])
        elif len(cells) >= 4 and not re.search(r"original|port|rerelease|remake|expansion|full release", strip_tags(cells[3]), re.I):
            genre_raw = strip_tags(cells[3])
        href = ""
        link_m = re.search(r'<a\b[^>]*href="([^"]+)"[^>]*>', title_html, re.I)
        if link_m:
            href = htmllib.unescape(link_m.group(1))
            if href.startswith("/wiki/"):
                href = "https://en.wikipedia.org" + href
            elif href.startswith("./"):
                href = "https://en.wikipedia.org/wiki/" + href[2:]
            elif href.startswith("wiki/"):
                href = "https://en.wikipedia.org/" + href
        games.append({
            "date": info["date"],
            "date_precision": "day",
            "estimated": False,
            "title": title,
            "platforms": platforms,
            "platform_ids": groups,
            "genre": genre_pl(genre_raw),
            "early_access": False,
            "url": href or f"https://en.wikipedia.org/wiki/List_of_video_games_released_in_{year}",
            "source": "wikipedia",
            "notable": bool(link_m),
        })
    return games


def source_wikipedia(years: list[int], start: dt.date, end: dt.date, today: dt.date, only_recent: bool) -> list[dict]:
    games = []
    for year in years:
        page = f"List_of_video_games_released_in_{year}"
        url = (
            "https://en.wikipedia.org/w/api.php?action=parse&page="
            + urllib.parse.quote(page)
            + "&prop=text&format=json&formatversion=2&disablelimitreport=1"
        )
        log(f"Pobieram Wikipedia {page}")
        raw = fetch(url, accept="application/json")
        try:
            payload = json.loads(raw)
            html = payload["parse"]["text"]
            if isinstance(html, dict):
                html = html.get("*", "")
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"nieczytelna odpowiedź API Wikipedii ({year}): {e}") from e
        if not html or "missingtitle" in payload.get("parse", {}) or payload.get("error"):
            # strona może jeszcze nie istnieć (np. kolejny rok)
            err = payload.get("error", {}).get("code") or "pusta treść"
            log(f"  pomijam {year}: {err}")
            continue
        chunk = parse_wiki_table(html, year, start, end, only_recent)
        if only_recent:
            chunk = [g for g in chunk if dt.date.fromisoformat(g["date"]) < today]
        log(f"  wpisy w oknie: {len(chunk)}")
        games.extend(chunk)
    if not games and only_recent:
        return games  # puste ostatnie 2 tygodnie to nie błąd
    if not games:
        raise RuntimeError("Wikipedia nie zwróciła żadnych premier w oknie dat")
    return games


def load_prev() -> dict:
    if not os.path.exists(JSON_PATH):
        return {}
    with open(JSON_PATH, encoding="utf-8") as f:
        return json.load(f)


def merge(primary: list[dict], extra: list[dict]) -> list[dict]:
    """GOL ma pierwszeństwo; Wikipedia uzupełnia braki (zwłaszcza ostatnie 2 tygodnie)."""
    seen = set()
    out = []
    for g in primary + extra:
        key = (norm_title(g["title"]), g["date"])
        if key in seen:
            continue
        seen.add(key)
        out.append(g)
    return out


def sort_key(g: dict):
    prec = g.get("date_precision") or "day"
    d = g["date"]
    if prec == "day":
        sort = d
    elif prec == "month":
        sort = d + "-32"
    elif prec == "quarter":
        y, q = int(d[:4]), int(d[-1])
        sort = f"{y:04d}-{3 * q:02d}-33"
    elif prec == "half":
        y, h = int(d[:4]), int(d[-1])
        sort = f"{y:04d}-{'06' if h == 1 else '12'}-34"
    else:
        sort = f"{d}-13-35"
    return (sort, (g.get("title") or "").lower())


def main() -> None:
    now = dt.datetime.now(TZ)
    today = now.date()
    start, end = window(today)
    log(f"Okno: {start} – {end} (dziś {today})")

    prev = load_prev()
    prev_games = prev.get("games") or prev.get("events") or []
    prev_sources = {s["id"]: s for s in prev.get("sources") or []}

    by_source: dict[str, list[dict]] = {}
    sources: list[dict] = []

    def run(sid: str, name: str, fn):
        try:
            evs = fn()
            by_source[sid] = evs
            sources.append({
                "id": sid, "name": name, "ok": True,
                "updated_at": now.isoformat(timespec="seconds"),
            })
            log(f"OK   {sid}: {len(evs)}")
        except Exception as e:  # noqa: BLE001
            old = [x for x in prev_games if x.get("source") == sid]
            # zostaw tylko to, co nadal mieści się w oknie
            kept = []
            for g in old:
                info = {"precision": g.get("date_precision") or "day", "date": g["date"]}
                if heading_overlaps(info, start, end):
                    kept.append(g)
            by_source[sid] = kept
            p = prev_sources.get(sid, {})
            sources.append({
                "id": sid, "name": name, "ok": False,
                "updated_at": p.get("updated_at"), "error": str(e)[:200],
            })
            log(f"FAIL {sid}: {e} (zostawiam {len(kept)} poprzednich)")

    years = sorted({start.year, end.year, today.year})
    run("gry-online", "GRYOnline.pl – kalendarz premier",
        lambda: source_gry_online(today, start, end))
    # Wikipedia: zawsze ostatnie 2 tygodnie; jeśli GOL padł, też nadchodzące (tylko z hasłem).
    gol_ok = any(s["id"] == "gry-online" and s["ok"] for s in sources)

    def wiki():
        # ostatnie 2 tygodnie — pełniejsza lista
        recent = source_wikipedia(years, start, today - dt.timedelta(days=1), today, only_recent=True)
        upcoming = []
        if not gol_ok:
            raw = source_wikipedia(years, today, end, today, only_recent=False)
            upcoming = [g for g in raw if g.get("notable") and dt.date.fromisoformat(g["date"]) >= today]
            log(f"  Wikipedia jako rezerwa (hasła): {len(upcoming)}")
        return recent + upcoming

    run("wikipedia", "Wikipedia – listy premier z danego roku", wiki)

    games = merge(by_source.get("gry-online") or [], by_source.get("wikipedia") or [])
    # odfiltruj jeszcze raz po oknie i oznacz recent
    cleaned = []
    for g in games:
        info = {"precision": g.get("date_precision") or "day", "date": g["date"]}
        if not heading_overlaps(info, start, end):
            continue
        recent = (
            g.get("date_precision", "day") == "day"
            and start <= dt.date.fromisoformat(g["date"]) < today
        )
        item = {
            "date": g["date"],
            "date_precision": g.get("date_precision") or "day",
            "estimated": bool(g.get("estimated")),
            "title": g["title"],
            "platforms": g.get("platforms") or [],
            "platform_ids": g.get("platform_ids") or [],
            "genre": g.get("genre") or "",
            "early_access": bool(g.get("early_access")),
            "recent": recent,
            "url": g.get("url") or "",
            "source": g.get("source") or "",
        }
        cleaned.append(item)
    cleaned.sort(key=sort_key)

    stale = any(not s["ok"] for s in sources)
    counts = {
        f["id"]: sum(1 for g in cleaned if f["id"] in g["platform_ids"])
        for f in PLATFORM_FILTERS
    }
    out = {
        "updated_at": now.isoformat(timespec="seconds"),
        "date_from": start.isoformat(),
        "date_to": end.isoformat(),
        "count": len(cleaned),
        "platforms": PLATFORM_FILTERS,
        "counts_by_platform": counts,
        "stale": stale,
        "sources": sources,
        "games": cleaned,
    }

    os.makedirs(DATA, exist_ok=True)

    def core(d):
        return json.dumps({k: v for k, v in d.items() if k not in ("updated_at", "sources")}, sort_keys=True)

    if prev and core(prev) == core(out) and all(s["ok"] for s in sources):
        log("Dane bez zmian.")
    else:
        with open(JSON_PATH, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
            f.write("\n")
        with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow([
                "date", "date_precision", "estimated", "title", "platforms",
                "genre", "early_access", "recent", "url", "source",
            ])
            for g in cleaned:
                w.writerow([
                    g["date"], g["date_precision"], int(g["estimated"]), g["title"],
                    "; ".join(g["platforms"]), g["genre"], int(g["early_access"]),
                    int(g["recent"]), g["url"], g["source"],
                ])

    log(f"Razem: {len(cleaned)} ({start} – {end})")
    recent_n = sum(1 for g in cleaned if g["recent"])
    log(f"  ostatnie {RECENT_DAYS} dni: {recent_n}")
    log(f"  nadchodzące: {len(cleaned) - recent_n}")
    for f in PLATFORM_FILTERS:
        log(f"  {f['name']}: {counts[f['id']]}")
    if not any(s["ok"] for s in sources) and not cleaned:
        sys.exit(1)


if __name__ == "__main__":
    main()
