/**
 * Maç Bülteni – canlı skor (Google Apps Script, Sheet'e bağlı)
 * Kurulum: script.google.com > Yeni proje > bu kodu yapıştır > kaydet > "kur" fonksiyonunu bir kez çalıştır.
 * Her 5 dakikada açık kupon seçimlerinin skorunu ESPN'den alır, "Canli" sekmesine yazar,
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
function tarihStr(d) { return Utilities.formatDate(d, "Europe/Amsterdam", "dd.MM.yyyy"); }

function canliGuncelle() {
  const ss = SpreadsheetApp.openById("1zhu0I4nBjG8A715Z9pykK0kpOP9kgF5an37cay_c43U");
  const gl = ss.getSheetByName("Gunluk");
  const veri = gl.getRange(2, 1, Math.max(1, gl.getLastRow() - 1), 19).getValues();
  const now = new Date(), bugun = tarihStr(now), dun = tarihStr(new Date(now.getTime() - 864e5));
  const secim = [];
  veri.forEach((r, i) => {
    const t = r[0] instanceof Date ? tarihStr(r[0]) : String(r[0]);
    if (r[18] && (t === bugun || t === dun) && ESPN[r[2]]) secim.push({ row: i + 2, tarih: t, lig: r[2], mac: String(r[3]), pazar: String(r[4]), sonuc: String(r[10] || "") });
  });
  let cs = ss.getSheetByName("Canli");
  if (!cs) cs = ss.insertSheet("Canli");
  const cache = {}, satirlar = [], goruldu = {}, tani = [`secim ${secim.length} (bugun ${bugun})`];
  secim.forEach(s => {
    const [ev, dep] = s.mac.split(" - ");
    const p = s.tarih.split("."), key = ESPN[s.lig] + p[2] + p[1] + p[0];
    if (!cache[key]) {
      cache[key] = [];
      const base = `https://site.api.espn.com/apis/site/v2/sports/soccer/${ESPN[s.lig]}/scoreboard`;
      for (const url of [`${base}?dates=${p[2]}${p[1]}${p[0]}`, base]) {
        try {
          const res = UrlFetchApp.fetch(url, { muteHttpExceptions: true });
          const code = res.getResponseCode();
          const evs = code === 200 ? (JSON.parse(res.getContentText()).events || []) : [];
          tani.push(`${ESPN[s.lig]} ${url === base ? "bugun" : "tarih"} ${code} ${evs.length}`);
          evs.forEach(e => { if (!cache[key].some(x => x.id === e.id)) cache[key].push(e); });
          if (evs.length) break;
        } catch (e) { tani.push(`${ESPN[s.lig]} hata ${e}`); }
      }
    }
    let best = null, bs = 0;
    cache[key].forEach(e => {
      const c = e.competitions[0], h = c.competitors.find(x => x.homeAway === "home"), a = c.competitors.find(x => x.homeAway === "away");
      const sh = benzer(ev, h.team.displayName) || benzer(ev, h.team.shortDisplayName);
      const sa = benzer(dep, a.team.displayName) || benzer(dep, a.team.shortDisplayName);
      if (((sh && sa) || Math.max(sh, sa) >= 2) && sh + sa > bs) { bs = sh + sa; best = { e, c, h, a }; }
    });
    if (!best) { tani.push(`eslesmedi: ${s.mac} [${cache[key].map(e => e.name).join("; ").slice(0, 300)}]`); return; }
    const st = best.e.status, tip = st.type || {};
    let iy = 0;
    (best.c.details || []).forEach(d => {
      if (!d.scoringPlay) return;
      const m = parseInt(String((d.clock || {}).displayValue || ""), 10);
      if (!isNaN(m) && m <= 45) iy++;
    });
    const hs = Number(best.h.score || 0), as = Number(best.a.score || 0);
    const bitti = tip.completed === true && !/POSTPONED|CANCELED|ABANDONED|SUSPENDED/.test(tip.name || "");
    const durum = bitti ? "Bitti" : tip.state === "in" ? "Canli" : tip.state === "pre" ? "Baslamadi" : "Ertelendi";
    const iyBitti = bitti || (st.period || 0) >= 2 || tip.name === "STATUS_HALFTIME";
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
    satirlar.push([s.mac, s.pazar, s.lig, s.tarih, durum, tip.shortDetail || st.displayClock || "", st.period || 0, hs, as, iy, sonuc, Utilities.formatDate(now, "Europe/Amsterdam", "dd.MM.yyyy HH:mm")]);
  });
  cs.clearContents();
  cs.getRange(1, 1, 1, BASLIK.length).setValues([BASLIK]);
  if (satirlar.length) cs.getRange(2, 1, satirlar.length, BASLIK.length).setValues(satirlar);
  cs.getRange(1, 14, 1, 1).setValue("Tani");
  cs.getRange(2, 14, Math.max(1, tani.length), 1).setValues((tani.length ? tani : ["-"]).map(x => [String(x).slice(0, 500)]));
}
