#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Genera l'immagine della rassegna del mattino per il Kindle.
Output: dashboard.png  (600x800, scala di grigi) -> schermo del Kindle 10 (KT4).

Fonti, tutte gratuite e senza chiavi a pagamento:
 - Meteo:       Open-Meteo
 - Notizie:     feed RSS (modificabili qui sotto)
 - Calendario:  link privato ICS di Google Calendar (in un "secret" di GitHub)
 - ETF:         Yahoo Finance (ricerca per ISIN + ultimo prezzo)

Ogni sezione e' protetta: se una fonte non risponde l'immagine viene comunque creata.
"""

import os
import datetime
import requests
import feedparser
from PIL import Image, ImageDraw, ImageFont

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

# Feed RSS: coppie (indirizzo, nome breve della testata mostrato prima del titolo).
# Quelli che non rispondono vengono saltati.
FEED_NOTIZIE = [
    ("https://www.ansa.it/sito/notizie/topnews/topnews_rss.xml", "ANSA"),
    ("https://www.ansa.it/sito/notizie/tecnologia/tecnologia_rss.xml", "ANSA Tech"),
    ("https://www.ansa.it/sito/notizie/economia/economia_rss.xml", "ANSA Econ"),
    ("https://www.ilfattoquotidiano.it/feed/", "Il Fatto"),
    ("https://www.open.online/feed/", "Open"),
    ("https://www.repubblica.it/rss/homepage/rss2.0.xml", "Repubblica"),
    ("https://www.ilsole24ore.com/rss/italia.xml", "Sole 24 Ore"),
]
NUM_NOTIZIE = 4  # poche notizie, ma col titolo intero (fino a 2 righe)

# ETF da seguire: ISIN -> nome breve da mostrare. Se il nome e' "" usa quello di Yahoo.
ETF_NOMI = {
    "IE00BG47KH54": "Global Aggregate Bond",
    "LU0478205379": "EUR Corporate IG",
    "IE00BDZVH966": "US TIPS (hedged)",
    "IE00B60SX394": "Invesco MSCI",
    "IE00BKM4GZ66": "Azionario EM IMI",
    "IE000VAHT5T0": "Vanguard FTSE",
    "IE00B579F325": "Oro (Invesco)",
    "IE00BF0BCP69": "L&G UCITS",
}

# Link privato del calendario: NON si scrive qui, si mette nei "secret" di GitHub.
ICS_URL = os.environ.get("ICS_URL", "").strip()

# =========================================================================


W, H = 600, 800
MARG = 24
HEADERS = {"User-Agent": "Mozilla/5.0 (KindleRassegna; +https://github.com)"}

GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
MESI = ["", "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
        "agosto", "settembre", "ottobre", "novembre", "dicembre"]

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


F_DATA = carica_font(31, True)
F_TEMP = carica_font(44, True)
F_SEZ = carica_font(23, True)
F_NEWS = carica_font(20)
F_NEWS_SRC = carica_font(20, True)
F_PICC = carica_font(18)
F_MINI = carica_font(15)


# --------------------------- RACCOLTA DATI ---------------------------

def prendi_meteo():
    try:
        r = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": LAT, "longitude": LON,
                "current": "temperature_2m,apparent_temperature,relative_humidity_2m,"
                           "weather_code,wind_speed_10m",
                "daily": "temperature_2m_max,temperature_2m_min,"
                         "precipitation_probability_max,sunrise,sunset,weather_code",
                "timezone": FUSO, "forecast_days": 1,
            },
            headers=HEADERS, timeout=20,
        )
        d = r.json()
        cur, day = d["current"], d["daily"]

        def ora_da(iso):
            try:
                return iso[0].split("T")[1][:5]
            except Exception:
                return "--:--"

        return {
            "ora": round(cur["temperature_2m"]),
            "perc": round(cur["apparent_temperature"]),
            "umid": round(cur["relative_humidity_2m"]),
            "vento": round(cur["wind_speed_10m"]),
            "testo": METEO_TESTO.get(cur["weather_code"], ""),
            "max": round(day["temperature_2m_max"][0]),
            "min": round(day["temperature_2m_min"][0]),
            "pioggia": round(day["precipitation_probability_max"][0] or 0),
            "alba": ora_da(day["sunrise"]),
            "tramonto": ora_da(day["sunset"]),
        }
    except Exception as e:
        print("Meteo non disponibile:", e)
        return None


def prendi_notizie():
    titoli = []
    visti = set()
    # un giro per feed, prendendo la prima notizia da ciascuno, poi la seconda, ecc.
    raccolte = []
    for url, fonte in FEED_NOTIZIE:
        try:
            feed = feedparser.parse(url, request_headers=HEADERS)
            voci = [(fonte, (v.get("title") or "").strip()) for v in feed.entries[:3]]
            raccolte.append(voci)
        except Exception as e:
            print("Feed saltato", url, e)
    for giro in range(3):
        for voci in raccolte:
            if giro < len(voci):
                fonte, t = voci[giro]
                chiave = t.lower()[:60]
                if t and chiave not in visti:
                    visti.add(chiave)
                    titoli.append((fonte, t))
    return titoli[:NUM_NOTIZIE]


def prendi_calendario():
    if not (HAVE_ICS and ICS_URL):
        return None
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


def _var(chiusure, indietro):
    """Variazione % tra il valore di `indietro` posizioni fa e l'ultimo."""
    if len(chiusure) > indietro:
        rif = chiusure[-1 - indietro]
        return (chiusure[-1] - rif) / rif * 100.0
    return None


def yahoo_variazioni(simbolo):
    """Restituisce (giorno, mese, anno) in percentuale."""
    for host in ("query1", "query2"):
        try:
            r = requests.get(
                f"https://{host}.finance.yahoo.com/v8/finance/chart/{simbolo}",
                params={"range": "1y", "interval": "1d"},
                headers=HEADERS, timeout=15,
            )
            res = r.json()["chart"]["result"][0]
            chiusure = [c for c in res["indicators"]["quote"][0]["close"] if c is not None]
            if len(chiusure) < 2:
                continue
            giorno = _var(chiusure, 1)        # ieri -> oggi
            mese = _var(chiusure, 21)         # ~21 giorni di borsa
            # anno: primo valore disponibile della serie a 12 mesi
            primo = chiusure[0]
            anno = (chiusure[-1] - primo) / primo * 100.0
            return giorno, mese, anno
        except Exception:
            continue
    return None, None, None


def prendi_etf():
    righe = []
    for isin, nome_breve in ETF_NOMI.items():
        try:
            simbolo, nome_yahoo = yahoo_simbolo(isin)
            giorno, mese, anno = yahoo_variazioni(simbolo) if simbolo else (None, None, None)
        except Exception as e:
            print("ETF saltato", isin, e)
            nome_yahoo, giorno, mese, anno = isin, None, None, None
        nome = nome_breve or nome_yahoo
        righe.append((nome, giorno, mese, anno))
    return righe


# --------------------------- DISEGNO ---------------------------

def accorcia(draw, testo, font, larghezza):
    if draw.textlength(testo, font=font) <= larghezza:
        return testo
    while testo and draw.textlength(testo + "…", font=font) > larghezza:
        testo = testo[:-1]
    return testo + "…"


def spezza(draw, testo, font, larghezza, max_righe=2):
    """Manda a capo il testo per parole, al massimo max_righe righe."""
    parole = testo.split()
    righe, corrente = [], ""
    for p in parole:
        prova = (corrente + " " + p).strip()
        if draw.textlength(prova, font=font) <= larghezza:
            corrente = prova
        else:
            if corrente:
                righe.append(corrente)
            corrente = p
            if len(righe) == max_righe:
                break
    if corrente and len(righe) < max_righe:
        righe.append(corrente)
    # se e' rimasto fuori del testo, mette i puntini all'ultima riga
    if righe and draw.textlength(" ".join(parole), font=font) > larghezza * max_righe:
        righe[-1] = accorcia(draw, righe[-1] + "…", font, larghezza)
    return righe[:max_righe]


def riga_divisoria(d, y):
    d.line((MARG, y, W - MARG, y), fill=0, width=2)


def disegna(meteo, notizie, calendario, etf):
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    tz = ZoneInfo(FUSO) if HAVE_ICS else None
    adesso = datetime.datetime.now(tz) if tz else datetime.datetime.now()
    y = 22

    # --- Intestazione: data a sinistra, temperatura a destra ---
    temp_txt = f"{meteo['ora']}°" if meteo else ""
    temp_w = d.textlength(temp_txt, font=F_TEMP) if temp_txt else 0
    if temp_txt:
        d.text((W - MARG - temp_w, y - 2), temp_txt, font=F_TEMP, fill=0)
    data_txt = f"{GIORNI[adesso.weekday()].capitalize()} {adesso.day} {MESI[adesso.month]}"
    data_txt = accorcia(d, data_txt, F_DATA, W - 2 * MARG - temp_w - 16)
    d.text((MARG, y + 6), data_txt, font=F_DATA, fill=0)
    y += 44
    d.text((MARG, y), CITTA_NOME, font=F_PICC, fill=0)
    if meteo:
        cond = f"{meteo['testo']}  min {meteo['min']}° / max {meteo['max']}°"
        d.text((W - MARG - d.textlength(cond, font=F_PICC), y), cond, font=F_PICC, fill=0)
    y += 30

    # --- Dettagli meteo su due righe ---
    if meteo:
        r1 = f"Percepita {meteo['perc']}°   ·   Pioggia {meteo['pioggia']}%   ·   Vento {meteo['vento']} km/h"
        r2 = f"Umidità {meteo['umid']}%   ·   Alba {meteo['alba']}   ·   Tramonto {meteo['tramonto']}"
        d.text((MARG, y), r1, font=F_PICC, fill=0)
        y += 25
        d.text((MARG, y), r2, font=F_PICC, fill=0)
        y += 28
    else:
        d.text((MARG, y), "Meteo non disponibile", font=F_PICC, fill=0)
        y += 28
    riga_divisoria(d, y)
    y += 16

    # --- Notizie ---
    d.text((MARG, y), "NOTIZIE", font=F_SEZ, fill=0)
    y += 34
    if notizie:
        for fonte, titolo in notizie:
            testo = f"{fonte} — {titolo}"
            righe = spezza(d, testo, F_NEWS, W - 2 * MARG - 20, max_righe=2)
            d.text((MARG, y), "•", font=F_NEWS, fill=0)
            for i, r in enumerate(righe):
                d.text((MARG + 20, y), r, font=F_NEWS, fill=0)
                y += 24
            y += 6
    else:
        d.text((MARG + 20, y), "Notizie non disponibili", font=F_NEWS, fill=0)
        y += 30
    y += 2
    riga_divisoria(d, y)
    y += 16

    # --- Appuntamenti ---
    d.text((MARG, y), "OGGI", font=F_SEZ, fill=0)
    y += 34
    if calendario is None:
        d.text((MARG + 20, y), "Calendario non collegato", font=F_NEWS, fill=0)
        y += 30
    elif len(calendario) == 0:
        d.text((MARG + 20, y), "Nessun appuntamento", font=F_NEWS, fill=0)
        y += 30
    else:
        for ora, titolo in calendario[:3]:
            d.text((MARG, y), ora, font=F_NEWS, fill=0)
            d.text((MARG + 126, y), accorcia(d, titolo, F_NEWS, W - MARG - 150), font=F_NEWS, fill=0)
            y += 28
    y += 2
    riga_divisoria(d, y)
    y += 16

    # --- ETF: nome + variazione giorno / mese / anno ---
    col_anno_r = W - MARG               # bordo destro colonna "anno"
    col_mese_r = W - MARG - 92          # bordo destro colonna "mese"
    col_giorno_r = W - MARG - 184       # bordo destro colonna "giorno"
    d.text((MARG, y), "ETF", font=F_SEZ, fill=0)
    d.text((col_giorno_r - d.textlength("giorno", font=F_MINI), y + 8), "giorno", font=F_MINI, fill=0)
    d.text((col_mese_r - d.textlength("mese", font=F_MINI), y + 8), "mese", font=F_MINI, fill=0)
    d.text((col_anno_r - d.textlength("anno", font=F_MINI), y + 8), "anno", font=F_MINI, fill=0)
    y += 34
    for nome, giorno, mese, anno in etf:
        d.text((MARG, y), accorcia(d, nome, F_PICC, col_giorno_r - 90 - MARG), font=F_PICC, fill=0)
        for val, col_r in ((giorno, col_giorno_r), (mese, col_mese_r), (anno, col_anno_r)):
            txt = "n/d" if val is None else f"{val:+.2f}%"
            d.text((col_r - d.textlength(txt, font=F_PICC), y), txt, font=F_PICC, fill=0)
        y += 24

    # --- Piè di pagina ---
    d.text((MARG, H - 26), "Aggiornato alle " + adesso.strftime("%H:%M"), font=F_MINI, fill=0)

    img.save("dashboard.png")
    print("Immagine creata: dashboard.png")


def main():
    print("Raccolta dati…")
    disegna(prendi_meteo(), prendi_notizie(), prendi_calendario(), prendi_etf())


if __name__ == "__main__":
    main()
