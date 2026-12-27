"""Echte Zentrale, echter Bote, echte Seite; ohne Netz heißt: die Zentrale ist angehalten. Dauert gut eine Minute.

    TZ=Europe/Berlin LD_LIBRARY_PATH=$PWD/lib QT_QPA_PLATFORM=offscreen FOLIO_WOERTER=/pfad/woerter.dat python3 -u ohne_netz.py
"""
import os,sys,time,json,subprocess,shutil,urllib.request,signal,tempfile,pathlib
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); W=pathlib.Path(tempfile.mkdtemp())
sys.argv=['zeigen.py']
sys.path[:0]=[R+'/vorschau',R+'/zentrale',R+'/zentrale/tests']
import zeigen
from zeigen import Fenster,warte
from test_anki import sammlung,karte
d=W/'z'; c=sammlung(d/'anki')
ids=[karte(c,f'Frage {i}',f'Antwort {i}') for i in range(6)]
c.sched.set_due_date([ids[0],ids[1]],'0'); c.sched.set_due_date([ids[2]],'1'); st=c.decks.id_for_name('Persisch'); c.close()
subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','2','-subj','/CN=zentrale.folio','-addext','subjectAltName=DNS:zentrale.folio','-keyout',W/'k','-out',W/'c'],check=True,capture_output=True)
shutil.copytree(R+'/zentrale',W/'app',ignore=shutil.ignore_patterns('tests','__pycache__','.pytest_cache'))
(W/'app/tls.pem').write_bytes((W/'k').read_bytes()+(W/'c').read_bytes())
(W/'o.json').write_text(json.dumps(dict(schluessel='x'*30,anki_benutzer='m',anki_passwort='p',anki_adresse='http://127.0.0.1:9/')))
subprocess.run(['go','build','-o',W/'bote','.'],cwd=R+'/geraet/bote',check=True)
b=W/'b'; b.mkdir(); (b/'bote.json').write_text(json.dumps(dict(zentrale='https://127.0.0.1:8788',schluessel='x'*30,zertifikat=str(W/'c'))))
env={k:v for k,v in os.environ.items() if 'proxy' not in k.lower()}
def zentrale(): return subprocess.Popen([sys.executable,'app.py'],cwd=W/'app',env=env|{'FOLIO_OPTIONEN':str(W/'o.json'),'FOLIO_DATEN':str(d)},stdout=open(W/'z.log','a'),stderr=subprocess.STDOUT)
def hol(p,**q):
    r=urllib.request.Request('http://127.0.0.1:8877'+p,data=json.dumps(q).encode() if q else None,headers={'X-Kennung':'k%d'%time.time_ns()} if q else {})
    try:
        with urllib.request.urlopen(r,timeout=30) as a: return a.status,json.loads(a.read() or b'null')
    except urllib.error.HTTPError as e: return e.code,json.loads(e.read() or b'null')
z=zentrale(); time.sleep(4)
bo=subprocess.Popen([str(W/'bote')],start_new_session=True,stdout=subprocess.DEVNULL,env=env|{'FOLIO':str(b),'FOLIO_WOERTER':os.environ['FOLIO_WOERTER']},stderr=open(W/'b.log','a'))
ok=True
wert=lambda x: x.toVariant() if hasattr(x,'toVariant') else x
def soll(was,ist,s):
    global ok
    print('ok ' if ist==s else 'FEHLER',was,ist, '' if ist==s else s); ok&=ist==s
try:
    time.sleep(15)
    soll('Plan da',len(json.load(open(b/'daten/anki/plan.json'))['karten']),6)
    l,v=hol('/z/anki')[1],hol('/vorrat/anki')[1]
    soll('Liste wie von der Zentrale',json.dumps(v['stapel']),json.dumps(l['stapel']))
    lk,vk=hol(f'/z/anki/karten?stapel={st}')[1],hol(f'/vorrat/anki/karten?stapel={st}')[1]
    soll('dieselben Karten',sorted(k['id'] for k in vk['karten']),sorted(k['id'] for k in lk['karten']))
    S={k['id']:k['stufen'][:1] for k in lk['karten']}; soll('dieselben Stufen',{k['id']:k['stufen'][:1] for k in vk['karten']},S)
    import glob
    from PySide6.QtGui import QGuiApplication,QFontDatabase
    from PySide6.QtCore import QResource,qInstallMessageHandler
    from PySide6.QtNetwork import QNetworkProxy
    app=QGuiApplication(['x']); QNetworkProxy.setApplicationProxy(QNetworkProxy(QNetworkProxy.NoProxy)); qInstallMessageHandler(zeigen.meldung)
    QResource.registerResource(R+'/vorschau/ark.rcc')
    for x in glob.glob(R+'/vorschau/schriften/*.ttf'): QFontDatabase.addApplicationFont(x)
    f=Fenster('anki'); a=f.seite(); warte(1500)
    z.terminate(); z.wait()                       # Netz weg
    # Am Folio liest der Bote 50 Karten langsamer vom Speicher, als er ohne Netz absagt: hier ebenso
    from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
    import threading
    class Traege(BaseHTTPRequestHandler):
        def gib(self):
            if self.path.startswith('/vorrat/'): time.sleep(.4)
            n=int(self.headers.get('Content-Length') or 0)
            r=urllib.request.Request('http://127.0.0.1:8877'+self.path,data=self.rfile.read(n) if self.command=='POST' else None,headers={k:v for k,v in self.headers.items() if k in ('X-Kennung','Content-Type')})
            try: a=urllib.request.urlopen(r,timeout=30)
            except urllib.error.HTTPError as e: a=e
            d=a.read(); self.send_response(a.status); self.send_header('Content-Length',str(len(d))); self.end_headers(); self.wfile.write(d)
        do_GET=do_POST=gib
        def log_message(self,*a): pass
    tr=ThreadingHTTPServer(('127.0.0.1',8879),Traege); threading.Thread(target=tr.serve_forever,daemon=True).start()
    from PySide6.QtQml import QQmlProperty
    assert QQmlProperty(a,'netz.bote').write('http://127.0.0.1:8879')
    f.tasten('Return'); warte(1500)
    soll('Karten ohne Netz',len(wert(a.property('karten'))),5)
    gegeben=[]
    def gib(n):
        k=wert(a.property('karte'))
        f.tasten('Space'); f.tasten(str(n)); gegeben.append((int(k['id']),n)); warte(250); return int(k['id'])
    erste=gib(1); [gib(3) for _ in range(4)]
    warte(1500)
    n=len(wert(a.property('karten'))); soll('nach dem Durchgang kommen Lernkarten wieder',n>=3,True)
    f.tasten('Z'); warte(1500); gegeben.pop()
    soll('zurück: die letzte steht vorn',int(wert(a.property('karte'))['id']),vk['karten'][4]['id'])
    gib(3); warte(500)
    f.v.grabWindow().save('/tmp/ohne_netz_offline.png')
    while len(gegeben)<40 and wert(a.property('karte')): gib(3)
    warte(1500); f.v.grabWindow().save('/tmp/ohne_netz_fertig.png')
    soll('wartet',hol('/stand')[1]['wartet'],len(gegeben))
    t=time.time(); r=hol('/z/wort',wort='contentions',umfeld='this is one of the contentions of the book'); soll('Wort',(r[0],r[1]['wort'],time.time()-t<.5),(200,'contention',True))
    f.tasten('Escape'); warte(800); f.v.grabWindow().save('/tmp/ohne_netz_liste.png')
    s=wert(a.property('stapel'))[0]; soll('Liste ohne Netz',[s['neu'],s['lernen'],s['wiederholen']],[0,0,0])
    z=zentrale(); warte(4000)
    for _ in range(80):
        if hol('/stand')[1]['wartet']==0: break
        warte(1000)
    soll('nachgesendet',hol('/stand')[1]['wartet'],0)
    l,v=hol('/z/anki')[1],hol('/vorrat/anki')[1]; soll('Liste danach',v['stapel'],l['stapel'])
    r=hol('/z/wort',wort='contentions',umfeld='this is one of the contentions of the book')
    z.terminate(); z.wait(20)
    c=sammlung(d/'anki'); rl=[tuple(x) for x in c.db.all('select cid,ease from revlog where ease>0 order by id')]; c.close()
    soll('alle Antworten gezählt',rl,gegeben)
    soll('QML-Meldungen',zeigen.MELDUNGEN,[])
finally:
    bo.kill(); z.kill()
print('ALLES GUT' if ok else 'FEHLER', W); os._exit(0 if ok else 1)
