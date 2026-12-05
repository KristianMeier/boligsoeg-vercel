// Headless Chromium til at hente Boligsiden-sider (bag Cloudflare).
// Kaldes kun af Python-backenden med en delt hemmelighed: POST {url} -> {html, text}.
import chromium from '@sparticuz/chromium';
import puppeteer from 'puppeteer-core';

const ALLOWED_HOST = /(^|\.)boligsiden\.dk$/;

function bad(res, status, error) {
  res.status(status).json({ error });
}

export default async function handler(req, res) {
  const secret = process.env.RENDER_SECRET;
  if (!secret || req.headers['x-render-secret'] !== secret) return bad(res, 401, 'unauthorized');
  if (req.method !== 'POST') return bad(res, 405, 'method not allowed');

  let target;
  try {
    target = new URL(req.body?.url);
  } catch {
    return bad(res, 400, 'invalid url');
  }
  if (target.protocol !== 'https:' || !ALLOWED_HOST.test(target.hostname)) return bad(res, 400, 'host not allowed');

  let browser;
  try {
    browser = await puppeteer.launch({
      args: chromium.args,
      executablePath: await chromium.executablePath(),
      headless: true,
      defaultViewport: { width: 1280, height: 900 },
    });
    const page = await browser.newPage();
    const ua = (await browser.userAgent()).replace('HeadlessChrome', 'Chrome');
    await page.setUserAgent(ua);
    await page.setExtraHTTPHeaders({ 'Accept-Language': 'da-DK,da;q=0.9' });

    const response = await page.goto(target.href, { waitUntil: 'domcontentloaded', timeout: 25000 });
    const status = response?.status() ?? 0;
    if (status === 404 || status === 410) return bad(res, 410, 'gone');

    // Cloudflare-udfordringen ("Just a moment…") løser sig selv i en rigtig browser; vent på <main>.
    // Ved 403 er det en Cloudflare-blokering; giv den kort tid og svar hurtigt, så brugeren kan indsætte teksten.
    try {
      await page.waitForSelector('main', { timeout: status === 403 ? 8000 : 25000 });
    } catch {
      const title = await page.title();
      return bad(res, 502, `no <main> on page (status ${status}, title "${title}")`);
    }
    await new Promise((r) => setTimeout(r, 1500));
    const html = await page.content();
    const text = await page.$eval('main', (el) => el.innerText);
    res.status(200).json({ html, text, status });
  } catch (err) {
    bad(res, 502, String(err?.message ?? err).slice(0, 300));
  } finally {
    if (browser) await browser.close().catch(() => {});
  }
}
