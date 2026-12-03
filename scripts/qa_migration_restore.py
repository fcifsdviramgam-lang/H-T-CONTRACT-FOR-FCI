"""Verify pg_dump/restore and additive migrations on a synthetic local DB.

Usage: python scripts/qa_migration_restore.py --baseline SOURCE --env PRIVATE_JSON
       --artifacts PRIVATE_DIRECTORY --evidence SANITIZED_JSON
The input environment must reference a disposable loopback fci_test_ database.
The script creates fresh databases, never drops or resets an existing database.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline', required=True)
    parser.add_argument('--env', required=True)
    parser.add_argument('--artifacts', required=True)
    parser.add_argument('--evidence', required=True)
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1]
    artifacts = Path(args.artifacts)
    env = json.loads(Path(args.env).read_text())
    url = make_url(env['DATABASE_URL'])
    if url.host not in ('localhost', '127.0.0.1') or not (url.database or '').startswith('fci_test_'):
        raise RuntimeError('Only a disposable loopback fci_test_ database is permitted')
    # This named QA container is created locally; no remote host or credentials
    # are passed to Docker commands or emitted in the evidence.
    prefix = ['docker', 'exec', '-i', 'fci-qa-postgres']
    def digest(name, tree, tag):
        output = artifacts / (tag + '.json')
        subprocess.run([sys.executable, str(source/'scripts/qa_release_checks.py'), 'digest', '--source', str(tree), '--output', str(output)],
            env=dict(env, DATABASE_URL=url.set(database=name).render_as_string(hide_password=False)), check=True)
        return json.loads(output.read_text())
    before = digest(url.database, args.baseline, 'original-digest')
    backup = artifacts/'synthetic-pre-migration.dump'
    started = time.perf_counter()
    with backup.open('wb') as stream:
        subprocess.run(prefix+['pg_dump', '-U', 'fci_test', '-d', url.database, '-Fc', '--no-owner', '--no-acl'], stdout=stream, check=True)
    backup.chmod(0o600)
    dump_ms = round((time.perf_counter()-started)*1000, 2)
    names = ['fci_test_restore_'+secrets.token_hex(4), 'fci_test_rollback_'+secrets.token_hex(4)]
    restored = []
    for name in names:
        with create_engine(url, isolation_level='AUTOCOMMIT').connect() as connection:
            connection.exec_driver_sql('CREATE DATABASE '+name)
        started = time.perf_counter()
        with backup.open('rb') as stream:
            subprocess.run(prefix+['pg_restore','-U','fci_test','-d',name,'--no-owner','--no-acl','--exit-on-error'], stdin=stream, check=True)
        after_restore = digest(name, args.baseline, name+'-digest')
        assert before == after_restore, 'Restored data does not match original data'
        restored.append({'all_table_hashes_match': True, 'restore_ms': round((time.perf_counter()-started)*1000,2)})
    current_env = dict(env, DATABASE_URL=url.set(database=names[0]).render_as_string(hide_password=False))
    subprocess.run([str(Path(sys.executable).parent/'alembic'),'upgrade','head'], cwd=source/'backend',env=current_env,check=True)
    migrated = digest(names[0], source, 'migrated-digest')
    assert before == migrated, 'Migration changed historical data'
    engine = create_engine(current_env['DATABASE_URL'])
    column = next(c for c in inspect(engine).get_columns('physical_movements') if c['name']=='source_handling_transaction_id')
    assert column['nullable']
    assert 'uq_active_bill_workslip' in {i['name'] for i in inspect(engine).get_indexes('bill_workslip_links')}
    assert 'uq_bill_payment_reference' in {i['name'] for i in inspect(engine).get_indexes('payments')}
    with engine.connect() as connection:
        assert connection.execute(text('SELECT count(*) FROM physical_movements WHERE source_handling_transaction_id IS NOT NULL')).scalar()==0
    private_env = artifacts/'restored-env.json'
    private_env.write_text(json.dumps(current_env)); private_env.chmod(0o600)
    evidence = {'scope':'Synthetic local PostgreSQL 16 only; not production backup verification',
        'baseline':'6e8f333', 'migrations':['0002_link_physical_sources','0003_financial_uniqueness'],
        'tables_compared':len(before),'rows_compared':sum(v['rows'] for v in before.values()),'dump_ms':dump_ms,
        'backup_bytes':backup.stat().st_size,'restore_checks':restored,'historical_row_hashes_preserved':True,
        'legacy_provenance_left_null':True,'financial_unique_indexes_verified':True,
        'production_backup_verified':False,'production_migrations_applied':False}
    Path(args.evidence).write_text(json.dumps(evidence,indent=2)+'\n')


if __name__=='__main__':
    main()
