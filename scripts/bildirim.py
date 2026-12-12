"""Kupon maçları için anlık ntfy bildirimi (GitHub Action içinde, her döngüde).

Kupon maçlarının listesini Apps Script, gizli konunun "-liste" ekli kopyasına yazar:
  {"maclar": [{"id": <ESPN id>, "mac": "Ev - Dep", "pazar": "IY 1.5 Ust"}, ...]}
Bildirim konusu repoda yer almaz; NTFY ortam değişkeninden (GitHub secret) gelir.
Kullanım: python bildirim.py canli.json durum.json
"""
import json, os, re, sys, time, urllib.request

PZ_AD = {"KG Var": "KG Var", "KG Yok": "KG Yok", "IY 1.5 Ust": "İY 1.5 Üst", "IY 2.5 Ust": "İY 2.5 Üst",
         "MS 2.5 Ust": "MS 2.5 Üst", "MS 3.5 Ust": "MS 3.5 Üst", "MS 4.5 Ust": "MS 4.5 Üst",
         "MS 5.5 Ust": "MS 5.5 Üst", "MS 6.5 Ust": "MS 6.5 Üst"}
IPTAL = re.compile(r"POSTPONED|CANCELED|ABANDONED|SUSPENDED")


def gonder(konu, baslik, mesaj, oncelik=4):
    body = json.dumps({"topic": konu, "title": baslik, "message": mesaj, "priority": oncelik, "tags": ["soccer"]}).encode()
    req = urllib.request.Request("https://ntfy.sh/", data=body, headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=10).read()
    except Exception as e:  # noqa: BLE001
        print("ntfy hata", e)


def liste_al(konu, durum):
    """Kupon maç listesini en fazla dakikada bir okur: önce LISTE (web'de yayınlanan CSV), yoksa ntfy."""
    if time.time() - durum.get("liste_t", 0) < 60:
        return durum.get("liste", [])
    durum["liste_t"] = time.time()
    url = os.environ.get("LISTE", "").strip()
    if url:
        try:
            import csv, io
            req = urllib.request.Request(url + ("&" if "?" in url else "?") + f"t={int(time.time())}", headers={"User-Agent": "tahmin-motoru"})
            satir = list(csv.DictReader(io.StringIO(urllib.request.urlopen(req, timeout=15).read().decode("utf-8"))))
            durum["liste"] = [{"id": r.get("id", ""), "mac": r.get("mac", ""), "pazar": r.get("pazar", "")} for r in satir if r.get("id")]
            durum["liste_n"] = f"csv {len(satir)}"
            return durum["liste"]
        except Exception as e:  # noqa: BLE001
            durum["liste_hata"] = "csv " + type(e).__name__
    try:
        req = urllib.request.Request(f"https://ntfy.sh/{konu}-liste/json?poll=1&since=24h", headers={"User-Agent": "tahmin-motoru"})
        satirlar = urllib.request.urlopen(req, timeout=10).read().decode().strip().splitlines()
        msj = [json.loads(s) for s in satirlar if s.strip()]
        msj = [m for m in msj if m.get("event") == "message"]
        durum["liste_n"] = len(msj)
        if msj:
            durum["liste"] = json.loads(msj[-1]["message"]).get("maclar", [])
    except Exception as e:  # noqa: BLE001
        print("liste hata", e)
        durum["liste_hata"] = type(e).__name__
    return durum.get("liste", [])


def sonuc(pz, e):
    hs, as_, iy = e["h"]["g"], e["a"]["g"], e.get("iy") or 0
    bitti = e.get("completed") and not IPTAL.search(e.get("typeName") or "")
    if e.get("state") == "pre" or IPTAL.search(e.get("typeName") or ""):
        return ""
    iy_bitti = bitti or (e.get("period") or 0) >= 2 or e.get("typeName") == "STATUS_HALFTIME"
    m = re.search(r"(\d\.5)", pz)
    line = float(m.group(1)) if m else 0
    if pz == "KG Var":
        return "Kazandi" if hs > 0 and as_ > 0 else ("Kaybetti" if bitti else "")
    if pz == "KG Yok":
        return "Kaybetti" if hs > 0 and as_ > 0 else ("Kazandi" if bitti else "")
    if pz.startswith("IY"):
        return "Kazandi" if iy > line else ("Kaybetti" if iy_bitti else "")
    if pz.startswith("MS"):
        return "Kazandi" if hs + as_ > line else ("Kaybetti" if bitti else "")
    return ""


def mac_bildir(konu, mac, e, pazarlar, once):
    ol = e.get("ol") or []
    simdi = {"st": e.get("state"), "c": bool(e.get("completed")), "tn": e.get("typeName") or "",
             "hs": e["h"]["g"], "as": e["a"]["g"], "n": len(ol), "r": {p: sonuc(p, e) for p in pazarlar}}
    if not once:
        return simdi
    ev, dep = (mac.split(" - ") + [""])[:2]
    skor, dk = f"{ev} {simdi['hs']}-{simdi['as']} {dep}", e.get("detail") or ""
    if once["st"] == "pre" and simdi["st"] == "in":
        gonder(konu, "▶️ Başladı", mac, 4)
    if IPTAL.search(simdi["tn"]) and simdi["tn"] != once["tn"]:
        gonder(konu, "⛔ İptal / ertelendi", mac, 5)
    for o in ol[once.get("n", 0):]:
        kim = ev if o.get("k") == "h" else dep
        if o.get("g"):
            gonder(konu, f"⚽ Penaltı golü {o['m']}" if "enalty" in o["t"] else f"⚽ GOL {o['m']}", f"{kim} · {skor}", 5)
        elif "enalty" in o["t"]:
            gonder(konu, f"❌ Penaltı kaçtı {o['m']}", f"{kim} · {skor}", 5)
        elif "Red Card" in o["t"]:
            gonder(konu, f"🟥 Kırmızı kart {o['m']}", f"{kim} · {skor}", 4)
    if simdi["hs"] + simdi["as"] < once["hs"] + once["as"]:
        gonder(konu, "🚫 Gol iptal", f"{skor} · {dk}", 5)
    elif simdi["hs"] + simdi["as"] > once["hs"] + once["as"] and len(ol) == once.get("n", 0):
        gonder(konu, f"⚽ GOL {dk}", skor, 5)
    for pz, b in simdi["r"].items():
        a = (once.get("r") or {}).get(pz, "")
        if b and b != a:
            gonder(konu, f"✅ Tuttu: {PZ_AD.get(pz, pz)}" if b == "Kazandi" else f"❌ Yattı: {PZ_AD.get(pz, pz)}", f"{skor} · {dk}", 4)
    if simdi["c"] and not once["c"]:
        gonder(konu, "🏁 Maç bitti", skor, 3)
    return simdi


def main(canli, durum_yolu):
    konu = os.environ.get("NTFY", "").strip().strip("/")
    konu = re.sub(r"^(https?://)?(www\.)?ntfy\.sh/", "", konu).split("/")[0].strip()
    if not konu:
        veri = json.load(open(canli, encoding="utf8"))
        veri["bildirim_tani"] = "NTFY secret yok"
        json.dump(veri, open(canli, "w", encoding="utf8"), ensure_ascii=False, separators=(",", ":"))
        return
    try:
        durum = json.load(open(durum_yolu, encoding="utf8"))
    except Exception:  # noqa: BLE001
        durum = {}
    veri = json.load(open(canli, encoding="utf8"))
    olay = {str(e["id"]): e for e in veri.get("olaylar", [])}
    liste = liste_al(konu, durum)
    maclar = {}
    for x in liste:
        maclar.setdefault(str(x.get("id")), {"mac": x.get("mac", ""), "pz": []})["pz"].append(x.get("pazar", ""))
    m_durum = durum.setdefault("m", {})
    for eid, x in maclar.items():
        if eid in olay:
            m_durum[eid] = mac_bildir(konu, x["mac"], olay[eid], x["pz"], m_durum.get(eid))
    veri["bildirim_tani"] = (f"liste {len(liste)} secim, {sum(1 for e in maclar if e in olay)} mac eslesti; "
                             f"ntfy mesaj {durum.get('liste_n')}, hata {durum.get('liste_hata', '-')}; "
                             f"konu onek {konu.startswith('macbulteni-')} uzunluk {len(konu)}")
    # Apps Script bu alanı görünce maç bildirimlerini göndermez (çift bildirim olmasın)
    if liste:
        veri["bildirim"] = int(time.time())
    json.dump(veri, open(canli, "w", encoding="utf8"), ensure_ascii=False, separators=(",", ":"))
    json.dump(durum, open(durum_yolu, "w", encoding="utf8"), ensure_ascii=False)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "canli.json", sys.argv[2] if len(sys.argv) > 2 else "bildirim_durum.json")
