"""Small, repeatable upgrade for the published 4.2 page. Retain the PDF and its data."""
from pathlib import Path
root=Path(__file__).resolve().parents[1]/'public'
p=root/'index.html'
s=p.read_text()
if 'id="pressList"' in s:raise SystemExit()
def change(old,new):
    global s
    if s.count(old)!=1:raise RuntimeError('La web no coincide con la 4.2: '+old[:50])
    s=s.replace(old,new)

change('Últimas publicaciones oficiales en X. Revisá la fecha y hora de cada aviso.', 'Publicaciones de @Metrovias en X. Revisá la fecha de cada aviso.')
change('</details></section><section class="panel"', '''</details><details id="press" class="notices"><summary id="pressTitle">Noticias sobre el Urquiza</summary><div class="notices-body"><p>Últimas 24 horas · Fuentes periodísticas. Los titulares pueden referirse a situaciones ya resueltas.</p><div id="pressList" aria-live="polite"></div></div></details></section><section class="panel"''')
change('</style>','''#pressList a{display:block;padding:10px 0;font-size:14px;line-height:1.45;text-decoration:none;border-top:1px solid var(--line)}
#pressList small{display:block;color:var(--muted);font-weight:400}
.notices-widget:empty{display:none}.notices-widget iframe{max-width:100%}
.service-dot[data-kind="unavailable"]{background:#899b9a}
.notices{padding-top:8px;margin-top:8px}.notices summary{min-height:30px;line-height:30px}
</style>''')
change('No Laborables</a></footer>', 'No Laborables</a> · <a href="https://calendariosnacionales.com/ar/" target="_blank" rel="noopener">Calendarios Nacionales</a> · <a href="https://argentinadatos.com/" target="_blank" rel="noopener">ArgentinaDatos</a></footer>')
change("'https://aplicacioneswp.metrovias.com.ar/estadolineas/desktop.html'];","'https://aplicacioneswp.metrovias.com.ar/estadolineas/desktop.html','https://metrovias.com.ar/'];")
change(" $('statusSource').href=", " $('statusSource').hidden=!service?.source_updated_at;\n $('statusSource').href=")
change('Estado no disponible o sin información reciente','Sin parte oficial reciente')
change('No hay un informe verificable. Consultas cada 30 min, según disponibilidad.', 'Consulta programada cada 30 min. Revisá los avisos y las noticias.')
change("let noticesState='idle',noticesAttempt=0;", """let pressData=null;
function renderPress(){
 const box=$('pressList');box.replaceChildren();
 const items=(pressData?.items||[]).filter(n=>typeof n.title==='string'&&typeof n.url==='string'&&n.url.startsWith('https://news.google.com/rss/articles/')&&Date.now()>=Date.parse(n.date)&&Date.now()-Date.parse(n.date)<86400000);
 $('pressTitle').textContent='Noticias sobre el Urquiza'+(items.length?' ('+items.length+')':'');
 if(!items.length){box.textContent=pressData?.ok?'Sin titulares recientes sobre el servicio.':'No se pudieron actualizar las noticias.';return}
 for(const n of items){
 const a=document.createElement('a');a.textContent=n.title;a.href=n.url;a.target='_blank';a.rel='noopener noreferrer';
 const stamp=document.createElement('small');stamp.textContent=new Date(n.date).toLocaleString('es-AR',{timeZone:'America/Argentina/Buenos_Aires',dateStyle:'short',timeStyle:'short'});
 a.append(stamp);box.append(a);
 }
}
async function refreshPress(){try{const data=await getJSON('press.json');if(Array.isArray(data.items))pressData=data}catch{}renderPress()}
refreshPress();setInterval(refreshPress,300000);
$('press').addEventListener('toggle',()=>{if($('press').open)renderPress()});
let noticesState='idle',noticesAttempt=0;""")
change("link.textContent='Publicaciones de @Metrovias';","link.textContent='';link.dataset.width=String(Math.max(180,Math.min(550,Math.floor(host.clientWidth||320))));")
change("let timeout,observer;", "let timeout,observer,poll;")
change("clearTimeout(timeout);observer?.disconnect();","clearTimeout(timeout);clearInterval(poll);observer?.disconnect();")
change("message.textContent=ok?'Si no aparecen publicaciones, consultá el enlace oficial.':'No se pudieron cargar los avisos aquí.';", "message.textContent=ok?'':'X no mostró publicaciones. Podés reintentar o consultar las noticias debajo.';")
change("retry.hidden=ok;", "retry.hidden=false;retry.textContent=ok?'Actualizar avisos':'Reintentar';")
change("function initialized(){if(host.querySelector('iframe'))finish(true)}", """function initialized(){
 const frame=host.querySelector('iframe');
 if(!frame||!$('notices').open)return;
 const bounds=frame.getBoundingClientRect(),css=getComputedStyle(frame);
 if(bounds.width>100&&bounds.height>90&&css.visibility!=='hidden'&&css.opacity!=='0')finish(true)
 }
 poll=setInterval(initialized,350);""")
change("timeout=setTimeout(()=>finish(false),15000);","timeout=setTimeout(()=>finish(false),12000);")
change("if(window.twttr?.widgets?.load)window.twttr.widgets.load(host);", "if(host.querySelector('iframe')){initialized();return}\n   if(window.twttr?.widgets?.load)window.twttr.widgets.load(host);")
change("setInterval(refreshService,60000);","setInterval(refreshService,60000);setInterval(refreshCalendar,3600000);")
change('Se usa el calendario guardado; no se pudo actualizar.', 'Calendario guardado · actualización pendiente.')
p.write_text(s)
sw=root/'sw.js'
text=sw.read_text().replace("'./service.json'","'./service.json','./press.json'")
import re
sw.write_text(re.sub("const CACHE='[^']+'","const CACHE='urquiza-43-noticias'",text))
