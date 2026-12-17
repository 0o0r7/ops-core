import tempfile
import unittest
from pathlib import Path
from flopops.session_migration import FLOP, replacement_budget, record, finalized_session


def session(**changes):
    return dict(owner='owner', delegate='delegate', spent=2*FLOP,
                epoch_spent=0, allowed_pallets=[list(b'ComputeChannel')], **changes)


class MigrationTests(unittest.TestCase):
    def test_lifetime_consumption_is_subtracted_exactly(self):
        self.assertEqual(replacement_budget(session(), 'owner', 'delegate'), (2*FLOP, 7*FLOP))

    def test_consumed_daily_allowance_cannot_reset(self):
        value = session()
        value['epoch_spent'] = 1
        with self.assertRaises(ValueError):
            replacement_budget(value, 'owner', 'delegate')

    def test_unknown_spend_is_never_zero(self):
        for bad in (None, True, -1, '1.5'):
            value = session()
            value['spent'] = bad
            with self.assertRaises((ValueError, TypeError)):
                replacement_budget(value, 'owner', 'delegate')
        value = session()
        del value['spent']
        with self.assertRaises(KeyError):
            replacement_budget(value, 'owner', 'delegate')

    def test_identity_scope_and_exhaustion_fail_closed(self):
        for key, value in [('owner', 'other'), ('allowed_pallets', []), ('spent', 9*FLOP)]:
            data = session()
            data[key] = value
            with self.assertRaises(ValueError):
                replacement_budget(data, 'owner', 'delegate')

    def test_records_are_immutable(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)
            record(path, 'prepared', {'spent': '2'})
            with self.assertRaises(FileExistsError):
                record(path, 'prepared', {'spent': '0'})

    def test_reads_at_finality_and_refuses_deleted_counters(self):
        class Chain:
            def get_chain_finalised_head(self):
                return 'finalized'
            def query(self, module, storage, args, block_hash):
                assert block_hash == 'finalized'
                return type('Value', (), {'value': None})()
        with self.assertRaisesRegex(ValueError, 'counters_unavailable'):
            finalized_session(Chain(), 'owner', 'delegate')

    def test_success_and_uncertain_revoke_are_not_replayed(self):
        from flopops.session_migration import migrate
        class Owner:
            ss58_address = 'owner'
        class Chain:
            def __init__(self):
                self.value = session()
                self.value.update(active=True, spending_cap=9*FLOP,
                                  per_tx_limit=9*10**17, daily_cap=9*10**17)
                self.calls = []
                self.delete_on_revoke = False
            def get_block_hash(self, number):
                return 'genesis'
            def get_chain_finalised_head(self):
                return 'finalized'
            def query(self, *args, **kwargs):
                return type('Value', (), {'value': self.value})()
            def get_metadata_call_function(self, *args):
                return {'name': args[-1]}
            def compose_call(self, module, method, params):
                return method, params
            def create_signed_extrinsic(self, call, keypair):
                self.call = call
                return type('Tx', (), {'extrinsic_hash': b'1234'})()
            def submit_extrinsic(self, *args, **kwargs):
                method, params = self.call
                self.calls.append(method)
                if method == 'revoke_session':
                    self.value['active'] = False
                    if self.delete_on_revoke:
                        self.value = None
                else:
                    self.value.update(params, active=True, spent=0, epoch_spent=0)
                return type('Receipt', (), {'is_success': True, 'block_hash': 'finalized',
                                           'extrinsic_hash': '0x1234'})()
            def get_block_number(self, block):
                return 42
        for delete in (False, True):
            with self.subTest(delete=delete), tempfile.TemporaryDirectory() as root:
                chain = Chain()
                chain.delete_on_revoke = delete
                directory = Path(root)
                migrate(chain, Owner(), 'delegate', 'prepare', directory)
                if delete:
                    with self.assertRaisesRegex(ValueError, 'counters_unavailable'):
                        migrate(chain, Owner(), 'delegate', 'sign', directory)
                    with self.assertRaisesRegex(ValueError, 'reconciliation_required'):
                        migrate(chain, Owner(), 'delegate', 'sign', directory)
                    self.assertEqual(chain.calls, ['revoke_session'])
                else:
                    migrate(chain, Owner(), 'delegate', 'sign', directory)
                    migrate(chain, Owner(), 'delegate', 'submit', directory)
                    self.assertEqual(chain.value['spending_cap'], 7*FLOP)
                    self.assertEqual(chain.value['per_tx_limit'], 35*10**17)
                    with self.assertRaisesRegex(ValueError, 'reconciliation_required'):
                        migrate(chain, Owner(), 'delegate', 'submit', directory)
                    self.assertEqual(chain.calls, ['revoke_session', 'create_session'])
