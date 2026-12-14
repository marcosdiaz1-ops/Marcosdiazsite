// Every 15 minutes: check the site. Alert Marcos's phone (ntfy) if something is down.
const CHECKS = [
  ['Homepage', 'https://605homesearch.com/', 'Marcos Diaz'],
  ['Search page', 'https://605homesearch.com/search/', 'Search Homes'],
  ['Live MLS listings feed', 'https://listings.605homesearch.com/properties?limit=1', 'mlsId'],
];

async function check([name, url, want]) {
  let last = '';
  for (let i = 0; i < 3; i++) {
    try {
      const r = await fetch(url + (url.includes('?') ? '&' : '?') + 'sitecheck=' + Date.now(), {
        headers: { 'User-Agent': '605homesearch-site-check' }, cf: { cacheTtl: 0 }, redirect: 'follow',
      });
      const body = await r.text();
      if (r.status === 200 && body.includes(want)) return null;
      last = 'status ' + r.status;
    } catch (e) { last = 'no answer'; }
    await new Promise((res) => setTimeout(res, 15000));
  }
  return `- ${name} (${last})`;
}

async function run(env) {
  const fails = (await Promise.all(CHECKS.map(check))).filter(Boolean);
  if (!fails.length) return 'ok';
  await fetch('https://ntfy.sh/' + env.NTFY_TOPIC, {
    method: 'POST',
    headers: { Title: '605homesearch.com problem', Priority: '4', Tags: 'warning', Click: 'https://605homesearch.com/' },
    body: "Something on your website isn't working:\n" + fails.join('\n') + '\n\nClaude can look into it.',
  });
  return 'alert sent';
}

export default {
  async scheduled(event, env, ctx) { ctx.waitUntil(run(env)); },
};
