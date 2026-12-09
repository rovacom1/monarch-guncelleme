"""Tarife bekçisi: Resmi Gazete'nin günlük fihristinde (asıl sayı ve mükerrerler) Monarch'ın hesap tablolarını
değiştiren başlıkları arar; bulursa bu depoda iş kaydı açar (GitHub sahibine e-posta atar). Tablolar kendiliğinden
yazılmaz: rakamlar resimden okunur, yanlış rakam sessizce yayılmasın diye tablo elle işlenir.

    python araclar/rg_bekci.py   # GitHub Actions günde bir (.github/workflows/rg-bekci.yml); GH_TOKEN ile iş kaydı

Taranan son gün `durum/rg_bekci.json`'da; kaçan günler (en çok 14) sonraki koşuda taranır. Fihrist henüz yoksa
(404) o gün sonraki koşuya kalır. Üç günden uzun süre okunamazsa iş başarısız biter (bekçi sessizce ölmesin).
"""

from __future__ import annotations

import html
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

DURUM = Path(__file__).resolve().parent.parent / "durum" / "rg_bekci.json"
ADRES = "https://www.resmigazete.gov.tr/eskiler/{y}/{a}/{y}{a}{g}{ek}.htm"
ARANAN = ("Avukatlık Asgari Ücret Tarifesi", "Harçlar Kanunu Genel Tebliği", "Gider Avansı Tarifesi",
          "Arabuluculuk Asgari Ücret Tarifesi", "Asgari Ücret Tespit Komisyonu Kararı", "Gelir Vergisi Genel Tebliği")
EN_COK_GUN = 14
EN_COK_MUKERRER = 12
GECIKME_SINIRI = 3   # bu kadar gündür fihrist okunamıyorsa iş başarısız


def _kucuk(s: str) -> str:
    return " ".join(s.replace("İ", "i").replace("I", "ı").lower().split())


def basliklar(icerik: bytes) -> list[str]:
    """Fihrist sayfasında geçen aranan başlıklar (sırası ARANAN'ınki)."""
    metin = _kucuk(html.unescape(re.sub(r"<[^>]+>", " ", icerik.decode("windows-1254", "replace"))))
    return [b for b in ARANAN if _kucuk(b) in metin]


def gunler(son: str | None, bugun: date) -> list[str]:
    """Taranacak günler: son taranandan sonrakiler, bugün dahil, en çok EN_COK_GUN."""
    bas = date.fromisoformat(son) + timedelta(days=1) if son else bugun
    bas = max(bas, bugun - timedelta(days=EN_COK_GUN - 1))
    return [(bas + timedelta(days=i)).isoformat() for i in range((bugun - bas).days + 1)]


def _getir(adres: str) -> bytes | None:
    """Sayfa; yoksa (404) None. Öteki hatalar yükselir."""
    try:
        with urllib.request.urlopen(urllib.request.Request(adres, headers={"User-Agent": "Mozilla/5.0 (Monarch)"}),
                                    timeout=30) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def gunu_tara(gun: str) -> list[dict] | None:
    """Günün asıl sayısı ve mükerrerleri; fihrist yoksa None."""
    y, a, g = gun.split("-")
    asil = ADRES.format(y=y, a=a, g=g, ek="")
    icerik = _getir(asil)
    if icerik is None:
        return None
    bulunan = [{"tarih": gun, "baslik": b, "adres": asil} for b in basliklar(icerik)]
    for n in range(1, EN_COK_MUKERRER + 1):
        adres = ADRES.format(y=y, a=a, g=g, ek=f"M{n}")
        icerik = _getir(adres)
        if icerik is None:
            break
        bulunan += [{"tarih": gun, "baslik": b, "adres": adres} for b in basliklar(icerik)]
    return bulunan


def is_kaydi(b: dict) -> None:
    g = ".".join(reversed(b["tarih"].split("-")))
    govde = (f"{g} tarihli Resmi Gazete'de \"{b['baslik']}\" başlığı geçiyor.\n\n{b['adres']}\n\n"
             "Monarch'ın hesap tablosu etkilenebilir: metni okuyun, yeni tarifeyse tabloyu işleyip yayımlayın, "
             "ilgisizse bu kaydı kapatın.")
    subprocess.run(["gh", "issue", "create", "--title", f"Resmi Gazete {g}: {b['baslik']}", "--body", govde],
                   check=True)


def main() -> None:
    durum = json.loads(DURUM.read_text(encoding="utf-8")) if DURUM.exists() else {}
    bugun = date.today()
    for gun in gunler(durum.get("son"), bugun):
        try:
            bulunan = gunu_tara(gun)
        except Exception as e:   # noqa: BLE001 — sonraki koşuda yeniden denenir
            print(f"{gun}: okunamadı ({type(e).__name__})")
            break
        if bulunan is None:
            print(f"{gun}: fihrist henüz yok")
            break
        print(f"{gun}: {', '.join(b['baslik'] for b in bulunan) or 'ilgili başlık yok'}")
        for b in bulunan:
            if os.environ.get("GH_TOKEN"):
                is_kaydi(b)
        durum = {"son": gun, "bulunan": [*durum.get("bulunan", []), *bulunan][-50:]}
    DURUM.parent.mkdir(parents=True, exist_ok=True)
    DURUM.write_text(json.dumps(durum, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    son = durum.get("son")
    if not son or (bugun - date.fromisoformat(son)).days > GECIKME_SINIRI:
        sys.exit(f"HATA: Resmi Gazete fihristi {GECIKME_SINIRI} günden uzun süredir okunamıyor (son: {son or 'hiç'}).")


if __name__ == "__main__":
    main()
