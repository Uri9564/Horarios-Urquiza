"""Conservative importer for the six-page Metrovías vector timetable template."""
import argparse, collections, datetime as dt, hashlib, html, json, re, statistics, sys
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from html.parser import HTMLParser
from zoneinfo import ZoneInfo
import fitz
import requests
ROOT=Path(__file__).resolve().parents[1]
STATE=ROOT/'scripts/state.json'; INDEX=ROOT/'public/index.html'; SW=ROOT/'public/sw.js'
SOURCE='https://metrovias.com.ar/index.php/horarios-del-servicio-linea-urquiza/'
MONTHS='enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split()
MAP={'cccccccc':'0','rere':':','cccclccccllll':'2','lccclccclccclcccll':'3','lllllllllllllll':'4','llcccclcccclll':'5','ccccccccclccccccc':'8'}
DIGITS=set(MAP)|{'lllllll','cccccclccccccl'}
MARK='l'*32

def require(cond,msg):
    if not cond: raise ValueError(msg)
def shape(x):return ''.join(i[0] for i in x['items'])
def digit(x):
    s=shape(x);r=x['rect']
    if s=='lllllll':return '1' if r.width/r.height<.5 else '7'
    if s=='cccccclccccccl':return '6' if (x['items'][0][1].x-r.x0)/r.width>.5 else '9'
    return MAP[s]
def fingerprint(drawings):
    # Static station labels, day/direction headings and holiday footnote; fail if changed.
    def static(r):
        return ((r.x1<65 and (136<r.y0<316 or 361<r.y0<540)) or
                (r.x1<360 and 82<r.y0<119) or
                (r.x1<260 and 540<r.y0<549))
    seq=sorted((shape(x),*[round(z,2) for z in x['rect']]) for x in drawings if static(x['rect']))
    return hashlib.sha256(json.dumps(seq).encode()).hexdigest()

def parse_pdf(raw, template=None):
    allpages=[]; fingerprints=[]; dates=[]; holidays=[]
    with fitz.open(stream=raw,filetype='pdf') as pdf:
        require(len(pdf)==6,'Se esperaba el formato oficial de seis páginas')
        for p in pdf:
            require(abs(p.rect.width-841.89)<1 and abs(p.rect.height-595.275)<1,'Tamaño de página distinto')
            match=re.search(r'Vigencia\s+a\s+partir\s+del\s+(\d{1,2})\s+de\s+(\w+)\s+de\s+(\d{4})',p.get_text(),re.I)
            require(match is not None,'No se encontró fecha de vigencia')
            d,m,y=match.groups(); dates.append(dt.date(int(y),MONTHS.index(m.lower())+1,int(d)))
            drawings=p.get_drawings(); fingerprints.append(fingerprint(drawings))
            candidates=[x for x in drawings if x['rect'].x0>66 and x['rect'].x1<830 and 1.5<x['rect'].height<5 and .3<x['rect'].width<5 and (138<x['rect'].y0<315 or 363<x['rect'].y0<539)]
            require(all(shape(x) in DIGITS|{MARK} for x in candidates),'Glifo desconocido en la tabla')
            marks=[x for x in candidates if shape(x)==MARK]
            require(len(marks)==(1 if p.number==5 else 0),'Cambió la excepción de feriados')
            d=[x for x in candidates if shape(x) in DIGITS]
            cols=sorted([x for x in d if shape(x)=='rere'],key=lambda x:x['rect'].y1)
            groups=[]
            for x in cols:
                if not groups or x['rect'].y1-groups[-1][-1]['rect'].y1>2:groups.append([])
                groups[-1].append(x)
            require(len(groups)==46,'Cantidad de estaciones inesperada')
            rows=[]
            for i,g in enumerate(groups):
                y=statistics.median(x['rect'].y1 for x in g)
                a=sorted([x for x in d if abs(x['rect'].y1-y)<1.7],key=lambda x:x['rect'].x0)
                chunks=[]
                for x in a:
                    if not chunks or x['rect'].x0-chunks[-1][-1]['rect'].x1>3.1:chunks.append([])
                    chunks[-1].append(x)
                vals=[]
                for c in chunks:
                    s=''.join(map(digit,c)); require(re.fullmatch(r'(?:\d{1,2}:\d{2})+',s),'Hora no reconocida: '+s)
                    vals.extend(re.findall(r'\d{1,2}:\d{2}',s))
                require(len(vals)==len(g),'Número de horas incompleto')
                if marks and i==23:
                    mark=marks[0]['rect']; end=sorted(g,key=lambda x:x['rect'].x0)
                    require(abs(mark.y1-y)<1.7 and end[0]['rect'].x1<mark.x0<end[1]['rect'].x0,'La excepción no corresponde al primer tren')
                mins=[]
                for v in vals:
                    h,m=map(int,v.split(':'));require(h<24 and m<60,'Hora fuera de rango');mins.append(h*60+m)
                rows.append(mins)
            for i in (0,23):require(len(set(map(len,rows[i:i+23])))==1,'Tabla no rectangular')
            allpages.append(rows)
    require(len(set(dates))==1,'Fechas inconsistentes')
    if template is not None:require(fingerprints==template,'Cambió la plantilla, encabezados o estaciones; requiere revisión humana')
    data={}
    for key,pages in [('weekday',range(3)),('sat',range(3,5)),('sun',range(5,6))]:
        data[key]=[]
        for direction in (0,1):
            trips=[]
            for p in pages:
                for t in zip(*allpages[p][23*direction:23*(direction+1)]):
                    m=list(t)
                    for j in range(1,23):
                        if m[j]<m[j-1]:m[j]+=1440
                    require(all(0<m[j]-m[j-1]<=12 for j in range(1,23)),'Duración entre estaciones inconsistente')
                    require(35<=m[-1]-m[0]<=75,'Duración total inesperada');trips.append(m)
            require(20<=len(trips)<=180,'Cantidad de trenes inesperada')
            require(all(0<b[0]-a[0]<=240 for a,b in zip(trips,trips[1:])),'Orden de salidas inconsistente')
            data[key].append(trips)
    require(data['sun'][1][0][0]==1,'Cambió el tren de madrugada exceptuado en feriados')
    return data,dates[0],fingerprints

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.href=None; self.label=[]; self.results=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a':
            self.href=dict(attrs).get('href');self.label=[]
    def handle_data(self,data):
        if self.href:self.label.append(data)
    def handle_endtag(self,tag):
        if tag=='a' and self.href:
            parts=urlsplit(urljoin(SOURCE,self.href))
            if parts.scheme=='http' and parts.hostname in ('metrovias.com.ar','www.metrovias.com.ar'):
                parts=parts._replace(scheme='https')
            url=parts._replace(fragment='').geturl()
            if allowed(url) and parts.path.lower().endswith('.pdf'):
                self.results.append((url,' '.join(' '.join(self.label).upper().split())))
            self.href=None
def allowed(url):
    p=urlsplit(url);return p.scheme=='https' and p.hostname in ('metrovias.com.ar','www.metrovias.com.ar') and p.port in (None,443) and not p.username

def download(url,limit):
    require(allowed(url),'Dominio no autorizado')
    with requests.get(url,timeout=(15,45),stream=True,headers={'User-Agent':'HorariosUrquiza/2.0 (consulta de horarios públicos)'}) as r:
        r.raise_for_status();require(allowed(r.url),'Redirección fuera del sitio oficial');buf=bytearray()
        for c in r.iter_content(65536):
            buf.extend(c);require(len(buf)<=limit,'Archivo demasiado grande')
        return bytes(buf)

def discover():
    p=Links();p.feed(download(SOURCE,3_000_000).decode('utf-8',errors='replace'))
    exact=sorted({u for u,label in p.results if 'HORARIOS DEL SERVICIO' in label})
    if len(exact)==1:return exact[0]
    urls=sorted({u for u,label in p.results if 'horario' in urlsplit(u).path.lower() and 'urquiza' in urlsplit(u).path.lower()})
    print('PDF encontrados:',urls)
    require(len(urls)==1,'No se encontró un único PDF oficial de horarios')
    return urls[0]

def recorded_recently(value,today):
    try:return 0 <= (today-dt.date.fromisoformat(value)).days < 7
    except (ValueError,TypeError):return False

def record_check(state,today,success):
    # The recorded date is a real check, not a fabricated heartbeat.
    prior=state.get('check_ok')
    if not recorded_recently(state.get('last_attempt'),today) or prior is not success:
        state['last_attempt']=today.isoformat()
        if success:state['last_verified']=today.isoformat()
    elif success and not recorded_recently(state.get('last_verified'),today):
        state['last_verified']=today.isoformat()
    state['check_ok']=success

def check_label(state):
    v=state.get('last_verified')
    return 'Última verificación registrada: '+dt.date.fromisoformat(v).strftime('%d/%m/%Y') if v else 'Primera verificación pendiente'

def update_html(data,date,url,message,verification):
    txt=INDEX.read_text(); date_str=date.strftime('%d/%m/%Y')
    txt,n=re.subn(r'^const DATA=.*?;$',lambda _: 'const DATA='+json.dumps(data,separators=(',',':'))+';',txt,flags=re.M);require(n==1,'No se encontró DATA')
    txt,n=re.subn(r'(<strong id="validity">).*?(</strong>)',lambda m:m[1]+date_str+m[2],txt);require(n==1,'No se encontró fecha en HTML')
    txt,n=re.subn(r'(<a id="officialPdf" href=").*?(" target=)',lambda m:m[1]+html.escape(url,quote=True)+m[2],txt);require(n==1,'No se encontró enlace en HTML')
    txt,n=re.subn(r'(<p id="updateStatus"[^>]*>).*?(</p>)',lambda m:m[1]+html.escape(message)+m[2],txt);require(n==1,'No se encontró indicador')
    txt,n=re.subn(r'(<p id="lastCheck"[^>]*>).*?(</p>)',lambda m:m[1]+html.escape(verification)+m[2],txt);require(n==1,'No se encontró fecha de verificación')
    if txt!=INDEX.read_text():
        INDEX.write_text(txt);sw=SW.read_text();sw=re.sub(r"const CACHE='[^']+'", "const CACHE='urquiza-"+hashlib.sha256(txt.encode()).hexdigest()[:14]+"'",sw);SW.write_text(sw)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--pdf',type=Path,help='Prueba local; no publica ni modifica archivos');args=ap.parse_args()
    state=json.loads(STATE.read_text())
    if args.pdf:
        data,date,_=parse_pdf(args.pdf.read_bytes(),state['template']);print(date,{k:[len(x) for x in v] for k,v in data.items()});return
    old_date=dt.date.fromisoformat(state['valid_from']);data=json.loads(re.search(r'^const DATA=(.*);$',INDEX.read_text(),re.M)[1]);url=state['url'];today=dt.datetime.now(ZoneInfo('America/Argentina/Buenos_Aires')).date()
    try:
        candidate=discover();raw=download(candidate,25_000_000);digest=hashlib.sha256(raw).hexdigest()
        if digest==state['sha256']:
            message='Fuente oficial comprobada · verificación automática diaria.';url=candidate;state['url']=url
        else:
            new_data,date,_=parse_pdf(raw,state['template']);require(date>=old_date,'El PDF tiene una vigencia anterior')
            if date>today:
                message='Hay un cronograma nuevo con vigencia desde '+date.strftime('%d/%m/%Y')+'. Se mantienen los horarios vigentes.'
            else:
                data=new_data;old_date=date;url=candidate;state.update(valid_from=date.isoformat(),url=url,sha256=digest);message='Fuente oficial comprobada · verificación automática diaria.'
    except Exception as e:
        print('REVISAR:',str(e),file=sys.stderr);message='No se pudo verificar el cronograma oficial. Se muestran los últimos horarios válidos.'
        record_check(state,today,False);update_html(data,old_date,url,message,check_label(state));STATE.write_text(json.dumps(state,indent=2,ensure_ascii=False)+'\n');raise
    record_check(state,today,True);update_html(data,old_date,url,message,check_label(state));STATE.write_text(json.dumps(state,indent=2,ensure_ascii=False)+'\n')
if __name__=='__main__':main()
