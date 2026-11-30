# 🧠 KNOWLEDGE GRAPH & VAULT ARCHITECTURE

> **Amaç:** Obsidian kasasını pasif bir çöplük olmaktan çıkarıp, birbirini besleyen organik ve bağlantılı bir ikinci beyin ağına dönüştürmek.

---

## 1. DİZİN VE KATMAN MİMARİSİ (PARA + COMPANION)

```
main.vault/
├── 🔮 850-Companion/        # Düşünme ortağı ve kimlik katmanı (Core, Last-Session, Threads, Kurallar)
├── 🏰 300-Projects/         # Bitiş tarihi ve somut çıktısı olan aktif projeler
├── 🛡️ 200-Areas/            # Süregelen sorumluluk alanları (Sağlık, Trading, Finans)
├── 📥 100-Inbox/            # İşlenmemiş hızlı notlar ve ham yakalamalar
├── knowledge/               # Kalıcı sentezlenmiş kavramlar, modeller ve karar kütüğü
│   ├── karar-kutugu.md      # Decision Ledger
│   └── index.md             # Kavram dizini
└── notes/                   # İnsan tarafından yazılmış çalışma notları ve görevler
```

---

## 2. BAĞLANTI (WIKILINK) KURALLARI
1. **İki Yönlü Bağlantı:** Bir kavram açıldığında (`[[kavram]]`), kavramın kendi sayfasından da ait olduğu ana alana geri bağlantı (`[[alan]]`) verilmelidir.
2. **Kırık Bağlantı Yasağı:** Dosya ismi değiştiğinde veya silindiğinde `py -3 orders.py lint` çalıştırılarak kırık wikilink'ler derhal onarılır.
3. **Yetim Not (Orphan) Yasağı:** Kasada hiçbir yere bağlanmayan not bulunamaz; her not en az bir üst dizine veya MOC (Map of Content) haritasına bağlanmalıdır.
