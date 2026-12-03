"""Repeatable synthetic browser checks against the isolated local QA service.

No production URLs are accepted. Credentials are read from a private QA env file.
Requires Playwright and local Chromium; writes only sanitized result labels.
"""
import argparse
import asyncio
from datetime import date
import json
from pathlib import Path
import re
import secrets
from urllib.parse import urlparse
from playwright.async_api import async_playwright, expect


async def run(args):
    if urlparse(args.url).hostname not in ('127.0.0.1', 'localhost'):
        raise RuntimeError('Browser mutation tests are restricted to loopback QA')
    env = json.loads(Path(args.env).read_text())
    if 'fci_test_ui_' not in env['DATABASE_URL']:
        raise RuntimeError('A dedicated fci_test_ui_ environment is required')
    suffix = secrets.token_hex(3).upper()
    results = []
    errors = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
        context = await browser.new_context(viewport={'width':1440,'height':1000}, accept_downloads=True)
        page = await context.new_page()
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('dialog', lambda dialog: dialog.accept('700' if 'Actual bags unloaded' in dialog.message else '1000') if dialog.type=='prompt' else dialog.accept())
        async def check(label):
            results.append({'case':label,'status':'passed'})
        async def nav(label):
            button = page.get_by_role('button',name=label,exact=True).filter(visible=True)
            await button.click()
        async def select(container, placeholder, value):
            await container.locator('select').filter(has=page.locator('option',has_text=re.compile('^'+re.escape(placeholder)+'$'))).select_option(value=str(value))
        async def api(route, method='GET', payload=None, expected=200):
            token = await page.evaluate("localStorage.getItem('fci_ht_jwt_token')")
            response = await page.request.fetch(args.url+route,method=method,headers={'Authorization':'Bearer '+(token or '')},data=payload)
            assert response.status==expected, (route,response.status)
            return await response.json()
        async def login(username,password):
            await page.goto(args.url)
            await page.get_by_placeholder('Enter username').fill(username)
            await page.get_by_placeholder('Enter password').fill(password)
            await page.get_by_role('button',name='Sign In',exact=True).click()
        await login('admin',env['DEFAULT_ADMIN_PASSWORD'])
        await expect(page.get_by_text('Administrator',exact=True)).to_be_visible()
        await check('Administrator login and dashboard')
        await nav('Settings & Masters')
        async def form_save(heading,fields,button):
            form=page.locator('form').filter(has=page.get_by_role('heading',name=re.compile(heading)))
            for placeholder,value in fields.items():
                await form.get_by_placeholder(placeholder,exact=True).fill(value)
            async with page.expect_response(lambda r:r.request.method=='POST' and '/masters/' in r.url) as saved:
                await form.get_by_role('button',name=button,exact=True).click()
            assert (await saved.value).status==201
        await form_save('Add Depot',{'Depot Code':'UI-'+suffix,'Depot Name':'Synthetic UI depot '+suffix},'Save Depot')
        await form_save('Add Railway Siding',{'Siding Code':'UI-'+suffix,'Goods Shed / Siding Name':'Synthetic UI siding','Railway Station Name':'Synthetic station'},'Save Siding')
        await form_save('Add Contractor',{'Contractor Code':'UI-'+suffix,'Contractor Name':'Synthetic UI contractor '+suffix},'Save Contractor')
        await form_save('Add Commodity',{'Commodity Code':'UI-'+suffix,'Commodity Name':'Synthetic UI commodity '+suffix},'Save Commodity')
        masters={name:await api('/api/v1/masters/'+name) for name in ['depots','contractors','commodities','activity-types']}
        depot=next(d for d in masters['depots'] if d['code']=='UI-'+suffix)
        contractor=next(d for d in masters['contractors'] if d['code']=='UI-'+suffix)
        commodity=next(d for d in masters['commodities'] if d['code']=='UI-'+suffix)
        activities={a['code']:a for a in masters['activity-types']}
        form=page.locator('form').filter(has=page.get_by_role('heading',name=re.compile('Add Godown')))
        await select(form,'Select Depot',depot['id'])
        await form.get_by_placeholder('Godown Number (e.g. G-01)').fill('SYNTHETIC-'+suffix)
        async with page.expect_response(lambda r:r.request.method=='POST' and '/masters/godowns' in r.url) as saved:
            await form.get_by_role('button',name='Save Godown').click()
        assert (await saved.value).status==201
        await check('All five settings master forms and refreshed dropdowns')
        await nav('Contracts & Rates')
        await page.get_by_placeholder('Contract Reference Number').fill('SYNTHETIC-UI-'+suffix)
        form=page.locator('form').filter(has=page.get_by_role('button',name='Add Contract',exact=True))
        await select(form,'Contractor',contractor['id'])
        await form.get_by_label('Commencement date').fill('2026-01-01')
        await form.get_by_label('Expiry date').fill('2027-12-31')
        async with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/contracts')) as saved:
            await form.get_by_role('button',name='Add Contract',exact=True).click()
        contract=await (await saved.value).json()
        await select(page,'Select Contract',contract['id'])
        for code in ['WAGON_UNLOADING','DIRECT_TRUCK_TO_WAGON']:
            form=page.locator('form').filter(has=page.get_by_placeholder('Sch. Item #'))
            await select(form,'Activity',activities[code]['id'])
            await form.get_by_placeholder('Sch. Item #').fill('SYNTHETIC-'+code[:10])
            await form.get_by_placeholder('Description',exact=True).fill('Synthetic software test only '+code)
            await form.get_by_placeholder('Base Rate (INR)').fill('125')
            await form.get_by_label('Rate effective from').fill('2026-01-01')
            async with page.expect_response(lambda r:r.request.method=='POST' and '/contracts/rates' in r.url) as saved:
                await form.get_by_role('button',name='Save',exact=True).click()
            assert (await saved.value).status==201
        await check('Contract validity and two synthetic rate forms')
        await nav('User Management')
        username='ui-field-'+suffix; temporary=secrets.token_urlsafe(14); password=secrets.token_urlsafe(14)
        await page.get_by_placeholder('Username',exact=True).fill(username)
        await page.get_by_placeholder('Full Name',exact=True).fill('Synthetic UI field '+suffix)
        await page.get_by_placeholder('Temp Password (8+ chars)').fill(temporary)
        await select(page,'Assigned Depot',depot['id'])
        async with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/users')) as saved:
            await page.get_by_role('button',name='Create User',exact=True).click()
        assert (await saved.value).status==201
        row=page.get_by_role('row').filter(has=page.get_by_role('cell',name=username,exact=True))
        await row.get_by_role('button',name='Suspend',exact=True).click()
        await expect(row.get_by_role('cell',name='SUSPENDED',exact=True)).to_be_visible()
        await row.get_by_role('button',name='Activate',exact=True).click()
        await expect(row.get_by_role('cell',name='ACTIVE',exact=True)).to_be_visible()
        await check('Field user creation, suspension and activation')
        administrator=page.get_by_role('row').filter(has=page.get_by_role('cell',name='admin',exact=True))
        async with page.expect_response(lambda r:r.request.method=='PATCH' and '/users/' in r.url) as blocked:
            await administrator.get_by_role('button',name='Suspend',exact=True).click()
        assert (await blocked.value).status==409
        await expect(page.get_by_text('Keep at least one active Administrator account.',exact=True)).to_be_visible()
        await check('Last administrator suspension shows the backend rejection without losing access')
        await nav('Sign Out')
        await login(username,temporary)
        await expect(page.get_by_role('heading',name='Change Temporary Password')).to_be_visible()
        await page.get_by_placeholder('Current Temporary Password').fill(temporary)
        await page.get_by_placeholder('New Password (8+ characters)').fill(password)
        await page.get_by_role('button',name='Update Password',exact=True).click()
        await expect(page.get_by_text('Field User',exact=True)).to_be_visible()
        assert not await page.get_by_role('button',name='Bill Management',exact=True).count()
        await api('/api/v1/bills',expected=403)
        await check('Field first-login password change and financial access denied')
        await nav('Labour Management')
        form=page.locator('form').filter(has=page.get_by_role('heading',name='Create Labour Gang'))
        await form.get_by_placeholder('Gang Code (e.g. G001)').fill('UI-'+suffix)
        await form.get_by_placeholder('Gang Name',exact=True).fill('Synthetic UI gang')
        await select(form,'Contractor',contractor['id'])
        async with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/gangs')) as saved:
            await form.get_by_role('button',name='Save Gang',exact=True).click()
        gang=await (await saved.value).json()
        form=page.locator('form').filter(has=page.get_by_role('heading',name='Register Labourer'))
        await form.get_by_placeholder('Labour ID').fill('UI-'+suffix)
        await form.get_by_placeholder('Full Name',exact=True).fill('Synthetic UI labourer')
        await select(form,'Contractor',contractor['id']); await select(form,'Assign Gang',gang['id'])
        async with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/labourers')) as saved:
            await form.get_by_role('button',name='Register Labourer',exact=True).click()
        assert (await saved.value).status==201
        await page.get_by_role('button',name=re.compile('Mark.*Present',re.I)).click()
        await check('Gang creation, labourer registration and bulk attendance')
        await nav('Truck Management')
        await page.get_by_placeholder('GJ02XX1234').fill('GJ02QA'+str(int(suffix,16)%9000+1000))
        form=page.locator('form').filter(has=page.get_by_role('button',name='Register Truck',exact=True))
        await select(form,'Select Contractor',contractor['id'])
        async with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/trucks')) as saved:
            await form.get_by_role('button',name='Register Truck',exact=True).click()
        truck=await (await saved.value).json()
        await check('Truck registration form')
        operation_ids=[]
        for kind,code in [('Receipt','WAGON_UNLOADING'),('Issue','DIRECT_TRUCK_TO_WAGON')]:
            if kind=='Receipt': await page.set_viewport_size({'width':390,'height':844})
            await nav(kind+' Operation')
            form=page.locator('form').filter(has=page.get_by_role('heading',name='Create '+kind+' Operation'))
            for placeholder,value in [('Select Depot',depot['id']),('Select Contractor',contractor['id']),('Select Contract',contract['id']),('Select Commodity',commodity['id'])]:
                await select(form,placeholder,value)
            await form.get_by_placeholder('Expected Bags',exact=True).fill('1000')
            await form.get_by_placeholder('Rake No (optional)').fill('SYNTHETIC-'+kind+'-'+suffix)
            async with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/operations')) as saved:
                await form.get_by_role('button',name='Create Operation',exact=True).click()
            operation=await (await saved.value).json(); operation_ids.append(operation['id'])
            await page.get_by_placeholder('Wagon No (e.g. W001)').fill('UI-'+kind+'-'+suffix)
            form=page.locator('form').filter(has=page.get_by_role('button',name='Add Wagon',exact=True))
            await form.get_by_placeholder('Expected Bags',exact=True).fill('1000')
            async with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/wagons')) as saved:
                await form.get_by_role('button',name='Add Wagon',exact=True).click()
            wagon=await (await saved.value).json()
            form=page.locator('form').filter(has=page.get_by_role('heading',name='Universal Handling Activity Entry'))
            await select(form,'Select Handling Activity',activities[code]['id'])
            await select(form,'Wagon (optional)',wagon['id']); await select(form,'Truck (optional)',truck['id'])
            await select(form,'Labour Gang (optional)',gang['id'])
            await form.get_by_placeholder('Source Location',exact=True).fill('Synthetic source')
            await form.get_by_placeholder('Destination Location',exact=True).fill('Synthetic destination')
            await form.get_by_placeholder('Actual Bags Handled').fill('500' if kind=='Receipt' else '1000')
            await form.get_by_role('checkbox').check()
            if kind=='Receipt':
                await expect(form.get_by_placeholder('Actual Bags Handled')).to_have_value('500')
                await page.wait_for_function("Object.entries(localStorage).some(([k,v])=>k.startsWith('fci_ht_entry:')&&k.endsWith(':bags')&&v==='\"500\"')")
                await page.reload()
                await nav('Receipt Operation')
                await expect(form.get_by_placeholder('Actual Bags Handled')).to_have_value('500')
                await expect(form.locator('select').filter(has=page.locator('option',has_text='Wagon (optional)'))).to_have_value(str(wagon['id']))
                await check('Refresh preserves the field user operational draft and selected wagon')
            async with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/transactions')) as saved:
                await form.get_by_role('button',name='Quick Save Activity',exact=True).evaluate('(button)=>{button.click();button.click()}')
            assert (await saved.value).status==201
            if kind=='Receipt':
                await form.get_by_placeholder('Actual Bags Handled').fill('500')
                await context.set_offline(True)
                await form.get_by_role('button',name='Quick Save Activity',exact=True).click()
                await expect(page.get_by_text('Saved offline to queue — will sync when internet returns.')).to_be_visible()
                await context.set_offline(False)
                async with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/transactions')) as synced:
                    await page.get_by_role('button',name=re.compile('Offline Queue')).click()
                assert (await synced.value).status==201
                transactions=await api('/api/v1/operations/'+str(operation['id'])+'/transactions')
                assert len(transactions)==2
                assert sum(t['actual_bags'] for t in transactions)==1000
                await check('Mobile entry, synchronous double Save and actual offline queue/sync without duplicates')
                allocation=page.locator('form').filter(has=page.get_by_role('button',name='Allocate Gang',exact=True))
                await select(allocation,'Select Gang',gang['id'])
                await allocation.locator('select[multiple]').nth(0).select_option(str(wagon['id']))
                await allocation.locator('select[multiple]').nth(1).select_option(str(truck['id']))
                await select(allocation,'Select Activity',activities[code]['id'])
                await allocation.get_by_placeholder('Planned Bags').fill('1200')
                async with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/allocations')) as saved:
                    await allocation.get_by_role('button',name='Allocate Gang',exact=True).click()
                assert (await saved.value).status==201
                async with page.expect_response(lambda r:r.request.method=='PATCH' and '/allocations/' in r.url) as saved:
                    await page.get_by_role('button',name='Complete',exact=True).click()
                assert (await saved.value).status==200
                live=await api('/api/v1/operations/'+str(operation['id'])+'/live-monitor')
                assert live[0]['actual_bags']==1000 and live[0]['planned_bags']==1200
                await check('Mobile gang allocation and completion retains entered actual below planned quantity')
            await page.get_by_role('button',name='Submit to Admin',exact=True).click()
            await expect(page.get_by_role('heading',name=re.compile(re.escape(operation['operation_number'])+' .*SUBMITTED'))).to_be_visible()
            detail=await api('/api/v1/operations/'+str(operation['id']))
            assert detail['reconciliation']['physical_bags']==1000
            await check(kind+' UI operation, wagon, linked gang/truck, physical entry and submission')
        await page.set_viewport_size({'width':1440,'height':1000})
        await nav('Truck Management')
        form=page.locator('form').filter(has=page.get_by_role('heading',name='Log Truck Trip'))
        for placeholder,value in [('Select Truck',truck['id']),('Select Operation',operation_ids[0]),('Select Commodity',commodity['id'])]: await select(form,placeholder,value)
        await form.get_by_placeholder('Bags Loaded',exact=True).fill('1000')
        async with page.expect_response(lambda r:r.request.method=='POST' and r.url.endswith('/trips')) as saved:
            await form.get_by_role('button',name='Save Trip',exact=True).click()
        trip=await (await saved.value).json()
        row=page.get_by_role('row').filter(has=page.get_by_role('cell',name=trip['trip_number'],exact=True))
        async with page.expect_response(lambda r:r.request.method=='PATCH' and '/trips/' in r.url) as saved:
            await row.get_by_role('button',name='Complete Trip',exact=True).click()
        assert (await saved.value).status==200
        trips=await api('/api/v1/trucks/trips')
        completed=next(t for t in trips if t['id']==trip['id'])
        assert completed['bags_unloaded']==700 and completed['balance_bags']==300
        await check('Truck trip completion preserves actual unloading shortage')
        await nav('Sign Out'); await login('admin',env['DEFAULT_ADMIN_PASSWORD'])
        for kind,oid in zip(['Receipt','Issue'],operation_ids):
            await nav(kind+' Operation')
            operation=await api('/api/v1/operations/'+str(oid))
            await page.get_by_role('button').filter(has=page.get_by_text(operation['operation_number'],exact=True)).click()
            async with page.expect_response(lambda r:r.request.method=='POST' and '/workflow' in r.url) as saved:
                await page.get_by_role('button',name='Verify & Approve',exact=True).click()
            assert (await saved.value).status==200
        await check('Administrator verifies receipt and issue from field browser entries')
        await nav('Workslip Management')
        form=page.locator('form')
        for placeholder,value in [('Contractor',contractor['id']),('Contract',contract['id']),('Depot',depot['id'])]: await select(form,placeholder,value)
        async with page.expect_response(lambda r:r.request.method=='POST' and '/workslips/generate' in r.url) as saved:
            await form.get_by_role('button',name='Generate Workslip',exact=True).click()
        slip=await (await saved.value).json(); assert slip['total_bags']==2000
        row=page.get_by_role('row').filter(has=page.get_by_role('cell',name=slip['workslip_number'],exact=True))
        await row.get_by_role('button',name='Approve & Lock',exact=True).click()
        await expect(row.get_by_role('cell',name='APPROVED',exact=True)).to_be_visible()
        async with page.expect_download() as download:
            await row.get_by_role('button',name='PDF',exact=True).click()
        assert (await download.value).suggested_filename.endswith('.pdf')
        await check('Synthetic workslip generation, approval and PDF download')
        await nav('Bill Management')
        form=page.locator('form')
        for placeholder,value in [('Contractor',contractor['id']),('Contract',contract['id']),('Depot',depot['id'])]: await select(form,placeholder,value)
        await form.get_by_role('checkbox').check()
        async with page.expect_response(lambda r:r.request.method=='POST' and '/bills/generate' in r.url) as saved:
            await form.get_by_role('button',name=re.compile('Generate Bill')).click()
        bill=await (await saved.value).json(); assert bill['net_payable_amount']=='2500.00'
        await check('Synthetic bill generation and exact amount reconciliation')
        await nav('Reports & MIS')
        report_options=await page.locator('select option').evaluate_all('(options)=>options.map(o=>o.value)')
        for report in report_options:
            await page.locator('select').select_option(report)
            async with page.expect_response(lambda r:r.request.method=='GET' and '/reports/'+report+'?' in r.url) as loaded:
                await page.get_by_role('button',name='Run',exact=True).click()
            assert (await loaded.value).status==200
        await check(str(len(report_options))+' report selectors and Run controls')
        for label,extension in [('PDF','.pdf'),('Excel','.xlsx')]:
            async with page.expect_download() as download: await page.get_by_role('button',name=label,exact=True).click()
            assert (await download.value).suggested_filename.endswith(extension)
        await check('Report PDF and Excel browser downloads')
        await nav('Audit Trail'); await expect(page.get_by_role('heading',name=re.compile('Immutable Audit Trail'))).to_be_visible()
        await check('Administrator audit viewer')
        for name,width,height in [('desktop',1440,1000),('laptop',1366,768),('Android emulation',393,851),('iPhone emulation',390,844),('tablet',768,1024)]:
            await page.set_viewport_size({'width':width,'height':height})
            for label in ['Receipt Operation','Issue Operation','Workslip Management','Bill Management','Settings & Masters','Contracts & Rates']:
                await nav(label)
                assert await page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), (name,label,'page overflow')
            await check(name+' viewport authorized navigation')
        await browser.close()
    assert not errors, errors
    Path(args.output).write_text(json.dumps({'scope':'Local synthetic Chromium browser checks; mobile sizes are emulations, not physical devices',
        'passed':len(results),'failed':0,'cases':results,'browser_errors':errors},indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--url',default='http://127.0.0.1:3000')
    parser.add_argument('--env',required=True)
    parser.add_argument('--output',required=True)
    asyncio.run(run(parser.parse_args()))
