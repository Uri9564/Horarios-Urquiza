"""Sync auxiliary public information. No third-party calls are needed by the browser."""
import os, html, shutil, argparse, datetime as dt, json, re, unicodedata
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
    req=Request(url,headers={'User-Agent':'HorariosUrquiza/4.3 (public information)','Accept':'application/json,text/html;q=0.9,*/*;q=0.5'})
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
    if 'no disponible' in norm(message) or not message or len(message)>350 or not re.search(r'normal|demora|interru|limitad|suspend|cancel|servicio|obra|estacion|tren|circul|retras|parcial|reducid|sin frecuencia',norm(message)):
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

def report(label,detail,warning=False):
    print(('::warning::' if warning else '')+label+' — '+detail)
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as out:
            out.write(f'- **{label}** — {detail}\n')

def annual(doc,year):
    if isinstance(doc,dict):
        if int(doc.get('year',year))!=year:raise ValueError('Año incorrecto')
        regular=next((doc[k] for k in ('holidays','feriados','nationalHolidays','days','data') if isinstance(doc.get(k),list)),None)
        if not regular:raise ValueError('Sin lista nacional')
        rows=[(v,False) for v in regular]+[(v,True) for v in doc.get('nonWorkingDays',[])]
    elif isinstance(doc,list):rows=[(v,False) for v in doc]
    else:raise ValueError('Formato inválido')
    days={}
    for item,special in rows:
        date=dt.date.fromisoformat(item.get('date') or item['fecha'])
        if date.year!=year:raise ValueError('Fecha fuera de año')
        name=(item.get('name') or item['nombre']).strip()
        if not name:raise ValueError('Sin nombre')
        desc=norm(name+' '+str(item.get('tipo','')))
        if any(k in desc for k in ('judio','judia','islam','armenio','religion','provincial','musulman','hebreo','pesaj','rosh hash','kipur')):continue
        if special or 'no laborable' in desc or 'nolaborable' in desc or 'jueves santo' in desc:
            if not any(k in desc for k in ('turist','puente','jueves santo')):continue
            kind='nonworking'
        elif 'puente' in desc or 'turist' in desc:kind='uncertain'
        else:kind='holiday'
        days[date.isoformat()]={'name':name[:125],'kind':kind}
    return days

def calendar_sync(now):
    path=ROOT/'calendar.json'
    value=json.loads(path.read_text())
    for year in (now.year,now.year+1):
        old=value['years'].get(str(year),{})
        sources=[f'https://calendariosnacionales.com/ar/v1/{year}/nacionales.json',
                 f'https://api.argentinadatos.com/v1/feriados/{year}',CALENDAR_URL+str(year)]
        for url in sources:
            host=urlsplit(url).hostname
            try:
                data=json.loads(fetch(url,{host,'www.'+host}))
                days=parse_calendar(data,year,old.get('days',{})) if url.startswith(CALENDAR_URL) else annual(data,year)
                required=['01-01','03-24','04-02','05-01','05-25','06-20','07-09','12-08','12-25']
                if not 15<=len(days)<=35 or any(days.get(f'{year}-{m}',{}).get('kind')!='holiday' for m in required):
                    raise ValueError('Calendario incompleto')
                # Keep previously confirmed non-working dates, including Holy Thursday.
                for key,event in old.get('days',{}).items():
                    if event['kind']=='nonworking' and key.startswith(str(year)+'-'):days[key]=event
                if year==2026:
                    for m in ('03-23','07-10','12-07'):
                        days['2026-'+m]={'name':'Día no laborable turístico','kind':'nonworking'}
                for key,event in list(days.items()):
                    if 'viernes santo' in norm(event['name']):
                        thursday=(dt.date.fromisoformat(key)-dt.timedelta(days=1)).isoformat()
                        days.setdefault(thursday,{'kind':'nonworking','name':'Jueves Santo'})
                value['years'][str(year)]={'days':days,'sync':'ok','source':url,'coverage':'annual','pending_special':False}
                report(f'Calendario {year}',f'{host}, {len(days)} fechas')
                break
            except Exception as exc:
                print(host,year,type(exc).__name__,str(exc)[:140])
        else:
            if old:old['sync']='unavailable'
            report(f'Calendario {year}','Se conserva el calendario guardado' if old else 'Sin cobertura',True)
    save(path,value)

# Only visible text and accessible image labels are considered.
VISIBLE="""() => {
 const a=[];
 function visit(n){
  if(n.nodeType===3){if(n.textContent.trim())a.push(n.textContent.trim());return}
  if(n.nodeType!==1||/^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE)$/.test(n.tagName))return;
  const s=getComputedStyle(n);
  if(s.display==='none'||s.visibility==='hidden'||s.opacity==='0')return;
  if(n.tagName==='IMG'&&n.alt)a.push(n.alt);
  for(const c of n.childNodes)visit(c);
 }
 visit(document.body);return a.slice(0,1000);
}"""
def parse_urquiza(text,now):
    flat=norm(text)
    match=re.search(r'\blinea urquiza\s+estado del servicio\s*:?\s*[•·\-]?\s*(.{1,350}?)\s+ultima actualizacion\s*:?\s*(\d{1,2}:\d{2})',flat)
    date=re.search(r'\b\d{1,2} de [a-z]+ de \d{4}\b',flat)
    if not match or not date or flat.count('estado del servicio')!=1:
        raise ValueError('Parte de la Línea Urquiza incompleto')
    message=match[1].strip().capitalize()
    if re.search(r'no disponible|sin informacion|sin datos|sin reporte',norm(message)):
        raise ValueError('Sin datos oficiales')
    doc='<p>Linea U</p><p>'+html.escape(message)+'</p><p>'+date[0]+'</p><p>Ultima actualizacion '+match[2]+'</p>'
    return status_parse(doc,now,'https://metrovias.com.ar/')

def rendered(browser,url,now):
    page=browser.new_page(locale='es-AR',timezone_id='America/Argentina/Buenos_Aires')
    try:
        page.goto(url,wait_until='domcontentloaded',timeout=23000)
        last=None
        for attempt in range(8):
            page.wait_for_timeout(1250)
            for frame in page.frames:
                parts=urlsplit(frame.url)
                if parts.scheme=='https' and parts.hostname=='info.metrovias.com.ar':
                    try:
                        last=parse_urquiza(frame.locator('body').inner_text(timeout=1600),now)
                        if last['kind']!='stale':return last
                    except Exception as exc:
                        if attempt==7:print('Panel Urquiza:',str(exc)[:100])
                    continue
                if parts.scheme!='https' or parts.hostname not in ('aplicacioneswp.metrovias.com.ar','www.metrovias.com.ar','metrovias.com.ar'):continue
                try:
                    raw=''.join('<p>'+html.escape(v)+'</p>' for v in frame.evaluate(VISIBLE))
                    result=status_parse(raw,now,url)
                    if result['kind']!='stale':return result
                    last=result
                except Exception:continue
        if last:return last
        raise ValueError('Sin un informe visible de Línea U con fecha y hora')
    finally:page.close()

def status_sync(now):
    values=[]
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            chrome=shutil.which('google-chrome') or shutil.which('chromium')
            browser=pw.chromium.launch(executable_path=chrome,headless=True,chromium_sandbox=True)
            try:
                for i,url in enumerate(('https://metrovias.com.ar/',*STATUS_URLS),1):
                    try:
                        item=rendered(browser,url,now)
                        values.append(item)
                        report('Panel '+str(i),item['kind']+' '+item['source_updated_at'])
                        if i==1 and item['kind'] in ('normal','notice'):break
                    except Exception as exc:
                        print(url,str(exc)[:160])
                        report('Panel '+str(i),'Sin informe verificable')
            finally:browser.close()
    except Exception as exc:
        print('Navegador:',str(exc)[:300])
        report('Navegador','Sin acceso dinámico. Se intenta el HTML público.',True)
    if not values:
        for url in STATUS_URLS:
            try:values.append(status_parse(fetch(url,{'aplicacioneswp.metrovias.com.ar'}),now,url))
            except Exception as exc:print(url,str(exc)[:150])
    chosen=select_status(values)
    report('Estado de la línea',chosen['kind'],chosen['kind'] not in ('normal','notice'))
    save(ROOT/'service.json',chosen)

def headlines(now):
    from email.utils import parsedate_to_datetime
    import xml.etree.ElementTree as ET
    from urllib.parse import urlencode
    url='https://news.google.com/rss/search?'+urlencode({'q':'("Tren Urquiza" OR "Línea Urquiza") when:1d','hl':'es-419','gl':'AR','ceid':'AR:es-419'})
    path=ROOT/'press.json'
    old=json.loads(path.read_text()) if path.exists() else {}
    items={}
    def keep(entry):
        try:
            age=(now-dt.datetime.fromisoformat(entry['date'])).total_seconds()
            if 0<=age<86400:items[entry['url']]=entry
        except (KeyError,ValueError,TypeError):pass
    for item in old.get('items',[]):keep(item)
    sources=[]
    for feed,host in [('https://enelsubte.com/noticias/category/ferrocarriles/urquiza/feed/','enelsubte.com'),(url,'news.google.com')]:
        try:
            raw=fetch(feed,{host,'www.'+host})
            if '<!ENTITY' in raw.upper():raise ValueError('XML inválido')
            root=ET.fromstring(raw)
            if root.find('channel') is None:raise ValueError('Sin canal RSS')
            for node in root.findall('channel/item'):
                title=node.findtext('title','').strip()
                link=node.findtext('link','')
                if not title or not link.startswith('https://'+host+'/'):continue
                try:date=parsedate_to_datetime(node.findtext('pubDate','')).astimezone(ZONE)
                except Exception:continue
                if host=='news.google.com':
                    if not re.search(r'(tren|linea|ferrocarril) urquiza',norm(title)):continue
                    if not re.search('demora|servicio|limitad|interrump|suspend|horario|paro|cancel|circula|cronograma|normaliz|obras|corte',norm(title)):continue
                else:title+=' · enelSubte'
                keep({'title':title[:210],'url':link,'date':date.isoformat()})
            sources.append(host)
            print('RSS disponible',host)
        except Exception as exc:print('RSS',host,str(exc)[:140])
    recent=sorted(items.values(),key=lambda i:i['date'],reverse=True)[:3]
    save(path,{'ok':bool(sources),'items':recent,'sources':sources})
    report('Prensa',(', '.join(sources) or 'Sin conexión')+f' · {len(recent)} titulares recientes',not sources)

if __name__=='__main__':
    now=dt.datetime.now(ZONE)
    import sys
    if '--calendar' in sys.argv:calendar_sync(now)
    if '--status' in sys.argv:
        status_sync(now)
        headlines(now)
