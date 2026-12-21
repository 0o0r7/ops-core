"""Lightweight v8 feasibility gate for the hunter loop (exit 0 = feasible)."""
import sys
import time

from substrateinterface import SubstrateInterface
from substrateinterface.utils.hasher import xxh128

OWNER = "5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq"
DELEGATE = "5Es3Efg7WcuH3hz6ifaACTd5dwqLztaQspbTL7p55HqyJ4r9"
MIN_OFFER_ESCROW = 420_000_000_000_000_000
SDK_FEE_CEILING_RAW = 100 * 10**18
EPOCH = 86_400


def retry(fn, tries=10, delay=2.0):
    last = None
    for _ in range(tries):
        try:
            return fn()
        except Exception as exc:
            last = exc
            time.sleep(delay)
    raise last


def main() -> int:
    sub = retry(lambda: SubstrateInterface(url="https://testnet.flop.network/"))
    head = int(retry(lambda: sub.rpc_request("chain_getHeader", []))["result"]["number"], 16)
    s = retry(lambda: sub.query("FlopSessionKeys", "Sessions", params=[OWNER, DELEGATE])).value
    epoch_end = int(s["epoch_start"]) + EPOCH
    budget = int(s["daily_cap"]) if head >= epoch_end else int(s["daily_cap"]) - int(s["epoch_spent"])
    mkey = "0x" + (xxh128(b"TransactionPayment") + xxh128(b"NextFeeMultiplier")).hex()
    raw = retry(lambda: sub.rpc_request("state_getStorageAt", [mkey]))["result"]
    mult = int.from_bytes(bytes.fromhex(raw[2:]), "little") if raw and raw != "0x" else 0
    print("head=%s budget=%.3f mult=%.2f" % (head, budget / 1e18, mult / 1e18))
    if budget < MIN_OFFER_ESCROW:
        print("waiting:session_budget")
        return 2
    if mult <= 0 or mult > SDK_FEE_CEILING_RAW:
        print("waiting:fee_multiplier")
        return 3
    print("feasible")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
