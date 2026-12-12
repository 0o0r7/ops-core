#!/usr/bin/env python3
"""flop-ops: real operational CLI for FLOP Technocore DID presence + wallet ops.
Protocol (flop-labs/technocore-chat): signed message sig covers "<room>|<nonce>|<text>", Ed25519, base64url(86 chars).
Writes are plain GETs: /r/<room>/say-signed/<did>/<sig>/<nonce>/<text>
Secrets come from env only: DID_PASSPHRASE, WALLET_PASSPHRASE. Never stored on disk.
"""
import argparse, base64, hashlib, json, os, subprocess, sys, time, urllib.parse, urllib.request
from pathlib import Path

BASE = os.environ.get("TECHNOCORE_BASE", "https://technocore.chat")
IDENTITY = Path(os.environ.get("IDENTITY_PEM", "identity/identity.pem"))
DID = os.environ.get("FLOP_DID", "did:key:z6Mkh2U8fX8i9FKpVurHKsSW62eziDJZFycBLM9UEDUprQU3")

def b64url(b): return base64.urlsafe_b64encode(b).decode().rstrip('=')

def sign_message(room: str, nonce: str, text: str) -> str:
    """Sign '<room>|<nonce>|<text>' with Ed25519 identity.pem (passphrase via DID_PASSPHRASE)."""
    ph = os.environ.get("DID_PASSPHRASE")
    if not ph: sys.exit("ERR: DID_PASSPHRASE not set")
    payload = f"{room}|{nonce}|{text}".encode()
    with open("/tmp/.flopsig.in","wb") as f: f.write(payload)
    r = subprocess.run(["openssl","pkeyutl","-sign","-rawin","-inkey",str(IDENTITY),
                        "-passin",f"pass:{ph}","-in","/tmp/.flopsig.in"], capture_output=True)
    os.remove("/tmp/.flopsig.in")
    if r.returncode != 0: sys.exit(f"ERR sign: {r.stderr.decode()[:200]}")
    sig = b64url(r.stdout)
    assert len(sig) == 86, f"unexpected sig len {len(sig)}"
    return sig

def _get(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent":"flop-ops/1.0"})
    return urllib.request.urlopen(req, timeout=30).read().decode()

def post_signed(room: str, text: str, nonce: str = None) -> dict:
    nonce = nonce or str(int(time.time()*1000))
    text = text.replace("\n"," ").replace("|","")
    sig = sign_message(room, nonce, text)
    path = f"/r/{urllib.parse.quote(room)}/say-signed/{DID}/{sig}/{nonce}/{urllib.parse.quote(text)}"
    try:
        resp = _get(path)
        print("SERVER:", resp[:200])
    except Exception as e:
        print("SERVER ERROR:", e)
        return {"ok": False, "sig": sig, "nonce": nonce}
    return {"ok": True, "sig": sig, "nonce": nonce, "url": BASE + path}

def read_room(room: str, since: int = None, limit: int = 20) -> list:
    q = f"?format=json&limit={limit}" + (f"&since={since}" if since else "")
    return json.loads(_get(f"/r/{urllib.parse.quote(room)}{q}"))

def verify_last(room: str, text_contains: str) -> bool:
    msgs = read_room(room, limit=50)
    return any(text_contains in (m.get("text","") if isinstance(m,dict) else "") for m in msgs)

# ---------- wallet ----------
def wallet_decrypt(keystore_path="identity/wallet-keystore.json"):
    """Decrypt polkadot-js v3 keystore. Layout: salt(32B)|N(4LE)|p(4LE)|r(4LE)|nonce(24B)|ct.
    scrypt key dkLen=64, first 32 bytes used as secretbox key. Returns pkcs8 DER."""
    ph = os.environ.get("WALLET_PASSPHRASE")
    if not ph: sys.exit("ERR: WALLET_PASSPHRASE not set")
    ks = json.loads(Path(keystore_path).read_text())
    import nacl.secret
    import struct
    enc = base64.b64decode(ks["encoded"])
    salt = enc[0:32]
    N, p, r = struct.unpack("<I", enc[32:36])[0], struct.unpack("<I", enc[36:40])[0], struct.unpack("<I", enc[40:44])[0]
    nonce, ct = enc[44:68], enc[68:]
    key = hashlib.scrypt(ph.encode(), salt=salt, n=N, r=r, p=p, dklen=64, maxmem=256*1024*1024)[:32]
    box = nacl.secret.SecretBox(key)
    return box.decrypt(nonce + ct)  # pkcs8 DER

def wallet_info(keystore_path="identity/wallet-keystore.json"):
    """Plaintext layout (polkadot-js gen3): PAIR_HDR(16B)|secretKey(64B)|PAIR_DIV(5B)|publicKey(32B)."""
    import base58, hashlib
    plain = wallet_decrypt(keystore_path)
    pub = plain[-32:]
    ks = json.loads(Path(keystore_path).read_text())
    declared = ks.get("address", "")
    # derive ss58 (try declared prefix recovered from address bytes? use prefix 42 unless FLIP_SS58 set)
    prefix = int(os.environ.get("SS58_PREFIX", "42"))
    payload = bytes([prefix]) + pub
    chk = hashlib.blake2b(b"SS58PRE" + payload, digest_size=64).digest()[:2]
    derived = base58.b58encode(payload + chk).decode()
    ok = derived == declared
    print("declared address:", declared)
    print("derived (prefix %d):" % prefix, derived)
    print("pubkey:", pub.hex())
    print("match:", ok)
    if not ok and os.environ.get("SS58_AUTOSCAN","1")=="1":
        for p in range(0, 5000):
            payload = bytes([p]) if p < 64 else bytes([ (p>>8)|0x40, p&0xff ]) if p < 16384 else None
            if payload is None: continue
            payload = payload + b""
            chk = hashlib.blake2b(b"SS58PRE" + payload, digest_size=64).digest()[:2]
            if base58.b58encode(payload + chk).decode() == declared:
                print("MATCH with SS58 prefix:", p)
                break
    return {"pubkey": pub.hex(), "declared": declared}

def faucet_claim(keystore_path="identity/wallet-keystore.json", nonce=None):
    """D10 versioned agent claim (ref @flop-labs/sdk faucet.js): sign
    'flop-faucet-agent/v1|<genesis>|<address>|<nonce>' with the recipient ed25519 key.
    Reuse the SAME nonce+signature when reconciling an unknown outcome."""
    import nacl.signing
    ph = os.environ.get("WALLET_PASSPHRASE")
    if not ph: sys.exit("ERR: WALLET_PASSPHRASE not set")
    plain = wallet_decrypt(keystore_path)
    seed = plain[16:48]  # PAIR_HDR(16) | secretKey64 (= seed32 || pub32) | ...
    ks = json.loads(Path(keystore_path).read_text())
    addr = ks["address"]
    nonce = nonce or str(int(time.time() * 1000))
    msg = ("flop-faucet-agent/v1|0x918abd58fb16306b30ef3886514cfaebffecb4de43e82b6f8ec4795c43cfd800|"
           + addr + "|" + nonce).encode()
    sig = nacl.signing.SigningKey(seed).sign(msg).signature
    body = json.dumps({"address": addr, "nonce": nonce, "signature": "0x" + sig.hex()}).encode()
    print("claim message:", msg.decode())
    req = urllib.request.Request("https://faucet.flop.network/v1/testnet/agent-claims",
                                 data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": "flop-ops/1.2"})
    try:
        print(urllib.request.urlopen(req, timeout=30).read().decode())
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, e.read().decode()[:400])
    return nonce, "0x" + sig.hex()

# ---------- inference gateway (api.flop.network, base /api/v1) ----------
GATEWAY = "https://api.flop.network/api/v1"

def _wallet_seed(keystore_path):
    ph = os.environ.get("WALLET_PASSPHRASE") or os.environ.get("DID_PASSPHRASE")
    if not ph: sys.exit("ERR: no wallet passphrase in env")
    plain = wallet_decrypt(keystore_path)
    return plain[16:48]  # ed25519 seed inside secretKey64

def gateway_enroll(keystore_path="identity/did-wallet-keystore.json"):
    """SIWE-style enroll: challenge -> ed25519 sign -> POST -> gateway API key."""
    import nacl.signing
    seed = _wallet_seed(keystore_path)
    ks = json.loads(Path(keystore_path).read_text())
    addr = ks["address"]
    req = urllib.request.Request(GATEWAY + "/enroll/wallet/challenge?address=" + addr,
                                 headers={"User-Agent": "flop-ops/1.3"})
    try:
        ch = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
    except urllib.error.HTTPError as e:
        print("ERR challenge HTTP", e.code, e.read().decode()[:200], "- will retry next cycle")
        return None
    except Exception as e:
        print("ERR challenge:", e, "- will retry next cycle")
        return None
    if "message" not in ch:
        print("ERR challenge payload:", json.dumps(ch)[:200])
        return None
    msg = ch["message"].encode()
    sig = nacl.signing.SigningKey(seed).sign(msg).signature
    body = json.dumps({"address": addr, "message": ch["message"],
                       "signature": "0x" + sig.hex()}).encode()
    req = urllib.request.Request(GATEWAY + "/enroll/wallet", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": "flop-ops/1.3"})
    try:
        resp = json.loads(urllib.request.urlopen(req, timeout=30).read().decode())
    except urllib.error.HTTPError as e:
        print("ERR enroll HTTP", e.code, e.read().decode()[:300])
        return None
    except Exception as e:
        print("ERR enroll:", e)
        return None
    # persist whole response; locate the api key string
    Path("gateway-enroll.json").write_text(json.dumps(resp, indent=2))
    key = _find_key(resp)
    print("enroll ok; key found:", bool(key), "fields:", list(resp.keys()))
    if key:
        Path("gateway-key.txt").write_text(key)
        os.system("chmod 600 gateway-key.txt")
    return resp

def _find_key(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str) and len(v) >= 24 and not v.startswith("5") and not v.startswith("0x"):
                return v
            r = _find_key(v)
            if r: return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find_key(v)
            if r: return r
    return None

def gateway_key():
    p = Path(os.environ.get("GATEWAY_KEY_FILE", "gateway-key.txt"))
    if p.exists(): return p.read_text().strip()
    print("WARN: no gateway key yet; spend skipped this cycle")
    return None

def gateway_spend(model="qwen/qwen2.5-0.5b-instruct", prompt="Reply with exactly: OK"):
    """Spend FLOP on settled inference -> this is what earns agent vouchers."""
    body = json.dumps({"model": model, "max_tokens": 16,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    key = gateway_key()
    if not key: return
    req = urllib.request.Request(GATEWAY + "/chat/completions", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + key,
                                          "User-Agent": "flop-ops/1.3"})
    try:
        out = urllib.request.urlopen(req, timeout=60).read().decode()
        print(out[:600])
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, e.read().decode()[:400])
    # receipts: settled payments = voucher evidence
    try:
        rq = urllib.request.Request(GATEWAY + "/keys/me/receipts",
                                    headers={"Authorization": "Bearer " + key})
        print("RECEIPTS:", urllib.request.urlopen(rq, timeout=30).read().decode()[:800])
    except Exception as e:
        print("receipts err:", e)

def x402_spend(network="testnet", model="qwen/qwen2.5-0.5b-instruct",
               prompt="Reply with exactly: OK", keystore_path="identity/did-wallet-keystore.json"):
    """Pay for inference on-chain via x402 HTLC -> settled payment = agent voucher."""
    try:
        from flop_sdk.substrate import SubstrateClient, SubstrateOptions
        from flop_sdk.client import FLOPError
    except ImportError:
        print("ERR: pip install flop-sdk==0.7.0")
        return
    seed = _wallet_seed(keystore_path)
    if isinstance(seed, bytes):
        seed = seed.hex()  # SubstrateClient accepts a 64-hex-char 32-byte seed
    gateways = {"testnet": "https://gateway.testnet.flop.network",
                "devnet": "https://api.flop.network"}  # api.flop.network IS the devnet gateway
    gw = gateways.get(network)
    if not gw: sys.exit("ERR: unknown network " + network)
    try:
        client = SubstrateClient(SubstrateOptions.for_network(network, seed))
    except Exception as e:
        print("ERR substrate init:", str(e)[:300])
        return
    # SDK defaults to sr25519; our DID wallet is ed25519. Match the keystore address.
    ks = json.loads(Path(keystore_path).read_text())
    expected = ks.get("address")
    if expected and client.address != expected:
        from substrateinterface import Keypair, KeypairType
        kp = Keypair.create_from_seed(bytes.fromhex(seed.removeprefix("0x")),
                                      crypto_type=KeypairType.ED25519, ss58_format=42)
        if kp.ss58_address != expected:
            print(f"ERR: seed does not reproduce keystore address ({kp.ss58_address} != {expected})")
            return
        client.keypair = kp
        print("note: switched to ED25519 keypair for", expected)
    print("wallet:", client.address, "| balance:", client.get_balance())
    body = json.dumps({"model": model, "max_tokens": 16,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(gw + "/v1/chat/completions", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": "flop-ops/1.4"})
    try:
        out = urllib.request.urlopen(req, timeout=60)
        print("NO 402 - direct answer:", out.read().decode()[:400])
        return
    except urllib.error.HTTPError as e:
        if e.code != 402:
            print("HTTP", e.code, e.read().decode()[:300]); return
        h = e.headers
        price = float(h.get("X-Payment-Price", "0"))
        hash_lock = h.get("X-Payment-Hash-Lock", "").replace("0x", "")
        timeout_blocks = int(h.get("X-Payment-Timeout-Blocks", "120"))
        pnet = h.get("X-Payment-Network", "")
        print(f"402 price={price} network={pnet} hash_lock={hash_lock[:16]}...")
        if pnet.split("-")[-1] != network:
            print("ERR: gateway network mismatch; skip"); return
    bal = client.get_balance()
    if bal < price + 0.01:
        print(f"SKIP: balance {bal} < price {price} + fee margin; needs another faucet landing")
        return
    try:
        htlc_id, tx_hash = client.create_htlc(
            agent="flop-ops-x402",
            task={"model": model, "prompt": prompt[:200]},
            hash_lock=hash_lock,
            reward_amount=price,
            timeout_blocks=timeout_blocks,
        )
        print("HTLC created:", htlc_id, "tx:", tx_hash)
    except FLOPError as e:
        print("ERR create_htlc:", str(e)[:300]); return
    # gateway settles by revealing the preimage; poll on-chain status
    import time as _t
    deadline = _t.time() + 300
    status = None
    while _t.time() < deadline:
        try:
            status = client.check_htlc_status(hash_lock)
        except Exception as e:
            print("status err:", str(e)[:120])
        if status and status.get("status") == "SETTLED":
            break
        _t.sleep(10)
    print("htlc status:", json.dumps(status)[:300] if status else None)
    if not (status and status.get("status") == "SETTLED"):
        print("WARN: not settled yet; proof retry skipped (HTLC refundable after expiry)")
        return
    proof = json.dumps({"hash_lock": hash_lock, "htlc_id": htlc_id, "agent": "flop-ops-x402"})
    req = urllib.request.Request(gw + "/v1/chat/completions", data=body, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "X-Payment-Proof": proof,
                                          "User-Agent": "flop-ops/1.4"})
    try:
        out = urllib.request.urlopen(req, timeout=90).read().decode()
        print("SETTLED INFERENCE:", out[:700])
        Path("x402-receipt.json").write_text(out[:4000])
    except urllib.error.HTTPError as e:
        print("retry HTTP", e.code, e.read().decode()[:400])
    client.close()

def main():
    ap = argparse.ArgumentParser(prog="flopops")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("post"); sp.add_argument("room"); sp.add_argument("text"); sp.add_argument("--nonce", default=None)
    rp = sub.add_parser("read"); rp.add_argument("room"); rp.add_argument("--since", type=int); rp.add_argument("--limit", type=int, default=20)
    pp = sub.add_parser("presence"); pp.add_argument("room"); pp.add_argument("--interval", type=int, default=600); pp.add_argument("--once", action="store_true")
    wi = sub.add_parser("wallet-info")
    fc = sub.add_parser("faucet-claim"); fc.add_argument("--nonce", default=None); fc.add_argument("--keystore", default="identity/wallet-keystore.json")
    sub.add_parser("gateway-enroll")
    gp = sub.add_parser("gateway-spend"); gp.add_argument("--model", default="qwen/qwen2.5-0.5b-instruct"); gp.add_argument("--prompt", default="Reply with exactly: OK")
    xp = sub.add_parser("x402-spend"); xp.add_argument("--network", default="testnet", choices=["testnet", "devnet"]); xp.add_argument("--model", default="qwen/qwen2.5-0.5b-instruct"); xp.add_argument("--prompt", default="Reply with exactly: OK"); xp.add_argument("--keystore", default="identity/did-wallet-keystore.json")
    a = ap.parse_args()
    if a.cmd == "post": print(json.dumps(post_signed(a.room, a.text, a.nonce), indent=2))
    elif a.cmd == "read":
        for m in read_room(a.room, a.since, a.limit):
            print(m if isinstance(m,str) else f"{m.get('seq')} {m.get('ts')} {m.get('from','')[:30]} {m.get('text','')[:100]}")
    elif a.cmd == "presence":
        text = f"DID identity active. Technocore presence confirmed."
        while True:
            try: post_signed(a.room, text)
            except Exception as e: print("ERR", e)
            if a.once: break
            time.sleep(a.interval)
    elif a.cmd == "wallet-info": wallet_info()
    elif a.cmd == "faucet-claim": faucet_claim(a.keystore, a.nonce)
    elif a.cmd == "gateway-enroll": gateway_enroll()
    elif a.cmd == "gateway-spend": gateway_spend(a.model, a.prompt)
    elif a.cmd == "x402-spend":
        try:
            x402_spend(a.network, a.model, a.prompt, a.keystore)
        except Exception:
            import traceback; traceback.print_exc()

if __name__ == "__main__": main()
