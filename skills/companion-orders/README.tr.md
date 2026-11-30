<p align="center"><img src="docs/assets/banner.svg" alt="companion-orders: Deterministik İkinci Beyin İşletim Sistemi ve Beyin Kontrol Merkezi" width="100%"></p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/ba%C4%9F%C4%B1ml%C4%B1l%C4%B1k-s%C4%B1f%C4%B1r-success" alt="Sıfır Bağımlılık">
  <img src="https://img.shields.io/badge/kokpit-127.0.0.1%20Canl%C4%B1%20Aray%C3%BCz-2dd4bf" alt="127.0.0.1 Canlı Kokpit">
  <img src="https://img.shields.io/badge/depolama-SQLite%20WAL%20%2B%20FTS5-0ea5e9" alt="SQLite WAL + FTS5">
  <img src="https://img.shields.io/badge/lisans-MIT-slate" alt="MIT Lisansı">
</p>

**Dil:** [English](README.md) · Türkçe

# companion-orders

**companion-orders**, pasif bir Markdown veya Obsidian kasasını **grafiklerle izlenebilen, darboğazları matematiksel olarak hesaplanan ve tarayıcı/terminal üzerinden doğrudan kontrol edilebilen** bir İkinci Beyin İşletim Sistemine dönüştürür.

---

## Canlı Beyin Kontrol Kokpiti (`127.0.0.1`)

Sıfır dış kütüphaneyle (100% çevrimdışı, CDN gerektirmez) tarayıcıda canlı grafik kontrol merkezini açabilir veya tek dosyalık etkileşimli `.html` raporu olarak dışa aktarabilirsin:

```powershell
# Canlı etkileşimli sunucu (yalnızca 127.0.0.1 loopback + Origin ve CSRF token korumalı)
python scripts/companion_orders.py --vault <kasa-yolu> cockpit --port 8765 --open

# Kasa dışına bağımsız çalışan etkileşimli HTML anlık görüntüsü (snapshot) üret
python scripts/companion_orders.py --vault <kasa-yolu> cockpit --export-html <kasa-disi-yol.html>
```

<p align="center"><img src="docs/assets/cockpit-preview.svg" alt="companion-orders Canlı Beyin Kontrol Kokpiti Arayüzü" width="100%"></p>

### Kokpit İçinden Neleri Görür ve Kontrol Edersin?

1. **Canlı Kuvvet-Yönelimli (Force-Directed) Bilgi Grafiği:** Düğümleri yakınlaştır, sürükle; merkez düğümleri (`Hubs`) veya **Kör Noktaları (`[[henüz-yazılmamış-kavram]]` — çoklu kümeden atıf alan kesikli kehribar düğümler)** filtrele. Tıkladığın düğümün `Graph Score`, `Authority`, `Cross-Bridge` ve `PageRank` çubuklarını canlı incele.
2. **2B Proje İvme (Momentum) vs. Bayatlama (Staleness) Matrisi:** Hangi projenin gerçekten görev kapatarak aktığını (`FLOWING`), hangisinin sürekli not düzenlenip **sıfır görev kapatarak sahte meşguliyet ürettiğini (`BIKESHEDDING`)** tek bakışta yakala.
3. **Doğrudan Görev & DAG Müdahalesi:** Kokpitten tek tıkla görev kapat (`✓ Done`), aktif et (`▶`), öncelik değiştir (`P0..P3`) veya yeni emir ekle — arka planda SHA-256 kilidiyle (ve kasada Avenox `beyin.py` varsa otomatik `beyin-bridge` üzerinden) doğrudan Markdown dosyasına yazılır.
4. **Binary Knife Pareto Simülatörü & Bi-Temporal ADR Kontrolü:** Seçenekleri 4 eksende (`Etki`, `Kilit Açma`, `Hız`, `Geri Döndürülebilirlik`) kaydırıcılarla puanla, Pareto ile elenenlerin `ICEBOX_P3`'e düşüşünü grafikte izle ve tek tıkla kazananı **Karar Kütüğüne (ADR)** kilitle.

---

## Neden Pasif Hafıza Yetmez? (Karşılaştırma)

<p align="center"><img src="docs/assets/comparison-matrix.svg" alt="Pasif İkinci Beyin vs companion-orders Aktif Beyin Kontrol Sistemi" width="100%"></p>

---

## Sistem Mimarisi ve Matematiksel Motorlar

<p align="center"><img src="docs/assets/architecture.svg" alt="companion-orders sistem mimarisi ve çift modlu veri hattı" width="100%"></p>

<p align="center"><img src="docs/assets/scoring-engine.svg" alt="DAG Öncelik Mirası, Momentum vs Bikeshedding ve Ebbinghaus Resurfacing" width="100%"></p>

## Terminal Komuta Özeti Önizlemesi

<p align="center"><img src="docs/assets/demo-brief.svg" alt="companion_orders.py brief terminal önizlemesi" width="100%"></p>

---

## 20 Alt Komutluk Tam CLI Referansı

| Komut | İşlevi |
| --- | --- |
| `cockpit [--port 8765] [--open] [--export-html <p>]` | `127.0.0.1` canlı grafik Beyin Kontrol Kokpitini başlatır veya bağımsız HTML üretir. |
| `brief [--top 5]` | Günlük komuta özeti: odak sağlığı, kilitsiz en üst emirler, ADR alarmları ve resurfaced not. |
| `sync [--full]` | `(mtime_ns, size)` hızlı eleme ve `body_sha256` dosya taşınma korumalı senkronizasyon (`~7ms`). |
| `doctor` | 12 noktalı denetim: izolasyon, SQLite `quick_check`, FTS5, DAG döngüsü, sır taraması, WIP. |
| `orders list \| plan \| knife` | DAG puan kırılımı, `--budget-hours` günlük kapasite paketi ve Pareto **Binary Knife** karar kesici. |
| `task list \| add \| update` | Satır içi/dosya görevlerini atomik ekler/günceller, `defer_count` ve proje olaylarını izler. |
| `projects [--sort ...]` | Dinamik keşfedilen projelerin `FLOWING`, `BIKESHEDDING`, `SCOPE_CREEP`, `NEGLECTED` teşhisleri. |
| `decision new \| list \| review \| check` | Bi-temporal ADR yönetimi, `validate`/`falsify`/`supersede` revizyonları ve çelişki radarı. |
| `graph overview \| neighbors <not>` | PageRank/HITS merkezleri, kümeler, kör noktalar, backlink bağlamları ve 2-adım PPR komşuları. |
| `lint [--strict]` | Kırık wikilinkler (yazım hatası önerisiyle), yetim notlar, kör noktalar, MinHash kopyalar ve sırlar. |
| `triage` | İşlenmemiş `Inbox/` notlarını eşleşen projelere yönlendirir; kronik ertelemeleri raporlar. |
| `moc [--scope <ad\|all>] [--write]` | İnsan metnini bozmadan `<!-- companion-orders:moc -->` işaretçileri arasında içerik atlası üretir. |
| `canvas [--write-canvas <yol.canvas>]` | 4 sütunlu görsel **Obsidian `.canvas` (JSON Canvas 1.0)** komuta panosu dışa aktarır. |
| `resurface [--query <q>] [--mark-shown]` | `BM25 + 2-adım PPR × Ebbinghaus` unutma eğrisiyle eski değerli notları yüzeye çıkarır. |
| `session start \| end` | Oturum emir taahhüdü, `Last-Session.md` ezmeden kart ekleme + arşiv sıkıştırma, öğrenim karantinası. |
| `hook <olay> --target <istemci>` | `claude`, `codex`, `antigravity` için fail-open (`exit 0`), garantili token bütçeli bağlam paketi. |
| `install-hooks \| uninstall-hooks` | Mevcut `beyin-v3` veya kullanıcı kancalarını bozmadan yedekli hook kurulumu / kaldırımı. |
| `distill stage \| list \| approve \| merge \| reject` | Kural ve kavram şişmesini önleyen iki aşamalı benzerlik/çelişki damıtım karantinası. |
| `stats [--days 14]` | Oturum Söz-Eylem (Say-Do) oranı, net görev eritme hızı, ADR kalibrasyonu ve graf bağlılığı. |
| `retro [--days 7]` | Son N günün kapanan işlerini, sürtünme/darboğaz uyarılarını ve kör noktalarını sentezler. |

## Doğrulama

```powershell
python -m unittest discover -s skills/companion-orders/tests -v
```
