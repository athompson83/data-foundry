/**
 * Data Foundry Recall Intelligence Worker (ADR-0015).
 *
 *   data.aroqon.com      human pages, checkout, Stripe webhook
 *   api.data.aroqon.com  /v1 machine API
 *
 * One Worker, one D1 database, one R2 evidence prefix. The Cron trigger keeps
 * the dataset current from openFDA.
 */

import { ACCEPTANCE_FIXTURE_ID, acceptanceLeaseExpired, consumeRequest, currentUsage, findCustomerByKey, isPlanId, issueCheckoutKey, planForPriceId, PLANS, replaceKey, presentedKey, usageReset, type AuthenticatedCustomer } from './account.js';
import { BadRequest, getRecall, lookupCode, recallCoverageStats, searchRecalls, stats } from './api.js';
import { accountPage, ACCOUNT_JS } from './account-page.js';
import { screeningLandingPage, screeningPage, welcomePreview, SCREENING_JS } from './screening-page.js';
import { screeningRoutes, expireScreeningReports } from './screening-routes.js';
import { screeningSalesOpen } from './screening-payment.js';
import type { Env } from './env.js';
import { openApiDocument } from './openapi.js';
import { datasetCatalog, lookupAcrossDatasets, parseLookupQuery, type LookupQuery } from './portfolio-api.js';
import { claimPage, layout, recoveryHelp, WELCOME_JS, docsPage, messagePage, privacyPage, termsPage, welcomePage, type PageContext } from './pages.js';
import { DATASETS, isPublished, publishedDatasets, salesOpen, type DatasetEntry, type DatasetKey } from './catalog.js';
import { datasetPage, homePage, SITE_JS, type Coverage } from './site.js';
import { createCheckoutSession, createPortalSession, currentSubscription, customerStatusFor, handleStripeWebhook, retrieveCheckoutSession, StripeError, upsertCustomerFromSubscription } from './stripe.js';
import { scheduledSync, syncWindow } from './sync.js';
import { getProductRecall, lookupProductCode, PRODUCT_ID, productCoverageStats, productStats, searchProductRecalls } from './product-api.js';
import { FIRST_PRODUCT_YEAR, PRODUCT_BROWSE_PAGE_SIZE, PRODUCT_INDEXNOW_FEED, PRODUCT_BROWSE_PATTERN, PRODUCT_PAGE_PATTERN, PRODUCT_SITEMAP_PAGE_SIZE, PRODUCT_SITEMAP_PATTERN, productBrowseIndex, productBrowsePage, productIndexableStats, productNoticePage, productSitemap } from './product-pages.js';
import { scheduledProductSync } from './product-sync.js';
import { createIngestCredential, extractedServed, handleIntake, IntakeRefused, productsServed, restoreExtractions, revokeIngestCredential, withdrawExtractions } from './intake.js';
import { logMarketplaceRejection, logMarketplaceRequest, marketplaceEnabled, resolveChannel, type MarketplacePrincipal } from './marketplace.js';
import { BROWSE_PATTERN, EDGE_TTL_SECONDS, RECALL_API_PATTERN, RECALL_PAGE_PATTERN, SITEMAP_PATTERN, browseCount, browseInRange, browseIndex, browsePage, indexableCount, shardInRange, llmsFullTxt, llmsTxt, pagesSitemap, FDA_INDEXNOW_FEED, lastRunKey, pingChanged, recallPage, recordIndexNowRun, recallSitemap, robotsTxt, sitemapIndex, type PresentedRecall } from './seo.js';
import { RECALL_CATEGORIES, type RecallCategory } from '@data-foundry/recall-structuring';

/** The Workers edge cache, declared locally like the other bindings. */
interface EdgeCache {
  match(request: Request): Promise<Response | undefined>;
  put(request: Request, response: Response): Promise<void>;
}

/** Every IndexNow feed, by the name /admin/indexnow-status reports it under. */
const INDEXNOW_FEEDS = { recalls: FDA_INDEXNOW_FEED, 'product-recalls': PRODUCT_INDEXNOW_FEED } as const;

export { extractedServed, productsServed };

function context(env: Env): PageContext {
  return {
    publicOrigin: env.PUBLIC_ORIGIN ?? 'https://data.aroqon.com',
    apiOrigin: env.API_ORIGIN ?? 'https://api.data.aroqon.com',
    supportEmail: env.SUPPORT_EMAIL ?? 'data@mail.proviciency.com',
  };
}

/**
 * Output that depends on a dataset gate (llms files, the pages sitemap, docs, OpenAPI) is sent
 * `no-cache`, so withdrawing a dataset takes effect for every client on its next request.
 * It is rendered from strings, without a database read.
 */
const GATED = 'no-cache';

const SECURITY_HEADERS: Record<string, string> = {
  'x-content-type-options': 'nosniff',
  'referrer-policy': 'strict-origin-when-cross-origin',
  'strict-transport-security': 'max-age=31536000; includeSubDomains',
};

const PAGE_CSP = "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src 'self' data:; form-action 'self' https://checkout.stripe.com; base-uri 'none'; frame-ancestors 'none'";

function html(body: string, status = 200, extra: Record<string, string> = {}): Response {
  return new Response(body, {
    status,
    headers: {
      'content-type': 'text/html; charset=utf-8',
      'content-security-policy': PAGE_CSP,
      ...SECURITY_HEADERS,
      ...extra,
    },
  });
}

function json(body: unknown, status = 200, extra: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json; charset=utf-8', 'access-control-allow-origin': '*', ...SECURITY_HEADERS, ...extra },
  });
}

function apiError(status: number, code: string, message: string, extra: Record<string, string> = {}): Response {
  return json({ error: { code, message } }, status, extra);
}

async function authenticate(env: Env, request: Request): Promise<AuthenticatedCustomer | Response> {
  const key = presentedKey(request);
  if (!key) return apiError(401, 'missing_key', 'Send your key as "Authorization: Bearer rcl_live_…". Get one at https://data.aroqon.com/#pricing', { 'www-authenticate': 'Bearer' });
  const customer = await findCustomerByKey(env.DB, key);
  if (!customer) return apiError(401, 'invalid_key', 'Unknown or revoked API key.', { 'www-authenticate': 'Bearer' });
  if (customer.status !== 'active' && customer.status !== 'past_due') return apiError(403, 'subscription_inactive', 'This subscription is not active. Resubscribe at https://data.aroqon.com/#pricing');
  // Server-side bound on internal acceptance keys, independent of the run closing its fixture.
  if (acceptanceLeaseExpired(customer)) return apiError(403, 'acceptance_lease_expired', 'This internal acceptance key has expired.');
  return customer;
}

async function meteredApi(env: Env, request: Request, url: URL, marketplace: MarketplacePrincipal | null): Promise<Response> {
  const lookup = url.pathname === '/v1/lookup' ? parseLookupQuery(url.searchParams) : undefined;
  const products = url.pathname === '/v1/product-recalls' || url.pathname.startsWith('/v1/product-recalls/');
  if (lookup ? lookup.datasets.some((key) => !isPublished(env, key)) : products ? !productsServed(env) : env.SOURCE_KILL_SWITCH === '1') {
    return apiError(503, 'dataset_unavailable', 'A requested dataset is temporarily unavailable. Select an available subset explicitly with datasets; GET /v1/datasets lists current coverage.', { 'cache-control': 'private, no-store' });
  }
  // RapidAPI meters and bills this request; no Stripe customer or allowance is touched.
  if (marketplace) return serveData(env, url, { 'cache-control': 'private, no-store' }, 'rapidapi', lookup);
  const auth = await authenticate(env, request);
  if (auth instanceof Response) return auth;
  // Keep the ledger period and response reset in the same snapshot, even across midnight.
  const now = new Date();
  const count = await consumeRequest(env.DB, auth, now);
  const limit = PLANS[auth.plan].requests;
  const reset = usageReset(now);
  const quotaHeaders = {
    'x-ratelimit-limit': String(limit),
    'x-ratelimit-remaining': String(count === null ? 0 : Math.max(0, limit - count)),
    'x-ratelimit-reset': String(reset),
    'access-control-expose-headers': 'x-ratelimit-limit, x-ratelimit-remaining, x-ratelimit-reset, retry-after',
    'cache-control': 'private, no-store',
  };
  if (count === null) {
    return apiError(429, 'allowance_exhausted', `Your ${PLANS[auth.plan].name} allowance of ${limit} requests this month is used. It resets at ${new Date(reset * 1000).toISOString()}. Check usage with GET /v1/account; manage your plan via POST /v1/account/billing-portal.`, {
      ...quotaHeaders,
      'retry-after': String(Math.max(1, Math.ceil(reset - now.getTime() / 1000))),
    });
  }
  return serveData(env, url, quotaHeaders, 'direct', lookup);
}

/** The data endpoints, after the request's channel has authorised (and, if direct, metered) it. */
async function serveData(env: Env, url: URL, headers: Record<string, string>, channel: 'direct' | 'rapidapi', lookup?: LookupQuery): Promise<Response> {
  if (lookup) return json(await lookupAcrossDatasets(env, lookup, channel), 200, headers);
  const includeRaw = url.searchParams.get('include') === 'raw';
  const extracted = extractedServed(env, channel);

  if (url.pathname === '/v1/product-recalls') return json(await searchProductRecalls(env.DB, env.RAW_ARTIFACTS, url.searchParams, extracted), 200, headers);
  if (url.pathname === '/v1/product-recalls/lookup') {
    const code = url.searchParams.get('code');
    if (!code) throw new BadRequest('code is required');
    return json(await lookupProductCode(env.DB, env.RAW_ARTIFACTS, code, includeRaw, extracted), 200, headers);
  }
  const product = /^\/v1\/product-recalls\/([^/]+)$/.exec(url.pathname);
  if (product) {
    // Ids are ASCII letters, digits and hyphens, so the raw segment is matched as is: a malformed
    // percent escape ("%", "%ZZ") is simply not an id, never a decode error.
    const id = (product[1] as string).toLowerCase();
    const found = PRODUCT_ID.test(id) ? await getProductRecall(env.DB, env.RAW_ARTIFACTS, id, includeRaw, extracted) : null;
    return found ? json(found, 200, headers) : apiError(404, 'not_found', 'No notice with that id. Ids look like cpsc-25203 or hc-77184.', headers);
  }
  if (url.pathname === '/v1/recalls') return json(await searchRecalls(env.DB, env.RAW_ARTIFACTS, url.searchParams), 200, headers);
  if (url.pathname === '/v1/recalls/lookup') {
    const code = url.searchParams.get('code');
    if (!code) throw new BadRequest('code is required');
    return json(await lookupCode(env.DB, env.RAW_ARTIFACTS, code, includeRaw), 200, headers);
  }
  const match = RECALL_API_PATTERN.exec(url.pathname);
  if (match) {
    const found = await getRecall(env.DB, env.RAW_ARTIFACTS, match[1] as string, includeRaw);
    return found ? json(found, 200, headers) : apiError(404, 'not_found', 'No recall with that number.', headers);
  }
  return apiError(404, 'not_found', 'Unknown endpoint. See https://data.aroqon.com/docs');
}

async function accountApi(env: Env, request: Request, url: URL): Promise<Response> {
  const auth = await authenticate(env, request);
  if (auth instanceof Response) {
    // A canceled customer may still open the billing portal to resubscribe.
    if (url.pathname !== '/v1/account/billing-portal' || auth.status !== 403) return auth;
    const key = presentedKey(request);
    const customer = key ? await findCustomerByKey(env.DB, key) : null;
    // Internal acceptance fixtures (expired lease, closed fixture) never reach Stripe.
    if (!customer?.stripeCustomerId || ACCEPTANCE_FIXTURE_ID.test(customer.stripeCustomerId)) return auth;
    return json({ url: await createPortalSession(env, customer.stripeCustomerId) }, 200, { 'cache-control': 'private, no-store' });
  }
  if (url.pathname === '/v1/account' && request.method === 'GET') {
    const used = await currentUsage(env.DB, auth.customerId);
    const plan = PLANS[auth.plan];
    return json({ plan: auth.plan, plan_name: plan.name, status: auth.status, month_requests: used, month_allowance: plan.requests, remaining: Math.max(0, plan.requests - used) }, 200, { 'cache-control': 'private, no-store' });
  }
  if (url.pathname === '/v1/account/rotate-key' && request.method === 'POST') {
    const key = await replaceKey(env.DB, auth.customerId, auth.keyId);
    return json({ api_key: key, note: 'The previous key is revoked. Store this one now; it is not shown again.' }, 200, { 'cache-control': 'no-store' });
  }
  if (url.pathname === '/v1/account/billing-portal' && request.method === 'POST') {
    if (!auth.stripeCustomerId) return apiError(409, 'no_billing_account', 'This key has no billing account.');
    return json({ url: await createPortalSession(env, auth.stripeCustomerId) }, 200, { 'cache-control': 'private, no-store' });
  }
  return apiError(405, 'method_not_allowed', 'Unsupported method for this endpoint.');
}

async function checkout(env: Env, request: Request): Promise<Response> {
  const form = await request.formData();
  const plan = form.get('plan');
  if (!isPlanId(plan)) return html(messagePage(context(env), 'Unknown plan', 'Please choose a plan from the pricing table.'), 400);
  if (env.SALES_OPEN !== '1') {
    const ctx = context(env);
    return html(messagePage(ctx, 'Opening shortly', `Sign-ups open in a few hours while the dataset finishes loading. Email <a href="mailto:${ctx.supportEmail}">${ctx.supportEmail}</a> to be notified.`), 503);
  }
  const session = await createCheckoutSession(env, plan);
  if (!session.url) throw new StripeError('Checkout session has no URL', 502);
  return Response.redirect(session.url, 303);
}

// Stripe returns the browser to a GET. Only an intentional same-origin form
// submission may consume the one-time key, even if a page is prefetched.
async function welcome(env: Env, request: Request, url: URL): Promise<Response> {
  const ctx = context(env);
  const respond = (body: string, status: number, headers: Record<string, string> = {}) => html(body, status, {
    'cache-control': 'private, no-store',
    'referrer-policy': 'no-referrer',
    'x-robots-tag': 'noindex, nofollow',
    ...headers,
  });
  const help = (title: string, note: string, status: number) => respond(
    layout(ctx, `${title} — Data Foundry`, title, `<h1>${title}</h1><p class="lede">${note}</p>${recoveryHelp(ctx)}`, { noindex: true }), status,
  );
  const invalid = () => help('Check your return link', 'Open the original return page from Stripe. If it’s unavailable, contact support from your checkout email.', 400);
  const issued = () => help('Key already issued', 'We can’t display the original key again. If you saved it, use it for <a href="/screening">free screening</a> or <a href="/account">check your usage</a>.', 409);
  const claiming = request.method === 'POST';
  if (!claiming && request.method !== 'GET' && request.method !== 'HEAD') {
    return respond('', 405, { allow: 'GET, HEAD, POST' });
  }
  let sessionId = url.searchParams.get('session_id');
  if (claiming) {
    if (url.origin !== new URL(ctx.publicOrigin).origin || request.headers.get('origin') !== url.origin) {
      return help('Return to Data Foundry', 'Use the button on the original Data Foundry return page.', 403);
    }
    if (request.headers.get('content-type')?.split(';')[0] !== 'application/x-www-form-urlencoded') return invalid();
    const value = await request.formData().then((form) => form.get('session_id')).catch(() => null);
    sessionId = typeof value === 'string' ? value : null;
  }
  if (!sessionId) return invalid();

  try {
    const session = await retrieveCheckoutSession(env, sessionId);
    if (session.id !== sessionId || (session.metadata?.['product'] && session.metadata['product'] !== 'recalls')) return invalid();
    if (session.status !== 'complete' || !['paid', 'no_payment_required'].includes(session.payment_status)) {
      return help('Awaiting checkout confirmation', 'If you finished checkout, wait a few seconds and refresh this page. No key was issued by this request.', 402);
    }
    const subscription = session.subscription;
    if (!session.customer || !subscription || typeof subscription === 'string') return invalid();
    const checkoutPlan = planForPriceId(env, subscription.items.data[0]?.price.id);
    if (!checkoutPlan) return invalid();

    // This also covers a customer helped by support before their original
    // checkout link was opened. Never mint another key from that old link.
    const existing = await env.DB.prepare(
      'SELECT 1 FROM api_key WHERE checkout_session_id = ? OR customer_id = (SELECT id FROM customer WHERE stripe_customer_id = ?) LIMIT 1',
    ).bind(session.id, session.customer).first();
    if (existing) return issued();
    if (!claiming) {
      // Send only the origin for the native form POST, never the return URL.
      return respond(claimPage(ctx, session.id, PLANS[checkoutPlan].name), 200, { 'referrer-policy': 'origin' });
    }
    const current = await currentSubscription(env, session.customer, { ...subscription, customer: session.customer });
    const plan = planForPriceId(env, current.items.data[0]?.price.id);
    if (!plan || current.customer !== session.customer || current.id !== subscription.id || customerStatusFor(current.status) !== 'active') {
      return help('Check your subscription', 'This checkout does not match an active subscription. Contact support before trying another checkout.', 403);
    }
    const email = session.customer_details?.email?.trim() || null;
    if (plan === 'evaluate' && !email) return help('Email required', 'We couldn’t confirm a checkout email for this free key. Contact support to finish setup.', 400);
    const customerId = await upsertCustomerFromSubscription(env.DB, env, current, email);
    if (!customerId) throw new StripeError('Unrecognised subscription', 502);
    const key = await issueCheckoutKey(env.DB, customerId, session.id);
    if (!key) return issued();
    return respond(welcomePage(ctx, key, PLANS[plan].name, productsServed(env) ? welcomePreview() : ''), 200, {
      'content-security-policy': `${PAGE_CSP}; connect-src 'self'`,
    });
  } catch (error) {
    // Provider errors can echo the private checkout URL or session identifier.
    if (error instanceof StripeError && [400, 404].includes(error.status)) return invalid();
    const status = error instanceof StripeError ? 503 : 500;
    console.error('key_claim_unavailable', status);
    return help('We couldn’t finish setup', 'Wait a moment and retry this page. If it still fails, contact support. You don’t need to pay again.', status);
  }
}

function isAuthorizedAdmin(env: Env, request: Request): boolean {
  const token = env.ADMIN_TOKEN;
  const presented = request.headers.get('authorization')?.replace(/^Bearer\s+/i, '') ?? '';
  if (!token || token.length < 32 || presented.length !== token.length) return false;
  let diff = 0;
  for (let index = 0; index < token.length; index += 1) diff |= token.charCodeAt(index) ^ presented.charCodeAt(index);
  return diff === 0;
}

/** The /v1/ API once the request's channel is decided: stats, account and metered data endpoints. */
async function v1Api(request: Request, env: Env, url: URL, ctx: PageContext, marketplace: MarketplacePrincipal | null): Promise<Response> {
  if (url.pathname === '/v1/datasets') {
    if (request.method !== 'GET') return apiError(405, 'method_not_allowed', 'GET only.');
    return json(datasetCatalog(env, ctx), 200, { 'cache-control': GATED });
  }
  // The kill switch withdraws every dataset-derived response, cached or not.
  if (env.SOURCE_KILL_SWITCH === '1' && url.pathname.startsWith('/v1/recalls')) return apiError(503, 'dataset_unavailable', 'The dataset is temporarily unavailable.');
  if (url.pathname === '/v1/recalls/stats') {
    const cache = (globalThis as unknown as { caches: { default: EdgeCache } }).caches.default;
    const cacheKey = new Request(`${ctx.apiOrigin}/v1/recalls/stats?version=${encodeURIComponent(env.CF_VERSION_METADATA?.id ?? 'local')}`);
    const cached = await cache.match(cacheKey);
    if (cached) return cached;
    const response = json(await stats(env.DB), 200, { 'cache-control': 'public, max-age=600' });
    await cache.put(cacheKey, response.clone());
    return response;
  }
  if (url.pathname === '/v1/product-recalls/stats') {
    if (!productsServed(env)) return apiError(503, 'dataset_unavailable', 'The dataset is temporarily unavailable.');
    const cache = (globalThis as unknown as { caches: { default: EdgeCache } }).caches.default;
    const cacheKey = new Request(`${ctx.apiOrigin}/v1/product-recalls/stats?version=${encodeURIComponent(env.CF_VERSION_METADATA?.id ?? 'local')}`);
    const hit = await cache.match(cacheKey);
    if (hit) return hit;
    const response = json(await productStats(env.DB), 200, { 'cache-control': 'public, max-age=600' });
    await cache.put(cacheKey, response.clone());
    return response;
  }
  if (url.pathname.startsWith('/v1/account')) {
    if (marketplace) return apiError(403, 'not_available_on_marketplace', 'Account endpoints belong to direct API keys. Manage a RapidAPI subscription on RapidAPI.');
    return accountApi(env, request, url);
  }
  if (url.pathname === '/v1/intake/product-recalls/identifiers') {
    // Ingestion credentials only (ADR-0017): not a marketplace route, a customer key or the admin token, and it never reads data.
    if (marketplace) return apiError(403, 'not_available_on_marketplace', 'The intake accepts Data Foundry ingestion credentials only.');
    if (request.method !== 'POST') return apiError(405, 'method_not_allowed', 'POST only.');
    try {
      const result = await handleIntake(env, request);
      return json(result.body, result.status, { 'cache-control': 'no-store' });
    } catch (error) {
      if (error instanceof IntakeRefused) return apiError(error.status, error.code, error.message, { 'cache-control': 'no-store' });
      throw error;
    }
  }
  if (request.method !== 'GET') return apiError(405, 'method_not_allowed', 'Data endpoints accept GET only.');
  return meteredApi(env, request, url, marketplace);
}

async function route(request: Request, env: Env): Promise<Response> {
  const url = new URL(request.url);
  const ctx = context(env);
  const apiHost = new URL(ctx.apiOrigin).host;
  const isApiHost = url.host === apiHost;

  if (request.method === 'OPTIONS') {
    return new Response(null, { status: 204, headers: { 'access-control-allow-origin': '*', 'access-control-allow-methods': 'GET, POST, OPTIONS', 'access-control-allow-headers': 'authorization, x-api-key, content-type', 'access-control-max-age': '86400' } });
  }

  if (url.pathname.startsWith('/v1/')) {
    if (!isApiHost && url.host.endsWith('aroqon.com')) return Response.redirect(`${ctx.apiOrigin}${url.pathname}${url.search}`, 308);
    // Marketplace-shaped requests are decided before anything else and never fall through to direct keys.
    const channel = await resolveChannel(env, request);
    if (channel.channel === 'rejected') {
      await logMarketplaceRejection(request, url.pathname, channel.status, channel.code);
      return apiError(channel.status, channel.code, channel.message);
    }
    const marketplace = channel.channel === 'rapidapi' ? channel : null;
    if (!marketplace) return v1Api(request, env, url, ctx, null);
    // Every marketplace response is logged once, whatever answered it (stats cache hits and
    // errors included), so the log reconciles with what RapidAPI meters and bills.
    let status = 500;
    try {
      const response = await v1Api(request, env, url, ctx, marketplace);
      status = response.status;
      return response;
    } catch (error) {
      if (error instanceof BadRequest) status = 400;
      throw error;
    } finally {
      await logMarketplaceRequest(marketplace, url.pathname, status);
    }
  }
  if (!isApiHost && url.pathname.startsWith('/screening/reports')) return screeningRoutes(request, env);
  if (url.pathname === '/openapi.json') {
    const marketplace = url.searchParams.get('channel') === 'rapidapi';
    return json(openApiDocument(ctx, { fda: env.SOURCE_KILL_SWITCH !== '1', products: productsServed(env), marketplace }), 200, { 'cache-control': GATED });
  }

  if (url.pathname === '/admin/sync' && request.method === 'POST') {
    if (!isAuthorizedAdmin(env, request)) return apiError(404, 'not_found', 'Not found.');
    const category = url.searchParams.get('category') as RecallCategory | null;
    const from = url.searchParams.get('from');
    const to = url.searchParams.get('to');
    if (!category || !RECALL_CATEGORIES.includes(category) || !from || !to) throw new BadRequest('category, from and to are required');
    return json(await syncWindow(env, category, from, to));
  }

  if (url.pathname === '/admin/reissue-key' && request.method === 'POST') {
    // Lost-key recovery (docs/owner-actions/recalls-operations.md): an operator
    // who has verified the requester against the Stripe customer's email
    // revokes every key and issues one new key for that customer.
    if (!isAuthorizedAdmin(env, request)) return apiError(404, 'not_found', 'Not found.');
    const stripeCustomerId = url.searchParams.get('stripe_customer_id') ?? '';
    const customer = await env.DB.prepare('SELECT id, email, plan, status FROM customer WHERE stripe_customer_id = ?').bind(stripeCustomerId).first<{ id: string; email: string | null; plan: string; status: string }>();
    if (!customer) return apiError(404, 'not_found', 'No customer with that Stripe id.');
    const key = await replaceKey(env.DB, customer.id, null);
    return json({ api_key: key, email: customer.email, plan: customer.plan, status: customer.status }, 200, { 'cache-control': 'no-store' });
  }

  if (url.pathname === '/admin/ingest-credentials' && request.method === 'POST') {
    // Mint one ingestion-scoped credential (ADR-0017). The token is shown once; only its SHA-256 is stored.
    if (!isAuthorizedAdmin(env, request)) return apiError(404, 'not_found', 'Not found.');
    const sources = (url.searchParams.get('sources') ?? '').split(',').map((value) => value.trim()).filter(Boolean);
    return json(await createIngestCredential(env.DB, url.searchParams.get('label') ?? '', sources, new Date().toISOString()), 200, { 'cache-control': 'no-store' });
  }

  if (url.pathname === '/admin/ingest-credentials/revoke' && request.method === 'POST') {
    if (!isAuthorizedAdmin(env, request)) return apiError(404, 'not_found', 'Not found.');
    return json({ revoked: await revokeIngestCredential(env.DB, url.searchParams.get('id') ?? '', new Date().toISOString()) });
  }

  if (url.pathname === '/admin/extractions/withdraw' && request.method === 'POST') {
    if (!isAuthorizedAdmin(env, request)) return apiError(404, 'not_found', 'Not found.');
    return json({ withdrawn: await withdrawExtractions(env.DB, url.searchParams.get('extractor_version') ?? '', url.searchParams.get('recall_id'), new Date().toISOString()) });
  }

  if (url.pathname === '/admin/extractions/restore' && request.method === 'POST') {
    // Reverses a withdrawal: the rows were kept, so they are served again (still only from publishable builds).
    if (!isAuthorizedAdmin(env, request)) return apiError(404, 'not_found', 'Not found.');
    try {
      return json({ restored: await restoreExtractions(env.DB, url.searchParams.get('extractor_version') ?? '', url.searchParams.get('recall_id')) });
    } catch (error) {
      if (error instanceof IntakeRefused) return apiError(error.status, error.code, error.message);
      throw error;
    }
  }

  if (url.pathname === '/admin/revoke-keys' && request.method === 'POST') {
    // Revokes every active key of one customer, leaving the customer row and its
    // usage history untouched. Used to end an acceptance run
    // (docs/owner-actions/recalls-operations.md) and for abuse response.
    if (!isAuthorizedAdmin(env, request)) return apiError(404, 'not_found', 'Not found.');
    const stripeCustomerId = url.searchParams.get('stripe_customer_id') ?? '';
    const customer = await env.DB.prepare('SELECT id FROM customer WHERE stripe_customer_id = ?').bind(stripeCustomerId).first<{ id: string }>();
    if (!customer) return apiError(404, 'not_found', 'No customer with that Stripe id.');
    const now = new Date().toISOString();
    await env.DB.prepare('UPDATE api_key SET revoked_at = ? WHERE customer_id = ? AND revoked_at IS NULL').bind(now, customer.id).run();
    const remaining = await env.DB.prepare('SELECT count(*) AS n FROM api_key WHERE customer_id = ? AND revoked_at IS NULL').bind(customer.id).first<{ n: number }>();
    return json({ revoked_at: now, active_keys: remaining?.n ?? 0 }, 200, { 'cache-control': 'no-store' });
  }

  if (url.pathname === '/admin/acceptance-fixture' && request.method === 'POST') {
    // Opens or closes the internal acceptance customer. Only internal fixtures qualify
    // (cus_acceptance_internal_YYYYMMDD with an .invalid email). Closing revokes every key
    // and suspends the fixture in one transaction. The Worker refuses keys of a suspended
    // customer, so a reissue that lands after the close is unusable, whatever its timing.
    if (!isAuthorizedAdmin(env, request)) return apiError(404, 'not_found', 'Not found.');
    const stripeCustomerId = url.searchParams.get('stripe_customer_id') ?? '';
    const state = url.searchParams.get('state');
    if (!ACCEPTANCE_FIXTURE_ID.test(stripeCustomerId) || (state !== 'open' && state !== 'closed')) throw new BadRequest('an internal acceptance stripe_customer_id and state=open|closed are required');
    const fixture = await env.DB.prepare("SELECT id FROM customer WHERE stripe_customer_id = ? AND email LIKE '%@aroqon.invalid'").bind(stripeCustomerId).first<{ id: string }>();
    if (!fixture) return apiError(404, 'not_found', 'No internal acceptance customer with that id.');
    const now = new Date().toISOString();
    if (state === 'open') {
      // Only a fixture holding no active key is opened, so opening never revives a stray key.
      await env.DB.prepare("UPDATE customer SET status = 'active', updated_at = ? WHERE id = ? AND NOT EXISTS (SELECT 1 FROM api_key WHERE customer_id = ? AND revoked_at IS NULL)").bind(now, fixture.id, fixture.id).run();
    } else {
      await env.DB.batch([
        env.DB.prepare('UPDATE api_key SET revoked_at = ? WHERE customer_id = ? AND revoked_at IS NULL').bind(now, fixture.id),
        env.DB.prepare("UPDATE customer SET status = 'suspended', updated_at = ? WHERE id = ?").bind(now, fixture.id),
        // This admin-only, .invalid fixture cannot buy reports. Reset its preview slots for repeatable acceptance.
        env.DB.prepare('DELETE FROM screening_report WHERE customer_id = ? AND checkout_session_id IS NULL AND checkout_started_at IS NULL AND paid_at IS NULL').bind(fixture.id),
      ]);
    }
    const after = await env.DB.prepare('SELECT status, (SELECT count(*) FROM api_key WHERE customer_id = customer.id AND revoked_at IS NULL) AS active_keys FROM customer WHERE id = ?').bind(fixture.id).first<{ status: string; active_keys: number }>();
    return json({ status: after?.status ?? null, active_keys: after?.active_keys ?? null, at: now }, 200, { 'cache-control': 'no-store' });
  }

  if (url.pathname === '/admin/version' && request.method === 'GET') {
    // Which Worker version is serving: the deploy workflow tags each version with its source commit.
    if (!isAuthorizedAdmin(env, request)) return apiError(404, 'not_found', 'Not found.');
    const version = env.CF_VERSION_METADATA;
    return json({ version_id: version?.id ?? null, tag: version?.tag || null, timestamp: version?.timestamp ?? null }, 200, { 'cache-control': 'no-store' });
  }

  if (url.pathname === '/admin/indexnow-status' && request.method === 'GET') {
    // Runtime evidence for each IndexNow feed: its watermark and its last scheduled run.
    if (!isAuthorizedAdmin(env, request)) return apiError(404, 'not_found', 'Not found.');
    const read = async (key: string): Promise<unknown> => {
      const object = await env.RAW_ARTIFACTS.get(key);
      return object ? (JSON.parse(await object.text()) as unknown) : null;
    };
    const feeds: Record<string, unknown> = {};
    for (const [name, feed] of Object.entries(INDEXNOW_FEEDS)) feeds[name] = { watermark: await read(feed.watermarkKey), last_run: await read(lastRunKey(feed)) };
    return json(feeds, 200, { 'cache-control': 'no-store' });
  }

  if (isApiHost) {
    if (url.pathname === '/')
      return json({
        name: 'Data Foundry API',
        catalog: `${ctx.apiOrigin}/v1/datasets`,
        ...(publishedDatasets(env).length ? { lookup: `${ctx.apiOrigin}/v1/lookup` } : {}),
        // The same independent gates as the homepage, docs and OpenAPI: a withdrawn dataset is not listed.
        // `registry` names the pipeline registry entry, so a client (the local collector) can map what is hosted to its sources.
        datasets: Object.fromEntries(
          publishedDatasets(env).map((entry) => [
            entry.key,
            { name: entry.name, registry: entry.registry, docs: `${ctx.publicOrigin}/docs${entry.docsAnchor}`, openapi: `${ctx.apiOrigin}/openapi.json`, stats: `${ctx.apiOrigin}${entry.statsPath}` },
          ]),
        ),
      }, 200, { 'cache-control': GATED });
    if (url.pathname === '/robots.txt') return new Response('User-agent: *\nDisallow: /\n', { headers: { 'content-type': 'text/plain' } });
    return apiError(404, 'not_found', 'Unknown endpoint. See https://data.aroqon.com/docs');
  }

  // Every catalog entry's product page, at the path the catalog gives it.
  const datasetAt = (Object.values(DATASETS) as DatasetEntry[]).find((entry) => entry.path === url.pathname);
  if (datasetAt) return datasetRoute(env, ctx, datasetAt.key);

  switch (url.pathname) {
    case '/inventory-recall-check':
      if (request.method !== 'GET' && request.method !== 'HEAD') return apiError(405, 'method_not_allowed', 'GET only.');
      if (!productsServed(env)) return withdrawn(ctx);
      return html(screeningLandingPage(ctx, screeningSalesOpen(env)), 200, { 'cache-control': GATED });
    case '/screening':
      if (request.method !== 'GET') return apiError(405, 'method_not_allowed', 'GET only.');
      return html(screeningPage(ctx, productsServed(env), screeningSalesOpen(env)), 200, { 'cache-control': 'private, no-store', 'referrer-policy': 'no-referrer', 'content-security-policy': `${PAGE_CSP}; connect-src 'self'` });
    case '/assets/screening.js':
      return new Response(SCREENING_JS, { headers: { 'content-type': 'text/javascript; charset=utf-8', 'cache-control': 'no-cache', ...SECURITY_HEADERS } });
    case '/': {
      const published = publishedDatasets(env);
      // Scope the cache to the release as well as publication/sales gates: a deploy must not serve the old landing page.
      const marketplaceOpen = marketplaceEnabled(env) && published.length > 0;
      const reportSales = screeningSalesOpen(env);
      const variant = `${encodeURIComponent(env.CF_VERSION_METADATA?.id ?? 'local')}/${published.map((entry) => entry.key).join('+') || 'none'}/${salesOpen(env) ? 'open' : 'closed'}/${marketplaceOpen ? 'rapidapi' : 'direct'}/${reportSales ? 'reports-open' : 'reports-closed'}`;
      return cached(cacheKey(ctx, `/_home/${variant}`), async () => {
        const datasets = await Promise.all(published.map(async (entry) => ({ entry, coverage: await coverage(env, entry.key) })));
        return html(homePage(ctx, { datasets, salesOpen: salesOpen(env), marketplaceOpen, screeningSalesOpen: reportSales }), 200, { 'cache-control': 'public, max-age=300' });
      });
    }
    case '/assets/site.js':
      return new Response(SITE_JS, { headers: { 'content-type': 'text/javascript; charset=utf-8', 'cache-control': 'public, max-age=3600', ...SECURITY_HEADERS } });
    case '/assets/account.js':
      return new Response(ACCOUNT_JS, { headers: { 'content-type': 'text/javascript; charset=utf-8', 'cache-control': 'public, max-age=3600', ...SECURITY_HEADERS } });
    case '/account':
      return html(accountPage(ctx), 200, { 'cache-control': 'private, no-store', 'referrer-policy': 'no-referrer', 'content-security-policy': `${PAGE_CSP}; connect-src 'self'` });
    case '/account/usage':
    case '/account/billing-portal': {
      // Same-origin browser entry points reuse direct authentication without a cross-host redirect.
      const billing = url.pathname === '/account/billing-portal';
      if (request.method !== (billing ? 'POST' : 'GET')) return apiError(405, 'method_not_allowed', billing ? 'POST only.' : 'GET only.', { 'cache-control': 'private, no-store' });
      if ((await resolveChannel(env, request)).channel !== 'direct') return apiError(403, 'not_available_on_marketplace', 'Use a direct Data Foundry key for account management.', { 'cache-control': 'private, no-store' });
      const response = await accountApi(env, request, new URL(`${ctx.apiOrigin}${billing ? '/v1/account/billing-portal' : '/v1/account'}`));
      response.headers.set('cache-control', 'private, no-store');
      return response;
    }
    case '/pricing':
      return Response.redirect(`${ctx.publicOrigin}/#pricing`, 301);
    case '/product-recalls/browse':
      if (!productsServed(env)) return withdrawn(ctx);
      return cached(cacheKey(ctx, url.pathname), async () => html(await productBrowseIndex(ctx, env.DB), 200, { 'cache-control': 'public, max-age=3600' }));
    case '/recalls/docs':
      return Response.redirect(`${ctx.publicOrigin}/docs`, 301);
    case '/docs':
      return html(docsPage(ctx, { fda: env.SOURCE_KILL_SWITCH !== '1', products: productsServed(env) }), 200, { 'cache-control': GATED });
    case '/terms':
      return html(termsPage(ctx), 200, { 'cache-control': 'public, max-age=3600' });
    case '/privacy':
      return html(privacyPage(ctx), 200, { 'cache-control': 'public, max-age=3600' });
    case '/recalls/checkout':
      if (request.method !== 'POST') return Response.redirect(`${ctx.publicOrigin}/#pricing`, 303);
      return checkout(env, request);
    case '/recalls/welcome':
      return welcome(env, request, url);
    case '/assets/welcome.js':
      return new Response(WELCOME_JS, { headers: { 'content-type': 'text/javascript; charset=utf-8', 'cache-control': 'no-cache', ...SECURITY_HEADERS } });
    case '/stripe/webhook':
      if (request.method !== 'POST') return apiError(405, 'method_not_allowed', 'POST only.');
      return handleStripeWebhook(env, request);
    case '/robots.txt':
      return text(robotsTxt(ctx), 'text/plain', 3600);
    case '/llms.txt':
      return text(llmsTxt(ctx, { fda: env.SOURCE_KILL_SWITCH !== '1', products: productsServed(env) }), 'text/markdown', GATED);
    case '/llms-full.txt':
      return text(llmsFullTxt(ctx, { fda: env.SOURCE_KILL_SWITCH !== '1', products: productsServed(env) }), 'text/markdown', GATED);
    case '/sitemap.xml': {
      const fda = env.SOURCE_KILL_SWITCH !== '1';
      const products = productsServed(env);
      if (!fda && !products) return withdrawn(ctx);
      // The cache key names the datasets included, so withdrawing one never serves a cached index that lists it.
      return cached(cacheKey(ctx, `${url.pathname}/${fda ? 'f' : ''}${products ? 'p' : ''}`), async () => {
        const productShards = products ? await productIndexableStats(env.DB) : null;
        const body = await sitemapIndex(ctx, env.DB, {
          fda,
          products: productShards ? { shards: Math.ceil(productShards.n / PRODUCT_SITEMAP_PAGE_SIZE), last: productShards.last } : null,
        });
        return text(body, 'application/xml', 3600);
      });
    }
    case '/sitemaps/pages.xml':
      return text(pagesSitemap(ctx, { fda: env.SOURCE_KILL_SWITCH !== '1', products: productsServed(env) }), 'application/xml', GATED);
    case '/recalls/browse':
      if (env.SOURCE_KILL_SWITCH === '1') return withdrawn(ctx);
      return cached(cacheKey(ctx, url.pathname), async () => html(await browseIndex(ctx, env.DB), 200, { 'cache-control': 'public, max-age=3600' }));
    default:
      return publicDataPage(env, ctx, request, url);
  }
}

function text(body: string, contentType: string, maxAge: number | typeof GATED): Response {
  return new Response(body, { headers: { 'content-type': `${contentType}; charset=utf-8`, 'cache-control': maxAge === GATED ? GATED : `public, max-age=${maxAge}`, ...SECURITY_HEADERS } });
}

/**
 * The cache key is the canonical URL — the path plus only the parameters that
 * change the response — so nonce query strings cannot force D1 reads.
 */
function cacheKey(ctx: PageContext, pathname: string, page?: number): Request {
  return new Request(`${ctx.publicOrigin}${pathname}${page && page > 1 ? `?page=${page}` : ''}`, { method: 'GET' });
}

const withdrawn = (ctx: PageContext) => html(messagePage(ctx, 'Temporarily unavailable', 'This dataset is temporarily unavailable.'), 503, { 'cache-control': 'no-store' });


/**
 * Serve a D1-backed public page from the Workers edge cache, so crawler
 * traffic does not become D1 load. Only this cache, which sits behind the
 * kill-switch check, may hold a copy: clients and intermediaries get
 * `no-cache`, so a withdrawn dataset disappears on their next request.
 * `cacheMisses` also keeps 404s (unknown recalls, browse pages and sitemap
 * shards past the end) for the same hour, so a repeated miss cannot force
 * repeated D1 queries; a newly published recall's page appears within the hour.
 */
async function cached(key: Request, render: () => Promise<Response>, options: { cacheMisses?: boolean } = {}): Promise<Response> {
  const cache = (globalThis as unknown as { caches: { default: EdgeCache } }).caches.default;
  const forClient = (response: Response) => {
    const out = new Response(response.body, response);
    out.headers.set('cache-control', 'no-cache');
    return out;
  };
  const hit = await cache.match(key);
  if (hit) return forClient(hit);
  const response = await render();
  if (response.status === 200 || (options.cacheMisses && response.status === 404)) {
    const stored = new Response(response.clone().body, response);
    stored.headers.set('cache-control', `public, max-age=${EDGE_TTL_SECONDS}`);
    await cache.put(key, stored);
  }
  return forClient(response);
}

const notFound = (ctx: PageContext) => html(messagePage(ctx, 'Not found', 'That page does not exist.'), 404);

/** Per-recall pages, year hubs, sitemap files and the IndexNow key file. */
async function publicDataPage(env: Env, ctx: PageContext, request: Request, url: URL): Promise<Response> {
  if (env.INDEXNOW_KEY && url.pathname === `/${env.INDEXNOW_KEY}.txt`) return text(env.INDEXNOW_KEY, 'text/plain', 86400);
  if (PRODUCT_PAGE_PATTERN.test(url.pathname) || PRODUCT_BROWSE_PATTERN.test(url.pathname) || PRODUCT_SITEMAP_PATTERN.test(url.pathname)) return productDataPage(env, ctx, request, url);
  const isData = RECALL_PAGE_PATTERN.test(url.pathname) || BROWSE_PATTERN.test(url.pathname) || SITEMAP_PATTERN.test(url.pathname);
  if (!isData) return notFound(ctx);
  // The kill switch withdraws every dataset-derived response, pages included.
  if (env.SOURCE_KILL_SWITCH === '1') return withdrawn(ctx);
  if (request.method !== 'GET' && request.method !== 'HEAD') return apiError(405, 'method_not_allowed', 'GET only.');

  const recall = RECALL_PAGE_PATTERN.exec(url.pathname);
  if (recall) {
    return cached(
      cacheKey(ctx, url.pathname),
      async () => {
        const found = await getRecall(env.DB, env.RAW_ARTIFACTS, recall[1] as string, false);
        if (!found) return notFound(ctx);
        return html(recallPage(ctx, found['data'] as PresentedRecall), 200, { 'cache-control': 'public, max-age=3600' });
      },
      { cacheMisses: true },
    );
  }
  const browse = BROWSE_PATTERN.exec(url.pathname);
  if (browse) {
    const pageParam = url.searchParams.get('page') ?? '1';
    const page = /^[1-9]\d{0,3}$/.test(pageParam) ? Number(pageParam) : 0;
    const [, category, year] = browse as unknown as [string, string, string];
    if (!page || !browseInRange(year, 1, 1)) return notFound(ctx);
    // Bound pagination by the data: one cached count per category and year, so
    // unique out-of-range page numbers cannot each become a D1 OFFSET query.
    const counted = await cached(cacheKey(ctx, `/recalls/browse/${category}/${year}/count`), async () => text(String(await browseCount(env.DB, category, year)), 'text/plain', 3600));
    const total = Number(await counted.text());
    if (!browseInRange(year, page, total)) return notFound(ctx);
    return cached(
      cacheKey(ctx, url.pathname, page),
      async () => {
        const body = await browsePage(ctx, env.DB, browse[1] as string, browse[2] as string, page);
        return body ? html(body, 200, { 'cache-control': 'public, max-age=3600' }) : notFound(ctx);
      },
      { cacheMisses: true },
    );
  }
  const sitemap = SITEMAP_PATTERN.exec(url.pathname) as RegExpExecArray;
  // Bound shards by the data: one cached count, so unique shard numbers past
  // the end cannot each become a large-OFFSET D1 query.
  const counted = await cached(cacheKey(ctx, '/sitemaps/count'), async () => text(String(await indexableCount(env.DB)), 'text/plain', 3600));
  if (!shardInRange(Number(sitemap[1]), Number(await counted.text()))) return notFound(ctx);
  return cached(
    cacheKey(ctx, url.pathname),
    async () => {
      const body = await recallSitemap(ctx, env.DB, Number(sitemap[1]));
      return body ? text(body, 'application/xml', 3600) : notFound(ctx);
    },
    { cacheMisses: true },
  );
}

/** Public coverage for a dataset, from the same queries as its stats endpoint. */
async function coverage(env: Env, key: DatasetKey): Promise<Coverage | null> {
  try {
    switch (key) {
      case 'recalls': {
        const s = await recallCoverageStats(env.DB);
        return {
          records: s.categories.reduce((total, row) => total + row.recalls, 0),
          breakdown: s.categories.map((row) => `${row.category} ${row.recalls.toLocaleString('en-US')}`).join(' · '),
          latestRecord: s.categories.map((row) => row.latest_report).filter((date): date is string => Boolean(date)).sort().at(-1) ?? null,
          lastSuccessfulSync: s.last_successful_sync,
        };
      }
      case 'product-recalls': {
        const s = await productCoverageStats(env.DB);
        const syncs = Object.values(s.last_successful_sync).sort();
        return {
          records: s.agencies.reduce((total, row) => total + row.notices, 0),
          breakdown: s.agencies.map((row) => `${row.agency === 'HC' ? 'Health Canada' : row.agency} ${row.notices.toLocaleString('en-US')}`).join(' · '),
          latestRecord: s.agencies.map((row) => row.latest).filter((date): date is string => Boolean(date)).sort().at(-1) ?? null,
          // The oldest of the per-source last successes: every source has refreshed at least that recently.
          lastSuccessfulSync: syncs.length === s.agencies.length ? (syncs[0] ?? null) : null,
        };
      }
    }
  } catch (error) {
    console.error('coverage_error', key, error instanceof Error ? error.message : String(error));
    return null;
  }
}

/** A dataset's product page, withdrawn with the dataset. */
function datasetRoute(env: Env, ctx: PageContext, key: DatasetKey): Promise<Response> | Response {
  if (!isPublished(env, key)) return withdrawn(ctx);
  const entry = DATASETS[key];
  return cached(cacheKey(ctx, `/_dataset/${encodeURIComponent(env.CF_VERSION_METADATA?.id ?? 'local')}/${key}/${salesOpen(env) ? 'open' : 'closed'}`), async () =>
    html(datasetPage(ctx, entry, await coverage(env, key), salesOpen(env)), 200, { 'cache-control': 'public, max-age=300' }),
  );
}

/** Product-recall notice pages, year hubs and sitemap shards. */
async function productDataPage(env: Env, ctx: PageContext, request: Request, url: URL): Promise<Response> {
  if (!productsServed(env)) return withdrawn(ctx);
  if (request.method !== 'GET' && request.method !== 'HEAD') return apiError(405, 'method_not_allowed', 'GET only.');
  const notice = PRODUCT_PAGE_PATTERN.exec(url.pathname);
  if (notice) {
    return cached(
      cacheKey(ctx, url.pathname),
      async () => {
        const body = await productNoticePage(ctx, env.DB, notice[1] as string);
        return body ? html(body, 200, { 'cache-control': 'public, max-age=3600' }) : notFound(ctx);
      },
      { cacheMisses: true },
    );
  }
  const browse = PRODUCT_BROWSE_PATTERN.exec(url.pathname);
  if (browse) {
    const pageParam = url.searchParams.get('page') ?? '1';
    const page = /^[1-9]\d{0,3}$/.test(pageParam) ? Number(pageParam) : 0;
    const [, agency, year] = browse as unknown as [string, string, string];
    if (!page || Number(year) < FIRST_PRODUCT_YEAR || Number(year) > new Date().getUTCFullYear()) return notFound(ctx);
    const counted = await cached(cacheKey(ctx, `/product-recalls/browse/${agency}/${year}/count`), async () => {
      const row = await env.DB.prepare('SELECT COUNT(*) AS n FROM product_recall WHERE agency = ? AND sort_date >= ? AND sort_date < ?').bind(agency.toUpperCase(), `${year}-01-01`, `${Number(year) + 1}-01-01`).first<{ n: number }>();
      return text(String(row?.n ?? 0), 'text/plain', 3600);
    });
    if ((page - 1) * PRODUCT_BROWSE_PAGE_SIZE >= Number(await counted.text())) return notFound(ctx);
    return cached(
      cacheKey(ctx, url.pathname, page),
      async () => {
        const body = await productBrowsePage(ctx, env.DB, agency, year, page);
        return body ? html(body, 200, { 'cache-control': 'public, max-age=3600' }) : notFound(ctx);
      },
      { cacheMisses: true },
    );
  }
  const shard = Number((PRODUCT_SITEMAP_PATTERN.exec(url.pathname) as RegExpExecArray)[1]);
  const counted = await cached(cacheKey(ctx, '/sitemaps/product-count'), async () => text(String((await productIndexableStats(env.DB)).n), 'text/plain', 3600));
  if ((shard - 1) * PRODUCT_SITEMAP_PAGE_SIZE >= Number(await counted.text())) return notFound(ctx);
  return cached(
    cacheKey(ctx, url.pathname),
    async () => {
      const body = await productSitemap(ctx, env.DB, shard);
      return body ? text(body, 'application/xml', 3600) : notFound(ctx);
    },
    { cacheMisses: true },
  );
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    try {
      return await route(request, env);
    } catch (error) {
      if (error instanceof BadRequest) return apiError(400, 'invalid_request', error.message);
      if (error instanceof StripeError) {
        console.error('stripe_error', error.status, error.message);
        return apiError(error.status >= 500 || error.status === 503 ? 503 : 400, 'billing_error', error.status === 400 ? error.message : 'Billing is temporarily unavailable. Please try again shortly.');
      }
      console.error('unhandled_error', error instanceof Error ? error.message : String(error));
      return apiError(500, 'internal_error', 'Something went wrong. Please retry; if it persists contact data@mail.proviciency.com.');
    }
  },

  async scheduled(controller: { scheduledTime?: number } | undefined, env: Env): Promise<void> {
    try { await expireScreeningReports(env); } catch { console.error('screening_retention_retry'); }
    const started = new Date().toISOString();
    const results = await scheduledSync(env);
    console.log('recall_sync', JSON.stringify(results));
    // The product-recall dataset loads while closed, so acquisition runs unless its kill switch is set.
    // The first run of each UTC day also re-reads the full CPSC list.
    const hour = new Date(controller?.scheduledTime ?? Date.now()).getUTCHours();
    console.log('product_recall_sync', JSON.stringify(await scheduledProductSync(env, { full: hour < 6 })));
    // A withdrawn dataset is not announced to search engines, and its IndexNow
    // watermark stays put so pending pages are retried after reactivation.
    const scheduledTime = new Date(controller?.scheduledTime ?? Date.now()).toISOString();
    if (env.SOURCE_KILL_SWITCH !== '1') {
      const result = await pingChanged(FDA_INDEXNOW_FEED, context(env), env.DB, env.RAW_ARTIFACTS, env.INDEXNOW_KEY, started);
      console.log('indexnow', JSON.stringify(result));
      await recordIndexNowRun(env.RAW_ARTIFACTS, FDA_INDEXNOW_FEED, { trigger: 'scheduled', scheduled_time: scheduledTime, started, ...result });
    }
    if (productsServed(env)) {
      const result = await pingChanged(PRODUCT_INDEXNOW_FEED, context(env), env.DB, env.RAW_ARTIFACTS, env.INDEXNOW_KEY, started);
      console.log('indexnow_product_recalls', JSON.stringify(result));
      await recordIndexNowRun(env.RAW_ARTIFACTS, PRODUCT_INDEXNOW_FEED, { trigger: 'scheduled', scheduled_time: scheduledTime, started, ...result });
    }
  },
};
