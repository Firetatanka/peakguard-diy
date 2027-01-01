"""Read the Austrian annual tariff ordinance. Never send household data."""
import html
import http.client
import json
import re


def fetch(host, path, limit):
    conn = http.client.HTTPSConnection(host, timeout=12)
    try:
        conn.request("GET", path, headers={"User-Agent": "PeakGuard-DIY/0.2"})
        r = conn.getresponse()
        data = r.read(limit + 1)
        if r.status != 200 or len(data) > limit:
            raise ValueError("RIS-Abruf")
        return data.decode("utf-8-sig")
    finally:
        conn.close()


def extract(document, year):
    """Fail closed on changed columns, ambiguous or deferred applicability."""
    pairs = []
    for tb in re.findall(r"<table\b[^>]*>(.*?)</table>", document, re.I | re.S):
        rows = []
        for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", tb, re.I | re.S):
            cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.I | re.S)
            plain = [" ".join(html.unescape(re.sub("<[^>]+>", " ", c)).split()) for c in cells]
            rows.append([c for c in plain if c])
        header = " ".join(" ".join(row) for row in rows[:3])
        if "Netznutzungsentgelt für die Netzebene 7:" not in header or "LP (Cent/kW) AP (Cent/kWh)" not in header:
            continue
        for i, row in enumerate(rows):
            title = " ".join(row)
            if not re.fullmatch(r"[a-z]+\) Bereich Wien(?: \(ab 1\. (?:Jänner|Januar) "+str(year)+r"\))?:", title):
                continue
            amounts = []
            for part, sign, group in zip(rows[i+1:i+3], (r"(?:<=|≤)", ">"), ("aa", "bb")):
                if len(part)!=4 or not re.fullmatch(group+r"\) gemessene Leistung \("+sign+r"\s*10\s*kW\)",part[0]):
                    break
                if not re.fullmatch(r"\d{1,4}(?:,\d{1,2})?",part[1]):
                    break
                amounts.append(float(part[1].replace(",","."))/100)
            if len(amounts)==2 and 0 < amounts[0] <= amounts[1] <= 50:
                pairs.append(amounts)
    if len(pairs)!=1:
        raise ValueError("Keine eindeutige Wiener Zweistufentabelle")
    return dict(price_low=pairs[0][0],price_high=pairs[0][1],tier=10)


def lookup(year):
    if year < 2028:
        return None
    raw = fetch("data.bka.gv.at", "/ris/api/v2.6/Bundesrecht?Applikation=BgblAuth&Suchworte=SNE-T-V%20"+str(year), 500000)
    hits = json.loads(raw)["OgdSearchResult"]["OgdDocumentResults"]
    if str(hits["Hits"]["#text"]) != "1":
        raise ValueError("Verordnung nicht eindeutig")
    meta = hits["OgdDocumentReference"]["Data"]["Metadaten"]
    code = meta["Technisch"]["ID"]
    if (meta["Technisch"]["Organ"]!="Regulierungskommission der E-Control"
            or meta["Bundesrecht"]["Kurztitel"]!="Systemnutzungsentgelte-Tarife-Verordnung "+str(year)
            or not re.fullmatch("BGBLA_"+str(year-1)+"_II_[0-9]{1,5}",code)):
        raise ValueError("Verordnung prüfen")
    path = "/Dokumente/BgblAuth/"+code+"/"+code+".html"
    document = fetch("www.ris.bka.gv.at",path,2000000)
    return dict(extract(document,year),year=year,link="https://www.ris.bka.gv.at"+path)
