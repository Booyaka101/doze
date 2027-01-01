import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

from doze.compiler import compile_chore
from doze.demo import RECIPE, CASES, seed
from doze.engine import Engine, SafetyError
from doze.server import make_server
from doze.close_demo import demo, MAPPING, PAYMENT_HEADERS, BANK_HEADERS
from doze.close import profile


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        root = Path(cls.temp.name)
        cls.engine = Engine(root / 'workspace', root / 'state')
        seed(cls.engine)
        cls.server = make_server(cls.engine, port=0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}'
        cls.token = json.load(urllib.request.urlopen(cls.url + '/api/state'))['token']

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.temp.cleanup()

    def request(self, path, body=None, token=None, origin=None, host=None):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['X-Doze-Token'] = token
        if origin:
            headers['Origin'] = origin
        if host:
            headers['Host'] = host
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode() if body is not None else None, headers=headers)
        try:
            with urllib.request.urlopen(req) as response:
                return response.status, response.read(), response.headers
        except urllib.error.HTTPError as error:
            return error.code, error.read(), error.headers

    def test_loopback_state(self):
        code, data, _ = self.request('/api/state')
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(data)['token'], self.token)

    def test_csrf_required(self):
        self.assertEqual(self.request('/api/sample-recipe', {})[0], 403)

    def test_foreign_origin_rejected_even_with_token(self):
        self.assertEqual(self.request('/api/sample-recipe', {}, self.token, 'https://evil.example')[0], 403)

    def test_dns_rebinding_host_rejected(self):
        self.assertEqual(self.request('/api/state', host='evil.example')[0], 403)

    def test_no_directory_traversal(self):
        self.assertEqual(self.request('/../engine.py')[0], 404)

    def test_static_has_csp_no_external_assets(self):
        code, data, headers = self.request('/')
        self.assertEqual(code, 200)
        self.assertIn("frame-ancestors 'none'", headers['Content-Security-Policy'])
        self.assertNotIn(b'https://', data)

    def test_invalid_recipe_is_rejected(self):
        self.assertEqual(self.request('/api/recipe', {'recipe': {}}, self.token)[0], 400)

    def test_close_approvals_and_hash_bound_packet(self):
        body = {**demo('clean'), 'profile': profile(MAPPING, PAYMENT_HEADERS, BANK_HEADERS)}
        self.assertEqual(self.request('/api/close/reconcile', body, self.token)[0], 400)
        body['mapping_approved'] = True
        code, raw, _ = self.request('/api/close/reconcile', body, self.token)
        self.assertEqual(code, 200)
        body['approved_sha256'] = json.loads(raw)['sha256']
        self.assertEqual(self.request('/api/close/packet', body, self.token)[0], 400)
        body['report_approved'] = True
        code, raw, headers = self.request('/api/close/packet', body, self.token)
        self.assertEqual(code, 200)
        self.assertEqual(headers['Content-Type'], 'application/zip')
        self.assertTrue(raw.startswith(b'PK'))
        body.update(demo('clean', 2))
        self.assertEqual(self.request('/api/close/packet', body, self.token)[0], 400)

    def test_close_teaching_requires_consent_and_respects_sleep(self):
        body = {'payment_headers': PAYMENT_HEADERS, 'bank_headers': BANK_HEADERS, 'model': 'local'}
        with patch('doze.server.close_inference.compile_mapping', side_effect=AssertionError('No inference')):
            self.assertEqual(self.request('/api/close/teach', body, self.token)[0], 400)
            try:
                self.request('/api/inference', {'enabled': False}, self.token)
                body['headers_approved'] = True
                code, raw, _ = self.request('/api/close/teach', body, self.token)
                self.assertEqual(code, 400)
                self.assertIn('asleep', json.loads(raw)['error'])
                data = {**demo('clean'), 'profile': profile(MAPPING, PAYMENT_HEADERS, BANK_HEADERS), 'mapping_approved': True}
                self.assertEqual(self.request('/api/close/reconcile', data, self.token)[0], 200)
            finally:
                self.request('/api/inference', {'enabled': True}, self.token)

    def test_recorded_close_lesson_needs_no_inference_and_is_labelled(self):
        with patch('doze.server.close_inference.compile_mapping', side_effect=AssertionError('No inference')):
            try:
                self.request('/api/inference', {'enabled': False}, self.token)
                code, raw, _ = self.request('/api/close/recorded-profile', {}, self.token)
                self.assertEqual(code, 200)
                saved = json.loads(raw)
                self.assertTrue(saved['provenance']['recorded'])
                self.assertEqual(saved['profile']['mapping']['payments']['gross'], 'Customer paid')
            finally:
                self.request('/api/inference', {'enabled': True}, self.token)

    def test_close_workflow_api_rechecks_proof_and_honors_replay_gate(self):
        contract = profile(MAPPING, PAYMENT_HEADERS, BANK_HEADERS)
        code, raw, _ = self.request('/api/close/workflow', {'profile': contract}, self.token)
        self.assertEqual(code, 200)
        bundle = json.loads(raw)
        self.assertEqual(bundle['proof']['passed'], 8)
        bundle['proof'] = {'passed': 9999}
        code, raw, _ = self.request('/api/close/profile', {'profile': bundle}, self.token)
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)['proof']['passed'], 8)
        roles = bundle['profile']['mapping']['payments']
        roles['gross'], roles['fee'] = roles['fee'], roles['gross']
        code, raw, _ = self.request('/api/close/reconcile', {**demo('clean'), 'profile': bundle, 'mapping_approved': True}, self.token)
        self.assertEqual(code, 400)
        self.assertIn('Workflow blocked', json.loads(raw)['error'])
        self.assertEqual(self.request('/api/close/year', {'profile': contract}, self.token)[0], 400)
        try:
            self.request('/api/inference', {'enabled': False}, self.token)
            code, raw, _ = self.request('/api/close/year', {'profile': contract}, self.token)
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(raw)['held_weeks'], 11)
        finally:
            self.request('/api/inference', {'enabled': True}, self.token)

    def test_execute_requires_explicit_approval(self):
        self.assertEqual(self.request('/api/execute', {'plan_id': 'anything'}, self.token)[0], 400)

    def test_unknown_endpoint(self):
        self.assertEqual(self.request('/api/nope', {}, self.token)[0], 404)

    def test_sleep_gate_blocks_compiler_but_not_recipe_engine(self):
        with patch('doze.server.compiler.compile_chore', side_effect=AssertionError('Inference must not run')):
            try:
                self.assertEqual(self.request('/api/inference', {'enabled': False}, self.token)[0], 200)
                code, data, _ = self.request('/api/compile', {'prompt': 'Sort my screenshots', 'model': 'local', 'examples': CASES}, self.token)
                self.assertEqual(code, 400)
                self.assertIn('asleep', json.loads(data)['error'])
                code, data, _ = self.request('/api/sample-recipe', {}, self.token)
                self.assertEqual(code, 200)
                ident = json.loads(data)['id']
                self.assertEqual(self.request('/api/preview', {'recipe_id': ident}, self.token)[0], 200)
            finally:
                self.request('/api/inference', {'enabled': True}, self.token)

    def test_missing_examples_never_start_inference(self):
        with patch('doze.server.compiler.compile_chore', side_effect=AssertionError('No inference allowed')):
            self.assertEqual(self.request('/api/compile', {'prompt': 'Sort these screenshots', 'model': 'local'}, self.token)[0], 400)

    def test_recorded_mistake_is_blocked_even_with_explicit_api_approval(self):
        _, data, _ = self.request('/api/mistake', {}, self.token)
        saved = json.loads(data)
        self.assertFalse(saved['certificate']['certified'])
        _, data, _ = self.request('/api/preview', {'recipe_id': saved['id']}, self.token)
        plan = json.loads(data)
        code, data, _ = self.request('/api/execute', {'plan_id': plan['id'], 'approved': True}, self.token)
        self.assertEqual(code, 400)
        self.assertIn('Teaching contract blocked', json.loads(data)['error'])

    def test_exported_false_certificate_is_not_trusted(self):
        raw = json.loads(json.dumps(RECIPE))
        raw['rules'][0]['when'] = {'name_starts_with': 'screenshot'}
        code, data, _ = self.request('/api/recipe', {'recipe': raw, 'examples': CASES,
                                                  'certificate': {'certified': True}}, self.token)
        self.assertEqual(code, 200)
        self.assertFalse(json.loads(data)['certificate']['certified'])

    def test_contract_save_creates_new_version(self):
        _, data, _ = self.request('/api/sample-recipe', {}, self.token)
        saved = json.loads(data)
        code, data, _ = self.request('/api/certify', {'recipe_id': saved['id'], 'cases': CASES}, self.token)
        self.assertEqual(code, 200)
        new = json.loads(data)
        self.assertNotEqual(saved['id'], new['id'])
        self.assertEqual(saved['certificate'], new['certificate'])

    def test_new_close_routes_require_csrf(self):
        for route in ('/api/close/role-probes', '/api/close/year-chain', '/api/close/year-chain-zip', '/api/close/verify-chain'):
            with self.subTest(route=route):
                self.assertEqual(self.request(route, {})[0], 403)

    def test_subset_payouts_option_preserves_base_report_and_requires_approval(self):
        from doze.close import csv_output, reconcile
        contract = profile(MAPPING, PAYMENT_HEADERS, BANK_HEADERS)
        payments_csv = csv_output(PAYMENT_HEADERS, [
            ['S1', 'BATCH-A', '100.00', '0.00', 'USD'],
            ['S2', 'BATCH-B', '150.00', '0.00', 'USD'],
        ])
        bank_csv = csv_output(BANK_HEADERS, [
            ['BK-1', 'PAYOUT-250', '250.00', 'USD'],
        ])
        base_body = {'profile': contract, 'payments_csv': payments_csv, 'bank_csv': bank_csv}
        self.assertEqual(self.request('/api/close/reconcile', {**base_body, 'subset_payouts': True}, self.token)[0], 400)
        self.assertEqual(self.request('/api/close/reconcile', {**base_body, 'mapping_approved': True, 'subset_payouts': 'yes'}, self.token)[0], 400)

        code_omitted, raw_omitted, _ = self.request('/api/close/reconcile', {**base_body, 'mapping_approved': True}, self.token)
        code_false, raw_false, _ = self.request('/api/close/reconcile', {**base_body, 'mapping_approved': True, 'subset_payouts': False}, self.token)
        expected = reconcile(contract, payments_csv, bank_csv)
        self.assertEqual((code_omitted, code_false), (200, 200))
        self.assertEqual(raw_omitted, json.dumps(expected).encode())
        self.assertEqual(raw_false, raw_omitted)
        self.assertNotIn('subset_analysis', json.loads(raw_omitted))

        code_true, raw_true, _ = self.request('/api/close/reconcile', {**base_body, 'mapping_approved': True, 'subset_payouts': True}, self.token)
        self.assertEqual(code_true, 200)
        parsed = json.loads(raw_true)
        self.assertFalse(parsed['ready'])
        self.assertEqual(parsed['sha256'], expected['sha256'])
        self.assertEqual(parsed['subset_analysis']['base_report_sha256'], expected['sha256'])
        self.assertEqual(parsed['subset_analysis']['consolidated_payouts'][0]['status'], 'unique')
        self.assertEqual([x['batch'] for x in parsed['subset_analysis']['consolidated_payouts'][0]['solutions'][0]], ['BATCH-A', 'BATCH-B'])

    def test_role_probes_endpoint_supports_custom_schema_with_zero_model_calls(self):
        custom = profile(
            {'name': 'Custom PayPal', 'decimal_mark': ',',
             'payments': {'id': 'tx', 'batch': 'grp', 'gross': 'g', 'fee': 'f', 'currency': 'cur'},
             'bank': {'id': 'bid', 'batch': 'bref', 'amount': 'amt', 'currency': 'bcur'}},
            ['tx', 'grp', 'g', 'f', 'cur', 'memo'],
            ['bid', 'bref', 'amt', 'bcur', 'note'],
        )
        code, raw, _ = self.request('/api/close/role-probes', {'profile': custom}, self.token)
        self.assertEqual(code, 200)
        res = json.loads(raw)
        self.assertTrue(res['all_distinguished'])
        self.assertEqual(len(res['probes']), 3)
        self.assertEqual(res['model_calls'], 0)

    def test_year_chain_and_verify_endpoints_respect_sleep_and_detect_tampering(self):
        import io
        import zipfile
        contract = profile(MAPPING, PAYMENT_HEADERS, BANK_HEADERS)
        self.assertEqual(self.request('/api/close/year-chain', {'profile': contract}, self.token)[0], 400)
        self.assertEqual(self.request('/api/close/year-chain-zip', {'profile': contract}, self.token)[0], 400)
        try:
            self.request('/api/inference', {'enabled': False}, self.token)
            self.assertEqual(self.request('/api/close/year-chain', {'profile': contract, 'scheme': 'hmac-sha256-v1'}, self.token)[0], 400)
            self.assertEqual(self.request('/api/close/year-chain', {'profile': contract, 'weeks': True}, self.token)[0], 400)

            code, raw_json, _ = self.request('/api/close/year-chain', {'profile': contract}, self.token)
            self.assertEqual(code, 200)
            pkt = json.loads(raw_json)
            self.assertEqual(pkt['week_count'], 52)
            self.assertEqual(pkt['attestation']['scheme'], 'hash-chain-only')

            code, raw_zip, headers = self.request('/api/close/year-chain-zip', {'profile': contract}, self.token)
            self.assertEqual(code, 200)
            self.assertEqual(headers['Content-Type'], 'application/zip')
            with zipfile.ZipFile(io.BytesIO(raw_zip)) as archive:
                extracted = json.loads(archive.read('year-chain.json'))

            code, raw_ok, _ = self.request('/api/close/verify-chain', {'packet': extracted}, self.token)
            self.assertEqual(code, 200)
            ok = json.loads(raw_ok)
            self.assertTrue(ok['valid'])
            self.assertEqual(ok['weeks_verified'], 52)

            tampered = json.loads(json.dumps(extracted))
            tampered['weeks'][5]['matched'] += 1
            code, raw_bad, _ = self.request('/api/close/verify-chain', {'packet': tampered}, self.token)
            self.assertEqual(code, 200)
            bad = json.loads(raw_bad)
            self.assertFalse(bad['valid'])
            self.assertIn('reason', bad)

            code, raw_downgrade, _ = self.request('/api/close/verify-chain', {'packet': extracted, 'require_scheme': 'hmac-sha256-v1'}, self.token)
            self.assertEqual(code, 200)
            self.assertFalse(json.loads(raw_downgrade)['valid'])

            self.assertEqual(self.request('/api/close/verify-chain', {'packet': extracted, 'require_scheme': 'bogus'}, self.token)[0], 400)
            code, raw_malformed, _ = self.request('/api/close/verify-chain', {'packet': 'not-a-dict'}, self.token)
            self.assertEqual(code, 200)
            self.assertFalse(json.loads(raw_malformed)['valid'])
        finally:
            self.request('/api/inference', {'enabled': True}, self.token)


class CompilerTests(unittest.TestCase):
    def test_compiler_validates_local_output(self):
        with patch('doze.compiler.models', return_value=['gemma-test']), patch('doze.compiler.request_json', return_value={
            'message': {'content': json.dumps(RECIPE)}, 'prompt_eval_count': 50, 'eval_count': 100}):
            result = compile_chore('Please organize screenshots safely', 'gemma-test')
        self.assertEqual(result['recipe'], RECIPE)
        self.assertEqual(result['provenance']['model_calls'], 1)

    def test_shared_inference_preserves_file_compiler_request(self):
        from doze.compiler import SYSTEM
        from doze.engine import SCHEMA
        with patch('doze.compiler.models', return_value=['local']), patch('doze.compiler.request_json', return_value={
                'message': {'content': json.dumps(RECIPE)}}) as call:
            result = compile_chore('Please organize screenshots safely', 'local')
        path, body = call.call_args.args
        self.assertEqual(path, '/api/chat')
        self.assertEqual(body['messages'], [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': json.dumps({
            'instructions': 'Please organize screenshots safely'})}])
        self.assertEqual(body['format']['anyOf'][0], SCHEMA)
        self.assertEqual(body['options'], {'temperature': 0, 'num_predict': 1800, 'num_ctx': 8192})
        self.assertEqual(result['recipe'], RECIPE)

    def test_non_installed_model_rejected(self):
        with patch('doze.compiler.models', return_value=[]), self.assertRaisesRegex(SafetyError, 'installed'):
            compile_chore('Please organize screenshots safely', 'cloud-model')

    def test_unsafe_model_output_never_becomes_recipe(self):
        with patch('doze.compiler.models', return_value=['local']), patch('doze.compiler.request_json', return_value={
            'message': {'content': '{"shell":"delete everything"}'}}), self.assertRaises(SafetyError):
            compile_chore('Please organize screenshots safely', 'local')

    def test_unsupported_chore_refusal(self):
        with patch('doze.compiler.models', return_value=['local']), patch('doze.compiler.request_json', return_value={
            'message': {'content': '{"error":"Deletion is unsupported"}'}}), self.assertRaisesRegex(SafetyError, 'Deletion'):
            compile_chore('Please delete every file safely', 'local')

    def test_invalid_prompt(self):
        for prompt in [None, '', 'short', 'x' * 4001]:
            with self.assertRaises(SafetyError):
                compile_chore(prompt, 'local')
