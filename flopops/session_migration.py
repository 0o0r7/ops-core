"""One-shot, fail-closed T6 migration; immutable public evidence only.

Revoke before replacement. A runtime that deletes revoked counters is unsupported:
never reconstruct consumption from a pre-revocation snapshot or assume zero.
"""
import json
from pathlib import Path

FLOP = 10**18
PER_TX = 35 * 10**17
DAILY = 4 * FLOP
LIFETIME = 9 * FLOP


def record(directory, name, data):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / (name + '.json')).open('x', encoding='utf-8') as file:
        json.dump(data, file, indent=2, sort_keys=True)
        file.write('\n')


def load(directory, name):
    return json.loads((directory / (name + '.json')).read_text())


def finalized_session(chain, owner, delegate, block=None):
    block = block or chain.get_chain_finalised_head()
    value = chain.query('FlopSessionKeys', 'Sessions', [owner, delegate], block_hash=block).value
    if not isinstance(value, dict):
        raise ValueError('finalized_session_counters_unavailable')
    return block, value


def counter(session, name):
    value = session[name]  # Missing counters must never default to zero.
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError('invalid_counter')
    if isinstance(value, str) and not value.isdecimal():
        raise ValueError('invalid_counter')
    value = int(value)
    if value < 0:
        raise ValueError('invalid_counter')
    return value


def validate(session, owner, delegate):
    if session['owner'] != owner or session['delegate'] != delegate:
        raise ValueError('session_identity_mismatch')
    scope = session['allowed_pallets']
    def decode(value):
        if isinstance(value, str):
            return bytes.fromhex(value[2:]).decode() if value.startswith('0x') else value
        return bytes(value).decode()
    if [decode(item) for item in scope] != ['ComputeChannel']:
        raise ValueError('session_scope_mismatch')
    spent = counter(session, 'spent')
    if spent > LIFETIME:
        raise ValueError('lifetime_exhausted')
    return spent


def replacement_budget(session, owner, delegate):
    spent = validate(session, owner, delegate)
    # A replacement resets the epoch. Refuse to reset any consumed daily budget.
    if counter(session, 'epoch_spent') != 0:
        raise ValueError('daily_consumption_requires_reconciliation')
    remaining = LIFETIME - spent
    if remaining < PER_TX:
        raise ValueError('remaining_lifetime_below_requested_policy')
    return spent, remaining


def migrate(chain, owner, delegate, stage, directory=Path('state/session-migration')):
    """Called by the credential wrapper; each stage is committed before the next.

    Pending records are written before submission. Any uncertain outcome blocks
    re-entry: there is no resubmission/retry path in this module.
    """
    address = owner.ss58_address
    identity = {'owner': address, 'delegate': delegate, 'genesis': chain.get_block_hash(0)}
    if stage == 'prepare':
        if (directory / 'prepared.json').exists():
            raise ValueError('migration_already_prepared')
        block, session = finalized_session(chain, address, delegate)
        spent, _ = replacement_budget(session, address, delegate)
        if session['active'] is not True or counter(session, 'spending_cap') != LIFETIME:
            raise ValueError('original_session_policy_mismatch')
        if counter(session, 'per_tx_limit') != 9 * 10**17 or counter(session, 'daily_cap') != 9 * 10**17:
            raise ValueError('original_session_policy_mismatch')
        for call in ('revoke_session', 'create_session'):
            if not chain.get_metadata_call_function('FlopSessionKeys', call):
                raise ValueError('migration_runtime_unsupported')
        record(directory, 'prepared', {**identity, 'finalized_block_hash': block,
               'spent_planck': str(spent), 'lifetime_ceiling_planck': str(LIFETIME)})
        return 'prepared'

    prepared = load(directory, 'prepared')
    if any(prepared[key] != value for key, value in identity.items()):
        raise ValueError('migration_identity_mismatch')
    if stage == 'sign':
        # This workflow stage performs the revocation, not an offline signature.
        if (directory / 'revoke-pending.json').exists():
            raise ValueError('reconciliation_required')
        _, session = finalized_session(chain, address, delegate)
        replacement_budget(session, address, delegate)
        if session['active'] is not True:
            raise ValueError('original_session_inactive')
        call = chain.compose_call('FlopSessionKeys', 'revoke_session', {'delegate': delegate})
        tx = chain.create_signed_extrinsic(call=call, keypair=owner)
        record(directory, 'revoke-pending', {**identity, 'tx_hash': '0x' + tx.extrinsic_hash.hex(),
                                          'status': 'reconciliation_required'})
        receipt = chain.submit_extrinsic(tx, wait_for_inclusion=True, wait_for_finalization=True)
        if not receipt.is_success:
            raise ValueError('revoke_failed')
        block, revoked = finalized_session(chain, address, delegate, receipt.block_hash)
        spent, remaining = replacement_budget(revoked, address, delegate)
        if revoked['active'] is not False or spent < int(prepared['spent_planck']):
            raise ValueError('revoked_counters_not_preserved')
        record(directory, 'revoked', {**identity, 'block_hash': block,
               'tx_hash': receipt.extrinsic_hash, 'spent_planck': str(spent),
               'remaining_planck': str(remaining)})
        return 'revoked'

    if stage != 'submit':
        raise ValueError('invalid_migration_stage')
    revoked = load(directory, 'revoked')
    if (directory / 'create-pending.json').exists():
        raise ValueError('reconciliation_required')
    _, session = finalized_session(chain, address, delegate)
    spent, remaining = replacement_budget(session, address, delegate)
    if session['active'] is not False or str(spent) != revoked['spent_planck']:
        raise ValueError('revoked_state_changed')
    if str(remaining) != revoked['remaining_planck']:
        raise ValueError('remaining_budget_mismatch')
    call = chain.compose_call('FlopSessionKeys', 'create_session', {
        'delegate': delegate, 'spending_cap': remaining, 'per_tx_limit': PER_TX,
        'daily_cap': DAILY, 'duration_blocks': 864000,
        'allowed_pallets': [list(b'ComputeChannel')]})
    tx = chain.create_signed_extrinsic(call=call, keypair=owner)
    record(directory, 'create-pending', {**identity, 'tx_hash': '0x' + tx.extrinsic_hash.hex(),
                                      'status': 'reconciliation_required'})
    receipt = chain.submit_extrinsic(tx, wait_for_inclusion=True, wait_for_finalization=True)
    if not receipt.is_success:
        raise ValueError('replacement_failed')
    block, current = finalized_session(chain, address, delegate, receipt.block_hash)
    validate(current, address, delegate)
    if (current['active'] is not True or counter(current, 'spending_cap') != remaining
            or counter(current, 'per_tx_limit') != PER_TX or counter(current, 'daily_cap') != DAILY
            or counter(current, 'spent') != 0 or counter(current, 'epoch_spent') != 0):
        raise ValueError('replacement_policy_not_confirmed')
    record(directory, 'registered', {**identity, 'status': 'registered',
           'block_hash': block, 'block_number': chain.get_block_number(block),
           'tx_hash': receipt.extrinsic_hash, 'carried_spent_planck': str(spent),
           'session_cap_planck': str(remaining), 'lifetime_ceiling_planck': str(LIFETIME),
           'per_tx_flop': '3.5', 'daily_flop': '4', 'scope': 'ComputeChannel'})
    return 'registered'
