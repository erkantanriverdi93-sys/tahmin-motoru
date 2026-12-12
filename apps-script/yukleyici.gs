/**
 * Maç Bülteni – canlı skor yükleyici.
 * Asıl kod GitHub'daki apps-script/canli.gs dosyasından her çalışmada okunur,
 * böylece düzeltmeler için kodu tekrar yapıştırmak gerekmez.
 * Kurulum: bu kodu yapıştır > kaydet > "kur" fonksiyonunu bir kez çalıştır.
 */
const KAYNAK = "https://raw.githubusercontent.com/erkantanriverdi93-sys/tahmin-motoru/main/apps-script/canli.gs";

function kur() {
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger("calis").timeBased().everyMinutes(5).create();
  calis();
}

function calis() {
  const kod = UrlFetchApp.fetch(KAYNAK + "?t=" + Date.now()).getContentText();
  (new Function(kod + "\ncanliGuncelle();"))();
}

// Yetki için (çalıştırılmaz): tablo erişimi
function _yetki() { SpreadsheetApp.openById("1zhu0I4nBjG8A715Z9pykK0kpOP9kgF5an37cay_c43U"); }
