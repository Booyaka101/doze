"""Versioned synthetic witnesses for the studio schema, not accounting certification."""
import base64
from collections import Counter
import hashlib
import hmac
import io
import json
import time
import zipfile

from .close import csv_output, reconcile, table, validate_profile
from .close_demo import csv_text, demo
from .engine import SafetyError, fingerprint

try:
    from cryptography.exceptions import InvalidSignature as _InvalidSignature
    from cryptography.hazmat.primitives import serialization as _serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey as _Ed25519PrivateKey,
        Ed25519PublicKey as _Ed25519PublicKey,
    )
    ED25519_AVAILABLE = True
except ImportError:
    ED25519_AVAILABLE = False
    _InvalidSignature = Exception
    _serialization = None
    _Ed25519PrivateKey = None
    _Ed25519PublicKey = None

SUITE = 'studio-witnesses-v1'
FORMAT = 'doze-close-workflow-v1'
YEAR_CHAIN_FORMAT = 'doze-close-year-chain-v1'
YEAR_CHAIN_DSSE_TYPE = 'application/vnd.doze.close-year-chain+json'
GENESIS_CHAIN_SHA256 = '0' * 64
SCHEME_HASH_CHAIN = 'hash-chain-only'
SCHEME_HMAC_SHA256 = 'hmac-sha256-v1'
SCHEME_ED25519_DSSE = 'ed25519-dsse-v1'
SUPPORTED_SCHEMES = (SCHEME_HASH_CHAIN, SCHEME_HMAC_SHA256, SCHEME_ED25519_DSSE)


def change(data, side, record, column, value):
    data = dict(data)
    headers, rows = table(data[side + '_csv'])
    rows[record - 1]['values'][column] = value
    data[side + '_csv'] = csv_text(headers, [[r['values'][h] for h in headers] for r in rows])
    return data


def witnesses():
    clean = demo('clean')
    refund = change(clean, 'payments', 1, 'Customer paid', '-52.00')
    refund = change(refund, 'bank', 1, 'Money received', '226.28')
    missing = dict(clean)
    headers, rows = table(clean['bank_csv'])
    missing['bank_csv'] = csv_text(headers, [[r['values'][h] for h in headers] for r in rows[1:]])
    return [
        {'name': 'Clean close', 'data': clean, 'expect': {'ready': True, 'matched': 4, 'statuses': {'matched': 4},
            'first_expected': '330.28', 'gross_usd': '1620.00'}},
        {'name': 'One cent is not close enough', 'data': demo('penny'), 'expect': {
            'ready': False, 'matched': 3, 'statuses': {'matched': 3, 'mismatch': 1}, 'difference': '-0.01'}},
        {'name': 'Duplicate and orphan transfers', 'data': demo('messy'), 'expect': {
            'ready': False, 'matched': 2, 'statuses': {'matched': 2, 'mismatch': 1, 'ambiguous': 1, 'orphan': 1}}},
        {'name': 'Schema change stops the close', 'data': demo('drift'), 'expect': {'error': 'Schema drift'}},
        {'name': 'Duplicate sale IDs quarantine both batches',
            'data': change(clean, 'payments', 7, 'Sale reference', 'SALE-01-1-1'),
            'expect': {'ready': False, 'matched': 2, 'issues': 2, 'statuses': {'matched': 2, 'invalid': 2}}},
        {'name': 'Currencies are not interchangeable', 'data': change(clean, 'payments', 1, 'ISO currency', 'EUR'),
            'expect': {'ready': False, 'matched': 3, 'statuses': {'matched': 3, 'currency_conflict': 1}}},
        {'name': 'Missing transfer is not guessed', 'data': missing, 'expect': {
            'ready': False, 'matched': 3, 'statuses': {'matched': 3, 'missing': 1}}},
        {'name': 'Refund stays an exact negative amount', 'data': refund, 'expect': {
            'ready': True, 'matched': 4, 'statuses': {'matched': 4}, 'first_expected': '226.28', 'gross_usd': '1516.00'}}]


def bench(raw_profile):
    contract = validate_profile(raw_profile)
    cases = witnesses()
    results = []
    for case in cases:
        expected = case['expect']
        try:
            report = reconcile(contract, case['data']['payments_csv'], case['data']['bank_csv'])
            observed = {'ready': report['ready'], 'matched': report['matched'], 'issues': len(report['issues']),
                        'statuses': dict(Counter(s['status'] for s in report['settlements'])),
                        'first_expected': report['settlements'][0]['expected'] if report['settlements'] else None,
                        'gross_usd': report['totals'].get('USD', {}).get('gross')}
            if 'difference' in expected:
                observed['difference'] = next((s['difference'] for s in report['settlements'] if s['status'] == 'mismatch'), None)
            passed = all(observed.get(key) == value for key, value in expected.items())
        except SafetyError as error:
            observed = {'error': str(error)}
            passed = 'error' in expected and str(error).startswith(expected['error'])
        results.append({'name': case['name'], 'passed': passed, 'expected': expected, 'observed': observed})
    proof = {'suite': SUITE, 'suite_sha256': fingerprint(cases), 'profile_sha256': contract['sha256'],
             'passed': sum(r['passed'] for r in results), 'total': len(results), 'checks': results,
             'model_calls': 0, 'synthetic': True,
             'scope': 'Known studio schema only. Fixture agreement is not proof of source completeness or real-world suitability.'}
    proof['sha256'] = fingerprint(proof)
    return proof


def workflow(raw_profile):
    contract = validate_profile(raw_profile)
    proof = bench(contract)
    if proof['passed'] != proof['total']:
        raise SafetyError(f"Workflow blocked: mapping passed {proof['passed']}/{proof['total']} synthetic witnesses.")
    return {'format': FORMAT, 'profile': contract, 'suite': SUITE,
            'suite_sha256': proof['suite_sha256'], 'witnesses': witnesses(), 'proof': proof,
            'sha256': fingerprint({'profile_sha256': contract['sha256'], 'suite_sha256': proof['suite_sha256']})}


def validate_workflow(raw):
    if (not isinstance(raw, dict) or raw.get('format') != FORMAT or raw.get('suite') != SUITE
            or not isinstance(raw.get('profile'), dict) or raw['profile'].get('format') != 'doze-close-v1'):
        raise SafetyError('Choose a supported Doze workflow with a non-nested mapping.')
    # Exported pass flags are never authoritative. Rerun the installed witness suite.
    checked = workflow(raw['profile'])
    if (raw.get('suite_sha256') != checked['suite_sha256']
            or fingerprint(raw.get('witnesses')) != checked['suite_sha256']):
        raise SafetyError('The workflow witness suite changed. Review and test a new workflow explicitly.')
    return checked


def replay_year(raw_profile):
    contract = validate_profile(raw_profile)
    started = time.perf_counter()
    weeks = []
    total_payments = 0
    for week in range(1, 53):
        scenario = 'messy' if week % 13 == 0 else 'penny' if week % 7 == 0 else 'clean'
        data = demo(scenario, week)
        report = reconcile(contract, data['payments_csv'], data['bank_csv'])
        total_payments += report['source_records']['payments']
        weeks.append({'week': week, 'scenario': scenario, 'ready': report['ready'], 'matched': report['matched'],
                      'exceptions': report['exceptions'], 'report_sha256': report['sha256']})
    return {'synthetic': True, 'weeks': weeks, 'clean_weeks': sum(w['ready'] for w in weeks),
            'held_weeks': sum(not w['ready'] for w in weeks), 'payments': total_payments,
            'matched': sum(w['matched'] for w in weeks), 'exceptions': sum(w['exceptions'] for w in weeks),
            'model_calls': 0, 'seconds': round(time.perf_counter() - started, 4),
            'profile_sha256': contract['sha256'],
            'scope': '52 generated weeks, not customer history, a scheduler, or measured human time saved.'}


def dsse_pae(payload_type, payload_bytes):
    """DSSE v1.0 Pre-Authentication Encoding."""
    if not isinstance(payload_type, str) or not payload_type:
        raise SafetyError('DSSE payloadType must be a non-empty string.')
    type_bytes = payload_type.encode('utf-8')
    body = payload_bytes if isinstance(payload_bytes, (bytes, bytearray)) else str(payload_bytes).encode('utf-8')
    return (
        f'DSSEv1 {len(type_bytes)} '.encode('utf-8')
        + type_bytes
        + f' {len(body)} '.encode('utf-8')
        + bytes(body)
    )


def _decode_strict_b64(value):
    if not isinstance(value, str) or not value or len(value) % 4 != 0:
        return None
    try:
        raw = base64.b64decode(value.encode('ascii'), validate=True)
    except Exception:
        return None
    return raw if base64.b64encode(raw).decode('ascii') == value else None


def _load_ed25519_private_key(key_input):
    if not ED25519_AVAILABLE:
        raise SafetyError('Ed25519 signing requires the optional cryptography package; refusing silent downgrade.')
    if isinstance(key_input, _Ed25519PrivateKey):
        return key_input
    raw = key_input.encode('utf-8') if isinstance(key_input, str) else bytes(key_input)
    try:
        key = _serialization.load_pem_private_key(raw, password=None)
    except Exception as error:
        raise SafetyError(f'Invalid Ed25519 private key PEM: {error}') from error
    if not isinstance(key, _Ed25519PrivateKey):
        raise SafetyError('Expected an Ed25519 private key.')
    return key


def _load_ed25519_public_key(key_input):
    if not ED25519_AVAILABLE:
        raise SafetyError('Ed25519 verification requires the optional cryptography package; refusing silent downgrade.')
    if isinstance(key_input, _Ed25519PublicKey):
        return key_input
    if isinstance(key_input, _Ed25519PrivateKey):
        return key_input.public_key()
    raw = key_input.encode('utf-8') if isinstance(key_input, str) else bytes(key_input)
    try:
        key = _serialization.load_pem_public_key(raw)
    except Exception as error:
        raise SafetyError(f'Invalid Ed25519 public key PEM: {error}') from error
    if not isinstance(key, _Ed25519PublicKey):
        raise SafetyError('Expected an Ed25519 public key.')
    return key


def ed25519_key_id(key_input):
    """Deterministic sha256:<hex> fingerprint of an Ed25519 public key SPKI DER."""
    pub = _load_ed25519_public_key(key_input)
    der = pub.public_bytes(
        encoding=_serialization.Encoding.DER,
        format=_serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return f'sha256:{hashlib.sha256(der).hexdigest()}'


def generate_ed25519_keypair():
    """Generate an Ed25519 PEM keypair when optional cryptography is installed."""
    if not ED25519_AVAILABLE:
        raise SafetyError('Ed25519 key generation requires the optional cryptography package.')
    priv = _Ed25519PrivateKey.generate()
    pub = priv.public_key()
    priv_pem = priv.private_bytes(
        encoding=_serialization.Encoding.PEM,
        format=_serialization.PrivateFormat.PKCS8,
        encryption_algorithm=_serialization.NoEncryption(),
    ).decode('utf-8')
    pub_pem = pub.public_bytes(
        encoding=_serialization.Encoding.PEM,
        format=_serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode('utf-8')
    return {'private_key_pem': priv_pem, 'public_key_pem': pub_pem, 'key_id': ed25519_key_id(pub)}


def _hmac_key_bytes(secret):
    if isinstance(secret, (bytes, bytearray)):
        raw = bytes(secret)
    elif isinstance(secret, str):
        raw = secret.encode('utf-8')
    else:
        raise SafetyError('HMAC secret must be bytes or str.')
    if len(raw) < 16:
        raise SafetyError('HMAC secret must be at least 16 bytes.')
    return raw


def _canonical_json_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode('utf-8')


def build_chained_year_packet(raw_profile, *, weeks=52, signing_key=None, hmac_key=None, key_id=None, scheme=None):
    """Build an opt-in tamper-evident hash-chained 52-week close packet.

    Supports three explicit attestation modes (never silently downgrading):
    - `ed25519-dsse-v1`: DSSE v1.0 Ed25519 signature (requires optional `cryptography`).
    - `hmac-sha256-v1`: pure-stdlib DSSE v1.0 HMAC-SHA256 authentication.
    - `hash-chain-only`: unsigned SHA-256 hash chain over all weeks.
    """
    if type(weeks) is not int or not 1 <= weeks <= 52:
        raise SafetyError('weeks must be an integer between 1 and 52.')
    if signing_key is not None and hmac_key is not None:
        raise SafetyError('Provide either signing_key (Ed25519) or hmac_key (HMAC-SHA256), not both.')

    if scheme is not None and scheme not in SUPPORTED_SCHEMES:
        raise SafetyError(f'Unsupported attestation scheme "{scheme}".')
    if scheme is None:
        if signing_key is not None:
            chosen_scheme = SCHEME_ED25519_DSSE
        elif hmac_key is not None:
            chosen_scheme = SCHEME_HMAC_SHA256
        else:
            chosen_scheme = SCHEME_HASH_CHAIN
    else:
        chosen_scheme = scheme

    if chosen_scheme == SCHEME_ED25519_DSSE and signing_key is None:
        raise SafetyError('scheme="ed25519-dsse-v1" requires signing_key.')
    if chosen_scheme == SCHEME_HMAC_SHA256 and hmac_key is None:
        raise SafetyError('scheme="hmac-sha256-v1" requires hmac_key.')
    if chosen_scheme == SCHEME_HASH_CHAIN and (signing_key is not None or hmac_key is not None):
        raise SafetyError('scheme="hash-chain-only" cannot be combined with a signing or HMAC key.')

    # Validate keys upfront before running 52 weeks of reconciliation.
    priv_key = _load_ed25519_private_key(signing_key) if chosen_scheme == SCHEME_ED25519_DSSE else None
    hmac_secret = _hmac_key_bytes(hmac_key) if chosen_scheme == SCHEME_HMAC_SHA256 else None

    contract = validate_profile(raw_profile)
    workflow_sha256 = None
    if isinstance(raw_profile, dict) and raw_profile.get('format') == FORMAT:
        workflow_sha256 = fingerprint({'profile_sha256': contract['sha256'], 'suite_sha256': raw_profile['suite_sha256']})

    prev = GENESIS_CHAIN_SHA256
    chained_weeks = []
    total_payments = 0
    for week in range(1, weeks + 1):
        scenario = 'messy' if week % 13 == 0 else 'penny' if week % 7 == 0 else 'clean'
        data = demo(scenario, week)
        report = reconcile(contract, data['payments_csv'], data['bank_csv'])
        total_payments += report['source_records']['payments']
        entry_body = {
            'week': week,
            'scenario': scenario,
            'ready': report['ready'],
            'matched': report['matched'],
            'exceptions': report['exceptions'],
            'report_sha256': report['sha256'],
            'source_sha256': report['source_sha256'],
            'prev_chain_sha256': prev,
        }
        chain_sha256 = fingerprint(entry_body)
        chained_weeks.append({**entry_body, 'chain_sha256': chain_sha256})
        prev = chain_sha256

    body = {
        'format': YEAR_CHAIN_FORMAT,
        'synthetic': True,
        'profile_sha256': contract['sha256'],
        'week_count': weeks,
        'genesis_sha256': GENESIS_CHAIN_SHA256,
        'head_chain_sha256': prev,
        'clean_weeks': sum(w['ready'] for w in chained_weeks),
        'held_weeks': sum(not w['ready'] for w in chained_weeks),
        'payments': total_payments,
        'matched': sum(w['matched'] for w in chained_weeks),
        'exceptions': sum(w['exceptions'] for w in chained_weeks),
        'model_calls': 0,
        'weeks': chained_weeks,
        'scope': 'Tamper-evident synthetic close packet chain; not customer history or tax advice.',
    }
    if workflow_sha256 is not None:
        body['workflow_sha256'] = workflow_sha256
    packet_sha256 = fingerprint(body)
    body['packet_sha256'] = packet_sha256

    statement = {
        'format': YEAR_CHAIN_FORMAT,
        'packet_sha256': packet_sha256,
        'head_chain_sha256': prev,
        'profile_sha256': contract['sha256'],
        'week_count': weeks,
    }
    if workflow_sha256 is not None:
        statement['workflow_sha256'] = workflow_sha256
    payload_bytes = _canonical_json_bytes(statement)
    pae = dsse_pae(YEAR_CHAIN_DSSE_TYPE, payload_bytes)

    if chosen_scheme == SCHEME_ED25519_DSSE:
        sig_bytes = priv_key.sign(pae)
        resolved_key_id = key_id or ed25519_key_id(priv_key)
        envelope = {
            'payloadType': YEAR_CHAIN_DSSE_TYPE,
            'payload': base64.b64encode(payload_bytes).decode('ascii'),
            'signatures': [{'keyid': resolved_key_id, 'sig': base64.b64encode(sig_bytes).decode('ascii')}],
        }
        attestation = {'scheme': SCHEME_ED25519_DSSE, 'envelope': envelope}
    elif chosen_scheme == SCHEME_HMAC_SHA256:
        mac_bytes = hmac.new(hmac_secret, pae, hashlib.sha256).digest()
        resolved_key_id = key_id or 'hmac-sha256'
        envelope = {
            'payloadType': YEAR_CHAIN_DSSE_TYPE,
            'payload': base64.b64encode(payload_bytes).decode('ascii'),
            'signatures': [{'keyid': resolved_key_id, 'sig': base64.b64encode(mac_bytes).decode('ascii')}],
        }
        attestation = {'scheme': SCHEME_HMAC_SHA256, 'envelope': envelope}
    else:
        attestation = {'scheme': SCHEME_HASH_CHAIN, 'envelope': None}

    return {**body, 'attestation': attestation}


def verify_chained_year_packet(chained_packet, *, public_key=None, hmac_key=None, require_scheme=None, expected_key_id=None):
    """Verify every hash-chain link and cryptographic signature of a chained year packet.

    Never weakens verification silently:
    - Supplying `public_key` requires `ed25519-dsse-v1` (rejects HMAC and unsigned).
    - Supplying `hmac_key` requires `hmac-sha256-v1` (rejects Ed25519 and unsigned).
    - A packet claiming `ed25519-dsse-v1` fails cleanly if `cryptography` or `public_key` is absent.
    - A packet claiming `hmac-sha256-v1` fails cleanly if `hmac_key` is absent.
    """
    def fail(reason, scheme=None, verified=0, head=None):
        return {'valid': False, 'scheme': scheme, 'key_id': None,
                'weeks_verified': verified, 'head_chain_sha256': head, 'reason': reason}

    if public_key is not None and hmac_key is not None:
        raise SafetyError('Provide either public_key or hmac_key, not both.')
    if require_scheme is not None and require_scheme not in SUPPORTED_SCHEMES:
        raise SafetyError(f'Unsupported require_scheme "{require_scheme}".')
    if not isinstance(chained_packet, dict) or chained_packet.get('format') != YEAR_CHAIN_FORMAT:
        return fail('Packet is not a supported doze-close-year-chain-v1 object.')

    weeks = chained_packet.get('weeks')
    if not isinstance(weeks, list) or not weeks:
        return fail('Packet contains no weeks.')
    if chained_packet.get('genesis_sha256') != GENESIS_CHAIN_SHA256:
        return fail('Invalid genesis_sha256.')
    if chained_packet.get('week_count') != len(weeks):
        return fail('week_count does not match number of week entries.')

    prev = GENESIS_CHAIN_SHA256
    for idx, entry in enumerate(weeks, start=1):
        if not isinstance(entry, dict):
            return fail(f'Week {idx} entry is malformed.', verified=idx - 1)
        if entry.get('week') != idx:
            return fail(f'Week sequence broken at position {idx}.', verified=idx - 1)
        if entry.get('prev_chain_sha256') != prev:
            return fail(f'Hash chain link mismatch at week {idx}.', verified=idx - 1)
        expected_body = {
            'week': entry.get('week'),
            'scenario': entry.get('scenario'),
            'ready': entry.get('ready'),
            'matched': entry.get('matched'),
            'exceptions': entry.get('exceptions'),
            'report_sha256': entry.get('report_sha256'),
            'source_sha256': entry.get('source_sha256'),
            'prev_chain_sha256': entry.get('prev_chain_sha256'),
        }
        recomputed = fingerprint(expected_body)
        if entry.get('chain_sha256') != recomputed:
            return fail(f'Week {idx} entry tampered: chain_sha256 mismatch.', verified=idx - 1)
        prev = recomputed

    if chained_packet.get('head_chain_sha256') != prev:
        return fail('head_chain_sha256 does not match final week chain hash.', verified=len(weeks), head=prev)
    if (chained_packet.get('clean_weeks') != sum(bool(w['ready']) for w in weeks)
            or chained_packet.get('held_weeks') != sum(not bool(w['ready']) for w in weeks)
            or chained_packet.get('matched') != sum(w['matched'] for w in weeks)
            or chained_packet.get('exceptions') != sum(w['exceptions'] for w in weeks)):
        return fail('Summary rollups do not match week entries.', verified=len(weeks), head=prev)

    body_for_hash = {k: v for k, v in chained_packet.items() if k not in ('packet_sha256', 'attestation')}
    recomputed_packet_sha = fingerprint(body_for_hash)
    if chained_packet.get('packet_sha256') != recomputed_packet_sha:
        return fail('packet_sha256 mismatch: top-level packet fields were modified.', verified=len(weeks), head=prev)

    att = chained_packet.get('attestation')
    if not isinstance(att, dict) or att.get('scheme') not in SUPPORTED_SCHEMES:
        return fail('Missing or unsupported attestation scheme.', verified=len(weeks), head=prev)
    pkt_scheme = att['scheme']

    if require_scheme is not None and pkt_scheme != require_scheme:
        return fail(
            f'Scheme mismatch: packet uses "{pkt_scheme}", verifier requires "{require_scheme}".',
            scheme=pkt_scheme, verified=len(weeks), head=prev,
        )
    if public_key is not None and pkt_scheme != SCHEME_ED25519_DSSE:
        return fail(
            f'Refusing downgrade: public_key supplied for Ed25519 verification, but packet claims "{pkt_scheme}".',
            scheme=pkt_scheme, verified=len(weeks), head=prev,
        )
    if hmac_key is not None and pkt_scheme != SCHEME_HMAC_SHA256:
        return fail(
            f'Refusing downgrade: hmac_key supplied for HMAC verification, but packet claims "{pkt_scheme}".',
            scheme=pkt_scheme, verified=len(weeks), head=prev,
        )

    if pkt_scheme == SCHEME_HASH_CHAIN:
        if expected_key_id is not None:
            return fail('Refusing downgrade: expected_key_id supplied, but packet is unsigned hash-chain-only.',
                        scheme=pkt_scheme, verified=len(weeks), head=prev)
        if att.get('envelope') is not None:
            return fail('hash-chain-only packet must not carry an unverified envelope.',
                        scheme=pkt_scheme, verified=len(weeks), head=prev)
        return {'valid': True, 'scheme': pkt_scheme, 'key_id': None,
                'weeks_verified': len(weeks), 'head_chain_sha256': prev,
                'reason': 'Hash chain verified (unsigned hash-chain-only mode).'}

    envelope = att.get('envelope')
    if not isinstance(envelope, dict) or envelope.get('payloadType') != YEAR_CHAIN_DSSE_TYPE:
        return fail('Invalid or missing DSSE envelope payloadType.', scheme=pkt_scheme, verified=len(weeks), head=prev)
    payload_bytes = _decode_strict_b64(envelope.get('payload'))
    if payload_bytes is None:
        return fail('DSSE envelope payload is not valid canonical base64.', scheme=pkt_scheme, verified=len(weeks), head=prev)
    signatures = envelope.get('signatures')
    if not isinstance(signatures, list) or not signatures:
        return fail('DSSE envelope has no signatures.', scheme=pkt_scheme, verified=len(weeks), head=prev)

    try:
        signed_statement = json.loads(payload_bytes.decode('utf-8'))
    except Exception:
        return fail('DSSE envelope payload is not valid UTF-8 JSON.', scheme=pkt_scheme, verified=len(weeks), head=prev)

    expected_stmt = {
        'format': YEAR_CHAIN_FORMAT,
        'packet_sha256': recomputed_packet_sha,
        'head_chain_sha256': prev,
        'profile_sha256': chained_packet.get('profile_sha256'),
        'week_count': len(weeks),
    }
    if 'workflow_sha256' in chained_packet:
        expected_stmt['workflow_sha256'] = chained_packet['workflow_sha256']
    if signed_statement != expected_stmt:
        return fail('Signed DSSE statement does not match packet digests.', scheme=pkt_scheme, verified=len(weeks), head=prev)

    pae = dsse_pae(YEAR_CHAIN_DSSE_TYPE, payload_bytes)

    if pkt_scheme == SCHEME_ED25519_DSSE:
        if public_key is None:
            return fail('Packet is Ed25519-signed; public_key is required for verification.',
                        scheme=pkt_scheme, verified=len(weeks), head=prev)
        if not ED25519_AVAILABLE:
            return fail('cryptography package is required to verify ed25519-dsse-v1 signatures.',
                        scheme=pkt_scheme, verified=len(weeks), head=prev)
        pub = _load_ed25519_public_key(public_key)
        for sig_entry in signatures:
            if not isinstance(sig_entry, dict):
                continue
            kid = sig_entry.get('keyid')
            if expected_key_id is not None and kid != expected_key_id:
                continue
            sig_bytes = _decode_strict_b64(sig_entry.get('sig'))
            if sig_bytes is None or len(sig_bytes) != 64:
                continue
            try:
                pub.verify(sig_bytes, pae)
                return {'valid': True, 'scheme': pkt_scheme, 'key_id': kid,
                        'weeks_verified': len(weeks), 'head_chain_sha256': prev,
                        'reason': 'Hash chain and Ed25519 DSSE signature verified.'}
            except _InvalidSignature:
                continue
        return fail('Ed25519 DSSE signature verification failed.', scheme=pkt_scheme, verified=len(weeks), head=prev)

    # SCHEME_HMAC_SHA256
    if hmac_key is None:
        return fail('Packet is HMAC-SHA256-authenticated; hmac_key is required for verification.',
                    scheme=pkt_scheme, verified=len(weeks), head=prev)
    secret = _hmac_key_bytes(hmac_key)
    expected_mac = hmac.new(secret, pae, hashlib.sha256).digest()
    for sig_entry in signatures:
        if not isinstance(sig_entry, dict):
            continue
        kid = sig_entry.get('keyid')
        if expected_key_id is not None and kid != expected_key_id:
            continue
        mac_bytes = _decode_strict_b64(sig_entry.get('sig'))
        if mac_bytes is None or len(mac_bytes) != 32:
            continue
        if hmac.compare_digest(mac_bytes, expected_mac):
            return {'valid': True, 'scheme': pkt_scheme, 'key_id': kid,
                    'weeks_verified': len(weeks), 'head_chain_sha256': prev,
                    'reason': 'Hash chain and HMAC-SHA256 DSSE authenticator verified.'}
    return fail('HMAC-SHA256 DSSE verification failed.', scheme=pkt_scheme, verified=len(weeks), head=prev)


def export_chained_year_zip(chained_packet, *, public_key=None, hmac_key=None, require_scheme=None, expected_key_id=None):
    """Export a verified chained 52-week close packet as a self-contained ZIP."""
    check = verify_chained_year_packet(
        chained_packet,
        public_key=public_key,
        hmac_key=hmac_key,
        require_scheme=require_scheme,
        expected_key_id=expected_key_id,
    )
    if not check['valid']:
        raise SafetyError(f"Refusing to export unverified year packet: {check['reason']}")
    content = io.BytesIO()
    with zipfile.ZipFile(content, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('year-chain.json', json.dumps(chained_packet, indent=2))
        archive.writestr('weeks.csv', csv_output(
            ['week', 'scenario', 'ready', 'matched', 'exceptions', 'report_sha256', 'prev_chain_sha256', 'chain_sha256'],
            [[w['week'], w['scenario'], str(w['ready']).lower(), w['matched'], w['exceptions'],
              w['report_sha256'], w['prev_chain_sha256'], w['chain_sha256']]
             for w in chained_packet['weeks']]))
        archive.writestr('READ-ME.txt',
                         f"Doze tamper-evident close packet ({check['scheme']}).\n"
                         f"Weeks verified: {check['weeks_verified']}\n"
                         f"Head chain SHA-256: {check['head_chain_sha256']}\n")
    return content.getvalue()
