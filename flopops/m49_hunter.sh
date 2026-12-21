#!/usr/bin/env bash
# m49 hunter: in-process settlement loop until one independent spend settles.
# Public repo => Actions minutes are free; every non-winning attempt is fail-closed.
# One-shot doctrine is preserved: an intent is recorded and pushed before any tx.
END=$((SECONDS + 19800))
ATTEMPTS=0
log() { echo "[hunter $(date -u +%H:%M:%S)] $*"; }

commit_state() {
  git config user.name github-actions[bot]
  git config user.email 41898282+github-actions[bot]@users.noreply.github.com
  git add -f state/m49-attempt-v8.json state/m49-result-v8.json 2>/dev/null || true
  for extra in state/m49-pre-escrow-v7.json state/m49-chain-verification-v8.json state/m49-offline-verification-v8.json; do
    if [ -f "$extra" ]; then git add -f "$extra"; fi
  done
  if git diff --cached --quiet; then return 0; fi
  git commit -m "state: hunter $1" >/dev/null 2>&1 || true
  git push origin main >/dev/null 2>&1 || {
    git pull --rebase --autostash origin main >/dev/null 2>&1 || true
    git push origin main >/dev/null 2>&1 || true
  }
}

check_stop() {
python3 - <<'PY'
import json
from pathlib import Path
i = Path('state/m49-attempt-v8.json')
if i.exists():
    p = json.loads(i.read_text())
    if p.get('tx_hash') or p.get('settlement_recorded'):
        print('settled')
        raise SystemExit(0)
r = Path('state/m49-result-v8.json')
if r.exists():
    st = json.loads(r.read_text()).get('status')
    if st not in (None, 'skipped', 'failed', 'unknown'):
        print(st)
        raise SystemExit(0)
raise SystemExit(1)
PY
}

while [ $SECONDS -lt $END ]; do
  git pull --rebase --autostash origin main >/dev/null 2>&1 || true
  if check_stop; then
    log "objective reached or reconciliation pending; stopping"
    commit_state "final"
    exit 0
  fi
  GATE=$(python3 flopops/v8_gate_light.py 2>/dev/null | tail -1)
  if [ "$GATE" != "feasible" ]; then
    log "gate=$GATE"
    sleep 240
    continue
  fi
  rm -f "$RUNNER_TEMP/m49-supplied-offer.json" "$RUNNER_TEMP/m49-selected.json"
  if ! timeout 300 python3 flopops/independent_pick.py --out "$RUNNER_TEMP" --repo-root "$(pwd)"; then
    log "no_candidate"
    sleep 150
    continue
  fi
  # Only start a fresh attempt when enough job time remains to finish it cleanly.
  if [ $((SECONDS + 960)) -ge $((END + 900)) ]; then
    log "time cap guard"
    exit 0
  fi
  ATTEMPTS=$((ATTEMPTS + 1))
  export HUNTER_ATTEMPT=$ATTEMPTS
  python3 - "$ATTEMPTS" <<'PY' || { log "intent refused"; sleep 60; continue; }
import json, os, sys
from pathlib import Path
sel = json.loads((Path(os.environ['RUNNER_TEMP']) / 'm49-selected.json').read_text())
ip = Path('state/m49-attempt-v8.json')
prior = json.loads(ip.read_text()) if ip.exists() else {}
if prior.get('tx_hash') or prior.get('settlement_recorded'):
    raise SystemExit(3)
rp = Path('state/m49-result-v8.json')
if rp.exists() and json.loads(rp.read_text()).get('status') not in (None, 'skipped', 'failed', 'unknown'):
    raise SystemExit(3)
ip.write_text(json.dumps({
    'run_id': str(os.environ.get('GITHUB_RUN_ID', 'hunter')) + ':' + sys.argv[1],
    'status': 'reconciliation_required', 'offer_nonce': sel['nonce'],
    'escrow_planck': sel['escrow_planck'],
    'admission': 'signed_offer_plus_live_endpoint_proof',
    'offer_source': 'independent_miner_registry_verified_offline',
    'previous_attempt_reconciliation': 'state/m49-v7-reconciliation.json'}) + '\n')
print('intent=' + str(sel['nonce']))
PY
  commit_state "intent attempt$ATTEMPTS"
  MINER=$(python3 -c "import json,os;print(json.load(open(os.environ['RUNNER_TEMP']+'/m49-selected.json'))['miner'])")
  ENDPOINT=$(python3 -c "import json,os;print(json.load(open(os.environ['RUNNER_TEMP']+'/m49-selected.json'))['endpoint'])")
  if [ -z "$MINER" ] || [ -z "$ENDPOINT" ]; then log "empty miner/endpoint from selection"; sleep 120; continue; fi
  NONCE=$(python3 -c "import json;print(json.load(open('state/m49-attempt-v8.json'))['offer_nonce'])")
  log "attempt $ATTEMPTS nonce=$NONCE"
  env SESSION_KEY_SEED_HEX="$SESSION_KEY_SEED_HEX" \
      DID_WALLET_ADDRESS=5CvpfskrK48MtfqmH1NQnXHfGWTRBM8Vwo4YzCkQwvKuEbfq \
      FLOP_MODEL_ID=qwen/qwen3-14b \
      FLOP_V7_FUNDED=false \
      FLOP_M49_OFFER_PROOF=true \
      FLOP_INDEPENDENT=1 \
      FLOP_MINER_ACCOUNT="$MINER" \
      FLOP_INDEPENDENT_MINER="$MINER" \
      FLOP_INDEPENDENT_ENDPOINT="$ENDPOINT" \
      FLOP_SUPPLIED_OFFER_PATH="$RUNNER_TEMP/m49-supplied-offer.json" \
      FLOP_OWNER_RESERVE_FLOOR_PLANCK=550000000000000000 \
      FLOP_FEE_CEILING_RAW=100000000000000000000 \
      timeout 600 node flopops/session_spend.mjs > state/m49-result-v8.json 2>/dev/null
  if [ ! -s state/m49-result-v8.json ]; then
    python3 -c "import json;from pathlib import Path;Path('state/m49-result-v8.json').write_text(json.dumps({'status':'unknown','reason':'hunter_runner_ended_without_final','admission':'signed_offer_plus_live_endpoint_proof'})+'\n')"
  fi
  RESULT_STATUS=$(python3 -c "import json;print(json.load(open('state/m49-result-v8.json')).get('status','unknown'))" 2>/dev/null || echo unknown)
  commit_state "result attempt$ATTEMPTS"
  log "attempt $ATTEMPTS status=$RESULT_STATUS"
  case "$RESULT_STATUS" in
    settled|completed|success)
      log "SETTLED - objective reached"
      exit 0 ;;
    skipped|failed)
      sleep 150 ;;
    unknown)
      # Timeout-kill mid-attempt: nonce/limit gates protect the retry; keep hunting.
      log "unknown outcome; retrying after cooldown"
      sleep 240 ;;
    *)
      log "status=$RESULT_STATUS requires reconciliation; stopping"
      exit 1 ;;
  esac
  if [ $ATTEMPTS -ge 120 ]; then
    log "attempt cap"
    exit 0
  fi
done
log "time cap"
exit 0
