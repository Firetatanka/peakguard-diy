"""Read-only HA reconciliation. Never feed historical samples to the alarm engine."""
import csv
import datetime as dt
import io
import math
import re
import time
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

ZONE = ZoneInfo('Europe/Vienna')
WEEK = 7 * 86400
STEP = 900


def local(t):
    return dt.datetime.fromtimestamp(t, ZONE)


def slot(value):
    date = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if date.tzinfo is None or date.timestamp() % STEP:
        raise ValueError('Kein eindeutiger Viertelstundenbeginn')
    return int(date.timestamp())


def power(row):
    x = float(row['state']) * {'kW': 1, 'W': .001}[row['attributes']['unit_of_measurement']]
    if not math.isfinite(x) or not 0 <= x <= 250:
        raise ValueError('Ungültiger Netzbezug')
    return x


def history(get, entity, begin, end):
    stamp = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat()
    query = urlencode(dict(filter_entity_id=entity, end_time=stamp(end), significant_changes_only='0'))
    groups = get('supervisor', '/core/api/history/period/' + stamp(begin) + '?' + query)
    return [r for group in groups for r in group if r.get('entity_id') == entity]


def validate(o):
    for key in ('meter', 'interval', 'month', 'warning'):
        value = o.get('reference_' + key)
        domain = 'input_text' if key == 'warning' else 'sensor'
        if value and not re.fullmatch(domain + r'\.[a-z0-9_]+', value):
            raise ValueError('Referenz für ' + key + ' prüfen')


class Audit:
    def __init__(self, monitor):
        self.m = monitor
        db = monitor.db
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS pg_start(src TEXT PRIMARY KEY, first INTEGER)')
            db.execute('''CREATE TABLE IF NOT EXISTS pg_slots(
                src TEXT, t INTEGER, origin TEXT, ref REAL, seen INTEGER DEFAULT 0,
                PRIMARY KEY(src,t))''')
            db.execute('''CREATE TABLE IF NOT EXISTS pg_events(
                src TEXT, t INTEGER, kind TEXT, at INTEGER, forecast REAL, threshold REAL,
                PRIMARY KEY(src,t,kind,at))''')
            for table in ('pg_slots','pg_events'):
                db.execute('DELETE FROM '+table+' WHERE t<?', (time.time()-400*86400,))
        self.reset()

    def reset(self):
        self.month = None
        self.last_sync = self.checked = self.next_history = 0
        self.errors = []
        self.first = None
        self.connected = False

    def sources(self):
        o = self.m.o
        if o['source'] != 'homeassistant' or self.m.source != o.get('reference_meter'):
            return {}
        return {k:o['reference_'+k] for k in ('interval','month','warning') if o.get('reference_'+k)}

    def begin(self, t):
        m = self.m
        if self.first is None:
            with m.db:
                m.db.execute('''INSERT OR IGNORE INTO pg_start
                    SELECT ?,COALESCE(MIN(t),?) FROM intervals WHERE src=?''', (m.source,t,m.source))
                self.first = m.db.execute('SELECT first FROM pg_start WHERE src=?',(m.source,)).fetchone()[0]

    def recorded_peak(self, now):
        if self.month and self.month[0] == local(now).strftime('%Y-%m'):
            return self.month[1]

    def event(self, t, kind, forecast=None, threshold=None):
        m = self.m
        with m.db:
            m.db.execute('INSERT OR IGNORE INTO pg_events VALUES(?,?,?,?,?,?)',
                         (m.source, t//STEP*STEP, kind, int(t), forecast, threshold))

    def observe(self, get, now):
        # Snapshot under lock, then perform all network I/O off the measurement thread.
        m = self.m
        end = now//STEP*STEP
        with m.lock:
            src, refs = m.source, self.sources()
            if not refs or self.first is None:
                return
            end = min(end, m.slot)
            first = max(end-WEEK, self.first)
            fetch = now >= self.next_history
            since = max(first, self.last_sync-2*STEP) if self.last_sync else first
            if fetch and 'interval' in refs:
                existing = {r[0] for r in m.db.execute(
                    'SELECT t FROM pg_slots WHERE src=? AND ref IS NOT NULL AND t>=?', (src,first))}
                since = min(since, next((t for t in range(first,end,STEP) if t not in existing),end))
        errors, values, events = [], {}, {}
        current = None
        verified = False
        state = lambda k: get('supervisor','/core/api/states/'+refs[k])
        if 'month' in refs:
            try:
                row = state('month')
                key = row['attributes']['monat']
                if key != local(now).strftime('%Y-%m'):
                    raise ValueError('Monat')
                current = key, power(row)
            except Exception:
                errors.append('Monatsspitze nicht aktuell')
        if fetch and 'interval' in refs and since < end:
            try:
                rows = history(get, refs['interval'], since, now)
                for row in rows:
                    try:
                        t = slot(row['attributes']['beginn'])
                        if since <= t < end:
                            values[t] = power(row)
                    except (ValueError, KeyError, TypeError, AttributeError):
                        continue
                if not values and now-end>60:
                    errors.append('Kein gültiger Viertelstundenverlauf')
            except Exception:
                errors.append('Verlauf nicht erreichbar')
        if 'warning' in refs:
            try:
                live = state('warning')
                rows = history(get, refs['warning'], since, now) if fetch and since<now else []
                for row in rows+[live]:
                    value = row['state']
                    if value in ('unknown','','unavailable'):
                        continue
                    t = slot(value)
                    if first <= t <= end and t <= now:
                        changed = int(dt.datetime.fromisoformat(row['last_changed'].replace('Z','+00:00')).timestamp())
                        # A state restored after restart is evidence of the slot, not the original time.
                        at = changed if t <= changed < t+STEP else 0
                        events[t] = events.get(t) or at
                if live['state']=='unavailable':
                    raise ValueError('Warnmarkierung fehlt')
                verified = bool(rows)
                if fetch and not verified:
                    errors.append('Warnverlauf nicht belegt')
            except Exception:
                errors.append('Warnvergleich nicht erreichbar')
        with m.lock:
            if src != m.source or refs != self.sources():
                return
            if current:
                self.month = current
            count = 0
            with m.db:
                for t,x in values.items():
                    added = m.db.execute('INSERT OR IGNORE INTO intervals VALUES(?,?,?)',(src,t,x)).rowcount
                    count += added
                    m.db.execute('''INSERT INTO pg_slots(src,t,origin,ref) VALUES(?,?,?,?)
                        ON CONFLICT(src,t) DO UPDATE SET ref=excluded.ref,origin=COALESCE(pg_slots.origin,excluded.origin) WHERE ref IS NOT excluded.ref''',
                        (src,t,'HA' if added else 'Live',x))
                for t,at in events.items():
                    old = m.db.execute("SELECT at FROM pg_events WHERE src=? AND t=? AND kind='HA'",(src,t)).fetchone()
                    if not old or (not old[0] and at):
                        m.db.execute("DELETE FROM pg_events WHERE src=? AND t=? AND kind='HA'", (src,t))
                        m.db.execute("INSERT INTO pg_events VALUES(?,?,'HA',?,NULL,NULL)",(src,t,at))
                if verified:
                    m.db.executemany('''INSERT INTO pg_slots(src,t,seen) VALUES(?,?,1)
                        ON CONFLICT(src,t) DO UPDATE SET seen=1 WHERE seen=0''',
                        ((src,t) for t in range(since,end,STEP)))
            if count and m.slot is not None:
                m.refresh_peaks(m.slot)
            if fetch:
                self.next_history = min(now+300, end+STEP+25) if now-end>=25 else end+25
                if not errors:
                    self.last_sync = end
                self.errors = errors
            else:
                self.errors = [e for e in self.errors if 'verlauf' in e.lower() or 'Verlauf' in e] + errors
            self.checked = now
            self.connected = 'warning' in refs and not any('Warn' in e for e in self.errors)
            if fetch:
                print('HA-Abgleich',len(values),'Vergleichswerte,',count,'ergänzt,',
                      len(events),'Warnmarkierungen ·',', '.join(errors) or 'OK',flush=True)

    def worker(self, get):
        while True:
            try:
                if self.first is None:
                    time.sleep(1)
                    continue
                self.observe(get, int(time.time()))
            except Exception as exc:
                with self.m.lock:
                    self.errors = ['Abgleich pausiert, neuer Versuch folgt']
                    self.connected = False
                print('HA-Abgleich unterbrochen', type(exc).__name__,flush=True)
            time.sleep(30)

    def rows(self, now):
        m = self.m
        end = int(now)//STEP*STEP
        first = max(end-WEEK, self.first if self.first is not None else end)
        data = {t:kw for t,kw in m.db.execute('SELECT t,kw FROM intervals WHERE src=? AND t>=?',(m.source,first))}
        refs = {}
        for t,origin,v,seen in m.db.execute('SELECT t,origin,ref,seen FROM pg_slots WHERE src=? AND t>=?',(m.source,first)):
            refs[t] = origin,v,seen
        events = {}
        for t,kind,at,fc,lim in m.db.execute('SELECT t,kind,at,forecast,threshold FROM pg_events WHERE src=? AND t>=? ORDER BY at',(m.source,first)):
            events.setdefault(t,[]).append((kind,at,fc,lim))
        for t in range(first,end+STEP,STEP):
            origin,v,seen = refs.get(t,(None,None,False))
            if t==end and t not in events:
                continue
            yield t,data.get(t),origin,v,seen,events.get(t,[])

    def summary(self, now):
        total = filled = live = compared = app = ha = both = 0
        missing, changes, errors, repairs = [], [], [], []
        label = lambda t: local(t).strftime('%d.%m. %H:%M')
        for t,kw,origin,ref,seen,events in self.rows(now):
            if t+STEP<=now:
                total+=1
                if kw is None:
                    missing.append(label(t))
                elif origin=='HA':
                    filled+=1
                    repairs.append(label(t))
                else:
                    live+=1
                    if ref is not None:
                        compared+=1
                        errors.append(abs(kw-ref)*1000)
            if events:
                pg = [e for e in events if e[0]!='HA']
                old = [e for e in events if e[0]=='HA']
                app+=bool(pg)
                ha+=bool(old)
                both+=bool(pg and old)
                stamp = lambda e: local(e[1]).strftime('%H:%M:%S') if e[1] else 'erfasst'
                changes.append([label(t),stamp(pg[0]) if pg else '–',stamp(old[0]) if old else '–' if seen else 'offen',
                                pg[0][0] if pg else ''])
        return dict(total=total,live=live,filled=filled,missing=len(missing),gaps=missing[-5:],
                    repairs=repairs[-5:],compared=compared,max_w=round(max(errors),3) if errors else None,
                    month=self.recorded_peak(now),pg=app,ha=ha,both=both,events=changes[-10:][::-1],
                    connected=self.connected,errors=self.errors,bound=bool(self.sources()),
                    checked=local(self.checked).strftime('%H:%M:%S') if self.checked else None)

    def export(self, now):
        out = io.StringIO()
        writer = csv.writer(out,delimiter=';')
        writer.writerow(['Beginn Wien','PeakGuard kW','Herkunft','HA kW','Abweichung W',
                         'PeakGuard Ereignisse','Prognose kW','Grenze kW','Warnmarkierung HA','HA-Verlauf geprüft'])
        dec = lambda x: '' if x is None else str(round(x,6)).replace('.',',')
        stamp = lambda e: local(e[1]).strftime('%H:%M:%S') if e[1] else 'erfasst'
        for t,kw,origin,ref,seen,events in self.rows(now):
            pg = [e for e in events if e[0]!='HA']
            gap = 'Läuft' if t+STEP>now else 'Fehlt'
            writer.writerow([local(t).isoformat(),dec(kw),origin or ('Live' if kw is not None else gap),dec(ref),
                dec(abs(kw-ref)*1000) if kw is not None and ref is not None and origin!='HA' else '',
                ' | '.join(e[0]+' '+stamp(e) for e in pg),
                ' | '.join(dec(e[2]) for e in pg),' | '.join(dec(e[3]) for e in pg),
                ' | '.join(stamp(e) for e in events if e[0]=='HA'),'Ja' if seen else 'Offen'])
        return out.getvalue().encode('utf-8-sig')
