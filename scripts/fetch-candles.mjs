// Récupère les bougies H1 (Deriv, flux public) des marchés de data/live-targets.json -> /tmp/sera-candles.json.
// Sert au test d'alerte pour dessiner les graphiques de position sans lancer tout le moteur.
import { readFileSync, writeFileSync } from 'node:fs';
const WS = 'wss://api.derivws.com/trading/v1/options/ws/public?app_id=1089';
const targets = JSON.parse(readFileSync('data/live-targets.json', 'utf8'));
const symbols = [...new Set([...(targets.trades || []), ...(targets.pending || [])].map(t => t.symbol).filter(Boolean))];
const series = {};
await new Promise(resolve => {
  if (!symbols.length) return resolve();
  const ws = new WebSocket(WS); let left = symbols.length;
  const done = () => { try { ws.close(); } catch { } resolve(); };
  setTimeout(done, 20000);
  ws.addEventListener('open', () => symbols.forEach((s, i) => ws.send(JSON.stringify({ ticks_history: s, style: 'candles', granularity: 3600, count: 80, end: 'latest', adjust_start_time: 1, req_id: i + 1 }))));
  ws.addEventListener('message', ev => {
    const m = JSON.parse(String(ev.data)); const s = symbols[(m.req_id || 0) - 1];
    if (s && m.candles) series[`${s}:H1`] = m.candles.map(c => ({ epoch: c.epoch, open: +c.open, high: +c.high, low: +c.low, close: +c.close }));
    if (--left <= 0) done();
  });
});
writeFileSync('/tmp/sera-candles.json', JSON.stringify({ series }));
console.log(`Sera candles: ${Object.keys(series).length}/${symbols.length} series.`);
