/**
 * Maç Bülteni – canlı skor (Google Apps Script, Sheet'e bağlı)
 * Kurulum: script.google.com > Yeni proje > bu kodu yapıştır > kaydet > "kur" fonksiyonunu bir kez çalıştır.
 * Her 5 dakikada açık kupon seçimlerinin skorunu GitHub'daki canli.json'dan (ESPN kaynaklı) alır, "Canli" sekmesine yazar,
 * maç bitince Gunluk!K (Sonuc) boşsa Kazandi/Kaybetti yazar.
 */
const ESPN = {
  "Super Lig": "tur.1", "Premier League": "eng.1", "Championship": "eng.2",
  "Bundesliga": "ger.1", "2. Bundesliga": "ger.2", "La Liga": "esp.1",
  "Serie A": "ita.1", "Ligue 1": "fra.1", "Eredivisie": "ned.1",
  "Belcika": "bel.1", "Portekiz": "por.1",
  "Sampiyonlar Ligi": "uefa.champions", "Şampiyonlar Ligi": "uefa.champions",
  "Avrupa Ligi": "uefa.europa", "Konferans Ligi": "uefa.europa.conf",
  "FA Cup": "eng.fa", "EFL Cup": "eng.league_cup", "DFB-Pokal": "ger.dfb_pokal",
  "Copa del Rey": "esp.copa_del_rey", "Coppa Italia": "ita.coppa_italia",
  "Coupe de France": "fra.coupe_de_france", "KNVB Beker": "ned.cup",
  "Taca de Portugal": "por.taca.portugal", "Turkiye Kupasi": "tur.cup", "Belcika Kupasi": "bel.cup",
  "Kadin Sampiyonlar Ligi": "uefa.wchampions", "Kadin WSL": "eng.w.1", "Kadin Liga F": "esp.w.1",
  "Kadin Bundesliga": "ger.w.1", "Kadin Premiere Ligue": "fra.w.1", "Kadin Serie A": "ita.w.1",
  "Kadin Eredivisie": "ned.w.1"
};
const BASLIK = ["Mac", "Pazar", "Lig", "Tarih", "Durum", "Dakika", "Periyot", "Ev", "Dep", "IY Gol", "Sonuc", "Guncelleme", "Ihtimal"];
const IY_PAY = 0.45;

function kur() {
  ScriptApp.getProjectTriggers().forEach(t => { if (t.getHandlerFunction() === "canliGuncelle") ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger("canliGuncelle").timeBased().everyMinutes(5).create();
  canliGuncelle();
}

function norm(s) {
  return String(s || "").replace(/ı/g, "i").replace(/İ/g, "i").normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .toLowerCase().replace(/ß/g, "ss").replace(/[^a-z0-9 ]/g, " ")
    .replace(/\b(fc|sc|sv|cf|ac|afc|fk|sk|bsc|vfb|vfl|tsg|rb|as|ss|us|ud|cd|rc|club|de|calcio|1|04|05|09|98|1846|1899|1900|1907)\b/g, " ")
    .replace(/\s+/g, " ").trim();
}
const TAKMA = { "koln": "cologne", "bayern munchen": "bayern munich", "nurnberg": "nuremberg", "m gladbach": "monchengladbach",
  "ein frankfurt": "eintracht frankfurt", "fortuna dusseldorf": "dusseldorf", "ath madrid": "atletico madrid", "ath bilbao": "athletic club",
  "sociedad": "real sociedad", "espanol": "espanyol", "betis": "real betis", "vallecano": "rayo vallecano", "sp lisbon": "sporting cp", "sp braga": "braga",
  "man united": "manchester united", "man city": "manchester city", "nott m forest": "nottingham forest", "wolves": "wolverhampton",
  "sheffield weds": "sheffield wednesday", "sheffield utd": "sheffield united", "qpr": "queens park rangers", "west brom": "west bromwich",
  "psg": "paris saint germain", "paris sg": "paris saint germain", "st etienne": "saint etienne", "inter": "internazionale",
  "st gilloise": "union st gilloise", "st truiden": "sint truiden", "nijmegen": "nec", "for sittard": "fortuna sittard",
  "goztep": "goztepe", "buyuksehyr": "basaksehir", "istanbulspor": "istanbulspor" };
function benzer(a, b) {
  a = norm(a); b = norm(b); a = TAKMA[a] || a; b = TAKMA[b] || b;
  if (!a || !b) return 0;
  if (a === b) return 3;
  if (a.includes(b) || b.includes(a)) return 2;
  const ta = a.split(" ").filter(x => x.length >= 4), tb = b.split(" ").filter(x => x.length >= 4);
  if (ta.some(x => tb.some(y => x === y || x.slice(0, 5) === y.slice(0, 5)))) return 1;
  return 0;
}
let _veri = null;
var _ghBildirim = 0;
// GitHub Action son 40 dk içinde bildirim gönderiyorsa maç bildirimlerini o yapar
function ghAktif() { return _ghBildirim && (Date.now() / 1000 - _ghBildirim) < 2400; }
function veriAl(tani) {
  if (_veri) return _veri;
  _veri = [];
  try {
    const res = UrlFetchApp.fetch("https://raw.githubusercontent.com/erkantanriverdi93-sys/tahmin-motoru/canli/canli.json?t=" + Date.now(), { muteHttpExceptions: true });
    if (res.getResponseCode() === 200) { const j = JSON.parse(res.getContentText()); _veri = j.olaylar || []; _ghBildirim = j.bildirim || 0; tani.push("veri " + j.guncelleme + " " + _veri.length); }
    else tani.push("veri " + res.getResponseCode());
  } catch (e) { tani.push("veri hata " + e); }
  return _veri;
}
function tarihStr(d) { return Utilities.formatDate(d, "Europe/Amsterdam", "dd.MM.yyyy"); }

function tetikDakika() {
  // Yükleyicinin 5 dk'lık tetikleyicisini bir kez 1 dk'ya çevirir.
  const pr = PropertiesService.getScriptProperties();
  if (pr.getProperty("tetik") === "1dk") return;
  const fn = ScriptApp.getProjectTriggers().map(t => t.getHandlerFunction())[0] || "calis";
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger(fn).timeBased().everyMinutes(1).create();
  pr.setProperty("tetik", "1dk");
}

const PZ_AD = { "KG Var": "KG Var", "KG Yok": "KG Yok", "IY 1.5 Ust": "İY 1.5 Üst", "IY 2.5 Ust": "İY 2.5 Üst",
  "MS 2.5 Ust": "MS 2.5 Üst", "MS 3.5 Ust": "MS 3.5 Üst", "MS 4.5 Ust": "MS 4.5 Üst", "MS 5.5 Ust": "MS 5.5 Üst", "MS 6.5 Ust": "MS 6.5 Üst" };

function konu() {
  const pr = PropertiesService.getScriptProperties();
  let k = pr.getProperty("ntfy");
  if (!k) { k = "macbulteni-" + Utilities.getUuid().replace(/-/g, "").slice(0, 16); pr.setProperty("ntfy", k); }
  return k;
}

// ntfy, Google'ın ortak IP'lerinden gelen isteklere bazen 429 verir: birkaç kez dene
function ntfyPost(url, opt) {
  let kod = 0;
  for (let i = 0; i < 4; i++) {
    try { kod = UrlFetchApp.fetch(url, Object.assign({ method: "post", muteHttpExceptions: true }, opt)).getResponseCode(); } catch (e) { kod = -1; }
    if (kod === 200) return kod;
    Utilities.sleep(1500 * (i + 1));
  }
  return kod;
}
function bildir(baslik, mesaj, oncelik) {
  ntfyPost("https://ntfy.sh/", { contentType: "application/json",
    payload: JSON.stringify({ topic: konu(), title: baslik, message: mesaj, priority: oncelik || 4, tags: ["soccer"] }) });
}

// Maç başına önceki durumla karşılaştırıp bildirim gönderir.
function bildirimler(mac, e, secimler, sessiz) {
  const pr = PropertiesService.getScriptProperties(), key = "d_" + mac;
  const once = JSON.parse(pr.getProperty(key) || "null");
  const ol = e.ol || [];
  const simdi = { st: e.state, c: e.completed, tn: e.typeName, hs: e.h.g, as: e.a.g, n: ol.length, r: {} };
  secimler.forEach(x => { simdi.r[x.pazar] = x.sonuc; });
  pr.setProperty(key, JSON.stringify(simdi));
  if (!once || sessiz) return;
  const [ev, dep] = mac.split(" - "), skor = `${ev} ${simdi.hs}-${simdi.as} ${dep}`, dk = e.detail || "";
  if (once.st === "pre" && simdi.st === "in") bildir("▶️ Başladı", mac, 4);
  if (/POSTPONED|CANCELED|ABANDONED|SUSPENDED/.test(simdi.tn) && simdi.tn !== once.tn) bildir("⛔ İptal / ertelendi", mac, 5);
  ol.slice(once.n || 0).forEach(o => {
    const kim = o.k === "h" ? ev : dep;
    if (o.g) bildir(/enalty/.test(o.t) ? `⚽ Penaltı golü ${o.m}` : `⚽ GOL ${o.m}`, `${kim} · ${skor}`, 5);
    else if (/enalty/.test(o.t)) bildir(`❌ Penaltı kaçtı ${o.m}`, `${kim} · ${skor}`, 5);
    else if (/Red Card/.test(o.t)) bildir(`🟥 Kırmızı kart ${o.m}`, `${kim} · ${skor}`, 4);
  });
  if (simdi.hs + simdi.as < once.hs + once.as) bildir("🚫 Gol iptal", `${skor} · ${dk}`, 5);
  else if (simdi.hs + simdi.as > once.hs + once.as && ol.length === (once.n || 0)) bildir(`⚽ GOL ${dk}`, skor, 5);
  Object.keys(simdi.r).forEach(pz => {
    const a = once.r ? once.r[pz] : "", b = simdi.r[pz];
    if (b && b !== a) bildir(b === "Kazandi" ? `✅ Tuttu: ${PZ_AD[pz] || pz}` : `❌ Yattı: ${PZ_AD[pz] || pz}`, `${skor} · ${dk}`, 4);
  });
  if (simdi.c && !once.c) bildir("🏁 Maç bitti", skor, 3);
}

function poisUst(lam, k) { // P(N >= k)
  if (k <= 0) return 1;
  let t = Math.exp(-lam), c = t;
  for (let i = 1; i < k; i++) { t *= lam / i; c += t; }
  return Math.max(0, 1 - c);
}
function dakika(e) {
  if (e.state === "pre") return 0;
  if (e.typeName === "STATUS_HALFTIME") return 45;
  let m = parseInt(String(e.detail || ""), 10);
  if (isNaN(m)) m = (e.period || 0) >= 2 ? 46 : 0;
  if ((e.period || 0) >= 2 && m < 46) m = 46;
  return Math.min(90, Math.max(0, m));
}
// Canlı tutma ihtimali (Poisson, kalan süre)
function canliIhtimal(pz, e, lh, la, sonuc, onceden) {
  if (sonuc === "Kazandi") return 1;
  if (sonuc === "Kaybetti") return 0;
  if (!e || e.state === "pre") return onceden;
  const t = dakika(e), kalan = Math.max(0, 93 - t) / 93;
  const rh = lh * kalan, ra = la * kalan, hs = e.h.g, as = e.a.g;
  const line = parseFloat((pz.match(/(\d\.5)/) || [])[1]);
  if (pz === "KG Var") return (hs > 0 ? 1 : 1 - Math.exp(-rh)) * (as > 0 ? 1 : 1 - Math.exp(-ra));
  if (pz === "KG Yok") {
    if (hs > 0 && as > 0) return 0;
    if (hs > 0) return Math.exp(-ra);
    if (as > 0) return Math.exp(-rh);
    return 1 - (1 - Math.exp(-rh)) * (1 - Math.exp(-ra));
  }
  if (pz.indexOf("IY") === 0) {
    if ((e.period || 0) >= 2 || e.typeName === "STATUS_HALFTIME") return (e.iy || 0) > line ? 1 : 0;
    const kiy = Math.max(0, 47 - t) / 47;
    return poisUst((lh + la) * IY_PAY * kiy, Math.floor(line) + 1 - (e.iy || 0));
  }
  return poisUst(rh + ra, Math.floor(line) + 1 - hs - as);
}
function haftaOku(ss) {
  const sh = ss.getSheetByName("Hafta"), xg = {}, satir = [];
  if (!sh) return { xg, satir };
  sh.getRange(2, 1, Math.max(1, sh.getLastRow() - 1), 13).getValues().forEach(r => {
    const t = r[0] instanceof Date ? tarihStr(r[0]) : String(r[0]);
    const m = String(r[12] || "").match(/([\d.]+)\s*-\s*([\d.]+)/);
    if (m) xg[norm(r[3]) + "|" + norm(r[4])] = [parseFloat(m[1]), parseFloat(m[2])];
    const saat = r[1] instanceof Date ? Utilities.formatDate(r[1], "Europe/Amsterdam", "HH:mm") : String(r[1] || "");
    satir.push({ tarih: t, saat, lig: String(r[2]), ev: String(r[3]), dep: String(r[4]) });
  });
  return { xg, satir };
}
// Bugün/dün başlama saati şu andan [-140 dk, +10 dk] aralığında maç var mı?
function aktifMi(satir, now) {
  return satir.some(x => {
    const p = x.tarih.split("."), h = x.saat.split(":");
    if (p.length < 3 || h.length < 2) return false;
    const ko = Utilities.parseDate(`${p[2]}-${p[1]}-${p[0]} ${h[0]}:${h[1]}`, "Europe/Amsterdam", "yyyy-MM-dd HH:mm").getTime();
    const d = (now.getTime() - ko) / 60000;
    return d > -10 && d < 140;
  });
}
function eslestir(evler, ev, dep) {
  let best = null, bs = 0;
  evler.forEach(e => {
    const sh = benzer(ev, e.h.n) || benzer(ev, e.h.s);
    const sa = benzer(dep, e.a.n) || benzer(dep, e.a.s);
    if (((sh && sa) || Math.max(sh, sa) >= 2) && sh + sa > bs) { bs = sh + sa; best = e; }
  });
  return best;
}
function yuzde(v) { const n = parseFloat(String(v).replace("%", "").replace(",", ".")); return isNaN(n) ? NaN : (String(v).includes("%") || n > 1 ? n / 100 : n); }

// Açık kuponların canlı tutma ihtimali ve adil (cash out) değeri
function kuponDegerleri(ss, veri, ihtimal) {
  const ks = ss.getSheetByName("Kuponlar"), out = [];
  if (!ks) return out;
  const pr = PropertiesService.getScriptProperties();
  ks.getRange(2, 1, Math.max(1, ks.getLastRow() - 1), 15).getValues().forEach(r => {
    const id = String(r[0] || ""); if (!id || (r[14] !== "" && r[14] !== null)) return;
    const bacak = []; veri.forEach((g, i) => { if (String(g[18]) === id) bacak.push({ row: i + 2, g }); });
    if (!bacak.length) return;
    let p = 1, kalan = 0, bilinmeyen = 0;
    bacak.forEach(b => {
      const k = String(b.g[10] || "");
      if (k === "Kazandi" || k === "Iade") return;
      if (k === "Kaybetti") { p = 0; return; }
      let x = ihtimal[b.row];
      if (x === undefined || isNaN(x)) { x = yuzde(b.g[5]); bilinmeyen++; }
      if (isNaN(x)) x = 0.5;
      if (x < 1) kalan++;
      p *= x;
    });
    const tutar = Number(String(r[5]).replace(",", ".")) || 0, oran = Number(String(r[4]).replace(",", ".")) || 0;
    const adil = Math.round(tutar * oran * p * 100) / 100;
    const acik = String(r[10] || "") === "Acik" || (p > 0 && p < 1);
    if (!acik) return;
    out.push([id, Math.round(p * 10000) / 10000, adil, tutar, oran, kalan]);
    // Bildirim: tek bacak kaldıysa (cash out anı) ve kupon ihtimali büyük değiştiyse
    const once = JSON.parse(pr.getProperty("k_" + id) || "null");
    pr.setProperty("k_" + id, JSON.stringify({ p, kalan }));
    if (!once || p === 0 && once.p === 0) return;
    const fmt = v => v.toLocaleString("tr-TR", { maximumFractionDigits: 2 });
    if (p === 0 && once.p > 0) bildir(`💥 Kupon yattı`, id, 4);
    else if (kalan === 1 && once.kalan > 1) bildir(`💰 Tek maç kaldı · cash out kontrol et`, `${id} · tutma %${fmt(p * 100)} · teklif ≥ ${fmt(adil)} € ise al`, 5);
    else if (p > 0 && Math.abs(p - once.p) / Math.max(once.p, 1e-6) >= 0.3) bildir(`💰 Kupon değeri ${fmt(adil)} €`, `${id} · tutma %${fmt(p * 100)} · teklif ≥ ${fmt(adil)} € ise cash out`, 4);
  });
  return out;
}

// Gece 23:30'dan sonra, maçlar bitince bir kez: günün özeti bildirimi
const BASE = ["KG Var", "IY 1.5 Ust", "IY 2.5 Ust", "MS 2.5 Ust", "MS 3.5 Ust", "MS 4.5 Ust", "MS 5.5 Ust", "MS 6.5 Ust"];
const OFF = { a: 14, b: 22, c: 31 }, UCOL = { "IY 2.5 Ust": 40, "MS 2.5 Ust": 41, "MS 4.5 Ust": 42 };
const GUCLU = { "KG Var": .628, "KG Yok": .65, "IY 1.5 Ust": .471, "IY 2.5 Ust": .212, "MS 2.5 Ust": .678, "MS 3.5 Ust": .488, "MS 4.5 Ust": .312, "MS 5.5 Ust": .174, "MS 6.5 Ust": .087 };
function pSis(r, m, k) {
  if (m === "KG Yok") { const v = pSis(r, "KG Var", k); return isNaN(v) ? NaN : 1 - v; }
  const i = BASE.indexOf(m); return i < 0 ? NaN : parseFloat(r[OFF[k] + i]);
}
function sonucHesap(m, e) {
  const hs = e.h.g, as = e.a.g, line = parseFloat((m.match(/(\d\.5)/) || [])[1]);
  if (m === "KG Var") return hs > 0 && as > 0 ? 1 : 0;
  if (m === "KG Yok") return hs > 0 && as > 0 ? 0 : 1;
  if (m.indexOf("IY") === 0) return (e.iy || 0) > line ? 1 : 0;
  return hs + as > line ? 1 : 0;
}
function gunOzeti(ss, now, bugun, tani) {
  const pr = PropertiesService.getScriptProperties();
  if (pr.getProperty("ozet") === bugun || Number(Utilities.formatDate(now, "Europe/Amsterdam", "HHmm")) < 2330) return;
  const ma = ss.getSheetByName("Model Ayarlari"), UZ = {}, CUT = {}, K = { Atlas: "a", Nabiz: "b", Kivilcim: "c" };
  if (ma) ma.getRange(2, 1, Math.max(1, ma.getLastRow() - 1), 3).getValues().forEach(x => { if (K[x[1]]) UZ[x[0]] = K[x[1]]; const t = parseFloat(x[2]); if (t > 0 && t < 1) CUT[x[0]] = t; });
  const sh = ss.getSheetByName("Hafta");
  const rows = sh.getRange(2, 1, Math.max(1, sh.getLastRow() - 1), 43).getValues().filter(r => (r[0] instanceof Date ? tarihStr(r[0]) : String(r[0])) === bugun && ESPN[r[2]]);
  const sonuc = r => { const e = eslestir(veriAl(tani).filter(x => x.lig === ESPN[r[2]]), String(r[3]), String(r[4])); return e && e.completed ? e : null; };
  const say = { g: [0, 0], a: [0, 0], b: [0, 0], c: [0, 0] };
  const ekle = (k, m, r) => { const e = sonuc(r); if (!e) return; say[k][1]++; say[k][0] += sonucHesap(m, e); };
  // Uygulamanın Canlı sekmesinde gösterdiği liste varsa onu kullan (aynı seçimler)
  const gs = ss.getSheetByName("Gunun Secimleri");
  const kayit = gs ? gs.getRange(2, 1, Math.max(1, gs.getLastRow() - 1), 5).getValues().filter(x => String(x[0]) === bugun) : [];
  if (kayit.length) {
    kayit.forEach(x => { const r = rows.find(y => String(y[3]) === String(x[2]) && String(y[4]) === String(x[3])); if (r && say[x[1]]) ekle(x[1], String(x[4]), r); });
  } else Object.keys(CUT).forEach(m => {
    const k = UZ[m]; if (!k) return;
    rows.map(r => ({ r, p: pSis(r, m, k) })).filter(x => x.p >= CUT[m]).sort((a, b) => b.p - a.p).slice(0, 5).forEach(x => ekle(k, m, x.r));
    rows.forEach(r => {
      const u = UCOL[m] !== undefined ? parseFloat(r[UCOL[m]]) : NaN, p = isNaN(u) ? pSis(r, m, k) : u;
      if (GUCLU[m] && p >= GUCLU[m] && ["a", "b", "c"].some(j => pSis(r, m, j) >= CUT[m])) ekle("g", m, r);
    });
  });
  if (!say.g[1] && !say.a[1] && !say.b[1] && !say.c[1]) return;
  const f = x => x[1] ? `${x[0]}/${x[1]}` : "–";
  let msg = `💪 Güçlü ${f(say.g)} · Atlas ${f(say.a)} · Nabız ${f(say.b)} · Kıvılcım ${f(say.c)}`;
  const ks = ss.getSheetByName("Kuponlar");
  if (ks) ks.getRange(2, 1, Math.max(1, ks.getLastRow() - 1), 15).getValues().forEach(r => {
    const t = r[1] instanceof Date ? tarihStr(r[1]) : String(r[1]);
    if (t === bugun && r[0] && r[14] !== "" && r[14] !== null) { const n = Number(r[14]) - Number(r[5]); msg += `\n${r[0]}: 💸 cash out (${n >= 0 ? "+" : ""}${n.toFixed(2)} €)`; return; }
    if (t === bugun && r[0]) msg += `\n${r[0]}: ${r[10] === "Kazandi" ? "✅ kazandı" : r[10] === "Kaybetti" ? "❌ kaybetti" : r[10]} (${Number(r[12]) >= 0 ? "+" : ""}${Number(r[12] || 0).toFixed(2)} €)`;
  });
  bildir(`📊 Günün özeti ${bugun.slice(0, 5)}`, msg, 3);
  pr.setProperty("ozet", bugun);
}

function canliGuncelle() {
  try { tetikDakika(); } catch (e) {}
  const ss = SpreadsheetApp.openById("1zhu0I4nBjG8A715Z9pykK0kpOP9kgF5an37cay_c43U");
  const gl = ss.getSheetByName("Gunluk");
  const veri = gl.getRange(2, 1, Math.max(1, gl.getLastRow() - 1), 19).getValues();
  const now = new Date(), bugun = tarihStr(now), dun = tarihStr(new Date(now.getTime() - 864e5));
  const secim = [];
  veri.forEach((r, i) => {
    const t = r[0] instanceof Date ? tarihStr(r[0]) : String(r[0]);
    if (r[18] && (t === bugun || t === dun) && ESPN[r[2]]) secim.push({ row: i + 2, tarih: t, lig: r[2], mac: String(r[3]), pazar: String(r[4]), sonuc: String(r[10] || ""), model: yuzde(r[5]), id: String(r[18]) });
  });
  const hf = haftaOku(ss);
  try { gunOzeti(ss, now, bugun, []); } catch (e) {}
  const pr0 = PropertiesService.getScriptProperties();
  if (!aktifMi(hf.satir, now) && pr0.getProperty("bos") === "1" && ss.getSheetByName("Canli")) return;
  pr0.setProperty("bos", aktifMi(hf.satir, now) ? "0" : "1");
  if (!ss.getSheetByName("Gunun Secimleri")) ss.insertSheet("Gunun Secimleri").getRange(1, 1, 1, 5).setValues([["Tarih", "Liste", "Ev", "Dep", "Pazar"]]);
  let cs = ss.getSheetByName("Canli");
  if (!cs) cs = ss.insertSheet("Canli");
  const xg = hf.xg, ihtimal = {};
  const cache = {}, satirlar = [], goruldu = {}, macOlay = {}, tani = [`secim ${secim.length} (bugun ${bugun})`];
  secim.forEach(s => {
    const [ev, dep] = s.mac.split(" - ");
    const p = s.tarih.split("."), key = ESPN[s.lig] + p[2] + p[1] + p[0];
    const tum = veriAl(tani).filter(e => e.lig === ESPN[s.lig]);
    const gun = p[2] + p[1] + p[0];
    cache[key] = tum.filter(e => e.gun === gun).concat(tum.filter(e => e.gun !== gun));
    const best = eslestir(cache[key], ev, dep);
    if (!best) { tani.push(`eslesmedi: ${s.mac} [${cache[key].map(e => e.name).join("; ").slice(0, 300)}]`); return; }
    const iy = best.iy || 0, hs = best.h.g, as = best.a.g;
    const bitti = best.completed === true && !/POSTPONED|CANCELED|ABANDONED|SUSPENDED/.test(best.typeName || "");
    const durum = bitti ? "Bitti" : best.state === "in" ? "Canli" : best.state === "pre" ? "Baslamadi" : "Ertelendi";
    const iyBitti = bitti || (best.period || 0) >= 2 || best.typeName === "STATUS_HALFTIME";
    let sonuc = "";
    const pz = s.pazar, line = parseFloat((pz.match(/(\d\.5)/) || [])[1]);
    if (durum !== "Baslamadi" && durum !== "Ertelendi") {
      if (pz === "KG Var") sonuc = hs > 0 && as > 0 ? "Kazandi" : bitti ? "Kaybetti" : "";
      else if (pz === "KG Yok") sonuc = hs > 0 && as > 0 ? "Kaybetti" : bitti ? "Kazandi" : "";
      else if (pz.indexOf("IY") === 0) sonuc = iy > line ? "Kazandi" : iyBitti ? "Kaybetti" : "";
      else if (pz.indexOf("MS") === 0) sonuc = hs + as > line ? "Kazandi" : bitti ? "Kaybetti" : "";
    }
    if (bitti && sonuc && !s.sonuc) gl.getRange(s.row, 11).setValue(sonuc);
    (macOlay[s.mac] = macOlay[s.mac] || { e: best, sec: [] }).sec.push({ pazar: s.pazar, sonuc });
    const lam = xg[norm(ev) + "|" + norm(dep)] || [1.45, 1.2];
    const pr = canliIhtimal(s.pazar, best, lam[0], lam[1], sonuc || (s.sonuc === "Kazandi" || s.sonuc === "Kaybetti" ? s.sonuc : ""), isNaN(s.model) ? NaN : s.model);
    ihtimal[s.row] = pr;
    const k = s.mac + "|" + s.pazar;
    if (goruldu[k]) return; goruldu[k] = 1;
    satirlar.push([s.mac, s.pazar, s.lig, s.tarih, durum, best.detail || "", best.period || 0, hs, as, iy, sonuc, Utilities.formatDate(now, "Europe/Amsterdam", "dd.MM.yyyy HH:mm"), isNaN(pr) ? "" : Math.round(pr * 1000) / 1000]);
  });
  const sessiz = ghAktif();
  Object.keys(macOlay).forEach(m => bildirimler(m, macOlay[m].e, macOlay[m].sec, sessiz));
  if (sessiz) tani.push("bildirimler GitHub'dan");
  // Kupon maç listesini GitHub Action'a gizli konu üzerinden bildir
  try {
    const liste = [];
    Object.keys(macOlay).forEach(m => macOlay[m].sec.forEach(x => liste.push({ id: String(macOlay[m].e.id), mac: m, pazar: x.pazar })));
    const js = JSON.stringify({ maclar: liste }), prl = PropertiesService.getScriptProperties();
    const eski = Number(prl.getProperty("liste_t") || 0);
    if (liste.length && (prl.getProperty("liste_h") !== js || !/^200/.test(prl.getProperty("liste_kod") || "") || Date.now() - eski > 6 * 3600 * 1000)) {
      const kod = ntfyPost("https://ntfy.sh/" + konu() + "-liste", { payload: js, contentType: "text/plain; charset=utf-8" });
      prl.setProperty("liste_kod", String(kod) + " " + Utilities.formatDate(new Date(), "Europe/Amsterdam", "HH:mm"));
      if (kod === 200) { prl.setProperty("liste_h", js); prl.setProperty("liste_t", String(Date.now())); }
    }
    tani.push("liste " + liste.length + " · ntfy " + (prl.getProperty("liste_kod") || "-"));
    // Aynı liste "Bildirim Liste" sekmesine de yazılır (web'de CSV olarak yayınlanırsa GitHub buradan okur)
    let bl = ss.getSheetByName("Bildirim Liste");
    if (!bl) bl = ss.insertSheet("Bildirim Liste");
    const lv = [["id", "mac", "pazar"]].concat(liste.map(x => [x.id, x.mac, x.pazar]));
    if (prl.getProperty("bl_h") !== js) { bl.clearContents(); bl.getRange(1, 1, lv.length, 3).setValues(lv); prl.setProperty("bl_h", js); }
  } catch (e) { tani.push("liste hata " + e); }
  const kup = kuponDegerleri(ss, veri, ihtimal);
  const maclar = [];
  hf.satir.filter(x => x.tarih === bugun && ESPN[x.lig]).forEach(x => {
    const evs = veriAl(tani).filter(e => e.lig === ESPN[x.lig]);
    const e = eslestir(evs, x.ev, x.dep);
    if (!e || e.state === "pre") return;
    const bit = e.completed === true && !/POSTPONED|CANCELED|ABANDONED|SUSPENDED/.test(e.typeName || "");
    const du = bit ? "Bitti" : e.state === "in" ? "Canli" : "Ertelendi";
    const st = e.st || {}, sh = st.h || {}, sa = st.a || {}, v = z => (z === undefined || z === null ? "" : z);
    maclar.push([x.ev, x.dep, du, e.detail || "", e.period || 0, e.h.g, e.a.g, e.iy || 0, v(sh.is), v(sa.is), v(sh.s), v(sa.s)]);
  });
  cs.clearContents();
  cs.getRange(1, 1, 1, BASLIK.length).setValues([BASLIK]);
  if (satirlar.length) cs.getRange(2, 1, satirlar.length, BASLIK.length).setValues(satirlar);
  cs.getRange(1, 14, 1, 1).setValue("Tani");
  cs.getRange(1, 16, 1, 1).setValue("Bildirim: ntfy " + konu());
  cs.getRange(1, 25, 1, 12).setValues([["Ev", "Dep", "Durum", "Dakika", "Periyot", "Ev gol", "Dep gol", "IY gol", "Ev isabetli", "Dep isabetli", "Ev sut", "Dep sut"]]);
  if (maclar.length) cs.getRange(2, 25, maclar.length, 12).setValues(maclar);
  cs.getRange(1, 18, 1, 6).setValues([["Kupon", "Tutma", "Adil deger", "Tutar", "Oran", "Kalan"]]);
  if (kup.length) cs.getRange(2, 18, kup.length, 6).setValues(kup);
  cs.getRange(2, 14, Math.max(1, tani.length), 1).setValues((tani.length ? tani : ["-"]).map(x => [String(x).slice(0, 500)]));
}
