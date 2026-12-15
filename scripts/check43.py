"""Run UI checks on the generated page without sending data to GitHub Pages."""
from auxiliary import report, ROOT
import shutil,threading
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    report('Prueba web','No se encontró Playwright',True)
    raise SystemExit()
with ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(ROOT))) as srv, sync_playwright() as pw:
    threading.Thread(target=srv.serve_forever,daemon=True).start()
    try:
        browser=pw.chromium.launch(executable_path=shutil.which('google-chrome') or shutil.which('chromium'),headless=True,chromium_sandbox=True)
    except Exception as exc:
        print(str(exc)[:250])
        report('Prueba web','No se pudo abrir Chrome',True)
        raise SystemExit()
    page=browser.new_page(viewport={'width':375,'height':810},timezone_id='America/Argentina/Buenos_Aires')
    page.goto('http://127.0.0.1:'+str(srv.server_port)+'/')
    page.set_default_timeout(6000)
    page.locator('#customBtn').click()
    assert page.locator('#customHour option').count()==24
    page.locator('#customHour').select_option('14:00')
    page.locator('#triplist .trip').first.wait_for()
    page.locator('#nowBtn').click()
    assert not page.locator('#customHour').is_visible()
    page.locator('#press summary').click()
    page.locator('#pressList').wait_for()
    report('Interfaz móvil','24 horas, resultados, Ahora y sección de noticias comprobados')
    page.locator('#notices summary').click()
    try:
        page.locator('#noticesWidget iframe').first.wait_for(state='visible',timeout=14000)
        report('X','Recuadro visible. No se puede garantizar que incluya publicaciones recientes.')
    except Exception:
        report('X','Sin recuadro visible. Se mantiene el enlace oficial y la sección de noticias.',True)
    browser.close()
    srv.shutdown()
