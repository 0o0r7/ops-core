"""Fixed one-shot budget for funding the existing m49 session delegate."""

FLOP = 10**18
FUND_AMOUNT = 1_250_000_000_000_000_000
MAX_FUNDING_FEE = 250_000_000_000_000_000
TOTAL_NETWORK_FEE_CAP = 1_500_000_000_000_000_000
RUNTIME_FEE_MULTIPLIER_CAP = 100 * FLOP
FEE_CAP_SPEC_VERSION = 1_014_049


def worst_case_funding_fee(quoted_fee: int, multiplier_raw: int) -> int:
    """Scale the whole quote to the runtime's 100x cap with 10% headroom."""
    if quoted_fee <= 0 or not 0 < multiplier_raw <= RUNTIME_FEE_MULTIPLIER_CAP:
        raise ValueError("fee_quote_invalid")
    numerator = quoted_fee * RUNTIME_FEE_MULTIPLIER_CAP * 11
    denominator = multiplier_raw * 10
    return (numerator + denominator - 1) // denominator


def funding_gate(*, quoted_fee: int, multiplier_raw: int, spec_version: int,
                 owner_free: int, delegate_free: int, existential_deposit: int) -> int:
    """Return the bounded fee or reject before any signing/submission."""
    if spec_version < FEE_CAP_SPEC_VERSION or existential_deposit <= 0:
        raise ValueError("runtime_fee_cap_unverified")
    if delegate_free != 0:
        raise ValueError("delegate_balance_not_zero")
    bound = worst_case_funding_fee(quoted_fee, multiplier_raw)
    if bound > MAX_FUNDING_FEE or FUND_AMOUNT + bound > TOTAL_NETWORK_FEE_CAP:
        raise ValueError("funding_fee_cap_exceeded")
    if owner_free <= FUND_AMOUNT + bound + existential_deposit:
        raise ValueError("owner_balance_insufficient")
    if FUND_AMOUNT <= existential_deposit:
        raise ValueError("delegate_funding_too_small")
    return bound
