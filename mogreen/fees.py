"""Trading fees on the EGX, per order (buy or sell).

From the EFG Hermes brokerage contract, Schedule (1), for an Egyptian client, per side:
  broker 0.30% + custody 0.035% + EGX 0.01% + MCDR 0.01% + investor protection 0.005% + FRA 0.005%
  = 0.365% (stamp duty 0% for Egyptians). Intraday trades: broker 0.10%, so 0.165%.
Real orders on 16 Dec 2026 also cost about EGP 2 each however small (EGP 2.18 on a EGP 122 sell), so
each order costs at least MIN_FEE_EGP. Both are settings the user can change.
"""

FEE_PCT = 0.365
INTRADAY_FEE_PCT = 0.165
MIN_FEE_EGP = 2.0


def fee(value: float, pct: float = FEE_PCT, min_egp: float = MIN_FEE_EGP) -> float:
    """What one order of this value costs in fees."""
    if value <= 0:
        return 0.0
    return max(min_egp, value * pct / 100)


def fee_note(value: float, pct: float = FEE_PCT, min_egp: float = MIN_FEE_EGP) -> float:
    """Fees as a % of the order, for a heads-up on small orders."""
    return 100 * fee(value, pct, min_egp) / value if value > 0 else 0.0
