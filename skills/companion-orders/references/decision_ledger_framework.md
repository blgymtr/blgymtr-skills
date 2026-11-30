# ⚖️ DECISION LEDGER FRAMEWORK (KARAR KÜTÜĞÜ MİMARİSİ)

> **"Kötü bir karar, kararsızlıktan yüz kat daha iyidir. Çünkü kötü karar veri üretir; kararsızlık ise sadece zaman ve enerji tüketir."**

---

## 1. NEDEN KARAR KÜTÜĞÜ?
İnsan zihni, aldığı kararların arkasındaki gerçek bağlamı 2 hafta sonra unutur. Sonuç kötü olduğunda *"zaten biliyordum"* diyerek geriye dönük rasyonalizasyon yapar; sonuç iyi olduğunda ise şansı deha sanır.  
Decision Ledger; Ömer'in aldığı her kritik kararın anatomisini dondurur.

---

## 2. STANDART KARAR ŞABLONU
Her karar şu 6 bileşeni içermek zorundadır:

```markdown
## YYYY-MM-DD HH:MM · [Karar Başlığı]
- **Problem / Bağlam:** Karar anında karşı karşıya kalınan net durum veya darboğaz nedir?
- **Değerlendirilen Seçenekler:** Masada olan en az 2 gerçekçi alternatif.
- **Seçilen Yol:** Tercih edilen nihai hareket.
- **Temel Gerekçe:** Neden diğer seçenek değil de bu yol seçildi? (Veri, risk, zaman faktörü).
- **İptal / Geçersizlik Şartı (Falsification Criteria):** Hangi yeni bilgi veya sonuç ortaya çıkarsa bu karar derhal terk edilmelidir?
- **Gözden Geçirme Tarihi (Review Date):** Kararın sonuçlarının denetleneceği kesin tarih (genelde +30 gün).
- **Durum:** [Aktif Yürütmede | Başarılı | İptal Edildi | Revize Edildi]
```

---

## 3. KARAR ALMA ALGORİTMASI (THE BINARY KNIFE)
1. Seçenek sayısı 3 veya daha fazlaysa: En zayıf olanlar elenir, tam **2 seçeneğe** indirilir.
2. Her iki seçeneğin de "en kötü senaryosu" (worst-case scenario) hesaplanır.
3. Hangi en kötü senaryo Ömer'in hedeflerini öldürmüyorsa o yol seçilir.
4. Karar `py -3 orders.py decision new` ile anında `knowledge/karar-kutugu.md` dosyasına yazılır.
