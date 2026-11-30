#!/usr/bin/env python3
"""Interactive Graphical Brain Control Cockpit (`serve` on 127.0.0.1 and `--export-html` snapshot).

Zero external dependencies, 100% offline-capable (no external CDNs), strict localhost
loopback binding (`127.0.0.1`), Origin validation, and cryptographic CSRF token protection.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import datetime as dt
import http.server
import json
import secrets
import threading
import webbrowser
from pathlib import Path
from typing import Any

import co_knowledge
import co_lifecycle
import co_orders
import co_store
import co_views


def build_cockpit_snapshot(
    store: co_store.CompanionStore,
    adapter: co_store.VaultAdapter,
    *,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Assemble a complete, privacy-scrubbed graphical telemetry & graph snapshot."""
    ref_now = now or dt.datetime.now(dt.timezone.utc)
    co_knowledge.compute_graph_metrics(store, now=ref_now)

    doctor = co_lifecycle.run_system_doctor(store, adapter, now=ref_now)
    brief = co_lifecycle.compose_executive_brief(store, top_n=12, now=ref_now)
    all_orders = co_orders.rank_executive_orders(store, now=ref_now, include_blocked=True, limit=60)
    decisions = co_knowledge.list_decisions(store, status_filter="all", now=ref_now)
    alerts = co_knowledge.scan_decision_alerts(store, now=ref_now)
    triage = co_views.run_inbox_triage(store, now=ref_now)
    distill_staged = co_lifecycle.list_distill_candidates(store, state_filter="staged")
    stats = co_views.compute_telemetry_stats(store, window_days=14, now=ref_now)

    # Full public knowledge graph (nodes + directed edges)
    node_rows = store.conn.execute(
        """
        SELECT gm.node_key, gm.note_id, COALESCE(n.title, gm.phantom_title) AS label,
               n.rel_path, COALESCE(n.note_type, 'phantom') AS note_type,
               n.project_key, n.area_key, COALESCE(n.word_count, 0) AS word_count,
               gm.in_degree, gm.out_degree, gm.pagerank, gm.authority_score,
               gm.hub_score, gm.bridge_score, gm.graph_score, gm.cluster_id,
               gm.blind_spot_score
        FROM graph_metrics gm
        LEFT JOIN notes n ON n.note_id = gm.note_id
        WHERE (n.is_private IS NULL OR n.is_private = 0)
        ORDER BY gm.graph_score DESC
        LIMIT 220
        """
    ).fetchall()

    allowed_keys = {str(r["node_key"]) for r in node_rows}
    graph_nodes = [
        {
            "id": str(r["node_key"]),
            "label": str(r["label"]),
            "rel_path": r["rel_path"],
            "note_type": str(r["note_type"]),
            "project_key": r["project_key"],
            "is_phantom": r["note_id"] is None,
            "word_count": int(r["word_count"]),
            "in_degree": int(r["in_degree"]),
            "out_degree": int(r["out_degree"]),
            "pagerank": float(r["pagerank"]),
            "authority": float(r["authority_score"]),
            "hub": float(r["hub_score"]),
            "bridge": float(r["bridge_score"]),
            "graph_score": float(r["graph_score"]),
            "cluster_id": int(r["cluster_id"]),
            "blind_spot_score": float(r["blind_spot_score"]),
        }
        for r in node_rows
    ]

    link_rows = store.conn.execute(
        """
        SELECT l.src_note_id, l.dst_note_id, l.raw_target, l.edge_weight, l.context_type, s.is_private AS src_priv
        FROM links l
        JOIN notes s ON s.note_id = l.src_note_id
        WHERE s.is_private = 0
        """
    ).fetchall()

    edge_agg: dict[tuple[str, str], float] = {}
    for lr in link_rows:
        src_k = f"note:{int(lr['src_note_id'])}"
        if lr["dst_note_id"] is not None:
            dst_k = f"note:{int(lr['dst_note_id'])}"
        else:
            import co_parser

            dst_k = f"phantom:{co_parser.fold_text(str(lr['raw_target']).strip())}"
        if src_k in allowed_keys and dst_k in allowed_keys and src_k != dst_k:
            edge_agg[(src_k, dst_k)] = edge_agg.get((src_k, dst_k), 0.0) + float(lr["edge_weight"])

    graph_edges = [
        {"source": s, "target": t, "weight": round(w, 2)}
        for (s, t), w in sorted(edge_agg.items())
    ]

    return {
        "generated_at_utc": co_store.utc_now_iso(ref_now),
        "vault_name": store.vault_root.name,
        "backend_mode": adapter.mode,
        "doctor": doctor,
        "brief": brief,
        "all_orders": all_orders["orders"],
        "decisions": decisions,
        "decision_alerts": alerts,
        "graph": {"nodes": graph_nodes, "edges": graph_edges},
        "triage": triage,
        "distill_staged": distill_staged,
        "stats": stats,
    }


COCKPIT_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>companion-orders // Brain Control Cockpit</title>
<style>
  :root {
    --bg: #090d16;
    --panel: #111827;
    --panel-alt: #1e293b;
    --border: #283548;
    --text: #f1f5f9;
    --muted: #94a3b8;
    --teal: #2dd4bf;
    --sky: #38bdf8;
    --amber: #f59e0b;
    --red: #ef4444;
    --green: #10b981;
    --purple: #a78bfa;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg);
    color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 13.5px;
    line-height: 1.45;
  }
  header {
    display: flex; align-items: center; justify-content: space-between;
    padding: 12px 20px; background: var(--panel); border-bottom: 1px solid var(--border);
    position: sticky; top: 0; z-index: 20;
  }
  .brand { display: flex; align-items: center; gap: 12px; }
  .brand-dot { width: 12px; height: 12px; border-radius: 50%; background: var(--teal); box-shadow: 0 0 12px rgba(45,212,191,0.5); }
  .brand h1 { font-size: 16px; font-weight: 700; letter-spacing: 0.3px; }
  .badge {
    font-family: ui-monospace, "SF Mono", Consolas, monospace;
    font-size: 11px; padding: 3px 8px; border-radius: 5px;
    background: var(--panel-alt); border: 1px solid var(--border); color: var(--teal);
  }
  .top-actions { display: flex; align-items: center; gap: 8px; }
  button, select, input {
    background: var(--panel-alt); color: var(--text); border: 1px solid var(--border);
    border-radius: 6px; padding: 6px 10px; font-size: 12.5px; font-family: inherit;
  }
  button { cursor: pointer; font-weight: 600; transition: border-color 0.15s, background 0.15s; }
  button:hover:not(:disabled) { border-color: var(--teal); background: #243247; }
  button:disabled { opacity: 0.45; cursor: not-allowed; }
  .btn-primary { background: #0d3d38; border-color: var(--teal); color: var(--teal); }
  .btn-danger { background: #3b1319; border-color: var(--red); color: #fca5a5; }
  .tabs {
    display: flex; gap: 6px; padding: 10px 20px; background: #0c121e; border-bottom: 1px solid var(--border);
  }
  .tab-btn { background: transparent; border-color: transparent; color: var(--muted); padding: 6px 14px; }
  .tab-btn.active { background: var(--panel-alt); border-color: var(--teal); color: var(--text); }
  .kpi-strip {
    display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; padding: 14px 20px;
  }
  .kpi-card {
    background: var(--panel); border: 1px solid var(--border); border-radius: 9px;
    padding: 12px 14px; display: flex; align-items: center; justify-content: space-between;
  }
  .kpi-label { font-size: 11.5px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.5px; }
  .kpi-val { font-size: 20px; font-weight: 700; margin-top: 3px; font-family: ui-monospace, Consolas, monospace; }
  .kpi-sub { font-size: 11px; color: var(--muted); margin-top: 2px; }
  .grid-main {
    display: grid; grid-template-columns: 1.35fr 1fr; gap: 14px; padding: 0 20px 24px;
  }
  .card {
    background: var(--panel); border: 1px solid var(--border); border-radius: 10px;
    padding: 14px; display: flex; flex-direction: column; gap: 10px;
  }
  .card-header {
    display: flex; align-items: center; justify-content: space-between;
    border-bottom: 1px solid var(--border); padding-bottom: 8px;
  }
  .card-title { font-size: 14px; font-weight: 700; color: var(--sky); }
  #graph-canvas {
    width: 100%; height: 430px; background: #070a12; border-radius: 8px;
    border: 1px solid #1e293b; cursor: grab;
  }
  .node-inspector {
    background: #0c121e; border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px;
  }
  .metric-bar-row { display: flex; align-items: center; gap: 8px; margin-top: 5px; font-size: 11.5px; }
  .metric-bar-bg { flex: 1; height: 7px; background: #1e293b; border-radius: 4px; overflow: hidden; }
  .metric-bar-fill { height: 100%; background: var(--teal); border-radius: 4px; }
  .order-list { display: flex; flex-direction: column; gap: 8px; max-height: 410px; overflow-y: auto; }
  .order-item {
    background: #0c121e; border: 1px solid var(--border); border-left: 3px solid var(--teal);
    border-radius: 7px; padding: 9px 11px; display: flex; flex-direction: column; gap: 6px;
  }
  .order-item.p0 { border-left-color: var(--red); }
  .order-item.blocked { border-left-color: #475569; opacity: 0.68; }
  .order-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
  .pill {
    font-family: ui-monospace, Consolas, monospace; font-size: 10.5px; padding: 1px 6px;
    border-radius: 4px; background: #1e293b; color: var(--amber);
  }
  .pill.inh { color: var(--teal); border: 1px solid rgba(45,212,191,0.4); }
  .pill.err { color: #fca5a5; background: #3b1319; }
  .hidden { display: none !important; }
  .knife-row {
    display: grid; grid-template-columns: 1.4fr repeat(4, 1fr) auto; gap: 8px; align-items: center;
    background: #0c121e; padding: 8px; border-radius: 7px; border: 1px solid var(--border);
  }
  .toast {
    position: fixed; bottom: 18px; right: 20px; background: #0b3b3a; border: 1px solid var(--teal);
    color: var(--text); padding: 10px 16px; border-radius: 8px; font-weight: 600; z-index: 50;
  }
</style>
</head>
<body>
<header>
  <div class="brand">
    <div class="brand-dot"></div>
    <h1>companion-orders <span style="color:var(--muted);font-weight:400;">// Brain Control Cockpit</span></h1>
    <span class="badge" id="hdr-vault"></span>
    <span class="badge" id="hdr-mode"></span>
  </div>
  <div class="top-actions">
    <input type="text" id="global-filter" placeholder="Filter graph & orders..." style="width:190px;">
    <button class="btn-primary" id="btn-sync" onclick="triggerSync(false)">↻ Sync</button>
    <button onclick="toggleLang()" id="btn-lang">TR / EN</button>
  </div>
</header>

<div class="tabs">
  <button class="tab-btn active" onclick="switchTab('cockpit', this)" data-i18n="tab_cockpit">1. Beyin Grafiği & Emir Komuta</button>
  <button class="tab-btn" onclick="switchTab('decisions', this)" data-i18n="tab_decisions">2. Karar Kütüğü (ADR) & Binary Knife</button>
  <button class="tab-btn" onclick="switchTab('hygiene', this)" data-i18n="tab_hygiene">3. Triage, Damıtım & Sistem Doktoru</button>
</div>

<section class="kpi-strip" id="kpi-strip"></section>

<!-- TAB 1: GRAPH & ORDERS COCKPIT -->
<main id="view-cockpit" class="grid-main">
  <div class="card">
    <div class="card-header">
      <span class="card-title" data-i18n="graph_title">Canlı Etkileşimli Bilgi Grafiği (PageRank · HITS · Kör Noktalar)</span>
      <div style="display:flex;gap:6px;">
        <select id="graph-mode-select" onchange="renderGraph()">
          <option value="all">All Nodes</option>
          <option value="hubs">Top Hubs & Authorities</option>
          <option value="blindspots">Blind Spots Only</option>
        </select>
        <button onclick="resetGraphCamera()">Reset Zoom</button>
      </div>
    </div>
    <canvas id="graph-canvas" width="760" height="430"></canvas>
    <div class="node-inspector" id="node-inspector">
      <div style="color:var(--muted);">Click or hover any node in the brain graph to inspect PageRank, Authority, Hub, Bridge, and Blind-Spot leverage.</div>
    </div>
  </div>

  <div style="display:flex;flex-direction:column;gap:14px;">
    <div class="card">
      <div class="card-header">
        <span class="card-title" data-i18n="quad_title">Proje İvme (Momentum) vs. Bayatlama (Staleness) Matrisi</span>
        <span class="badge" id="wip-badge"></span>
      </div>
      <div id="quadrant-svg-wrap"></div>
    </div>

    <div class="card">
      <div class="card-header">
        <span class="card-title" data-i18n="orders_title">İcra Emirleri & DAG Kilit Kontrolü</span>
        <span class="badge" id="ready-count-badge"></span>
      </div>
      <div style="display:flex;gap:6px;">
        <input type="text" id="new-task-text" placeholder="Yeni görev / emir ekle..." style="flex:1;">
        <select id="new-task-prio"><option>P0</option><option selected>P1</option><option>P2</option><option>P3</option></select>
        <button class="btn-primary" id="btn-add-task" onclick="addNewTask()">+ Ekle</button>
      </div>
      <div class="order-list" id="orders-container"></div>
    </div>
  </div>
</main>

<!-- TAB 2: BI-TEMPORAL DECISIONS & BINARY KNIFE -->
<main id="view-decisions" class="grid-main hidden">
  <div class="card">
    <div class="card-header">
      <span class="card-title">Binary Knife — Pareto Karar Kesici Simülatör</span>
      <button class="btn-primary" id="btn-lock-adr" onclick="lockKnifeWinner()">⚖ Kazananı ADR Olarak Kilitle</button>
    </div>
    <div style="display:flex;gap:8px;">
      <input type="text" id="knife-title" value="Architecture / Strategy Choice" style="flex:1;" placeholder="Karar Başlığı">
      <input type="text" id="knife-falsify" value="Revisit if target metric regresses within 14 days" style="flex:1.3;" placeholder="İptal / Çürütme Kriteri (Falsification)">
      <button onclick="addKnifeOption()">+ Seçenek</button>
    </div>
    <div id="knife-rows" style="display:flex;flex-direction:column;gap:6px;"></div>
    <div id="knife-chart-wrap"></div>
  </div>

  <div class="card">
    <div class="card-header">
      <span class="card-title">Bi-Temporal ADR Karar Kütüğü & Çelişki Radarı</span>
      <span class="badge" id="adr-alert-badge"></span>
    </div>
    <div class="order-list" id="adr-list-container" style="max-height:520px;"></div>
  </div>
</main>

<!-- TAB 3: TRIAGE, DISTILLATION & DOCTOR -->
<main id="view-hygiene" class="grid-main hidden">
  <div class="card">
    <div class="card-header">
      <span class="card-title">Inbox Triage Yönlendirici & Öğrenme Damıtım Karantinası</span>
    </div>
    <div id="triage-distill-container" class="order-list" style="max-height:520px;"></div>
  </div>

  <div class="card">
    <div class="card-header">
      <span class="card-title">12-Nokta Sistem Doktoru & Yapısal Kör Noktalar</span>
    </div>
    <div id="doctor-blind-container" class="order-list" style="max-height:520px;"></div>
  </div>
</main>

<div id="toast" class="toast hidden"></div>

<script>
const LIVE_MODE = __LIVE_MODE__;
const CSRF_TOKEN = __CSRF_TOKEN__;
let STATE = __INITIAL_SNAPSHOT__;
let LANG = "tr";

const I18N = {
  tr: {
    tab_cockpit: "1. Beyin Grafiği & Emir Komuta",
    tab_decisions: "2. Karar Kütüğü (ADR) & Binary Knife",
    tab_hygiene: "3. Triage, Damıtım & Sistem Doktoru",
    graph_title: "Canlı Etkileşimli Bilgi Grafiği (PageRank · HITS · Kör Noktalar)",
    quad_title: "Proje İvme (Momentum) vs. Bayatlama (Staleness) Matrisi",
    orders_title: "İcra Emirleri & DAG Kilit Kontrolü"
  },
  en: {
    tab_cockpit: "1. Brain Graph & Executive Orders",
    tab_decisions: "2. Decision Ledger (ADR) & Binary Knife",
    tab_hygiene: "3. Triage, Distillation & System Doctor",
    graph_title: "Interactive Force-Directed Knowledge Graph (PageRank · HITS · Blind Spots)",
    quad_title: "Project Momentum vs. Weibull Staleness Quadrant",
    orders_title: "Executive Orders & DAG Dependency Control"
  }
};

let knifeOptions = [
  { name: "Option A: Minimal Local Core", impact: 9, unblock: 8, speed: 8, rev: 9 },
  { name: "Option B: Hybrid Sync Layer", impact: 7, unblock: 7, speed: 6, rev: 7 },
  { name: "Option C: Heavy External Service", impact: 5, unblock: 4, speed: 3, rev: 2 }
];

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  setTimeout(() => el.classList.add("hidden"), 2600);
}

async function apiCall(action, payload = {}) {
  if (!LIVE_MODE) {
    showToast("Salt-okunur HTML anlık görüntüsü (Canlı kontrol için 'cockpit' sunucusunu başlatın).");
    return null;
  }
  const resp = await fetch("/api/action", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Companion-Token": CSRF_TOKEN },
    body: JSON.stringify({ action, ...payload })
  });
  const data = await resp.json();
  if (!resp.ok || !data.ok) {
    showToast("Hata: " + (data.error || resp.statusText));
    return null;
  }
  STATE = data.snapshot;
  renderAll();
  showToast(data.message || "Güncellendi");
  return data;
}

function toggleLang() {
  LANG = LANG === "tr" ? "en" : "tr";
  document.querySelectorAll("[data-i18n]").forEach(el => {
    const k = el.getAttribute("data-i18n");
    if (I18N[LANG][k]) el.textContent = I18N[LANG][k];
  });
  renderAll();
}

function switchTab(tab, btn) {
  ["cockpit", "decisions", "hygiene"].forEach(t => {
    document.getElementById("view-" + t).classList.toggle("hidden", t !== tab);
  });
  document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
}

function gaugeSvg(ratio, color) {
  const pct = Math.max(0, Math.min(1, ratio || 0));
  const dash = (pct * 100.5).toFixed(1);
  return `<svg width="44" height="44" viewBox="0 0 42 42">
    <circle cx="21" cy="21" r="16" fill="none" stroke="#1e293b" stroke-width="4.5"/>
    <circle cx="21" cy="21" r="16" fill="none" stroke="${color}" stroke-width="4.5"
      stroke-dasharray="${dash} 101" stroke-linecap="round" transform="rotate(-90 21 21)"/>
  </svg>`;
}

function renderKPIs() {
  const fh = STATE.brief.focus_health;
  const st = STATE.stats;
  const sayDo = st.sessions.say_do_ratio;
  const sayDoText = sayDo === null ? "N/A" : Math.round(sayDo * 100) + "%";
  const focusColor = fh.status === "FOCUSED" ? "#10b981" : "#f59e0b";

  document.getElementById("hdr-vault").textContent = "Vault: " + STATE.vault_name;
  document.getElementById("hdr-mode").textContent = (LIVE_MODE ? "LIVE · " : "SNAPSHOT · ") + STATE.backend_mode;
  if (!LIVE_MODE) {
    document.getElementById("btn-sync").disabled = true;
    document.getElementById("btn-add-task").disabled = true;
    document.getElementById("btn-lock-adr").disabled = true;
  }

  document.getElementById("kpi-strip").innerHTML = `
    <div class="kpi-card">
      <div>
        <div class="kpi-label">Focus & WIP</div>
        <div class="kpi-val" style="color:${focusColor}">${fh.active_projects_count}/${fh.wip_limit}</div>
        <div class="kpi-sub">${fh.status} (H=${fh.focus_entropy})</div>
      </div>
      ${gaugeSvg(1 - Math.min(1, fh.focus_entropy), focusColor)}
    </div>
    <div class="kpi-card">
      <div>
        <div class="kpi-label">Ready Orders</div>
        <div class="kpi-val" style="color:var(--teal)">${STATE.brief.total_ready_orders}</div>
        <div class="kpi-sub">P0:${st.tasks.open_by_priority.P0} · P1:${st.tasks.open_by_priority.P1}</div>
      </div>
      ${gaugeSvg(Math.min(1, STATE.brief.total_ready_orders / 10), "#2dd4bf")}
    </div>
    <div class="kpi-card">
      <div>
        <div class="kpi-label">Say-Do Integrity</div>
        <div class="kpi-val" style="color:var(--sky)">${sayDoText}</div>
        <div class="kpi-sub">14d Net Burn: ${st.tasks.net_burn >= 0 ? "+" : ""}${st.tasks.net_burn}</div>
      </div>
      ${gaugeSvg(sayDo === null ? 0.5 : sayDo, "#38bdf8")}
    </div>
    <div class="kpi-card">
      <div>
        <div class="kpi-label">ADR Alerts</div>
        <div class="kpi-val" style="color:${STATE.decision_alerts.length ? "var(--red)" : "var(--green)"}">${STATE.decision_alerts.length}</div>
        <div class="kpi-sub">Active ADRs: ${STATE.decisions.filter(d => d.status === "active").length}</div>
      </div>
      ${gaugeSvg(STATE.decision_alerts.length ? 1 : 0.15, STATE.decision_alerts.length ? "#ef4444" : "#10b981")}
    </div>
    <div class="kpi-card">
      <div>
        <div class="kpi-label">Brain Connectivity</div>
        <div class="kpi-val" style="color:var(--purple)">${Math.round(st.graph.connected_note_ratio * 100)}%</div>
        <div class="kpi-sub">${st.graph.public_notes} notes · ${st.graph.total_wikilinks} links</div>
      </div>
      ${gaugeSvg(st.graph.connected_note_ratio, "#a78bfa")}
    </div>
  `;
}

function renderQuadrant() {
  const projs = STATE.brief.project_states || [];
  document.getElementById("wip-badge").textContent = projs.length + " projects";
  const w = 460, h = 195, padL = 38, padR = 16, padT = 14, padB = 26;
  const pw = w - padL - padR, ph = h - padT - padB;
  const colors = { FLOWING: "#10b981", STEADY: "#38bdf8", BIKESHEDDING: "#ef4444", SCOPE_CREEP: "#f59e0b", NEGLECTED_COMMITMENT: "#ef4444", BLOCKED: "#94a3b8", IDLE: "#64748b" };

  let dots = "";
  projs.forEach(p => {
    const cx = padL + p.staleness * pw;
    const cy = padT + (1 - p.momentum) * ph;
    const c = colors[p.diagnosis] || "#94a3b8";
    dots += `<g><circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="6.5" fill="${c}" stroke="#090d16" stroke-width="1.5">
      <title>${p.project_key} [${p.diagnosis}] M=${p.momentum} Stale=${p.staleness}</title></circle>
      <text x="${(cx + 9).toFixed(1)}" y="${(cy + 4).toFixed(1)}" font-size="10.5" fill="#cbd5e1">${p.project_key}</text></g>`;
  });

  document.getElementById("quadrant-svg-wrap").innerHTML = `
    <svg width="100%" viewBox="0 0 ${w} ${h}" style="background:#070a12;border-radius:8px;border:1px solid #1e293b;">
      <rect x="${padL}" y="${padT}" width="${pw/2}" height="${ph/2}" fill="rgba(16,185,129,0.07)"/>
      <rect x="${padL + pw/2}" y="${padT + ph/2}" width="${pw/2}" height="${ph/2}" fill="rgba(239,68,68,0.08)"/>
      <line x1="${padL + pw/2}" y1="${padT}" x2="${padL + pw/2}" y2="${padT + ph}" stroke="#1e293b" stroke-dasharray="3,3"/>
      <line x1="${padL}" y1="${padT + ph/2}" x2="${padL + pw}" y2="${padT + ph/2}" stroke="#1e293b" stroke-dasharray="3,3"/>
      <text x="${padL + 6}" y="${padT + 14}" font-size="10" fill="#10b981" font-weight="700">FLOWING</text>
      <text x="${padL + pw - 92}" y="${padT + ph - 6}" font-size="10" fill="#f87171" font-weight="700">BIKESHED / STALE</text>
      <text x="${w/2}" y="${h - 6}" font-size="10.5" fill="#94a3b8" text-anchor="middle">Weibull Output Staleness (0 → 1)</text>
      <text x="12" y="${h/2}" font-size="10.5" fill="#94a3b8" text-anchor="middle" transform="rotate(-90 12 ${h/2})">Momentum</text>
      ${dots}
    </svg>`;
}

function renderOrders() {
  const q = (document.getElementById("global-filter").value || "").toLowerCase();
  const list = (STATE.all_orders || []).filter(o => !q || o.text.toLowerCase().includes(q) || (o.project_key || "").includes(q));
  document.getElementById("ready-count-badge").textContent = list.length + " shown";
  const dis = LIVE_MODE ? "" : "disabled";

  document.getElementById("orders-container").innerHTML = list.map(o => {
    const isBlocked = o.flags.includes("BLOCKED") || o.flags.includes("DAG_CYCLE_MEMBER");
    const cls = isBlocked ? "blocked" : (o.priority_raw === "P0" ? "p0" : "");
    const pills = o.flags.map(f => `<span class="pill ${f === 'PRIORITY_INHERITED' ? 'inh' : 'err'}">${f}</span>`).join(" ");
    return `<div class="order-item ${cls}">
      <div class="order-top">
        <div>
          <strong>[${o.priority_raw}${o.inherited_from_task_id ? '→eff:' + o.priority_effective_weight : ''}]</strong>
          ${escapeHtml(o.text)} ${pills}
        </div>
        <span class="badge">Score ${o.score}</span>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:11.5px;color:var(--muted);">
        <span>${escapeHtml(o.source.rel_path)}:L${o.source.line_no} · <code>${o.task_id}</code></span>
        <div style="display:flex;gap:4px;">
          <select ${dis} onchange="updateTask('${o.task_id}', null, this.value)" style="padding:2px 5px;font-size:11px;">
            ${["P0","P1","P2","P3"].map(p => `<option ${p===o.priority_raw?'selected':''}>${p}</option>`).join("")}
          </select>
          <button ${dis} onclick="updateTask('${o.task_id}', 'in_progress', null)" style="padding:2px 7px;font-size:11px;">▶</button>
          <button ${dis} class="btn-primary" onclick="updateTask('${o.task_id}', 'done', null)" style="padding:2px 8px;font-size:11px;">✓ Done</button>
        </div>
      </div>
    </div>`;
  }).join("") || `<div style="color:var(--muted);padding:12px;">No matching tasks.</div>`;
}

// Interactive Force-Directed Graph on HTML5 Canvas
let simNodes = [], simEdges = [], cam = { x: 0, y: 0, zoom: 1 }, selectedNode = null, dragNode = null, isPanning = false, lastMouse = { x: 0, y: 0 };
const CLUSTER_PALETTE = ["#2dd4bf", "#38bdf8", "#a78bfa", "#10b981", "#f472b6", "#60a5fa", "#34d399"];

function initGraphSimulation() {
  const mode = document.getElementById("graph-mode-select").value;
  const q = (document.getElementById("global-filter").value || "").toLowerCase();
  let rawNodes = STATE.graph.nodes || [];
  if (mode === "hubs") rawNodes = rawNodes.filter(n => n.graph_score >= 0.22 || n.in_degree >= 2);
  if (mode === "blindspots") rawNodes = rawNodes.filter(n => n.blind_spot_score > 0);
  if (q) rawNodes = rawNodes.filter(n => n.label.toLowerCase().includes(q) || (n.rel_path || "").toLowerCase().includes(q));

  const keep = new Set(rawNodes.map(n => n.id));
  simNodes = rawNodes.map((n, i) => {
    const angle = (i / Math.max(1, rawNodes.length)) * Math.PI * 2;
    const rad = 60 + (i % 7) * 24;
    return { ...n, x: 380 + Math.cos(angle) * rad, y: 215 + Math.sin(angle) * rad, vx: 0, vy: 0 };
  });
  const byId = Object.fromEntries(simNodes.map(n => [n.id, n]));
  simEdges = (STATE.graph.edges || []).filter(e => keep.has(e.source) && keep.has(e.target)).map(e => ({
    src: byId[e.source], dst: byId[e.target], weight: e.weight
  }));

  // Run 90 synchronous relaxation ticks for instant crisp layout
  for (let iter = 0; iter < 90; iter++) {
    for (let i = 0; i < simNodes.length; i++) {
      for (let j = i + 1; j < simNodes.length; j++) {
        const a = simNodes[i], b = simNodes[j];
        let dx = b.x - a.x, dy = b.y - a.y;
        let d2 = dx * dx + dy * dy + 0.1;
        let d = Math.sqrt(d2);
        let rep = 950 / d2;
        a.vx -= (dx / d) * rep; a.vy -= (dy / d) * rep;
        b.vx += (dx / d) * rep; b.vy += (dy / d) * rep;
      }
    }
    simEdges.forEach(e => {
      let dx = e.dst.x - e.src.x, dy = e.dst.y - e.src.y;
      let d = Math.sqrt(dx * dx + dy * dy) || 1;
      let force = (d - 78) * 0.045;
      e.src.vx += (dx / d) * force; e.src.vy += (dy / d) * force;
      e.dst.vx -= (dx / d) * force; e.dst.vy -= (dy / d) * force;
    });
    simNodes.forEach(n => {
      n.vx += (380 - n.x) * 0.012;
      n.vy += (215 - n.y) * 0.012;
      n.x += Math.max(-12, Math.min(12, n.vx));
      n.y += Math.max(-12, Math.min(12, n.vy));
      n.vx *= 0.65; n.vy *= 0.65;
    });
  }
  drawGraphCanvas();
}

function drawGraphCanvas() {
  const canvas = document.getElementById("graph-canvas");
  const ctx = canvas.getContext("2d");
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.save();
  ctx.translate(cam.x, cam.y);
  ctx.scale(cam.zoom, cam.zoom);

  simEdges.forEach(e => {
    const highlight = selectedNode && (e.src.id === selectedNode.id || e.dst.id === selectedNode.id);
    ctx.strokeStyle = highlight ? "#2dd4bf" : "rgba(71,85,105,0.45)";
    ctx.lineWidth = highlight ? 1.8 : 1.0;
    ctx.beginPath();
    ctx.moveTo(e.src.x, e.src.y);
    ctx.lineTo(e.dst.x, e.dst.y);
    ctx.stroke();
  });

  simNodes.forEach(n => {
    const r = 5 + n.graph_score * 11;
    ctx.beginPath();
    ctx.arc(n.x, n.y, r, 0, Math.PI * 2);
    if (n.is_phantom || n.blind_spot_score > 0.6) {
      ctx.fillStyle = "#2b2110";
      ctx.fill();
      ctx.strokeStyle = "#f59e0b";
      ctx.lineWidth = 2;
      ctx.setLineDash([3, 2]);
      ctx.stroke();
      ctx.setLineDash([]);
    } else {
      ctx.fillStyle = CLUSTER_PALETTE[n.cluster_id % CLUSTER_PALETTE.length];
      ctx.fill();
      ctx.strokeStyle = (selectedNode && selectedNode.id === n.id) ? "#ffffff" : "#090d16";
      ctx.lineWidth = (selectedNode && selectedNode.id === n.id) ? 2.5 : 1.3;
      ctx.stroke();
    }
    if (n.graph_score >= 0.25 || n.blind_spot_score > 0.5 || simNodes.length <= 35 || (selectedNode && selectedNode.id === n.id)) {
      ctx.fillStyle = "#e2e8f0";
      ctx.font = "11px -apple-system, Segoe UI, sans-serif";
      ctx.fillText(n.label.slice(0, 26), n.x + r + 4, n.y + 3.5);
    }
  });
  ctx.restore();
}

function resetGraphCamera() { cam = { x: 0, y: 0, zoom: 1 }; drawGraphCanvas(); }
function renderGraph() { initGraphSimulation(); }

function inspectNode(n) {
  selectedNode = n;
  drawGraphCanvas();
  if (!n) return;
  const bar = (lbl, val, col) => `
    <div class="metric-bar-row">
      <span style="width:78px;color:var(--muted);">${lbl}</span>
      <div class="metric-bar-bg"><div class="metric-bar-fill" style="width:${Math.min(100, Math.round(val*100))}%;background:${col};"></div></div>
      <span style="width:42px;text-align:right;font-family:monospace;">${val.toFixed(2)}</span>
    </div>`;
  document.getElementById("node-inspector").innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <strong>${escapeHtml(n.label)}</strong>
      <span class="badge">${n.is_phantom ? "PHANTOM BLIND SPOT" : escapeHtml(n.rel_path || n.note_type)}</span>
    </div>
    <div style="font-size:11.5px;color:var(--muted);margin-top:3px;">
      Cluster #${n.cluster_id} · Backlinks: ${n.in_degree} · Outbound: ${n.out_degree} · Words: ${n.word_count}
    </div>
    ${bar("Graph Score", n.graph_score, "#2dd4bf")}
    ${bar("Authority", n.authority, "#38bdf8")}
    ${bar("Bridge", n.bridge, "#a78bfa")}
    ${bar("Blind Spot", Math.min(1, n.blind_spot_score / 3), "#f59e0b")}
  `;
}

function setupCanvasEvents() {
  const canvas = document.getElementById("graph-canvas");
  const toWorld = ( e ) => {
    const rect = canvas.getBoundingClientRect();
    const sx = (e.clientX - rect.left) * (canvas.width / rect.width);
    const sy = (e.clientY - rect.top) * (canvas.height / rect.height);
    return { x: (sx - cam.x) / cam.zoom, y: (sy - cam.y) / cam.zoom, sx, sy };
  };
  canvas.addEventListener("mousedown", e => {
    const pt = toWorld(e);
    lastMouse = { x: pt.sx, y: pt.sy };
    const hit = simNodes.find(n => Math.hypot(n.x - pt.x, n.y - pt.y) <= 9 + n.graph_score * 11);
    if (hit) { dragNode = hit; inspectNode(hit); } else { isPanning = true; }
  });
  window.addEventListener("mousemove", e => {
    if (!dragNode && !isPanning) return;
    const pt = toWorld(e);
    if (dragNode) { dragNode.x = pt.x; dragNode.y = pt.y; drawGraphCanvas(); }
    else if (isPanning) { cam.x += pt.sx - lastMouse.x; cam.y += pt.sy - lastMouse.y; lastMouse = { x: pt.sx, y: pt.sy }; drawGraphCanvas(); }
  });
  window.addEventListener("mouseup", () => { dragNode = null; isPanning = false; });
  canvas.addEventListener("wheel", e => {
    e.preventDefault();
    cam.zoom = Math.max(0.4, Math.min(3.0, cam.zoom * (e.deltaY < 0 ? 1.12 : 0.89)));
    drawGraphCanvas();
  }, { passive: false });
}

// Binary Knife & ADR Rendering
function renderDecisionsAndKnife() {
  document.getElementById("knife-rows").innerHTML = knifeOptions.map((o, idx) => `
    <div class="knife-row">
      <input type="text" value="${escapeHtml(o.name)}" onchange="knifeOptions[${idx}].name=this.value;renderKnifeChart()">
      <label style="font-size:11px;color:var(--muted);">Impact <input type="range" min="1" max="10" value="${o.impact}" oninput="knifeOptions[${idx}].impact=+this.value;renderKnifeChart()"></label>
      <label style="font-size:11px;color:var(--muted);">Unblock <input type="range" min="1" max="10" value="${o.unblock}" oninput="knifeOptions[${idx}].unblock=+this.value;renderKnifeChart()"></label>
      <label style="font-size:11px;color:var(--muted);">Speed <input type="range" min="1" max="10" value="${o.speed}" oninput="knifeOptions[${idx}].speed=+this.value;renderKnifeChart()"></label>
      <label style="font-size:11px;color:var(--muted);">Revers. <input type="range" min="1" max="10" value="${o.rev}" oninput="knifeOptions[${idx}].rev=+this.value;renderKnifeChart()"></label>
      <button onclick="if(knifeOptions.length>2){knifeOptions.splice(${idx},1);renderDecisionsAndKnife();}">✕</button>
    </div>
  `).join("");
  renderKnifeChart();

  const alertsByDec = {};
  (STATE.decision_alerts || []).forEach(a => { alertsByDec[a.decision_id] = a; });
  document.getElementById("adr-alert-badge").textContent = (STATE.decision_alerts || []).length + " open alerts";
  const dis = LIVE_MODE ? "" : "disabled";

  document.getElementById("adr-list-container").innerHTML = (STATE.decisions || []).map(d => {
    const al = alertsByDec[d.decision_id];
    return `<div class="order-item ${al ? 'p0' : ''}">
      <div class="order-top">
        <div><strong>${d.decision_id} (v${d.version_no})</strong> — ${escapeHtml(d.title)}</div>
        <span class="badge">${d.status.toUpperCase()}</span>
      </div>
      <div style="font-size:12px;"><strong>Chosen:</strong> ${escapeHtml(d.chosen_option)}</div>
      <div style="font-size:11.5px;color:var(--muted);"><strong>Falsify if:</strong> ${escapeHtml(d.falsification_criteria)}</div>
      ${al ? `<div class="pill err">! ${al.alert_type}: ${escapeHtml(al.evidence_snippet || ('overdue ' + al.days_overdue + 'd'))}</div>` : ""}
      ${d.status === "active" ? `<div style="display:flex;gap:6px;margin-top:4px;">
        <button ${dis} class="btn-primary" onclick="reviewAdr('${d.decision_id}','validate')" style="padding:3px 8px;font-size:11px;">✓ Validate (+30d)</button>
        <button ${dis} class="btn-danger" onclick="reviewAdr('${d.decision_id}','falsify')" style="padding:3px 8px;font-size:11px;">✗ Falsify</button>
      </div>` : ""}
    </div>`;
  }).join("") || `<div style="color:var(--muted);">No decisions recorded yet.</div>`;
}

function computeKnifeClient() {
  const scored = knifeOptions.map(o => ({
    ...o,
    comp: +(o.impact * 3.5 + o.unblock * 2.5 + o.speed * 2.0 + o.rev * 2.0).toFixed(1),
    dominated: false
  }));
  scored.forEach(a => {
    scored.forEach(b => {
      if (a === b) return;
      if (b.impact >= a.impact && b.unblock >= a.unblock && b.speed >= a.speed && b.rev >= a.rev &&
          (b.impact > a.impact || b.unblock > a.unblock || b.speed > a.speed || b.rev > a.rev)) {
        a.dominated = true;
      }
    });
  });
  scored.sort((a, b) => (a.dominated === b.dominated ? b.comp - a.comp : (a.dominated ? 1 : -1)));
  return scored;
}

function renderKnifeChart() {
  const ranked = computeKnifeClient();
  document.getElementById("knife-chart-wrap").innerHTML = ranked.map((r, i) => {
    const role = r.dominated ? "ICEBOX_P3 (Pareto Eliminated)" : (i === 0 ? "WINNER (#1)" : (i === 1 ? "RUNNER-UP (#2)" : "OUTSCORED"));
    const col = (!r.dominated && i === 0) ? "#2dd4bf" : ((!r.dominated && i === 1) ? "#38bdf8" : "#475569");
    return `<div style="margin-top:8px;">
      <div style="display:flex;justify-content:space-between;font-size:12px;">
        <span><strong>${escapeHtml(r.name)}</strong> <span class="pill">${role}</span></span>
        <span style="font-family:monospace;">${r.comp} / 100</span>
      </div>
      <div class="metric-bar-bg" style="height:10px;margin-top:4px;">
        <div class="metric-bar-fill" style="width:${r.comp}%;background:${col};"></div>
      </div>
    </div>`;
  }).join("");
}

function addKnifeOption() {
  knifeOptions.push({ name: "Option " + (knifeOptions.length + 1), impact: 5, unblock: 5, speed: 5, rev: 5 });
  renderDecisionsAndKnife();
}

function renderHygiene() {
  const dis = LIVE_MODE ? "" : "disabled";
  const inb = (STATE.triage.inbox_routing || []).map(item => `
    <div class="order-item">
      <div><strong>Inbox:</strong> ${escapeHtml(item.rel_path)}</div>
      <div style="font-size:11.5px;color:var(--teal);">→ Suggested Project: <strong>${escapeHtml(item.suggested_project || 'unmatched')}</strong> (conf=${item.routing_confidence})</div>
    </div>`).join("");

  const dst = (STATE.distill_staged || []).map(c => `
    <div class="order-item">
      <div class="order-top">
        <strong>[STAGED ${c.kind.toUpperCase()}] ${escapeHtml(c.title)}</strong>
        <span class="pill">${c.recommendation}</span>
      </div>
      <div style="font-size:12px;color:var(--muted);">${escapeHtml(c.body)}</div>
      <div style="display:flex;gap:6px;">
        <button ${dis} class="btn-primary" onclick="resolveDistill('${c.candidate_id}','approve')" style="padding:2px 8px;font-size:11px;">Approve</button>
        <button ${dis} class="btn-danger" onclick="resolveDistill('${c.candidate_id}','reject')" style="padding:2px 8px;font-size:11px;">Reject</button>
      </div>
    </div>`).join("");

  document.getElementById("triage-distill-container").innerHTML = (inb + dst) || `<div style="color:var(--muted);">Inbox and Distillation queue are clean.</div>`;

  const chks = (STATE.doctor.checks || []).map(c => `
    <div class="order-item" style="border-left-color:${c.status==='PASS'?'#10b981':(c.status==='WARN'?'#f59e0b':'#ef4444')}">
      <div class="order-top"><strong>${c.name}</strong><span class="badge">${c.status}</span></div>
      <div style="font-size:11.5px;color:var(--muted);">${escapeHtml(c.detail)}</div>
    </div>`).join("");
  document.getElementById("doctor-blind-container").innerHTML = chks;
}

function escapeHtml(s) {
  return String(s || "").replace(/[&<>"']/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
}

async function triggerSync(full) { await apiCall("sync", { full }); }
async function updateTask(taskId, state, prio) { await apiCall("task_update", { task_id: taskId, state, priority: prio }); }
async function addNewTask() {
  const el = document.getElementById("new-task-text");
  if (!el.value.trim()) return;
  const prio = document.getElementById("new-task-prio").value;
  const res = await apiCall("task_add", { text: el.value.trim(), priority: prio });
  if (res) el.value = "";
}
async function lockKnifeWinner() {
  const ranked = computeKnifeClient();
  const winner = ranked[0];
  await apiCall("decision_new", {
    title: document.getElementById("knife-title").value,
    options: knifeOptions.map(o => o.name),
    chosen: winner.name,
    falsify: document.getElementById("knife-falsify").value,
    rationale: "Locked via Cockpit Binary Knife (score=" + winner.comp + ")"
  });
}
async function reviewAdr(id, outcome) { await apiCall("decision_review", { decision_id: id, outcome, reason: "Reviewed in Brain Control Cockpit" }); }
async function resolveDistill(id, act) { await apiCall("distill_resolve", { candidate_id: id, resolution: act }); }

function renderAll() {
  renderKPIs();
  renderQuadrant();
  renderOrders();
  renderGraph();
  renderDecisionsAndKnife();
  renderHygiene();
}

document.getElementById("global-filter").addEventListener("input", () => { renderOrders(); renderGraph(); });
setupCanvasEvents();
renderAll();
</script>
</body>
</html>
"""


def render_cockpit_html(snapshot: dict[str, Any], *, live_mode: bool = False, csrf_token: str = "") -> str:
    snap_json = json.dumps(snapshot, ensure_ascii=False).replace("</", "<\\/")
    return (
        COCKPIT_HTML_TEMPLATE.replace("__LIVE_MODE__", "true" if live_mode else "false")
        .replace("__CSRF_TOKEN__", json.dumps(csrf_token))
        .replace("__INITIAL_SNAPSHOT__", snap_json)
    )


def export_cockpit_snapshot_html(
    store: co_store.CompanionStore,
    adapter: co_store.VaultAdapter,
    export_path: Path,
    *,
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    resolved = export_path.expanduser().resolve()
    if co_store.is_within(resolved, store.vault_root):
        raise co_store.BoundaryError(
            f"Export HTML path ({resolved}) must reside outside vault_root ({store.vault_root})."
        )
    snap = build_cockpit_snapshot(store, adapter, now=now)
    html = render_cockpit_html(snap, live_mode=False, csrf_token="")
    resolved.parent.mkdir(parents=True, exist_ok=True)
    resolved.write_text(html, encoding="utf-8")
    return {
        "export_html_path": str(resolved),
        "bytes_written": len(html.encode("utf-8")),
        "graph_nodes": len(snap["graph"]["nodes"]),
        "orders_count": len(snap["all_orders"]),
    }


def serve_cockpit_http(
    vault_root: Path,
    state_dir: Path,
    *,
    backend: str = "auto",
    port: int = 8765,
    open_browser: bool = False,
) -> int:
    csrf_token = secrets.token_urlsafe(24)
    lock = threading.Lock()
    allowed_origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    class CockpitHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            if self.path not in {"/", "/index.html"}:
                self._send_json(404, {"ok": False, "error": "Not found"})
                return
            with lock:
                st = co_store.CompanionStore(vault_root, state_dir)
                ad = co_store.VaultAdapter(vault_root, state_dir, backend=backend)
                try:
                    st.sync_vault(full=False)
                    snap = build_cockpit_snapshot(st, ad)
                finally:
                    st.close()
            raw_html = render_cockpit_html(snap, live_mode=True, csrf_token=csrf_token).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw_html)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw_html)

        def do_POST(self) -> None:
            if self.path != "/api/action":
                self._send_json(404, {"ok": False, "error": "Not found"})
                return
            origin = self.headers.get("Origin", "")
            req_token = self.headers.get("X-Companion-Token", "")
            if origin not in allowed_origins or not secrets.compare_digest(req_token, csrf_token):
                self._send_json(403, {"ok": False, "error": "Origin or CSRF token rejected."})
                return

            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0 or length > 262_144:
                self._send_json(400, {"ok": False, "error": "Invalid payload size."})
                return
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            act = str(body.get("action") or "")

            with lock:
                st = co_store.CompanionStore(vault_root, state_dir)
                ad = co_store.VaultAdapter(vault_root, state_dir, backend=backend)
                try:
                    st.sync_vault(full=False)
                    msg = "Completed"
                    if act == "sync":
                        st.sync_vault(full=bool(body.get("full")))
                        msg = "Vault synchronized"
                    elif act == "task_update":
                        co_orders.update_task_mutation(
                            st,
                            ad,
                            str(body["task_id"]),
                            new_state=body.get("state"),
                            new_prio=body.get("priority"),
                        )
                        msg = f"Updated {body['task_id']}"
                    elif act == "task_add":
                        res = co_orders.add_task_mutation(
                            st,
                            ad,
                            text=str(body["text"]),
                            priority=str(body.get("priority") or "P1"),
                        )
                        msg = f"Created {res['task_id']}"
                    elif act == "decision_new":
                        res = co_knowledge.create_decision(
                            st,
                            ad,
                            title=str(body["title"]),
                            context_summary="Cockpit Binary Knife Lock",
                            options=[str(x) for x in body.get("options", [])],
                            chosen_option=str(body["chosen"]),
                            rationale=str(body.get("rationale") or "Cockpit selection"),
                            falsification_criteria=str(body["falsify"]),
                        )
                        msg = f"Locked {res['decision_id']}"
                    elif act == "decision_review":
                        co_knowledge.review_decision(
                            st,
                            ad,
                            str(body["decision_id"]),
                            outcome=str(body["outcome"]),
                            reason=str(body.get("reason") or "Cockpit review"),
                        )
                        msg = f"Reviewed {body['decision_id']}"
                    elif act == "distill_resolve":
                        co_lifecycle.resolve_distill_candidate(
                            st,
                            ad,
                            str(body["candidate_id"]),
                            action=str(body["resolution"]),
                        )
                        msg = f"Resolved {body['candidate_id']}"
                    else:
                        self._send_json(400, {"ok": False, "error": f"Unknown action: {act}"})
                        return

                    snap = build_cockpit_snapshot(st, ad)
                    self._send_json(200, {"ok": True, "message": msg, "snapshot": snap})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                finally:
                    st.close()

    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), CockpitHandler)
    url = f"http://127.0.0.1:{port}"
    print(f"Brain Control Cockpit listening strictly on {url} (Ctrl+C to stop)")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
