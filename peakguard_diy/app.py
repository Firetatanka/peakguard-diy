"""PeakGuard DIY. Local measurements, optional public RIS tariff lookup."""
import audit
import reports
import csv
import datetime as dt
import http.client
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import io
import ipaddress
import json
import math
import os
from pathlib import Path
import queue
import rates
import re
import sqlite3
import threading
import time
from zoneinfo import ZoneInfo
VIENNA=ZoneInfo("Europe/Vienna")
DIR=Path(__file__).parent
WARNING='Achtung, die Viertelstundenprognose ist zu hoch.'
def advice(state):
    cap=state.get('cap')
    if cap is None:return ''
    if cap < 0:return 'Die Grenze ist bereits überschritten. Jeder weitere Bezug erhöht den Viertelstundenwert.'
    delta=max(0,state['kw']-cap)
    if delta<=1e-8:return ''
    amount=math.ceil(delta*100-1e-8)/100
    amount=f'{amount:.2f}'.rstrip('0').rstrip('.').replace('.',',')
    minutes,seconds=divmod(state['left'],60)
    duration=' und '.join(x for x in [
        ('eine Minute' if minutes==1 else f'{minutes} Minuten') if minutes else '',
        ('eine Sekunde' if seconds==1 else f'{seconds} Sekunden') if seconds else ''] if x)
    return f'Bitte reduziere deinen Netzbezug für {duration} im Schnitt um mindestens {amount} Kilowatt, wenn möglich.'

def traffic(forecast,limit):
    if forecast is None:return 'grey'
    if forecast>limit+1e-8:return 'red'
    return 'orange' if forecast>=limit*.9 else 'green'

def local(t):return dt.datetime.fromtimestamp(t,VIENNA)
def valid_float(x,a,b):
    return type(x) in (float,int) and math.isfinite(x) and a<=x<=b
def check(o):
    audit.validate(o)
    if type(o.get('silent',True)) is not bool:raise ValueError('silent')
    if o['source'] not in ('demo','homeassistant','shelly'):raise ValueError('Quelle prüfen')
    if not valid_float(o['limit_kw'],1,30):raise ValueError('Grenze 1–30 kW')
    for k,lo,hi in [('delay_seconds',0,300),('repeat_seconds',0,3600),('max_age_seconds',5,300)]:
        if type(o[k])!=int or not lo<=o[k]<=hi:raise ValueError(k)
    if 0<o['repeat_seconds']<30:raise ValueError('Wiederholung 0 oder mindestens 30 Sekunden')
    for k in ('quiet_start','quiet_end'):
        if not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',o[k]):raise ValueError('Ruhezeit HH:MM')
    for k,pat in [('mobile',r'notify\.mobile_app_[a-z0-9_]+'),('tts',r'tts\.[a-z0-9_]+'),('player',r'media_player\.[a-z0-9_]+')]:
        if o.get(k) and not re.fullmatch(pat,o[k]):raise ValueError(k)
    if bool(o.get('tts'))!=bool(o.get('player')):raise ValueError('TTS und Player zusammen konfigurieren')
    if o['source']=='shelly':
        ip=ipaddress.IPv4Address(o.get('shelly_ip',''))
        if not any(ip in ipaddress.ip_network(n) for n in ('192.168.0.0/16','10.0.0.0/8','172.16.0.0/12')) or ip in ipaddress.ip_network('172.30.32.0/23'):
            raise ValueError('Private Shelly-IP außerhalb des Supervisor-Netzes erforderlich')
    if o['source']=='homeassistant' and not re.fullmatch(r'sensor\.[a-z0-9_]+',o.get('power_sensor','')):
        raise ValueError('HA-Sensor prüfen')

def request(host,path,body=None):
    headers={}
    if host=='supervisor':headers['Authorization']='Bearer '+os.environ['SUPERVISOR_TOKEN']
    if body is not None:headers['Content-Type']='application/json'
    history=path.startswith('/core/api/history/')
    conn=http.client.HTTPConnection(host,timeout=15 if history else 6 if body is not None else 2)
    try:
        conn.request('POST' if body is not None else 'GET',path,json.dumps(body) if body is not None else None,headers)
        r=conn.getresponse()
        if r.status not in (200,201):raise ValueError('Quelle oder Berechtigung prüfen')
        if body is None:return json.loads(r.read(12*1024*1024 if history or path=='/core/api/states' else 65536))
    finally:conn.close()

def read(o):
    if o['source']=='shelly':
        row=request(o['shelly_ip'],'/rpc/EM.GetStatus?id=0')
        if any(row.get(k) for k in ('errors','a_errors','b_errors','c_errors')):raise ValueError('Messfehler')
        v=row['total_act_power']
        if not valid_float(v,-250000,250000):raise ValueError('Wert ungültig')
        return v/1000
    if o['source']!='homeassistant':raise ValueError('Quelle')
    row=request('supervisor','/core/api/states/'+o['power_sensor'])
    stamp=dt.datetime.fromisoformat((row.get('last_reported') or row['last_updated']).replace('Z','+00:00'))
    if stamp.tzinfo is None or not -5<=time.time()-stamp.timestamp()<=o['max_age_seconds']:raise ValueError('Quelle zu alt')
    v=float(row['state'])*{'W':.001,'kW':1}[row['attributes']['unit_of_measurement']]
    if not valid_float(v,-250,250):raise ValueError('Wert ungültig')
    return v

NEW=dict(energy_ct=None,annual_kwh=None,vacation=False,auto_rates=True,reference_kw=8,use_previous=True)
DEFAULTS=dict(NEW,volume=20,only_peak=False,price_low=2.46,price_high=3.69,tier=10)
DEVICES=('power_sensor','player','tts')
EDITABLE=tuple(DEFAULTS)+DEVICES+('limit_kw','delay_seconds','repeat_seconds','quiet_start','quiet_end')

def devices():
    choices={k:[] for k in DEVICES}
    for x in request('supervisor','/core/api/states'):
        eid=x['entity_id']
        domain=eid.partition('.')[0]
        a=x.get('attributes',{})
        unit=a.get('unit_of_measurement')
        if domain=='sensor' and unit in ('W','kW'):k='power_sensor'
        elif domain=='media_player' and (a.get('supported_features') or 0)&512:k='player'
        elif domain=='tts':k='tts'
        else:continue
        name=str(a.get('friendly_name') or eid)[:100]
        if k=='power_sensor':name+=' · '+unit
        if x.get('state')=='unavailable':name+=' · offline'
        choices[k].append([eid,name])
    for pairs in choices.values():pairs.sort(key=lambda pair:pair[1].casefold())
    return choices

def validate(data):
    if type(data)!=dict or set(data)!=set(EDITABLE):raise ValueError('Felder prüfen')
    if not all(type(data[k])==str and len(data[k])<=255 for k in DEVICES+('quiet_start','quiet_end')):raise ValueError('Auswahl prüfen')
    if type(data['volume'])!=int or not 0<=data['volume']<=100:raise ValueError('Lautstärke prüfen')
    if any(type(data[k])!=bool for k in ('only_peak','vacation','auto_rates','use_previous')):raise ValueError('Warnmodus prüfen')
    for key,lo,hi in [('energy_ct',-999,999),('annual_kwh',0,1000000)]:
        if data[key] is not None and not valid_float(data[key],lo,hi):raise ValueError('Stromtarif prüfen')
    if not valid_float(data['reference_kw'],0,250):raise ValueError('Vergleichswert prüfen')
    if not (valid_float(data['tier'],2,100) and all(valid_float(data[k],0,100) for k in ('price_low','price_high'))):raise ValueError('Preise oder Tarifgrenze prüfen')

def charge(o,kw):
    x=max(2,kw)
    return 1.2*(min(x,o['tier'])*o['price_low']+max(0,x-o['tier'])*o['price_high'])

def calculator(o):
    html=(DIR/'rechner.html').read_text()
    dec=lambda x: str(x).replace('.',',')
    tier=str(o['tier'])
    return (html.replace('2,46','__PGLOW__').replace('3,69','__PGHIGH__').replace('10 kW',dec(o['tier'])+' kW')
        .replace('Math.min(10,x)','Math.min('+tier+',x)').replace('Math.max(0,x-10)','Math.max(0,x-'+tier+')')
        .replace('Bis_10_netto','Bis_'+tier+'_netto').replace('Ueber_10_netto','Ueber_'+tier+'_netto')
        .replace('__PGLOW__',dec(o['price_low'])).replace('__PGHIGH__',dec(o['price_high']))
        .replace('Beispiel aus dem Entwurf für 2027. Der Wiener Tarif für 2028 ist offen.','Planwerte aus den App-Einstellungen. Bitte mit deinem Tarif vergleichen.')
        .replace('step="0.5" value="4"><small>Gewünschter','step="any" value="'+str(o['limit_kw'])+'"><small>Gewünschter')
        .replace('goal:4,flex:4','goal:'+str(o['limit_kw'])+',flex:4')).encode()

def speak(o,payload):
    # Silent mode is a hard boundary even when a speaker is configured.
    if o.get('silent',True) or o.get('vacation') or o['source']=='demo' or not o.get('volume',20):return
    state='/core/api/states/'+o['player']
    def level():return request('supervisor',state)['attributes'].get('volume_level')
    def setlevel(v):request('supervisor','/core/api/services/media_player/volume_set',dict(entity_id=o['player'],volume_level=v))
    old=level()
    if not valid_float(old,0,1):raise ValueError('Lautstärke nicht verfügbar')
    target=o.get('volume',20)/100
    try:
        if old!=target:setlevel(target)
        for i in range(8):
            if abs(level()-target)<.006:break
            time.sleep(.25)
        else:raise ValueError('Lautstärke nicht bestätigt')
        request('supervisor','/core/api/services/tts/speak',payload)
    finally:
        if old!=target:
            time.sleep(12)
            if abs(level()-target)<.006:setlevel(old)

def actions(o,t,test=False,message=WARNING):
    if o['source']=='demo' or o.get('silent',True) or o.get('vacation'):return []
    msg=('PeakGuard. Das ist eine Testdurchsage. ' if test else '')+message
    jobs=[('persistent_notification/create',dict(title='PeakGuard',message=msg,notification_id='peakguard_diy'))]
    if o.get('mobile'):jobs.append((o['mobile'].replace('.','/'),{'title':'PeakGuard','message':msg}))
    now=local(t).strftime('%H:%M')
    a,b=o['quiet_start'],o['quiet_end']
    mute=(a<=now<b) if a<=b else (now>=a or now<b)
    if o.get('tts') and (test or not mute):
        jobs.append(('tts/speak',dict(entity_id=o['tts'],media_player_entity_id=o['player'],message=msg)))
    if test:return [job for job in jobs if job[0]=='tts/speak' and o.get('volume',20)]
    return jobs

class Monitor:
    def __init__(self,o,path):
        check(o)
        self.base=dict(DEFAULTS,**o)
        self.o=self.base
        self.silent=o.get('silent',True)
        self.lock=threading.RLock()
        self.source={'demo':'demo','shelly':o.get('shelly_ip'),'homeassistant':o.get('power_sensor')}[o['source']]
        self.db=sqlite3.connect(path,check_same_thread=False)
        self.db.execute('CREATE TABLE IF NOT EXISTS intervals (src text,t integer,kw real,primary key(src,t))')
        self.db.execute('DELETE FROM intervals WHERE t<?',(time.time()-400*86400,))
        self.db.execute('CREATE TABLE IF NOT EXISTS preferences (id integer primary key, data text)')
        self.db.commit()
        self.pref_id=2 if o['source']=='demo' else 1
        saved=self.db.execute('SELECT data FROM preferences WHERE id=?',(self.pref_id,)).fetchone()
        if saved and (o['source']!='demo' or self.silent):
            data={**NEW,**json.loads(saved[0])}
            validate(data)
            self.o=self.merged(data)
            self.source=self.o.get('power_sensor') or self.o.get('shelly_ip')
        self.last=self.slot=self.since=self.sent=None
        self.peak=self.area=self.prev=0.
        self.complete=False
        self.notice='Noch kein Test'
        self.state={'ok':False}
        self.out=queue.Queue(4)
        self.lasttest=-100.
        self.first=True
        self.simulated=0
        self.last_good=None
        self.fault='Warte auf den ersten Messwert.'
        self.interruptions=0
        self.previous=None
        self.count=0
        self.month_start=0
        self.rate_info='Noch nicht geprüft'
        self.last_check=None
        self.db.execute('CREATE TABLE IF NOT EXISTS tariffs (year integer primary key, data text)')
        self.db.commit()
        self.rates={y:json.loads(v) for y,v in self.db.execute('SELECT year,data FROM tariffs')}
        self.next_check=0
        self.running=False
        self.audit=audit.Audit(self)
        self.reports=reports.Reports(self,charge)
    def refresh_prices(self):
        day=local(time.time()).date()
        if day.year<2028:
            self.rate_info='Wien startet am 01.01.2028. Bis dahin gelten hier Modellpreise.'
        year=day.year
        if year<2027 or (year==2027 and day.month<12):return
        for y in ([year] if year>=2028 else [])+([year+1] if day.month==12 else []):
            try:
                entry=rates.lookup(y)
                if not entry or entry['year']!=y:raise ValueError('Jahr prüfen')
                with self.lock:
                    with self.db:self.db.execute('INSERT OR REPLACE INTO tariffs VALUES(?,?)',(y,json.dumps(entry)))
                    self.rates[y]=entry
                    if y==year:self.rate_info='RIS-Tabelle übernommen.'
                    else:self.rate_info+=' Folgejahr vorgemerkt.'
            except Exception:
                if y==year:self.rate_info='RIS-Abruf ohne eindeutiges Ergebnis. Preise prüfen.'
            self.last_check=local(time.time()).strftime('%d.%m.%Y %H:%M')
    def rate_worker(self):
        while True:
            if self.o['auto_rates'] and time.time()>=self.next_check:
                now=local(time.time())
                self.next_check=(now+dt.timedelta(days=1)).replace(hour=0,minute=5,second=0).timestamp()
                self.refresh_prices()
                print('Tarifprüfung',self.rate_info,flush=True)
            time.sleep(20)
    def pricing(self):
        with self.lock:
            year=local(time.time()).year
            entry=self.rates.get(year) if self.o['auto_rates'] and year>=2028 else None
            opts={**self.o,**(entry or {})}
            return opts,dict(active=bool(entry),link=entry['link'] if entry else None,
                text=self.rate_info if self.o['auto_rates'] else 'Manuelle Preise',
                checked=self.last_check if self.o['auto_rates'] else None,
                low=opts['price_low'],high=opts['price_high'],tier=opts['tier'])
    def compare_month(self,now,opts):
        # Both peaks are valued at the same rates. Never project missing intervals.
        ref=self.previous if self.previous is not None and opts['use_previous'] else opts['reference_kw']
        return dict(reference=ref,previous=bool(opts['use_previous'] and self.previous is not None),
            count=self.count,expected=max(0,(int(now)//900*900-self.month_start)//900) if self.month_start else 0,
            difference=charge(opts,ref)-charge(opts,self.peak) if self.count else None,
            goal_difference=charge(opts,ref)-charge(opts,opts['limit_kw']),
            year_delta=round(12*(charge(opts,ref)-charge(opts,opts['limit_kw'])),2),
            energy_ct=opts['energy_ct'],annual_kwh=opts['annual_kwh'])
    def start(self):
        with self.lock:
            if self.running or self.o['source']=='demo':return
            self.running=True
            if self.silent:
                print('Stiller Parallelbetrieb. Kein Versand, keine Sprachausgabe.',flush=True)
                self.send(True)
            else:threading.Thread(target=self.deliver,daemon=True).start()
            for fn in (self.run,self.rate_worker):
                threading.Thread(target=fn,daemon=True).start()
            for job in (self.audit.worker,self.reports.worker):
                threading.Thread(target=job,args=(request,),daemon=True).start()
            def report():
                try:print('Geräteauswahl', {k:len(v) for k,v in devices().items()},flush=True)
                except Exception:print('Geräteliste beim Start nicht abrufbar',flush=True)
            threading.Thread(target=report,daemon=True).start()

    def merged(self,data):
        opts={**self.base,**data}
        if data['power_sensor']:opts['source']='homeassistant'
        elif self.base['source']!='shelly':raise ValueError('Gesamtleistung auswählen')
        check(opts)
        return opts
    def settings(self):
        with self.lock:
            values={k:self.o.get(k,'') for k in EDITABLE}
            if self.o['source']=='shelly':values['power_sensor']=''
            return dict(values=values,direct=self.base['source']=='shelly',silent=self.silent)
    def save(self,data,choices):
        validate(data)
        with self.lock:
            if self.o['source']=='demo' and not self.silent:raise ValueError('Demo')
            for k in DEVICES:
                if data[k] and data[k]!=self.o.get(k) and data[k] not in dict(choices[k]):
                    raise ValueError('Gerät nicht verfügbar. Einstellungen erneut öffnen.')
            opts=self.merged(data)
            source=opts.get('power_sensor') or opts.get('shelly_ip')
            with self.db:self.db.execute('INSERT OR REPLACE INTO preferences VALUES(?,?)',(self.pref_id,json.dumps(data)))
            if opts['auto_rates']!=self.o['auto_rates']:self.next_check=0
            if self.source!=source:
                self.source=source
                self.audit.reset()
                self.reports.reset()
                self.lost()
                self.last=self.slot=self.last_good=self.previous=None
                self.count=self.month_start=self.interruptions=0
                self.fault='Warte auf neuen Messpunkt.'
                self.peak=self.area=self.prev=0.
                self.first=True
            if any(opts[k]!=self.o[k] for k in ('limit_kw','only_peak','delay_seconds','vacation')):
                self.since=self.sent=None
            self.o=opts
            if opts['vacation']:self.state['alarm']=False
    def refresh_peaks(self,start,refresh=True):
        beginning=int(local(start).replace(day=1,hour=0,minute=0,second=0,microsecond=0).timestamp())
        if refresh or beginning!=self.month_start:
            self.month_start=beginning
            prior=int((local(beginning)-dt.timedelta(days=1)).replace(day=1).timestamp())
            high,n=self.db.execute('SELECT max(kw),count(*) FROM intervals WHERE src=? AND t>=? AND t<?',(self.source,prior,beginning)).fetchone()
            self.previous=high if n==(beginning-prior)//900 else None
        high,self.count=self.db.execute('SELECT max(kw),count(*) FROM intervals WHERE src=? AND t>=? AND t<?',(self.source,beginning,start)).fetchone()
        self.peak=high or 0
    def threshold(self):
        floor=self.o['limit_kw']
        if not self.o['only_peak']:return floor
        return max(floor,self.peak,self.audit.recorded_peak(self.slot or time.time()) or 0)

    def lost(self,reason='Keine gültigen Messwerte.'):
        with self.lock:
            if self.state.get('ok'):self.interruptions+=1
            self.fault=reason
            self.complete=False
            self.since=self.sent=None
            self.state={'ok':False}
    def sample(self,t,signed):
        with self.lock:
            if not valid_float(signed,-250,250) or t<1700000000:
                self.lost();return False
            t=int(t)
            p=max(0.,signed)
            start=t//900*900
            linked=self.last is not None and 0<=t-self.last<=5
            if not linked or not self.state.get('ok'):
                self.lost()
                linked=False
            if self.slot!=start:
                if linked and self.complete and start==self.slot+900:
                    avg=(self.area+(start-self.last)*self.prev)/900
                    with self.db:self.db.execute('INSERT OR IGNORE INTO intervals VALUES(?,?,?)',(self.source,self.slot,avg))
                    print('Intervall gespeichert',local(self.slot).isoformat(),flush=True)
                self.audit.begin(start)
                self.refresh_peaks(start,False)
                self.slot=start
                self.area=self.prev*(t-start) if linked else 0
                self.complete=linked or t==start
                self.since=self.sent=None
            elif linked:self.area+=(t-self.last)*self.prev
            self.last,self.prev=t,p
            self.last_good=t
            self.fault=''
            left=start+900-t
            avg=(self.area+p*left)/900
            threshold=self.threshold()
            if self.o["vacation"] or not self.complete or avg<=threshold+1e-8:self.since=None
            elif self.since is None:self.since=t
            active=self.since is not None and t-self.since>=self.o['delay_seconds']
            repeat=self.o['repeat_seconds']
            fire=active and (self.sent is None or repeat>0 and t-self.sent>=repeat)
            if fire:self.sent=t
            self.state=dict(ok=True,kw=signed,forecast=avg if self.complete else None,peak=self.peak,alarm=active,left=left,
                cap=(threshold*900-self.area)/left if self.complete else None,
                window=local(start).strftime('%H:%M')+' – '+local(start+900).strftime('%H:%M'))
            self.state['advice']=advice(self.state) if self.complete and avg>threshold+1e-8 else ''
            return fire
    def export(self):
        with self.lock:
            rows=self.db.execute('SELECT t,kw FROM intervals WHERE src=? ORDER BY t',(self.source,)).fetchall()
        f=io.StringIO()
        out=csv.writer(f,delimiter=';');out.writerow(['Intervallbeginn','Netzbezug (kW)'])
        for t,x in rows:out.writerow([local(t).isoformat(),format(x,'.8f').replace('.',',')])
        return f.getvalue().encode('utf-8-sig')
    def send(self,test=False):
        if self.o['source']=='demo':return False
        with self.lock:
            if self.o['vacation'] and not (self.silent and test):return False
            message=WARNING+' '+(self.state.get('advice') or 'Bitte reduziere den Netzbezug, wenn möglich.')
            if test:message=WARNING+' '+advice(dict(kw=5.5,cap=4,left=360))
            if test and time.monotonic()-self.lasttest<20:return False
            if test:self.lasttest=time.monotonic()
            if not test and self.last is not None:
                self.audit.event(self.last,'Simulation' if self.silent else 'Auslösung',
                                 self.state.get('forecast'),self.threshold())
            if self.silent:
                # Exercise the real prediction and delay on an isolated clock and database.
                if test:
                    m=Monitor(dict(self.o,source='demo',silent=True,vacation=False),':memory:')
                    try:
                        t=1704067200
                        delay=self.o['delay_seconds']
                        fired=[i for i in range(delay+1) if m.sample(t+i,self.o['limit_kw']+1)]
                        if fired!=[delay]:
                            self.notice='Lautloser Test fehlgeschlagen'
                            print(self.notice,flush=True)
                            return False
                        message=WARNING+' '+m.state['advice']
                    finally:m.db.close()
                    kind=f'Test nach {delay} simulierten Sekunden'
                else:
                    self.simulated+=1
                    kind='Vorgemerkte Warnung'
                if self.o.get('player'):kind+=f" · {self.o['player']} · {self.o['volume']} %"
                self.notice=local(time.time()).strftime('%d.%m. %H:%M:%S')+' · '+kind+' · '+message
                print('STILL · keine Ausgabe · '+self.notice,flush=True)
                return True
            if test and (not self.o.get('player') or not self.o['volume']):return False
            try:self.out.put_nowait((time.time(),test,self.o,message))
            except queue.Full:
                self.notice='Warteschlange voll';return False
            self.notice='Wird an Home Assistant übergeben …';return True
    def deliver(self):
        while True:
            when,test,opts,message=self.out.get()
            errors=[]
            for path,payload in actions(opts,when,test,message):
                if opts is not self.o:
                    errors.append('Einstellungen geändert');break
                if not test and (time.time()-when>20 or int(when)//900!=int(time.time())//900):
                    errors.append('Meldung abgelaufen');break
                try:
                    if path=='tts/speak':speak(opts,payload)
                    else:request('supervisor','/core/api/services/'+path,payload)
                except Exception:errors.append(path.split('/')[0])
            self.notice='Fehler bei '+', '.join(errors) if errors else 'Von Home Assistant angenommen'
            self.out.task_done()
    def run(self):
        while True:
            begin=time.monotonic()
            try:
                opts=self.o
                value=read(opts)
                with self.lock:
                    if opts is not self.o:continue
                    if self.sample(time.time(),value):self.send()
                if self.first:
                    print('Live-Messung aktiv',local(time.time()).isoformat(),'gültige Quelle',self.o['source'],'Grenze',self.o['limit_kw'],'kW · Intervalle im Monat',self.count,'· Urlaub',self.o['vacation'],flush=True)
                    self.first=False
            except Exception as exc:
                if opts is not self.o:continue
                if self.state.get('ok') or not hasattr(self,'reported_error'):
                    print('Messung unterbrochen',type(exc).__name__,flush=True)
                    self.reported_error=True
                self.first=True
                reason='Messwert zu alt.' if str(exc)=='Quelle zu alt' else 'Messgerät nicht erreichbar oder Wert ungültig. Einheit und Verbindung prüfen.'
                with self.lock:
                    if opts is self.o:self.lost(reason)
            time.sleep(max(.1,1-(time.monotonic()-begin)))
    def view(self):
        with self.lock:
            limit=self.o['limit_kw']
            if self.o['source']=='demo':
                return dict(source='demo',can_setup=self.silent,ok=True,kw=13,forecast=9,peak=7.6,window='18:00 – 18:15',left=300,cap=(limit*15-70)/5,alarm=9>limit,limit=limit,delay=self.o['delay_seconds'],history=[])
            recent=self.db.execute('SELECT t,kw FROM intervals WHERE src=? ORDER BY t DESC LIMIT 8',(self.source,)).fetchall()
            valid=self.last is not None and 0<=time.time()-self.last<=6
            now=time.time()
            opts,tariff=self.pricing()
            projected=self.state.get('forecast') if valid else None
            health=dict(last=local(self.last_good).strftime('%d.%m. %H:%M:%S') if self.last_good else None,
                gaps=self.interruptions,fault=self.fault if valid or self.fault else 'Messung verzögert.',
                max_age=self.o['max_age_seconds'])
            comparison=self.compare_month(now,opts)
            high=max(self.peak,self.audit.recorded_peak(now) or 0)
            if high>self.peak:
                comparison['difference']=charge(opts,comparison['reference'])-charge(opts,high)
            live=dict(self.state) if self.state.get('ok') and valid else {'ok':False}
            live['peak']=high if high or self.count else None
            if not self.state.get('ok'):valid=False
            return dict(live,source=self.o['source'],limit=self.threshold(),goal=limit,
                reports=self.reports.cache,audit=self.audit.summary(now),color=traffic(projected,self.threshold()),health=health,comparison=comparison,tariff=tariff,vacation=self.o['vacation'],
                target_cost=charge(opts,limit),projected_cost=charge(opts,max(high,projected)) if projected is not None else None,
                only_peak=self.o['only_peak'],delay=self.o['delay_seconds'],
                silent=self.silent,simulated=self.simulated,notice=self.notice,history=[[local(t).strftime('%d.%m. %H:%M %Z'),v] for t,v in recent])

class Page(BaseHTTPRequestHandler):
    trusted='172.30.32.2'
    def log_message(self,*a):pass
    def reply(self,status,data=b'{}',kind='application/json'):
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
        if kind.startswith('text/csv'):
            name='peakguard-vergleich' if self.path=='/audit.csv' else 'peakguard'
            if self.path.startswith('/monat-'):name='peakguard-'+self.path[1:-4]
            self.send_header('Content-Disposition',f'attachment; filename="{name}.csv"')
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        if self.client_address[0]!=self.trusted:return self.reply(403)
        if self.path in ('/','/rechner'):
            return self.reply(200,(DIR/'ui.html').read_bytes() if self.path=='/' else calculator(self.server.pg.pricing()[0]),'text/html; charset=utf-8')
        if self.path=='/settings' and (self.server.pg.o['source']!='demo' or self.server.pg.silent):
            try:choices=devices()
            except Exception:return self.reply(503)
            return self.reply(200,json.dumps(dict(self.server.pg.settings(),choices=choices)).encode())
        if self.path=='/state':return self.reply(200,json.dumps(self.server.pg.view()).encode())
        month=re.fullmatch(r'/monat-([0-9]{4}-[0-9]{2})[.]csv',self.path)
        if month:
            with self.server.pg.lock:
                bundle=self.server.pg.reports.cache or {}
                row=next((r for r in bundle.get('months',[]) if r['month']==month[1]),None)
            if not row:return self.reply(404)
            return self.reply(200,reports.export(row),'text/csv; charset=utf-8')
        if self.path=='/audit.csv':
            with self.server.pg.lock:data=self.server.pg.audit.export(time.time())
            return self.reply(200,data,'text/csv; charset=utf-8')
        if self.path=='/intervals.csv':return self.reply(200,self.server.pg.export(),'text/csv; charset=utf-8')
        self.reply(404)
    def do_POST(self):
        if self.client_address[0]!=self.trusted or self.headers.get('X-PeakGuard')!='1' or self.path not in ('/test','/settings'):
            return self.reply(403)
        if self.path=='/settings':
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=4096 or self.headers.get_content_type()!='application/json':return self.reply(400)
                data=json.loads(self.rfile.read(n))
                validate(data)
                first=self.server.pg.o['source']=='demo'
                choices=devices()
                if data['power_sensor'] and data['power_sensor']!=self.server.pg.o.get('power_sensor'):
                    if data['power_sensor'] not in dict(choices['power_sensor']):return self.reply(400)
                    # Only allow a newly selected meter with a fresh power value.
                    read(self.server.pg.merged(data))
                self.server.pg.save(data,choices)
                if first:self.server.pg.start()
            except (ValueError,TypeError,OverflowError,RecursionError):return self.reply(400)
            except Exception:return self.reply(503)
            return self.reply(200)
        if self.headers.get('X-PeakGuard-Mode')!=('silent' if self.server.pg.silent else 'audible'):return self.reply(409)
        self.reply(202 if self.server.pg.send(True) else 429)

if __name__=='__main__':
    opts=json.loads(Path('/data/options.json').read_text())
    pg=Monitor(opts,'/data/peakguard.sqlite')
    pg.start()
    with ThreadingHTTPServer(('0.0.0.0',8099),Page) as httpd:
        httpd.pg=pg
        httpd.serve_forever()
