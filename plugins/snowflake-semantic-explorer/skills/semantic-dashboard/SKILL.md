---
name: semantic-dashboard
description: Build an interactive dashboard from a Snowflake semantic view and give the user a file or link to open. The page has KPI tiles with sparklines and period-over-period change, charts, a table, page filters the user can add and remove (checklists for short lists, formulas for long ones), info popovers with definitions, "Explain this data" buttons, and tiles the user can edit. Use whenever the user asks for a dashboard, scorecard, KPI page, report they can explore or share, "visualize this view", or wants filters and drill-downs on Snowflake data, even if they only say "show me this as a dashboard". Also use to change or extend a dashboard built earlier.
---

# Semantic dashboard

snowflake-semantic-explorer v0.6.2

> Tool names are the common ones; if your server differs, see `../explore-data-estate/references/snowflake-tools.md`.

There are three ways to deliver this. **Check your tool list first and never ask the user which tier they have.**

| Path | When | What the user gets |
|---|---|---|
| **A. Live** | a `render_dashboard` tool exists | a live dashboard inside the chat |
| **B. Snapshot** (the normal case) | no `render_dashboard`, and you can run Python and write files | one HTML file, fully interactive, data embedded |
| **C. Quick look** | the user only wants one or two numbers or one chart, or you cannot write files | an inline chart and a sentence |

## Path A: live (`render_dashboard` is available)

1. Call `describe_semantic_view` so you know exact names, then `render_dashboard(view=...)`. Omit `tiles` to accept defaults; pass `metrics`, `dimensions`, `time_dimension`, `pop` (`MoM`, `WoW`, `QoQ`, `YoY`, `DoD`, `none`), `filters` or `tiles` when the user told you what they want.
2. Say in one or two sentences what is on it and how to use it (filters on top, ✦ to ask you about a tile, ⓘ for definitions, pencil to edit). Remember `dashboard_id` and the tile ids.
3. For changes call `update_dashboard` with operations (`set_title`, `add_tile`, `update_tile`, `remove_tile`, `move_tile`, `set_filter`, `remove_filter`); call `get_dashboard` first if unsure of the state.
4. If an error names an unknown metric, dimension or operator, fix the call and retry once.

## Path B: snapshot

A snapshot is one self-contained `.html` file. It works offline, needs no hosting and loads nothing from the internet. Everything on the page (filters, period-over-period change, sparklines, popovers, tile editing) runs on the data inside the file. It does not refresh, and anyone who has the file can read that data.

### Steps

1. **Choose the view** (use `explore-data-estate` if the user has not; with an ontology that means choosing the domain, finding the concept and taking its bound semantic view). Call `describe_semantic_view` (retry once, then the SQL fallback). Keep the exact metric and dimension names, their descriptions, and the view's comment. **For each metric you will use, look up its concept** in the chosen ontology domain and keep the governed meaning for the info popover: `concept` = the concept name, `definition` = its `description`, `formula` = its `formula`, `source` = the domain name, `bound_to` = the view metric its asset names (`subObjectName`). If you use the Actual-scoped twin of the bound metric (for example `ACTUAL_NET_REVENUE` for a concept bound to `PNL_NET_REVENUE`), still attach the concept to the metric you use and keep `bound_to` as the metric the ontology names, so the popover is honest about the mapping. These go in `definitions.metrics.<NAME>.ontology` (see `references/snapshot-format.md`). If there is no ontology or no match, leave `ontology` out; the view's own description is shown instead. Do not invent definitions.
2. **Decide what the dashboard covers.** Pick up to 4 headline metrics plus the plan or budget counterpart of each (`ACTUAL_X` with `BUDGET_X`), one time dimension, and at most two category dimensions the user would filter by. Prefer metrics that are sums. Read each metric's `EXPRESSION` in the describe output: `SUM(x)` is additive; `SUM(a) / NULLIF(SUM(b), 0)` is a ratio of two additive metrics, so declare it in the catalog with `num` and `den` set to the metrics whose expressions are `SUM(a)` and `SUM(b)` and fetch those two, never the ratio itself. A distinct count or other non-additive metric cannot be re-aggregated under filters: leave it out and tell the user.
3. **Plan the datasets.** A dataset is one query result.
   - *Cube dataset (default):* Build one cube dataset with the time dimension and all filterable category dimensions (for example `FISCAL_PERIOD × CHANNEL × CUSTOMER_NAME × BRAND`), carrying all headline metrics. Keep it under 50,000 rows and fetch it in chunks (per fiscal year, or per year × channel). Join metrics with a different scope (for example Actual-only cost metrics) in at the same grain. Fall back to smaller datasets only if the cube is too big.
   - *Fallback / detail dataset:* If the cube is too big, use a main dataset (time dimension by the main category dimensions) plus an optional detail dataset for a high-cardinality dimension (customers, products) as a **top-N** table with `"partial": true` and a `note` such as `"Top 25 customers by net revenue."` A partial dataset only answers at its own grain, and the page tells the user which filters do not apply to it.
   - *Tile design:* List the KPI metrics first, in KPI order, in the `metrics` of every trend, bar, and table tile. Give KPI tiles a `compare` budget metric and `sparkline: true`.
   - Drop future periods that have a plan but no actuals; the builder does this if you set `trim_after_last_actual` to the actual metric.
4. **Query.** Use `query_semantic_view` (list arguments are JSON strings: see `../explore-data-estate/references/snowflake-tools.md`) with scoped metrics (explicitly "actual" or "budget", never an unscoped one that mixes scenarios). One query per dataset. Each result includes the `sql` it ran: copy it into that dataset's `sql` field so the info popover can show how the data was fetched. If a result is long, split it by period range into several queries and keep each result as its own file.
5. **Reconcile query.** Run one more query with **no dimensions** for each headline metric, with the same filters. Its totals go into `reconcile`. This is what proves you copied every row correctly.
6. **Write the files** into a working folder (`./semantic-explorer/<short-name>/`, or `/home/claude/` in a chat environment). For each result write `{"rows": [...]}` copying the tool's `rows` exactly, or the more compact `{"columns": [...], "data": [[...], ...]}`. Values may be rounded to whole numbers. Do not edit, sort or "tidy" values. Then write `spec.json` (format and a worked example in `references/snapshot-format.md`).
   - **Always enable "Ask Snowflake" on every tile (never "Ask Claude").** Call `ListConnectors`, choose the **connected** Snowflake connector, and never guess its display name (there can be near-identical entries where one is not connected). Set top-level `"ask": {"connector": "<exact connected Snowflake connector display name>", "tool": "ask_semantic_view", "view": "<default qualified view>"}` in `spec.json`, and set `"view": "<DATABASE.SCHEMA.VIEW>"` on every non-ratio metric in `catalog.metrics`. This wires the ✦ button on every tile directly to the governed Snowflake agent (`ask_semantic_view`).
7. **Build:**
   ```
   python3 <this skill's folder>/scripts/build_snapshot.py --spec spec.json --out dashboard.html
   ```
   Read the output. It lists the datasets, what reconciled, **what the dashboard opens with** (each KPI's latest value and change), and writes `capabilities.json` next to `dashboard.html` when `ask` is set (and injects `<meta name="claude:search" content="...">` right after `<title>`). Compare the preview numbers with numbers you already got from queries. If it prints `ERROR:` the message says what to fix; fix that and rebuild. Never edit the HTML by hand and never skip a reconcile failure: it means rows were dropped, duplicated or mistyped.
8. **Deliver.**
   - **When `spec.ask` is set, the ONLY delivery is a published artifact (`Artifact/publish`).** Never deliver the HTML as a bare file (`SendUserFile`) when `ask` is set, because `window.claude.use("mcp")` is only available in a published artifact and a bare file will fall back to "Ask Claude". If no artifact tool exists, tell the user plainly that **Ask Snowflake** will not work and tiles will fall back to Ask Claude.
   - **Order: publish first, then declare.** Call `Artifact/publish` on `dashboard.html` (which already contains `<meta name="claude:search" content="...">` right after `<title>`; keep it 2–4 plain sentences under 600 chars), then call `declare_capabilities` with the JSON from `capabilities.json`:
     `{"mcp":{"servers":[{"server":"<ask.connector>","tools":["<ask.tool>"]}]}}`
     Then call `read_declaration` and confirm the server and tool are listed.
   - In your final message, say in two or three sentences what is on it and how to test and use it: filters on top (click a chip to change it, `+ Add filter` to add one), **click a KPI tile to set the measure shown across the charts and table**, drag across a trend chart to filter to a date range, **click any bar or table row to toggle combined filters across dimensions**, ⓘ for definitions, and **click ✦ on a tile to open the "Ask Snowflake" dialog** (the first call may show a consent prompt). Say it is a snapshot as of today and that the file contains the data.
9. **Mention the live option once**, and only once: a live version that refreshes is available via **Path B2** (`--live` / `"live": true`), or via the optional add-on `snowflake-semantic-explorer-dashboards`, which an administrator sets up.

## Path B2: live snapshot (`--live`)

A live snapshot is built with the same `spec.json` and embedded fallback rows, plus a loader that refreshes the data from Snowflake via `query_semantic_view` every time a viewer opens the published artifact.

1. **Build with `--live`** (or set `"live": true` in `spec.json`):
   ```
   python3 <this skill's folder>/scripts/build_snapshot.py --spec spec.json --out dashboard.html --live
   ```
   The builder keeps the embedded rows as structure and fallback, moves the main script into `<script type="text/plain" id="px-main">`, appends the live loader, and writes `capabilities.json` declaring **both** `query_semantic_view` and `ask_semantic_view`.
2. **Publish and declare capabilities (required):**
   - Call `Artifact/publish` on `dashboard.html`.
   - Call `declare_capabilities` with the JSON from `capabilities.json`:
     `{"mcp":{"servers":[{"server":"<ask.connector>","tools":["query_semantic_view","ask_semantic_view"]}]}}`
   - Call `read_declaration` and confirm both tools are listed. Without `mcp` declared, `window.claude.use("mcp")` fails and the dashboard falls back to the saved snapshot.
3. **Limits and behavior to know:**
   - **250,000-character tool limit:** A single `query_semantic_view` response is truncated at ~250,000 characters, which causes a JSON parse error. The loader avoids this by querying in chunks (fiscal year × chunk dimension such as `CHANNEL`, up to 6 concurrent queries), merging scoped and `Actual`-filtered extra metrics, and trimming periods after `trim_after_last_actual`.
   - **Per-viewer Snowflake access:** Each viewer's queries run with their own Snowflake connector access. Viewers without access (or if queries time out after 120 seconds) see an orange banner and the saved fallback snapshot.
   - **Admin-managed alternative:** The optional add-on `snowflake-semantic-explorer-dashboards` remains the admin-managed alternative for server-rendered live dashboards.

### Changing a dashboard you built

Do not start over. Keep `spec.json` and the data files. Write the changes as operations in `ops.json` and rebuild:

```
python3 <skill>/scripts/build_snapshot.py --spec spec.json --ops ops.json --out dashboard.html
```

Operations: `set_title`, `add_tile`, `update_tile`, `remove_tile`, `move_tile`, `set_filter`, `remove_filter` (shapes in `references/snapshot-format.md`). Edits are saved back into `spec.json`. When the user wants a cut the file does not contain (another dimension, a longer period), add a dataset or extend one, reconcile it, and rebuild. Tell the user their browser-side tile edits in the old file are not carried into the new one.

### When the user clicks ✦ "Explain this data"

You will receive a question followed by a block starting `Dashboard context`. Treat the metric and dimension names as exact, the active filters as scope, and the figures as already known. Do not just restate them:

1. Call `ask_semantic_view` on the view named in the context, with the current filter values written into the question in plain words (and preferring `AGG(metric)`), to find candidate explanations.
2. If the ontology has the concept, follow its relationships to related concepts and query their bound views (same domain, at most three hops), or use the `deep-dive` skill for a long "why".
3. Confirm every figure you quote with `query_semantic_view`.
5. Draw the chart using the Charts section of `analyze-domain`.
6. Say which filters your answer assumes, name the path you followed, and offer to add the finding to the dashboard as a note or a new tile.

## Path C: quick look

For one or two numbers or one chart, answer inline. Chart type, placement, and titles are in the Charts section of `analyze-domain`. Offer a full dashboard only if the user is exploring.

## Honest limits (say them when relevant, briefly)

- A snapshot is a copy as of the build time; ask you to rebuild for fresh numbers.
- It holds what you queried. A filter on a field that a tile's data lacks is not applied there, and the tile says so.
- The file contains data. It is as sensitive as the data in it.
- Browser-side tile edits live in that browser only.

## Files in this skill

- `scripts/build_snapshot.py`: validates, reconciles, applies edits, writes the HTML. Python 3.9+, standard library only.
- `assets/explorer.template.html`: the page (generated from the shared UI source; do not edit). Supports KPI focus (clicking a KPI sets the measure shown below), trend date-range brushing, and clicking bars or table rows to toggle combined filters across dimensions.
- `references/snapshot-format.md`: spec and data file formats, operations, every error and its fix.
- `references/control-mapping.md`: how to choose KPIs, charts and filters from the view's metadata.
