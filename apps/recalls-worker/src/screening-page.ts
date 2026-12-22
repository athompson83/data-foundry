import { escapeHtml as e, layout, type PageContext } from './pages.js';
import { COVERAGE_NOTE, SCREENING_NOTE, type ScreeningResult, type ScreeningTier } from './screening.js';

const labels = { matched_notice: 'Matched notice', possible_match: 'Possible match — review required', no_match_in_coverage: 'No match within coverage', insufficient_information: 'Insufficient information / unavailable coverage' };
const official = (url: string): string => { try { const value = new URL(url); return value.protocol === 'https:' ? value.href : ''; } catch { return ''; } };

export function printableReport(result: ScreeningResult, tier: ScreeningTier, brand: string, id: string): string {
  const notices = result.items.map((item, index) => `<section><h2>${index + 1}. ${e(item.item)}</h2><p><strong>${labels[item.outcome]}</strong></p><p>GTIN: ${e(item.gtin || 'Not supplied')} · Model: ${e(item.model || 'Not supplied')}</p><p>${e(item.explanation)}${item.truncated ? ' Lookup truncated; additional notices may exist.' : ''}</p>${item.notices.map(notice => `<article><h3>${e(notice.title)}</h3><p>${e(notice.agency)} · ${e(notice.id)} · ${e(notice.published_on ?? 'Date unavailable')}</p>${notice.source_listing ? `<p><strong>The agency no longer lists this notice</strong> (last in its index ${e(notice.source_listing.last_listed_at.slice(0, 10))}). It may have been withdrawn or replaced; confirm with the agency before acting.</p>` : ''}<p><a href="${e(official(notice.url))}">Official notice and current remedy process</a></p><p>Matched on: ${e(notice.matched_on.map(on => `${on.kind}: ${on.value}`).join('; '))}</p><p>Published remedy: ${e(notice.remedy.classes.join(', ') || 'Not classified')}. ${e(notice.remedy.text ?? 'Confirm details with the official source.')}</p><p class="small">Source: ${e(notice.provenance.source)}. Parser: ${e(notice.provenance.parser_version)}. Evidence SHA-256: ${e(notice.provenance.raw_sha256)}. Last seen: ${e(notice.provenance.last_seen_at)}.</p></article>`).join('')}<p class="worksheet">Remedy review: ☐ Identity confirmed ☐ Eligibility checked with official source ☐ Official process started ☐ Resolved<br>Owner / date / notes: __________________________________________________</p></section>`).join('');
  return `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><title>Screening report ${e(id)}</title><style>body{font:16px/1.6 system-ui,sans-serif;color:#172b36;max-width:900px;margin:40px auto;padding:20px}h1{font-size:32px}section{border-top:2px solid #d5e0e4;padding:24px 0;break-inside:avoid}article{border-left:3px solid #60848e;padding-left:18px;margin:20px 0}a{color:#135568}.small{font-size:12px;overflow-wrap:anywhere}pre{white-space:pre-wrap}.worksheet{border:1px solid #bdcdd2;padding:16px}@media print{body{margin:0;max-width:none}a{color:inherit}}</style><header><p>${tier === 'branded' && brand ? e(brand) + ' · ' : ''}Prepared with Data Foundry</p><h1>Inventory screening report</h1><p>Checked ${e(result.checked_at)} · ${result.items.length} items</p><p class="small">Report ${e(id)}. This snapshot does not update automatically. Print this document to save a PDF.</p></header><p>${e(result.note)}</p><p>${e(result.coverage_note)}</p><details open><summary>Source coverage at check time</summary><pre class="small">${e(JSON.stringify(result.coverage, null, 2))}</pre></details>${notices}<footer><p>Sources: U.S. Consumer Product Safety Commission; Health Canada. Contains information licensed under the Open Government Licence – Canada. Structured by Data Foundry; not affiliated with or endorsed by CPSC, Health Canada or the Government of Canada.</p></footer></html>`;
}

/** Public guide contains no account or inventory data; the working screen stays noindex. */
export function screeningLandingPage(ctx: PageContext, sales: boolean): string {
  return layout(ctx, 'Inventory recall check for resellers and inventory teams — Data Foundry', 'Check up to 50 product rows against indexed CPSC and Health Canada recall identifiers. Review findings free, then optionally buy a dated CSV and printable report.', `
<p class="eyebrow">For resellers, buyers and inventory teams</p><h1>Check inventory for recalls before the next handoff.</h1>
<p class="lede">Turn a CSV of product labels, barcodes and model numbers into a dated review of matching consumer-product recall notices, with links to official evidence.</p>
<div class="actions"><a class="button" href="/screening">Check your inventory free</a><a href="/product-recalls">Inspect coverage and sources</a></div>
<h2>What you receive</h2><p>Every returned finding is visible in the free preview. Each row distinguishes a matched notice, a possible match needing review, no match within coverage, or insufficient information. Review source notices and remedy instructions before taking action.</p>
<div class="grid"><div class="card"><h2>Standard report · $29 once</h2><p>For an internal purchasing or inventory record: download CSV, printable output and a remedy review worksheet. Includes evidence references, coverage at check time and one year of access to the dated snapshot.</p></div><div class="card"><h2>Branded report · $49 once</h2><p>For a client or team handoff: add your business name to the printable report. Source attribution, findings and uncertainty remain visible.</p></div></div>
<p>${sales ? 'Reports are optional one-time purchases through Stripe.' : 'Report purchases are currently paused; free previews remain available with an existing direct key.'} No paid subscription is required for reports, and they do not renew automatically. Rechecking creates a new preview and a separate optional purchase.</p>
<h2>Prepare a useful check</h2><ol><li>Get a free Evaluate key from <a href="/#pricing">API access</a>, or use your existing direct key. No card is needed for Evaluate.</li><li>Open <a href="/screening">Batch screening</a> and upload or paste a CSV with <code>item,gtin,model</code> columns. Use product labels only, without personal information. Keep barcodes as text so leading zeros survive.</li><li>Check up to 50 rows / 64 KiB. Each preview uses one direct API request; at most five previews per rolling 24 hours. Exact identifier coverage matters more than the product name.</li><li>Review all findings and the official notices. Buy a report only when the downloadable record is useful. Store your key securely and re-enter it after checkout to reopen the saved report.</li></ol>
<h2>Understand the coverage</h2><p>${e(COVERAGE_NOTE)}</p><p>${e(SCREENING_NOTE)}</p><p>A name-only description cannot establish an exact match. Missing identifiers and incomplete history can leave an item unresolved. A report is a dated snapshot, not automatic monitoring, safety certification or proof of remedy eligibility. Follow the current official notice and manufacturer process.</p>
<h2>Privacy and saved reports</h2><p>Your inventory stays in your private Data Foundry account; inventory contents are not sent to Stripe. Free previews expire after seven days. Purchased snapshots are retained for one year. You can delete saved inventory from the workspace; payment references remain for accounting. Read the <a href="/privacy">privacy policy</a> and <a href="/terms">purchase terms</a>.</p>
<h2>Need recurring checks in software?</h2><p>Use the <a href="/docs#cross-dataset-lookup">recall lookup API</a> for integrations. Direct paid API plans start at $49/month, with hard request limits and no overage charges. Report purchases and API subscriptions are separate.</p>
<p><a class="button" href="/screening">Preview your inventory</a></p>`, { path: '/inventory-recall-check' });
}

const SCREENING_STYLES = `<style>.screen-grid{display:grid;grid-template-columns:1.1fr .9fr;gap:32px}.screen-panel{min-width:0;padding:26px;border:1px solid var(--line);border-radius:16px;background:var(--card)}.screen-panel input,.screen-panel textarea,.screen-panel select{box-sizing:border-box;width:100%;padding:12px;border:1px solid #899ba6;border-radius:7px;font:inherit;background:var(--bg);color:var(--fg);margin:8px 0 18px}.screen-panel label{font-weight:650}.screen-panel textarea{font:14px/1.6 monospace;resize:vertical;margin-bottom:0}.screen-welcome{margin-top:24px}.screen-welcome h2{margin:0}.screen-welcome .actions{margin-top:12px}.screen-results article{padding:20px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere}.screen-results h3{margin-top:0}.screen-results a{overflow-wrap:anywhere}.screen-kicker{letter-spacing:.1em;text-transform:uppercase;font-size:12px}.screen-price{font-size:34px;font-weight:750}.screen-results details{padding:12px 0}.screen-results pre{white-space:pre-wrap;overflow-wrap:anywhere}.screen-status{min-height:1.6em;margin:18px 0}@media(max-width:760px){.screen-grid{grid-template-columns:1fr}.screen-panel{padding:18px}}</style>`;

const INVENTORY_FIELDS = `<label for="screen-file">Inventory CSV (optional file upload)</label>
<input id="screen-file" type="file" accept=".csv,text/csv" aria-describedby="screen-csv-note">
<label for="screen-csv">Or paste your CSV</label>
<textarea id="screen-csv" rows="5" autocomplete="off" spellcheck="false" aria-describedby="screen-csv-note" placeholder="item,gtin,model&#10;Warehouse heater,089301008588,DXH70CFAVX"></textarea>
<p id="screen-csv-note" class="small">Use <code>item,gtin,model</code> as your header. Keep leading zeros in barcodes. Include product labels only, with no personal information. Maximum 50 rows / 64 KiB.</p>`;

const SCREENING_RESULTS = `<p id="screen-status" class="screen-status" role="status" aria-live="polite"></p><div id="screen-history"></div><section id="screen-result" class="screen-results" aria-label="Screening results"></section>`;

/** The key stays in the single on-page display. No billing or download controls here. */
export function welcomePreview(): string {
  return `${SCREENING_STYLES}
<section class="screen-panel screen-welcome" aria-labelledby="welcome-preview">
<h2 id="welcome-preview">Try a free recall check</h2>
<p>Save your key first. This tab can use it to check U.S. and Canadian consumer product notices. Each preview uses one request. You can run five previews per rolling 24 hours. Previews expire after seven days.</p>
<form id="screen-form" data-welcome hidden>
${INVENTORY_FIELDS}
<div class="actions"><button type="submit" value="preview">Preview screening</button><button type="button" class="secondary" id="screen-sample">Load two sample rows</button></div>
</form>
<noscript>Enable JavaScript to run a preview.</noscript>
${SCREENING_RESULTS}
<details><summary>What this check covers</summary><p>${e(COVERAGE_NOTE)}</p><p>${e(SCREENING_NOTE)}</p></details>
</section><script src="/assets/screening.js" defer></script>`;
}

export function screeningPage(ctx: PageContext, available: boolean, sales: boolean): string {
  return layout(ctx, 'Batch screening — Data Foundry', 'Screen a product inventory against consumer-product recall notices, review source evidence and buy a dated report.', `
${SCREENING_STYLES}
<p class="eyebrow">For resellers, buyers and inventory teams</p><h1>Your inventory.<br>A documented recall check.</h1><p class="lede">Upload up to 50 product rows. Review every returned concern and its official source for free. Buying a report is optional.</p>
<div class="screen-grid"><section class="screen-panel"><p class="screen-kicker">01 / Prepare your check</p><h2>Start with a free preview</h2><p>Use a direct Data Foundry key, including Evaluate. Each preview uses one request, with a limit of five previews per rolling 24 hours.</p><p><a href="/#pricing">Get a free Evaluate key</a> · <a href="/account#recover-key">Lost or missing key?</a> · <a href="/account">Usage and billing</a></p>
${!available ? '<p role="status">Consumer-product coverage is currently unavailable. You can still list or delete saved reports.</p>' : ''}
<form id="screen-form" hidden><label for="screen-key">Your direct API key</label><input id="screen-key" type="password" autocomplete="off" spellcheck="false" required aria-describedby="screen-key-note"><p id="screen-key-note" class="small">Kept only in this tab. Re-enter it after returning from checkout. It is never included in a URL or browser storage.</p>${INVENTORY_FIELDS}<label for="screen-tier">Optional report format (preview is free)</label><select id="screen-tier"><option value="standard">Batch report — $29 once</option><option value="branded">Branded report — $49 once</option></select><div id="brand-field" hidden><label for="screen-brand">Business name on the report (required)</label><input id="screen-brand" maxlength="80" autocomplete="organization"></div><div class="actions"><button type="submit" value="preview" ${available ? '' : 'disabled'}>Preview screening</button><button type="submit" value="history" class="secondary" formnovalidate>Open saved reports</button></div></form><noscript>Enable JavaScript to upload an inventory and review its findings.</noscript></section>
<aside class="screen-panel"><p class="screen-kicker">02 / Review first. Pay when useful.</p><h2>A record you can work with</h2><p class="screen-price">$29 <span class="small">per batch</span></p><p>A downloadable CSV, printable report, evidence references and remedy review worksheet. One year of access to the purchased snapshot.</p><hr><h3>Make it client-ready · $49</h3><p>Add your business name to the printable report. Agency attribution, evidence and coverage limits remain visible.</p><p><strong>One-time purchases.</strong> No new subscription or automatic renewal. ${sales ? 'Secure payment through Stripe.' : 'Purchases are not open yet; previews are available.'}</p><p class="small">Free previews are retained for seven days. Delete saved inventory at any time. Rechecking creates a new preview and a separate optional purchase.</p></aside></div>${SCREENING_RESULTS}<section><h2>What this check can establish</h2><p>${e(COVERAGE_NOTE)}</p><p>${e(SCREENING_NOTE)}</p><p>Results distinguish matched notices, possible matches needing review, no match within coverage, and insufficient information or unavailable coverage. The official remedy process comes first; no claims are filed on your behalf.</p></section><script src="/assets/screening.js" defer></script>`, { path: '/screening', noindex: true });
}

export const SCREENING_JS = `(() => {
  const form = document.getElementById('screen-form'), key = document.getElementById('screen-key'), csv = document.getElementById('screen-csv'), tier = document.getElementById('screen-tier'), brand = document.getElementById('screen-brand'), status = document.getElementById('screen-status'), result = document.getElementById('screen-result'), history = document.getElementById('screen-history');
  if (!form) return;
  const welcome = form.hasAttribute('data-welcome'), issued = document.getElementById('issued-key');
  if (welcome && !issued) return;
  form.hidden = false;
  let busy = false;
  window.addEventListener('pagehide', () => {
    form.reset();
    if (welcome) { issued.textContent = 'Key cleared when you left this page.'; form.hidden = true; }
    else { key.value = ''; brand.required = false; document.getElementById('brand-field').hidden = true; }
    csv.value = '';
    status.textContent = '';
    result.replaceChildren();
    history.replaceChildren();
  });
  if (welcome) document.getElementById('screen-sample').addEventListener('click', () => {
    if (csv.value.trim() && !window.confirm('Replace your current rows with the two samples?')) return;
    fileInput.value = '';
    csv.value = 'item,gtin,model\\nSample heater,089301008588,DXH70CFAVX\\nSample fan,,DEMOFAN42';
    status.textContent = 'Two illustrative rows loaded. Choose Preview screening to run the check.';
    csv.focus();
  });
  else tier.addEventListener('change', () => { document.getElementById('brand-field').hidden = tier.value !== 'branded'; brand.required = tier.value === 'branded'; });
  const fileInput = document.getElementById('screen-file');
  fileInput.addEventListener('change', async () => {
    const file = fileInput.files[0];
    if (!file) return;
    csv.value = '';
    if (file.size > 65536) { status.textContent = 'Choose a CSV no larger than 64 KiB.'; fileInput.value = ''; return; }
    try {
      const content = await file.text();
      if (fileInput.files[0] !== file) return;
      csv.value = content;
      status.textContent = 'CSV loaded. Review the rows before running your preview.';
    } catch { status.textContent = 'Unable to read the file. Try pasting your CSV.'; }
  });
  function el(tag, text, parent) { const node = document.createElement(tag); if (text) node.textContent = text; if (parent) parent.append(node); return node; }
  async function request(path, method = 'GET', data) { const token = (welcome ? issued.textContent : key.value).trim(); if (!token) throw new Error('Enter your direct Data Foundry key.'); const response = await fetch(path, { method, headers: { authorization: 'Bearer ' + token, ...(data ? {'content-type':'application/json'} : {}) }, ...(data ? {body:JSON.stringify(data)} : {}), cache:'no-store', credentials:'omit', redirect:'error' }); if (!response.ok) { const value = await response.json(); throw new Error(value.error && value.error.message || 'Request failed. Please retry.'); } return response; }
  async function work(action) { if (busy) return; busy = true; const states = Array.from(document.querySelectorAll('#screen-form button,#screen-result button,#screen-history button'), b => [b,b.disabled]); states.forEach(([b]) => b.disabled = true); status.textContent = 'Working…'; try { await action(); } catch(error) { status.textContent = error.message || 'Please try again.'; } finally { busy = false; states.forEach(([b,disabled]) => b.disabled = disabled); } }
  function button(text, parent, action) { const b = el('button', text, parent); b.type = 'button'; b.addEventListener('click', () => work(action)); return b; }
  async function load(id) { const data = await (await request('/screening/reports/' + encodeURIComponent(id))).json(); render(data); status.textContent = 'Saved preview loaded. This is a dated snapshot.'; }
  async function list(before) { if (!before) history.replaceChildren(); const data = await (await request('/screening/reports' + (before ? '?before=' + encodeURIComponent(before) : ''))).json(); if (!before) el('h2','Saved reports',history); data.reports.forEach(row => button(row.created_at.slice(0,10) + ' · ' + row.tier + ' · ' + (row.purchased ? 'purchased' : 'preview'), history, () => load(row.id))); if (data.next) button('Load older reports',history,async () => list(data.next)); status.textContent = data.reports.length ? 'Choose a saved report.' : 'No saved reports yet.'; }
  function render(data) { result.replaceChildren(); const report = data.result; el('h2', 'Screening preview · ' + report.items.length + ' items', result); el('p','Checked ' + report.checked_at,result); el('p',report.coverage_note,result); const coverage = el('details','',result); el('summary','Source coverage and freshness at check time',coverage); el('pre',JSON.stringify(report.coverage,null,2),coverage);
    const names = { matched_notice:'Matched notice', possible_match:'Possible match — review required', no_match_in_coverage:'No match within coverage', insufficient_information:'Insufficient information / unavailable coverage' };
    report.items.forEach(item => { const card = el('article','',result); el('h3',item.item,card); el('strong',names[item.outcome],card); el('p',item.explanation + (item.truncated ? ' Lookup truncated; additional notices may exist.' : ''),card); item.notices.forEach(notice => { el('h4',notice.title,card); if (notice.source_listing) el('strong','The agency no longer lists this notice (last in its index ' + String(notice.source_listing.last_listed_at).slice(0,10) + '). It may have been withdrawn or replaced; confirm with the agency before acting.',card); try { const url = new URL(notice.url); if (url.protocol === 'https:') { const a = el('a','Official notice and current remedy process',card); a.href = url.href; a.target = '_blank'; a.rel = 'noopener noreferrer'; } } catch {} el('p','Published remedy: ' + (notice.remedy.classes.join(', ') || 'Check official notice'),card); el('p','Matched on ' + notice.matched_on.map(value => value.kind + ': ' + value.value).join('; '),card); }); });
    el('p',report.note,result); el('p','Sources: CPSC and Health Canada. Contains information licensed under the Open Government Licence – Canada. Not affiliated with or endorsed by either agency.',result);
    const actions = el('div','',result); actions.className = 'actions';
    if (!welcome && data.sales_open) button('Buy ' + data.tier + ' report · $' + data.price_usd,actions,async () => { const checkout = await (await request('/screening/reports/' + data.id + '/checkout','POST')).json(); if (checkout.paid) { status.textContent = 'Payment verified. Your downloads are ready.'; return; } if (!checkout.url) throw new Error('Payment is not confirmed. Contact support if you were charged.'); const url = new URL(checkout.url); if (url.protocol !== 'https:' || url.hostname !== 'checkout.stripe.com' || url.username || url.password) throw new Error('Checkout could not be opened.'); key.value = ''; window.location.assign(url.href); });
    if (!welcome) ['csv','print'].forEach(format => button(format === 'csv' ? 'Download CSV' : 'Download printable report',actions,async () => { const response = await request('/screening/reports/' + data.id + '/' + format); const url = URL.createObjectURL(await response.blob()); const a = el('a','',document.body); a.href = url; a.download = 'data-foundry-' + data.id + (format === 'csv' ? '.csv' : '.html'); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url),1000); status.textContent = 'Report downloaded. Open the printable report and print to PDF if needed.'; }));
    if (!welcome) button('Use inventory for a new check',actions,async () => { const quote = value => '"' + value.replace(/"/g,'""') + '"'; csv.value = 'item,gtin,model\\n' + report.items.map(item => [item.item,item.gtin,item.model].map(quote).join(',')).join('\\n'); status.textContent = 'Inventory copied above. Choose Preview screening to run a new dated check.'; form.scrollIntoView({behavior:'smooth'}); });
    button('Delete saved inventory',actions,async () => { if (!window.confirm(welcome ? 'Delete this saved preview?' : 'Delete this inventory and report contents? Download anything you need first. This does not issue a refund.')) { status.textContent = 'Report kept.'; return; } await request('/screening/reports/' + data.id + '/delete','POST'); result.replaceChildren(); history.replaceChildren(); status.textContent = 'Saved inventory deleted.'; });
  }
  form.addEventListener('submit', event => {
    event.preventDefault();
    const action = event.submitter && event.submitter.value;
    work(async () => {
      if (!welcome && action === 'history') {
        const id = new URL(location.href).searchParams.get('report');
        if (id && /^[0-9a-f-]{36}$/.test(id)) { await load(id); window.history.replaceState(null,'','/screening'); }
        else await list();
        return;
      }
      if (!csv.value.trim()) { status.textContent = 'Upload or paste a CSV before running a preview.'; csv.focus(); return; }
      const input = welcome ? { csv:csv.value } : { csv:csv.value, tier:tier.value, brand:tier.value === 'branded' ? brand.value : '' };
      const data = await (await request('/screening/reports','POST',input)).json();
      if (welcome && form.hidden) return;
      render(data);
      status.textContent = 'Free preview ready. Review each finding below.';
    });
  });
  if (!welcome && new URL(location.href).searchParams.has('report')) status.textContent = 'Welcome back. Re-enter your key and choose Open saved reports to access your report. Payment is verified when you download.';
})();`;
