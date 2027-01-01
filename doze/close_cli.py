"""Reuse a reviewed mapping without the browser, Ollama or any network calls."""
import argparse
import json
import os
from pathlib import Path
import sys

from .close import packet, reconcile, reconcile_subset_payouts
from .close_inference import synthesize_role_probe_witnesses
from .close_workflow import (
    FORMAT as WORKFLOW_FORMAT,
    SUPPORTED_SCHEMES,
    _load_ed25519_private_key,
    build_chained_year_packet,
    export_chained_year_zip,
    verify_chained_year_packet,
)
from .engine import SafetyError

PLAIN_PROFILE_MAX = 64000
BUNDLE_MAX = 256000
CSV_MAX = 350000
KEY_MAX = 16000


def read_bounded(path, maximum):
    with Path(path).open('rb') as source:
        content = source.read(maximum + 1)
    if len(content) > maximum:
        raise SafetyError(f'Input exceeds {maximum} bytes: {path}')
    return content.decode('utf-8')


def read_profile(path):
    raw = read_bounded(path, BUNDLE_MAX)
    parsed = json.loads(raw)
    is_workflow = isinstance(parsed, dict) and parsed.get('format') == WORKFLOW_FORMAT
    if not is_workflow and len(raw.encode('utf-8')) > PLAIN_PROFILE_MAX:
        raise SafetyError(f'Input exceeds {PLAIN_PROFILE_MAX} bytes: {path}')
    return parsed


def read_hmac_env(name):
    secret = os.environ.get(name)
    if not secret:
        raise SafetyError(f'Environment variable "{name}" is unset or empty.')
    return secret


def forbid_flags(args, names, mode):
    present = [f'--{name.replace("_", "-")}' for name in names
               if getattr(args, name) is not None and getattr(args, name) is not False]
    if present:
        raise SafetyError(f'{", ".join(present)} cannot be used with {mode}.')


def run_verify_chain(args):
    forbid_flags(args, ('profile', 'payments', 'bank', 'packet', 'approved_sha256', 'subset_payouts',
                        'signing_key_file', 'key_id', 'scheme', 'weeks'), '--verify-chain')
    if args.public_key_file and args.hmac_key_env:
        raise SafetyError('Provide either --public-key-file or --hmac-key-env, not both.')
    chain_packet = json.loads(read_bounded(args.verify_chain, BUNDLE_MAX))
    public_key = read_bounded(args.public_key_file, KEY_MAX) if args.public_key_file else None
    hmac_key = read_hmac_env(args.hmac_key_env) if args.hmac_key_env else None
    result = verify_chained_year_packet(
        chain_packet,
        public_key=public_key,
        hmac_key=hmac_key,
        require_scheme=args.require_scheme,
        expected_key_id=args.expected_key_id,
    )
    print(json.dumps(result, indent=2))
    return 0 if result['valid'] else 2


def run_year_chain_zip(args, contract):
    forbid_flags(args, ('payments', 'bank', 'packet', 'approved_sha256', 'subset_payouts',
                        'public_key_file', 'require_scheme', 'expected_key_id'), '--year-chain-zip')
    if args.signing_key_file and args.hmac_key_env:
        raise SafetyError('Provide either --signing-key-file or --hmac-key-env, not both.')
    destination = Path(args.year_chain_zip)
    if destination.exists():
        raise SafetyError(f'Refusing to overwrite existing file: {destination}')
    weeks = 52 if args.weeks is None else args.weeks
    signing_key = read_bounded(args.signing_key_file, KEY_MAX) if args.signing_key_file else None
    hmac_key = read_hmac_env(args.hmac_key_env) if args.hmac_key_env else None
    chained = build_chained_year_packet(
        contract,
        weeks=weeks,
        signing_key=signing_key,
        hmac_key=hmac_key,
        key_id=args.key_id,
        scheme=args.scheme,
    )
    verify_pub = _load_ed25519_private_key(signing_key).public_key() if signing_key is not None else None
    archive = export_chained_year_zip(
        chained,
        public_key=verify_pub,
        hmac_key=hmac_key,
        require_scheme=chained['attestation']['scheme'],
        expected_key_id=args.key_id,
    )
    with destination.open('xb') as output:
        output.write(archive)
    print(json.dumps(chained, indent=2))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', help='Mapping or tested studio workflow JSON')
    parser.add_argument('--payments', help='Explicit payment CSV path')
    parser.add_argument('--bank', help='Explicit bank CSV path')
    parser.add_argument('--mapping-approved', action='store_true', help='Confirm you reviewed this mapping and source completeness')
    parser.add_argument('--subset-payouts', action='store_true', help='Attach bounded exact Decimal subset-sum diagnostics')
    parser.add_argument('--packet', help='Create a NEW ZIP file only for an approved clean report')
    parser.add_argument('--approved-sha256', help='Exact report SHA-256 from a previous review')
    parser.add_argument('--probe-roles', action='store_true', help='Synthesize schema-agnostic counterexample role probes')
    parser.add_argument('--year-chain-zip', help='Create a NEW tamper-evident synthetic year-chain ZIP')
    parser.add_argument('--verify-chain', help='Verify a year-chain.json packet offline')
    parser.add_argument('--weeks', type=int, help='Number of synthetic weeks (1-52) for --year-chain-zip')
    parser.add_argument('--scheme', choices=SUPPORTED_SCHEMES, help='Explicit attestation scheme for --year-chain-zip')
    parser.add_argument('--hmac-key-env', help='Environment variable name holding the HMAC-SHA256 secret')
    parser.add_argument('--signing-key-file', help='Ed25519 private key PEM file for --year-chain-zip')
    parser.add_argument('--public-key-file', help='Ed25519 public key PEM file for --verify-chain')
    parser.add_argument('--key-id', help='Optional key ID for --year-chain-zip')
    parser.add_argument('--require-scheme', choices=SUPPORTED_SCHEMES, help='Required attestation scheme for --verify-chain')
    parser.add_argument('--expected-key-id', help='Expected key ID for --verify-chain')
    args = parser.parse_args(argv)
    try:
        modes = [bool(args.probe_roles), bool(args.year_chain_zip), bool(args.verify_chain)]
        if sum(modes) > 1:
            raise SafetyError('Choose only one of --probe-roles, --year-chain-zip, or --verify-chain.')
        if args.verify_chain:
            return run_verify_chain(args)
        if not args.profile:
            raise SafetyError('Supply --profile.')
        contract = read_profile(args.profile)
        if args.probe_roles:
            forbid_flags(args, ('payments', 'bank', 'packet', 'approved_sha256', 'subset_payouts',
                                'hmac_key_env', 'signing_key_file', 'public_key_file', 'key_id',
                                'scheme', 'require_scheme', 'expected_key_id', 'weeks'), '--probe-roles')
            result = synthesize_role_probe_witnesses(contract)
            print(json.dumps(result, indent=2))
            return 0 if result['all_distinguished'] else 2
        if args.year_chain_zip:
            return run_year_chain_zip(args, contract)
        forbid_flags(args, ('hmac_key_env', 'signing_key_file', 'public_key_file', 'key_id',
                            'scheme', 'require_scheme', 'expected_key_id', 'weeks'), 'reconciliation')
        if not args.payments or not args.bank:
            raise SafetyError('Supply --payments and --bank to reconcile exports.')
        if not args.mapping_approved:
            raise SafetyError('Review the mapping and supply --mapping-approved. Nothing was reconciled.')
        payments = read_bounded(args.payments, CSV_MAX)
        bank = read_bounded(args.bank, CSV_MAX)
        report = reconcile(contract, payments, bank)
        if args.subset_payouts:
            report['subset_analysis'] = reconcile_subset_payouts(contract, payments, bank)
        if args.packet:
            if not args.approved_sha256:
                raise SafetyError('Review the report first, then supply its --approved-sha256 to export a packet.')
            content = packet(contract, payments, bank, args.approved_sha256)
            # Exclusive creation prevents clobbering an input, an earlier packet or user work.
            with Path(args.packet).open('xb') as output:
                output.write(content)
        print(json.dumps(report, indent=2))
        return 0 if report['ready'] else 2
    except (SafetyError, OSError, ValueError, TypeError) as error:
        print(f'Doze: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
