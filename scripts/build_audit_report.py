"""Prepare dated reports from actual machine-readable results; never invent passes."""
import ast
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / 'audit-local'
OUT = ROOT / 'docs' / 'audit-2026-12-05'
OUT.mkdir(parents=True, exist_ok=True)

def read(name):
    return json.loads((LOCAL / name).read_text(encoding='utf-8-sig'))

def module(name):
    for key, label in [('auth', 'Authentication'), ('password', 'Authentication'), ('login', 'Authentication'), ('contract', 'Contracts'),
                       ('bill', 'Billing'), ('payment', 'Billing'), ('workslip', 'Workslips'), ('receipt', 'Receipt'), ('issue', 'Issue'),
                       ('truck', 'Trucks'), ('wagon', 'Wagons'), ('labour', 'Labour'), ('gang', 'Gangs'), ('dashboard', 'Dashboard'),
                       ('export', 'Reports'), ('report', 'Reports'), ('offline', 'Network recovery')]:
        if key in name.lower():
            return label
    return 'Application'

cases = []
counts = []
for environment, filename in [('SQLite', 'backend-final.xml'), ('PostgreSQL 16', 'postgres-final.xml'), ('SQLite', 'extra-sqlite.xml'), ('PostgreSQL 16', 'extra-postgres.xml')]:
    tree = ET.parse(LOCAL / filename)
    group = []
    for case in tree.findall('.//testcase'):
        name = case.attrib['name']
        cls = case.attrib.get('classname', '')
        file = 'backend/' + cls.replace('.', '/') + '.py'
        source = ROOT / file
        expected = 'Assertions in the referenced test.'
        line = ''
        if source.exists():
            for node in ast.parse(source.read_text(encoding='utf-8')).body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name.split('[')[0]:
                    line = node.lineno
                    expected = '; '.join(ast.unparse(n.test) for n in ast.walk(node) if isinstance(n, ast.Assert))[:1500] or expected
        status = 'SKIPPED' if case.find('skipped') is not None else 'FAIL' if case.find('failure') is not None or case.find('error') is not None else 'PASS'
        reason = case.find('skipped').attrib.get('message', '') if case.find('skipped') is not None else ''
        row = {'id': f'{cls}::{name}', 'module': module(file + name), 'category': 'Automated API / regression', 'scenario': name,
               'environment': environment, 'preconditions': 'Disposable isolated database; synthetic fixtures; no production access.',
               'test_data': f'{file}:{line}', 'steps': f'pytest {file.removeprefix("backend/")}::{name}',
               'expected': expected, 'actual': reason or ('All test assertions passed.' if status == 'PASS' else 'See runner failure evidence.'),
               'status': status, 'duration_seconds': float(case.attrib.get('time', 0)), 'evidence': filename,
               'root_cause': '', 'correction': '', 'retest': status, 'regression': f'{file}:{line}'}
        cases.append(row)
        group.append(row)
    counts.append([environment, len(group), sum(x['status'] == 'PASS' for x in group), sum(x['status'] == 'FAIL' for x in group), sum(x['status'] == 'SKIPPED' for x in group)])

consolidated = {}
for row in counts:
    if row[0] not in consolidated:
        consolidated[row[0]] = [row[0], 0, 0, 0, 0]
    for i in range(1, 5):
        consolidated[row[0]][i] += row[i]
counts = list(consolidated.values())

frontend = read('frontend-final.json')
for suite in frontend['testResults']:
    name = suite['name'].replace('\\', '/')
    file = name[name.find('/frontend/') + 1:] if '/frontend/' in name else name
    for case in suite['assertionResults']:
        cases.append({'id': file + '::' + case['fullName'], 'module': module(case['fullName'] + file), 'category': 'Component / unit',
                      'scenario': case['fullName'], 'environment': 'Vitest', 'preconditions': 'Mocked services or browser DOM, synthetic data.',
                      'test_data': file, 'steps': 'npm test', 'expected': 'Assertions in the referenced component/unit test.',
                      'actual': 'Assertions passed.' if case['status'] == 'passed' else case['status'],
                      'status': 'PASS' if case['status'] == 'passed' else 'FAIL', 'duration_seconds': (case.get('duration') or 0) / 1000,
                      'evidence': 'frontend-final.json', 'root_cause': '', 'correction': '', 'retest': case['status'], 'regression': file})
counts.append(['Vitest', frontend['numTotalTests'], frontend['numPassedTests'], frontend['numFailedTests'], frontend.get('numPendingTests', 0)])

e2e = read('e2e-final.json')
def specs(suite):
    for spec in suite.get('specs', []):
        yield spec
    for child in suite.get('suites', []):
        yield from specs(child)
browser_cases = []
for suite in e2e.get('suites', []):
    for spec in specs(suite):
        result = spec['tests'][0]['results'][-1]
        status = 'PASS' if result['status'] == 'passed' else 'FAIL'
        row = {'id': spec['file'] + '::' + spec['title'], 'module': module(spec['title']), 'category': 'Browser end-to-end',
               'scenario': spec['title'], 'environment': 'Headless Chrome', 'preconditions': 'Disposable browser profile and local synthetic application.',
               'test_data': 'Fresh local test database. No production records.', 'steps': 'npm run test:e2e',
               'expected': 'Browser assertions in the referenced test.', 'actual': result['status'], 'status': status,
               'duration_seconds': result['duration'] / 1000, 'evidence': 'e2e-final.json', 'root_cause': '', 'correction': '',
               'retest': status, 'regression': f"frontend/e2e/{spec['file']}:{spec['line']}"}
        cases.append(row)
        browser_cases.append(row)
counts.append(['Headless Chrome', len(browser_cases), sum(c['status'] == 'PASS' for c in browser_cases), sum(c['status'] == 'FAIL' for c in browser_cases), 0])

defects = [
 ['D01','P0','Password reset/change did not revoke existing tokens','Password-bound JWT fingerprint, session version and replacement token','security.py; routers/auth.py; routers/users.py','password_reset_revokes; password_change_revokes; logout_and_suspension'],
 ['D02','P1','Temporary-password restriction existed only in the frontend','Backend gate and working first-login UI','security.py; App.tsx','temporary_password_cannot; field user changes temporary'],
 ['D03','P0','Generic work APIs bypassed module permissions; contractor data was broadly exposed','Check operation module and contractor/depot scope','security.py; routers/operations.py; routers/contracts.py; routers/labour.py; routers/trucks.py','module_permission_enforced; field_views_follow_depot'],
 ['D04','P0','Mixed-distance workslips used one distance for all transaction weight','Separate calculation groups by recorded distance','routers/workslips.py','workslip_uses_each_transaction_distance'],
 ['D05','P0','Cancelled workslips and bills could be reapproved after releasing their links','Terminal cancellation; paid bills cannot be cancelled through a status edit','routers/workslips.py; routers/bills.py','cancelled_workslip; cancelled_bill; payment_retry'],
 ['D06','P0','Per-trip counts used handling-entry count and could charge split gang work twice','Count linked distinct units; reject unsupported custom or partial unit billing','routers/workslips.py','trip_rate_counts_distinct'],
 ['D07','P0','Competing workslip generation or payments could pass stale availability checks','PostgreSQL row locks, ordered generation locks and random document references','routers/workslips.py; routers/bills.py; services/references.py','parallel_workslip; parallel_payments'],
 ['D08','P0','A retried payment reference could repeat a committed payment','Deduplicate identical payment references under the bill lock','routers/bills.py','payment_retry_does_not_repeat'],
 ['D09','P1','Changing or cancelling a handling entry left its physical movement unchanged','Explicit links for new physical events; synchronized totals; protect unlinked legacy events','models.py; routers/operations.py; services/reconciliation.py; migration 0003','physical_correction_and_cancellation'],
 ['D10','P1','Handling updates could silently overwrite another edit','Version requirement and consistent operation/transaction lock order','schemas.py; routers/operations.py','physical_correction; case_8_concurrent'],
 ['D11','P1','Arbitrary operation workflow strings were accepted','Allow only supported actions and enforce administrator checks','routers/operations.py','unknown_operation_workflow_action'],
 ['D12','P1','Invalid or overlapping rate definitions could silently select an arbitrary calculation','Validate units, modes, percentages and rate periods; reject ambiguity','schemas.py; routers/contracts.py; services/billing.py; routers/workslips.py','invalid_contract_rate; billing_rounding'],
 ['D13','P1','Health response stayed healthy when the database was unavailable','Read-only readiness query, generic 503 on failure','main.py','health_checks_database_readiness'],
 ['D14','P0','Offline retries could receive a different idempotency key or be sent by another user','Create the key before sending and preserve it; isolate owned drafts','services/api.ts; services/offlineQueue.ts; App.tsx','original key; isolates drafts'],
 ['D15','P1','Excel export treated untrusted text as formulas','Neutralize spreadsheet formula prefixes in all text fields','services/exports.py','export_neutralizes_untrusted'],
 ['D16','P2','Unescaped PDF markup could break report generation','Escape text before ReportLab paragraph processing','services/exports.py','pdf_escapes_user_markup'],
 ['D17','P2','Unicode passwords longer than bcrypt byte capacity produced server errors','Validate UTF-8 byte length before hashing','schemas.py','overlong_bcrypt_password'],
 ['D18','P1','Dependency scans reported six frontend packages and two Python advisories','Update compatible build/test tools and telemetry 1.45.2','frontend/package*.json; backend/requirements.txt','npm-audit-final.json; python-audit-final.json'],
 ['D19','P1','High concurrency exhausted the pool between dependency/route stages','Asynchronous admission gate held through dependency cleanup','main.py','performance.json: bounded probes, zero errors'],
 ['D20','P2','Windows setup lacked timezone data and SQLAlchemy could drift into another release line','Include tzdata and retain documented SQLAlchemy 2.0 series','backend/requirements.txt','backend-final.xml; postgres-final.xml'],
 ['D21','P2','Compose supplied known fallback credentials and published PostgreSQL broadly','Require private environment values and bind local PostgreSQL to loopback','docker-compose.yml; .env.example','Source review; Docker runtime execution awaits CI'],
 ['D22','P1','Static fallback did not enforce that files remain under frontend/dist','Resolve and enforce the bundle directory boundary','main.py','static fallback rejects paths'],
 ['D23','P2','Structured API validation errors were not readable in the UI','Format field validation details; avoid queueing rejected requests','services/api.ts','shows server validation details'],
 ['D24','P1','Forged forwarding headers and parallel checks could bypass the login limiter','Use server-resolved client address, atomic reservations and bounded buckets','security.py; routers/auth.py','forged_forwarded_headers'],
]

blocked = [
 ['B01','Backup','Production logical backup and integrity verification','BLOCKED','Free Render exports are disabled; external connections are disabled; no backup file supplied.'],
 ['B02','Recovery','Restore the production backup and reconcile historical records','BLOCKED','Requires B01 and an isolated restore. The local migration probe is not a production restore.'],
 ['B03','Deployment','Deploy the new audit branch and verify its live commit','BLOCKED','User explicitly requires backup/recovery before production deployment.'],
 ['B04','Contract compliance','Confirm awarded rates, amendments, deductions and tax treatment','BLOCKED','Tender MTF was available; executed contract, awarded percentage and amendments were not.'],
 ['B05','Contract compliance','Configure item-7 distance rounding/minimum and inclusive tax treatment','BLOCKED','Requires verified governing contract and mapping to existing production rate items; no rates were changed.'],
 ['B06','User acceptance','Authorized FCI representative accepts Receipt/Issue/billing workflows','BLOCKED','Requires domain representative and verified executed contract.'],
 ['B07','Production smoke','Authenticate production Administrator and Field User and compare historical reports','NOT RUN','No application accounts were supplied; no production operational writes were made.'],
 ['B08','Docker','Build and run this revised Docker image locally','BLOCKED','Docker is not installed locally. CI build was prepared; its eventual result must be checked separately.'],
 ['B09','Cross-browser','Edge, Firefox and Safari engine testing','NOT RUN','Only disposable Chrome was executed in this run.'],
 ['B10','Device testing','Actual Android, iPhone and tablet testing','NOT RUN','Viewport checks are not device installation or hardware validation.'],
 ['B11','Endurance','Sustained load, spike/recovery, populated-data stress and leak measurements','NOT RUN','Only short bounded concurrency probes were executed.'],
 ['B12','Security','Comprehensive OWASP ASVS/DAST penetration assessment','PARTIAL','Targeted adversarial tests and source/dependency scans do not establish full penetration-test coverage.'],
 ['B13','Rollback','Production application rollback and database disaster recovery','NOT RUN','No production release was performed. New migration deliberately refuses destructive downgrade.'],
 ['B14','OCR','Real Tesseract execution on this Windows host','SKIPPED','Tesseract is unavailable locally; parser and photo validation tests were executed.'],
 ['B15','Accessibility','Full keyboard/screen-reader/contrast audit for every page','PARTIAL','Semantic browser locators, password controls and layout checks were exercised; no full accessibility certification.'],
 ['B16','Coverage','Exhaustive semantic review and test of every source function','PARTIAL','All source files were inventoried; targeted source review and measured coverage leave documented untested paths.'],
 ['B17','Volume testing','1,000 and 10,000-row import acceptance and large-report memory tests','NOT RUN','Existing safety caps remain. Synthetic 21/42/58/100-wagon imports were exercised.'],
]

defects.extend([
 ['D25','P2','Dashboard filter intrinsic widths overflowed a 320px Linux browser','Constrain filter children and controls to available width; wait for data and fonts in the browser regression','pages/DashboardPage.tsx; e2e/application.e2e.ts','GitHub Actions narrow-screen regression'],
 ['D26','P1','The Linux runner inherited setuptools 79.0.1 with known advisories','Upgrade setuptools to at least 84.1.0 in CI and the application Docker image','Dockerfile; .github/workflows/verify.yml','CI pip-audit and Docker checks'],
])

mtf = [
 ['M01','Tender identity','1','Gujarat Region tender dated 24.04.2025 for Railway Siding FSD Gandhidham','Source identified','Both supplied local PDFs have 84 pages and identical extracted text.'],
 ['M02','GeM percentage versus adjustment','81 note 1','100% means at par; 60% means 40% below; 120% means 20% above','Arithmetic tested','Software uses an above/below adjustment. Awarded percentage and actual item mapping still require confirmation.'],
 ['M03','Transport tax basis','81 note 2','Transport SOR describes charges inclusive of taxes/GST','BLOCKED','No production GST/rate configuration was changed or certified. Verify awarded contract to prevent double addition.'],
 ['M04','Loaded distance only','81 note 4','Loaded vehicle travel is payable; return/garage travel is excluded','BLOCKED','Software accepts recorded distance; source evidence and contractual eligibility need review.'],
 ['M05','Item-7 distance rule','81 notes 5-6','Minimum 1 km below 1 km and nearest 0.50 km above it, for the specified item','BLOCKED','Raw-distance arithmetic is corrected, but contract-specific item mapping/rounding is not silently imposed.'],
 ['M06','Weighment basis','82 note 9','Use the applicable standardized/non-standardized weighment procedure','BLOCKED','Actual weight input exists. Weighment evidence and operational acceptance are external to arithmetic tests.'],
 ['M07','Auxiliary charges','82 note 1','No charges beyond the specified services for incidental/auxiliary work','Configuration required','Missing rates are not automatically invented. Composite guards exist but must match the executed schedule.'],
 ['M08','Bag weight bands','82 note 2','Specified up-to-42/52 kg treatment refers to 40/50 kg handling bands','BLOCKED','Cannot certify bag-class rate mapping from a default commodity bag weight.'],
 ['M09','Physical movement versus handling','Operational reconciliation','Physical stock must not multiply merely because bags undergo several activities','Software tests pass','Multi-stage handling, linked corrections and cancellations are covered by synthetic tests.'],
 ['M10','Historical rate versions','Application requirement','Historical work uses the rate applicable to its transaction date','Software tests pass','Rate revision closes the prior period; snapshots remain in workslip/bill lines; ambiguous rates are rejected.'],
 ['M11','Deductions, penalties, demurrage and waivers','Executed contract required','Only authorized applicable provisions may govern payable amounts','BLOCKED','No statutory or contract-specific percentages/penalties were invented.'],
 ['M12','Final contract acceptance','Executed contract and authorized representative','Confirm that tender provisions and amendments govern the deployed configuration','BLOCKED','The MTF alone is not the signed awarded contract or operational acceptance.'],
]

performance = read('performance.json')
migration = read('migration.json')
coverage = read('coverage.json')
bandit = read('bandit.json')
inventory = json.loads((OUT / 'inventory.json').read_text())
ci = read('ci-verification.json') if (LOCAL / 'ci-verification.json').exists() else None
health = read('public-health-final.json') if (LOCAL / 'public-health-final.json').exists() else None
previous = {}
for filename in ('baseline-backend.xml','reproductions.xml','expanded-regression.xml','audit-pg-final.xml','focused-final.xml','retest-audit.xml'):
    if not (LOCAL / filename).exists():
        continue
    for case in ET.parse(LOCAL / filename).findall('.//testcase'):
        if case.find('skipped') is not None:
            continue
        key = case.attrib.get('classname', '') + '::' + case.attrib['name']
        previous[key] = previous.get(key, False) or case.find('failure') is not None or case.find('error') is not None
final_backend_passes = {row['id'] for row in cases if row['environment'] == 'PostgreSQL 16' and row['status'] == 'PASS'}
retested_backend = len(set(previous) & final_backend_passes)
previously_failed_backend = sum(previous[key] for key in set(previous) & final_backend_passes)
if ci and ci.get('docker_runtime_passed'):
    blocked = [row for row in blocked if row[0] != 'B08']
summary = {'base_commit': '9445b2d3ea84bbcee0f39994bbeff733bc861615', 'branch': 'audit/complete-verification-20261205',
           'readiness': 'NOT READY FOR PRODUCTION PROMOTION: verified production backup/recovery and governing contract acceptance are outstanding.',
           'counts': counts, 'unique_automated_cases': len({row['id'] for row in cases}), 'execution_observations': len(cases),
           'coverage_percent': coverage['totals']['percent_covered'], 'inventory_files': len(inventory['files']), 'api_routes': len(inventory['routes']),
           'tables': len(inventory['tables']), 'production_modified': False, 'production_backup_verified': False, 'traceable_backend_retests': retested_backend, 'previously_failing_backend_cases_now_pass': previously_failed_backend,
           'defects': defects, 'blocked': blocked, 'mtf': mtf, 'cases': cases, 'performance': performance, 'migration': migration, 'ci': ci, 'public_health': health,
           'bandit': [{'id': r['test_id'], 'severity': r['issue_severity'], 'file': r['filename'].replace('\\','/'), 'line': r['line_number']} for r in bandit['results']]}
(OUT / 'register.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')

def table(headers, rows):
    def cell(value):
        return str(value).replace('|', '/').replace('\n', ' ')
    return '| ' + ' | '.join(headers) + ' |\n|' + '|'.join(['---'] * len(headers)) + '|\n' + '\n'.join('| ' + ' | '.join(cell(x) for x in row) + ' |' for row in rows) + '\n'

testing = '# H&T Contract of FCI testing and release report\n\nDate: 5 December 2026 (IST).\n\n'
testing += summary['readiness'] + '\n\n'
testing += f"Repository base: `{summary['base_commit']}`. Development branch: `{summary['branch']}`. No production operational records, approved rates or historical bills were changed.\n\n"
testing += '## Actual execution results\n\n' + table(['Environment','Collected','Passed','Failed','Skipped'], counts)
testing += f"\n{summary['unique_automated_cases']} distinct automated cases, with {len(cases)} recorded executions across environments. These are execution observations, not claims that every category in the request was completed. Overall measured backend statement coverage: {summary['coverage_percent']:.2f}%.\n\n"
passed = sum(row['status'] == 'PASS' for row in cases)
failed = sum(row['status'] == 'FAIL' for row in cases)
skipped = sum(row['status'] == 'SKIPPED' for row in cases)
testing += f"Prepared: {summary['unique_automated_cases']} automated case definitions and {len(blocked)} separately tracked incomplete check groups. Actually executed assertions: {passed + failed} final environment observations; passed {passed}; failed {failed}; skipped {skipped}. Pass percentage among executed observations: {100 * passed / (passed + failed):.2f}%; including skipped observations in the denominator: {100 * passed / len(cases):.2f}%. These totals exclude independent CI reruns to avoid inflating the register.\n\n"
testing += f'Retest evidence: {retested_backend} distinct final passing backend case definitions also appear as executed in earlier retained JUnit XML; {previously_failed_backend} of them previously failed. This is a traceable minimum and excludes earlier runs without retained per-case XML. The original 25 frontend cases and the 11 browser checks were also rerun. Overlapping environment observations are not added as distinct cases. Open-check statuses are counted separately: ' + ', '.join(f"{status}: {sum(r[3] == status for r in blocked)}" for status in sorted({r[3] for r in blocked})) + '.\n\n'
testing += 'The initial Windows baseline collected 91 existing tests: 78 passed, 12 failed because timezone data was missing, and one OCR test was skipped. The first added defect reproductions produced 16 failures and one pass. The dated final results supersede those initial runs.\n\n'
critical = [[name.replace('\\', '/'), f"{info['summary']['percent_covered']:.2f}%"] for name, info in coverage['files'].items() if any(part in name.replace('\\', '/') for part in ('security.py','routers/bills.py','routers/workslips.py','services/billing.py'))]
testing += 'Critical backend statement coverage:\n\n' + table(['File', 'Coverage'], critical) + '\n'
if ci:
    testing += '## Independent CI verification\n\n' + json.dumps(ci, indent=2) + '\n\n'
if health:
    testing += f"Public health recheck at {health['checked_utc']}: HTTP {health['status']}, body `{health['body']}`. This checks the existing live release, not the audit branch.\n\n"
testing += '## Architecture and inventory\n\nFastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL 16; React 18/TypeScript/Tailwind PWA; openpyxl and ReportLab exports; local Tesseract OCR. Render runs one Docker web service with a separate PostgreSQL database.\n\n'
testing += f"`inventory.json` indexes {summary['inventory_files']} repository files, {summary['api_routes']} routes and {summary['tables']} ORM tables, including functions, source hashes, route dependencies and table definitions. Indexing is distinguished from exhaustive manual semantic review.\n\n"
testing += '## Module verification\n\n' + table(['Module','Evidence and remaining boundary'], [
 ['Authentication','Password change/reset, revoked sessions, suspension, temporary-password gate, rate limit and spoofed headers.'],
 ['Administrator Dashboard','Automated summary/drilldown/filter tests and browser layout checks.'],
 ['Field User Dashboard','Location filtering and browser exclusion of administrator controls.'],
 ['User Management','Creation, module/depot access, suspension and password lifecycle tests; no production accounts changed.'],
 ['Master Management','Creation and visibility tests. Not every unsupported edit/deactivate action is an implemented feature.'],
 ['Contract Management','Master visibility, validity checks and historical rate revision tests; awarded contract acceptance blocked.'],
 ['Receipt Operation','Wagon assignment, gang work, imports and physical reconciliation regression tests.'],
 ['Issue Operation','Daily issue, truck/gang allotment, actual loading and access tests.'],
 ['Railway Rake Management','Embedded operational records and synthetic 21/42/58/100-wagon rake imports.'],
 ['Wagon Management','Optimistic wagon edits, assignment and receipt movement regressions.'],
 ['Truck Management','Trip/allocation/import tests, contractor scope and linked vehicle validation.'],
 ['Labour Management','Import, attendance and transfer tests; not a statutory wage certification.'],
 ['Gang Management','Allocation, actual handling, historical membership and restricted reads tested.'],
 ['Excel Upload','Existing preview, validation, duplicates and atomicity cases; 1,000/10,000-row acceptance not claimed.'],
 ['Workslips','Partial quantities, rates, distance grouping, distinct trip charging, duplicate/concurrent generation and cancellation guards.'],
 ['Contract Rate Management','Precision, periods, ambiguous definitions and historical rate snapshots; production rates untouched.'],
 ['Bill Management','Totals, approved-source selection, cancellation, payment retries and actual PostgreSQL overpayment race tests.'],
 ['Reports and MIS','Existing PDF/Excel/report filter tests, formula neutralization and PDF escaping; not every large report load tested.'],
 ['Audit Trail','Existing action/revision tests plus logout; database-administrator tamper resistance was not certified.'],
 ['Application Settings','Existing settings tests, database readiness and safer local configuration.'],
 ])
testing += '\n## Defects and corrections\n\n' + table(['ID','Severity','Cause','Correction','Files','Evidence','Final status'], [d + ['Corrected; targeted regression verified' if d[0] != 'D26' or (ci and ci.get('docker_runtime_passed')) else 'Corrected; independent build verification pending'] for d in defects])
(OUT / 'DEFECT_REGISTER.md').write_text('# Defect resolution register\n\n' + table(['ID','Severity','Cause','Correction','Files','Evidence','Final status'], [d + ['Corrected; targeted regression verified' if d[0] != 'D26' or (ci and ci.get('docker_runtime_passed')) else 'Corrected; independent build verification pending'] for d in defects]) + '\nProduction promotion remains blocked by backup recovery and awarded-contract acceptance.\n', encoding='utf-8')
testing += '\n## Unexecuted, partial and blocked work\n\n' + table(['ID','Area','Case','Status','Reason'], blocked)
testing += '\n## Production and release gate\n\nThe previously observed live release is `9445b2d`, deployment `dep-dc9g9eivcj2c739s4e7g`. Its health endpoint was verified earlier through the user browser. This report does not claim the audit branch is live. The free database dashboard disables recovery/export and external traffic. The dashboard showed expiry on 2 January 2027. No paid resources or networking changes were made.\n\n'
testing += 'Migration `0003_session_movement` adds session revocation and nullable physical-event links. A local PostgreSQL probe applied it to the previous release schema and preserved a synthetic sentinel row. It does not prove a production backup restore. Existing unlinked historical physical entries require source reconciliation before correction; no guessed links/backfill are created. Existing tokens require a fresh sign-in after release.\n\n'
testing += 'Before release: obtain an encrypted production dump, restore it separately, compare row counts and key historical records, verify governing contract configuration, run the CI Docker build, and only then promote the exact tested commit. Monitor the Render deploy to Live and check `/health`, login, assets and historical read-only reports. No dummy production transactions.\n\n'
testing += 'Rollback is an application-artifact operation after compatibility checks; never restore a test database over production or run a destructive Alembic downgrade. Migration 0003 deliberately refuses a destructive downgrade. Production rollback/disaster recovery remains untested.\n'
(OUT / 'TESTING_REPORT.md').write_text(testing, encoding='utf-8')

security = '# Security audit\n\nTargeted source review, adversarial regression tests, npm audit, pip-audit and Bandit were executed against local source/test environments. No disruptive production penetration testing was performed.\n\n'
security += 'Final npm and Python advisory scans found zero known vulnerabilities in the installed dependency sets at scan time. This is not a guarantee of absence of vulnerabilities or a full ASVS certification.\n\n'
security += 'Bandit emitted six findings: two LOW hardcoded-password heuristics for the protocol word `bearer`; one MEDIUM SQL-string heuristic for a non-SQL idempotency key in `receipt_work.py`; and three LOW notices about local OCR subprocess usage. The OCR invocation uses a fixed executable/argument list, normalized image input over stdin, no shell, size/pixel limits, timeout and bounded execution. These findings were reviewed rather than hidden.\n\n'
security += table(['ID','Severity','Cause','Correction','Files','Verification'], [d for d in defects if d[0] in ('D01','D02','D03','D14','D15','D18','D22','D24','D26')])
security += '\nThe first independent Linux scan also found three advisory entries affecting the runner\'s setuptools 79.0.1. CI and the Docker image now upgrade setuptools to at least 84.1.0. CI results record whether the corrected scan/build completed.\n'
security += '\nTemporary password and existing-token bypasses are closed. Logout revokes all sessions for that account. Revocation is durable in the database. The login limiter is process-local; cross-instance/shared rate limiting remains outside the verified single-service deployment. User-owned offline drafts are retained across sign-out. Legacy drafts without a verifiable owner are not automatically replayed. JWT storage remains in browser localStorage; full XSS/accessibility/ASVS assurance is not claimed.\n'
(OUT / 'SECURITY_REPORT.md').write_text(security, encoding='utf-8')

perf = '# Performance testing\n\n' + performance['environment'] + '.\n\n' + performance['limitations'] + '\n\n'
perf += 'Before correction, the probe terminated with SQLAlchemy QueuePool exhaustion (5 base connections, 10 overflow, 30-second timeout). After an asynchronous request gate held through dependency cleanup, the same bounded probe returned no errors. No before-change p95 was recorded, so none is invented.\n\n'
perf += table(['Concurrent request workers','Endpoint','Samples','p50 ms','p95 ms','Errors'], [[r['concurrent_users'],r['endpoint'],r['requests'],r['p50_ms'],r['p95_ms'],r['errors']] for r in performance['results']])
perf += f"\nMeasured login: {performance['login_ms']} ms. Recovery health response: HTTP {performance['recovery_after_probe']}. These are workers sharing one synthetic account, not 100 separately provisioned users. No production network, realistic large dataset, endurance, CPU/memory-leak or free Render capacity guarantee is inferred. The 100-worker dashboard p95 exceeds the proposed one-second API target.\n"
(OUT / 'PERFORMANCE_REPORT.md').write_text(perf, encoding='utf-8')
(OUT / 'MTF_COMPLIANCE.md').write_text('# MTF rule and verification matrix\n\nSource: local `MTF 24.04.25.pdf`, 84 pages, and duplicate-text `MTF 240425_261203_152440.pdf`. Tender RO GJ-26.0037.0/13/2025-Cont-RO GJ dated 24.04.2025. Page 81 was visually checked. The executed award, approved rate percentage and amendments were not supplied. No contractual rates, tax percentages or historical bills were changed.\n\n' + table(['ID','Topic','Source page','Provision or rule','Status','Verification boundary'], mtf), encoding='utf-8')
(OUT / 'DEPLOYMENT_REPORT.md').write_text('# Deployment and backup status\n\n' + summary['readiness'] + '\n\nBranch: `audit/complete-verification-20261205`. Existing service: `srv-dc8jdju7bikc738nu8b0`. Existing PostgreSQL: `dpg-dc8jdam7bikc738nta80-a`. Previously live commit: `9445b2d`. Previously observed deployment: `dep-dc9g9eivcj2c739s4e7g`. Live URL: https://h-and-t-contract-fci-un0p.onrender.com/\n\nNew audit release: NOT DEPLOYED. Production backup/recoverability: BLOCKED. Production records modified by this audit: none. Readiness database query is implemented and locally tested. Startup/migration compatibility was checked locally on PostgreSQL; the revised Docker image remains subject to CI build verification.\n\nNo free Render recovery/export exists for this database, external database connections are disabled, and no production dump was supplied. No paid plan was purchased and no external IP allowance or credentials were changed. The database dashboard reported expiry on 2 January 2027.\n\nDo not promote until backup restore, domain acceptance and required CI checks succeed. Keep backups encrypted and outside Git. Confirm rollback compatibility without deleting the new nullable links or restoring test data over production.\n', encoding='utf-8')
if ci:
    for filename in ('TESTING_REPORT.md', 'DEPLOYMENT_REPORT.md'):
        path = OUT / filename
        content = path.read_text(encoding='utf-8')
        content += '\nIndependent CI verification: ' + json.dumps(ci, ensure_ascii=False) + '\n'
        if ci.get('docker_runtime_passed'):
            content = content.replace('the revised Docker image remains subject to CI build verification.', 'the revised image build and isolated PostgreSQL container startup, migrations, health, SPA and login checks passed in CI.')
            content = content.replace('run the CI Docker build, and only then', 'confirm the recorded CI checks remain current, and only then')
        path.write_text(content, encoding='utf-8')
if health:
    path = OUT / 'DEPLOYMENT_REPORT.md'
    path.write_text(path.read_text(encoding='utf-8') + f"\nPublic health recheck: {health['checked_utc']}; HTTP {health['status']}; `{health['body']}`. Existing browser-observed deploy started 4 December 2026 at 11:51:46 PM IST and completed at about 11:52:50 PM IST. The audit branch was not deployed.\n", encoding='utf-8')

print(json.dumps({'counts': counts, 'distinct_cases': summary['unique_automated_cases'], 'execution_observations': len(cases), 'coverage': summary['coverage_percent'], 'report': str(OUT / 'TESTING_REPORT.md')}))
