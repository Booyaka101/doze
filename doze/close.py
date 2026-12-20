"""Exact payout reconciliation. Models may map column names, never calculate money."""
import csv
import hashlib
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
import io
import json
import re
import zipfile

from .engine import SafetyError, fingerprint

ROLES = {'payments': ('id', 'batch', 'gross', 'fee', 'currency'),
         'bank': ('id', 'batch', 'amount', 'currency')}
CURRENCIES = {'USD', 'EUR', 'GBP', 'CAD', 'AUD', 'NZD', 'CHF'}
MAPPING_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['name', 'decimal_mark', 'payments', 'bank'],
    'properties': {
        'name': {'type': 'string'}, 'decimal_mark': {'type': 'string', 'enum': ['.', ',']},
        **{side: {'type': 'object', 'additionalProperties': False, 'required': list(roles),
                  'properties': {role: {'type': 'string'} for role in roles}}
           for side, roles in ROLES.items()}}}


def table(text):
    if not isinstance(text, str) or not text.strip() or len(text.encode('utf-8')) > 350000:
        raise SafetyError('Each CSV must be nonempty UTF-8 text, at most 350 KB.')
    try:
        reader = csv.reader(io.StringIO(text.lstrip('\ufeff'), newline=''), strict=True)
        headers = next(reader)
        if (not 1 <= len(headers) <= 40 or len(set(headers)) != len(headers)
                or any(not h.strip() or len(h) > 120 for h in headers)):
            raise SafetyError('CSV headers must be unique, nonempty names (maximum 40).')
        rows = []
        for index, values in enumerate(reader, start=1):
            if len(values) != len(headers):
                raise SafetyError(f'CSV data record {index} has the wrong number of columns. Nothing was reconciled.')
            if any(len(v) > 1000 or '\x00' in v for v in values):
                raise SafetyError('CSV cells must be at most 1,000 characters, without NUL bytes.')
            rows.append({'record': index, 'values': dict(zip(headers, values))})
            if len(rows) > 2000:
                raise SafetyError('Limit is 2,000 data records per CSV.')
    except (csv.Error, StopIteration) as error:
        raise SafetyError('Invalid CSV. Use comma-separated UTF-8 with a header row.') from error
    if not rows:
        raise SafetyError('CSV has no data records.')
    return headers, rows


def profile(mapping, payment_headers, bank_headers):
    if not isinstance(mapping, dict) or set(mapping) != {'name', 'decimal_mark', 'payments', 'bank'}:
        raise SafetyError('Mapping needs only name, decimal_mark, payments and bank.')
    if not isinstance(mapping['name'], str) or not 1 <= len(mapping['name']) <= 120:
        raise SafetyError('Give the mapping a short name.')
    if mapping['decimal_mark'] not in ('.', ','):
        raise SafetyError('Choose a decimal point or comma explicitly.')
    schemas = {'payments': payment_headers, 'bank': bank_headers}
    for side, roles in ROLES.items():
        headers = schemas[side]
        if (not isinstance(headers, list) or not headers or len(headers) > 40
                or any(not isinstance(h, str) or not h.strip() or len(h) > 120 for h in headers)
                or len(headers) != len(set(headers))):
            raise SafetyError('Invalid schema headers.')
        columns = mapping[side]
        if not isinstance(columns, dict) or set(columns) != set(roles):
            raise SafetyError(f'Every {side} role must be mapped exactly once.')
        if (any(not isinstance(v, str) or v not in headers for v in columns.values())
                or len(set(columns.values())) != len(columns)):
            raise SafetyError('Mapped columns must exist and cannot serve two roles.')
    return {'format': 'doze-close-v1', 'mapping': json.loads(json.dumps(mapping)),
            'schemas': schemas, 'sha256': fingerprint({'mapping': mapping, 'schemas': schemas})}


def validate_profile(raw):
    if isinstance(raw, dict) and raw.get('format') == 'doze-close-workflow-v1':
        from .close_workflow import validate_workflow
        return validate_workflow(raw)['profile']
    if not isinstance(raw, dict) or raw.get('format') != 'doze-close-v1' or not isinstance(raw.get('schemas'), dict):
        raise SafetyError('Choose a Doze close profile, not a file-sorting recipe.')
    return profile(raw.get('mapping'), raw['schemas'].get('payments'), raw['schemas'].get('bank'))


def money(raw, mark):
    # No float conversion, implicit rounding, currency symbols or guessed separators.
    if not re.fullmatch(r'-?\d{1,12}(?:' + re.escape(mark) + r'\d{1,2})?', raw):
        raise SafetyError('Amount is not an exact plain decimal with at most two fractional digits.')
    try:
        return Decimal(raw.replace(mark, '.')).quantize(Decimal('.01'))
    except InvalidOperation as error:
        raise SafetyError('Invalid monetary amount.') from error


def reconcile(raw_profile, payments_csv, bank_csv):
    contract = validate_profile(raw_profile)
    mapping = contract['mapping']
    sources = {'payments': payments_csv, 'bank': bank_csv}
    parsed, normalized, issues = {}, {}, []
    blocked_batches = set()
    for side, text in sources.items():
        headers, rows = table(text)
        if set(headers) != set(contract['schemas'][side]):
            missing = sorted(set(contract['schemas'][side]) - set(headers))
            added = sorted(set(headers) - set(contract['schemas'][side]))
            raise SafetyError(f'Schema drift in {side}: missing {missing}; new {added}. Re-teach or explicitly review a new mapping. No partial reconciliation.')
        parsed[side] = rows
        normalized[side] = []
        columns = mapping[side]
        ids = Counter(row['values'][columns['id']].strip() for row in rows)
        for row in rows:
            values = row['values']
            batch = values[columns['batch']].strip()
            currency = values[columns['currency']].strip()
            ident = values[columns['id']].strip()
            try:
                if not batch or not ident:
                    raise SafetyError('Missing record ID or batch reference.')
                if currency not in CURRENCIES:
                    raise SafetyError('Currency must be an explicit supported uppercase three-letter code.')
                if ids[ident] != 1:
                    raise SafetyError('Duplicate record ID. Every occurrence is quarantined, not silently deduplicated.')
                result = {'id': ident, 'batch': batch, 'currency': currency, 'record': row['record']}
                for role in ('gross', 'fee') if side == 'payments' else ('amount',):
                    result[role] = money(values[columns[role]].strip(), mapping['decimal_mark'])
                if side == 'payments' and result['fee'] < 0:
                    raise SafetyError('Negative fees are unsupported; review refunds or fee reversals explicitly.')
                normalized[side].append(result)
            except SafetyError as error:
                issues.append({'source': side, 'record': row['record'], 'id': ident, 'batch': batch,
                               'reason': str(error)})
                # A bad row must not disappear and let the remaining part of a batch match.
                if batch:
                    blocked_batches.add(batch)
    groups, transfers = defaultdict(list), defaultdict(list)
    for row in normalized['payments']:
        groups[row['batch']].append(row)
    for row in normalized['bank']:
        transfers[row['batch']].append(row)
    settlements = []
    keys = set(groups) | set(transfers) | blocked_batches
    for batch in sorted(keys):
        payments, bank = groups[batch], transfers[batch]
        currencies = {r['currency'] for r in payments + bank}
        gross = sum((r['gross'] for r in payments), Decimal('0.00'))
        fee = sum((r['fee'] for r in payments), Decimal('0.00'))
        expected = gross - fee
        received = sum((r['amount'] for r in bank), Decimal('0.00'))
        if batch in blocked_batches:
            status, reason = 'invalid', 'At least one source row in this batch was quarantined.'
        elif len(currencies) != 1:
            status, reason = 'currency_conflict', 'Different currencies must never be added or matched.'
        elif not payments:
            status, reason = 'orphan', 'Bank transfer has no corresponding payment records.'
        elif not bank:
            status, reason = 'missing', 'No bank transfer carries this exact batch reference.'
        elif len(bank) != 1:
            status, reason = 'ambiguous', 'Multiple bank transfers share this reference. No best guess was made.'
        elif expected != received:
            status, reason = 'mismatch', 'Gross minus fees does not equal the bank amount, even to the cent.'
        else:
            status, reason = 'matched', 'Exact batch reference, one currency, one bank transfer, exact net amount.'
        amounts = {'gross': str(gross), 'fees': str(fee), 'expected': str(expected),
                   'received': str(received), 'difference': str(received - expected)}
        if len(currencies) > 1:
            amounts = dict.fromkeys(amounts)
        settlements.append({'batch': batch, 'currency': next(iter(currencies)) if len(currencies) == 1 else 'MIXED',
                            'status': status, 'reason': reason, 'gross': str(gross), 'fees': str(fee),
                            **amounts,
                            'payment_records': [r['record'] for r in payments], 'bank_records': [r['record'] for r in bank]})
    ready = bool(settlements) and not issues and all(s['status'] == 'matched' for s in settlements)
    # Totals are per currency. No meaningless sum of USD and EUR is ever displayed.
    totals = {}
    for currency in sorted(CURRENCIES):
        rows = [r for r in normalized['payments'] if r['currency'] == currency]
        if rows:
            gross = sum((r['gross'] for r in rows), Decimal('0.00'))
            fees = sum((r['fee'] for r in rows), Decimal('0.00'))
            totals[currency] = {'gross': str(gross), 'fees': str(fees), 'net': str(gross - fees)}
    report = {'format': 'doze-close-report-v1', 'ready': ready, 'model_calls': 0,
              'profile_sha256': contract['sha256'], 'totals': totals,
              'settlements': settlements, 'issues': issues,
              'source_records': {side: len(rows) for side, rows in parsed.items()},
              'source_sha256': {side: hashlib.sha256(text.encode()).hexdigest() for side, text in sources.items()},
              'matched': sum(s['status'] == 'matched' for s in settlements),
              'exceptions': sum(s['status'] != 'matched' for s in settlements) + len(issues),
              'limitations': 'Exact shared settlement IDs only. Two-decimal currencies only. No date/amount fuzzy matching, tax advice, account access or payments. Human review required.'}
    if isinstance(raw_profile, dict) and raw_profile.get('format') == 'doze-close-workflow-v1':
        report['workflow_sha256'] = fingerprint({'profile_sha256': contract['sha256'],
                                               'suite_sha256': raw_profile['suite_sha256']})
    report['sha256'] = fingerprint(report)
    return report


def csv_output(headers, rows):
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(headers)
    for row in rows:
        safe = []
        for value in row:
            text = str(value)
            # Untrusted IDs and reasons can become spreadsheet formula payloads.
            if isinstance(value, str) and text.lstrip().startswith(('=', '+', '-', '@')):
                text = "'" + text
            safe.append(text)
        writer.writerow(safe)
    return stream.getvalue()


def _to_cents(value):
    if not isinstance(value, Decimal):
        raise SafetyError('Subset-sum amounts must be exact Decimal values.')
    scaled = value * 100
    if scaled != scaled.to_integral_value():
        raise SafetyError('Subset-sum amounts must have at most two fractional digits.')
    return int(scaled)


def subset_sum_exact(items, target, *, max_items=24, max_subset_size=6, max_solutions=2, max_states=100000):
    """Bounded exact Decimal subset-sum search supporting negative refunds.

    Finds up to `max_solutions` (default 2) distinct subsets whose exact Decimal
    sum equals `target`. Distinguishes unique match vs ambiguous multi-match vs
    no_match vs bounded_out without ever using floating-point arithmetic.
    """
    if not isinstance(target, Decimal):
        raise SafetyError('Subset-sum target must be an exact Decimal.')
    if not isinstance(max_items, int) or max_items < 1:
        raise SafetyError('max_items must be a positive integer.')
    if not isinstance(max_subset_size, int) or max_subset_size < 1:
        raise SafetyError('max_subset_size must be a positive integer.')
    if not isinstance(max_solutions, int) or max_solutions < 1:
        raise SafetyError('max_solutions must be a positive integer.')

    target_cents = _to_cents(target)
    normalized = []
    for index, item in enumerate(items):
        if not isinstance(item, dict) or 'id' not in item or 'amount' not in item:
            raise SafetyError('Each subset-sum item must be a dict with id and Decimal amount.')
        normalized.append((str(item['id']), _to_cents(item['amount']), item))
    normalized.sort(key=lambda entry: (entry[0], entry[1]))

    if len(normalized) > max_items:
        return {
            'target': str(target.quantize(Decimal('.01'))),
            'status': 'bounded_out',
            'reason': f'Candidate count ({len(normalized)}) exceeds max_items ({max_items}).',
            'solutions': [],
            'solution_count_at_least': 0,
            'items_considered': len(normalized),
            'states_visited': 0,
        }

    n = len(normalized)
    suffix_pos = [0] * (n + 1)
    suffix_neg = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        val = normalized[i][1]
        suffix_pos[i] = suffix_pos[i + 1] + (val if val > 0 else 0)
        suffix_neg[i] = suffix_neg[i + 1] + (val if val < 0 else 0)

    solutions = []
    chosen = []
    states = 0
    bounded = False

    def search(start_idx, running):
        nonlocal states, bounded
        if len(solutions) >= max_solutions or bounded:
            return
        if len(chosen) >= max_subset_size or start_idx >= n:
            return
        if running + suffix_pos[start_idx] < target_cents or running + suffix_neg[start_idx] > target_cents:
            return
        for pos in range(start_idx, n):
            if len(solutions) >= max_solutions or bounded:
                return
            states += 1
            if states > max_states:
                bounded = True
                return
            next_sum = running + normalized[pos][1]
            chosen.append(pos)
            if next_sum == target_cents:
                solutions.append([
                    {**normalized[i][2], 'amount': str(normalized[i][2]['amount'].quantize(Decimal('.01')))}
                    for i in chosen
                ])
            if len(solutions) < max_solutions and len(chosen) < max_subset_size and pos + 1 < n:
                search(pos + 1, next_sum)
            chosen.pop()

    search(0, 0)

    if bounded and len(solutions) < max_solutions:
        status = 'bounded_out'
        reason = f'Search state budget ({max_states}) exhausted before proving uniqueness.'
    elif len(solutions) == 1:
        status = 'unique'
        reason = 'Exactly one subset sums to the exact target amount.'
    elif len(solutions) > 1:
        status = 'ambiguous'
        reason = 'Multiple distinct subsets sum to the exact same amount. Human review required.'
    else:
        status = 'no_match'
        reason = 'No subset within bounds sums to the exact target amount.'

    return {
        'target': str(target.quantize(Decimal('.01'))),
        'status': status,
        'reason': reason,
        'solutions': solutions,
        'solution_count_at_least': len(solutions),
        'items_considered': n,
        'states_visited': states,
    }


def reconcile_subset_payouts(raw_profile, payments_csv, bank_csv, *, max_items=24, max_subset_size=6):
    """Opt-in bounded Decimal subset-sum analysis on top of exact reconcile().

    1) N-to-1 consolidated payouts: checks whether an orphan bank transfer
       uniquely matches an exact subset of missing payment batches in the same
       currency (demoting overlapping unique claims to ambiguous).
    2) Partial-refund / held-item explanations: on single-currency mismatch
       batches with one bank transfer, checks whether a proper subset of payment
       rows in that batch sums to the exact received bank amount.
    """
    base = reconcile(raw_profile, payments_csv, bank_csv)
    contract = validate_profile(raw_profile)
    mapping = contract['mapping']

    _, pay_rows = table(payments_csv)
    pay_cols = mapping['payments']
    rows_by_record = {}
    for row in pay_rows:
        vals = row['values']
        try:
            gross = money(vals[pay_cols['gross']].strip(), mapping['decimal_mark'])
            fee = money(vals[pay_cols['fee']].strip(), mapping['decimal_mark'])
            rows_by_record[row['record']] = {
                'id': vals[pay_cols['id']].strip(),
                'record': row['record'],
                'batch': vals[pay_cols['batch']].strip(),
                'gross': gross,
                'fee': fee,
                'net': gross - fee,
            }
        except SafetyError:
            continue

    missing_by_currency = defaultdict(list)
    orphans = []
    mismatches = []
    for settlement in base['settlements']:
        if settlement['status'] == 'missing' and settlement['currency'] in CURRENCIES:
            missing_by_currency[settlement['currency']].append({
                'id': settlement['batch'],
                'batch': settlement['batch'],
                'amount': Decimal(settlement['expected']),
                'payment_records': settlement['payment_records'],
            })
        elif (settlement['status'] == 'orphan' and settlement['currency'] in CURRENCIES
              and len(settlement['bank_records']) == 1):
            orphans.append(settlement)
        elif (settlement['status'] == 'mismatch' and settlement['currency'] in CURRENCIES
              and len(settlement['bank_records']) == 1):
            mismatches.append(settlement)

    consolidated = []
    for orphan in orphans:
        currency = orphan['currency']
        candidates = missing_by_currency.get(currency, [])
        found = subset_sum_exact(
            candidates,
            Decimal(orphan['received']),
            max_items=max_items,
            max_subset_size=max_subset_size,
        )
        consolidated.append({
            'bank_batch': orphan['batch'],
            'bank_records': orphan['bank_records'],
            'currency': currency,
            'received': orphan['received'],
            **found,
        })

    # If two orphan payouts both uniquely claim the same missing payment batch,
    # neither claim is safe to auto-accept; demote both to ambiguous.
    batch_claims = defaultdict(list)
    for idx, entry in enumerate(consolidated):
        if entry['status'] == 'unique':
            for item in entry['solutions'][0]:
                batch_claims[(entry['currency'], item['batch'])].append(idx)
    overlapping = {idx for claimers in batch_claims.values() if len(claimers) > 1 for idx in claimers}
    for idx in sorted(overlapping):
        consolidated[idx]['status'] = 'ambiguous'
        consolidated[idx]['reason'] = 'Claimed payment batch overlaps another consolidated bank transfer. Human review required.'

    partial_matches = []
    for mismatch in mismatches:
        items = []
        for rec in mismatch['payment_records']:
            row = rows_by_record.get(rec)
            if row is not None:
                items.append({
                    'id': row['id'],
                    'record': row['record'],
                    'amount': row['net'],
                    'gross': str(row['gross']),
                    'fee': str(row['fee']),
                })
        found = subset_sum_exact(
            items,
            Decimal(mismatch['received']),
            max_items=max_items,
            max_subset_size=min(max_subset_size, max(1, len(items) - 1)),
        )
        excluded_witnesses = []
        all_ids = {item['id'] for item in items}
        for sol in found['solutions']:
            sol_ids = {item['id'] for item in sol}
            excluded_witnesses.append(sorted(all_ids - sol_ids))
        partial_matches.append({
            'batch': mismatch['batch'],
            'currency': mismatch['currency'],
            'expected': mismatch['expected'],
            'received': mismatch['received'],
            'difference': mismatch['difference'],
            'excluded_payment_ids': excluded_witnesses,
            **found,
        })

    result = {
        'format': 'doze-close-subset-v1',
        'base_report_sha256': base['sha256'],
        'profile_sha256': contract['sha256'],
        'model_calls': 0,
        'bounds': {'max_items': max_items, 'max_subset_size': max_subset_size},
        'consolidated_payouts': consolidated,
        'partial_matches': partial_matches,
        'limitations': 'Exact Decimal subset-sum diagnostics only. Ambiguous or overlapping subsets are never guessed. Human review required.',
    }
    result['sha256'] = fingerprint(result)
    return result


def packet(contract, payments_csv, bank_csv, approved_sha256):
    report = reconcile(contract, payments_csv, bank_csv)
    if approved_sha256 != report['sha256']:
        raise SafetyError('The approved report no longer matches these exact inputs and mapping. Reconcile and review again.')
    if not report['ready']:
        raise SafetyError('Handoff blocked: unresolved exceptions remain. Export the review evidence, not a clean handoff.')
    content = io.BytesIO()
    with zipfile.ZipFile(content, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('reconciliation.csv', csv_output(
            ['batch', 'currency', 'gross', 'fees', 'net', 'bank_amount', 'payment_records', 'bank_records'],
            [[s['batch'], s['currency'], Decimal(s['gross']), Decimal(s['fees']), Decimal(s['expected']),
              Decimal(s['received']), ' '.join(map(str, s['payment_records'])), ' '.join(map(str, s['bank_records']))]
             for s in report['settlements']]))
        archive.writestr('audit.json', json.dumps(report, indent=2))
        archive.writestr('profile.json', json.dumps(validate_profile(contract), indent=2))
        if contract.get('format') == 'doze-close-workflow-v1':
            from .close_workflow import validate_workflow
            archive.writestr('workflow.json', json.dumps(validate_workflow(contract), indent=2))
        archive.writestr('source-hashes.json', json.dumps(report['source_sha256'], indent=2))
        archive.writestr('READ-ME.txt', 'Doze reconciliation evidence, not tax advice or a bank statement.\n'
                          'Data record numbers are 1-based excluding the header. Source CSV contents are not included.\n'
                          'All included settlements matched exact references, currency and gross minus fees.\n'
                          'Human review of the column mapping and source completeness is still required.\n')
    return content.getvalue()
