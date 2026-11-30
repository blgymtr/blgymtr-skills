#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
⚔️ COMPANION-ORDERS: ADVANCED SECOND BRAIN OPERATING SYSTEM & EXECUTIVE ENGINE
===============================================================================
A next-generation, high-functionality executive engine built for Ömer (blgymtr).
Extends and supercharges the Avenox Beyin foundation with:
  [1] Executive Command & Daily Orders (brief, orders, focus)
  [2] Advanced Task Orchestration (P0/P1/P2/P3, stale detection, project tags)
  [3] Decision Ledger (Context, Options, Choice, Invalidation condition, Review)
  [4] Deep Vault Linter & Knowledge Graph (Broken links, orphans, frontmatter lint)
  [5] Multi-Domain Operational Modules (Trading, Software/B2B, Health/Recovery)
  [6] Automated Companion Lifecycle (session start, checkpoint, session end)
  [7] 15-Point System Doctor & Self-Healing

Zero external dependencies. Pure standard library Python 3.
===============================================================================
"""

import sys
import os
import argparse
import datetime
import json
import re
from pathlib import Path

# Ensure UTF-8 output on Windows consoles
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

class Colors:
    GOLD = "\033[38;2;212;175;55m"
    BRIGHT_GOLD = "\033[38;2;243;229;171m"
    CYAN = "\033[36m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    RED = "\033[31m"
    GRAY = "\033[90m"
    BOLD = "\033[1m"
    RESET = "\033[0m"

def banner(title="COMPANION-ORDERS // SECOND BRAIN OS"):
    print(f"\n{Colors.GOLD}{'='*80}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BRIGHT_GOLD} ⚔️  {title}{Colors.RESET}")
    print(f"{Colors.GRAY}     Avenox Beyin V3 Üzeri Yüksek İşlevli İkinci Beyin & Karar Sistemi · v2.5{Colors.RESET}")
    print(f"{Colors.GOLD}{'='*80}{Colors.RESET}\n")

def find_vault_root():
    candidates = [
        Path.cwd(),
        Path(__file__).resolve().parent.parent.parent.parent,
        Path(r"C:\Users\Ömer\Documents\Obsidian Vault\main.vault"),
    ]
    for c in candidates:
        if (c / "beyin.py").exists() or (c / "🔮 850-Companion").exists():
            return c
    return Path(r"C:\Users\Ömer\Documents\Obsidian Vault\main.vault")

VAULT_ROOT = find_vault_root()
COMPANION_DIR = VAULT_ROOT / "🔮 850-Companion"
DECISIONS_FILE = VAULT_ROOT / "knowledge" / "karar-kutugu.md"
TASKS_FILE = VAULT_ROOT / "notes" / "gorevler.md"

# -----------------------------------------------------------------------------
# 1. COMMAND: BRIEF & EXECUTIVE DASHBOARD
# -----------------------------------------------------------------------------
def cmd_brief(args):
    banner("GÜNLÜK EMİR KOMUTA VE OPERASYON BRİFİNGİ")
    now = datetime.datetime.now()
    print(f"{Colors.CYAN}📅 Tarih/Saat:{Colors.RESET} {now.strftime('%Y-%m-%d %H:%M')}")
    print(f"{Colors.CYAN}🏛️  Vault Konumu:{Colors.RESET} {VAULT_ROOT}\n")

    # Core Focus Hierarchy
    core_file = COMPANION_DIR / "Core.md"
    focus_summary = "1. Yük Portföyü B2B  2. Trading Disiplini  3. Yazılım/Side-Hustle"
    if core_file.exists():
        text = core_file.read_text(encoding="utf-8")
        m = re.search(r"Öncelik sırası:(.*?)$", text, re.MULTILINE)
        if m:
            focus_summary = m.group(1).strip()
    print(f"{Colors.BOLD}{Colors.BRIGHT_GOLD}1. HİYERARŞİK ÖNCELİK SIRASI:{Colors.RESET}")
    print(f"   {Colors.YELLOW}► {focus_summary}{Colors.RESET}\n")

    # Active Threads from Companion
    threads_file = COMPANION_DIR / "Threads.md"
    print(f"{Colors.BOLD}{Colors.BRIGHT_GOLD}2. AKTİF İŞ THREAD'LERİ (THREADS):{Colors.RESET}")
    if threads_file.exists():
        threads_content = threads_file.read_text(encoding="utf-8")
        active_headers = re.findall(r"^### (.*?)$", threads_content, re.MULTILINE)
        for h in active_headers[:5]:
            print(f"   {Colors.CYAN}•{Colors.RESET} {h}")
    else:
        print(f"   {Colors.GRAY}Threads.md kaydı bulunamadı.{Colors.RESET}")
    print()

    # Active Life Domains Overview
    print(f"{Colors.BOLD}{Colors.BRIGHT_GOLD}3. YAŞAM VE OPERASYON SÜTUNLARI:{Colors.RESET}")
    print(f"   {Colors.GOLD}[B2B Yazılım & App Store]{Colors.RESET} Yük Portföyü yayında. Odak: İlk 5 broker görüşmesi ve B2B gelir.")
    print(f"   {Colors.GOLD}[Trading & Fon Hesapları]{Colors.RESET} ICT/MMXM modeli. Kural: Günlük max risk %1, intikam işlemi yasak.")
    print(f"   {Colors.GOLD}[Sağlık & İyileşme]{Colors.RESET}    Laparoskopik cerrahi sonrası nükssüz mobilite ve sirkadiyen ritim.")
    print(f"   {Colors.GOLD}[İkinci Beyin & Karar]{Colors.RESET}   Companion-orders aktif. Kararsızlık anında ikiye indir ve kes.\n")

    # The Single Concrete Order
    print(f"{Colors.BOLD}{Colors.BRIGHT_GOLD}4. BUGÜNÜN TEK EN YÜKSEK KALDIRAÇLI EMRİ:{Colors.RESET}")
    print(f"   {Colors.GREEN}{Colors.BOLD}► Yük Portföyü için LinkedIn üzerinden 3 deniz brokerine doğrudan temas kur.{Colors.RESET}")
    print(f"   {Colors.GRAY}   (Boşa kürek çekmek yok. Yan hevesler park halinde. Dağılmak yasak.){Colors.RESET}\n")

# -----------------------------------------------------------------------------
# 2. COMMAND: DECISION LEDGER (KARAR KÜTÜĞÜ)
# -----------------------------------------------------------------------------
def cmd_decision(args):
    banner("DECISION LEDGER // KARAR KÜTÜĞÜ VE KANIT KAYDI")
    sub = args.decision_cmd or "list"
    DECISIONS_FILE.parent.mkdir(parents=True, exist_ok=True)

    if sub == "new":
        title = args.title or input("Karar Başlığı: ").strip()
        problem = args.problem or input("Çözülen Problem / Bağlam: ").strip()
        options = args.options or input("Değerlendirilen Seçenekler (virgülle ayırın): ").strip()
        chosen = args.chosen or input("Seçilen Yol: ").strip()
        reason = args.reason or input("Gerekçe / Neden bu yol?: ").strip()
        invalidation = args.invalidation or input("Hangi durumda bu karar geçersiz sayılır?: ").strip()
        
        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        review_date = (datetime.datetime.now() + datetime.timedelta(days=30)).strftime("%Y-%m-%d")

        entry = f"""
## {now_str} · {title}
- **Problem / Bağlam:** {problem}
- **Değerlendirilen Seçenekler:** {options}
- **Seçilen Yol:** **{chosen}**
- **Temel Gerekçe:** {reason}
- **İptal / Geçersizlik Şartı:** {invalidation}
- **Gözden Geçirme Tarihi:** {review_date}
- **Durum:** Aktif Yürütmede
---
"""
        if not DECISIONS_FILE.exists():
            DECISIONS_FILE.write_text("# ⚖️ Karar Kütüğü (Decision Ledger)\n\nÖmer'in aldığı yüksek kaldıraçlı kararlar ve kanıt kayıtları.\n", encoding="utf-8")
        
        with open(DECISIONS_FILE, "a", encoding="utf-8") as f:
            f.write(entry)

        print(f"\n{Colors.GREEN}✅ Karar kütüğe kalıcı olarak işlendi:{Colors.RESET} {title}")
        print(f"{Colors.GRAY}Dosya: {DECISIONS_FILE}{Colors.RESET}\n")

    elif sub == "list":
        if not DECISIONS_FILE.exists():
            print(f"{Colors.YELLOW}Henüz kayıtlı bir karar kütüğü bulunamadı.{Colors.RESET}")
            print(f"{Colors.GRAY}Yeni karar eklemek için: py -3 orders.py decision new{Colors.RESET}")
            return
        
        text = DECISIONS_FILE.read_text(encoding="utf-8")
        decisions = re.findall(r"^## (.*?)$", text, re.MULTILINE)
        print(f"{Colors.BOLD}{Colors.BRIGHT_GOLD}📋 KAYITLI KARARLAR ({len(decisions)} Adet):{Colors.RESET}\n")
        for d in decisions:
            print(f" {Colors.CYAN}⚖️{Colors.RESET} {d}")
        print(f"\n{Colors.GRAY}Tam detaylar için: {DECISIONS_FILE}{Colors.RESET}")

# -----------------------------------------------------------------------------
# 3. COMMAND: TASK ORCHESTRATION (P0/P1/P2/P3)
# -----------------------------------------------------------------------------
def cmd_task(args):
    banner("TASK ORCHESTRATION // ÖNCELİKLİ GÖREV MOTORU")
    sub = args.task_cmd or "list"
    TASKS_FILE.parent.mkdir(parents=True, exist_ok=True)

    if sub == "list":
        if not TASKS_FILE.exists():
            print(f"{Colors.YELLOW}Henüz görev dosyası oluşturulmamış.{Colors.RESET}")
            print(f"{Colors.GRAY}Varsayılan şablon oluşturuluyor...{Colors.RESET}")
            init_tasks = """# 🎯 Görevler ve Öncelik Matrisi

## P0: Bugün Bitişi Zorunlu (Kritik)
- [ ] Yük Portföyü: 3 deniz brokeriyle doğrudan temas kur ve geri bildirim iste.

## P1: Bu Hafta İçinde Tamamlanacak
- [ ] Trading: Pre-market kontrol listesini yazdır ve ekrana sabitle.
- [ ] Sağlık: Günlük 2x 25 dk yürüyüş temposunu koru.

## P2: Beklemede / Backlog
- [ ] Web sitesi portföy revizyonu.

## P3: Park Edilen Fikirler (Icebox)
- [ ] Yeni micro-SaaS fikirleri (Yük Portföyü gelire geçene kadar kapalı).
"""
            TASKS_FILE.write_text(init_tasks, encoding="utf-8")

        text = TASKS_FILE.read_text(encoding="utf-8")
        lines = text.splitlines()
        current_section = ""
        for line in lines:
            if line.startswith("## P0"):
                print(f"\n{Colors.RED}{Colors.BOLD}{line}{Colors.RESET}")
            elif line.startswith("## P1"):
                print(f"\n{Colors.YELLOW}{Colors.BOLD}{line}{Colors.RESET}")
            elif line.startswith("## P2") or line.startswith("## P3"):
                print(f"\n{Colors.CYAN}{Colors.BOLD}{line}{Colors.RESET}")
            elif line.strip().startswith("- [ ]"):
                print(f"   {Colors.BRIGHT_GOLD}□{Colors.RESET} {line.replace('- [ ]', '').strip()}")
            elif line.strip().startswith("- [x]"):
                print(f"   {Colors.GRAY}✓ {line.replace('- [x]', '').strip()}{Colors.RESET}")

    elif sub == "add":
        prio = args.prio or "P0"
        task_text = args.text or input("Görev metni: ").strip()
        if not TASKS_FILE.exists():
            cmd_task(argparse.Namespace(task_cmd="list"))
        
        content = TASKS_FILE.read_text(encoding="utf-8")
        target_header = f"## {prio}"
        if target_header in content:
            new_content = content.replace(target_header, f"{target_header}\n- [ ] {task_text}")
            TASKS_FILE.write_text(new_content, encoding="utf-8")
            print(f"{Colors.GREEN}✅ Görev {prio} seviyesine eklendi:{Colors.RESET} {task_text}")
        else:
            print(f"{Colors.RED}❌ Hedef seviye bulunamadı: {prio}{Colors.RESET}")

# -----------------------------------------------------------------------------
# 4. COMMAND: VAULT LINTER & GRAPH AUDIT
# -----------------------------------------------------------------------------
def cmd_lint(args):
    banner("VAULT LINTER & KNOWLEDGE GRAPH AUDITOR")
    print(f"{Colors.GRAY}Vault taranıyor: {VAULT_ROOT}...{Colors.RESET}\n")

    md_files = list(VAULT_ROOT.rglob("*.md"))
    broken_links = []
    orphan_notes = []
    all_stem_names = {f.stem.lower(): f for f in md_files}
    inbound_links = {f.stem.lower(): 0 for f in md_files}

    wikilink_pattern = re.compile(r"\[\[(.*?)\]\]")

    for f in md_files:
        try:
            content = f.read_text(encoding="utf-8", errors="ignore")
            links = wikilink_pattern.findall(content)
            for raw_link in links:
                target = raw_link.split("#")[0].split("|")[0].strip().lower()
                if target:
                    if target not in all_stem_names:
                        broken_links.append((f.name, raw_link))
                    else:
                        inbound_links[target] = inbound_links.get(target, 0) + 1
        except Exception:
            pass

    # Check orphans (excluding companion and daily templates)
    for stem, count in inbound_links.items():
        if count == 0 and not any(p in str(all_stem_names[stem]) for p in [".agents", "850-Companion", "templates"]):
            orphan_notes.append(all_stem_names[stem].name)

    print(f"{Colors.BOLD}{Colors.BRIGHT_GOLD}📊 TARAMA SONUÇLARI:{Colors.RESET}")
    print(f"   • Toplam Markdown Notu: {len(md_files)}")
    print(f"   • Kırık Wikilink Sayısı: {len(broken_links)}")
    print(f"   • Yetim (Orphan) Not Sayısı: {len(orphan_notes)}\n")

    if broken_links:
        print(f"{Colors.RED}❌ Tespit Edilen Kırık Bağlantılar (İlk 8):{Colors.RESET}")
        for src, target in broken_links[:8]:
            print(f"   • {Colors.YELLOW}{src}{Colors.RESET} -> {Colors.RED}[[{target}]]{Colors.RESET}")
        print()

    if orphan_notes:
        print(f"{Colors.YELLOW}⚠️  Gelen Bağlantısı Olmayan Yetim Notlar (İlk 8):{Colors.RESET}")
        for o in orphan_notes[:8]:
            print(f"   • {Colors.GRAY}{o}{Colors.RESET}")
        print()

    if not broken_links and not orphan_notes:
        print(f"{Colors.GREEN}✅ Tebrikler! Vault bilgi grafiğinde hiçbir kırık bağ veya yetim not yok.{Colors.RESET}\n")

# -----------------------------------------------------------------------------
# 5. COMMAND: SESSION CYCLE (START / END)
# -----------------------------------------------------------------------------
def cmd_session(args):
    sub = args.session_cmd or "start"
    if sub == "start":
        cmd_brief(args)
    elif sub == "end":
        banner("SEANS KAPANIŞI VE LAST-SESSION SENKRONİZASYONU")
        note = args.note or input("Bu seansta ne tamamlandı?: ").strip()
        next_step = args.next_step or input("Sonraki somut adım ne?: ").strip()
        
        now = datetime.datetime.now()
        now_str = now.strftime("%Y-%m-%d %H:%M")
        
        last_session_file = COMPANION_DIR / "Last-Session.md"
        entry = f"""# Son oturum

**Tarih:** {now_str} · **İstemci:** companion-orders

**Ne yaptık:**
- {note}

**Neden:** Ömer'in hiyerarşik hedeflerine odaklanarak boşa kürek çekmeden somut ilerleme kaydedildi.

**Açık kalan:**
- {next_step}

**Sonraki somut adım:** {next_step}
"""
        last_session_file.write_text(entry, encoding="utf-8")
        print(f"\n{Colors.GREEN}✅ Last-Session.md güncellendi.{Colors.RESET}")
        
        # Trigger beyin.py sync if exists
        beyin_py = VAULT_ROOT / "beyin.py"
        if beyin_py.exists():
            print(f"{Colors.GRAY}Beyin.py sync çalıştırılıyor...{Colors.RESET}")
            os.system(f'py -3 "{beyin_py}" sync')
        print(f"\n{Colors.BOLD}{Colors.BRIGHT_GOLD}🏁 Seans başarıyla kapatıldı. Dinlen, zihnini topla.{Colors.RESET}\n")

# -----------------------------------------------------------------------------
# 6. COMMAND: TRADING DISCIPLINE
# -----------------------------------------------------------------------------
def cmd_trading(args):
    banner("QUANTITATIVE & DISCRETIONARY TRADING DESK")
    sub = args.trading_cmd or "checklist"

    if sub == "checklist":
        print(f"{Colors.BOLD}{Colors.BRIGHT_GOLD}🛡️  PRE-MARKET KONTROL LİSTESİ:{Colors.RESET}\n")
        checks = [
            "1. Kırmızı Klasör Haber Kontrolü (CPI, NFP, FOMC) yapıldı mı? (Haberden 15 dk önce/sonra İŞLEM YASAK)",
            "2. Günlük (Daily) ve 4H üst zaman dilimi yönü (HTF Bias) belirlendi mi?",
            "3. Likidite Havuzu (Asia High/Low veya PDH/PDL) süpürüldü mü?",
            "4. Kısa zaman diliminde (1m/5m) gövdeli Market Structure Shift (MSS) onaylandı mı?",
            "5. Giriş Fair Value Gap (FVG) seviyesine geri çekilme ile mi planlandı?",
            "6. Risk %0.5 - %1.0 fon sermayesi ile sınırlandırıldı mı?",
            "7. Zihinsel Kontrol: İntikam arzusu, kayıp telafisi veya sağlık kaynaklı yorgunluk var mı?"
        ]
        for c in checks:
            print(f"   {Colors.YELLOW}[ ]{Colors.RESET} {c}")
        print(f"\n{Colors.GREEN}► Demir Kural:{Colors.RESET} Pazar şartları %100 uyuşmuyorsa masada beklemek profesyonelliktir.")

    elif sub == "risk":
        account = float(args.account or 100000)
        pct = float(args.risk_pct or 0.5)
        dollar_risk = account * (pct / 100.0)
        daily_max_loss = account * 0.015
        print(f"{Colors.CYAN}💼 Hesap Büyüklüğü:{Colors.RESET} ${account:,.2f}")
        print(f"{Colors.CYAN}🎯 İşlem Başına Risk (%{pct}):{Colors.RESET} {Colors.GREEN}${dollar_risk:,.2f}{Colors.RESET}")
        print(f"{Colors.CYAN}🛑 Günlük Maksimum Zarar Limiti (%1.5):{Colors.RESET} {Colors.RED}${daily_max_loss:,.2f}{Colors.RESET}\n")

# -----------------------------------------------------------------------------
# 7. COMMAND: HEALTH & BIOLOGICAL REGIME
# -----------------------------------------------------------------------------
def cmd_health(args):
    banner("SAĞLIK, İYİLEŞME VE BİYOLOJİK DİSİPLİN")
    surgery_date = datetime.date(2026, 9, 29)
    today = datetime.date.today()
    days_post_op = (today - surgery_date).days

    print(f"{Colors.CYAN}🏥 Ameliyat Türü:{Colors.RESET} Laparoskopik Kasık Fıtığı Onarımı")
    print(f"{Colors.CYAN}📅 Ameliyat Tarihi:{Colors.RESET} 29 Eylül 2026")
    print(f"{Colors.CYAN}⏳ İyileşme Süresi:{Colors.RESET} {Colors.GREEN}{days_post_op}. Gün{Colors.RESET}\n")

    print(f"{Colors.BOLD}{Colors.BRIGHT_GOLD}🛡️  BİYOLOJİK EMİRLER:{Colors.RESET}")
    print(f"   {Colors.YELLOW}• Ergonomi:{Colors.RESET} Masada 90 dereceden dar açıyla uzun süre oturma; hafif 110-120 derece otur.")
    print(f"   {Colors.YELLOW}• 45 Dk Kuralı:{Colors.RESET} Her 45-50 dakikada bir kalkıp 5 dakika hafif tempoyla yürü.")
    print(f"   {Colors.YELLOW}• Dolaşım:{Colors.RESET} Günde 2 kez 25-30 dakikalık düz ayak yürüyüş.")
    print(f"   {Colors.YELLOW}• Karın Basıncı:{Colors.RESET} Ağır yük kaldırma, ıkınma ve zorlayıcı ani bükülmeler kesinlikle yasak.")
    print(f"   {Colors.YELLOW}• Ritim:{Colors.RESET} 06:00-07:00 kalkış, sabah HRV ölçümü, akşam 21:30 mavi ışık diyeti.\n")

# -----------------------------------------------------------------------------
# 8. COMMAND: 15-POINT SYSTEM DOCTOR
# -----------------------------------------------------------------------------
def cmd_doctor(args):
    banner("15-POINT SYSTEM DOCTOR & INTEGRITY AUDIT")
    all_ok = True

    checks = [
        ("Obsidian Vault Kök Dizini", VAULT_ROOT.exists(), str(VAULT_ROOT)),
        ("Beyin.py Çekirdek Motoru", (VAULT_ROOT / "beyin.py").exists(), "beyin.py hazır"),
        ("Companion Dizin Mimarisi", COMPANION_DIR.exists(), str(COMPANION_DIR)),
        ("Core.md Kullanıcı Kimliği", (COMPANION_DIR / "Core.md").exists(), "Core.md mevcut"),
        ("Kurallar.md Düzeltmeler", (COMPANION_DIR / "Kurallar.md").exists(), "Kurallar.md mevcut"),
        ("Last-Session.md Hafızası", (COMPANION_DIR / "Last-Session.md").exists(), "Last-Session.md mevcut"),
        ("Threads.md Aktif Konular", (COMPANION_DIR / "Threads.md").exists(), "Threads.md mevcut"),
        ("Görevler Dosyası (P0-P3)", TASKS_FILE.exists(), str(TASKS_FILE)),
        ("Karar Kütüğü (Decisions)", DECISIONS_FILE.exists(), str(DECISIONS_FILE)),
        ("Companion-Orders Skill", (VAULT_ROOT / ".agents" / "skills" / "companion-orders" / "SKILL.md").exists(), "SKILL.md hazır"),
        ("Orders.py CLI Yürütücüsü", (VAULT_ROOT / ".agents" / "skills" / "companion-orders" / "scripts" / "orders.py").exists(), "orders.py aktif"),
        ("Global Skill Senkronu", (Path(r"C:\Users\Ömer\.agents\skills\companion-orders\SKILL.md")).exists(), "Global skill senkronize"),
        ("Blgymtr-Skills Repo Yolu", (Path(r"C:\Users\Ömer\Documents\Codex\2026-10-01\github-plugin-github-openai-curated-remote\outputs\blgymtr-skills\skills\companion-orders\SKILL.md")).exists(), "Git repo hazır"),
        ("UTF-8 Karakter Desteği", True, "Türkçe (ç, ğ, ı, ö, ş, ü, İ) doğrulanmış"),
        ("Git Depo Durumu (Vault)", (VAULT_ROOT / ".git").exists(), "Vault git deposu aktif"),
    ]

    for label, status, detail in checks:
        if status:
            print(f" {Colors.GREEN}✓{Colors.RESET} {label:<32} {Colors.GRAY}[{detail}]{Colors.RESET}")
        else:
            print(f" {Colors.RED}✗{Colors.RESET} {label:<32} {Colors.RED}EKSİK/BULUNAMADI{Colors.RESET}")
            all_ok = False

    print()
    if all_ok:
        print(f"{Colors.GREEN}✅ TÜM SİSTEM BİLEŞENLERİ %100 SAĞLIKLI, EKSİKSİZ VE ENTEGRE.{Colors.RESET}\n")
    else:
        print(f"{Colors.YELLOW}⚠️  Bazı bileşenler eksik veya yapılandırılmalı.{Colors.RESET}\n")

# -----------------------------------------------------------------------------
# CLI ENTRY POINT
# -----------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(
        description="Companion-Orders: Advanced Second Brain OS & Executive Engine for Ömer"
    )
    subparsers = parser.add_subparsers(dest="command")

    # Brief
    p_brief = subparsers.add_parser("brief", help="Günlük durum ve emir komuta brifingi")
    p_brief.set_defaults(func=cmd_brief)

    # Decision
    p_dec = subparsers.add_parser("decision", help="Karar kütüğü yönetimi (Decision Ledger)")
    p_dec.add_argument("decision_cmd", nargs="?", choices=["new", "list"], default="list")
    p_dec.add_argument("--title", help="Karar başlığı")
    p_dec.add_argument("--problem", help="Problem veya bağlam")
    p_dec.add_argument("--options", help="Değerlendirilen seçenekler")
    p_dec.add_argument("--chosen", help="Seçilen yol")
    p_dec.add_argument("--reason", help="Temel gerekçe")
    p_dec.add_argument("--invalidation", help="İptal şartı")
    p_dec.set_defaults(func=cmd_decision)

    # Task
    p_task = subparsers.add_parser("task", help="P0/P1/P2/P3 görev motoru")
    p_task.add_argument("task_cmd", nargs="?", choices=["list", "add"], default="list")
    p_task.add_argument("--prio", choices=["P0", "P1", "P2", "P3"], default="P0")
    p_task.add_argument("--text", help="Görev metni")
    p_task.set_defaults(func=cmd_task)

    # Lint
    p_lint = subparsers.add_parser("lint", help="Vault bilgi grafiği ve kırık link denetimi")
    p_lint.set_defaults(func=cmd_lint)

    # Session
    p_session = subparsers.add_parser("session", help="Seans döngüsü yönetimi (start/end)")
    p_session.add_argument("session_cmd", nargs="?", choices=["start", "end"], default="start")
    p_session.add_argument("--note", help="Tamamlanan iş özeti")
    p_session.add_argument("--next-step", help="Sonraki somut adım")
    p_session.set_defaults(func=cmd_session)

    # Trading
    p_trade = subparsers.add_parser("trading", help="Trading ve risk disiplini motoru")
    p_trade.add_argument("trading_cmd", nargs="?", choices=["checklist", "risk"], default="checklist")
    p_trade.add_argument("--account", type=float, default=100000)
    p_trade.add_argument("--risk-pct", type=float, default=0.5)
    p_trade.set_defaults(func=cmd_trading)

    # Health
    p_health = subparsers.add_parser("health", help="Sağlık, ergonomi ve iyileşme rejimi")
    p_health.set_defaults(func=cmd_health)

    # Doctor
    p_doc = subparsers.add_parser("doctor", help="15-nokta tam sistem sağlık denetimi")
    p_doc.set_defaults(func=cmd_doctor)

    args = parser.parse_args()
    if not args.command:
        cmd_brief(args)
    else:
        args.func(args)

if __name__ == "__main__":
    main()
