"""Sync auxiliary public information. No third-party calls are needed by the browser."""
import argparse, datetime as dt, json, re, unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]/'public'
ZONE=ZoneInfo('America/Argentina/Buenos_Aires')
STATUS_URL='https://aplicacioneswp.metrovias.com.ar/estadolineasemova/desktop.html?v=2'
STATUS_URLS=(STATUS_URL,'https://aplicacioneswp.metrovias.com.ar/estadolineas/desktop.html')
CALENDAR_URL='https://nolaborables.com.ar/api/v2/feriados/'
MONTHS='enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()

def norm(s):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFD',s.lower()) if unicodedata.category(c)!='Mn').split())

def fetch(url,allowed):
    req=Request(url,headers={'User-Agent':'HorariosUrquiza/4.1 (public information)','Accept':'application/json,text/html;q=0.9,*/*;q=0.5'})
    with urlopen(req,timeout=20) as r:
        parts=urlsplit(r.geturl())
        if parts.scheme!='https' or parts.hostname not in allowed:raise ValueError('Redirección no autorizada')
        raw=r.read(2_000_001)
        if len(raw)>2_000_000:raise ValueError('Respuesta demasiado grande')
        return raw.decode(r.headers.get_content_charset() or 'utf-8',errors='replace')

def save(path,value):
    text=json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+'\n'
    if not path.exists() or path.read_text()!=text:path.write_text(text,encoding='utf-8')

class VisibleTokens(HTMLParser):
    def __init__(self):super().__init__();self.tokens=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'):self.skip+=1
        if not self.skip and tag=='img':
            alt=dict(attrs).get('alt','')
            if alt:self.tokens.append(alt.strip())
    def handle_endtag(self,tag):
        if tag in ('script','style') and self.skip:self.skip-=1
    def handle_data(self,data):
        data=' '.join(data.split())
        if not self.skip and data:self.tokens.append(data)

def status_parse(raw,now,source=STATUS_URL):
    p=VisibleTokens();p.feed(raw)
    tokens=p.tokens
    index=[i for i,t in enumerate(tokens) if re.fullmatch(r'(?:imagen?:?\s*)?linea\s+u',norm(t))]
    if len(index)!=1:raise ValueError('La fuente no identifica una única Línea U')
    after=tokens[index[0]+1:]
    status=[]
    for t in after:
        n=norm(t)
        if re.match(r'^linea\s+[a-z]$',n) or re.search(r'\d{1,2}\s+de\s+\w+\s+de\s+\d{4}|\d{1,2}/\d{1,2}/\d{4}|ultima actualizacion',n):break
        if n not in ('','estado del servicio') and (not status or t!=status[-1]):status.append(t)
        if len(' '.join(status))>350:break
    message=' '.join(status).strip()
    if not message or len(message)>350 or not re.search(r'normal|demora|interrup|limitad|suspend|cancel|servicio|obra|estacion|tren|circul',norm(message)):
        raise ValueError('No se reconoció el mensaje de la Línea U')
    alltext=norm(' '.join(tokens))
    d=re.search(r'\b(\d{1,2}) de ('+'|'.join(MONTHS)+r') de (\d{4})\b',alltext)
    t=re.search(r'ultima actualizacion\s*[:\-]?\s*(\d{1,2}):(\d{2})',alltext)
    if not d or not t:raise ValueError('La fuente no proporciona una fecha y hora comprobables')
    updated=dt.datetime(int(d[3]),MONTHS.index(d[2])+1,int(d[1]),int(t[1]),int(t[2]),tzinfo=ZONE)
    age=(now-updated).total_seconds()
    if not -300<=age<=5400:
        return {'kind':'stale','message':'Sin información reciente del servicio','source_updated_at':updated.isoformat(),'source':source}
    return {'kind':'normal' if norm(message).strip('.') in ('normal','servicio normal') else 'notice','message':message,'source_updated_at':updated.isoformat(),'source':source}

def select_status(values):
    fresh=[v for v in values if v['kind'] in ('normal','notice')]
    # The most recently dated official report wins. If both report at the
    # same time but disagree, do not choose an arbitrary status.
    if fresh:
        latest=max(fresh,key=lambda v:dt.datetime.fromisoformat(v['source_updated_at']))
        simultaneous=[v for v in fresh if v['source_updated_at']==latest['source_updated_at']]
        if any((v['kind'],norm(v['message']) if v['kind']=='notice' else '')!=(latest['kind'],norm(latest['message']) if latest['kind']=='notice' else '') for v in simultaneous):
            return {'kind':'unavailable','message':'Los paneles oficiales no coinciden','source_updated_at':None,'source':STATUS_URL}
        return latest
    stale=[v for v in values if v['kind']=='stale']
    if stale:return max(stale,key=lambda v:dt.datetime.fromisoformat(v['source_updated_at']))
    return {'kind':'unavailable','message':'Metrovías no informa un estado verificable','source_updated_at':None,'source':STATUS_URL}

def status_sync(now):
    values=[]
    for source in STATUS_URLS:
        try:
            raw=fetch(source,{'aplicacioneswp.metrovias.com.ar','metrovias.com.ar','www.metrovias.com.ar'})
            values.append(status_parse(raw,now,source))
        except Exception as exc:
            print(f'Estado no disponible ({source}):',exc)
    save(ROOT/'service.json',select_status(values))

def parse_calendar(data,year,previous):
    if not isinstance(data,list):raise ValueError('Respuesta de calendario inesperada')
    days={}
    for item in data:
        if not isinstance(item,dict):raise ValueError('Registro de calendario inválido')
        motive=item.get('motivo');typ=norm(str(item.get('tipo','')))
        if item.get('opcional') or item.get('religion'):continue
        if not isinstance(motive,str) or not motive.strip():raise ValueError('Falta motivo')
        date=dt.date(year,int(item['mes']),int(item['dia'])).isoformat(); n=norm(motive)
        if date in ('2026-03-23','2026-07-10','2026-12-07'):
            kind='nonworking'
        elif typ in ('inamovible','trasladable'):kind='holiday'
        elif typ in ('nolaborable','no laborable'):
            # Only general dates; ignore religion-specific or local days.
            if not any(x in n for x in ('jueves santo','turistic','puente','no laborable')):continue
            if any(x in n for x in ('religion','judia','islam','armen','local','provincial')):continue
            kind='nonworking'
        elif typ=='puente':
            known=previous.get(date,{})
            if 'no laborable' in n or known.get('kind')=='nonworking':kind='nonworking'
            elif 'feriado' in n or known.get('kind')=='holiday':kind='holiday'
            else:kind='uncertain'
        else:continue
        days[date]={'name':motive[:150],'kind':kind}
    anchors=[f'{year}-{x}' for x in ('01-01','03-24','05-01','07-09','12-08','12-25')]
    if len(days)<15 or not all(days.get(a,{}).get('kind')=='holiday' for a in anchors):raise ValueError('Calendario incompleto')
    return days

def calendar_sync(now):
    path=ROOT/'calendar.json';value=json.loads(path.read_text())
    for year in (now.year,now.year+1):
        try:
            old=value['years'].get(str(year),{})
            data=json.loads(fetch(CALENDAR_URL+str(year),{'nolaborables.com.ar','www.nolaborables.com.ar'}))
            days=parse_calendar(data,year,old.get('days',{}))
            if old.get('days')!=days or old.get('source')!=CALENDAR_URL+str(year):
                value['years'][str(year)]={'days':days,'source':CALENDAR_URL+str(year),'coverage':'annual','pending_special':True}
            value['years'][str(year)]['sync']='ok'
        except Exception as exc:
            print(f'Calendario {year}:',exc)
            if str(year) in value['years']:value['years'][str(year)]['sync']='unavailable'
    save(path,value)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--status',action='store_true');p.add_argument('--calendar',action='store_true');a=p.parse_args();now=dt.datetime.now(ZONE)
    if a.status:status_sync(now)
    if a.calendar:calendar_sync(now)
