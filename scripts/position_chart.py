"""Image d'une position pour Telegram : bougies + boîte TradingView (entrée, SL, TP1-TP3).

render_position(...) -> bytes PNG. Utilisé par scripts/send_gmail_alerts.py pour joindre le graphique à chaque signal.
Fond sombre comme l'app ; zone rouge entrée→SL, zone verte entrée→TP, flèche pointillée vers l'objectif.
"""
from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Rectangle  # noqa: E402

BG, PANEL, GRID, TEXT, MUTED = "#0a0d12", "#10151c", "#1c2430", "#e6eef7", "#8ea0b5"
GREEN, RED, AMBER, WHITE, BLACK = "#34d399", "#fb7185", "#fbbf24", "#f1f5f9", "#94a3b8"
STATUS = {"VALID": ("VALIDÉ", GREEN), "PENDING": ("EN ATTENTE", AMBER), "CANCEL": ("ANNULÉ", BLACK)}


def _f(v: Any) -> float | None:
    try:
        x = float(v)
        return x if x == x else None
    except Exception:
        return None


def decimals_for(ref: float) -> int:
    a = abs(ref)
    return 2 if a >= 1000 else 3 if a >= 10 else 5


def fmt_price(v: float, d: int | None = None) -> str:
    d = decimals_for(v) if d is None else d
    return f"{v:,.{d}f}".replace(",", " ")


def render_position(market: str, side: str, entry: Any, sl: Any, tps: list[Any], candles: list[dict[str, Any]],
                    status: str = "VALID", subtitle: str = "", timeframe: str = "H1", price: Any = None,
                    brand: str = "Ser@ AI SignalsFX", utc_offset_h: int = 1) -> bytes:
    entry, sl = _f(entry), _f(sl)
    tps = [t for t in (_f(x) for x in tps) if t is not None]
    rows = [c for c in candles if all(_f(c.get(k)) is not None for k in ("open", "high", "low", "close"))][-70:]
    if entry is None or sl is None or not rows:
        raise ValueError("niveaux ou bougies manquants")
    buy = side == "BUY"
    n = len(rows)
    clean = lambda t: "".join(ch for ch in str(t) if ord(ch) < 0x2600).strip()  # pas d'emoji dans l'image
    market, subtitle = clean(market), clean(subtitle)
    last = _f(price) or _f(rows[-1]["close"])

    fig = plt.figure(figsize=(12, 6.75), dpi=100, facecolor=BG)
    ax = fig.add_axes([0.085, 0.1, 0.75, 0.74], facecolor=PANEL)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.grid(color=GRID, linewidth=0.8)
    ax.tick_params(colors=MUTED, labelsize=10, length=0)
    dec = decimals_for(entry)

    # bougies
    w = 0.62
    for i, c in enumerate(rows):
        o, h, lo, cl = (_f(c[k]) for k in ("open", "high", "low", "close"))
        col = GREEN if cl >= o else RED
        ax.plot([i, i], [lo, h], color=col, linewidth=1.1, solid_capstyle="round", zorder=2)
        ax.add_patch(Rectangle((i - w / 2, min(o, cl)), w, max(abs(cl - o), (h - lo) * 0.02 or 1e-9),
                               facecolor=col, edgecolor=col, linewidth=0.6, zorder=3))

    # boîte de position (comme TradingView), après la dernière bougie
    x0, x1 = n - 0.5, n + 17
    top_tp = tps[-1] if tps else entry
    ax.add_patch(Rectangle((x0, min(entry, sl)), x1 - x0, abs(entry - sl), facecolor=RED, alpha=0.20, edgecolor="none", zorder=1))
    if tps:
        ax.add_patch(Rectangle((x0, min(entry, top_tp)), x1 - x0, abs(top_tp - entry), facecolor=GREEN, alpha=0.16, edgecolor="none", zorder=1))

    def level(y: float, color: str, label: str, style: str = "-", lw: float = 1.4) -> None:
        ax.plot([x0 - 6, x1], [y, y], color=color, linestyle=style, linewidth=lw, zorder=4)
        ax.text(x1 + 0.4, y, f" {label}  {fmt_price(y, dec)} ", color=BG if color != WHITE else BG, fontsize=10.5, fontweight="bold",
                va="center", ha="left", zorder=6, bbox=dict(boxstyle="round,pad=0.28", facecolor=color, edgecolor="none"),
                clip_on=False)

    level(sl, RED, "SL", "-", 1.6)
    level(entry, WHITE, "ENTRÉE", "-", 1.8)
    for k, tp in enumerate(tps, 1):
        level(tp, GREEN, f"TP{k}", "--" if k < len(tps) else "-", 1.4)

    # prix actuel + trajectoire attendue
    if last is not None:
        ax.plot([n - 1, x0], [last, last], color=AMBER, linewidth=1, linestyle=":", zorder=4)
        ax.scatter([n - 1], [last], color=AMBER, s=28, zorder=7)
        if tps:
            ax.add_patch(FancyArrowPatch((x0 + 1.5, entry), (x0 + 11, tps[0]), arrowstyle="-|>", mutation_scale=16,
                                         color=TEXT, linestyle=(0, (4, 3)), linewidth=1.5, zorder=6))

    lo_y = min([sl, entry, *tps, *(_f(c["low"]) for c in rows)])
    hi_y = max([sl, entry, *tps, *(_f(c["high"]) for c in rows)])
    pad = (hi_y - lo_y) * 0.06 or 1
    ax.set_ylim(lo_y - pad, hi_y + pad)
    ax.set_xlim(-1, x1 + 0.5)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: fmt_price(v, dec)))
    ticks = list(range(0, n, max(1, n // 6)))
    ax.set_xticks(ticks)
    ax.set_xticklabels([(datetime.fromtimestamp(int(rows[i]["epoch"]), timezone.utc) + timedelta(hours=utc_offset_h)).strftime("%d/%m %Hh")
                        for i in ticks])

    # en-tête
    label, col = STATUS.get(status, STATUS["VALID"])
    fig.text(0.03, 0.925, f" {label} ", fontsize=13, fontweight="bold", color=BG, va="center",
             bbox=dict(boxstyle="round,pad=0.35", facecolor=col, edgecolor="none"))
    fig.text(0.155 if status != "PENDING" else 0.18, 0.925, f"{market}  ·  {'BUY ▲' if buy else 'SELL ▼'}", fontsize=17,
             fontweight="bold", color=GREEN if buy else RED, va="center")
    fig.text(0.03, 0.87, f"{subtitle}  ·  {timeframe}" if subtitle else timeframe, fontsize=11, color=MUTED, va="center")
    risk = abs(entry - sl)
    rr = [abs(tp - entry) / risk for tp in tps] if risk else []
    fig.text(0.97, 0.925, "  ".join(f"TP{k} {r:.1f}R" for k, r in enumerate(rr, 1)), fontsize=11, color=MUTED, ha="right", va="center")
    now = datetime.now(timezone.utc) + timedelta(hours=utc_offset_h)
    fig.text(0.03, 0.035, f"{brand}  ·  {now:%d/%m/%Y %H:%M}  ·  Résultats non garantis", fontsize=10, color=MUTED)

    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=BG)
    plt.close(fig)
    return buf.getvalue()


if __name__ == "__main__":
    import sys
    rows = [{"epoch": 1_800_000_000 + i * 3600, "open": 100 + i * 0.1, "high": 100.6 + i * 0.1, "low": 99.5 + i * 0.1,
             "close": 100.3 + i * 0.1} for i in range(70)]
    png = render_position("Test Index", "BUY", 107, 105, [108, 109.5, 111], rows, "VALID", "Dérive")
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > 20000
    if len(sys.argv) > 1:
        open(sys.argv[1], "wb").write(png)
    print("position_chart self-test passed", len(png), "bytes")
