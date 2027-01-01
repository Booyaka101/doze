import copy
from decimal import Decimal
import io
import json
import unittest
from unittest.mock import patch
import zipfile

from doze.close import (
    csv_output,
    profile,
    reconcile,
    reconcile_subset_payouts,
    subset_sum_exact,
)
from doze.close_demo import BANK_HEADERS, MAPPING, PAYMENT_HEADERS, demo
from doze.close_inference import (
    synthesize_counterexample_witness,
    synthesize_role_probe_witnesses,
)
from doze.close_workflow import (
    ED25519_AVAILABLE,
    SCHEME_ED25519_DSSE,
    SCHEME_HASH_CHAIN,
    SCHEME_HMAC_SHA256,
    build_chained_year_packet,
    dsse_pae,
    export_chained_year_zip,
    generate_ed25519_keypair,
    verify_chained_year_packet,
    workflow,
)
from doze.engine import SafetyError


class SubsetSumReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.contract = profile(MAPPING, PAYMENT_HEADERS, BANK_HEADERS)

    def test_subset_sum_exact_handles_unique_negative_refunds_and_rejects_floats(self):
        items = [
            {'id': 'B1', 'amount': Decimal('100.10')},
            {'id': 'B2', 'amount': Decimal('45.25')},
            {'id': 'B3', 'amount': Decimal('-15.35')},
            {'id': 'B4', 'amount': Decimal('200.00')},
        ]
        res = subset_sum_exact(items, Decimal('130.00'))
        self.assertEqual(res['status'], 'unique')
        self.assertEqual([x['id'] for x in res['solutions'][0]], ['B1', 'B2', 'B3'])

        # Reject floats strictly so rounding can never sneak in.
        with self.assertRaisesRegex(SafetyError, 'Decimal'):
            subset_sum_exact(items, 130.0)
        with self.assertRaisesRegex(SafetyError, 'Decimal'):
            subset_sum_exact([{'id': 'X', 'amount': 12.34}], Decimal('12.34'))

    def test_subset_sum_exact_flags_ambiguous_multi_solutions_and_bounds(self):
        ambiguous_items = [
            {'id': 'A', 'amount': Decimal('10.00')},
            {'id': 'B', 'amount': Decimal('20.00')},
            {'id': 'C', 'amount': Decimal('30.00')},
        ]
        res = subset_sum_exact(ambiguous_items, Decimal('30.00'))
        self.assertEqual(res['status'], 'ambiguous')
        self.assertEqual(len(res['solutions']), 2)

        too_many = [{'id': f'I{i}', 'amount': Decimal('1.00')} for i in range(10)]
        bounded = subset_sum_exact(too_many, Decimal('5.00'), max_items=5)
        self.assertEqual(bounded['status'], 'bounded_out')
        self.assertEqual(bounded['items_considered'], 10)

        state_bounded = subset_sum_exact(too_many, Decimal('5.50'), max_items=10, max_states=3)
        self.assertEqual(state_bounded['status'], 'bounded_out')

    def test_reconcile_subset_payouts_n_to_1_unique_currency_isolated_and_overlap_demoted(self):
        payments_csv = csv_output(PAYMENT_HEADERS, [
            ['S1', 'BATCH-A', '100.00', '3.00', 'USD'],   # net 97.00
            ['S2', 'BATCH-B', '50.00', '1.50', 'USD'],    # net 48.50
            ['S3', 'BATCH-C', '25.00', '0.50', 'USD'],    # net 24.50
            ['S4', 'BATCH-EUR', '97.00', '0.00', 'EUR'],  # net 97.00 EUR (must never mix with USD)
        ])
        bank_csv = csv_output(BANK_HEADERS, [
            ['BK-1', 'PAYOUT-CONSOLIDATED', '145.50', 'USD'],  # uniquely BATCH-A (97.00) + BATCH-B (48.50)
        ])
        report = reconcile_subset_payouts(self.contract, payments_csv, bank_csv)
        self.assertEqual(report['format'], 'doze-close-subset-v1')
        self.assertEqual(len(report['consolidated_payouts']), 1)
        entry = report['consolidated_payouts'][0]
        self.assertEqual(entry['status'], 'unique')
        self.assertEqual([x['batch'] for x in entry['solutions'][0]], ['BATCH-A', 'BATCH-B'])

        # Two orphan payouts claiming overlapping BATCH-A must both be demoted to ambiguous.
        bank_overlap = csv_output(BANK_HEADERS, [
            ['BK-1', 'PAYOUT-1', '145.50', 'USD'],  # BATCH-A + BATCH-B
            ['BK-2', 'PAYOUT-2', '121.50', 'USD'],  # BATCH-A + BATCH-C
        ])
        overlap_report = reconcile_subset_payouts(self.contract, payments_csv, bank_overlap)
        self.assertEqual([c['status'] for c in overlap_report['consolidated_payouts']], ['ambiguous', 'ambiguous'])
        for c in overlap_report['consolidated_payouts']:
            self.assertIn('overlaps', c['reason'])

        # EUR batch must not satisfy a USD orphan transfer.
        bank_usd_only = csv_output(BANK_HEADERS, [
            ['BK-3', 'PAYOUT-WRONG-CCY', '97.00', 'EUR'],
        ])
        eur_report = reconcile_subset_payouts(self.contract, payments_csv, bank_usd_only)
        self.assertEqual(eur_report['consolidated_payouts'][0]['status'], 'unique')
        self.assertEqual([x['batch'] for x in eur_report['consolidated_payouts'][0]['solutions'][0]], ['BATCH-EUR'])

    def test_reconcile_subset_payouts_identifies_unique_vs_ambiguous_partial_refund(self):
        # Batch M1 has 3 payments: net 50.00, 30.00, 19.99 (total 99.99).
        # Bank received 80.00 -> uniquely explains holding/refunding S3 (19.99).
        payments_csv = csv_output(PAYMENT_HEADERS, [
            ['S1', 'BATCH-M1', '52.00', '2.00', 'USD'],
            ['S2', 'BATCH-M1', '31.00', '1.00', 'USD'],
            ['S3', 'BATCH-M1', '20.99', '1.00', 'USD'],
            # Batch M2 has two identical-net items (40.00 each); bank received 40.00 -> ambiguous!
            ['S4', 'BATCH-M2', '41.00', '1.00', 'USD'],
            ['S5', 'BATCH-M2', '41.00', '1.00', 'USD'],
        ])
        bank_csv = csv_output(BANK_HEADERS, [
            ['BK-M1', 'BATCH-M1', '80.00', 'USD'],
            ['BK-M2', 'BATCH-M2', '40.00', 'USD'],
        ])
        report = reconcile_subset_payouts(self.contract, payments_csv, bank_csv)
        by_batch = {p['batch']: p for p in report['partial_matches']}
        self.assertEqual(by_batch['BATCH-M1']['status'], 'unique')
        self.assertEqual(by_batch['BATCH-M1']['excluded_payment_ids'], [['S3']])
        self.assertEqual(by_batch['BATCH-M2']['status'], 'ambiguous')
        self.assertEqual(len(by_batch['BATCH-M2']['excluded_payment_ids']), 2)


class CounterexampleWitnessTests(unittest.TestCase):
    def test_synthesizes_counterexamples_for_arbitrary_custom_schema(self):
        pay_headers = ['tx_id', 'payout_ref', 'amount_gross', 'proc_fee', 'ccy', 'notes']
        bank_headers = ['entry_id', 'ref_code', 'net_credit', 'ccy_code', 'memo']
        good = {
            'name': 'Custom EU Processor',
            'decimal_mark': ',',
            'payments': {'id': 'tx_id', 'batch': 'payout_ref', 'gross': 'amount_gross', 'fee': 'proc_fee', 'currency': 'ccy'},
            'bank': {'id': 'entry_id', 'batch': 'ref_code', 'amount': 'net_credit', 'currency': 'ccy_code'},
        }

        # Identical mapping does not diverge.
        same = synthesize_counterexample_witness(good, copy.deepcopy(good), pay_headers, bank_headers)
        self.assertFalse(same['diverges'])
        self.assertEqual(same['differing_roles'], [])
        self.assertTrue(same['verdict_a']['ready'])

        # Swapped gross/fee diverges cleanly.
        swapped_gf = copy.deepcopy(good)
        swapped_gf['payments']['gross'], swapped_gf['payments']['fee'] = 'proc_fee', 'amount_gross'
        w_gf = synthesize_counterexample_witness(good, swapped_gf, pay_headers, bank_headers)
        self.assertTrue(w_gf['diverges'])
        self.assertTrue(w_gf['verdict_a']['ready'])
        self.assertFalse(w_gf['verdict_b']['ready'])

        # Wrong decimal mark diverges cleanly.
        wrong_mark = {**copy.deepcopy(good), 'decimal_mark': '.'}
        w_mark = synthesize_counterexample_witness(good, wrong_mark, pay_headers, bank_headers)
        self.assertTrue(w_mark['diverges'])
        self.assertIn('decimal_mark', w_mark['differing_roles'])

        # Decoy column mapped to amount diverges cleanly.
        decoy_map = copy.deepcopy(good)
        decoy_map['bank']['amount'] = 'memo'
        w_decoy = synthesize_counterexample_witness(good, decoy_map, pay_headers, bank_headers)
        self.assertTrue(w_decoy['diverges'])

        # Role probe suite distinguishes all canonical swaps on this custom schema.
        prof = profile(good, pay_headers, bank_headers)
        probes = synthesize_role_probe_witnesses(prof)
        self.assertTrue(probes['all_distinguished'])
        self.assertEqual(len(probes['probes']), 3)
        self.assertEqual(probes['model_calls'], 0)


class ChainedClosePacketTests(unittest.TestCase):
    def setUp(self):
        self.profile = profile(MAPPING, PAYMENT_HEADERS, BANK_HEADERS)
        self.wf = workflow(self.profile)

    def test_dsse_pae_matches_v1_byte_length_framing(self):
        pae = dsse_pae('application/vnd.test', b'abc')
        self.assertEqual(pae, b'DSSEv1 20 application/vnd.test 3 abc')

    def test_hash_chain_only_52_week_packet_verifies_and_catches_mid_chain_tampering(self):
        pkt = build_chained_year_packet(self.wf, weeks=52)
        self.assertEqual(pkt['week_count'], 52)
        self.assertEqual(pkt['clean_weeks'], 41)
        self.assertEqual(pkt['held_weeks'], 11)
        self.assertEqual(pkt['attestation']['scheme'], SCHEME_HASH_CHAIN)

        ok = verify_chained_year_packet(pkt)
        self.assertTrue(ok['valid'])
        self.assertEqual(ok['weeks_verified'], 52)
        self.assertEqual(ok['scheme'], SCHEME_HASH_CHAIN)

        # Tampering with week 17 breaks verification immediately.
        tampered = copy.deepcopy(pkt)
        tampered['weeks'][16]['ready'] = not tampered['weeks'][16]['ready']
        bad = verify_chained_year_packet(tampered)
        self.assertFalse(bad['valid'])
        self.assertIn('Week 17', bad['reason'])

        # Reject expected_key_id on unsigned hash-chain-only packets.
        key_id_downgrade = verify_chained_year_packet(pkt, expected_key_id='expected-k1')
        self.assertFalse(key_id_downgrade['valid'])
        self.assertIn('downgrade', key_id_downgrade['reason'].lower())

        # Exporting verified ZIP works; exporting tampered packet fails.
        raw_zip = export_chained_year_zip(pkt)
        with zipfile.ZipFile(io.BytesIO(raw_zip)) as archive:
            self.assertEqual(set(archive.namelist()), {'year-chain.json', 'weeks.csv', 'READ-ME.txt'})
            saved = json.loads(archive.read('year-chain.json'))
            self.assertTrue(verify_chained_year_packet(saved)['valid'])
        with self.assertRaisesRegex(SafetyError, 'Refusing to export'):
            export_chained_year_zip(tampered)

    def test_hmac_sha256_signed_packet_verifies_and_enforces_strict_anti_downgrade(self):
        secret = b'test-hmac-secret-at-least-32-bytes-long'
        wrong_secret = b'wrong-hmac-secret-at-least-32-bytes-long'
        pkt = build_chained_year_packet(self.profile, weeks=12, hmac_key=secret, key_id='hmac-k1')
        self.assertEqual(pkt['attestation']['scheme'], SCHEME_HMAC_SHA256)

        ok = verify_chained_year_packet(pkt, hmac_key=secret, require_scheme=SCHEME_HMAC_SHA256, expected_key_id='hmac-k1')
        self.assertTrue(ok['valid'])
        self.assertEqual(ok['key_id'], 'hmac-k1')

        # Wrong HMAC key fails.
        self.assertFalse(verify_chained_year_packet(pkt, hmac_key=wrong_secret)['valid'])
        # Missing HMAC key fails (never silently skips signature!).
        self.assertFalse(verify_chained_year_packet(pkt)['valid'])
        # Requiring Ed25519 rejects HMAC packet.
        self.assertFalse(verify_chained_year_packet(pkt, hmac_key=secret, require_scheme=SCHEME_ED25519_DSSE)['valid'])

        # Stripping signature to hash-chain-only is rejected when verifier supplies hmac_key or require_scheme!
        stripped = copy.deepcopy(pkt)
        stripped['attestation'] = {'scheme': SCHEME_HASH_CHAIN, 'envelope': None}
        downgrade = verify_chained_year_packet(stripped, hmac_key=secret)
        self.assertFalse(downgrade['valid'])
        self.assertIn('downgrade', downgrade['reason'].lower())

        # Short secret rejected loudly.
        with self.assertRaisesRegex(SafetyError, 'at least 16 bytes'):
            build_chained_year_packet(self.profile, weeks=4, hmac_key=b'too-short')

        # export_chained_year_zip forwards expected_key_id.
        ok_zip = export_chained_year_zip(pkt, hmac_key=secret, require_scheme=SCHEME_HMAC_SHA256, expected_key_id='hmac-k1')
        self.assertTrue(ok_zip.startswith(b'PK'))
        with self.assertRaisesRegex(SafetyError, 'Refusing to export'):
            export_chained_year_zip(pkt, hmac_key=secret, require_scheme=SCHEME_HMAC_SHA256, expected_key_id='wrong-key')

    def test_replay_year_sums_actual_payment_counts(self):
        from doze.close_workflow import replay_year
        fake_report = {'ready': True, 'matched': 1, 'exceptions': 0,
                       'source_records': {'payments': 5, 'bank': 1}, 'sha256': '0' * 64}
        with patch('doze.close_workflow.reconcile', return_value=fake_report):
            result = replay_year(self.profile)
        self.assertEqual(result['payments'], 52 * 5)

    def test_reconcile_settlement_has_no_redundant_keys_and_nulls_mixed_currency(self):
        from doze.close_demo import demo
        data = demo('clean')
        mixed = data['payments_csv'].replace(',USD\n', ',EUR\n', 1)
        report = reconcile(self.profile, mixed, data['bank_csv'])
        conflict = next(s for s in report['settlements'] if s['status'] == 'currency_conflict')
        self.assertEqual(list(conflict.keys()), [
            'batch', 'currency', 'status', 'reason', 'gross', 'fees', 'expected',
            'received', 'difference', 'payment_records', 'bank_records',
        ])
        self.assertIsNone(conflict['gross'])
        self.assertIsNone(conflict['fees'])

    def test_ed25519_dsse_signed_packet_and_never_silent_downgrade(self):
        if ED25519_AVAILABLE:
            kp1 = generate_ed25519_keypair()
            kp2 = generate_ed25519_keypair()
            pkt = build_chained_year_packet(self.wf, weeks=8, signing_key=kp1['private_key_pem'])
            self.assertEqual(pkt['attestation']['scheme'], SCHEME_ED25519_DSSE)

            ok = verify_chained_year_packet(pkt, public_key=kp1['public_key_pem'], require_scheme=SCHEME_ED25519_DSSE)
            self.assertTrue(ok['valid'])
            self.assertEqual(ok['key_id'], kp1['key_id'])

            # Wrong public key rejected.
            self.assertFalse(verify_chained_year_packet(pkt, public_key=kp2['public_key_pem'])['valid'])
            # Missing public key rejected.
            self.assertFalse(verify_chained_year_packet(pkt)['valid'])
            # Passing hmac_key against an Ed25519 packet rejected (algorithm confusion blocked).
            self.assertFalse(verify_chained_year_packet(pkt, hmac_key=b'0123456789abcdef0123456789abcdef')['valid'])

            # Stripping Ed25519 signature to hash-chain-only is rejected when public_key is supplied.
            stripped = copy.deepcopy(pkt)
            stripped['attestation'] = {'scheme': SCHEME_HASH_CHAIN, 'envelope': None}
            self.assertFalse(verify_chained_year_packet(stripped, public_key=kp1['public_key_pem'])['valid'])

            # If cryptography is unavailable at verification time, Ed25519 packet MUST fail loudly.
            with patch('doze.close_workflow.ED25519_AVAILABLE', False):
                missing_dep = verify_chained_year_packet(pkt, public_key=kp1['public_key_pem'])
                self.assertFalse(missing_dep['valid'])
                self.assertIn('cryptography', missing_dep['reason'])

        # If cryptography is unavailable at signing time, requesting Ed25519 MUST raise SafetyError (never downgrade to HMAC!).
        with patch('doze.close_workflow.ED25519_AVAILABLE', False):
            with self.assertRaisesRegex(SafetyError, 'refusing silent downgrade'):
                build_chained_year_packet(self.profile, weeks=4, signing_key='dummy-pem', scheme=SCHEME_ED25519_DSSE)


if __name__ == '__main__':
    unittest.main()
