"""İş akışları tablo yazmadan önce bunu koşar (ağsız): python -m unittest discover -s araclar"""

from __future__ import annotations

import json
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mevduat_guncelle as m  # noqa: E402
import rg_bekci as rg  # noqa: E402


class Mevduat(unittest.TestCase):
    def test_tablo_tam_ve_surekli(self):
        t = json.loads(m.TABLO.read_text(encoding="utf-8"))
        self.assertEqual(t["vade"]["seri"], "TP.TRY.MT04.S")
        self.assertEqual(m.denetle({k: float(v) for k, v in t["aylik"].items()}, {}), [])

    def test_satirlari_coz(self):
        satir = [{"Tarih": "2026-09", "TP_TRY_MT04_S": "44,10"}, {"Tarih": "2026-08", "TP_TRY_MT04_S": "45.2"},
                 {"Tarih": "2026-10", "TP_TRY_MT04_S": None}]
        self.assertEqual(m.satirlari_coz(satir, "TP.TRY.MT04.S"), {"2026-08": 45.2, "2026-09": 44.1})

    def test_denetimler(self):
        self.assertEqual(m.denetle({}, {}), ["Hiç ay okunamadı."])
        self.assertTrue(any("boşluk" in s for s in m.denetle({"2026-01": 40, "2026-03": 40}, {})))
        self.assertTrue(any("akla yatkın" in s for s in m.denetle({"2026-01": 40, "2026-02": 450}, {})))
        self.assertTrue(any("puandan" in s for s in m.denetle({"2026-01": 40, "2026-02": 60}, {})))
        self.assertTrue(any("değişmiş" in s for s in m.denetle({"2026-01": 40, "2026-02": 41}, {"2026-01": 39})))
        self.assertEqual(m.denetle({"2026-01": 40, "2026-02": 41}, {"2026-01": 40}), [])

    def test_beklenen_ve_surum(self):
        self.assertEqual(m.beklenen("2026-10"), "2027-01-05")
        self.assertEqual(m.beklenen("2026-12"), "2027-03-05")
        t = {"surum": "2026-12-09.1", "tarife": {"ad": "x", "kontrol": "2026-12-01"}, "aylik": {}}
        y = m.yeni_tablo(t, {"2026-11": 42.0}, date(2026, 12, 9))
        self.assertEqual((y["surum"], y["tarife"]["kontrol"]), ("2026-12-09.2", "2026-12-09"))
        self.assertEqual((y["beklenen_guncelleme"], y["aylik"]), ("2027-02-05", {"2026-11": 42.0}))
        self.assertEqual(m.yeni_tablo(t, {"2026-11": 42.0}, date(2026, 12, 10))["surum"], "2026-12-10.1")


class ResmiGazete(unittest.TestCase):
    def test_baslik_bulunur_buyuk_harf_ve_bosluk(self):
        html = ("<p>YÖNETMELİK</p><p>&nbsp;&nbsp;–– HARÇLAR KANUNU GENEL TEBLİĞİ (Seri No: 99)</p>"
                "<p>Avukatlık Asgari&nbsp;Ücret Tarifesi</p>").encode("windows-1254")
        self.assertEqual(rg.basliklar(html), ["Avukatlık Asgari Ücret Tarifesi", "Harçlar Kanunu Genel Tebliği"])

    def test_ucret_basliklari(self):
        html = ("<p>Asgari Ücret Tespit Komisyonu Kararı</p><p>GELİR VERGİSİ GENEL TEBLİĞİ (SERİ NO: 329)</p>"
                ).encode("windows-1254")
        self.assertEqual(rg.basliklar(html), ["Asgari Ücret Tespit Komisyonu Kararı", "Gelir Vergisi Genel Tebliği"])

    def test_ilgisiz_sayfa(self):
        self.assertEqual(rg.basliklar("<p>Gümrük Genel Tebliği</p>".encode("windows-1254")), [])

    def test_taranacak_gunler(self):
        self.assertEqual(rg.gunler("2026-12-07", date(2026, 12, 9)), ["2026-12-08", "2026-12-09"])
        self.assertEqual(len(rg.gunler(None, date(2026, 12, 9))), 1)
        self.assertEqual(len(rg.gunler("2026-01-01", date(2026, 12, 9))), rg.EN_COK_GUN)


if __name__ == "__main__":
    unittest.main()
