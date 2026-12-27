#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Genera l'immagine della rassegna del mattino per il Kindle.
Output: dashboard.png  (600x800, scala di grigi) -> adatto allo schermo del Kindle 10 (KT4).

Tutte le fonti usate sono gratuite e senza chiavi a pagamento:
 - Meteo:       Open-Meteo
 - Notizie:     feed RSS (modificabili qui sotto)
 - Calendario:  link privato ICS di Google Calendar (messo in un "secret" di GitHub)
 - ETF:         Yahoo Finance (ricerca per ISIN + ultimo prezzo)

Ogni sezione e' protetta: se una fonte non risponde, al suo posto compare una
riga di avviso ma l'immagine viene comunque creata.
"""

import os
import datetime
import requests
import feedparser
from PIL import Image, ImageDraw, ImageFont

# Librerie opzionali per il calendario (gestite con try: la rassegna funziona anche senza)
try:
    from icalendar import Calendar
    import recurring_ical_events
    from zoneinfo import ZoneInfo
    HAVE_ICS = True
except Exception:
    HAVE_ICS = False


# ============================= CONFIGURAZIONE =============================
# Modifica solo questa sezione per personalizzare la rassegna.

CITTA_NOME = "Gravina di Catania"
LAT = 37.573
LON = 15.064
FUSO = "Europe/Rome"

# Feed RSS. Puoi aggiungerne o toglierne: quelli che non rispondono vengono saltati.
FEED_NOTIZIE = [
    "https://www.ansa.it/sito/notizie/topnews/topnews_rss.xml",
    "https://www.ansa.it/sito/notizie/tecnologia/tecnologia_rss.xml",
    "https://www.ansa.it/sito/notizie/economia/economia_rss.xml",
    "https://www.ilfattoquotidiano.it/feed/",
    "https://www.open.online/feed/",
    "https://www.fanpage.it/feed/",
    "https://www.repubblica.it/rss/homepage/rss2.0.xml",
    "https://www.ilsole24ore.com/rss/italia.xml",
]
NUM_NOTIZIE = 7

# ETF da seguire: basta l'ISIN. Nome e prezzo vengono recuperati automaticamente.
ETF_ISIN = [
    "IE00BG47KH54",
    "LU0478205379",
    "IE00BDZVH966",
    "IE00B60SX394",
    "IE00BKM4GZ66",
    "IE000VAHT5T0",
    "IE00B579F325",
    "IE00BF0BCP69",
]

# Link privato del calendario: NON si scrive qui, si mette nei "secret" di GitHub.
ICS_URL = os.environ.get("ICS_URL", "").strip()

# =========================================================================


W, H = 600, 800
HEADERS = {"User-Agent": "Mozilla/5.0 (KindleRassegna; +https://github.com)"}

GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MESI = ["", "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
        "agosto", "settembre", "ottobre", "novembre", "dicembre"]

# Descrizione sintetica dei codici meteo WMO usati da Open-Meteo
METEO_TESTO = {
    0: "Sereno", 1: "Quasi sereno", 2: "Poco nuvoloso", 3: "Nuvoloso",
    45: "Nebbia", 48: "Nebbia", 51: "Pioviggine", 53: "Pioviggine", 55: "Pioviggine",
    56: "Pioviggine gelata", 57: "Pioviggine gelata",
    61: "Pioggia debole", 63: "Pioggia", 65: "Pioggia forte",
    66: "Pioggia gelata", 67: "Pioggia gelata",
    71: "Neve debole", 73: "Neve", 75: "Neve forte", 77: "Nevischio",
    80: "Rovesci", 81: "Rovesci", 82: "Rovesci forti",
    85: "Rovesci di neve", 86: "Rovesci di neve",
    95: "Temporale", 96: "Temporale e grandine", 99: "Temporale e grandine",
}


def carica_font(dim, grassetto=False):
    """Carica un font TrueType; se non lo trova usa quello di default di Pillow."""
    percorsi = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if grassetto
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if grassetto
        else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for p in percorsi:
        try:
            return ImageFont.truetype(p, dim)
        except Exception:
            continue
    return ImageFont.load_default()


F_GRANDE = carica_font(40, True)
F_MEDIO = carica_font(24, True)
F_NORM = carica_font(21)
F_PICCOLO = carica_font(18)
F_MINI = carica_font(15)


# --------------------------- RACCOLTA DATI ---------------------------

def prendi_meteo():
    try:
        r = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": LAT, "longitude": LON,
                "current": "temperature_2m,weather_code",
                "daily": "temperature_2m_max,temperature_2m_min,weather_code",
                "timezone": FUSO, "forecast_days": 1,
            },
            headers=HEADERS, timeout=20,
        )
        d = r.json()
        cur = d["current"]
        day = d["daily"]
        return {
            "ora": round(cur["temperature_2m"]),
            "testo": METEO_TESTO.get(day["weather_code"][0], ""),
            "max": round(day["temperature_2m_max"][0]),
            "min": round(day["temperature_2m_min"][0]),
        }
    except Exception as e:
        print("Meteo non disponibile:", e)
        return None


def prendi_notizie():
    titoli = []
    visti = set()
    for url in FEED_NOTIZIE:
        try:
            feed = feedparser.parse(url, request_headers=HEADERS)
            for voce in feed.entries[:4]:
                t = (voce.get("title") or "").strip()
                chiave = t.lower()[:60]
                if t and chiave not in visti:
                    visti.add(chiave)
                    titoli.append(t)
        except Exception as e:
            print("Feed saltato", url, e)
            continue
    return titoli[:NUM_NOTIZIE]


def prendi_calendario():
    if not (HAVE_ICS and ICS_URL):
        return None  # nessun calendario configurato
    try:
        r = requests.get(ICS_URL, headers=HEADERS, timeout=20)
        cal = Calendar.from_ical(r.content)
        tz = ZoneInfo(FUSO)
        oggi = datetime.datetime.now(tz).date()
        inizio = datetime.datetime.combine(oggi, datetime.time.min, tz)
        fine = datetime.datetime.combine(oggi, datetime.time.max, tz)
        eventi = recurring_ical_events.of(cal).between(inizio, fine)
        righe = []
        for ev in eventi:
            titolo = str(ev.get("SUMMARY", "")).strip()
            dt = ev.get("DTSTART").dt
            if isinstance(dt, datetime.datetime):
                ora = dt.astimezone(tz).strftime("%H:%M")
            else:
                ora = "tutto il giorno"
            righe.append((ora, titolo))
        righe.sort(key=lambda x: (x[0] == "tutto il giorno", x[0]))
        return righe
    except Exception as e:
        print("Calendario non disponibile:", e)
        return None


def yahoo_simbolo(isin):
    r = requests.get(
        "https://query1.finance.yahoo.com/v1/finance/search",
        params={"q": isin, "quotesCount": 1, "newsCount": 0},
        headers=HEADERS, timeout=15,
    )
    quotes = r.json().get("quotes", [])
    if not quotes:
        return None, isin
    q = quotes[0]
    nome = q.get("shortname") or q.get("longname") or isin
    return q.get("symbol"), nome


def yahoo_variazione(simbolo):
    for host in ("query1", "query2"):
        try:
            r = requests.get(
                f"https://{host}.finance.yahoo.com/v8/finance/chart/{simbolo}",
                params={"range": "5d", "interval": "1d"},
                headers=HEADERS, timeout=15,
            )
            meta = r.json()["chart"]["result"][0]["meta"]
            prezzo = meta.get("regularMarketPrice")
            prec = meta.get("chartPreviousClose") or meta.get("previousClose")
            if prezzo and prec:
                return (prezzo - prec) / prec * 100.0
        except Exception:
            continue
    return None


def prendi_etf():
    righe = []
    for isin in ETF_ISIN:
        try:
            simbolo, nome = yahoo_simbolo(isin)
            pct = yahoo_variazione(simbolo) if simbolo else None
        except Exception as e:
            print("ETF saltato", isin, e)
            nome, pct = isin, None
        nome_breve = (nome[:34] + "…") if len(nome) > 35 else nome
        righe.append((nome_breve, pct))
    return righe


# --------------------------- DISEGNO ---------------------------

def accorcia(draw, testo, font, larghezza):
    """Taglia il testo con i puntini se piu' lungo della larghezza disponibile."""
    if draw.textlength(testo, font=font) <= larghezza:
        return testo
    while testo and draw.textlength(testo + "…", font=font) > larghezza:
        testo = testo[:-1]
    return testo + "…"


def disegna(meteo, notizie, calendario, etf):
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    tz = ZoneInfo(FUSO) if HAVE_ICS else None
    adesso = datetime.datetime.now(tz) if tz else datetime.datetime.now()
    y = 24

    # --- Intestazione: data a sinistra, meteo a destra ---
    data_txt = f"{GIORNI[adesso.weekday()].capitalize()} {adesso.day} {MESI[adesso.month]}"
    d.text((24, y), data_txt, font=F_GRANDE, fill=0)
    if meteo:
        meteo_txt = f"{meteo['ora']}°"
        d.text((W - 24 - d.textlength(meteo_txt, font=F_GRANDE), y), meteo_txt, font=F_GRANDE, fill=0)
        sotto = f"{meteo['testo']}  {meteo['min']}°/{meteo['max']}°"
        d.text((W - 24 - d.textlength(sotto, font=F_PICCOLO), y + 46), sotto, font=F_PICCOLO, fill=0)
    d.text((24, y + 48), CITTA_NOME, font=F_PICCOLO, fill=0)
    y += 86
    d.line((24, y, W - 24, y), fill=0, width=2)
    y += 16

    # --- Notizie ---
    d.text((24, y), "NOTIZIE", font=F_MEDIO, fill=0)
    y += 36
    if notizie:
        for t in notizie:
            d.text((24, y), "•", font=F_NORM, fill=0)
            d.text((44, y), accorcia(d, t, F_NORM, W - 68), font=F_NORM, fill=0)
            y += 30
    else:
        d.text((44, y), "Notizie non disponibili", font=F_NORM, fill=0)
        y += 30
    y += 8
    d.line((24, y, W - 24, y), fill=0, width=2)
    y += 16

    # --- Appuntamenti di oggi ---
    d.text((24, y), "OGGI", font=F_MEDIO, fill=0)
    y += 36
    if calendario is None:
        d.text((44, y), "Calendario non collegato", font=F_NORM, fill=0)
        y += 30
    elif len(calendario) == 0:
        d.text((44, y), "Nessun appuntamento", font=F_NORM, fill=0)
        y += 30
    else:
        for ora, titolo in calendario[:5]:
            d.text((24, y), ora, font=F_NORM, fill=0)
            d.text((150, y), accorcia(d, titolo, F_NORM, W - 174), font=F_NORM, fill=0)
            y += 30
    y += 8
    d.line((24, y, W - 24, y), fill=0, width=2)
    y += 16

    # --- ETF ---
    d.text((24, y), "ETF (var. giorno)", font=F_MEDIO, fill=0)
    y += 36
    for nome, pct in etf:
        d.text((24, y), accorcia(d, nome, F_PICCOLO, W - 150), font=F_PICCOLO, fill=0)
        if pct is None:
            testo = "n/d"
        else:
            testo = f"{pct:+.2f}%"
        d.text((W - 24 - d.textlength(testo, font=F_PICCOLO), y), testo, font=F_PICCOLO, fill=0)
        y += 26

    # --- Piè di pagina ---
    agg = "Aggiornato alle " + adesso.strftime("%H:%M")
    d.text((24, H - 28), agg, font=F_MINI, fill=0)

    img.save("dashboard.png")
    print("Immagine creata: dashboard.png")


def main():
    print("Raccolta dati…")
    meteo = prendi_meteo()
    notizie = prendi_notizie()
    calendario = prendi_calendario()
    etf = prendi_etf()
    disegna(meteo, notizie, calendario, etf)


if __name__ == "__main__":
    main()
