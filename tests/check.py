import os,sys,datetime as dt,json,http.client,time,unittest,threading
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'peakguard_diy'))
import app
from app import Monitor,local
base=dict(source='shelly',silent=False,shelly_ip='192.168.1.12',limit_kw=8,delay_seconds=30,repeat_seconds=0,max_age_seconds=60,quiet_start='22:00',quiet_end='07:00',mobile='notify.mobile_app_phone',tts='tts.piper',player='media_player.kitchen')
def stamp(d='2026-02-01T12:00:00+01:00'):
    return int(dt.datetime.fromisoformat(d).timestamp())
class Test(unittest.TestCase):
 def setUp(self):
    self.m=Monitor(base,':memory:')
 def tearDown(self):self.m.db.close()
 def test_warning(self):
    t=stamp()
    calls=[i for i in range(901) if self.m.sample(t+i,7 if i<600 else 13)]
    self.assertEqual(calls,[630]);self.assertEqual(self.m.peak,9)
    self.assertIn('9,00000000',self.m.export().decode())
 def test_loss(self):
    t=stamp()
    self.m.sample(t,13);self.m.sample(t+10,13)
    for i in range(11,900):self.assertFalse(self.m.sample(t+i,13))
    self.m.sample(t+900,8)
    self.assertEqual(self.m.peak,0);self.assertEqual(self.m.state['forecast'],8)
 def test_mid_start_and_feed(self):
    t=stamp()
    for i in range(2,1801):self.m.sample(t+i,22 if i<900 else -9)
    self.assertEqual(self.m.peak,0);self.assertEqual(len(self.m.export().splitlines()),2)
 def test_month(self):
    t=stamp('2026-01-31T23:30:00+01:00')
    for i in range(1800):self.m.sample(t+i,10)
    self.assertEqual(self.m.peak,10)
    self.m.sample(t+1800,3);self.assertEqual(self.m.peak,0)
 def test_repeat(self):
    p=Monitor(dict(base,repeat_seconds=60),':memory:')
    self.assertEqual([i for i in range(155) if p.sample(stamp()+i,11)],[30,90,150])
 def test_persistence(self):
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        path=d+'/d.sqlite'
        t=int(time.time())//900*900
        if local(t).day==1 and local(t).hour==0 and local(t).minute==0:t+=900
        p=Monitor(base,path)
        for i in range(t-900,t+1):p.sample(i,7)
        p.db.close();q=Monitor(base,path);q.sample(t,5);self.assertEqual(q.peak,7)
 def test_jobs(self):
    self.assertEqual(app.actions(dict(base,source='demo'),stamp(),True),[])
    self.assertEqual(len(app.actions(base,stamp())),3)
    self.assertEqual(len(app.actions(base,stamp('2026-02-01T22:00:00+01:00'))),2)
    self.assertTrue(self.m.send(True));self.assertFalse(self.m.send(True))
 def test_silent_live(self):
    for delay in (0,30,300):
        opts=dict(base,silent=True,limit_kw=4,delay_seconds=delay)
        m=Monitor(opts,':memory:')
        try:
            with patch('app.request') as net:
                m.sample(stamp(),.5)
                before=m.export(),m.state.copy()
                self.assertTrue(m.send(True))
                self.assertIn(app.WARNING,m.notice)
                self.assertEqual((m.export(),m.state),before)
                self.assertEqual(m.simulated,0)
                self.assertTrue(m.send())
                self.assertEqual(m.simulated,1)
                self.assertTrue(m.out.empty())
                for test in (False,True):self.assertEqual(app.actions(opts,stamp(),test),[])
                net.assert_not_called()
        finally:m.db.close()
 def test_read(self):
    with patch('app.request',return_value={'total_act_power':7200}) as req:
        self.assertEqual(app.read(base),7.2);req.assert_called_once_with(base['shelly_ip'],'/rpc/EM.GetStatus?id=0')
    row={'state':'8050','attributes':{'unit_of_measurement':'W'},'last_reported':local(time.time()).isoformat()}
    with patch('app.request',return_value=row):
        o=dict(base,source='homeassistant',power_sensor='sensor.grid')
        self.assertEqual(app.read(o),8.05)
        row['last_reported']=local(time.time()-121).isoformat()
        with self.assertRaises(ValueError):app.read(o)
 def test_model(self):
    opts=dict(app.DEFAULTS,tier=6,price_low=3.69,price_high=2.46,limit_kw=4.4)
    self.assertAlmostEqual(app.charge(opts,0),2*3.69*1.2)
    self.assertAlmostEqual(app.charge(opts,8),(6*3.69+2*2.46)*1.2)
    h=app.calculator(opts).decode()
    for part in ('Math.min(6,x)','Math.max(0,x-6)',"low:'3,69',high:'2,46'",'goal:4.4'):self.assertIn(part,h)
 def test_settings(self):
    import tempfile
    opts=dict(base,silent=True,source='homeassistant',power_sensor='sensor.grid')
    with tempfile.TemporaryDirectory() as d:
        path=d+'/d.sqlite'
        m=Monitor(opts,path)
        vals=m.settings()['values']
        choices={k:[] for k in app.DEVICES}
        choices['power_sensor']=[['sensor.new','Netz']]
        for invalid in [dict(volume=-1),dict(silent=False),dict(power_sensor='sensor.unknown'),dict(price_low=-1),dict(only_peak=1),dict(tier=0),dict(player=''),dict(limit_kw=0)]:
            with self.assertRaises(ValueError):m.save(dict(vals,**invalid),choices)
        m.sample(stamp(),3)
        data=dict(vals,limit_kw=4,only_peak=True,volume=23,price_low=3.33)
        m.save(data,choices)
        self.assertTrue(m.complete)
        m.db.close()
        q=Monitor(opts,path)
        self.assertEqual(q.settings()['values'],data)
        with patch('app.request') as net:
            self.assertTrue(q.send(True))
            self.assertIn('23 %',q.notice)
            app.speak(q.o,{})
            net.assert_not_called()
        t=stamp()
        fired=[i for i in range(1831) if q.sample(t+i,7 if i<900 else 6 if i<1800 else 8)]
        self.assertEqual(fired,[30,1830])
        q.save(dict(data,power_sensor='sensor.new'),choices)
        self.assertFalse(q.complete)
        self.assertEqual(q.source,'sensor.new')
        self.assertEqual(len(q.export().splitlines()),1)
        q.db.close()
 def test_speakers(self):
    self.assertEqual([x[0] for x in app.actions(base,stamp(),True)],['tts/speak'])
    calls=[]
    levels=iter([.62,.2,.2])
    def stub(host,path,body=None):
        if body is None:return {'attributes':{'volume_level':next(levels)}}
        calls.append((path,body))
    with patch('app.request',side_effect=stub),patch('app.time.sleep'):
        app.speak(base,{'message':'Test'})
        self.assertEqual(calls[0][1]['volume_level'],.2)
        self.assertEqual(calls[1][0],'/core/api/services/tts/speak')
        self.assertEqual(calls[2][1]['volume_level'],.62)
 def test_choices(self):
    with patch('app.request',return_value=[dict(entity_id='sensor.power',attributes=dict(unit_of_measurement='W')),dict(entity_id='sensor.energy',attributes=dict(unit_of_measurement='kWh')),dict(entity_id='tts.piper'),dict(entity_id='media_player.haus',attributes=dict(supported_features=512))]):
        result=app.devices()
        self.assertEqual([len(x) for x in result.values()],[1,1,1])
        self.assertNotIn('sensor.energy',str(result))
 def test_colors_and_words(self):
    self.assertEqual([app.traffic(x,4) for x in (None,3.59,3.6,4,4.01)],['grey','green','orange','orange','red'])
    self.assertIn('6 Minuten im Schnitt um mindestens 1,5 Kilowatt',app.advice(dict(cap=4,kw=5.5,left=360)))
    self.assertIn('1,51 Kilowatt',app.advice(dict(cap=4,kw=5.501,left=5)))
    self.assertIn('bereits überschritten',app.advice(dict(cap=-.1,kw=0,left=2)))
    self.assertEqual(app.advice(dict(cap=5,kw=3,left=30)),'')
 def test_vacation(self):
    m=self.m
    data=dict(m.settings()['values'],vacation=True)
    m.save(data,{})
    self.assertFalse(any(m.sample(stamp()+i,11) for i in range(901)))
    self.assertEqual(m.count,1)
    self.assertEqual(m.peak,11)
    self.assertFalse(m.send())
    self.assertFalse(m.send(True))
    self.assertEqual(app.actions(m.o,stamp()),[])
    with patch('app.request') as net:
        app.speak(m.o,{})
        net.assert_not_called()
    m.save(dict(data,vacation=False),{})
    self.assertEqual([i for i in range(1,33) if m.sample(stamp()+900+i,11)],[31])
 def test_meter_failure(self):
    m=self.m
    t=stamp()
    m.sample(t,7)
    m.lost('Messwert zu alt.')
    m.lost('Messwert zu alt.')
    with patch('app.time.time',return_value=t+1):
        self.assertEqual(m.view()['health']['gaps'],1)
        self.assertEqual(m.view()['color'],'grey')
        self.assertFalse(m.view()['ok'])
        m.sample(t+1,7)
        self.assertTrue(m.view()['ok'])
        self.assertIsNone(m.view()['forecast'])
 def test_full_month_comparison(self):
    m=self.m
    a=stamp('2026-03-01T00:00:00+01:00')
    b=stamp('2026-04-01T00:00:00+02:00')
    with m.db:
        m.db.executemany('INSERT INTO intervals VALUES(?,?,?)',((m.source,t,9) for t in range(a,b,900)))
    for i in range(901):m.sample(b+i,4)
    cmp=m.compare_month(b+900,m.o)
    self.assertTrue(cmp['previous'])
    self.assertEqual((cmp['reference'],cmp['count'],cmp['expected']),(9,1,1))
    self.assertAlmostEqual(cmp['difference'],5*2.46*1.2)
    self.assertFalse(m.compare_month(b+900,dict(m.o,use_previous=False))['previous'])
 def test_migration(self):
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        path=d+'/d.sqlite'
        old=Monitor(base,path)
        vals=old.settings()['values']
        for k in app.NEW:del vals[k]
        vals['price_low']=3.13
        with old.db:old.db.execute('insert into preferences values(1,?)',(json.dumps(vals),))
        old.db.close()
        m=Monitor(base,path)
        self.assertFalse(m.o['vacation'])
        self.assertEqual(m.o['price_low'],3.13)
        m.db.close()
 def test_auto_rates(self):
    from app import rates
    src='<table><tr><th>Netznutzungsentgelt für die Netzebene 7:</th><th>LP (Cent/kW)</th><th>AP (Cent/kWh)</th></tr><tr><td>m) Bereich Wien:</td></tr>'
    for a,b,v in [('aa','&lt;=',310),('bb','&gt;',465)]:
        src+=f'<tr><td>{a}) gemessene Leistung ({b}10kW)</td><td>{v}</td><td>3</td><td>4</td></tr>'
    src+='</table>'
    self.assertEqual(rates.extract(src,2028),dict(tier=10,price_low=3.1,price_high=4.65))
    for wrong in (src+src,src.replace('Wien','Linz'),src.replace('Cent/kW','Cent/kWh'),src.replace('310','foo'),src.replace('Wien:', 'Wien (ab 1. Juli 2028):')):
        with self.assertRaises(ValueError):rates.extract(wrong,2028)
    meta=dict(Technisch=dict(ID='BGBLA_2027_II_1',Organ='Regulierungskommission der E-Control'),Bundesrecht=dict(Kurztitel='Systemnutzungsentgelte-Tarife-Verordnung 2028'))
    raw=json.dumps(dict(OgdSearchResult=dict(OgdDocumentResults=dict(Hits={'#text':'1'},OgdDocumentReference=dict(Data=dict(Metadaten=meta))))))
    m=self.m
    with patch('rates.fetch',side_effect=[raw,src]),patch('app.time.time',return_value=stamp('2027-12-20T20:00:00+01:00')):
        m.refresh_prices()
        self.assertFalse(m.pricing()[1]['active'])
    with patch('app.time.time',return_value=stamp('2028-01-01T00:00:00+01:00')):
        self.assertEqual(m.pricing()[0]['price_low'],3.1)
        with patch('rates.lookup',side_effect=TimeoutError):m.refresh_prices()
        self.assertEqual(m.pricing()[0]['price_high'],4.65)
        m.save(dict(m.settings()['values'],auto_rates=False),{})
        self.assertEqual(m.pricing()[0]['price_high'],3.69)
 def test_demo_wizard(self):
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        path=d+'/demo.sqlite'
        o=dict(base,source='demo',silent=True)
        m=Monitor(o,path)
        data=dict(m.settings()['values'],power_sensor='sensor.power')
        m.save(data,{'power_sensor':[['sensor.power','Power']]})
        m.db.close()
        m=Monitor(o,path)
        self.assertTrue(m.silent)
        self.assertEqual(m.o['source'],'homeassistant')
        self.assertTrue(m.out.empty())
        m.db.close()
 def test_annual(self):
    opts=dict(self.m.o,limit_kw=4,reference_kw=8,energy_ct=17,annual_kwh=3000)
    self.assertEqual(self.m.compare_month(stamp(),opts)['year_delta'],141.7)
    self.assertEqual(self.m.compare_month(stamp(),dict(opts,limit_kw=12))['year_delta'],-177.12)
    with self.assertRaises(ValueError):app.validate(dict(self.m.settings()['values'],energy_ct=-1000))
 def test_bound_history(self):
    import tempfile
    opts=dict(base,silent=True,source='homeassistant',power_sensor='sensor.main',reference_meter='sensor.main',
              reference_interval='sensor.complete',reference_month='sensor.month',reference_warning='input_text.warn',limit_kw=4)
    t=stamp('2026-12-30T12:00:00+01:00')
    iso=lambda s:local(s).isoformat()
    def row(s,x):
        return dict(entity_id='sensor.complete',state=x,attributes=dict(beginn=iso(s),unit_of_measurement='W'))
    mark=dict(entity_id='input_text.warn',state=iso(t),last_changed=iso(t+270))
    def api(host,path):
        self.assertEqual(host,'supervisor')
        if '/history/' in path:
            if 'input_text.warn' in path:return [[mark]]
            return [[row(t,5123),row(t+900,6500),row(t+1800,'unknown'),row(t+2700,9000),row(t+1,3333)]]
        if path.endswith('/sensor.month'):return dict(state='7.898',attributes=dict(monat='2026-12',unit_of_measurement='kW'))
        self.assertTrue(path.endswith('/input_text.warn'))
        return mark
    with tempfile.TemporaryDirectory() as d:
        path=d+'/d.sqlite'
        m=Monitor(opts,path)
        for i in range(901):
            if m.sample(t+i,5):m.send()
        m.sample(t+2700,1)
        m.audit.observe(api,t+2730)
        m.audit.observe(api,t+2731)
        a=m.audit.summary(t+2731)
        self.assertEqual((a['total'],a['filled'],a['live'],a['missing']),(3,1,1,1))
        self.assertEqual((a['pg'],a['ha'],a['both']),(1,1,1))
        self.assertEqual(a['max_w'],123)
        self.assertEqual(a['events'][0][1:3],['12:00:30','12:04:30'])
        self.assertEqual((m.peak,m.threshold()),(6.5,4))
        m.save(dict(m.settings()['values'],only_peak=True),{})
        self.assertEqual(m.threshold(),7.898)
        self.assertTrue(m.send(True))
        self.assertEqual(m.audit.summary(t+2731),a)
        self.assertTrue(m.out.empty())
        m.db.close()
        q=Monitor(opts,path)
        q.sample(t+2740,1)
        self.assertEqual(q.audit.summary(t+2740)['both'],1)
        self.assertEqual(q.audit.summary(t+2740)['filled'],1)
        self.assertIn('Simulation 12:00:30',q.audit.export(t+2740).decode())
        q.audit.observe(api,t+2745)
        q.sample(stamp('2027-01-01T00:00:00+01:00'),1)
        self.assertEqual(q.threshold(),4)
        q.save(dict(q.settings()['values'],power_sensor='sensor.new'),{'power_sensor':[['sensor.new','B']]})
        q.sample(t+3000,1)
        with patch('app.request') as net:
            q.audit.observe(net,t+3001)
            net.assert_not_called()
        self.assertFalse(q.audit.summary(t+3001)['bound'])
        q.db.close()
 def test_single_even_after_dip(self):
    m=self.m
    calls=[i for i in range(130) if m.sample(stamp()+i,1 if 42<i<65 else 12)]
    self.assertEqual(calls,[30])
 def test_bad_reference(self):
    for k in ('reference_month','reference_interval','reference_warning','reference_meter'):
        with self.assertRaises(ValueError):app.check(dict(base,**{k:'../bad'}))
 def test_audit_error(self):
    m=Monitor(dict(base,source='homeassistant',power_sensor='sensor.test',reference_meter='sensor.test',
        reference_warning='input_text.marker',reference_interval='sensor.completed',silent=True),':memory:')
    t=stamp()
    m.sample(t,1)
    with patch('app.request',side_effect=TimeoutError) as net:m.audit.observe(net,t+910)
    a=m.audit.summary(t+910)
    self.assertFalse(a['connected'])
    self.assertEqual(a['missing'],1)
    self.assertTrue(a['errors'])
    self.assertTrue(m.out.empty())
    m.db.close()
 def test_profile_rule(self):
    from reports import recommend
    end=stamp()
    data={end-(i+1)*900:1 for i in range(1000)}
    for i,x in enumerate([8,7,6,5,4.1,3.8]):data[end-(i+1)*900]=x
    r=recommend(data,end,6)
    self.assertEqual((r['suggestion'],r['over'],r['current_over']),(4,5,2))
    self.assertTrue(r['preliminary'])
    self.assertIsNone(recommend(dict(list(data.items())[:671]),end,4)['suggestion'])
    self.assertIsNone(recommend(dict(list(data.items())[10:]),end,4)['suggestion'])
    self.assertIsNone(recommend({t:v for i,(t,v) in enumerate(data.items()) if i%4},end,4)['suggestion'])
    self.assertIsNone(recommend({t:32 for t in data},end,4)['suggestion'])
    days={end-i*900:.2 for i in range(1,2881)}
    days[end]=50;days[end-2881*900]=50
    r=recommend(days,end,3)
    self.assertEqual((r['count'],r['suggestion'],r['peak'],r['preliminary']),(2880,2,.2,False))
 def test_profile_readonly(self):
    import reports
    t=stamp('2026-12-30T00:00:00+01:00')
    o=dict(base,silent=True,source='homeassistant',power_sensor='sensor.main',reference_meter='sensor.main',
             reference_interval='sensor.complete',limit_kw=4)
    m=Monitor(o,':memory:')
    def row(j,x):return dict(entity_id='sensor.complete',state=x,attributes=dict(beginn=local(t-j*900).isoformat(),unit_of_measurement='W'))
    before=m.export()
    with patch('app.request',return_value=[[row(i,2500) for i in range(1,1001)]+[row(0,8000),row(4,'unavailable')]]) as get:
        m.reports.import_profile(get,t)
        m.reports.import_profile(get,t+10)
        get.assert_called_once()
    self.assertEqual(before,m.export())
    self.assertEqual(m.threshold(),4)
    self.assertTrue(m.out.empty())
    with m.db:m.db.execute('INSERT INTO intervals VALUES(?,?,?)',(m.source,t-900,6))
    m.audit.month=('2026-12',7.898)
    a=m.reports.refresh(t)
    self.assertIs(a,m.reports.refresh(t))
    r=a['months'][0]
    self.assertEqual((r['peak'],r['series_peak'],r['count'],r['live'],r['annual']),(7.898,6,1000,1,None))
    self.assertEqual(a['recommendation']['suggestion'],2.5)
    self.assertEqual(m.o['limit_kw'],4)
    self.assertIn('7,898',reports.export(r).decode())
    m.save(dict(m.settings()['values'],power_sensor='sensor.other'),{'power_sensor':[['sensor.other','Other']]})
    self.assertIsNone(m.reports.cache)
    self.assertEqual(m.reports.refresh(t)['recommendation']['count'],0)
    m.db.close()
 def test_report_rollover(self):
    import tempfile
    a=stamp('2026-12-01T00:00:00+01:00')
    b=stamp('2027-01-01T00:00:00+01:00')
    with tempfile.TemporaryDirectory() as d,patch('app.time.time',return_value=b+950):
        opts=dict(base,silent=True,limit_kw=4)
        path=d+'/d.sqlite'
        m=Monitor(opts,path)
        with m.db:m.db.executemany('INSERT INTO intervals VALUES(?,?,?)',((m.source,t,4) for t in range(a,b-900,900)))
        for i,k in [(30,'Simulation'),(90,'Simulation'),(240,'HA')]:m.audit.event(a+i,k,6,4)
        m.audit.event(b-899,'Auslösung',5,4)
        self.assertTrue(m.send(True))
        m.reports.refresh(b-50)
        new,prev=m.reports.refresh(b)['months']
        self.assertTrue(prev['closed'])
        self.assertFalse(prev['complete'])
        self.assertIsNone(prev['annual'])
        self.assertEqual((prev['warnings'],prev['simulated'],prev['both'],prev['assessed'],prev['within']),(2,1,1,1,1))
        with m.db:m.db.execute('INSERT INTO intervals VALUES(?,?,?)',(m.source,b-900,4))
        m.save(dict(m.settings()['values'],limit_kw=5,price_low=4),{})
        new,prev=m.reports.refresh(b+900)['months']
        self.assertEqual((prev['annual'],prev['basis']['limit_kw'],prev['within'],prev['kwh']),(141.7,4,2,2976))
        self.assertTrue(new['previous'])
        self.assertEqual(new['reference'],4)
        self.assertEqual(new['basis']['limit_kw'],5)
        m.db.close()
        q=Monitor(opts,path)
        self.assertEqual(q.reports.refresh(b+900)['months'][1],prev)
        q.db.close()
 def test_report_dst(self):
    import reports
    for date,expected in [('2026-03-01T00:00:00+01:00',2972),('2026-10-01T00:00:00+02:00',2980)]:
        a=stamp(date)
        b=reports.next_month(a)
        self.assertEqual((b-a)//900,expected)
        r=self.m.reports.summarize(a,b,None,{},self.m.o)
        self.assertEqual(r['expected'],expected)
        self.assertFalse(r['complete'])
 def test_config(self):
    for changes in [dict(shelly_ip='127.0.0.1'),dict(mobile='light.turn_on'),dict(limit_kw=0),dict(quiet_start='24:00'),dict(repeat_seconds=1)]:
        with self.assertRaises(ValueError):app.check(dict(base,**changes))
 def test_server(self):
    with app.ThreadingHTTPServer(('127.0.0.1',0),app.Page) as srv:
        srv.pg=self.m
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        def get(path,post=False):
            c=http.client.HTTPConnection(*srv.server_address,timeout=3);c.request('POST' if post else 'GET',path)
            r=c.getresponse();data=r.read();c.close();return r.status,data
        try:
            self.assertEqual(get('/')[0],403)
            with patch.object(app.Page,'trusted','127.0.0.1'):
                self.assertEqual(get('/test',True)[0],403)
                self.assertEqual(get('/state')[0],200)
                self.assertNotIn(b'192.168',get('/state')[1])
                self.assertEqual(get('/intervals.csv')[0],200)
                self.assertEqual(get('/audit.csv')[0],200)
                with self.m.lock:self.m.reports.refresh(stamp())
                self.assertEqual(get('/monat-2026-02.csv')[0],200)
                self.assertEqual(get('/monat-2026-13.csv')[0],404)
                self.assertEqual(get('/monat-../test.csv')[0],404)
                self.assertEqual(get('/data/options.json')[0],404)
                if (ROOT/'peakguard_diy/ui.html').exists():
                    self.assertEqual(get('/')[0],200);self.assertEqual(get('/rechner')[0],200)
        finally:srv.shutdown()
if __name__=='__main__':unittest.main()
