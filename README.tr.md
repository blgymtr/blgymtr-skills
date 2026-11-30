<p align="center"><img src="docs/assets/repo-banner.svg" alt="blgymtr-skills: Deterministik Ajan Yetenekleri ve Görsel İkinci Beyin İşletim Sistemi" width="100%"></p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/ba%C4%9F%C4%B1ml%C4%B1l%C4%B1k-s%C4%B1f%C4%B1r-success" alt="Sıfır Bağımlılık">
  <img src="https://img.shields.io/badge/release--gate-VERIFIED__LOCAL-0ea5e9" alt="Release Gate Doğrulandı">
  <img src="https://img.shields.io/badge/lisans-MIT-slate" alt="MIT Lisansı">
</p>

**Dil:** [English](README.md) · Türkçe

# blgymtr-skills

Gerçek kod depoları, kimlik bilgileri, ödeme akışları, bulut sağlayıcılar, fiziksel cihazlar, bilgi kasaları ve yayın teslim tarihleriyle çalışan ajanlar için geliştirilmiş deterministik mühendislik paketleri.

Bunlar basit istem (prompt) koleksiyonları değildir. Her skill dar bir çalışma sınırı tanımlar, sıfır dış bağımlılıklı Python standart kütüphanesi araçları içerir ve bir proje "bitmiş gibi göründüğünde" gözden kaçan gerçek hata modlarını yakalar.

---

## Öne Çıkan Sistem: [companion-orders](skills/companion-orders/README.tr.md) — Görsel İkinci Beyin & Beyin Kontrol Merkezi

**Tam Dokümantasyon:** [Türkçe Görsel Rehber](skills/companion-orders/README.tr.md) · [English Guide](skills/companion-orders/README.md)

Klasik ikinci beyin ve hafıza araçları pasif birer dosya dolabı gibi çalışır: siz doğru anahtar kelimeyi hatırlayıp arayana kadar sessiz kalır, birbirini kilitleyen görevleri düz liste yapar, sürekli not düzenlemeyi "ilerleme" sanır ve varsayımları çöken eski kararları uyarmaz.

**`companion-orders`**, herhangi bir Markdown veya Obsidian kasasını **grafiklerle izlenebilen ve doğrudan kontrol edilebilen aktif bir bilişsel işletim sistemine** dönüştürür:

<p align="center"><img src="skills/companion-orders/docs/assets/cockpit-preview.svg" alt="companion-orders Canlı Beyin Kontrol Kokpiti Arayüzü" width="100%"></p>

### Pasif Hafıza Araçlarına Göre Neyi Farklı Yapar?

<p align="center"><img src="skills/companion-orders/docs/assets/comparison-matrix.svg" alt="Pasif Not Depoları vs companion-orders Aktif Beyin Kontrol Sistemi" width="100%"></p>

<p align="center"><img src="skills/companion-orders/docs/assets/architecture.svg" alt="companion-orders Sistem Mimarisi ve Çift Modlu Veri Akışı" width="100%"></p>

<p align="center"><img src="skills/companion-orders/docs/assets/scoring-engine.svg" alt="DAG Öncelik Mirası, Momentum vs Bikeshedding ve Ebbinghaus Resurfacing" width="100%"></p>

### Beyin Kontrol Kokpitini Başlatma (`127.0.0.1`)

```powershell
# 1. Tarayıcıda canlı etkileşimli Beyin Kontrol Kokpitini aç (yalnız 127.0.0.1, Origin + CSRF korumalı)
python .\skills\companion-orders\scripts\companion_orders.py --vault C:\kasa\yolu cockpit --port 8765 --open

# 2. Tek dosya etkileşimli HTML anlık görüntüsü (snapshot) dışa aktar
python .\skills\companion-orders\scripts\companion_orders.py --vault C:\kasa\yolu cockpit --export-html C:\rapor\beyin-kokpit.html

# 3. Terminal komuta brifingi ve mevcut kancaları bozmadan otomatik hook kurulumu
python .\skills\companion-orders\scripts\companion_orders.py --vault C:\kasa\yolu brief
python .\skills\companion-orders\scripts\companion_orders.py --vault C:\kasa\yolu install-hooks --target all
```

**Kokpit İçinden Doğrudan Kontrol Edilebilenler:**
- **Canlı Kuvvet-Yönelimli (Force-Directed) Bilgi Grafiği:** Düğümleri sürükle, yakınlaştır, kümelere ve **Kör Noktalara (`[[eksik-kavram]]`)** göre filtrele; tıkladığın düğümün `PageRank`, `Authority`, `Bridge` ve `Blind-Spot` çubuklarını anında incele.
- **2B Momentum vs. Bayatlama Matrisi:** Hangi projenin gerçekten ilerlediğini (`FLOWING`), hangisinin sıfır görev kapatarak sahte meşguliyet ürettiğini (`BIKESHEDDING`) grafikte gör.
- **Canlı Görev & DAG Müdahalesi:** Tek tıkla görev tamamla (`✓ Done`), öncelik değiştir (`P0..P3`) veya yeni emir ekle — arka planda SHA-256 kilidiyle (ve varsa `beyin.py` köprüsüyle) doğrudan Markdown dosyasına işlenir.
- **Binary Knife Pareto Simülatörü & ADR Kontrolü:** Kaydırıcılarla seçenekleri tart, elenenleri gör, tek tıkla kazananı **Bi-Temporal Karar Kütüğüne (ADR)** kilitle; vadesi gelen kararları doğrula veya çürüt (`Falsify`).

---

## Tüm Skill Kataloğu

| Skill | Ne İşe Yarar? | Durum |
| --- | --- | --- |
| [companion-orders](skills/companion-orders/README.tr.md) | Herhangi bir Markdown/Obsidian kasasını canlı `127.0.0.1` grafik kokpiti, harici SQLite+FTS5 indeksi, DAG öncelik mirası, bi-temporal ADR kütüğü, PageRank/kör-nokta analizi ve Ebbinghaus yüzeye çıkarma ile görselleştirip kontrol eder. | Windows testli |
| [release-gate](skills/release-gate) | Yerel kanıt ile canlı kanıtı ayırır, gizli anahtarları tarar, Git durumunu ve testleri denetler; doğrulanmamış projeye "yayına hazır" demeyi reddeder. | Windows testli |
| [supabase-guardian](skills/supabase-guardian) | Ortam hijyenini, migrasyon sırasını, RLS sinyallerini denetler ve kimlik bilgisi sızdırmadan salt-okunur sağlık kontrolü çalıştırır. | Windows testli |
| [commerce-proof](skills/commerce-proof) | Polar veya RevenueCat satın alma, iade, iptal, süre dolumu ve geri yükleme kanıtlarını gizli anahtar istemeden doğrular. | Windows testli |
| [evidence-lab](skills/evidence-lab) | Sağlık, biyoteknoloji ve takviye iddialarında hayvan/in-vitro mekanizmaları kanıtlanmış insan sonucuyla karıştırmadan kanıt haritası kurar. | Windows testli |
| [trading-audit](skills/trading-audit) | Sinyal üretmeden yerel işlem günlüğünü maliyet, beklenti (expectancy), R-çarpanları, risk yoğunlaşması ve seri düşüş (drawdown) açısından denetler. | Windows testli |
| [appstore-launch](skills/appstore-launch) | App Store gönderimi öncesinde imzalama, gerçek cihaz davranışı, gizlilik, izinler, genel URL'ler ve hesap silme kanıtlarını kontrol eder. | Windows testli |
| [idea-kill-test](skills/idea-kill-test) | Ürün fikirlerini gerçek müşteri acısı, ödeme isteği, erişilebilir dağıtım kanalı, rekabet ve açık iptal (kill) kriterlerine göre stres testine sokar. | Windows testli |
| [shipbroker-desk](skills/shipbroker-desk) | Sefer/TCE hesaplaması, tarihli emsal karşılaştırması, varsayım takibi, birim kontrolü ve bağlayıcı olmayan broker yazışmalarını destekler. | Windows testli |

## Gereksinimler & Lisans

- Python 3.11+ (yalnızca standart kütüphane) ve Git.
- MIT — bkz. [LICENSE](LICENSE).
