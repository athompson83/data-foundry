/**
 * Server-rendered pages for data.aroqon.com. Plain HTML and one stylesheet:
 * no client framework, no third-party scripts, no tracking.
 */

import { PLANS, PLAN_IDS } from './account.js';

export interface PageContext {
  readonly publicOrigin: string;
  readonly apiOrigin: string;
  readonly supportEmail: string;
}

export function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char] as string);
}

const CSS = `
:root{--bg:#fbfaf7;--fg:#15171c;--muted:#565c6a;--line:#e3e0d6;--card:#fff;--accent:#0b5d4b;--accent-fg:#fff;--accent-soft:#e3f1ec;--code:#f3f0e8;--code-fg:#1d2330;--warn:#8a4b00;--focus:#1a56db}
@media (prefers-color-scheme:dark){:root{--bg:#111316;--fg:#e9e7e1;--muted:#a6aab3;--line:#2a2e35;--card:#171a1f;--accent:#46c29d;--accent-fg:#06221b;--accent-soft:#16302a;--code:#1b1f26;--code-fg:#e2e5ea;--warn:#f0b35a;--focus:#8ab4ff}}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%;scroll-behavior:smooth}
@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}*{transition:none!important}}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.6 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--accent);text-underline-offset:2px}main{max-width:1080px;margin:0 auto;padding:24px 20px 72px}
:focus-visible{outline:3px solid var(--focus);outline-offset:2px;border-radius:4px}
.skip{position:absolute;left:-999px;top:8px;background:var(--card);padding:8px 12px;border-radius:6px;z-index:10}.skip:focus{left:12px}
header.site{max-width:1080px;margin:0 auto;padding:18px 20px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;border-bottom:1px solid var(--line)}
header.site a.brand{font-weight:750;text-decoration:none;color:var(--fg);letter-spacing:-.015em;font-size:18px}
header.site nav{display:flex;gap:18px;flex-wrap:wrap}header.site nav a{color:var(--muted);text-decoration:none;font-size:15px;padding:4px 0}
header.site nav a:hover{color:var(--fg)}
h1{font-size:clamp(32px,5.4vw,52px);line-height:1.06;letter-spacing:-.025em;margin:44px 0 16px;max-width:17ch}
h2{font-size:clamp(24px,3vw,30px);letter-spacing:-.015em;margin:64px 0 10px;line-height:1.2}h3{font-size:17px;margin:22px 0 6px}
.eyebrow{font-size:13px;font-weight:650;letter-spacing:.06em;text-transform:uppercase;color:var(--accent);margin:0}
p.lede{font-size:19px;color:var(--muted);max-width:680px;margin-top:0}
.hero{display:grid;gap:36px;grid-template-columns:minmax(0,1fr) minmax(0,1.05fr);align-items:start;padding-bottom:12px}
@media (max-width:880px){.hero{grid-template-columns:minmax(0,1fr)}}
.actions{display:flex;gap:12px;flex-wrap:wrap;margin:22px 0 8px}
.grid{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(240px,1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px}
.card h3{margin-top:0}.price{font-size:30px;font-weight:700}.price small{font-size:14px;color:var(--muted);font-weight:400}
.catalog{list-style:none;margin:0;padding:0;border-top:1px solid var(--line)}
.catalog-row{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,400px);gap:10px 28px;padding:18px 4px;border-bottom:1px solid var(--line)}
.catalog-row h3{font-size:18px;margin:0 0 6px}.catalog-row h3 a{color:var(--fg)}.catalog-row h3 a:hover{color:var(--accent)}.catalog-row p{margin:0 0 6px}
.tags{display:flex;flex-wrap:wrap;gap:6px}.tag{font-size:12.5px;padding:2px 8px;border-radius:6px;border:1px solid var(--line);color:var(--muted)}
.catalog-meta{display:grid;grid-template-columns:90px minmax(0,1fr) 120px;gap:14px;margin:0;font-size:14.5px}.catalog-meta dd{margin:0;font-variant-numeric:tabular-nums}
.catalog-meta dt{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.catalog-head{font-size:12.5px;font-weight:650;letter-spacing:.04em;text-transform:uppercase;color:var(--muted);padding:18px 4px 8px;border-bottom:0}.catalog-head .catalog-meta{font-size:inherit}
@media (max-width:760px){.catalog-head{display:none}.catalog-row{grid-template-columns:minmax(0,1fr)}.catalog-meta{grid-template-columns:repeat(3,auto);justify-content:start;gap:4px 18px}.catalog-meta dt{position:static;width:auto;height:auto;clip:auto;font-size:12px;color:var(--muted)}}
.dataset{display:grid;gap:18px;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);align-items:start}
@media (max-width:760px){.dataset{grid-template-columns:minmax(0,1fr)}}
.dataset h3{font-size:21px;margin:0 0 6px}.dataset h3 a{color:var(--fg);text-decoration:none}.dataset h3 a:hover{color:var(--accent)}
dl.facts{display:grid;grid-template-columns:auto 1fr;gap:6px 14px;margin:0;font-size:14.5px}dl.facts dt{color:var(--muted)}dl.facts dd{margin:0;font-variant-numeric:tabular-nums}
.badge{display:inline-block;font-size:12.5px;font-weight:650;padding:3px 9px;border-radius:999px;background:var(--accent-soft);color:var(--accent);margin:0 6px 6px 0}
.badge.warn{background:transparent;color:var(--warn);border:1px solid var(--warn)}
.muted{color:var(--muted)}.small{font-size:14px}
ol.steps{counter-reset:s;list-style:none;padding:0;display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(210px,1fr))}
ol.steps li{counter-increment:s;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px}
ol.steps li::before{content:counter(s);display:inline-grid;place-items:center;width:28px;height:28px;border-radius:50%;background:var(--accent);color:var(--accent-fg);font-weight:700;font-size:14px;margin-bottom:8px}
button,.button{display:inline-block;border:1px solid var(--accent);border-radius:9px;background:var(--accent);color:var(--accent-fg);font-family:inherit;font-weight:600;font-size:15px;line-height:1.4;padding:12px 17px;cursor:pointer;text-decoration:none}
button.secondary,.button.secondary{background:transparent;color:var(--accent)}
button.copy{font-size:13px;padding:6px 10px;background:transparent;color:var(--accent)}
pre,code{font:13.5px/1.55 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
pre{background:var(--code);color:var(--code-fg);border:1px solid var(--line);border-radius:12px;padding:16px;overflow:auto;margin:0}
pre.response{max-height:460px}
code{background:var(--code);padding:1px 5px;border-radius:4px}pre code{background:none;padding:0}
.window{border:1px solid var(--line);border-radius:14px;background:var(--card);overflow:hidden}
.window .bar{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:10px 14px;border-bottom:1px solid var(--line);font-size:13px;color:var(--muted);flex-wrap:wrap}
.window pre{border:0;border-radius:0}
table{border-collapse:collapse;width:100%;font-size:14.5px}th,td{text-align:left;padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:top}
.table-wrap{overflow-x:auto}.key{font-size:16px;word-break:break-all;padding:14px;background:var(--code);border:1px dashed var(--accent);border-radius:10px}
p a,li a,td a,p code,li code{overflow-wrap:anywhere}
.notice{border-left:3px solid var(--warn);padding:10px 14px;background:var(--card);border-radius:0 8px 8px 0}
details{border-bottom:1px solid var(--line);padding:12px 0}summary{cursor:pointer;font-weight:600}details p{margin:8px 0 0;color:var(--muted)}
footer{max-width:1080px;margin:0 auto;padding:28px 20px 56px;color:var(--muted);font-size:14px;border-top:1px solid var(--line)}
footer nav{display:flex;gap:16px;flex-wrap:wrap;margin-bottom:10px}
.landing main,.landing header.site,.landing footer{max-width:1200px}
.landing .hero{padding:64px 0 48px;gap:54px;align-items:center}
.landing .hero h1{font-size:clamp(38px,4.8vw,62px);letter-spacing:-.045em;line-height:1.08;margin:20px 0 24px;max-width:16ch}
.landing .hero .lede{font-size:19px;max-width:46ch}.landing .hero-note{margin-top:20px;max-width:44ch}
.landing .hero-preview{min-width:0;padding:24px;background:var(--accent-soft);border:1px solid var(--line);border-radius:20px}
.landing .hero-preview>.eyebrow{margin-bottom:16px;font-size:11px}.landing .hero-preview>p:last-child{margin-bottom:0;font-size:12px}
.landing .hero-preview pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;max-height:320px}
.portfolio-stats{display:grid;grid-template-columns:1fr 1.25fr 1.75fr 1.25fr;gap:24px;margin:0;padding:26px 0;border-block:1px solid var(--line)}
.portfolio-stats dt{font-size:12px;color:var(--muted);margin-bottom:6px}.portfolio-stats dd{margin:0;font-size:18px;font-weight:650;font-variant-numeric:tabular-nums}.portfolio-stats>div:first-child dd,.portfolio-stats>div:nth-child(2) dd{font-size:28px;letter-spacing:-.035em;line-height:1.3}
.catalog-section{padding-top:64px}.catalog-section h2{margin-top:12px}.landing .catalog{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px;margin:24px 0;border:0}
.landing .catalog-row{display:flex;flex-direction:column;gap:24px;padding:28px;background:var(--card);border:1px solid var(--line);border-radius:16px;min-width:0;box-shadow:0 4px 18px #00000003}
.landing .catalog-row h3{font-size:23px;letter-spacing:-.025em;line-height:1.25;margin:16px 0}.landing .catalog-row h3 a{text-decoration:none}
.landing .catalog-row .eyebrow{display:flex;justify-content:space-between;align-items:center;font-size:11px;gap:12px}.catalog-status{color:var(--accent);background:var(--accent-soft);border-radius:999px;padding:4px 10px;white-space:nowrap;letter-spacing:0;text-transform:none}
.landing .catalog-row .tags{margin-bottom:16px}.landing .catalog-row .small{color:var(--muted);font-size:15px}.landing .catalog-row .catalog-meta{grid-template-columns:.8fr 1fr 1.25fr;border-top:1px solid var(--line);padding-top:18px;margin-top:auto;gap:12px;font-size:13px}
.landing .catalog-meta dt{position:static;width:auto;height:auto;overflow:visible;clip:auto;font-size:11px;color:var(--muted);margin-bottom:6px}.landing .catalog-meta dd{overflow-wrap:anywhere}.landing .catalog-meta>div:first-child dd{font-size:22px;font-weight:650;line-height:1.3}
.catalog-actions{display:flex;flex-wrap:wrap;gap:12px 20px;font-size:13px}.catalog-actions a{text-decoration:none}.catalog-actions a:first-child{font-weight:700;margin-right:auto}.catalog-actions a:hover{text-decoration:underline}
.landing>.site .brand{font-size:20px}.landing h2{scroll-margin-top:24px}.landing .card{padding:24px}.landing .steps{margin:24px 0}.landing .window{min-width:0}
@media(max-width:880px){.landing .hero{grid-template-columns:1fr;padding-top:40px;gap:32px}.landing .hero h1{max-width:20ch}.portfolio-stats{grid-template-columns:1fr 1fr;gap:24px}.landing .catalog{grid-template-columns:1fr}}
@media(max-width:480px){.landing .hero-preview{padding:16px}.landing .catalog-row{padding:20px}.landing .catalog-row .catalog-meta{grid-template-columns:1fr 1fr;gap:16px}.landing .catalog-meta>div:last-child{grid-column:1/-1}.portfolio-stats dd{font-size:15px}.landing .hero .actions .button{flex:1;text-align:center}.landing .grid{grid-template-columns:minmax(0,1fr)}.landing .hero-preview .bar code{overflow-wrap:anywhere}}
`;

export interface LayoutOptions {
  readonly bodyClass?: string;
  readonly noindex?: boolean;
  /** A robots directive other than plain noindex, e.g. "noindex, follow" for navigation hubs. */
  readonly robots?: string;
  readonly path?: string;
  /** schema.org objects, emitted as JSON-LD for search engines and LLM crawlers. */
  readonly jsonLd?: readonly unknown[];
  /** Load /assets/site.js (copy buttons). Content never depends on it. */
  readonly scripts?: boolean;
}

/** JSON-LD inside <script>: escape "<" so text such as "</script>" cannot end the block. */
export function jsonLdScript(value: unknown): string {
  return `<script type="application/ld+json">${JSON.stringify(value).replace(/</g, '\\u003c')}</script>`;
}

export function layout(ctx: PageContext, title: string, description: string, body: string, options: LayoutOptions = {}): string {
  const robots = options.robots ?? (options.noindex ? 'noindex' : null);
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${escapeHtml(title)}</title><meta name="description" content="${escapeHtml(description)}">
${robots ? `<meta name="robots" content="${robots}">` : ''}${options.path ? `<link rel="canonical" href="${ctx.publicOrigin}${options.path}">` : ''}
<link rel="icon" href="data:,"><link rel="alternate" type="text/plain" title="LLM summary" href="/llms.txt"><link rel="service-desc" type="application/json" href="${ctx.apiOrigin}/openapi.json">
${(options.jsonLd ?? []).map(jsonLdScript).join('')}
<meta property="og:type" content="website"><meta property="og:site_name" content="Data Foundry"><meta property="og:title" content="${escapeHtml(title)}"><meta property="og:description" content="${escapeHtml(description)}">${options.path ? `<meta property="og:url" content="${ctx.publicOrigin}${options.path}">` : ''}<meta name="twitter:card" content="summary">
<style>${CSS}</style>${options.scripts ? '<script src="/assets/site.js" defer></script>' : ''}</head><body${options.bodyClass ? ` class="${escapeHtml(options.bodyClass)}"` : ''}>
<a class="skip" href="#main">Skip to content</a>
<header class="site"><a class="brand" href="/">Data Foundry</a><nav aria-label="Main"><a href="/#datasets">Datasets</a><a href="/screening">Batch screening</a><a href="/docs">API docs</a><a href="/#pricing">Pricing</a><a href="/account">Usage and billing</a></nav></header>
<main id="main">${body}</main>
<footer><nav aria-label="Footer"><a href="/#datasets">Datasets</a><a href="/docs">API docs</a><a href="${ctx.apiOrigin}/openapi.json">OpenAPI</a><a href="/llms.txt">llms.txt</a><a href="/terms">Terms</a><a href="/privacy">Privacy</a><a href="mailto:${ctx.supportEmail}">${ctx.supportEmail}</a></nav>
Data Foundry by Aroqon Data. Source agencies are credited on each dataset page and in every API response; Data Foundry is not affiliated with or endorsed by them.</footer>
</body></html>`;
}

/**
 * Plan cards from the one plan ladder (account.PLANS). Checkout buttons appear
 * only while the sales gate is open; otherwise the cards state that sign-ups
 * are not open, and no button leads to a dead end.
 */
export function planCards(salesOpen: boolean): string {
  return PLAN_IDS.map((id) => {
    const plan = PLANS[id];
    const action = salesOpen
      ? `<form method="post" action="/recalls/checkout"><input type="hidden" name="plan" value="${id}"><button ${id === 'evaluate' ? 'class="secondary"' : ''}>${id === 'evaluate' ? 'Get a free key' : `Subscribe — ${plan.name}`}</button></form>`
      : '<p class="small muted">Sign-ups are not open yet.</p>';
    return `<div class="card"><h3>${plan.name}</h3><div class="price">$${plan.monthlyUsd}<small>/month</small></div>
<p class="muted small">${plan.requests.toLocaleString('en-US')} requests per month across every dataset. Hard stop at the allowance — never an overage bill.</p>
${action}${id === 'evaluate' ? '<p class="small"><a href="/account#recover-key">Lost or missing key?</a></p>' : ''}</div>`;
  }).join('');
}

const FDA_RECORD_SHAPE = `{
  "recall_number": "D-0123-2026", "category": "drug", "classification": "II", "status": "Ongoing",
  "firm": { "name": "…", "city": "…", "state": "NJ", "postal_code": "…", "country": "United States" },
  "dates": { "initiated": "2026-08-01", "classified": "2026-09-04", "reported": "2026-09-16", "terminated": null },
  "distribution": { "nationwide_us": true, "international": true, "us_states": ["FL","GA"], "countries": ["PA"], … },
  "quantity": { "items": [{ "value": 403200, "unit": "tablets" }], "total": 403200, "unit": "tablets" },
  "codes": { "gtins": [], "ndcs": ["12345-0678-90"], "lots": ["DJ23254"], "expiration_dates": ["2026-11-30"], … },
  "reason": { "classes": ["SPECIFICATION_FAILURE"], "allergens": [], "pathogens": [] },
  "provenance": { "source_url": "https://api.fda.gov/…", "parser_version": "recall-structuring@1", "raw_sha256": "…", "changed_at": "…" }
}`;

export function docsPage(ctx: PageContext, served: { readonly fda: boolean; readonly products: boolean }): string {
  const api = ctx.apiOrigin;
  const rows: Array<[string, string]> = [
    ['gtin', 'UPC, EAN, GTIN or UDI-DI. Any length 8–14 with a valid check digit; matched as GTIN-14.'],
    ['ndc', 'National Drug Code. A package code (any hyphenated layout or 11 digits) matches that package or a recall of its whole product; a product code (4-4, 5-3, 5-4) matches the product and all its packages.'],
    ['lot, serial, model', 'Exact code as printed (case-insensitive).'],
    ['state', 'Two-letter USPS code. Nationwide recalls always match.'],
    ['country', 'ISO 3166-1 alpha-2 code.'],
    ['category', '<code>food</code>, <code>drug</code> or <code>device</code>.'],
    ['classification', '<code>I</code>, <code>II</code> or <code>III</code>.'],
    ['status', '<code>Ongoing</code>, <code>Completed</code>, <code>Terminated</code> or <code>Pending</code>.'],
    ['reason_class', 'UNDECLARED_ALLERGEN, MICROBIAL_CONTAMINATION, FOREIGN_MATERIAL, CHEMICAL_CONTAMINATION, LABELING, POTENCY, STERILITY, CGMP, SPECIFICATION_FAILURE, PACKAGING, TEMPERATURE_CONTROL, DEVICE_MALFUNCTION, SOFTWARE, UNAPPROVED_PRODUCT.'],
    ['allergen', 'milk, egg, fish, crustacean_shellfish, tree_nuts, peanut, wheat, soy, sesame.'],
    ['pathogen', 'listeria_monocytogenes, salmonella, e_coli, clostridium_botulinum, cronobacter, hepatitis_a, norovirus, cyclospora, bacillus_cereus, staphylococcus, burkholderia, pseudomonas, mold, yeast.'],
    ['firm', 'Substring of the recalling firm name.'],
    ['q', 'Full-text search over firm, product description and reason.'],
    ['reported_from, reported_to', 'FDA report date bounds, YYYY-MM-DD.'],
    ['changed_since', 'ISO timestamp — records whose FDA text changed since then (for incremental sync).'],
    ['limit, cursor', 'Page size 1–100 (default 25) and the <code>next_cursor</code> from the previous page.'],
    ['include=raw', 'Add the verbatim FDA record to each result.'],
  ];
  return layout(
    ctx,
    'API documentation — Data Foundry',
    'Endpoints, parameters, authentication and limits for the Data Foundry recall APIs.',
    `<h1>API documentation</h1>
<p class="lede">Base URL <code>${api}</code>. JSON over HTTPS. OpenAPI: <a href="${api}/openapi.json">${api}/openapi.json</a>.${served.fda || served.products ? '' : ' No dataset is available right now.'}</p>
<h2 id="authentication">Authentication</h2>
<p>Send your key as <code>Authorization: Bearer rcl_live_…</code> (or <code>X-API-Key</code>). Every authenticated data request counts toward your monthly allowance; when it is spent, requests return <code>429</code> until the next UTC month or an upgrade. Account reads, dataset discovery and coverage stats are not counted.</p>
<h3 id="allowance">Allowance and retries</h3>
<p>Successful direct data responses and <code>429 allowance_exhausted</code> responses include the headers below. Browser clients can read them through CORS. Allowances reset at 00:00 UTC on the first day of each month; there are no overage charges.</p>
<table><thead><tr><th scope="col">Header</th><th scope="col">Meaning</th></tr></thead><tbody>
<tr><td><code>X-RateLimit-Limit</code></td><td>Your direct monthly request allowance.</td></tr>
<tr><td><code>X-RateLimit-Remaining</code></td><td>Requests left in this UTC calendar month.</td></tr>
<tr><td><code>X-RateLimit-Reset</code></td><td>Reset time as Unix seconds, not milliseconds.</td></tr>
<tr><td><code>Retry-After</code></td><td>On an exhausted 429 response only: whole seconds to wait until reset.</td></tr>
</tbody></table>
<p>On 429, wait for <code>Retry-After</code> before retrying data requests unless your plan changes. <code>GET /v1/account</code> checks usage without spending allowance. RapidAPI has separate plans, keys, allowances and reset rules; these direct headers do not describe your marketplace subscription.</p>
<h2 id="dataset-discovery">Dataset discovery</h2>
<h3>GET /v1/datasets</h3><p>No key required. Lists the currently published datasets with their IDs, source terms, fields, limitations, endpoint paths and documentation links. Read each <code>stats_url</code> for live counts and freshness. A withdrawn dataset disappears from the catalog immediately on the next request.</p>
${served.fda || served.products ? `<h2 id="cross-dataset-lookup">Cross-dataset identifier lookup</h2>
<h3>GET /v1/lookup?code=…</h3><p>Check one code across FDA and North American consumer-product recalls in one request. Uses one unit of your direct monthly allowance. Returns <code>results</code>, one entry per requested dataset, with the same <code>data</code>, <code>matched_on</code>, <code>interpreted_as</code>, <code>total_matches</code>, <code>truncated</code> and attribution as that dataset's lookup. Source notices stay separate.</p>
<pre><code>curl "${api}/v1/lookup?code=012345678905" -H "Authorization: Bearer $KEY"</code></pre>
<p>Optional <code>datasets=recalls,product-recalls</code> selects unique dataset IDs. Omitting it requests both, including when one is withdrawn; an unavailable requested dataset returns <code>503</code> before any direct usage is spent. Select an available subset explicitly, for example <code>datasets=${served.fda ? 'recalls' : 'product-recalls'}</code>. <code>include=raw</code> requires exactly one explicit dataset; combined raw requests return <code>400</code> before direct metering to preserve the existing response memory limit. Evidence verification and redactions are unchanged; raw results are bounded to 10 FDA or 25 consumer-product notices, or 100 per dataset otherwise. The top-level <code>truncated</code> is true if any dataset has more matches.</p>
<p class="notice">An empty result means no exact indexed identifier matched in the requested datasets. It does not prove a product is safe or has never been recalled: source notices and extracted identifiers can be incomplete. A model or lot code can identify different products; verify the notice and <code>matched_on</code> before acting.</p>` : ''}
<h2 id="account">Account endpoints</h2>
<h3>GET /v1/account</h3><p>Your plan, this month's usage and allowance.</p>
<h3>POST /v1/account/rotate-key</h3><p>Revokes the presented key and returns a new one. If you no longer have your key, <a href="/account#recover-key">request a replacement</a>.</p>
<h3>POST /v1/account/billing-portal</h3><p>Returns a Stripe billing-portal URL to upgrade, downgrade or cancel.</p>
${served.fda || served.products ? `<h2 id="source-sync">Source sync status</h2>
<p>${served.fda && served.products ? 'Both stats endpoints include' : 'The stats endpoint includes'} <code>source_sync</code>, keyed by ${[served.fda ? 'FDA category (<code>food</code>, <code>drug</code>, <code>device</code>)' : '', served.products ? 'product agency (<code>CPSC</code>, <code>HC</code>)' : ''].filter(Boolean).join(' or ')}. Each source has <code>last_successful_sync</code> and <code>latest_attempt</code>. A newer failed or running attempt does not advance the successful clock.</p>
<p><code>latest_attempt</code> contains <code>status</code> (<code>RUNNING</code>, <code>SUCCEEDED</code> or <code>FAILED</code>), <code>started_at</code>, nullable <code>finished_at</code>, and the attempted <code>window_from</code>/<code>window_to</code>. The most recently created ledger run wins. A source with no runs has null for both fields; a running attempt has no finish time. Error details and artifact locations stay private.</p>
<p>Stats can be cached for ten minutes. A successful window does not establish complete history, an agency's newest publication or an uptime guarantee.${served.fda ? ' FDA checks can cover a historical rolling window.' : ''}${served.products ? ' CPSC subwindows are excluded until the whole agency pass completes.' : ''} Existing top-level successful clocks keep their meaning. Direct stats require no key and spend no direct allowance; RapidAPI stats follow marketplace allowances.</p>
<pre><code>curl -s "${api}/v1/${served.products ? 'product-recalls' : 'recalls'}/stats" | jq '.source_sync'</code></pre>` : ''}
${
      served.fda
        ? `<h2 id="fda-recalls">FDA Recall Intelligence endpoints</h2>
<h3 id="recalls-lookup">GET /v1/recalls/lookup?code=…</h3><p>One code, every exact interpretation: GTIN/UPC/UDI (check-digit verified), NDC, lot, serial and model. Returns up to 100 matching recalls, newest first, with <code>matched_on</code>, plus <code>total_matches</code> and <code>truncated</code>; when truncated, page through every match with the <code>/v1/recalls</code> filters listed in <code>complete_results</code>. Lot, serial and model codes ignore internal spaces.</p>
<pre><code>curl "${api}/v1/recalls/lookup?code=05708932072526" -H "Authorization: Bearer $KEY"</code></pre>
<h3 id="recalls-search">GET /v1/recalls</h3><p>Filter and page through recalls, newest report first. Filters combine with AND.</p>
<div class="table-wrap"><table><thead><tr><th>Parameter</th><th>Meaning</th></tr></thead><tbody>${rows.map(([name, text]) => `<tr><td><code>${name}</code></td><td>${text}</td></tr>`).join('')}</tbody></table></div>
<pre><code>curl "${api}/v1/recalls?state=TX&amp;category=food&amp;allergen=peanut&amp;status=Ongoing" -H "Authorization: Bearer $KEY"</code></pre>
<h3 id="recalls-one">GET /v1/recalls/{recall_number}</h3><p>One recall, e.g. <code>/v1/recalls/H-1331-2026?include=raw</code>.</p>
<h3 id="recalls-stats">GET /v1/recalls/stats</h3><p>Public coverage counts, last successful refresh and per-category <code>source_sync</code>. See <a href="#source-sync">source sync status</a>.</p>
<h2 id="record-shape">FDA record shape</h2>
<pre><code>${FDA_RECORD_SHAPE}</code></pre>
<p class="notice">Derived FDA fields come from deterministic parsers over FDA prose. They are conservative — a code is only reported when an explicit marker or a valid check digit supports it — but they can be incomplete. The verbatim FDA text is always included for verification. This is not medical or legal advice; do not rely on it for decisions about medical care.</p>`
        : ''
    }
${
      served.products
        ? `<h2 id="product-recalls">Consumer product recall endpoints</h2>
<p>CPSC and Health Canada notices in one schema. Same key and allowance. Dataset page: <a href="/product-recalls">/product-recalls</a>.</p>
<h3 id="product-recalls-lookup">GET /v1/product-recalls/lookup?code=…</h3><p>Every notice that names one model number or UPC/EAN/GTIN (check-digit verified), with <code>matched_on</code>, <code>total_matches</code>, <code>truncated</code> and <code>interpreted_as</code>.</p>
<pre><code>curl "${api}/v1/product-recalls/lookup?code=DXH70CFAVX" -H "Authorization: Bearer $KEY"</code></pre>
<h3 id="product-recalls-search">GET /v1/product-recalls</h3><p>Filters (AND): <code>gtin</code>, <code>model</code>, <code>agency</code> (CPSC|HC), <code>hazard</code>, <code>remedy</code>, <code>facet</code>, <code>category</code>, <code>manufacturer_country</code>, <code>firm</code>, <code>q</code>, <code>linked</code>, <code>from</code>, <code>to</code>, <code>changed_since</code>, <code>limit</code> (≤100), <code>cursor</code>, <code>include=raw</code>. Newest first.</p>
<h3 id="product-recalls-one">GET /v1/product-recalls/{id}</h3><p>One notice, e.g. <code>/v1/product-recalls/cpsc-25203</code> or <code>/v1/product-recalls/hc-77184</code>, with <code>linked_notices</code> (declared citations only). With <code>include=raw</code>, <code>raw</code> is the source record without contact text and images, and <code>raw_redaction</code> names the withheld fields and gives the SHA-256 of <code>raw</code> as returned; <code>provenance.raw_sha256</code> stays the digest of the stored original.</p>
<h3 id="product-recalls-stats">GET /v1/product-recalls/stats</h3><p>Public notice counts per agency, identifier counts, declared links, successful refresh clocks and per-agency <code>source_sync</code>. No direct allowance charge. See <a href="#source-sync">source sync status</a>.</p>
<p>Full field and enum reference: <a href="/llms-full.txt">llms-full.txt</a> and the <a href="${api}/openapi.json">OpenAPI description</a>.</p>`
        : ''
    }
<h2>Errors</h2>
<p><code>400</code> invalid parameter · <code>401</code> missing/unknown key · <code>403</code> subscription inactive · <code>404</code> not found · <code>429</code> monthly allowance spent · <code>503</code> temporarily unavailable. Errors are <code>{"error": {"code", "message"}}</code>.</p>`,
    { path: '/docs' },
  );
}

/** Never include a session, key, email address or other account identifier in recovery links. */
export function recoveryHelp(ctx: PageContext): string {
  const message = encodeURIComponent('Replace my key. I am writing from my checkout email. I understand replacement will disable my old keys. Please keep my current plan.');
  return `<section id="recover-key" class="card" aria-labelledby="recovery-title" style="margin-top:28px;max-width:720px">
<h2 id="recovery-title" style="margin-top:0">Lost or missing key?</h2>
<p>Keep your current plan. You don’t need another checkout or a paid upgrade.</p>
<p>Send <strong>“Replace my key”</strong> from the email address you used at checkout to <a href="mailto:${escapeHtml(ctx.supportEmail)}">${escapeHtml(ctx.supportEmail)}</a>. Support will verify your address before replacing the key. Replacement disables the old keys for that account.</p>
<a class="button secondary" href="mailto:${escapeHtml(ctx.supportEmail)}?subject=Replace%20my%20key&amp;body=${message}">Request replacement by email</a>
<p class="small muted">This opens your email app. Never send your API key, checkout link or payment details.</p></section>`;
}

export function claimPage(ctx: PageContext, sessionId: string, planName: string): string {
  return layout(ctx, 'Get your API key — Data Foundry', 'Get your key after checkout.', `
<p class="eyebrow">Checkout complete · ${escapeHtml(planName)}</p>
<h1>Get your API key</h1>
<p class="lede">Have your password manager ready. Your key will appear once, on the next screen. We won’t email it automatically.</p>
<form id="claim-key" method="post" action="/recalls/welcome" autocomplete="off">
<input type="hidden" name="session_id" value="${escapeHtml(sessionId)}">
<button type="submit">Show my API key</button>
</form>
<p class="small muted">${planName === PLANS.evaluate.name ? 'Evaluate is free. ' : ''}Showing your key won’t change your plan or start another checkout.</p>
<p><a href="/account#recover-key">Already requested a key and missed it?</a></p>
<script src="/assets/welcome.js" defer></script>`, { noindex: true });
}

export function welcomePage(ctx: PageContext, key: string, planName: string, preview = ''): string {
  return layout(ctx, 'Your API key — Data Foundry', 'Your Recall Intelligence API key.', `
<p class="eyebrow">${escapeHtml(planName)} · Key ready</p>
<h1>Save your API key</h1>
<p class="lede">This key appears <strong>only once</strong>. Save it in a password manager before refreshing or leaving this page.</p>
<div class="card" style="max-width:720px">
<code class="key" id="issued-key" style="display:block;user-select:all">${escapeHtml(key)}</code>
<div class="actions" style="align-items:center"><button type="button" id="copy-key" style="display:none">Copy key</button><span id="copy-status" role="status" class="small">You can also select and copy the key above.</span></div>
</div>
<script src="/assets/welcome.js" defer></script>
${preview}
<p>No code is needed for <a href="/screening">Batch screening</a>. To return later, paste your saved key into the form.</p>
<p><a href="/docs">API instructions</a> · <a href="/account">Usage and billing</a> · <a href="/account#recover-key">Lost or missing key?</a></p>`, { noindex: true });
}

export const WELCOME_JS = `(() => {
  const form = document.getElementById('claim-key');
  if (form) {
    const button = form.querySelector('button');
    form.addEventListener('submit', event => {
      if (button.disabled) { event.preventDefault(); return; }
      button.disabled = true;
      button.textContent = 'Checking your account…';
    });
    window.addEventListener('pageshow', () => {
      button.disabled = false;
      button.textContent = 'Show my API key';
    });
    return;
  }
  const key = document.getElementById('issued-key');
  const copy = document.getElementById('copy-key');
  const status = document.getElementById('copy-status');
  if (!key || !copy || !status) return;
  copy.style.display = '';
  copy.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(key.textContent);
      status.textContent = 'Copied. Paste your key into your password manager now.';
    } catch {
      const range = document.createRange();
      range.selectNodeContents(key);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      status.textContent = 'Copy the selected key manually and save it securely.';
    }
  });
  window.addEventListener('pagehide', () => {
    key.textContent = 'Key cleared when you left this page.';
    copy.style.display = 'none';
    status.textContent = 'Use your saved key or request a replacement.';
  });
})();`;

export function messagePage(ctx: PageContext, title: string, message: string): string {
  return layout(ctx, `${title} — Data Foundry`, title, `<h1>${escapeHtml(title)}</h1><p class="lede">${message}</p><p><a href="/">Back to Data Foundry</a></p>`, { noindex: true });
}

export function termsPage(ctx: PageContext): string {
  return layout(
    ctx,
    'Terms of Service — Data Foundry',
    'Terms of Service for Data Foundry APIs.',
    `<h1>Terms of Service</h1><p class="muted">Effective 2026-09-27. Operator: Aroqon Data (“we”). Contact: <a href="mailto:${ctx.supportEmail}">${ctx.supportEmail}</a>.</p>
<h3>1. The service</h3><p>We provide API access to datasets we compile and structure from lawfully obtained sources. The FDA Recall Intelligence dataset is derived from U.S. Food and Drug Administration enforcement reports published through openFDA under CC0. The North American Consumer Product Recalls dataset is derived from U.S. Consumer Product Safety Commission recall notices (US Government works) and Health Canada's Recalls and Safety Alerts open data, which contains information licensed under the Open Government Licence – Canada. We are not affiliated with or endorsed by FDA, CPSC, Health Canada or the Government of Canada.</p>
<h3>2. Accounts and keys</h3><p>Keep your API key secret; you are responsible for use of your key. You may rotate it at any time. We may suspend keys used abusively or in breach of these terms.</p>
<h3>3. Plans, billing and cancellation</h3><p>Paid plans are billed monthly in advance in USD by Stripe and renew until cancelled. Each plan includes a monthly request allowance; requests beyond it are refused (HTTP 429) and never billed as overage. You can upgrade, downgrade or cancel from the billing portal; cancellation takes effect at the end of the paid period. Fees are non-refundable except where required by law. Access ends if payment fails and is not resolved.</p>
<h3>One-time screening reports</h3><p>Batch screening reports cost $29 USD for up to 50 inventory rows, or $49 USD with your business name on the printable report. These purchases do not renew and do not change your API subscription. All returned findings are visible in the free preview; payment purchases downloadable CSV and printable output and one year of access to the dated snapshot. A new check is a separate preview and optional purchase. Screening covers indexed consumer-product identifiers in the stated sources, with incomplete history and identifier coverage; it is not safety certification, legal compliance, continuous monitoring or proof of remedy eligibility. Source withdrawal may suspend access to saved contents. Keep downloaded records you need.</p>
<h3>Billing questions, refund requests and disputes</h3><p>Contact <a href="mailto:${ctx.supportEmail}">${ctx.supportEmail}</a> with your billing email and the date or receipt number of the charge you want us to review. Do not send your full payment-card details or API key. Refund requests are subject to the refund policy above. To stop future subscription renewals, cancel through the billing portal.</p>
<h3>4. Acceptable use</h3><p>Do not attempt to circumvent allowances, share keys across unrelated organisations, overload the service, or use it unlawfully. You may use and redistribute the data returned to you, including commercially, with attribution to the source agency where practicable (FDA/openFDA; CPSC; for Health Canada data, the statement “Contains information licensed under the Open Government Licence – Canada”).</p>
<h3>5. No warranty</h3><p>The data is provided “as is”. Derived fields are produced by automated parsers from agency text and may be incomplete or inaccurate; the verbatim source record is provided for verification. The service is not medical, legal or regulatory advice and must not be the sole basis for decisions about medical care, product safety or compliance. Always confirm against the official agency recall notice.</p>
<h3>6. Liability</h3><p>To the maximum extent permitted by law, our total liability for any claim is limited to the fees you paid in the three months before the claim, and we are not liable for indirect or consequential losses.</p>
<h3>7. Changes</h3><p>We may change these terms or the service with notice on this page; material changes to paid plans take effect at your next billing period.</p>`,
    { path: '/terms' },
  );
}

export function privacyPage(ctx: PageContext): string {
  return layout(
    ctx,
    'Privacy — Data Foundry',
    'How Data Foundry handles customer data.',
    `<h1>Privacy</h1><p class="muted">Effective 2026-09-26. Operator: Aroqon Data. Contact: <a href="mailto:${ctx.supportEmail}">${ctx.supportEmail}</a>.</p>
<h3>What we collect</h3><p>Your email and billing details are collected and held by Stripe, our payment processor; we store your Stripe customer and subscription identifiers, email, plan and status. For API keys we store only a one-way hash. We count requests per customer per month to enforce allowances. Ordinary API query parameters are not retained. When you explicitly create a screening report, we save its product labels, identifiers, business name, findings, evidence references and purchase reference in your private account. Do not include personal information in inventories. Inventory contents are not sent to Stripe. We use no advertising or tracking cookies.</p>
<h3>Why</h3><p>To provide the service, bill for it, enforce allowances, prevent abuse and support you.</p>
<h3>Sharing</h3><p>With Stripe (payments) and Cloudflare (hosting and network), as processors. We do not sell personal data.</p>
<h3>Retention</h3><p>Account records are kept while your account is active and for up to 7 years after for tax and accounting; monthly usage counters for 24 months. Screening previews expire after seven days, purchased snapshots after one year. Content cleanup runs on the six-hour schedule; payment reconciliation failures can delay cleanup to avoid losing a purchased report. Delete inventory contents yourself from Batch screening; payment references remain for accounting. Email us to request access to or deletion of your data, subject to legal retention duties.</p>
<h3>The dataset</h3><p>The recall dataset contains information about recalling firms as published by FDA; it is not a dataset about individuals.</p>`,
    { path: '/privacy' },
  );
}
