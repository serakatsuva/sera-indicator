// Sera Live Watch — veilleur en direct pour Telegram (tourne en continu dans GitHub Actions).
// - Reçoit les prix Deriv tick par tick (WebSocket public) pour les signaux en attente et les trades en cours.
// - Toutes les 60 s : met à jour UN message Telegram épinglé (prix live, écart à l'entrée, P/L en R, prochain objectif).
// - Dès qu'un TP ou le SL est touché : envoie tout de suite une alerte ⚡.
// Les signaux eux-mêmes (🟠 / 🟢 / ⚪ / 🔴 COUPER) restent produits par le moteur (~5 min) dans data/live-targets.json.
// Usage : node scripts/live-watch.mjs            (boucle, env TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID / GITHUB_TOKEN)
//         node scripts/live-watch.mjs --self-test

const DERIV_WS = 'wss://api.derivws.com/trading/v1/options/ws/public?app_id=1089';
const REPO = process.env.GITHUB_REPOSITORY || 'serakatsuva/sera-indicator';
const TOKEN = process.env.TELEGRAM_BOT_TOKEN || '';
const CHAT = process.env.TELEGRAM_CHAT_ID || '';
// Plusieurs destinations possibles, séparées par des virgules : ton chat privé + le canal public (@NomDuCanal).
const CHATS = CHAT.split(',').map(c => c.trim()).filter(Boolean);
const CHANNEL = (process.env.SERA_TG_CHANNEL || CHATS.find(c => c.startsWith('@')) || '').trim();
const APP_URL = 'https://serakatsuva.github.io/sera-indicator/';
const GH = process.env.GITHUB_TOKEN || '';
const PERIOD_MS = Number(process.env.SERA_LIVE_PERIOD_S || 60) * 1000;
const DURATION_MS = Number(process.env.SERA_LIVE_MINUTES || 345) * 60000;
const UTC_OFFSET_H = 1; // heure de Kinshasa / Lagos

export const fmt = v => {
  const n = Number(v);
  if (!Number.isFinite(n)) return '—';
  return n.toLocaleString('fr-FR', { maximumFractionDigits: n >= 1000 ? 2 : n >= 10 ? 3 : 5 });
};
const pct = v => `${v >= 0 ? '+' : ''}${v.toLocaleString('fr-FR', { maximumFractionDigits: 2 })} %`;
const rr = v => `${v >= 0 ? '+' : ''}${v.toLocaleString('fr-FR', { maximumFractionDigits: 2 })} R`;

// Stage logic identical to scripts/send_gmail_alerts.py follow_trades: SL first when both are touched.
export function checkTrade(t, hi, lo) {
  const buy = t.side === 'BUY', events = [];
  const fav = buy ? hi : lo, adv = buy ? lo : hi;
  const hit = lvl => lvl != null && (buy ? fav >= lvl : fav <= lvl);
  const stopHit = buy ? adv <= t.sl : adv >= t.sl;
  if (stopHit) {
    events.push(t.stage === 0 ? { type: 'SL', text: '❌ SL touché — trade terminé (−1 R).' }
      : t.stage === 1 ? { type: 'POINT MORT', text: '⚪ Stop à l\'entrée touché — reste clôturé, gain de TP1 conservé.' }
        : { type: 'TP2', text: '✅ Stop sur TP1 touché — trade terminé avec gain.' });
    t.closed = true;
    return events;
  }
  if (t.stage === 0 && hit(t.tp1)) { t.stage = 1; t.sl = t.entry; events.push({ type: 'TP1', text: `✅ TP1 atteint — encaisse 50 % et remonte le stop à l'entrée (${fmt(t.entry)}).` }); }
  if (t.stage === 1 && hit(t.tp2)) { t.stage = 2; t.sl = t.tp1; events.push({ type: 'TP2', text: `✅ TP2 atteint — remonte le stop sur TP1 (${fmt(t.tp1)}).` }); }
  if (t.stage === 2 && hit(t.tp3)) { t.closed = true; events.push({ type: 'TP3', text: '🏁 TP3 atteint — trade terminé, objectif final.' }); }
  return events;
}

export function rMultiple(t, price) {
  const risk = Math.abs(t.entry - (t.sl0 ?? t.sl)) || 1e-9;
  return (t.side === 'BUY' ? price - t.entry : t.entry - price) / risk;
}

export function liveText(targets, trades, prices, now = Date.now()) {
  const d = new Date(now + UTC_OFFSET_H * 3600000);
  const hh = d.toISOString().slice(11, 19);
  const lines = [`⏱ SERA LIVE — ${hh}`, 'Mis à jour chaque minute', ''];
  const pending = targets?.pending || [];
  lines.push('🟠 EN ATTENTE DE VALIDATION');
  if (!pending.length) lines.push('• aucun');
  for (const p of pending) {
    const px = prices.get(p.symbol);
    const gap = px && p.entry ? ` (${pct((px / p.entry - 1) * 100)} de l'entrée)` : '';
    lines.push(`• ${p.title}`, `  Prix ${fmt(px)}${gap}`, `  Entrée ${fmt(p.entry)} · SL ${fmt(p.sl)} · TP1 ${fmt(p.tp1)}`);
  }
  lines.push('', '🟢 TRADES EN COURS');
  const open = [...trades.values()].filter(t => !t.closed);
  if (!open.length) lines.push('• aucun');
  for (const t of open) {
    const px = prices.get(t.symbol);
    const next = t.stage === 0 ? ['TP1', t.tp1] : t.stage === 1 ? ['TP2', t.tp2] : ['TP3', t.tp3];
    const dist = px && next[1] ? ` (encore ${pct(Math.abs(next[1] / px - 1) * 100).replace('+', '')})` : '';
    lines.push(`• ${t.market} ${t.side} — entrée ${fmt(t.entry)}`,
      `  Prix ${fmt(px)} · ${px ? rr(rMultiple(t, px)) : '—'} · stop ${fmt(t.sl)}`,
      `  Prochain : ${next[0]} ${fmt(next[1])}${dist}`);
  }
  const board = targets?.board || [];
  lines.push('', `📊 SIGNAUX DE L'APP (${board.length})`);
  if (!board.length) lines.push('• aucun marché ne prépare de BUY / SELL');
  for (const b of board.slice(0, 18)) {
    const px = prices.get(b.symbol);
    lines.push(`${b.side === 'BUY' ? '▲' : '▼'} ${b.market} · ${b.side} · ${b.mode === 'swing' ? 'Swing' : 'Day'} · ${b.confidence ?? '—'} %${px ? ` · ${fmt(px)}` : ''}`, `   ${b.tag}`);
  }
  if (board.length > 18) lines.push(`… et ${board.length - 18} autres dans l'app`);
  lines.push('', `Surveillance : ${targets?.markets_watched ?? '—'} analyses (moteur ~5 min) · prix en direct Deriv.`,
    '⚠️ Day non validé = signal de l\'app sans avantage mesuré ; ⛔ = type de signal qui perd en réel.', 'Résultats non garantis.');
  return lines.join('\n');
}

async function tgTo(chat, method, body) {
  const r = await fetch(`https://api.telegram.org/bot${TOKEN}/${method}`, {
    method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify(chat == null ? body : { chat_id: chat, ...body })
  });
  const j = await r.json().catch(() => ({}));
  if (!j.ok) throw new Error(`${method}: ${j.description || r.status}`);
  return j.result;
}

// Envoie à toutes les destinations ; n'échoue que si aucune ne l'a reçu.
async function tgAll(method, body) {
  let ok = 0, err = null;
  for (const chat of CHATS) { try { await tgTo(chat, method, body); ok += 1; } catch (e) { err = e; } }
  if (!ok && err) throw err;
}

export function welcomeText() {
  const link = CHANNEL ? `https://t.me/${CHANNEL.replace(/^@/, '')}` : null;
  return ['👋 Bienvenue sur Sera Indicator', '',
    'Signaux Swing et Dérive sur les indices synthétiques Deriv et le Forex, suivis en direct.', '',
    link ? `📢 Canal des signaux (rejoins-le pour recevoir les alertes) : ${link}` : '📢 Le canal public des signaux arrive bientôt.',
    `📱 Application : ${APP_URL}`,
    `⚡ Prendre une position (ton propre compte Deriv) : ${APP_URL}#trader`, '',
    'Commandes : /signaux (situation en direct) · /app (liens)', '',
    '🟠 en attente · 🟢 validé · ⚫ annulé · 🔴 couper', '',
    '⚠️ Le trading comporte un risque de perte. Aucun signal n\'est garanti ; ce n\'est pas un conseil financier.'].join('\n');
}

// Réponses automatiques aux personnes qui écrivent au bot en privé (/start, /app, /signaux).
async function answerCommands(state, targets, trades, prices) {
  const ups = await tgTo(null, 'getUpdates', { offset: state.offset, timeout: 0, allowed_updates: ['message'] });
  for (const u of ups) {
    state.offset = u.update_id + 1;
    const m = u.message;
    if (!m || m.chat?.type !== 'private' || (m.date || 0) * 1000 < state.since) continue;
    const cmd = String(m.text || '').trim().split(/[\s@]/)[0].toLowerCase();
    const text = cmd === '/signaux' ? liveText(targets, trades, prices) : welcomeText();
    await tgTo(m.chat.id, 'sendMessage', { text, disable_web_page_preview: true }).catch(() => { });
  }
}

async function loadTargets() {
  const r = await fetch(`https://api.github.com/repos/${REPO}/contents/data/live-targets.json?ref=main`, {
    headers: { Accept: 'application/vnd.github.raw', ...(GH ? { Authorization: `Bearer ${GH}` } : {}), 'User-Agent': 'sera-live-watch' }
  });
  if (!r.ok) throw new Error(`targets HTTP ${r.status}`);
  return r.json();
}

function priceFeed() {
  const prices = new Map(), hi = new Map(), lo = new Map(), wanted = new Set();
  let ws = null, ready = false;
  const sub = s => { if (ready && s) ws.send(JSON.stringify({ ticks: s, subscribe: 1 })); };
  const connect = () => {
    ready = false;
    try { ws = new WebSocket(DERIV_WS); } catch { setTimeout(connect, 5000); return; }
    ws.addEventListener('open', () => { ready = true; for (const s of wanted) sub(s); });
    ws.addEventListener('message', ev => {
      let m; try { m = JSON.parse(String(ev.data)); } catch { return; }
      const t = m.tick; if (!t) return;
      const s = t.underlying_symbol || t.symbol, q = Number(t.quote);
      if (!s || !Number.isFinite(q)) return;
      prices.set(s, q);
      hi.set(s, Math.max(hi.get(s) ?? q, q)); lo.set(s, Math.min(lo.get(s) ?? q, q));
    });
    ws.addEventListener('close', () => { ready = false; setTimeout(connect, 3000); });
    ws.addEventListener('error', () => { try { ws.close(); } catch { } });
  };
  connect();
  return {
    prices,
    want(symbols) { for (const s of symbols) if (s && !wanted.has(s)) { wanted.add(s); sub(s); } },
    // high / low since the last call (captures wicks between two checks), then reset
    take(s) { const h = hi.get(s), l = lo.get(s), p = prices.get(s); hi.delete(s); lo.delete(s); return [h ?? p, l ?? p]; },
    close() { try { ws.onclose = null; ws.close(); } catch { } }
  };
}

async function run() {
  if (!TOKEN || !CHATS.length) { console.log('Sera live: Telegram not configured; nothing to do.'); return; }
  const feed = priceFeed(), trades = new Map(), end = Date.now() + DURATION_MS;
  let targets = null, failures = 0;
  const messageIds = new Map();
  const cmd = { offset: undefined, since: Date.now() };
  // ignorer les vieux messages déjà en attente au démarrage
  try { const last = await tgTo(null, 'getUpdates', { offset: -1, timeout: 0 }); if (last.length) cmd.offset = last[last.length - 1].update_id + 1; } catch { }
  while (Date.now() < end) {
    try {
      targets = await loadTargets();
      // sync trades with the engine: new ones in, closed ones out, never go back to an earlier stage
      const keys = new Set();
      for (const e of targets.trades || []) {
        keys.add(e.key);
        const cur = trades.get(e.key);
        if (!cur) trades.set(e.key, { ...e });
        else if ((e.stage ?? 0) > cur.stage) Object.assign(cur, { stage: e.stage, sl: e.sl });
      }
      for (const k of [...trades.keys()]) if (!keys.has(k)) trades.delete(k);
      feed.want([...(targets.pending || []).map(p => p.symbol), ...[...trades.values()].map(t => t.symbol), ...(targets.board || []).slice(0, 18).map(b => b.symbol)]);
    } catch (e) { console.log(`Sera live: ${e.message}`); }

    const events = [];
    for (const t of trades.values()) {
      if (t.closed) continue;
      const [h, l] = feed.take(t.symbol);
      if (h == null || l == null) continue;
      for (const ev of checkTrade(t, h, l)) events.push(`⚡ ${t.market} ${t.side}\n${ev.text}\nPrix ${fmt(feed.prices.get(t.symbol))}`);
    }
    try {
      if (events.length) await tgAll('sendMessage', { text: 'Sera · alerte en direct\n\n' + events.join('\n\n') });
      const text = liveText(targets, trades, feed.prices);
      let delivered = 0;
      for (const chat of CHATS) {
        try {
          const id = messageIds.get(chat);
          if (id) {
            try { await tgTo(chat, 'editMessageText', { message_id: id, text }); delivered += 1; continue; }
            catch (e) { if (/not modified/.test(e.message)) { delivered += 1; continue; } messageIds.delete(chat); }
          }
          const m = await tgTo(chat, 'sendMessage', { text, disable_notification: true });
          messageIds.set(chat, m.message_id);
          await tgTo(chat, 'pinChatMessage', { message_id: m.message_id, disable_notification: true }).catch(() => { });
          delivered += 1;
        } catch (e) { console.log(`Sera live: ${String(chat).slice(0, 4)}… ${e.message}`); }
      }
      if (!delivered) throw new Error('aucune destination Telegram joignable');
      await answerCommands(cmd, targets, trades, feed.prices).catch(e => console.log(`Sera live: commandes ${e.message}`));
      failures = 0;
      console.log(`Sera live: ${new Date().toISOString()} · ${(targets?.pending || []).length} en attente · ${[...trades.values()].filter(t => !t.closed).length} en cours · ${events.length} alerte(s)`);
    } catch (e) {
      failures += 1;
      console.log(`Sera live: Telegram ${e.message}`);
      if (failures >= 10) break;
    }
    await new Promise(r => setTimeout(r, PERIOD_MS));
  }
  feed.close();
  for (const [chat, id] of messageIds) await tgTo(chat, 'editMessageText', { message_id: id, text: liveText(targets, trades, feed.prices) + '\n\n(relais vers le veilleur suivant…)' }).catch(() => { });
}

function selfTest() {
  const assert = (c, m) => { if (!c) throw new Error('self-test: ' + m); };
  const t = { market: 'Crash 500', side: 'BUY', entry: 100, sl: 99, sl0: 99, tp1: 100.3, tp2: 100.65, tp3: 101, stage: 0 };
  assert(checkTrade(t, 100.31, 99.9)[0].type === 'TP1' && t.stage === 1 && t.sl === 100, 'TP1');
  assert(checkTrade(t, 100.7, 100.2)[0].type === 'TP2' && t.sl === 100.3, 'TP2');
  assert(checkTrade(t, 101.1, 100.5)[0].type === 'TP3' && t.closed, 'TP3');
  const s = { side: 'SELL', entry: 100, sl: 101, sl0: 101, tp1: 99.7, stage: 0 };
  assert(checkTrade(s, 101.2, 99.6)[0].type === 'SL', 'SL first when both touched');
  assert(Math.abs(rMultiple({ side: 'BUY', entry: 100, sl0: 99 }, 100.5) - 0.5) < 1e-9, 'R');
  const txt = liveText({ pending: [{ title: 'Bull Market Index · BUY · Dérive', symbol: 'RDBULL', entry: 987, sl: 912, tp1: 1009 }], markets_watched: 153 },
    new Map([['k', { market: 'Crash 500', side: 'BUY', entry: 100, sl: 99, sl0: 99, tp1: 100.3, stage: 0, symbol: 'C' }]]), new Map([['RDBULL', 990], ['C', 100.1]]), Date.UTC(2026, 11, 1, 13, 0, 5));
  assert(txt.includes('14:00:05') && txt.includes('Bull Market') && txt.includes('+0,1 R'), 'live text');
  assert(welcomeText().includes('Application') && welcomeText().includes('#trader'), 'welcome');
  console.log(txt);
  console.log('Sera Live Watch self-test passed');
}

if (process.argv.includes('--self-test')) selfTest();
else run().catch(e => { console.error(e); process.exit(1); });
