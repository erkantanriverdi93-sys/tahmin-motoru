"""ESPN skorlarını çekip tek bir canli.json dosyasına yazar (GitHub Action için)."""
import json, sys, urllib.request, gzip
from datetime import datetime, timedelta, timezone

LIGLER = ["tur.1", "eng.1", "eng.2", "ger.1", "ger.2", "esp.1", "ita.1", "fra.1", "ned.1",
          "bel.1", "por.1", "uefa.champions", "uefa.europa", "uefa.europa.conf",
          # kupalar ve kadın ligleri (16.12.2026)
          "eng.fa", "eng.league_cup", "ger.dfb_pokal", "esp.copa_del_rey", "ita.coppa_italia",
          "fra.coupe_de_france", "ned.cup", "por.taca.portugal", "tur.cup", "bel.cup",
          "uefa.wchampions", "eng.w.1", "esp.w.1", "ger.w.1", "fra.w.1", "ita.w.1", "ned.w.1"]


def al(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=20) as r:
        b = r.read()
        if r.headers.get("Content-Encoding") == "gzip" or b[:2] == b"\x1f\x8b":
            b = gzip.decompress(b)
        return json.loads(b)


def iy_gol(c):
    n = 0
    for d in c.get("details") or []:
        if not d.get("scoringPlay"):
            continue
        s = str((d.get("clock") or {}).get("displayValue") or "")
        num = "".join(ch for ch in s.split("'")[0] if ch.isdigit())
        if num and int(num) <= 45:
            n += 1
    return n


def olaylar_al(c, hid):
    out = []
    for d in c.get("details") or []:
        t = str((d.get("type") or {}).get("text") or "")
        if not (d.get("scoringPlay") or "enalty" in t or "Goal" in t or "Red Card" in t):
            continue
        tid = str((d.get("team") or {}).get("id") or "")
        out.append({"t": t, "m": str((d.get("clock") or {}).get("displayValue") or ""), "k": "h" if tid == hid else "a",
                    "g": bool(d.get("scoringPlay"))})
    return out


def istat(t):
    """Canlı istatistik: isabetli ve toplam şut (ESPN adları değişebilir)."""
    out = {}
    for x in t.get("statistics") or []:
        ad = str(x.get("name") or x.get("abbreviation") or "")
        try:
            v = float(str(x.get("displayValue", "")).replace("%", ""))
        except ValueError:
            continue
        if ad in ("shotsOnTarget", "onTargetShots", "SOT", "ST"):
            out["is"] = v
        elif ad in ("totalShots", "shots", "SH"):
            out["s"] = v
    return out


def main(cikti):
    ams = datetime.now(timezone.utc) + timedelta(hours=1)
    gunler = [(ams - timedelta(days=1)).strftime("%Y%m%d"), ams.strftime("%Y%m%d")]
    olaylar, tani = [], []
    for lig in LIGLER:
        for g in gunler:
            try:
                d = al(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{lig}/scoreboard?dates={g}")
            except Exception as e:  # noqa: BLE001
                tani.append(f"{lig} {g} hata {e}")
                continue
            for e in d.get("events") or []:
                c = e["competitions"][0]
                h = next(x for x in c["competitors"] if x["homeAway"] == "home")
                a = next(x for x in c["competitors"] if x["homeAway"] == "away")
                st = e.get("status") or {}
                tp = st.get("type") or {}
                olaylar.append({
                    "lig": lig, "gun": g, "id": e["id"], "name": e.get("name", ""),
                    "state": tp.get("state"), "completed": bool(tp.get("completed")), "typeName": tp.get("name", ""),
                    "detail": tp.get("shortDetail") or st.get("displayClock") or "", "period": st.get("period") or 0,
                    "h": {"n": h["team"].get("displayName", ""), "s": h["team"].get("shortDisplayName", ""), "g": int(h.get("score") or 0)},
                    "a": {"n": a["team"].get("displayName", ""), "s": a["team"].get("shortDisplayName", ""), "g": int(a.get("score") or 0)},
                    "iy": iy_gol(c), "ol": olaylar_al(c, str(h.get("id") or h["team"].get("id") or "")),
                    "st": {"h": istat(h), "a": istat(a)},
                })
    out = {"guncelleme": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "olaylar": olaylar, "tani": tani}
    with open(cikti, "w", encoding="utf8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(len(olaylar), "olay;", len(tani), "hata")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "canli.json")
