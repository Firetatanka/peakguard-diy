"""Local load profile and monthly summaries. Historical values never enter Monitor.sample."""
import csv
import datetime as dt
import io
import json
import math
import time
import audit

STEP = 900
WINDOW = 30 * 86400
local = audit.local


def month_start(ts):
    return int(local(ts).replace(day=1,hour=0,minute=0,second=0,microsecond=0).timestamp())


def next_month(ts):
    return month_start(ts + 32*86400)


def recommend(series, end, goal):
    # At most one observation above the recommendation per 200 completed slots.
    data = [(t,p) for t,p in series.items() if end-WINDOW <= t < end]
    n = len(data)
    start = min((t for t,p in data),default=end)
    total = (end-start)//STEP
    info = dict(count=n,expected=total,start=local(start).strftime('%d.%m.%Y') if n else None,
                end=local(end).strftime('%d.%m.%Y %H:%M'),suggestion=None,
                current_over=sum(v>goal+1e-8 for _,v in data),preliminary=total<WINDOW//STEP)
    if n < 7*96:
        return dict(info,reason='Für einen Vorschlag brauchen wir mindestens 672 Viertelstunden.')
    if n < total*.90 or max(t for t,x in data)<end-4*STEP:
        return dict(info,reason='Es gibt größere Lücken oder die jüngsten Messwerte fehlen.')
    ordered = sorted(x for _,x in data)
    cutoff = ordered[n-1-n//200]
    value = max(2,math.ceil(cutoff*2-1e-8)/2)
    if value>30:
        return dict(info,reason='Die errechnete Grenze liegt über 30 kW. Bitte prüfe den Messpunkt.')
    info.update(suggestion=value,over=sum(x>value+1e-8 for x in ordered),
                days=len({local(t).date() for t,x in data if x>value+1e-8}),
                peak=ordered[-1],goal=goal)
    return info


class Reports:
    def __init__(self,m,charge):
        self.m,self.charge=m,charge
        with m.db:
            m.db.execute('''CREATE TABLE IF NOT EXISTS pg_profile(
                src TEXT, entity TEXT, t INTEGER, kw REAL, PRIMARY KEY(src,entity,t))''')
            m.db.execute('''CREATE TABLE IF NOT EXISTS pg_reports(
                src TEXT, month TEXT, data TEXT, PRIMARY KEY(src,month))''')
        self.reset()

    def reset(self):
        self.retry=0
        self.issue=''
        self.key=None
        self.cache=None

    def import_profile(self,get,now):
        m=self.m
        with m.lock:
            src=m.source
            sensor=m.audit.sources().get('interval')
            if not sensor or now<self.retry:
                return
        end=now//STEP*STEP
        try:
            rows=audit.history(get,sensor,end-WINDOW,now)
            values={}
            for r in rows:
                try:
                    t=audit.slot(r['attributes']['beginn'])
                    if end-WINDOW<=t<end:
                        values[t]=audit.power(r)
                except (KeyError,ValueError,TypeError,AttributeError,OverflowError):
                    continue
            if not values:
                raise ValueError('Kein Profil')
        except Exception:
            with m.lock:
                if src==m.source:
                    self.retry=now+900
                    self.issue='HA-Verlauf gerade nicht abrufbar. Gespeicherte Messwerte bleiben verfügbar.'
                    self.key=None
            return
        with m.lock:
            if src!=m.source or sensor!=m.audit.sources().get('interval'):
                return
            with m.db:
                m.db.executemany('INSERT OR IGNORE INTO pg_profile VALUES(?,?,?,?)',
                                  ((src,sensor,t,x) for t,x in values.items()))
            self.retry=now+86400
            self.issue=''
            self.key=None
            print('Lastprofil ·',len(values),'gültige HA-Viertelstunden ab',local(min(values)).isoformat(),flush=True)

    def series(self,start,end):
        m=self.m
        sensor=m.audit.sources().get('interval')
        data={}
        if sensor:
            data=dict(m.db.execute('SELECT t,kw FROM pg_profile WHERE src=? AND entity=? AND t>=? AND t<?',
                                   (m.source,sensor,start,end)))
        rows=m.db.execute('''SELECT i.t,i.kw,s.origin FROM intervals i LEFT JOIN pg_slots s
            ON s.src=i.src AND s.t=i.t WHERE i.src=? AND i.t>=? AND i.t<?''',(m.source,start,end))
        live=0
        for t,x,origin in rows:
            data[t]=x
            live+=origin!='HA'
        return data,live

    def summarize(self,start,end,prior,old,opts):
        m=self.m
        name=local(start).strftime('%Y-%m')
        stop=next_month(start)
        until=min(end,stop)
        closed=until==stop
        data,live=self.series(start,until)
        expected=(until-start)//STEP
        complete=closed and len(data)==expected
        top=max(data,key=lambda t:(data[t],-t)) if data else None
        high=data.get(top)
        month_ha=old.get('ha_peak')
        if m.audit.month and m.audit.month[0]==name:
            month_ha=max(month_ha or 0,m.audit.month[1])
        peak=max(x for x in (month_ha,high) if x is not None) if high is not None or month_ha is not None else None
        marks=set()
        alarms={}
        for t,kind,threshold in m.db.execute('''SELECT t,kind,threshold FROM pg_events
            WHERE src=? AND t>=? AND t<? ORDER BY at''',(m.source,start,until)):
            if kind=='HA':
                marks.add(t)
            elif kind in ('Simulation','Auslösung'):
                alarms.setdefault(t,(kind,threshold))
        known=[data[t]<=v+1e-8 for t,(_,v) in alarms.items() if t in data and v is not None]
        # Preserve the last known target and price assumptions at month close.
        basis=old.get('basis') if closed else None
        if not basis:
            basis={k:opts[k] for k in ('limit_kw','tier','price_low','price_high','reference_kw','use_previous')}
        use_prior=bool(basis['use_previous'] and prior and prior['complete'])
        ref=prior['peak'] if use_prior else basis['reference_kw']
        def annual(x):
            return round(12*(self.charge(basis,ref)-self.charge(basis,x)),2)
        return dict(month=name,closed=closed,complete=complete,expected=expected,
            until=local(until).strftime('%d.%m.%Y %H:%M'),count=len(data),live=live,
            kwh=round(math.fsum(data.values())/4,3),peak=peak,ha_peak=month_ha,
            peak_time=local(top).strftime('%d.%m. %H:%M %Z') if top is not None and high==peak else None,
            series_peak=high,warnings=len(alarms),simulated=sum(k=='Simulation' for k,v in alarms.values()),
            within=sum(known),assessed=len(known),ha=len(marks),both=len(marks & alarms.keys()),
            reference=ref,previous=use_prior,basis=basis,annual=annual(peak) if complete else None,
            target_annual=annual(basis['limit_kw']),goal_over=sum(x>basis['limit_kw']+1e-8 for x in data.values()))

    def refresh(self,now):
        m=self.m
        end=int(now)//STEP*STEP
        current=month_start(end)
        opts,_=m.pricing()
        key=(m.source,end,m.db.total_changes,m.audit.month,id(m.o),self.issue,opts['price_low'],opts['price_high'],opts['tier'])
        if key==self.key:
            return self.cache
        stored={k:json.loads(v) for k,v in m.db.execute('SELECT month,data FROM pg_reports WHERE src=?',(m.source,))}
        profile,_=self.series(end-WINDOW,end)
        rec=recommend(profile,end,opts['limit_kw'])
        rec['issue']=self.issue
        # The previous month can receive late corrections from the recorder.
        previous=month_start(current-1)
        first=m.db.execute('SELECT min(t) FROM intervals WHERE src=?',(m.source,)).fetchone()[0]
        start=min(previous,month_start(first)) if first is not None else previous
        start=max(start,int(local(current).replace(year=local(current).year-1).timestamp()))
        changed=[]
        while start<=current:
            name=local(start).strftime('%Y-%m')
            old=stored.get(name,{})
            if start>=previous or not old.get('closed'):
                prior=stored.get(local(start-1).strftime('%Y-%m'))
                result=self.summarize(start,end,prior,old,opts)
                if start==current or result['count'] or result['warnings'] or old:
                    stored[name]=result
                    if old!=result:
                        changed.append((m.source,name,json.dumps(result)))
            start=next_month(start)
        cutoff=local(current).replace(year=local(current).year-1).strftime('%Y-%m')
        if changed:
            with m.db:
                m.db.executemany('INSERT OR REPLACE INTO pg_reports VALUES(?,?,?)',changed)
                m.db.execute('DELETE FROM pg_reports WHERE month<?',(cutoff,))
                m.db.execute('DELETE FROM pg_profile WHERE t<?',(end-400*86400,))
        self.cache=dict(recommendation=rec,months=[stored[k] for k in sorted(stored,reverse=True)
            if cutoff<=k<=local(current).strftime('%Y-%m')])
        self.key=key[:2]+(m.db.total_changes,)+key[3:]
        return self.cache

    def worker(self,get):
        while True:
            try:
                now=int(time.time())
                self.import_profile(get,now)
                with self.m.lock:
                    old=self.cache
                    result=self.refresh(time.time())
                    if old!=result:
                        rec=result['recommendation']
                        r=result['months'][0]
                        print('Monatsbericht',r['month'],r['count'],'Werte · Profil',rec['count'],
                              '· Empfehlung',rec['suggestion'],'kW · Ziel',r['basis']['limit_kw'],'kW',flush=True)
            except Exception as exc:
                print('Monatsbericht verzögert',type(exc).__name__,flush=True)
            time.sleep(20)


def export(r):
    out=io.StringIO()
    writer=csv.writer(out,delimiter=';')
    b=r['basis']
    items=[('Monat',r['month']),('Bis Wien',r['until']),('Abgeschlossen',r['closed']),
          ('Vollständiger Monat',r['complete']),('Viertelstunden',r['count']),('Erwartet',r['expected']),
          ('Live',r['live']),('Aus HA übernommen',r['count']-r['live']),('Netzbezug erfasst kWh',r['kwh']),
          ('Spitze kW',r['peak']),('Beginn der Spitze Wien',r['peak_time']),('HA-Monatsspitze kW',r['ha_peak']),
          ('Höchster Intervallwert kW',r['series_peak']),('Ziel bei Berichterstellung kW',b['limit_kw']),
          ('Viertelstunden über diesem Ziel',r['goal_over']),('Warnfenster PeakGuard',r['warnings']),
          ('Davon simuliert',r['simulated']),('Mit Endwert',r['assessed']),('Am Ende innerhalb der Warngrenze',r['within']),
          ('HA-Warnmarkierungen',r['ha']),('Beide im selben Fenster',r['both']),
          ('Vergleichsbasis','Vormonat' if r['previous'] else 'Eingestellter Vergleichswert'),
          ('Vergleichsspitze kW',r['reference']),('Preisstufe kW',b['tier']),('Preis 1 netto EUR je kW und Monat',b['price_low']),
          ('Preis 2 netto EUR je kW und Monat',b['price_high']),
          ('Jahresmodell Vergleich zu Ziel brutto EUR',r['target_annual']),
          ('Jahresmodell Vergleich zu vollständigem Monat brutto EUR',r['annual'])]
    def val(x):
        if x is None:return ''
        if isinstance(x,bool):return 'Ja' if x else 'Nein'
        if isinstance(x,float):return str(round(x,6)).replace('.',',')
        return x
    writer.writerow([k for k,v in items])
    writer.writerow([val(v) for k,v in items])
    return out.getvalue().encode('utf-8-sig')
