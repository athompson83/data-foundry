import { runInNewContext } from 'node:vm';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { findCustomerByKey, issueCheckoutKey, issueKey } from '../src/account.js';
import type { Env } from '../src/env.js';
import worker from '../src/index.js';
import { ingestRecords } from '../src/product-sync.js';
import { createTestBucket, createTestDatabase } from './d1-sqlite.js';
import { CPSC, HC } from './fixtures.js';

const origin = 'https://data.aroqon.com';
const path = origin + '/recalls/welcome';
const id = 'cs_test_sample';
const landing = path + '?session_id=' + id;
const keyPattern = /rcl_live_[A-Za-z0-9]{32}/g;
const submit = (source = origin) => new Request(path, {
  method: 'POST', headers: { origin: source }, body: new URLSearchParams({ session_id: id, plan: 'scale' }),
});

function setup() {
  const { db, sqlite } = createTestDatabase();
  const env: Env = {
    DB: db, RAW_ARTIFACTS: createTestBucket(), PRODUCT_RECALLS_OPEN: '1', SCREENING_SALES_OPEN: '1',
    SALES_OPEN: '1', STRIPE_SECRET_KEY: 'sk_test_fixture', STRIPE_PRICE_EVALUATE: 'price_free',
  };
  const subscription = { id: 'sub_test', customer: 'cus_test', status: 'active', items: { data: [{ price: { id: 'price_free' } }] } };
  const session = {
    id, status: 'complete', payment_status: 'no_payment_required', customer: subscription.customer,
    customer_details: { email: 'example@example.com' }, metadata: { product: 'recalls' }, subscription,
  };
  const stripe = vi.fn(async (url: string, init: RequestInit) => {
    if (init.method !== 'GET') throw new Error('Unexpected billing write');
    if (new URL(url).pathname === '/v1/checkout/sessions/' + id) return Response.json(session);
    if (new URL(url).pathname === '/v1/subscriptions') return Response.json({ data: [subscription] });
    throw new Error('Unexpected billing request');
  });
  vi.stubGlobal('fetch', stripe);
  const visit = (req: string | Request = landing) => worker.fetch(typeof req === 'string' ? new Request(req) : req, env);
  const keys = () => sqlite.prepare('SELECT count(*) AS n FROM api_key').get()?.['n'];
  return { env, sqlite, session, subscription, stripe, visit, keys };
}

afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

describe('Checkout return and missing keys', () => {
  it('allows repeat visits and prefetches without writing anything, then previews two rows on Evaluate', async () => {
    const { env, sqlite, visit, keys, stripe } = setup();
    for (const method of ['HEAD', 'GET', 'GET']) {
      const response = await visit(new Request(landing, { method }));
      expect(response.status).toBe(200);
      expect(response.headers.get('cache-control')).toBe('private, no-store');
      expect(response.headers.get('referrer-policy')).toBe('origin');
      const body = await response.text();
      if (method === 'GET') {
        expect(body).toContain('method="post" action="/recalls/welcome"');
        expect(body).toContain('Show my API key');
        expect(body).not.toContain('example@example.com');
        expect(body).not.toMatch(keyPattern);
      }
    }
    expect(keys()).toBe(0);
    expect(sqlite.prepare('SELECT count(*) AS n FROM customer').get()?.['n']).toBe(0);

    const issued = await visit(submit());
    expect(issued.status).toBe(200);
    expect(issued.headers.get('cache-control')).toBe('private, no-store');
    expect(issued.headers.get('referrer-policy')).toBe('no-referrer');
    expect(issued.headers.get('content-security-policy')).toContain("connect-src 'self'");
    const html = await issued.text();
    expect(html).not.toContain(id);
    expect(html).toContain('Load two sample rows');
    expect(html).toContain('Copy key');
    expect(html).not.toMatch(/(?:href|src|action)="[^"]*rcl_live_|id="screen-tier"|\$29|\$49|\/recalls\/checkout/);
    const matches = html.match(keyPattern);
    expect(matches).toHaveLength(1);
    const key = matches![0]!;
    expect(await findCustomerByKey(env.DB, key)).toMatchObject({ plan: 'evaluate', status: 'active' });

    const now = new Date().toISOString();
    await ingestRecords(env, 'CPSC', [CPSC], 'full', now);
    await ingestRecords(env, 'HC', [HC], 'full', now);
    for (const source of ['CPSC', 'HC']) {
      sqlite.prepare("INSERT INTO sync_run (category, window_from, window_to, started_at, finished_at, status) VALUES (?, 'full', 'full', ?, ?, 'SUCCEEDED')").run('product:' + source, now, now);
    }
    const response = await visit(new Request(origin + '/screening/reports', {
      method: 'POST', headers: { authorization: 'Bearer ' + key, 'content-type': 'application/json' },
      body: JSON.stringify({ csv: 'item,gtin,model\nSample heater,089301008588,DXH70CFAVX\nSample fan,,DEMOFAN42' }),
    }));
    expect(response.status).toBe(201);
    const { result } = await response.json() as { result: { items: { outcome: string }[] } };
    expect(result.items.map(row => row.outcome)).toEqual(['matched_notice', 'no_match_in_coverage']);
    expect(sqlite.prepare('SELECT requests FROM usage_month').get()?.['requests']).toBe(1);
    expect(sqlite.prepare('SELECT paid_at, checkout_session_id FROM screening_report').get()).toEqual({ paid_at: null, checkout_session_id: null });
    expect(stripe.mock.calls.every(([, init]) => init.method === 'GET')).toBe(true);

    for (const retry of [landing, submit()]) {
      const repeated = await visit(retry);
      expect(repeated.status).toBe(409);
      const recovery = await repeated.text();
      expect(recovery).toContain('Request replacement by email');
      expect(recovery).not.toMatch(/choose a paid plan|rotate-key|example@example.com|cs_test_|rcl_live_/);
    }
    expect(keys()).toBe(1);
    expect(await findCustomerByKey(env.DB, key)).not.toBeNull();
  });

  it('only one of two simultaneous claims can receive a key', async () => {
    const { visit, keys } = setup();
    const responses = await Promise.all([visit(submit()), visit(submit())]);
    expect(responses.map(r => r.status).sort()).toEqual([200, 409]);
    expect(keys()).toBe(1);
  });

  it('will not issue from a stale link after a support replacement or a revocation', async () => {
    const { visit, env, sqlite, keys } = setup();
    sqlite.exec("INSERT INTO customer (id, stripe_customer_id, plan, status, created_at, updated_at) VALUES ('c', 'cus_test', 'evaluate', 'active', 'now', 'now')");
    await issueKey(env.DB, 'c', null);
    expect(await issueCheckoutKey(env.DB, 'c', id)).toBeNull();
    expect((await visit(submit())).status).toBe(409);
    sqlite.exec("UPDATE api_key SET revoked_at = 'now'");
    expect((await visit(submit())).status).toBe(409);
    expect(keys()).toBe(1);
  });

  it('blocks cross-origin, missing and invalid claims before contacting Stripe', async () => {
    const { visit, stripe, keys } = setup();
    expect((await visit(submit('https://other.example'))).status).toBe(403);
    expect((await visit(new Request(landing, { method: 'POST', headers: { origin } }))).status).toBe(400);
    expect((await visit(new Request(landing, { method: 'PUT' }))).status).toBe(405);
    for (const link of [path, path + '?session_id=invalid']) {
      const response = await visit(link);
      expect(response.status).toBe(400);
      expect(await response.text()).toContain('from the email address you used at checkout');
    }
    expect(stripe).not.toHaveBeenCalled();
    expect(keys()).toBe(0);
  });

  it('rejects unsettled, wrong-product, inactive and email-less free claims', async () => {
    const { visit, keys, subscription, session } = setup();
    session.payment_status = 'unpaid';
    expect((await visit(submit())).status).toBe(402);
    session.payment_status = 'no_payment_required';
    session.metadata.product = 'screening';
    expect((await visit(submit())).status).toBe(400);
    session.metadata.product = 'recalls';
    subscription.status = 'canceled';
    expect((await visit(submit())).status).toBe(403);
    subscription.status = 'active';
    session.customer_details.email = '  ';
    expect((await visit(submit())).status).toBe(400);
    expect(keys()).toBe(0);
  });

  it('redacts provider errors, distinguishes a temporary failure and permits a retry', async () => {
    const { visit, stripe, keys } = setup();
    const log = vi.spyOn(console, 'error').mockImplementation(() => {});
    stripe.mockResolvedValueOnce(Response.json({ error: { message: 'Unavailable ' + id } }, { status: 503 }));
    const failed = await visit(submit());
    expect(failed.status).toBe(503);
    expect(await failed.text()).not.toContain(id);
    expect(JSON.stringify(log.mock.calls)).not.toContain(id);
    expect(keys()).toBe(0);
    expect((await visit(submit())).status).toBe(200);
  });

  it('links recovery from pricing and screening without requiring a key, and honors product withdrawal', async () => {
    const { visit, env } = setup();
    vi.stubGlobal('caches', { default: { match: async () => undefined, put: async () => {} } });
    for (const page of ['/', '/screening']) expect(await (await visit(origin + page)).text()).toContain('href="/account#recover-key"');
    const account = await (await visit(origin + '/account')).text();
    expect(account).toContain('id="recover-key"');
    expect(account).toContain('mailto:data@mail.proviciency.com?subject=Replace%20my%20key');
    expect(account).toContain('Never send your API key');
    const closed = await worker.fetch(submit(), { ...env, PRODUCT_RECALLS_KILL_SWITCH: '1' });
    expect(await closed.text()).not.toContain('id="screen-form"');
  });
});

describe('Key page controls', () => {
  it('blocks double-clicks while submitting and permits a retry on history navigation', async () => {
    const { visit } = setup();
    const script = await (await visit(origin + '/assets/welcome.js')).text();
    const events = new Map<string, (e?: unknown) => void>();
    const button = { disabled: false, textContent: 'Show my API key' };
    const on = (event: string, fn: () => void) => events.set(event, fn);
    const form = { querySelector: () => button, addEventListener: on };
    runInNewContext(script, { document: { getElementById: () => form }, window: { addEventListener: on } });
    const preventDefault = vi.fn();
    events.get('submit')!({ preventDefault });
    expect(button.disabled).toBe(true);
    events.get('submit')!({ preventDefault });
    expect(preventDefault).toHaveBeenCalledTimes(1);
    events.get('pageshow')!();
    expect(button.disabled).toBe(false);
  });

  it('falls back to manual selection if clipboard access fails and clears the secret on exit', async () => {
    const { visit } = setup();
    const script = await (await visit(origin + '/assets/welcome.js')).text();
    const events = new Map<string, () => void | Promise<void>>();
    const on = (event: string, fn: () => void) => events.set(event, fn);
    const key = { textContent: 'fixture-key' };
    const status = { textContent: '' };
    const button = { style: { display: 'none' }, addEventListener: on };
    const elements: Record<string, unknown> = { 'issued-key': key, 'copy-status': status, 'copy-key': button };
    const selectNodeContents = vi.fn();
    const writeText = vi.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error('no permission'));
    runInNewContext(script, {
      document: { getElementById: (id: string) => elements[id], createRange: () => ({ selectNodeContents }) },
      window: { addEventListener: on, getSelection: () => ({ removeAllRanges() {}, addRange() {} }) },
      navigator: { clipboard: { writeText } },
    });
    await events.get('click')!();
    expect(writeText).toHaveBeenCalledWith('fixture-key');
    expect(status.textContent).toContain('Copied');
    await events.get('click')!();
    expect(selectNodeContents).toHaveBeenCalledWith(key);
    expect(status.textContent).toContain('manually');
    events.get('pagehide')!();
    expect(key.textContent).not.toContain('fixture-key');
    expect(button.style.display).toBe('none');
  });
});
