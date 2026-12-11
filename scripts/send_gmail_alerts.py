#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import smtplib
import ssl
import urllib.parse
import urllib.request
from email.message import EmailMessage
from pathlib import Path
from typing import Any

SIGNALS = Path(os.getenv("SERA_SIGNALS_PATH", "data/signals.json"))
PLAYBOOK = Path(os.getenv("SERA_PLAYBOOK_PATH", "data/playbook-signals.json"))
STATE = Path(os.getenv("SERA_EMAIL_STATE_PATH", "data/email-alert-state.json"))


def load(path: Path, default: Any):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save(path: Path, data: Any):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def fmt(value: Any) -> str:
    try:
        return f"{float(value):,.3f}"
    except Exception:
        return "—"


def fmt_int(value: Any) -> str:
    try:
        return f"{int(round(float(value))):,}"
    except Exception:
        return "—"


def setup_fingerprint(row: dict[str, Any]) -> str:
    plan = row.get("setup_entry_plan") or {}
    return "|".join([
        str(row.get("final_verdict") or ""),
        str(row.get("execution_state") or ""),
        str((row.get("decision_engine") or {}).get("confirmation_progress") or ""),
        str(plan.get("status") or ""),
        str(round(float(plan.get("suggested_entry") or 0), 3)),
        str(round(float(row.get("final_confidence") or 0), 0)),
    ])


def is_alertable(row: dict[str, Any]) -> bool:
    engine = row.get("decision_engine") or {}
    return (
        row.get("mode") == "swing"
        and row.get("final_verdict") in ("BUY", "SELL")
        and engine.get("confirmation_progress") == "2/2"
        and float(engine.get("score") or 0) >= 84
        and float(engine.get("consensus") or 0) >= 72
        and float(engine.get("condition_pass_percent") or 0) >= 80
        and isinstance(row.get("setup_entry_plan"), dict)
    )


def playbook_alertable(row: dict[str, Any]) -> bool:
    """Drift Playbook en mode précision (balayage de liquidité) : la seule stratégie mesurée positive sur 1 an."""
    return (
        row.get("final_verdict") in ("BUY", "SELL")
        and bool(row.get("liquidity_sweep"))
        and isinstance(row.get("levels"), dict)
    )


def playbook_fingerprint(row: dict[str, Any]) -> str:
    return "|".join([str(row.get("final_verdict") or ""), str(row.get("closed_at") or "")])


def playbook_row(row: dict[str, Any]) -> str:
    lv = row.get("levels") or {}
    me = row.get("measured_precision") or row.get("measured") or {}
    return (
        f"{row.get('market','—')} — DÉRIVE {row.get('final_verdict','—')} (mode précision SMC)\n"
        f"Entrée {fmt(lv.get('entry'))} | SL {fmt(lv.get('sl'))}\n"
        f"TP1 {fmt(lv.get('tp1'))} (50 % + stop à l'entrée) | TP2 {fmt(lv.get('tp2'))} | TP3 {fmt(lv.get('tp3'))}\n"
        f"Mesuré sur cet indice : TP1 {me.get('tp1_rate','—')} % · {me.get('expectancy_r','—')} R / trade · {me.get('trades','—')} trades"
        + (f"\n👉 Ouvrir dans Trader : {trader_link(row.get('symbol'), row.get('final_verdict'), lv.get('sl'), lv.get('tp1'))}"
           if trader_link(row.get('symbol'), row.get('final_verdict'), lv.get('sl'), lv.get('tp1')) else "")
    )


def render_row(row: dict[str, Any]) -> str:
    plan = row.get("setup_entry_plan") or {}
    levels = row.get("levels") or row.get("projected_levels") or {}
    distance = row.get("swing_distance") or row.get("projected_swing_distance") or {}
    timing = row.get("timing") or {}
    ensemble = ((row.get("open_source_ai") or {}).get("ensemble") or {})
    engine = row.get("decision_engine") or {}
    execution = row.get("execution") or {}

    reliable = ensemble.get("reliable_models", ensemble.get("available_models", 0))
    configured = ensemble.get("configured_models", 4)
    consensus = ensemble.get("consensus")
    consensus_text = "aucun vote directionnel fiable"
    if consensus is not None:
        consensus_text = f"{ensemble.get('direction','NEUTRAL')} {float(consensus):.0f}%"

    return f"""
{row.get('market','—')} — SWING HAUTE CONVICTION {row.get('final_verdict','—')}
Confirmation : {engine.get('confirmation_progress','—')} · H1/H4/D1
État entrée : {row.get('execution_state','WAIT_CONFIRMATION')}
Plan setup : {plan.get('status','—')}
Entrée proposée : {fmt(plan.get('suggested_entry'))}
Zone d'entrée : {fmt(plan.get('zone_min'))} – {fmt(plan.get('zone_max'))}
Prix de référence : {fmt(plan.get('live_reference_price'))}

SL : {fmt(levels.get('sl'))}
TP1 : {fmt(levels.get('tp1'))}
TP2 : {fmt(levels.get('tp2'))}
TP3 : {fmt(levels.get('tp3'))}
TP4 : {fmt(levels.get('tp4'))}
TP5 : {fmt(levels.get('tp5'))}

Amplitude estimée : {fmt(distance.get('estimated_swing_price_distance'))} pts · ≈ {fmt_int(distance.get('estimated_swing_pips_points'))} pips/points
Durée estimée : {timing.get('swing_days_label') or '—'}
Confiance finale : {row.get('final_confidence','—')}%
Conditions : {engine.get('condition_pass_percent','—')}%
Consensus stratégies : {engine.get('consensus','—')}%
Modèles open source : {reliable}/{configured} fiables · {consensus_text}
Score exécution : {row.get('execution_score','—')}%

Raison : {execution.get('reason') or plan.get('reason') or '—'}
""".strip()


def send_email(sender: str, password: str, recipient: str, subject: str, body: str):
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body)
    context = ssl.create_default_context()
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as smtp:
        smtp.ehlo()
        smtp.starttls(context=context)
        smtp.ehlo()
        smtp.login(sender, password)
        smtp.send_message(msg)


def send_telegram(token: str, chat_id: str, text: str):
    """Envoie un message Telegram à une ou plusieurs destinations (séparées par des virgules : ton chat + le canal public).
    Limite 4096 caractères, coupé proprement. Échoue seulement si aucune destination n'a reçu le message."""
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    chats = [c.strip() for c in str(chat_id).split(",") if c.strip()]
    ok, last_error = 0, None
    for chat in chats:
        try:
            for start in range(0, len(text), 4000):
                data = urllib.parse.urlencode({"chat_id": chat, "text": text[start:start + 4000],
                                               "disable_web_page_preview": "true"}).encode("utf-8")
                req = urllib.request.Request(url, data=data, method="POST")
                with urllib.request.urlopen(req, timeout=30) as resp:
                    if resp.status != 200:
                        raise RuntimeError(f"Telegram HTTP {resp.status}")
            ok += 1
        except Exception as exc:  # une destination en panne ne bloque pas les autres
            last_error = exc
            reason = exc.__class__.__name__
            try:  # Telegram explique le refus (ex. bot pas administrateur du canal)
                reason = json.loads(exc.read().decode("utf-8")).get("description") or reason
            except Exception:
                pass
            print(f"Sera Telegram: destination {chat[:4]}… FAILED ({reason}).")
    if not ok:
        raise last_error or RuntimeError("Telegram: aucune destination")


def send_telegram_photo(token: str, chat_id: str, png: bytes, caption: str):
    """Envoie une image (graphique de position) avec légende à chaque destination."""
    import uuid
    url = f"https://api.telegram.org/bot{token}/sendPhoto"
    chats = [c.strip() for c in str(chat_id).split(",") if c.strip()]
    ok, last_error = 0, None
    for chat in chats:
        boundary = uuid.uuid4().hex
        parts = []
        for name, value in (("chat_id", chat), ("caption", caption[:1024])):
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode("utf-8"))
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"position.png\"\r\n"
                     f"Content-Type: image/png\r\n\r\n".encode("utf-8") + png + b"\r\n")
        parts.append(f"--{boundary}--\r\n".encode("utf-8"))
        req = urllib.request.Request(url, data=b"".join(parts), method="POST",
                                     headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                if resp.status != 200:
                    raise RuntimeError(f"Telegram HTTP {resp.status}")
            ok += 1
        except Exception as exc:
            last_error = exc
            reason = exc.__class__.__name__
            try:
                reason = json.loads(exc.read().decode("utf-8")).get("description") or reason
            except Exception:
                pass
            print(f"Sera Telegram photo: destination {chat[:4]}… FAILED ({reason}).")
    if not ok:
        raise last_error or RuntimeError("Telegram: aucune destination")


_CANDLE_CACHE: dict[str, Any] = {}


def position_png(symbol: Any, market: Any, side: Any, entry: Any, sl: Any, tps: list[Any], status: str, subtitle: str) -> bytes | None:
    """Graphique de la position (bougies H1 réelles du cycle + entrée / SL / TP). None si impossible."""
    try:
        from position_chart import render_position
        if "series" not in _CANDLE_CACHE:
            _CANDLE_CACHE["series"] = (load(CANDLES, {}) or {}).get("series") or {}
        rows = _CANDLE_CACHE["series"].get(f"{symbol}:H1") or []
        if len(rows) < 20:
            return None
        return render_position(str(market or symbol), str(side), entry, sl, [t for t in tps if t], rows, status, subtitle, "H1")
    except Exception as exc:
        print(f"Sera chart: {symbol} skipped ({exc.__class__.__name__}).")
        return None


def send_signal(token: str, chat: str, text: str, png: bytes | None) -> None:
    """Signal avec son graphique (légende = texte) ; texte seul si l'image manque ou échoue."""
    if png:
        try:
            if len(text) <= 1024:
                send_telegram_photo(token, chat, png, text)
            else:
                send_telegram_photo(token, chat, png, text.split("\n", 1)[0])
                send_telegram(token, chat, text)
            return
        except Exception:
            pass
    send_telegram(token, chat, text)


APP_URL = "https://serakatsuva.github.io/sera-indicator/"


def trader_link(symbol: Any, side: Any, sl: Any, tp: Any) -> str:
    """Lien vers l'onglet Trader de l'app, pré-rempli (marché, sens, SL, TP)."""
    from urllib.parse import urlencode
    q = {k: v for k, v in {"sym": symbol, "side": side, "sl": sl, "tp": tp}.items() if v not in (None, "")}
    return f"{APP_URL}#trader?{urlencode(q)}" if symbol and side in ("BUY", "SELL") else ""


def short_row(row: dict[str, Any]) -> str:
    plan = row.get("setup_entry_plan") or {}
    levels = row.get("levels") or row.get("projected_levels") or {}
    timing = row.get("timing") or {}
    return (
        f"{row.get('market','—')} — SWING {row.get('final_verdict','—')}\n"
        f"Etat : {row.get('execution_state','WAIT_CONFIRMATION')} | plan {plan.get('status','—')}\n"
        f"Entree {fmt(plan.get('suggested_entry'))} (zone {fmt(plan.get('zone_min'))} - {fmt(plan.get('zone_max'))})\n"
        f"SL {fmt(levels.get('sl'))} | TP1 {fmt(levels.get('tp1'))} | TP2 {fmt(levels.get('tp2'))} | TP3 {fmt(levels.get('tp3'))}\n"
        f"Duree estimee : {timing.get('swing_days_label') or '—'} | confiance {row.get('final_confidence','—')}%"
        + (f"\n👉 Ouvrir dans Trader : {trader_link(row.get('symbol'), row.get('final_verdict'), levels.get('sl'), levels.get('tp1'))}"
           if trader_link(row.get('symbol'), row.get('final_verdict'), levels.get('sl'), levels.get('tp1')) else "")
    )


# ---------------------------------------------------------------------------------------------
# Suivi Telegram des signaux : 🟠 en attente (se forme, ne pas entrer), 🟢 validé, ⚫ annulé.
# Un message seulement quand un signal apparaît ou change d'état (pas de répétition toutes les 5 min).
# Le moteur général "day" (perdant en mesure directe) et les signaux bloqués par le filtre de précision sont exclus.

def _levels_text(entry: Any, sl: Any, tp1: Any) -> str:
    return f"Entrée {fmt(entry)} | SL {fmt(sl)} | TP1 {fmt(tp1)}"


def pending_blocked(row: dict[str, Any], side: str) -> bool:
    """Mêmes filtres de précision que les signaux validés (scripts/adaptive_evidence.py), appliqués aux signaux en attente."""
    try:
        import adaptive_evidence as ae
    except Exception:
        return False
    probe = {**row, "final_verdict": side}
    if ae.structural_block(probe) or ae.drift_block(probe):
        return True
    live = load(Path("data/live-precision.json"), {})
    bucket = next((b for b in live.get("buckets") or []
                   if f"{b.get('family')}|{b.get('direction')}|{b.get('mode')}" == ae.bucket_key(row.get("market"), side, row.get("mode"))), None)
    return bool(bucket and bucket.get("status") == "BLOQUÉ")


def watch_items(signals: dict[str, Any], playbook: dict[str, Any]) -> dict[str, dict[str, Any]]:
    items: dict[str, dict[str, Any]] = {}
    for row in playbook.get("markets") or []:
        side = row.get("final_verdict")
        if side not in ("BUY", "SELL") or not isinstance(row.get("levels"), dict):
            continue
        lv = row["levels"]
        validated = bool(row.get("liquidity_sweep"))
        items["pb:" + str(row.get("id") or row.get("symbol"))] = {
            "status": "VALID" if validated else "PENDING",
            "title": f"{row.get('market','—')} · {side} · Dérive",
            "detail": ("Balayage de liquidité confirmé (mode précision)." if validated
                       else "Repli dans le sens de la dérive en cours : attendre le balayage de liquidité."),
            "levels": _levels_text(lv.get("entry"), lv.get("sl"), lv.get("tp1")),
            "fp": f"{side}|{row.get('closed_at')}",
            "chart": (row.get("symbol"), row.get("market"), side, lv.get("entry"), lv.get("sl"), [lv.get("tp1"), lv.get("tp2"), lv.get("tp3")], "Stratégie de dérive"),
        }
    for row in signals.get("markets") or []:
        if row.get("mode") != "swing" or (row.get("precision_gate") or {}).get("blocked"):
            continue
        engine = row.get("decision_engine") or {}
        side = row.get("final_verdict") if row.get("final_verdict") in ("BUY", "SELL") else (
            row.get("setup_direction") if row.get("setup_direction") in ("BUY", "SELL") else engine.get("detected_side"))
        if side not in ("BUY", "SELL") or pending_blocked(row, side):
            continue
        plan = row.get("setup_entry_plan") or {}
        lv = row.get("levels") or row.get("projected_levels") or {}
        validated = is_alertable(row)
        items["sw:" + str(row.get("id") or row.get("symbol"))] = {
            "status": "VALID" if validated else "PENDING",
            "title": f"{row.get('market','—')} · {side} · Swing H1/H4/D1",
            "detail": (f"Confirmé {engine.get('confirmation_progress','—')} · état {row.get('execution_state','—')}." if validated else
                       f"Confirmation {engine.get('confirmation_progress','—')} · score {engine.get('score','—')} · conditions {engine.get('condition_pass_percent','—')} %."),
            "levels": _levels_text(plan.get("suggested_entry") or lv.get("entry"), lv.get("sl"), lv.get("tp1")),
            "fp": f"{side}",
            "chart": (row.get("symbol"), row.get("market"), side, plan.get("suggested_entry") or lv.get("entry"), lv.get("sl"),
                      [lv.get("tp1"), lv.get("tp2"), lv.get("tp3")], "Swing H1/H4/D1"),
        }
    return items


def watch_changes(current: dict[str, dict[str, Any]], previous: dict[str, str]) -> tuple[list[dict[str, Any]], list[str]]:
    """Nouveaux signaux en attente (envoyés avec graphique) et annulations (texte)."""
    pending, cancels = [], []
    for key, it in current.items():
        token = f"{it['status']}|{it['fp']}|{it['title']}"
        if previous.get(key) == token or it["status"] == "VALID":
            continue  # les signaux validés partent dans l'alerte détaillée 🟢 (Swing / Drift Playbook)
        pending.append(it)
    for key, token in previous.items():
        if key not in current and token.startswith("PENDING"):
            parts = token.split("|")
            name = parts[-1] if len(parts) >= 3 else key.split(":", 1)[1]  # le titre (sans "|") est toujours en dernier
            cancels.append(f"⚫ ANNULÉ — {name}\nLe signal a disparu sans validation : ne pas entrer.\n🚨 Si tu étais déjà en position, COUPE maintenant.")
    return pending, cancels


def pending_caption(it: dict[str, Any]) -> str:
    return f"🟠 EN ATTENTE — {it['title']}\n{it['detail']}\n{it['levels']}\nNe pas entrer avant 🟢.\n\nRésultats non garantis."


def watch_message(current: dict[str, dict[str, Any]], previous: dict[str, str]) -> str | None:
    """Version texte de tous les changements (utilisée quand les images ne sont pas disponibles)."""
    pending, cancels = watch_changes(current, previous)
    blocks = [pending_caption(it).replace("\n\nRésultats non garantis.", "") for it in pending] + cancels
    if not blocks:
        return None
    return "Sera Indicator · suivi des signaux\n\n" + "\n\n".join(blocks) + "\n\nRésultats non garantis."


def run_watch(tg_token: str, tg_chat: str, signals: dict[str, Any], playbook: dict[str, Any], state: dict[str, Any]) -> None:
    previous = state.get("watch") or {}
    current = watch_items(signals, playbook)
    pending, cancels = watch_changes(current, previous)
    try:
        for it in pending:
            sym, market, side, entry, sl, tps, sub = it["chart"]
            send_signal(tg_token, tg_chat, pending_caption(it), position_png(sym, market, side, entry, sl, tps[:1], "PENDING", sub + " · attendre la validation"))
        if cancels:
            send_telegram(tg_token, tg_chat, "Sera Indicator · suivi des signaux\n\n" + "\n\n".join(cancels))
        if pending or cancels:
            print(f"Sera Telegram watch: sent ({len(pending)} en attente, {len(cancels)} annulé).")
    except Exception as exc:
        print(f"Sera Telegram watch: FAILED ({exc.__class__.__name__}).")
        return
    state["watch"] = {k: f"{v['status']}|{v['fp']}|{v['title']}" for k, v in current.items()}


# ---------------------------------------------------------------------------------------------
# Suivi des trades validés (🟢) jusqu'à la sortie : TP1 / TP2 / TP3, SL, ou 🔴 COUPER sur retournement.
# Chaque fin de suivi donne un statut clair : COUPÉ, SL, POINT MORT, TP2, TP3 ou EXPIRÉ.
# Vérifié à chaque cycle du moteur (~5 min) avec les bougies H1 et le dernier prix : ce n'est pas du tick par tick.
CANDLES = Path(os.getenv("SERA_CANDLES_PATH", "/tmp/sera-candles.json"))
LIVE_TARGETS = Path(os.getenv("SERA_LIVE_TARGETS_PATH", "data/live-targets.json"))
# Quand le veilleur en direct (scripts/live-watch.mjs, chaque minute) tourne, c'est lui qui annonce TP / SL en temps réel ;
# le moteur garde le suivi à jour sans répéter ces messages. 🔴 COUPER et la fin de suivi restent envoyés ici.
LIVE_FOLLOW = os.getenv("SERA_LIVE_FOLLOW", "").lower() in ("1", "on", "true")
FOLLOW_HOURS = {"swing": 7 * 24, "drift": 48}


def _num(v: Any) -> float | None:
    try:
        x = float(v)
        return x if x == x and x not in (float("inf"), float("-inf")) else None
    except Exception:
        return None


def new_trades(signals: dict[str, Any], playbook: dict[str, Any], now: int) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for row in playbook.get("markets") or []:
        if not playbook_alertable(row):
            continue
        lv = row["levels"]
        out["pb:" + str(row.get("id") or row.get("symbol"))] = {
            "market": row.get("market"), "symbol": row.get("symbol"), "source": "drift", "side": row.get("final_verdict"),
            "entry": _num(lv.get("entry")), "sl": _num(lv.get("sl")), "tp1": _num(lv.get("tp1")), "tp2": _num(lv.get("tp2")),
            "tp3": _num(lv.get("tp3")), "opened": now, "stage": 0, "fp": str(row.get("closed_at"))}
    for row in signals.get("markets") or []:
        if not is_alertable(row):
            continue
        plan = row.get("setup_entry_plan") or {}
        lv = row.get("levels") or row.get("projected_levels") or {}
        out["sw:" + str(row.get("id") or row.get("symbol"))] = {
            "market": row.get("market"), "symbol": row.get("symbol"), "source": "swing", "side": row.get("final_verdict"),
            "entry": _num(plan.get("suggested_entry") or lv.get("entry")), "sl": _num(lv.get("sl")), "tp1": _num(lv.get("tp1")),
            "tp2": _num(lv.get("tp2")), "tp3": _num(lv.get("tp3")), "opened": now, "stage": 0,
            "fp": f"{row.get('final_verdict')}|{round(float(_num(plan.get('suggested_entry') or lv.get('entry')) or 0), 3)}"}
    return {k: v for k, v in out.items() if all(v.get(x) for x in ("entry", "sl", "tp1"))}


def reversal_reason(trade: dict[str, Any], signals: dict[str, Any], playbook: dict[str, Any]) -> str | None:
    side = trade["side"]
    opposite = "SELL" if side == "BUY" else "BUY"
    if trade["source"] == "swing":
        for row in signals.get("markets") or []:
            if row.get("symbol") != trade["symbol"] or row.get("mode") != "swing":
                continue
            tc = row.get("trend_change") or {}
            if tc.get("state") == "FLIP" and tc.get("current_side") == opposite:
                return f"la tendance H1/H4/D1 vient de basculer en {opposite}"
            if row.get("final_verdict") == opposite:
                return f"le moteur donne maintenant un signal {opposite}"
    # Drift Playbook : pas de coupe anticipée. Sa gestion mesurée sur 1 an est SL / TP1 (50 % + point mort) / TP2 / TP3 ;
    # une coupe "tendance cassée" n'a pas été mesurée et pourrait détruire l'avantage.
    return None


def _r(trade: dict[str, Any], price: float) -> float:
    risk = abs(trade["entry"] - trade["sl0"]) or 1e-9
    move = (price - trade["entry"]) if trade["side"] == "BUY" else (trade["entry"] - price)
    return move / risk


def follow_trades(state: dict[str, Any], signals: dict[str, Any], playbook: dict[str, Any], candles: dict[str, Any], now: int) -> list[str]:
    trades: dict[str, dict[str, Any]] = state.get("trades") or {}
    history: list[dict[str, Any]] = state.get("trade_history") or []
    msgs: list[str] = []
    prices = {r.get("symbol"): _num(r.get("price")) for r in (signals.get("markets") or []) + (playbook.get("markets") or [])}

    closed = {(h.get("key"), h.get("fp")) for h in history}
    for key, t in new_trades(signals, playbook, now).items():
        if key not in trades and (key, t["fp"]) not in closed:
            t["sl0"] = t["sl"]
            trades[key] = t

    for key in list(trades):
        t = trades[key]
        buy = t["side"] == "BUY"
        rows = ((candles.get("series") or {}).get(f"{t['symbol']}:H1") or [])
        bars = [(_num(c.get("high")), _num(c.get("low"))) for c in rows if int(c.get("epoch") or 0) + 3600 > t["opened"]]
        last = prices.get(t["symbol"])
        if last:
            bars.append((last, last))
        done = None
        for high, low in bars:
            if high is None or low is None:
                continue
            fav, adv = (high, low) if buy else (low, high)
            hit = (lambda lvl: fav >= lvl) if buy else (lambda lvl: fav <= lvl)
            stop_hit = (adv <= t["sl"]) if buy else (adv >= t["sl"])
            if stop_hit:  # prudence : si stop et objectif dans la même bougie, le stop compte d'abord
                done = ("SL", "❌ SL touché — trade terminé (−1 R).") if t["stage"] == 0 else \
                       ("POINT MORT", "⚪ Retour au stop à l'entrée — reste clôturé, gain de TP1 conservé.") if t["stage"] == 1 else \
                       ("TP2", "✅ Stop sur TP1 touché — trade terminé avec gain.")
                break
            if t["stage"] == 0 and hit(t["tp1"]):
                t["stage"] = 1; t["sl"] = t["entry"]
                if not LIVE_FOLLOW:
                    msgs.append(f"✅ TP1 atteint — {t['market']} {t['side']}\nEncaisse 50 % et remonte le stop à l'entrée ({fmt(t['entry'])}).")
            elif t["stage"] == 1 and t.get("tp2") and hit(t["tp2"]):
                t["stage"] = 2; t["sl"] = t["tp1"]
                if not LIVE_FOLLOW:
                    msgs.append(f"✅ TP2 atteint — {t['market']} {t['side']}\nRemonte le stop sur TP1 ({fmt(t['tp1'])}).")
            elif t["stage"] == 2 and t.get("tp3") and hit(t["tp3"]):
                done = ("TP3", "🏁 TP3 atteint — trade terminé, objectif final.")
                break
        if not done:
            reason = reversal_reason(t, signals, playbook)
            if reason:
                r = f"{_r(t, last):+.2f} R" if last else "—"
                done = ("COUPÉ", f"🔴 COUPER MAINTENANT — retournement : {reason}.\nPrix {fmt(last)} · résultat estimé {r}.")
            elif now - t["opened"] > FOLLOW_HOURS[t["source"]] * 3600:
                done = ("EXPIRÉ", "⏱ Durée maximale atteinte — fin du suivi, clôturer si encore ouvert.")
        if done:
            status, text = done
            if LIVE_FOLLOW and status in ("SL", "POINT MORT", "TP2", "TP3"):
                history.append({"key": key, "fp": t.get("fp"), "market": t["market"], "side": t["side"], "status": status, "opened": t["opened"], "closed": now})
                del trades[key]
                continue
            msgs.append(f"{text}\n{t['market']} {t['side']} · entrée {fmt(t['entry'])}\nStatut final : {status}")
            history.append({"key": key, "fp": t.get("fp"), "market": t["market"], "side": t["side"], "status": status, "opened": t["opened"], "closed": now})
            del trades[key]

    state["trades"] = trades
    state["trade_history"] = history[-100:]
    return msgs


# ---------------------------------------------------------------------------------------------
# Point de situation Telegram toutes les heures : ce qui est en attente 🟠, les trades en cours 🟢 et leur avancement.
RECAP_MINUTES = int(os.getenv("SERA_RECAP_MINUTES", "60"))
STAGE_TEXT = {0: "entrée prise, ni TP ni SL", 1: "TP1 atteint, stop à l'entrée", 2: "TP2 atteint, stop sur TP1"}


def recap_message(signals: dict[str, Any], playbook: dict[str, Any], state: dict[str, Any], now: int) -> str:
    from datetime import datetime, timedelta, timezone
    local = datetime.fromtimestamp(now, timezone.utc) + timedelta(hours=1)  # heure de Kinshasa / Lagos
    pending = [it for it in watch_items(signals, playbook).values() if it["status"] == "PENDING"]
    trades = list((state.get("trades") or {}).values())
    lines = [f"📋 Sera · point de situation ({local:%H:%M})", ""]
    lines.append("🟠 En attente de validation :")
    lines += [f"• {it['title']} — {it['levels']}" for it in pending] or ["• aucun pour le moment"]
    lines += ["", "🟢 Trades en cours :"]
    lines += [f"• {t['market']} {t['side']} — entrée {fmt(t['entry'])}, SL {fmt(t['sl'])} — {STAGE_TEXT.get(t['stage'], '')}" for t in trades] or ["• aucun"]
    watched = len(signals.get("markets") or []) + len(playbook.get("markets") or [])
    lines += ["", f"Surveillance active : {watched} analyses à chaque cycle (~5 min). Prochain point dans {RECAP_MINUTES} min."]
    return "\n".join(lines)


def write_live_targets(signals: dict[str, Any], playbook: dict[str, Any], state: dict[str, Any]) -> None:
    pending = []
    for key, it in watch_items(signals, playbook).items():
        if it["status"] != "PENDING":
            continue
        src = playbook.get("markets") if key.startswith("pb:") else signals.get("markets")
        row = next((r for r in src or [] if ("pb:" if key.startswith("pb:") else "sw:") + str(r.get("id") or r.get("symbol")) == key), {})
        lv = row.get("levels") or row.get("projected_levels") or {}
        plan = row.get("setup_entry_plan") or {}
        side = it["title"].split(" · ")[1] if " · " in it["title"] else ""
        pending.append({"key": key, "title": it["title"], "symbol": row.get("symbol"), "side": side,
                        "entry": _num(plan.get("suggested_entry") or lv.get("entry")), "sl": _num(lv.get("sl")), "tp1": _num(lv.get("tp1"))})
    trades = [{"key": k, **{f: v.get(f) for f in ("market", "symbol", "side", "source", "entry", "sl", "sl0", "tp1", "tp2", "tp3", "stage", "opened")}}
              for k, v in (state.get("trades") or {}).items()]
    # Tableau des signaux de l'app (onglet Signaux) : chaque marché qui prépare un BUY / SELL, avec une étiquette de fiabilité.
    board = []
    for row in signals.get("markets") or []:
        engine = row.get("decision_engine") or {}
        side = row.get("final_verdict") if row.get("final_verdict") in ("BUY", "SELL") else (
            row.get("setup_direction") if row.get("setup_direction") in ("BUY", "SELL") else None)
        if not side:
            continue
        if (row.get("precision_gate") or {}).get("blocked") or pending_blocked(row, side):
            tag = "⛔ filtré (perdant en réel)"
        elif row.get("final_verdict") in ("BUY", "SELL"):
            tag = "🟢 validé"
        elif row.get("mode") == "swing":
            tag = "🟠 en attente"
        else:
            tag = "⚠️ Day, non validé"
        board.append({"market": row.get("market"), "symbol": row.get("symbol"), "mode": row.get("mode"), "side": side,
                      "confidence": row.get("final_confidence"), "progress": engine.get("confirmation_progress"), "tag": tag})
    rank = {"🟢 validé": 0, "🟠 en attente": 1, "⚠️ Day, non validé": 2, "⛔ filtré (perdant en réel)": 3}
    board.sort(key=lambda b: (rank.get(b["tag"], 9), -(_num(b["confidence"]) or 0)))
    from datetime import datetime, timezone
    save(LIVE_TARGETS, {"updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                        "markets_watched": len(signals.get("markets") or []) + len(playbook.get("markets") or []),
                        "pending": pending, "trades": trades, "board": board})


def maybe_recap(tg_token: str, tg_chat: str, signals: dict[str, Any], playbook: dict[str, Any], state: dict[str, Any], now: int) -> None:
    if RECAP_MINUTES <= 0:
        return
    last = int(state.get("last_recap") or 0)
    if now - last < RECAP_MINUTES * 60 - 90:
        return
    try:
        send_telegram(tg_token, tg_chat, recap_message(signals, playbook, state, now))
        state["last_recap"] = now
        print("Sera Telegram recap: sent.")
    except Exception as exc:
        print(f"Sera Telegram recap: FAILED ({exc.__class__.__name__}).")


def main(test: bool = False):
    sender = os.getenv("GMAIL_ALERT_FROM", "").strip()
    password = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    recipient = os.getenv("GMAIL_ALERT_TO", "").strip()

    tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    email_on = bool(sender and password and recipient)
    tg_on = bool(tg_token and tg_chat)

    if not email_on and not tg_on:
        print("Sera alert: neither Gmail nor Telegram secrets configured; skipping delivery.")
        return

    if test:
        text = ("Sera Indicator — message de test.\n\nSi vous lisez ceci, les alertes Swing et Drift Playbook "
                "arriveront ici automatiquement (cycle d'analyse toutes les ~5 min).")
        if email_on:
            try:
                send_email(sender, password, recipient, "Sera Indicator · test d'alerte", text)
                print("Sera test: Gmail OK.")
            except Exception as exc:
                print(f"Sera test: Gmail FAILED ({exc.__class__.__name__}: {exc}).")
        else:
            print("Sera test: Gmail not configured (GMAIL_ALERT_FROM / GMAIL_APP_PASSWORD / GMAIL_ALERT_TO).")
        if tg_on:
            try:
                send_telegram(tg_token, tg_chat, text)
                print("Sera test: Telegram OK.")
                # essai du graphique de position sur un trade en cours (ou un signal en attente)
                targets = load(LIVE_TARGETS, {})
                t = next(iter(targets.get("trades") or []), None) or next(iter(targets.get("pending") or []), None)
                if t:
                    tps = [t.get("tp1"), t.get("tp2"), t.get("tp3")]
                    png = position_png(t.get("symbol"), t.get("market") or t.get("title", "").split(" · ")[0], t.get("side"), t.get("entry"), t.get("sl"),
                                       tps, "VALID" if t.get("stage") is not None else "PENDING",
                                       "Essai du graphique · " + ("trade en cours" if t.get("stage") is not None else "signal en attente"))
                    if png:
                        send_telegram_photo(tg_token, tg_chat, png,
                                            f"🧪 Essai du graphique de position\n{t.get('market') or t.get('title')} · {t.get('side')}\n"
                                            + _levels_text(t.get("entry"), t.get("sl"), t.get("tp1")))
                        print("Sera test: chart OK.")
                    else:
                        print("Sera test: chart unavailable (no candles).")
            except Exception as exc:
                print(f"Sera test: Telegram FAILED ({exc.__class__.__name__}: {exc}).")
        else:
            print("Sera test: Telegram not configured (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID).")
        return

    signals = load(SIGNALS, {})
    markets = signals.get("markets") or []
    state = load(STATE, {"setups": {}})
    previous = state.get("setups") or {}
    playbook = load(PLAYBOOK, {})
    if tg_on:
        run_watch(tg_token, tg_chat, signals, playbook, state)
        import time
        follow_msgs = follow_trades(state, signals, playbook, load(CANDLES, {}), int(time.time()))
        if follow_msgs:
            try:
                send_telegram(tg_token, tg_chat, "Sera Indicator · suivi des trades\n\n" + "\n\n".join(follow_msgs))
                print(f"Sera Telegram follow: sent {len(follow_msgs)} update(s).")
            except Exception as exc:
                print(f"Sera Telegram follow: FAILED ({exc.__class__.__name__}).")
        maybe_recap(tg_token, tg_chat, signals, playbook, state, int(time.time()))
        write_live_targets(signals, playbook, state)
    watch_state = state.get("watch") or {}

    changed = []
    current = {}
    for row in markets:
        if not is_alertable(row):
            continue
        setup_id = str(row.get("id") or f"{row.get('symbol')}:{row.get('mode')}")
        fingerprint = setup_fingerprint(row)
        current[setup_id] = fingerprint
        if previous.get(setup_id) != fingerprint:
            changed.append(row)

    pb_changed = []
    for row in playbook.get("markets") or []:
        if not playbook_alertable(row):
            continue
        setup_id = "pb:" + str(row.get("id") or row.get("symbol"))
        fingerprint = playbook_fingerprint(row)
        current[setup_id] = fingerprint
        if previous.get(setup_id) != fingerprint:
            pb_changed.append(row)

    if pb_changed:
        pb_text = "🟢 Sera · Drift Playbook (stratégie mesurée)\n\n" + "\n\n".join(playbook_row(r) for r in pb_changed)
        pb_text += "\n\nRésultats passés mesurés, aucun gain garanti."
        pb_ok = False
        if tg_on:
            try:
                for r in pb_changed:
                    lv = r.get("levels") or {}
                    cap = "🟢 VALIDÉ · Drift Playbook (stratégie mesurée)\n\n" + playbook_row(r) + "\n\nRésultats passés mesurés, aucun gain garanti."
                    send_signal(tg_token, tg_chat, cap, position_png(r.get("symbol"), r.get("market"), r.get("final_verdict"), lv.get("entry"), lv.get("sl"),
                                                                     [lv.get("tp1"), lv.get("tp2"), lv.get("tp3")], "VALID", "Stratégie de dérive · mode précision"))
                pb_ok = True
                print(f"Sera Telegram playbook alert: sent {len(pb_changed)} signal(s).")
            except Exception as exc:
                print(f"Sera Telegram playbook alert: FAILED ({exc.__class__.__name__}).")
        if email_on:
            try:
                subject = f"Sera Drift · {pb_changed[0].get('market','')} · {pb_changed[0].get('final_verdict','')}" if len(pb_changed) == 1 \
                    else f"Sera Drift · {len(pb_changed)} signaux"
                send_email(sender, password, recipient, subject, pb_text); pb_ok = True
            except Exception as exc:
                print(f"Sera Gmail playbook alert: FAILED ({exc.__class__.__name__}).")
        if not pb_ok:  # réessayer au prochain cycle
            for r in pb_changed:
                setup_id = "pb:" + str(r.get("id") or r.get("symbol"))
                if setup_id in previous:
                    current[setup_id] = previous[setup_id]
                else:
                    current.pop(setup_id, None)

    if not changed:
        print("Sera Gmail alert: no new or changed Swing setups.")
        save(STATE, {**state, "updated_at": signals.get("updated_at"), "setups": current, "watch": watch_state})
        return

    actionable = sorted(
        changed,
        key=lambda r: (
            1 if r.get("execution_state") == "EXECUTE_NOW" else 0,
            float(r.get("execution_score") or 0),
            float((r.get("decision_engine") or {}).get("condition_pass_percent") or 0),
        ),
        reverse=True,
    )

    subject_direction = actionable[0].get("final_verdict", "SWING")
    subject_market = actionable[0].get("market", "Sera")
    if len(actionable) == 1:
        subject = f"Sera Swing Alert · {subject_market} · {subject_direction}"
    else:
        subject = f"Sera Swing Alert · {len(actionable)} signaux confirmés"

    body = [
        "SERA INDICATOR — ALERTE SWING",
        f"Analyse : {signals.get('updated_at','—')}",
        f"Moteur : {signals.get('engine_version','—')}",
        "",
        "Chaque signal a validé H1/H4/D1, les seuils haute conviction et la confirmation 2/2. Vérifier encore le statut d'entrée ci-dessous.",
        "",
        "\n\n" + ("\n\n" + ("-" * 68) + "\n\n").join(render_row(row) for row in actionable),
        "",
        "Sera n'exécute automatiquement que les signaux qui passent à EXECUTE_NOW et les garde-fous EA. Aucun gain ni absence de retournement n'est garanti.",
    ]
    delivered = False
    if email_on:
        try:
            send_email(sender, password, recipient, subject, "\n".join(body))
            delivered = True
            print(f"Sera Gmail alert: sent {len(actionable)} setup(s).")
        except Exception as exc:  # un canal en échec ne bloque pas l'autre
            print(f"Sera Gmail alert: FAILED ({exc.__class__.__name__}).")
    if tg_on:
        try:
            for row in actionable:
                lv = row.get("levels") or row.get("projected_levels") or {}
                plan = row.get("setup_entry_plan") or {}
                cap = "🟢 VALIDÉ · Swing\n\n" + short_row(row) + "\n\nAucun gain n'est garanti. Vérifier l'état d'entrée avant d'agir."
                send_signal(tg_token, tg_chat, cap, position_png(row.get("symbol"), row.get("market"), row.get("final_verdict"),
                                                                 plan.get("suggested_entry") or lv.get("entry"), lv.get("sl"),
                                                                 [lv.get("tp1"), lv.get("tp2"), lv.get("tp3")], "VALID", "Swing H1/H4/D1"))
            delivered = True
            print(f"Sera Telegram alert: sent {len(actionable)} setup(s).")
        except Exception as exc:
            print(f"Sera Telegram alert: FAILED ({exc.__class__.__name__}).")
    if delivered:   # sinon on réessaie au prochain cycle au lieu de perdre le signal
        save(STATE, {**state, "updated_at": signals.get("updated_at"), "setups": current, "watch": watch_state})


if __name__ == "__main__":
    import sys
    main(test="--test" in sys.argv)
