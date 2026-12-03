"""Positive reads of each lookup/register plus non-UI configuration routes."""
from datetime import date
from app.models import AuditLog
from .test_mandatory_cases import _create_op
from .test_audit_regressions import transaction
from .test_financial_regressions import slip_payload


def test_lookup_register_configuration_and_individual_attendance_paths(client,seeded_env,db_session):
    env=seeded_env; ah=env['admin_headers']; fh=env['field_headers']
    for path,key in [('depots','depot'),('sidings','siding'),('godowns','godown'),('commodities','commodity'),('contractors','contractor')]:
        response=client.get('/api/v1/masters/'+path,headers=fh)
        assert response.status_code==200
        assert env[key]['id'] in {row['id'] for row in response.json()}
    contracts=client.get('/api/v1/contracts',headers=fh).json()
    assert env['contract']['id'] in {c['id'] for c in contracts}
    rates=client.get(f"/api/v1/contracts/{env['contract']['id']}/rates",headers=ah).json()
    assert len(rates)==7 and all(r['effective_rate']=='250.0000' for r in rates)
    activity=client.post('/api/v1/masters/activity-types',headers=ah,json={'code':'QA_CUSTOM_ONLY','name':'Synthetic test activity','category':'BOTH'})
    assert activity.status_code==201
    assert any(a['code']=='QA_CUSTOM_ONLY' for a in client.get('/api/v1/masters/activity-types?category=ISSUE',headers=fh).json())
    setting=client.put('/api/v1/masters/settings/QA_ONLY',headers=ah,json={'value':'synthetic-1'})
    assert setting.status_code==200
    assert client.put('/api/v1/masters/settings/QA_ONLY',headers=ah,json={'value':'synthetic-2'}).status_code==200
    assert any(s['key']=='QA_ONLY' and s['value']=='synthetic-2' for s in client.get('/api/v1/masters/settings',headers=ah).json())
    audit=db_session.query(AuditLog).filter_by(action='SETTING_UPDATED').order_by(AuditLog.id.desc()).first()
    assert audit.previous_value=={'value':'synthetic-1'}
    gang=client.post('/api/v1/labour/gangs',headers=fh,json={'gang_code':'QA_INVENTORY','gang_name':'Synthetic inventory gang','contractor_id':env['contractor']['id']}).json()
    labour=client.post('/api/v1/labour/labourers',headers=fh,json={'labour_code':'QA_INVENTORY','full_name':'Synthetic inventory labourer','contractor_id':env['contractor']['id'],'current_gang_id':gang['id']}).json()
    for status in ['PRESENT','HALF_DAY']:
        result=client.post('/api/v1/labour/attendance',headers=fh,json={'attendance_date':str(date.today()),'labourer_id':labour['id'],'gang_id':gang['id'],'status':status})
        assert result.status_code==201
    assert any(g['id']==gang['id'] for g in client.get('/api/v1/labour/gangs',headers=fh).json())
    assert any(l['id']==labour['id'] for l in client.get('/api/v1/labour/labourers',headers=fh).json())
    assert db_session.query(AuditLog).filter_by(action='ATTENDANCE_UPDATED').count()==1
    truck=client.post('/api/v1/trucks',headers=fh,json={'registration_number':'QA-INVENTORY','contractor_id':env['contractor']['id']}).json()
    assert any(t['id']==truck['id'] for t in client.get('/api/v1/trucks',headers=fh).json())
    op=_create_op(client,fh,env)
    txn=transaction(client,env,op)
    assert [t['id'] for t in client.get(f"/api/v1/operations/{op['id']}/transactions",headers=fh).json()]==[txn['id']]
    assert isinstance(client.get('/api/v1/trucks/reconciliation',headers=fh).json(),list)
    assert client.post(f"/api/v1/operations/transactions/{txn['id']}/verify",headers=ah,json={'action':'VERIFIED'}).status_code==200
    slip=client.post('/api/v1/workslips/generate',headers=ah,json=slip_payload(env,op)).json()
    assert any(w['id']==slip['id'] and w['total_amount']=='2500.00' for w in client.get('/api/v1/workslips',headers=ah).json())
    assert client.get('/api/v1/bills',headers=ah).json()==[]
