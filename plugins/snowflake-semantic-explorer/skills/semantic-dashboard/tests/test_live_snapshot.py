"""Tests for --live snapshot builds, chunked MCP replay, fallback banner, and tile-specific Ask Snowflake defaults.
Run:
  NODE_PATH=/Users/jklahr/Downloads/analytics-canvas-prototype/node_modules python3 skills/semantic-dashboard/tests/test_live_snapshot.py
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
BUILD = HERE.parent / "scripts" / "build_snapshot.py"
FIXTURE = HERE / "fixture" / "spec.json"


def run_build(spec, out, extra_args=()):
    return subprocess.run(
        [sys.executable, str(BUILD), "--spec", str(spec), "--out", str(out), *extra_args],
        capture_output=True,
        text=True,
    )


def make_pnl_fixture(tmpdir: pathlib.Path) -> pathlib.Path:
    rows = [
        {"FISCAL_PERIOD": "FY2025-P01", "CHANNEL": "Retail", "BRAND": "Peak", "ACTUAL_NET_REVENUE": 100.126, "BUDGET_NET_REVENUE": 110.0, "PNL_TRADE_SPEND": 12.345},
        {"FISCAL_PERIOD": "FY2025-P01", "CHANNEL": "Online", "BRAND": "Peak", "ACTUAL_NET_REVENUE": 50.0, "BUDGET_NET_REVENUE": 45.0, "PNL_TRADE_SPEND": 5.0},
        {"FISCAL_PERIOD": "FY2026-P01", "CHANNEL": "Retail", "BRAND": "Peak", "ACTUAL_NET_REVENUE": 120.5, "BUDGET_NET_REVENUE": 115.0, "PNL_TRADE_SPEND": 14.0},
        {"FISCAL_PERIOD": "FY2026-P01", "CHANNEL": "Online", "BRAND": "Peak", "ACTUAL_NET_REVENUE": 60.0, "BUDGET_NET_REVENUE": 65.0, "PNL_TRADE_SPEND": 6.0},
        # Future plan-only period that must be trimmed by trim_after_last_actual
        {"FISCAL_PERIOD": "FY2026-P02", "CHANNEL": "Retail", "BRAND": "Peak", "ACTUAL_NET_REVENUE": 0.0, "BUDGET_NET_REVENUE": 130.0, "PNL_TRADE_SPEND": 0.0},
    ]
    (tmpdir / "pnl_data.json").write_text(json.dumps({"rows": rows}), encoding="utf-8")
    spec = {
        "title": "Expedition P&L",
        "view": "SEMANTIC_SKILLS.EXPEDITION_DEMO.EXPEDITION_PROFIT_AND_LOSS",
        "ask": {"connector": "test_pm_snowflake", "tool": "ask_semantic_view", "view": "SEMANTIC_SKILLS.EXPEDITION_DEMO.EXPEDITION_PROFIT_AND_LOSS"},
        "trim_after_last_actual": "ACTUAL_NET_REVENUE",
        "catalog": {
            "metrics": [
                {"name": "ACTUAL_NET_REVENUE", "label": "Net revenue", "format": "currency", "view": "SEMANTIC_SKILLS.EXPEDITION_DEMO.EXPEDITION_PROFIT_AND_LOSS"},
                {"name": "BUDGET_NET_REVENUE", "label": "Budget net revenue", "format": "currency", "view": "SEMANTIC_SKILLS.EXPEDITION_DEMO.EXPEDITION_PROFIT_AND_LOSS"},
                {"name": "PNL_TRADE_SPEND", "label": "Trade spend", "format": "currency", "view": "SEMANTIC_SKILLS.EXPEDITION_DEMO.EXPEDITION_PROFIT_AND_LOSS", "ask_hint": "Custom trade spend driver hint."},
            ],
            "dimensions": [
                {"name": "FISCAL_PERIOD", "label": "Fiscal period", "type": "time"},
                {"name": "CHANNEL", "label": "Channel"},
                {"name": "BRAND", "label": "Brand"},
            ],
        },
        "datasets": [
            {
                "id": "cube",
                "dimensions": ["FISCAL_PERIOD", "CHANNEL", "BRAND"],
                "metrics": ["ACTUAL_NET_REVENUE", "BUDGET_NET_REVENUE", "PNL_TRADE_SPEND"],
                "files": ["pnl_data.json"],
            }
        ],
        "reconcile": [{"dataset": "cube", "metric": "ACTUAL_NET_REVENUE", "total": 330.626}],
        "tiles": [
            {"type": "kpi", "title": "Net revenue", "metric": "ACTUAL_NET_REVENUE", "compare": {"metric": "BUDGET_NET_REVENUE", "label": "vs budget"}, "pop": "MoM", "sparkline": True, "span": 4},
            {"type": "kpi", "title": "Trade spend", "metric": "PNL_TRADE_SPEND", "pop": "MoM", "sparkline": True, "span": 4},
            {"type": "line", "title": "Revenue trend", "metrics": ["ACTUAL_NET_REVENUE"], "x": "FISCAL_PERIOD", "span": 8},
            {"type": "hbar", "title": "By brand", "metrics": ["ACTUAL_NET_REVENUE"], "x": "BRAND", "span": 4},
        ],
    }
    spec_path = tmpdir / "spec.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    return spec_path


def main():
    tmp = pathlib.Path(tempfile.mkdtemp())

    # 1. Non-live build: no px-main, no live loader, capabilities has only ask_semantic_view
    std_out = tmp / "std.html"
    r_std = run_build(FIXTURE, std_out)
    assert r_std.returncode == 0, r_std.stderr
    std_html = std_out.read_text(encoding="utf-8")
    assert 'id="px-main"' not in std_html
    assert "Loading live data from Snowflake" not in std_html
    std_caps = json.loads((tmp / "capabilities.json").read_text(encoding="utf-8"))
    assert std_caps["mcp"]["servers"][0]["tools"] == ["ask_semantic_view"], std_caps

    # Deterministic check: building non-live twice with fixed built_at is byte-for-byte identical
    std_spec_fixed = tmp / "std_fixed.json"
    sdata = json.loads(FIXTURE.read_text(encoding="utf-8"))
    sdata["built_at"] = "2026-03-01T00:00:00Z"
    (tmp / "data.json").write_text((HERE / "fixture" / "data.json").read_text(encoding="utf-8"), encoding="utf-8")
    std_spec_fixed.write_text(json.dumps(sdata), encoding="utf-8")
    out_a = tmp / "a.html"
    out_b = tmp / "b.html"
    assert run_build(std_spec_fixed, out_a).returncode == 0
    assert run_build(std_spec_fixed, out_b).returncode == 0
    assert out_a.read_bytes() == out_b.read_bytes(), "non-live build should be byte-for-byte deterministic"

    # 2. --live build structure check
    pnl_dir = tmp / "pnl"
    pnl_dir.mkdir()
    pnl_spec = make_pnl_fixture(pnl_dir)
    live_out = pnl_dir / "live.html"
    r_live = run_build(pnl_spec, live_out, ("--live",))
    assert r_live.returncode == 0, r_live.stderr
    live_html = live_out.read_text(encoding="utf-8")

    px_idx = live_html.find('<script type="text/plain" id="px-main">')
    loader_idx = live_html.find("Loading live data from Snowflake")
    assert px_idx != -1, "missing px-main script"
    assert loader_idx != -1, "missing live loader"
    assert px_idx < loader_idx, "px-main must come BEFORE the loader script"
    assert '"FY2025-P01"' in live_html and "100.13" in live_html, "embedded fallback rows must remain present"

    live_caps = json.loads((pnl_dir / "capabilities.json").read_text(encoding="utf-8"))
    assert live_caps["mcp"]["servers"][0]["tools"] == ["query_semantic_view", "ask_semantic_view"], live_caps
    assert "query_semantic_view" in r_live.stdout and "ask_semantic_view" in r_live.stdout

    # 3. Node jsdom replay & fallback tests
    node_check = subprocess.run(["node", "-e", "require('jsdom')"], capture_output=True, text=True)
    if node_check.returncode != 0:
        print("jsdom not available in NODE_PATH; skipped Node DOM replay checks")
        return

    js_test = r"""
const fs = require('fs');
const { JSDOM } = require('jsdom');

const html = fs.readFileSync(process.argv[1], 'utf8');
const allRows = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')).rows;

function runPage(mode) {
  return new Promise((resolve, reject) => {
    const dom = new JSDOM(html, {
      runScripts: 'dangerously',
      url: 'https://claude.ai/artifacts/test',
      beforeParse(win) {
        win.ResizeObserver = class { observe(){} disconnect(){} };
        win.Element.prototype.scrollIntoView = function(){};
        win.claude = {
          use: async (kind) => {
            if (kind !== 'mcp') return null;
            return {
              callTool: async (server, tool, args) => {
                if (mode === 'error') throw new Error('connector down');
                const metrics = JSON.parse(args.METRICS);
                const dims = JSON.parse(args.DIMENSIONS);
                const filters = JSON.parse(args.FILTERS || '[]');
                if (dims.length === 1 && dims[0] === 'CHANNEL') {
                  return { payload: { rows: [{ CHANNEL: 'Retail' }, { CHANNEL: 'Online' }] } };
                }
                let filtered = allRows.slice();
                for (const f of filters) {
                  if (f.dimension === 'FISCAL_YEAR') {
                    filtered = filtered.filter(r => r.FISCAL_PERIOD.startsWith('FY' + f.values[0]));
                  } else if (f.dimension === 'CHANNEL') {
                    filtered = filtered.filter(r => r.CHANNEL === f.values[0]);
                  }
                }
                const out = filtered.map(r => {
                  const obj = {};
                  dims.forEach(d => { obj[d] = r[d]; });
                  metrics.forEach(m => { obj[m] = r[m]; });
                  return obj;
                });
                return { payload: { rows: out } };
              }
            };
          }
        };
      }
    });
    setTimeout(() => {
      try {
        const doc = dom.window.document;
        const snap = dom.window.__EXPLORER_SNAPSHOT__;
        const foot = doc.querySelector('.foot') ? doc.querySelector('.foot').textContent : '';
        const banner = doc.body.firstElementChild ? doc.body.firstElementChild.textContent : '';
        resolve({ snap, foot, banner, doc });
      } catch (e) { reject(e); }
    }, 350);
  });
}

(async () => {
  // Capture embedded rows from original JSON in HTML before mutation
  const m = html.match(/window\.__EXPLORER_SNAPSHOT__ = (\{.*?\});<\/script>/);
  const embedded = JSON.parse(m[1]).datasets[0].rows;

  const ok = await runPage('ok');
  const sortRows = rs => rs.slice().sort((a, b) => JSON.stringify(a).localeCompare(JSON.stringify(b)));
  const rebuilt = ok.snap.datasets[0].rows;
  if (JSON.stringify(sortRows(rebuilt)) !== JSON.stringify(sortRows(embedded))) {
    throw new Error('Rebuilt rows mismatch:\n' + JSON.stringify(rebuilt) + '\nvs\n' + JSON.stringify(embedded));
  }
  if (!ok.foot.includes('Live data from Snowflake, queried when this page opened')) {
    throw new Error('Expected live footer text, got: ' + ok.foot);
  }

  // Test Ask Snowflake tile-specific defaults
  const askBtns = ok.doc.querySelectorAll('[aria-label="Ask Snowflake"]');
  if (askBtns.length < 2) throw new Error('Expected ask buttons');
  askBtns[0].click();
  let ta = ok.doc.querySelector('.modal textarea').value;
  if (!ta.includes('gap to budget') || !ta.includes('trade spend')) {
    throw new Error('Expected P&L net revenue driver prompt, got: ' + ta);
  }
  const closeBtn = ok.doc.querySelector('.modal [aria-label="Close"]') || ok.doc.querySelector('.modal button');
  if (closeBtn) closeBtn.click();
  askBtns[1].click();
  ta = ok.doc.querySelector('.modal textarea').value;
  if (!ta.includes('Custom trade spend driver hint.')) {
    throw new Error('Expected ask_hint in prompt, got: ' + ta);
  }

  const err = await runPage('error');
  if (!err.banner.includes('Live data was not available (connector down). Showing the saved snapshot.')) {
    throw new Error('Expected fallback banner, got: ' + err.banner);
  }
  console.log('node live replay & fallback checks passed');
})().catch(e => { console.error(e); process.exit(1); });
"""
    r_node = subprocess.run(["node", "-e", js_test, str(live_out), str(pnl_dir / "pnl_data.json")], capture_output=True, text=True)
    assert r_node.returncode == 0, f"node failed:\n{r_node.stdout}\n{r_node.stderr}"
    print(r_node.stdout.strip())
    print("all live snapshot tests passed")


if __name__ == "__main__":
    main()
