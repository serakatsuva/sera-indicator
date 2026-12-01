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
    """Envoie un message Telegram (limite 4096 caractères, coupé proprement)."""
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for start in range(0, len(text), 4000):
        data = urllib.parse.urlencode({"chat_id": chat_id, "text": text[start:start + 4000]}).encode("utf-8")
        req = urllib.request.Request(url, data=data, method="POST")
        with urllib.request.urlopen(req, timeout=30) as resp:
            if resp.status != 200:
                raise RuntimeError(f"Telegram HTTP {resp.status}")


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
    )


# ---------------------------------------------------------------------------------------------
# Suivi Telegram des signaux : 🟠 en attente (se forme, ne pas entrer), 🟢 validé, ⚪ annulé.
# Un message seulement quand un signal apparaît ou change d'état (pas de répétition toutes les 5 min).
# Le moteur général "day" (perdant en mesure directe) et les signaux bloqués par le filtre de précision sont exclus.

def _levels_text(entry: Any, sl: Any, tp1: Any) -> str:
    return f"Entrée {fmt(entry)} | SL {fmt(sl)} | TP1 {fmt(tp1)}"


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
        }
    for row in signals.get("markets") or []:
        if row.get("mode") != "swing" or (row.get("precision_gate") or {}).get("blocked"):
            continue
        engine = row.get("decision_engine") or {}
        side = row.get("final_verdict") if row.get("final_verdict") in ("BUY", "SELL") else (
            row.get("setup_direction") if row.get("setup_direction") in ("BUY", "SELL") else engine.get("detected_side"))
        if side not in ("BUY", "SELL"):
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
        }
    return items


def watch_message(current: dict[str, dict[str, Any]], previous: dict[str, str]) -> str | None:
    """previous: key -> 'STATUS|fp'. Returns the Telegram text for what changed, or None."""
    blocks = []
    for key, it in current.items():
        token = f"{it['status']}|{it['fp']}|{it['title']}"
        if previous.get(key) == token:
            continue
        if it["status"] == "VALID":
            continue  # les signaux validés partent dans l'alerte détaillée 🟢 (Swing / Drift Playbook)
        else:
            blocks.append(f"🟠 EN ATTENTE — {it['title']}\n{it['detail']}\n{it['levels']}\nNe pas entrer avant 🟢.")
    for key, token in previous.items():
        if key not in current and token.startswith("PENDING"):
            parts = token.split("|", 2)
            name = parts[2] if len(parts) == 3 else key.split(":", 1)[1]
            blocks.append(f"⚪ ANNULÉ — {name} : le signal en attente a disparu sans validation.")
    if not blocks:
        return None
    return "Sera Indicator · suivi des signaux\n\n" + "\n\n".join(blocks) + "\n\nRésultats non garantis."


def run_watch(tg_token: str, tg_chat: str, signals: dict[str, Any], playbook: dict[str, Any], state: dict[str, Any]) -> None:
    previous = state.get("watch") or {}
    current = watch_items(signals, playbook)
    text = watch_message(current, previous)
    if text:
        try:
            send_telegram(tg_token, tg_chat, text)
            print(f"Sera Telegram watch: sent ({text.count('🟠 EN ATTENTE')} en attente, {text.count('⚪ ANNULÉ')} annulé).")
        except Exception as exc:
            print(f"Sera Telegram watch: FAILED ({exc.__class__.__name__}).")
            return
    state["watch"] = {k: f"{v['status']}|{v['fp']}|{v['title']}" for k, v in current.items()}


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
                send_telegram(tg_token, tg_chat, pb_text); pb_ok = True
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
        save(STATE, {"updated_at": signals.get("updated_at"), "setups": current, "watch": watch_state})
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
            text = "🟢 " + subject + "\n\n" + "\n\n".join(short_row(row) for row in actionable)
            text += "\n\nAucun gain n'est garanti. Verifier l'etat d'entree avant d'agir."
            send_telegram(tg_token, tg_chat, text)
            delivered = True
            print(f"Sera Telegram alert: sent {len(actionable)} setup(s).")
        except Exception as exc:
            print(f"Sera Telegram alert: FAILED ({exc.__class__.__name__}).")
    if delivered:   # sinon on réessaie au prochain cycle au lieu de perdre le signal
        save(STATE, {"updated_at": signals.get("updated_at"), "setups": current, "watch": watch_state})


if __name__ == "__main__":
    import sys
    main(test="--test" in sys.argv)
