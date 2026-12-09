"""Mevduat faizi tablosunu (tarifeler/mevduat.json) Merkez Bankası'ndan yeniler. Tek kaynak bu betik; GitHub Actions
her ayın 5'i ile 20'si arasında günde bir çalıştırır (.github/workflows/mevduat.yml), yeni ay gelince tablo yazılır ve
kurulu Monarch'lar açılışta bu dosyayı alır. Yalnız standart kütüphane.

Seri: bankalarca mevduatlara fiilen uygulanan azami faiz oranları (aylık), TL, bütün bankalar; sütun tablodaki `vade`
(1 yıla kadar vadeli, TP.TRY.MT04.S).

    python araclar/mevduat_guncelle.py            # çek, denetle, yeni ay varsa tabloyu yaz
    python araclar/mevduat_guncelle.py --kontrol  # yalnız çek ve denetle

Kaynak: ortamda EVDS_ANAHTAR varsa EVDS'in resmi API'si (anahtar başlıkta; ekrana yazılmaz), yoksa EVDS'in web
arayüzünün kullandığı uç. Yazmadan önce denetlenir: ay dizisi eksiksiz, oranlar akla yatkın, son ay bir öncekinden aşırı
uzak değil, önceki aylar tablodaki halinden değişmemiş. Biri tutmazsa yazılmaz, çıkış kodu 1 (iş başarısız, e-posta).
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path

TABLO = Path(__file__).resolve().parent.parent / "tarifeler" / "mevduat.json"
WEB_UCU = "https://evds3.tcmb.gov.tr/igmevdsms-dis/fe"
API_UCU = "https://evds3.tcmb.gov.tr/igmevdsms-dis/series={seri}&startDate=01-12-2011&endDate={bitis}&type=json&frequency=5"
ARALIK = (0.0, 200.0)    # yıllık yüzde: bunun dışı okuma hatasıdır
SICRAMA = 15.0           # son ay bir öncekinden bu kadar puandan çok uzaksa durur (elle bakılır)


def _ay(a: str) -> tuple[int, int]:
    y, m = a.split("-")
    return int(y), int(m)


def _sonraki(a: str) -> str:
    y, m = _ay(a)
    return f"{y + m // 12}-{m % 12 + 1:02d}"


def satirlari_coz(satirlar: list[dict], seri: str) -> dict[str, float]:
    """EVDS satırları ({"Tarih": "2026-10", "TP_TRY_MT04_S": "43.50"}) → {"2026-10": 43.5}; boş aylar atlanır."""
    alan = seri.replace(".", "_")
    sonuc = {}
    for s in satirlar:
        deger = s.get(alan)
        if deger in (None, ""):
            continue
        sonuc[str(s["Tarih"])[:7]] = float(str(deger).replace(",", "."))
    return dict(sorted(sonuc.items()))


def cek(seri: str, bugun: date | None = None) -> dict[str, float]:
    bitis = (bugun or date.today()).strftime("01-%m-%Y")
    anahtar = os.environ.get("EVDS_ANAHTAR", "").strip()
    baslik = {"User-Agent": "Mozilla/5.0 (Monarch)"}
    if anahtar:
        istek = urllib.request.Request(API_UCU.format(seri=seri, bitis=bitis), headers={**baslik, "key": anahtar})
    else:
        govde = {"type": "json", "series": seri, "aggregationTypes": "avg", "formulas": "0", "startDate": "01-12-2011",
                 "endDate": bitis, "frequency": "5", "decimalSeperator": ".", "decimal": "2", "dateFormat": "0",
                 "lang": "tr", "ozelFormuller": [], "groupSeperator": True, "isRaporSayfasi": True}
        istek = urllib.request.Request(WEB_UCU, data=json.dumps(govde).encode("utf-8"), method="POST",
                                       headers={**baslik, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(istek, timeout=30) as r:
            veri = json.loads(r.read().decode("utf-8"))
    except Exception as e:   # noqa: BLE001 — anahtar başlıkta; hata metnine yalnız türü yazılır
        raise SystemExit(f"HATA: Merkez Bankası'ndan okunamadı ({type(e).__name__}).") from None
    return satirlari_coz(veri.get("items") or [], seri)


def denetle(yeni: dict[str, float], onceki: dict[str, float]) -> list[str]:
    """Yazmadan önceki denetimler; dönüş: sorunlar (boşsa yazılabilir)."""
    if not yeni:
        return ["Hiç ay okunamadı."]
    sorun = []
    aylar = list(yeni)
    a = aylar[0]
    for b in aylar[1:]:
        if b != _sonraki(a):
            sorun.append(f"Ay dizisinde boşluk: {a} ile {b} arası.")
        a = b
    sorun += [f"{ay} oranı akla yatkın değil: {o}" for ay, o in yeni.items() if not ARALIK[0] < o < ARALIK[1]]
    if len(aylar) > 1 and abs(yeni[aylar[-1]] - yeni[aylar[-2]]) > SICRAMA:
        sorun.append(f"Son ay ({aylar[-1]}: {yeni[aylar[-1]]}) bir öncekinden ({yeni[aylar[-2]]}) {SICRAMA:g} puandan "
                     "çok uzak; elle bakın.")
    degisen = [f"  {ay}: {o} → {yeni.get(ay, 'yok')}" for ay, o in onceki.items() if yeni.get(ay) != o]
    if degisen:
        sorun.append("Önceki aylar değişmiş (Merkez Bankası düzeltmiş olabilir; kaynağı okuyun):\n" + "\n".join(degisen))
    return sorun


def beklenen(son_ay: str) -> str:
    """Yeni ayın gelmesi gereken gün: son ayı izleyen ayın verisi bir sonraki ayın sonunda yayımlanır (+5 gün pay)."""
    y, m = _ay(_sonraki(_sonraki(_sonraki(son_ay))))
    return (date(y, m, 1) + timedelta(days=4)).isoformat()


def yeni_tablo(tablo: dict, aylik: dict[str, float], bugun: date) -> dict:
    gun = bugun.isoformat()
    onceki = str(tablo.get("surum", ""))
    sira = int(onceki.split(".")[-1]) + 1 if onceki.startswith(gun + ".") else 1
    return {**tablo, "surum": f"{gun}.{sira}", "beklenen_guncelleme": beklenen(list(aylik)[-1]),
            "tarife": {**tablo["tarife"], "kontrol": gun}, "aylik": aylik}


def main() -> None:
    tablo = json.loads(TABLO.read_text(encoding="utf-8"))
    seri = tablo["vade"]["seri"]
    yeni = cek(seri)
    onceki = {k: float(v) for k, v in tablo.get("aylik", {}).items()}
    sorun = denetle(yeni, onceki)
    eklenen = [a for a in yeni if a not in onceki]
    print(f"{seri}: {len(yeni)} ay, {list(yeni)[0]} – {list(yeni)[-1]}; yeni aylar: {', '.join(eklenen) or 'yok'}")
    if sorun:
        sys.exit("HATA:\n" + "\n".join(sorun))
    if "--kontrol" in sys.argv or not eklenen:
        print("Tablo yazılmadı." if eklenen else "Tablo güncel.")
        return
    TABLO.write_text(json.dumps(yeni_tablo(tablo, yeni, date.today()), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Yazıldı: tarifeler/mevduat.json ({', '.join(eklenen)}).")


if __name__ == "__main__":
    main()
