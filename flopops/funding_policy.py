"""Fixed one-shot budget for funding the existing m49 session delegate."""

FLOP = 10**18
FUND_AMOUNT = 1_250_000_000_000_000_000
MAX_FUNDING_FEE = 250_000_000_000_000_000
TOTAL_NETWORK_FEE_CAP = 1_500_000_000_000_000_000
RUNTIME_FEE_MULTIPLIER_CAP = 100 * FLOP
FEE_CAP_SPEC_VERSION = 1_014_049
V7_AMOUNT = 2_300_000_000_000_000_000
V7_INITIAL_DELEGATE = 957_509_731_116_889_575
V7_MIN_OWNER = 3_725_000_000_000_000_000 + 900_000_000_000_000_000 + V7_AMOUNT + MAX_FUNDING_FEE
V7_OWNER = "5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq"
V7_DELEGATE = "5Es3Efg7WcuH3hz6ifaACTd5dwqLztaQspbTL7p55HqyJ4r9"
PREVIOUS_TRANSFER = "0x1c06b842e9b4d542ca9271b2bb3d9735675a2a22ef682b7bd6733a49f74a1e1d"


def v7_funding_allowed(previous: dict, registration: dict, genesis: str) -> bool:
    """Bind the one-time top-up to the funded Testnet registration."""
    identity = dict(owner=V7_OWNER, delegate=V7_DELEGATE, genesis=genesis, network="testnet")
    return (all(row.get(k) == v for row in (previous, registration) for k, v in identity.items())
            and registration.get("status") == "registered"
            and registration.get("scope") == "ComputeChannel"
            and registration.get("per_tx_flop") == registration.get("daily_flop") == "0.9"
            and registration.get("lifetime_flop") == "9"
            and previous.get("status") == "funded"
            and previous.get("tx_hash") == PREVIOUS_TRANSFER
            and previous.get("amount_planck") == str(FUND_AMOUNT)
            and previous.get("block_number") == 1542314)


def worst_case_funding_fee(quoted_fee: int, multiplier_raw: int) -> int:
    """Scale the whole quote to the runtime's 100x cap with 10% headroom."""
    if quoted_fee <= 0 or not 0 < multiplier_raw <= RUNTIME_FEE_MULTIPLIER_CAP:
        raise ValueError("fee_quote_invalid")
    numerator = quoted_fee * RUNTIME_FEE_MULTIPLIER_CAP * 11
    denominator = multiplier_raw * 10
    return (numerator + denominator - 1) // denominator


def funding_gate(*, quoted_fee: int, multiplier_raw: int, spec_version: int,
                 owner_free: int, delegate_free: int, existential_deposit: int,
                 v7: bool = False) -> int:
    """Return the bounded fee or reject before any signing/submission."""
    if spec_version < FEE_CAP_SPEC_VERSION or existential_deposit <= 0:
        raise ValueError("runtime_fee_cap_unverified")
    amount = V7_AMOUNT if v7 else FUND_AMOUNT
    if delegate_free != (V7_INITIAL_DELEGATE if v7 else 0):
        raise ValueError("delegate_balance_changed" if v7 else "delegate_balance_not_zero")
    bound = worst_case_funding_fee(quoted_fee, multiplier_raw)
    if bound > MAX_FUNDING_FEE or (not v7 and amount + bound > TOTAL_NETWORK_FEE_CAP):
        raise ValueError("funding_fee_cap_exceeded")
    if (v7 and owner_free < V7_MIN_OWNER) or owner_free <= amount + bound + existential_deposit:
        raise ValueError("owner_balance_insufficient")
    if amount <= existential_deposit:
        raise ValueError("delegate_funding_too_small")
    return bound

V8_AMOUNT = 1_600_000_000_000_000_000
V8_EXPECTED_DELEGATE = 2_364_892_722_565_101_144
V8_MAX_FEE = 2_000_000_000_000_000_000


def v8_funding_gate(*, quoted_fee: int, multiplier_raw: int, owner_free: int,
                    delegate_free: int, existential_deposit: int) -> int:
    """One bounded 1.6 FLOP top-up of the active funded delegate; reject before signing."""
    if quoted_fee <= 0 or not 0 < multiplier_raw <= RUNTIME_FEE_MULTIPLIER_CAP:
        raise ValueError("fee_quote_invalid")
    bound = worst_case_funding_fee(quoted_fee, multiplier_raw)
    if bound > V8_MAX_FEE:
        raise ValueError("funding_fee_cap_exceeded")
    # The active delegate legitimately drifts by small network-fee amounts between
    # runs; accept a bounded band instead of an exact snapshot so the bounded top-up
    # stays usable while still rejecting unexpected large balance changes.
    if not (V8_EXPECTED_DELEGATE - 500_000_000_000_000_000
            <= delegate_free <= V8_EXPECTED_DELEGATE + 500_000_000_000_000_000):
        raise ValueError("delegate_balance_changed")
    if owner_free <= V8_AMOUNT + bound + existential_deposit:
        raise ValueError("owner_balance_insufficient")
    if V8_AMOUNT <= existential_deposit:
        raise ValueError("delegate_funding_too_small")
    return bound


V9_AMOUNT = 1_600_000_000_000_000_000
V9_MAX_FEE = 2_000_000_000_000_000_000


def v9_funding_gate(*, quoted_fee: int, multiplier_raw: int, owner_free: int,
                    delegate_free: int, existential_deposit: int) -> int:
    """One bounded 1.6 FLOP re-provision of the owner-drained delegate.

    The delegate was drained to an exact zero by owner directive (tx
    0x74fa8ba7..., included in block 2105040, 2026-12-28). This gate accepts
    only the drained state (zero up to a dust band), so it can never top up a
    delegate that holds unexpected funds; a delegate that drifted positive
    must be drained again first. The re-provisioned balance covers the
    session-spend fee reserve (open + wrapped timeout), not the channel
    escrow, which is always paid from the owner.
    """
    if quoted_fee <= 0 or not 0 < multiplier_raw <= RUNTIME_FEE_MULTIPLIER_CAP:
        raise ValueError("fee_quote_invalid")
    bound = worst_case_funding_fee(quoted_fee, multiplier_raw)
    if bound > V9_MAX_FEE:
        raise ValueError("funding_fee_cap_exceeded")
    if not (0 <= delegate_free <= 500_000_000_000_000_000):
        raise ValueError("delegate_balance_changed")
    if owner_free <= V9_AMOUNT + bound + existential_deposit:
        raise ValueError("owner_balance_insufficient")
    if V9_AMOUNT <= existential_deposit:
        raise ValueError("delegate_funding_too_small")
    return bound
