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
  "Avrupa Ligi": "uefa.europa", "Konferans Ligi": "uefa.europa.conf"
};
const BASLIK = ["Mac", "Pazar", "Lig", "Tarih", "Durum", "Dakika", "Periyot", "Ev", "Dep", "IY Gol", "Sonuc", "Guncelleme"];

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
function veriAl(tani) {
  if (_veri) return _veri;
  _veri = [];
  try {
    const res = UrlFetchApp.fetch("https://raw.githubusercontent.com/erkantanriverdi93-sys/tahmin-motoru/canli/canli.json?t=" + Date.now(), { muteHttpExceptions: true });
    if (res.getResponseCode() === 200) { const j = JSON.parse(res.getContentText()); _veri = j.olaylar || []; tani.push("veri " + j.guncelleme + " " + _veri.length); }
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

function canliGuncelle() {
  try { tetikDakika(); } catch (e) {}
  const ss = SpreadsheetApp.openById("1zhu0I4nBjG8A715Z9pykK0kpOP9kgF5an37cay_c43U");
  const gl = ss.getSheetByName("Gunluk");
  const veri = gl.getRange(2, 1, Math.max(1, gl.getLastRow() - 1), 19).getValues();
  const now = new Date(), bugun = tarihStr(now), dun = tarihStr(new Date(now.getTime() - 864e5));
  const secim = [];
  veri.forEach((r, i) => {
    const t = r[0] instanceof Date ? tarihStr(r[0]) : String(r[0]);
    if (r[18] && (t === bugun || t === dun) && ESPN[r[2]]) secim.push({ row: i + 2, tarih: t, lig: r[2], mac: String(r[3]), pazar: String(r[4]), sonuc: String(r[10] || "") });
  });
  if (!secim.some(x => !x.sonuc) && ss.getSheetByName("Canli") && PropertiesService.getScriptProperties().getProperty("bos") === "1") return;
  PropertiesService.getScriptProperties().setProperty("bos", secim.some(x => !x.sonuc) ? "0" : "1");
  let cs = ss.getSheetByName("Canli");
  if (!cs) cs = ss.insertSheet("Canli");
  const cache = {}, satirlar = [], goruldu = {}, tani = [`secim ${secim.length} (bugun ${bugun})`];
  secim.forEach(s => {
    const [ev, dep] = s.mac.split(" - ");
    const p = s.tarih.split("."), key = ESPN[s.lig] + p[2] + p[1] + p[0];
    const tum = veriAl(tani).filter(e => e.lig === ESPN[s.lig]);
    const gun = p[2] + p[1] + p[0];
    cache[key] = tum.filter(e => e.gun === gun).concat(tum.filter(e => e.gun !== gun));
    let best = null, bs = 0;
    cache[key].forEach(e => {
      const sh = benzer(ev, e.h.n) || benzer(ev, e.h.s);
      const sa = benzer(dep, e.a.n) || benzer(dep, e.a.s);
      if (((sh && sa) || Math.max(sh, sa) >= 2) && sh + sa > bs) { bs = sh + sa; best = e; }
    });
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
    const k = s.mac + "|" + s.pazar;
    if (goruldu[k]) return; goruldu[k] = 1;
    satirlar.push([s.mac, s.pazar, s.lig, s.tarih, durum, best.detail || "", best.period || 0, hs, as, iy, sonuc, Utilities.formatDate(now, "Europe/Amsterdam", "dd.MM.yyyy HH:mm")]);
  });
  cs.clearContents();
  cs.getRange(1, 1, 1, BASLIK.length).setValues([BASLIK]);
  if (satirlar.length) cs.getRange(2, 1, satirlar.length, BASLIK.length).setValues(satirlar);
  cs.getRange(1, 14, 1, 1).setValue("Tani");
  cs.getRange(2, 14, Math.max(1, tani.length), 1).setValues((tani.length ? tani : ["-"]).map(x => [String(x).slice(0, 500)]));
}
