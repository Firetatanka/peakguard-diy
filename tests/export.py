"""Generate one complete fixture month via the same SQLite export as the app."""
from pathlib import Path
import datetime,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'peakguard_diy'))
from app import Monitor,VIENNA
o=dict(source='shelly',shelly_ip='192.168.10.11',limit_kw=8,delay_seconds=30,repeat_seconds=0,max_age_seconds=60,quiet_start='22:00',quiet_end='07:00')
m=Monitor(o,':memory:')
def first(n):return int(datetime.datetime(2025,n,1,tzinfo=VIENNA).timestamp())
with m.db:
    m.db.executemany('INSERT INTO intervals VALUES(?,?,?)',((m.source,t,8 if t==first(10) else .25) for t in range(first(10),first(11),900)))
sys.stdout.buffer.write(m.export())
