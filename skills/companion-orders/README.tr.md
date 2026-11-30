<p align="center"><img src="docs/assets/banner.svg" alt="companion-orders: Deterministik İkinci Beyin İşletim Sistemi ve İcra Motoru" width="100%"></p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/ba%C4%9F%C4%B1ml%C4%B1l%C4%B1k-s%C4%B1f%C4%B1r-success" alt="Sıfır Bağımlılık">
  <img src="https://img.shields.io/badge/depolama-SQLite%20WAL%20%2B%20FTS5-0ea5e9" alt="SQLite WAL + FTS5">
  <img src="https://img.shields.io/badge/lisans-MIT-slate" alt="MIT Lisansı">
</p>

**Dil:** [English](README.md) · Türkçe

# companion-orders

**companion-orders**, pasif bir Markdown veya Obsidian kasasını deterministik, alan-bağımsız (domain-agnostic) bir **İkinci Beyin ve Emir-Komuta İşletim Sistemine** dönüştürür.

Klasik not ve ikinci beyin sistemleri üç noktada tıkanır: notlar sentezlenmeden birikir, düz görev listeleri birbirini kilitleyen bağımlılıkları görmezden gelir ve alınan stratejik kararlar varsayımlar çürüdüğünde sessizce eskir. `companion-orders`, yalnızca Python standart kütüphanesini kullanarak kasa dışında tuttuğu hızlı bir **SQLite WAL + FTS5 + Bilgi Grafiği** motoruyla bu üç sorunu aynı anda çözer.

## Canlı Komuta Brifingi Önizlemesi

<p align="center"><img src="docs/assets/demo-brief.svg" alt="companion_orders.py brief terminal önizlemesi" width="100%"></p>

## Sistem Mimarisi ve Çift Modlu Veri Akışı

<p align="center"><img src="docs/assets/architecture.svg" alt="companion-orders sistem mimarisi ve çift modlu veri hattı" width="100%"></p>

### Temel Mimari Garantiler

- **Sıfır Kasa Kirliliği (Zero Vault Pollution):** Tüm SQLite veritabanları, WAL dosyaları, yazma kilitleri ve üretilen raporlar `--vault` dizininin **dışında** (`%LOCALAPPDATA%/companion-orders/<hash>` veya `$XDG_STATE_HOME/companion-orders/<hash>`) tutulur. Kasa içine state veya rapor yolu verilmesi anında reddedilir (`exit 2`).
- **Sıfır Alan Bağımlılığı (Domain-Agnostic):** Kod içinde hiçbir kişisel alan, proje veya kullanıcı adı gömülü değildir. Alanlar (`area`), projeler (`project`) ve bilgi kümeleri; YAML/JSON frontmatter, klasör topolojisi (PARA / Johnny.Decimal) ve ağırlıklı Label Propagation graf kümelemesi ile dinamik olarak keşfedilir.
- **Çift Modlu Güvenli Adaptör (`standalone` + `beyin-bridge`):** Herhangi bir sade Obsidian kasasında dosya kilidi + `expected_sha256` doğrulamasıyla tek başına çalışır. Kasada Avenox `beyin.py` ve `.beyin-runtime.json` algılandığında otomatik olarak **`beyin-bridge`** moduna geçer ve yazma/senkron işlemlerini çakışmasız şekilde `beyin.py` üzerinden yürütür.
- **Tasarımdan Gelen Mahremiyet ve Sır Maskeleme:** `visibility: private` notlar ve hassas dizinler (`private`, `saglik`, `health`, `finans`, `finance`, `sifre`, `secrets`) FTS5 arama indeksine, graf komşuluk çıktılarına, yüzeye çıkarmaya ve ajan hook bağlamına asla girmez. Yüksek güvenli anahtar kalıpları (`ghp_`, `sk-`, `AKIA`, PEM) yazımı durdurur ve değeri asla ekrana/rapora yansıtmaz.

## Matematiksel Karar ve Graf Motorları

<p align="center"><img src="docs/assets/scoring-engine.svg" alt="DAG Öncelik Mirası, Momentum vs Bikeshedding ve Ebbinghaus Resurfacing" width="100%"></p>

1. **DAG Öncelik Mirası & Döngü Koruması (`orders`, `brief`):**
   - Görevler `[blocked-by:: tsk-id]` ile bağımlılık tanımlar. Kilitli görevler icra listesinden gizlenirken, kilidi açacak öncül görevler alt-akıştaki `P0` görevinin ağırlığını devralır ($W_{\text{eff}}(b) = \max(W_{\text{base}}(b), 0.92 \cdot W_{\text{eff}}(u))$ -> `PRIORITY_INHERITED`).
   - Tarjan SCC algoritması dairesel kilitlenmeleri (`DAG_CYCLE_MEMBER`) yakalar. 3+ kez ertelenen görevlere `KILL_OR_COMMIT`, 4 saati aşanlara `SPLIT_REQUIRED` bayrağı basılır.
2. **Momentum vs. Sahte Meşguliyet Teşhisi (`projects`):**
   - Üstel olay momentumu ($M$) ile Weibull çıktı bayatlaması ($D_{\text{stale}}$) karşılaştırılır; **salt metin düzenlemeleri bayatlamayı sıfırlamaz**, yalnızca kapanan görevler ve kaydedilen kararlar çıktı sayılır.
   - Sürekli not düzenlenip sıfır görev kapatılan projeleri `BIKESHEDDING`, hızla şişen iş listelerini `SCOPE_CREEP` ve çoklu proje savrulmasını Shannon entropisi üzerinden `CONTEXT_THRASHING` olarak teşhis eder.
3. **Bi-Temporal ADR Karar ve Hipotez Kütüğü (`decision`):**
   - Hem *Geçerlilik Zamanını* (`valid_from` .. `review_at`) hem de silinmez *Kayıt Zamanını* (`version_no = 1, 2, ...`) tutar.
   - Her karar ölçülebilir bir **iptal/çürütme kriteri (`falsification_criteria`)** içerir. `decision check`, Türkçe ve İngilizce notlarda izlenen terimler etrafındaki zıt/iptal ifadelerini tarayarak `CONTRADICTION_SUSPECTED` ve `REVIEW_DUE` alarmları üretir.
4. **Graf Merkeziliği, Kör Noktalar, MOC & Obsidian Canvas (`graph`, `lint`, `moc`, `canvas`):**
   - Ağırlıklı PageRank, HITS (Hub/Authority) ve küme köprü skorlarını hesaplar.
   - **Kör Nokta Radarı ($S_{\text{blind}}$):** Birden fazla kümeden atıf aldığı halde henüz oluşturulmamış (`[[wikilink]]`) veya taslak kalmış ($<120$ kelime) düğümleri puanlayarak, yazıldığında en yüksek yapısal kaldıracı sağlayacak eksik kavramı gösterir.
   - İnsan metnine dokunmadan güncellenen `moc` haritaları ve 4 sütunlu görsel **Obsidian `.canvas`** komuta panoları üretir.
5. **Ebbinghaus Yüzeye Çıkarma, Inbox Triage, Hook & Telemetri (`resurface`, `triage`, `hook`, `distill`, `stats`):**
   - Unutulmaya yüz tutmuş ama aktif işle `BM25 + 2-adım PPR` komşuluğu yüksek eski notları Ebbinghaus eğrisiyle hatırlatır (`resurface`).
   - Dağınık `Inbox/` notlarını en yakın proje/merkez nota yönlendirir (`triage`), `claude` / `codex` / `antigravity` için bütçe aşmayan 5 katmanlı bağlam paketler (`hook`), oturum öğrenimlerini kopya kontrolüyle damıtır (`distill`) ve oturum **Söz-Eylem (Say-Do)** oranını ölçer (`stats`).

## CLI Komut Özeti (17 Alt Komut)

| Komut | Ne İşe Yarar? |
| --- | --- |
| `sync [--full]` | `(mtime_ns, size)` hızlı kontrolü ve `body_sha256` taşınma korumalı artımlı indeksleme (`~7ms`). |
| `doctor` | 12 noktalı sistem denetimi: izolasyon, SQLite bütünlüğü, FTS5, DAG döngüsü, sır taraması, WIP. |
| `brief [--top 5]` | Günlük komuta panosu: odak sağlığı, en yüksek skorlu emirler, ADR uyarıları ve resurfaced hafıza. |
| `orders list \| plan \| knife` | DAG kırılımlı görev listesi, `--budget-hours` günlük kapasite paketi ve Pareto **Binary Knife** karar kesici. |
| `task list \| add \| update` | Satır içi veya dosya bazlı görev ekleme/güncelleme, `defer_count` ve proje olayı takibi. |
| `projects [--sort ...]` | Dinamik keşfedilen projelerin `FLOWING`, `BIKESHEDDING`, `SCOPE_CREEP`, `NEGLECTED` teşhisleri. |
| `decision new \| list \| review \| check` | Bi-temporal ADR kaydı, `validate`/`falsify`/`supersede` revizyon zinciri ve çelişki tarayıcısı. |
| `graph overview \| neighbors <not>` | PageRank/HITS merkezleri, kümeler, kör noktalar, backlink bağlamları ve 2-adım PPR komşuları. |
| `lint [--strict]` | Kırık wikilinkler (yazım hatası önerisiyle), yetim notlar, kör noktalar, MinHash kopyalar ve sırlar. |
| `triage` | İşlenmemiş `Inbox/` notları için otomatik proje/merkez yönlendirme önerisi ve kronik erteleme raporu. |
| `moc [--scope <ad\|all>] [--write]` | İnsan yazılarını bozmadan `<!-- companion-orders:moc -->` işaretçileri arasında içerik haritası üretimi. |
| `canvas [--write-canvas <yol.canvas>]` | Projeler, görev DAG kilitleri, ADR'ler ve kör noktaları içeren görsel Obsidian `.canvas` panosu. |
| `resurface [--query <q>] [--mark-shown]` | `BM25 + 2-adım PPR × Ebbinghaus` unutma eğrisiyle eski değerli notları yüzeye çıkarma. |
| `session start \| end` | Oturum emir taahhüdü, `Last-Session.md` ezmeden kart ekleme + arşiv sıkıştırma, öğrenim karantinası. |
| `hook <olay> --target <istemci>` | `claude`, `codex`, `antigravity` için fail-open (`exit 0`), garantili token bütçeli bağlam paketi. |
| `distill stage \| list \| approve \| merge \| reject` | Kural ve kavram şişmesini önleyen iki aşamalı benzerlik/çelişki damıtım kapısı. |
| `stats [--days 14]` | Sayısal telemetri: Oturum Söz-Eylem (Say-Do) oranı, net görev eritme hızı ve graf bağlılık oranı. |

## Doğrulama

```powershell
python -m unittest discover -s skills/companion-orders/tests -v
```
