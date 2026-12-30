"""The pricing-health dashboard: win rate by price band, average margin, discount frequency, and each technician's close rate. Pure; give it estimate rows."""

BANDS = ((0, 500, "under $500"), (500, 1500, "$500 to $1,500"), (1500, 5000, "$1,500 to $5,000"), (5000, float("inf"), "$5,000 and over"))
WON, LOST, OPEN = ("accepted",), ("declined", "expired"), ("sent", "opened")


def _rate(won: int, lost: int) -> float | None:
    return round(won / (won + lost), 4) if won + lost else None


def _counts(rows: list[dict]) -> tuple[int, int]:
    return sum(r["status"] in WON for r in rows), sum(r["status"] in LOST for r in rows)


def pricing_health(estimates: list[dict]) -> dict:
    """Superseded and canceled versions are left out so one job is not counted twice. Open estimates are not wins or losses yet."""
    rows = [e for e in estimates if e["status"] in (*WON, *LOST, *OPEN)]
    bands = []
    for low, high, label in BANDS:
        won, lost = _counts([r for r in rows if low <= r["total"] < high])
        bands.append({"band": label, "won": won, "lost": lost, "win_rate": _rate(won, lost)})
    decided = [r for r in rows if r["status"] in (*WON, *LOST)]
    techs = sorted({r["tech"] for r in rows if r.get("tech")})
    by_tech = []
    for tech in techs:
        won, lost = _counts([r for r in rows if r.get("tech") == tech])
        by_tech.append({"tech": tech, "won": won, "lost": lost, "close_rate": _rate(won, lost)})
    margins = [r["margin"] for r in rows]
    discounted = sum(1 for r in rows if r.get("discount", 0) > 0)
    return {
        "win_rate_by_band": bands,
        "average_margin": round(sum(margins) / len(margins), 4) if margins else None,
        "discount_frequency": round(discounted / len(rows), 4) if rows else None,
        "tech_close_rate": by_tech,
        "decided": len(decided),
        "open": sum(r["status"] in OPEN for r in rows),
    }
