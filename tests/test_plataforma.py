"""Pruebas de NEBULA CLUB de punta a punta: levantan el servidor real con una base temporal y un Wompi y un Nequi simulados.
Ejecutar:  python3 -m unittest -v tests.test_plataforma      (no usan internet ni datos reales)"""
import hashlib, http.server, json, os, re, shutil, socket, sqlite3, subprocess, sys, tempfile, threading, time, unittest, urllib.error, urllib.parse, urllib.request
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TX={}; MAILS=[]; DOWN=[False]; EVENTS='test_events_secreto'; INTEGRITY='test_integrity_secreto'
NQ={'tx':{},'sent':[],'mode':'','calls':[],'reversed':[],'down':False}; HOOK='clave-de-avisos-de-nequi-2026'
def port():
 with socket.socket() as s: s.bind(('127.0.0.1',0)); return s.getsockname()[1]
class Fake(http.server.BaseHTTPRequestHandler):
 """Wompi y correo simulados."""
 def log_message(self,*a): pass
 def out(self,code,d):
  b=json.dumps(d).encode(); self.send_response(code); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
 def do_GET(self):
  if DOWN[0]: return self.out(503,{})
  u=urllib.parse.urlparse(self.path)
  if u.path.startswith('/yt/') and YT.get('fail'):
   bad=YT['fail'].pop(0)
   if bad=='corte': return self.connection.close()
   return self.out(*bad)
  if u.path=='/yt/search' and YT.get('quota'): YT['calls'].append('search'); return self.out(*YT['quota'])
  if u.path=='/yt/videos' and YT['on']:   # con fichas a la medida: lo que no está, no existe
   YT['calls'].append('videos'); return self.out(200,{'items':[YT['v'][v] for v in urllib.parse.parse_qs(u.query)['id'][0].split(',') if v in YT['v']]})
  if u.path=='/yt/search' and YT['on']: YT['calls'].append('search'); return self.out(200,{'items':[{'id':{'videoId':v},'snippet':YT['v'].get(v,{}).get('snippet',{})} for v in YT['s']]})
  if u.path=='/yt/videos':   # YouTube simulado: cualquier video existe y dura 200 segundos
   return self.out(200,{'items':[{'id':v,'snippet':{'title':'Tema '+v,'channelTitle':'Artista '+v[:3],'thumbnails':{}},'status':{'embeddable':True,'privacyStatus':'public','uploadStatus':'processed'},'contentDetails':{'duration':'PT3M20S'}} for v in urllib.parse.parse_qs(u.query)['id'][0].split(',')]})
  if u.path=='/yt/search': return self.out(200,{'items':[]})
  if u.path=='/transactions': ref=urllib.parse.parse_qs(u.query)['reference'][0]; return self.out(200,{'data':[t for t in TX.values() if t['reference']==ref]})
  t=TX.get(u.path.rsplit('/',1)[1]); self.out(200 if t else 404,{'data':t} if t else {'error':{}})
 def do_POST(self):
  raw=self.rfile.read(int(self.headers['Content-Length'])); path=urllib.parse.urlparse(self.path).path
  if path=='/nequi/oauth2/token': return self.out(200 if self.headers['Authorization']=='Basic '+__import__('base64').b64encode(b'cliente:secreto-nequi').decode() else 400,{'access_token':'tok','expires_in':'3600','token_type':'Bearer'})
  if path.startswith('/nequi/'): return self.nequi(path,json.loads(raw))
  MAILS.append(json.loads(raw)); self.out(201,{})
 def nequi(self,path,d):
  """Imita los contratos publicados por Nequi: mismos nombres, códigos y formato."""
  if NQ['down'] or self.headers['x-api-key']!='llave' or self.headers['Authorization']!='Bearer tok': return self.out(503 if NQ['down'] else 403,{})
  h=d['RequestMessage']['RequestHeader']; q=list(d['RequestMessage']['RequestBody']['any'].values())[0]; act=path.rsplit('-',1)[1]; NQ['calls'].append((act,h,q)); code,body='0',{}
  if act=='unregisteredpayment':
   if q['phoneNumber']=='3000000000': code='20-08A'
   else:
    tx='350-%s-9232-%s'%(q['phoneNumber'],h['MessageID']); NQ['tx'][tx]=['33',q['value']]; NQ['sent'].append((tx,q)); body={'unregisteredPaymentRS':{'transactionId':tx}}
    if NQ['mode']=='lento': return self.out(500,{})
  elif act=='getstatuspayment':
   st,value=NQ['tx'].get(q['codeQR'],('99','0'))
   if st.startswith('10-'): code=st
   else: body={'getStatusPaymentRS':{'status':st,'name':'Test','value':value}}
  elif act=='cancelunregisteredpayment':
   if NQ['tx'][q['transactionId']][0]=='33': NQ['tx'][q['transactionId']][0]='10-455'
   else: code='11-92L'
  elif act=='reversetransaction': NQ['reversed'].append(q); code='0' if NQ['mode']!='sinreverso' else '2-CCSB000079'
  self.out(200,{'ResponseMessage':{'ResponseHeader':{'Status':{'StatusCode':code,'StatusDesc':'X'},'MessageID':h['MessageID']},'ResponseBody':{'any':body}}})
YT={'on':False,'v':{},'s':[],'calls':[]}
MADE=[0]
class Person:
 """Un navegador con sus cookies."""
 def __init__(self): self.jar={}
 def __call__(self,path,d=None,host=None,raw=False):
  # El correo es obligatorio al crear cuentas: donde la prueba no trata de eso, se pone uno propio.
  if isinstance(d,dict) and 'email' not in d and (path.endswith(('/api/super/admin_create','/api/super/seller_create','/api/super/owner_create')) or path.endswith('/api/pos/user') and not d.get('id')): MADE[0]+=1; d={**d,'email':'cuenta%d@prueba.co'%MADE[0]}
  # La categoría es obligatoria al crear un producto: donde la prueba no trata de eso, se pone una.
  if isinstance(d,dict) and path.endswith('/api/pos/product') and 'category' not in d and not d.get('id') and not d.get('sin'): d={**d,'category':'Varios de prueba'}
  h={'Content-Type':'application/json','Cookie':'; '.join(k+'='+v for k,v in self.jar.items())}
  if host: h['Host']=host
  try: r=urllib.request.urlopen(urllib.request.Request(BASE+path,None if d is None else json.dumps(d).encode(),h),timeout=20)
  except urllib.error.HTTPError as e: r=e
  for c in r.headers.get_all('Set-Cookie') or []:
   k,v=c.split(';')[0].split('=',1)
   if v: self.jar[k]=v
   else: self.jar.pop(k,None)
  body=r.read(); self.headers=r.headers
  if raw: return r.status,body
  try: return r.status,json.loads(body)
  except ValueError: return r.status,body.decode('utf8','replace')
def start(extra=None):
 global SERVER
 SERVER=subprocess.Popen([sys.executable,'app.py'],cwd=ROOT,env={**ENV,**(extra or {})},stdout=LOG,stderr=LOG)
 for _ in range(100):
  try: return urllib.request.urlopen(BASE+'/salud',timeout=2)
  except Exception: time.sleep(.1)
 raise RuntimeError('el servidor no arrancó')
def stop(): SERVER.terminate(); SERVER.wait(10)
def AUTO(on):
 """En las pruebas los negocios nuevos nacen con domicilios autorizados y pagados; las del control lo apagan."""
 c=sqlite3.connect(DATA+'/plataforma.db',timeout=15); c.execute('DROP TRIGGER IF EXISTS prueba_autorizado')
 if on: c.execute("CREATE TRIGGER prueba_autorizado AFTER INSERT ON bars BEGIN INSERT OR REPLACE INTO courier_control(bar_id,authorized,pay,updated) VALUES(NEW.id,1,'pagado',0); END")
 c.commit(); c.close()
def setUpModule():
 global DATA,ENV,BASE,LOG,FAKE,SU
 DATA=tempfile.mkdtemp(); p=port(); f=port(); BASE='http://127.0.0.1:%d'%p; LOG=open(os.path.join(DATA,'log'),'w')
 FAKE=http.server.ThreadingHTTPServer(('127.0.0.1',f),Fake); threading.Thread(target=FAKE.serve_forever,daemon=True).start()
 ENV={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','DB_PATH':DATA+'/rockola.db','PORT':str(p),'ADMIN_PASSWORD':'admin-prueba-1','SUPERADMIN_PASSWORD':'super-prueba-123','YOUTUBE_API_KEY':os.environ.get('YT_PRUEBA',''),'COOKIE_SECURE':'0','WELCOME_CREDITS':'0','PUBLIC_URL':'https://prueba.example','COMMERCIAL_HOST':'nebula.example',
  'YOUTUBE_API_URL':'http://127.0.0.1:%d/yt'%f,'NEQUI_CLIENT_ID':'cliente','NEQUI_CLIENT_SECRET':'secreto-nequi','NEQUI_API_KEY':'llave','NEQUI_COMMERCE_CODE':'NIT_1','NEQUI_WEBHOOK_SECRET':HOOK,'NEQUI_ENV':'produccion','NEQUI_API_URL':'http://127.0.0.1:%d/nequi'%f,'NEQUI_AUTH_URL':'http://127.0.0.1:%d/nequi/oauth2/token'%f,'WOMPI_PUBLIC_KEY':'pub_test_x','WOMPI_PRIVATE_KEY':'prv_test_x','WOMPI_INTEGRITY_SECRET':INTEGRITY,'WOMPI_EVENTS_SECRET':EVENTS,'WOMPI_API_URL':'http://127.0.0.1:%d'%f,'BREVO_API_KEY':'','MAIL_FROM':'','MAIL_API_URL':'http://127.0.0.1:%d/mail'%f}
 start(); AUTO(True); SU=Person(); assert SU('/api/super/login',{'username':'superadmin','password':'super-prueba-123'})[0]==200
def tearDownModule(): stop(); FAKE.shutdown(); LOG.close(); shutil.rmtree(DATA,ignore_errors=True)
def platform(): c=sqlite3.connect(DATA+'/plataforma.db',timeout=10); c.row_factory=sqlite3.Row; return c
ADMIN_KEY,SUPER_KEY='admin-prueba-1','super-prueba-123'
def bar_db(i): c=sqlite3.connect(DATA+'/bares/%d/rockola.db'%i,timeout=10); c.row_factory=sqlite3.Row; return c
def sql(q,*a):
 c=platform()
 try:
  with c: return [dict(r) for r in c.execute(q,a)]
 finally: c.close()
def state(): return SU('/api/super/state')[1]
def sub(bar): return state()['subs'][str(bar)]
def pay(tx_id,ref,amount,status='APPROVED',currency='COP'): TX[tx_id]={'id':tx_id,'reference':ref,'amount_in_cents':amount*100,'currency':currency,'status':status}; return TX[tx_id]
def event(tx,secret=EVENTS,env='test',stamp=None):
 props=['transaction.id','transaction.status','transaction.amount_in_cents']; stamp=stamp or int(time.time()*1000); text='%s%s%s%s%s'%(tx['id'],tx['status'],tx['amount_in_cents'],stamp,secret)
 return Person()('/api/pagos/wompi',{'event':'transaction.updated','data':{'transaction':dict(tx)},'environment':env,'timestamp':stamp,'signature':{'properties':props,'checksum':hashlib.sha256(text.encode()).hexdigest()}})

class T(unittest.TestCase):
 maxDiff=None; bars={}
 def ok(self,r,code=200): self.assertEqual(r[0],code,r[1]); return r[1]
 # ---- incorporación ----
 def test_01_primer_bar_intacto(self):
  s=sub(1); self.assertTrue(s['exempt']); self.assertEqual(s['state'],'activa'); self.ok(Person()('/api/login',{'password':'admin-prueba-1'}))
  for p in ('/','/cliente','/admin','/tv','/pos','/parques','/bar/nebula','/super','/propietarios'): self.ok(Person()(p))
 def test_02_planes(self):
  self.assertEqual(state()['settings']['public_prices'],'0'); self.ok(SU('/api/super/settings_save',{'public_prices':True}))
  P={p['code']:p for p in state()['plans']}; self.assertEqual(set(P),{'basico','profesional','premium'}); self.assertFalse(any(p['active'] for p in P.values()))
  base=lambda c,**k:{'plan':P[c]['id'],**{x:P[c][x] for x in ('name','tagline','month_days','year_days','trial_days','discount','benefits','modules')},'active':True,**k}
  self.ok(SU('/api/super/plan_save',base('basico',monthly=0,yearly=0)),400)   # no se publica sin precio
  self.ok(SU('/api/super/plan_save',base('basico',monthly=60000,yearly=600000,trial_days=15)))
  self.ok(SU('/api/super/plan_save',base('profesional',monthly=120000,yearly=1200000,trial_days=0)))
  self.ok(SU('/api/super/plan_save',base('premium',monthly=200000,yearly=2000000,discount=10)))
  T.P={p['code']:p for p in state()['plans']}; self.assertEqual(T.P['premium']['price']['mensual'],180000)
  self.ok(Person()('/api/super/plan_save',{'name':'x'}),401)
 def test_03_incorporar_tres_bares(self):
  for i,(name,plan) in enumerate((('Bar Uno','basico'),('Bar Dos','profesional'),('Bar Tres','premium')),1):
   r=self.ok(SU('/api/super/onboard',{'name':name,'plan':T.P[plan]['id'],'cycle':'mensual','owner_name':'Dueño '+str(i),'owner_email':'dueno%d@x.co'%i}))
   self.assertFalse(r['sent']); token=r['link'].split('#activar=')[1]; o=Person()
   self.assertNotIn(token,json.dumps(sql('SELECT token FROM owner_tokens')))   # solo se guarda la huella
   got=self.ok(o('/api/owner/reset',{'token':token,'password':'clave-dueno-%d'%i,'invite':True})); self.assertEqual(got['username'],r['username'])
   self.ok(o('/api/owner/reset',{'token':token,'password':'otra-clave-123','invite':True}),410)   # un solo uso
   self.ok(o('/api/owner/login',{'login':r['username'],'password':'clave-dueno-%d'%i})); T.bars[i]={'id':r['bar'],'slug':r['slug'],'owner':o,'user':r['username'],'base':'/bar/'+r['slug']}
  self.assertEqual([sub(T.bars[i]['id'])['state'] for i in (1,2,3)],['prueba','pendiente','pendiente'])
  n=len(state()['bars']); self.ok(SU('/api/super/onboard',{'name':'Repetido','plan':T.P['basico']['id'],'owner_name':'Otro Dueño','owner_email':'dueno1@x.co'}),409); self.assertEqual(len(state()['bars']),n)   # no deja bares a medias
 # ---- aislamiento ----
 def test_04_datos_separados(self):
  for i in (1,2,3):
   b=T.bars[i]; o=b['owner']; B=b['base']; c=b['client']=Person()
   self.ok(c(B+'/api/access',{'phone':'300000000%d'%i,'name':'Cliente %d'%i,'mesa':str(i)})); self.ok(c(B+'/api/state')); self.ok(o(B+'/api/credits',{'phone':'57300000000%d'%i,'amount':i*10}))
   db=sqlite3.connect(DATA+'/bares/%d/rockola.db'%b['id'])
   with db: db.execute("INSERT INTO requests(video,title,thumb,mesa,status,created,seconds,artist) VALUES(?,?,'',?,'queued',?,200,'x')",('video%06d'%i,'Canción %d'%i,str(i),int(time.time())))
   db.close()
  for i in (1,2,3):
   b=T.bars[i]; o=b['owner']; B=b['base']; items=self.ok(o(B+'/api/admin/clients'))['items']; self.assertEqual([(x['name'],x['credits']) for x in items],[('Cliente %d'%i,i*10)])
   tv=self.ok(Person()(B+'/api/tv/state')); self.assertEqual(tv['current']['title'],'Canción %d'%i); self.assertEqual(tv['queue'],[]); self.assertNotIn('Cliente',json.dumps(tv,ensure_ascii=False))
   self.assertEqual(self.ok(o('/api/owner/state'))['summary']['clients'],{'total':1,'online':1,'credits':i*10})
 def test_05_pos_separado(self):
  for i in (2,3):
   b=T.bars[i]; o=b['owner']; B=b['base']; self.ok(o(B+'/api/pos/product',{'name':'Producto %d'%i,'price':i*1000,'track':False})); self.ok(o(B+'/api/pos/cash_open',{'base':0}))
  for i in (2,3): b=T.bars[i]; self.assertEqual([p['name'] for p in self.ok(b['owner'](b['base']+'/api/pos/products'))['items']],['Producto %d'%i])
  b=T.bars[2]; pid=self.ok(b['owner'](b['base']+'/api/pos/products'))['items'][0]['id']
  r=b['owner'](b['base']+'/api/pos/sale',{'items':[{'product':pid,'id':pid,'qty':2}],'method':'Efectivo'})
  db=sqlite3.connect(DATA+'/bares/%d/rockola.db'%b['id']); mine=db.execute('SELECT COUNT(*) FROM pos_sales').fetchone()[0]; db.close(); db=sqlite3.connect(DATA+'/bares/%d/rockola.db'%T.bars[3]['id']); other=db.execute('SELECT COUNT(*) FROM pos_sales').fetchone()[0]; db.close()
  self.assertEqual((r[0],mine,other),(200,1,0),r)
 def test_05b_ventas_numericas(self):
  A,B=T.bars[2],T.bars[3]; a,b=A['owner'],B['owner']; pa,pb=A['base']+'/api/pos/',B['base']+'/api/pos/'
  before=self.ok(a(pa+'sales?period=dia')); other=self.ok(b(pb+'sales?period=dia'))['total']
  # Empleados con su propia clave.
  self.ok(a(pa+'user',{'name':'Caro Caja','username':'caro','role':'cajero','password':'caja-2026'})); self.ok(a(pa+'user',{'name':'Memo Mesero','username':'memo','role':'mesero','password':'mesero-2026'})); self.ok(a(pa+'user',{'name':'Jefa Barra','username':'jefa','role':'administrador','password':'mando-2026'}))
  c=Person(); m=Person(); self.ok(c(pa+'login',{'username':'caro','password':'caja-2026'})); self.ok(m(pa+'login',{'username':'memo','password':'mesero-2026'}))
  # Valores no permitidos.
  for bad in (0,-5000,'5000',5000.5,None,True,100000001): self.assertEqual(c(pa+'quick',{'amount':bad})[0],400,bad)
  self.assertEqual(c(pa+'quick',{'amount':5000,'method':'Trueque'})[0],400)
  # Ventas consecutivas y sin productos.
  one=self.ok(c(pa+'quick',{'amount':25000,'key':'k1'}))
  s=one['sale']; self.assertEqual((s['total'],s['status'],s['closed_by'],s['bar'],s['payments'][0]['method']),(25000,'paid','Caro Caja',A['id'],'Efectivo')); self.assertLess(abs(s['paid_at']-time.time()),10)
  self.assertEqual(self.ok(c(pa+'quick',{'amount':25000,'key':'k1'}))['sale']['id'],s['id'])   # repetir la misma no duplica
  two=self.ok(c(pa+'quick',{'amount':100000,'method':'Transferencia'})); self.assertEqual(two['day'],{'count':before['count']+2,'total':before['total']+125000})
  mine=self.ok(m(pa+'quick',{'amount':5000})); self.assertEqual(mine['day'],{'count':1,'total':5000})
  # Consulta por período; el mesero solo ve las suyas.
  for p in ('dia','semana','mes'): self.assertEqual(self.ok(c(pa+'sales?period='+p))['total'],before['total']+130000,p)
  r=self.ok(m(pa+'sales?period=dia')); self.assertEqual((r['total'],len(r['items']),r['own']),(5000,1,True)); self.assertEqual(m(pa+'sales')[0],403); self.assertEqual(c(pa+'sales?period=siglo')[0],400)
  cash=self.ok(a(pa+'cash'))['open']['methods']; self.assertEqual(cash['Transferencia'],100000)
  self.assertEqual(self.ok(a(pa+'report?from=&to='))['free'],130000)
  # Anular exige al administrador.
  v={'sale':s['id'],'reason':'valor equivocado'}
  self.assertEqual(c(pa+'void',v)[0],403); self.assertEqual(c(pa+'void',{**v,'admin_password':'caja-2026'})[0],403); self.assertEqual(m(pa+'void',{**v,'admin_password':'mando-2026'})[0],403)
  self.assertEqual(self.ok(c(pa+'sales?period=dia'))['total'],before['total']+130000)
  self.ok(c(pa+'void',{**v,'admin_password':'mando-2026'})); self.assertEqual(c(pa+'void',{**v,'admin_password':'mando-2026'})[0],409)
  gone=next(x for x in self.ok(c(pa+'sales?period=dia'))['items'] if x['id']==s['id']); self.assertEqual((gone['status'],gone['closed_by'],gone['voided_by'],gone['void_reason']),('void','Caro Caja','Jefa Barra','valor equivocado'))
  self.assertEqual(self.ok(c(pa+'sales?period=dia'))['total'],before['total']+105000)
  self.ok(m(pa+'void',{'sale':mine['sale']['id'],'reason':'cliente se fue','admin_password':'clave-dueno-2'}))   # también vale la clave del propietario
  self.ok(a(pa+'void',{'sale':two['sale']['id'],'reason':'prueba terminada'})); self.assertEqual(self.ok(a(pa+'sales?period=dia'))['total'],before['total'])
  # La clave no se puede adivinar probando.
  x=self.ok(c(pa+'quick',{'amount':1000}))['sale']['id']; codes=[c(pa+'void',{'sale':x,'reason':'intento','admin_password':'mala%d'%i})[0] for i in range(6)]; self.assertEqual(codes[-1],429,codes)
  # Otro bar: no cambia nada, su sesión no sirve y no ve estas ventas.
  self.assertEqual(self.ok(b(pb+'sales?period=mes'))['total'],other)
  for who in (c,m): self.assertEqual(who(pb+'sales?period=dia')[0],401); self.assertEqual(who(pb+'quick',{'amount':5000})[0],401)
  self.assertNotEqual(b(pa+'sales?period=dia')[0],200); self.assertNotEqual(b(pa+'void',{'sale':x,'reason':'intruso'})[0],200)
  self.assertEqual(Person()(pa+'quick',{'amount':5000})[0],401); self.assertEqual(Person()(pb+'login',{'username':'caro','password':'caja-2026'})[0],403)
  # Supervisión central.
  bars={q['id']:q['stats']['sold'] for q in state()['bars']}; self.assertEqual(bars[A['id']]['dia']['total'],before['total']+1000); self.assertEqual(bars[B['id']]['dia']['total'],other)
  r=self.ok(SU('/api/super/sales?bar=%d&period=semana'%A['id'])); self.assertEqual((r['bar'],r['total']),('Bar %s'%r['bar'][4:],before['total']+1000)); self.assertEqual(SU('/api/super/sales?bar=%d&period=x'%A['id'])[0],404)
  for who in (a,c,Person()): self.assertEqual(who('/api/super/sales?bar=%d'%B['id'])[0],401)
  # Sin caja abierta no se registra.
  box=self.ok(a(pa+'cash'))['open']; self.ok(a(pa+'cash_close',{'counted':box['expected']})); self.assertEqual(c(pa+'quick',{'amount':5000})[0],409); self.ok(a(pa+'cash_open',{'base':0}))
  db=sqlite3.connect(DATA+'/bares/%d/rockola.db'%A['id']); self.assertEqual(db.execute('SELECT COUNT(*) FROM pos_items WHERE product=0').fetchone()[0],4); db.close()
 def test_05c_mesas_y_barras(self):
  A,B=T.bars[2],T.bars[3]; a,b=A['owner'],B['owner']; pa,pb=A['base']+'/api/pos/',B['base']+'/api/pos/'
  acc=lambda who=a,p=pa: self.ok(who(p+'accounts')); at=lambda k: next(x for x in acc()['places'] if x['key']==k); of=lambda k: [x for x in acc()['accounts'] if x['mesa']==k and (x['items'] or x['paid'])]
  # Cada bar nace con 20 mesas y 10 barras, también el primero.
  for who,p in ((a,pa),(b,pb)):
   P=acc(who,p)['places']; self.assertEqual([x['name'] for x in P if x['kind']=='mesa'],['Mesa %d'%i for i in range(1,21)]); self.assertEqual([x['name'] for x in P if x['kind']=='barra'],['Barra %d'%i for i in range(1,11)])
  self.assertEqual({x['state'] for x in acc()['places']},{'libre'})
  c=Person(); m=Person(); self.ok(c(pa+'login',{'username':'caro','password':'caja-2026'})); self.ok(m(pa+'login',{'username':'memo','password':'mesero-2026'}))
  day=self.ok(a(pa+'sales?period=dia'))['total']
  # Cargar desde la calculadora, con y sin concepto.
  r=self.ok(m(pa+'charge',{'place':'5','amount':25000,'concept':'Media de ron','key':'z1'})); self.assertEqual((r['place'],r['balance']),('Mesa 5',25000))
  self.assertEqual(self.ok(m(pa+'charge',{'place':'5','amount':25000,'concept':'Media de ron','key':'z1'}))['balance'],25000)   # repetir no duplica
  self.assertEqual(self.ok(c(pa+'charge',{'place':'Mesa 05','amount':10000}))['balance'],35000); self.assertEqual(self.ok(c(pa+'charge',{'place':'barra3','amount':8000}))['place'],'Barra 3')
  for bad in ({'place':'21','amount':5000},{'place':'barra 11','amount':5000},{'place':'','amount':5000}): self.assertEqual(c(pa+'charge',bad)[0],404,bad)
  for bad in (0,-1,'5000',1.5,None): self.assertEqual(c(pa+'charge',{'place':'5','amount':bad})[0],400,bad)
  x=of('5')[0]; self.assertEqual([(i['name'],i['price'],i['actor']) for i in x['items']],[('Media de ron',25000,'Memo Mesero'),('Venta por valor',10000,'Caro Caja')]); self.assertTrue(all(abs(i['created']-time.time())<30 for i in x['items'])); self.assertEqual((x['place'],x['balance']),('Mesa 5',35000))
  self.assertEqual((at('5')['state'],at('5')['balance'],at('barra 3')['state'],at('barra 3')['balance'],at('6')['state']),('ocupada',35000,'ocupada',8000,'libre'))
  self.assertEqual(self.ok(a(pa+'sales?period=dia'))['total'],day)   # lo que está en cuentas no es venta hasta cobrarlo
  # Por cobrar: marcado por el personal, y vuelve a ocupada si se agrega algo.
  self.ok(m(pa+'bill_ask',{'sale':x['id'],'on':True})); self.assertEqual(at('5')['state'],'cobrar'); self.ok(m(pa+'charge',{'place':'5','amount':5000})); self.assertEqual(at('5')['state'],'ocupada')
  # Corregir y eliminar exigen autorización.
  item=of('5')[0]['items'][2]['id']; f={'item':item,'amount':6000,'reason':'valor errado'}
  self.assertEqual(m(pa+'fix',f)[0],403); self.assertEqual(m(pa+'fix',{**f,'admin_password':'mesero-2026'})[0],403); self.ok(m(pa+'fix',{**f,'concept':'Agua','admin_password':'mando-2026'})); self.assertEqual(at('5')['balance'],41000)
  self.assertEqual(m(pa+'remove',{'item':item,'reason':'no lo pidieron'})[0],403); self.ok(m(pa+'remove',{'item':item,'reason':'no lo pidieron','admin_password':'mando-2026'})); self.assertEqual(at('5')['balance'],35000)
  self.assertEqual(m(pa+'void',{'sale':x['id'],'reason':'se fueron'})[0],403)
  # Trasladar la cuenta: mesa a mesa, mesa a barra y con destino ocupado.
  self.assertEqual(self.ok(m(pa+'move',{'sale':x['id'],'to':'8'}))['place'],'Mesa 8'); self.assertEqual((at('5')['state'],at('8')['balance']),('libre',35000))
  self.assertEqual(m(pa+'move',{'sale':x['id'],'to':'barra 3'})[0],409); self.assertEqual(m(pa+'move',{'sale':x['id'],'to':'8'})[0],400); self.assertEqual(m(pa+'move',{'sale':x['id'],'to':'99'})[0],404)
  bar=of('barra 3')[0]['id']; self.ok(m(pa+'move',{'sale':bar,'to':'barra 7'})); self.assertEqual((at('barra 3')['state'],at('barra 7')['balance']),('libre',8000))
  # Pasar solo unos consumos de una barra a otra.
  self.ok(m(pa+'charge',{'place':'barra 7','amount':3000,'concept':'Gaseosa'})); it=of('barra 7')[0]; self.ok(m(pa+'split',{'sale':it['id'],'to':'barra 9','items':[{'item':it['items'][1]['id'],'qty':1}]}))
  self.assertEqual((at('barra 7')['balance'],at('barra 9')['balance'],of('barra 9')[0]['items'][0]['name']),(8000,3000,'Gaseosa'))
  # Unificar, conservando lo pagado y el descuento.
  self.ok(c(pa+'pay',{'sale':it['id'],'method':'Efectivo','amount':2000})); self.assertEqual((at('barra 7')['state'],at('barra 7')['balance']),('cobrar',6000)); self.ok(a(pa+'discount',{'sale':x['id'],'value':5000}))
  self.ok(m(pa+'move',{'sale':it['id'],'to':'8','merge':True})); u=of('8')[0]; self.assertEqual((u['subtotal'],u['discount'],u['paid'],u['balance'],len(u['items'])),(43000,5000,2000,36000,3)); self.assertEqual(at('barra 7')['state'],'libre')
  self.ok(m(pa+'merge',{'sale':of('barra 9')[0]['id'],'into':u['id']})); self.assertEqual(at('8')['balance'],39000); self.assertEqual(m(pa+'merge',{'sale':it['id'],'into':u['id']})[0],409); self.assertEqual(a(pa+'void',{'sale':it['id'],'reason':'ya unida'})[0],409)
  # Cobrar: registra pago, hora y empleado, cierra y deja libre.
  self.assertEqual(m(pa+'pay',{'sale':u['id'],'method':'Efectivo','amount':39000})[0],403); self.assertEqual(c(pa+'pay',{'sale':u['id'],'method':'Efectivo','amount':39001})[0],400)
  self.assertTrue(self.ok(c(pa+'pay',{'sale':u['id'],'method':'Tarjeta','amount':39000}))['closed']); self.assertEqual((at('8')['state'],of('8')),('libre',[]))
  done=self.ok(c(pa+'sales?period=dia&place=8')); self.assertEqual((done['total'],done['count'],done['items'][0]['closed_by'],done['items'][0]['place']),(41000,1,'Caro Caja','Mesa 8')); self.assertLess(abs(done['items'][0]['paid_at']-time.time()),30)
  self.assertEqual(self.ok(c(pa+'sales?period=dia&place=barras'))['count'],0); self.assertEqual(self.ok(a(pa+'sales?period=dia'))['total'],day+41000)
  # El cliente pide la cuenta: la mesa queda por cobrar y al pagar la solicitud se atiende.
  k=A['client']; self.ok(m(pa+'charge',{'place':'2','amount':12000})); self.assertEqual(at('2')['clients'],1); self.ok(k(A['base']+'/api/service',{'kind':'cuenta'})); self.assertEqual(at('2')['state'],'cobrar')
  self.ok(c(pa+'pay',{'sale':of('2')[0]['id'],'method':'Efectivo','amount':12000})); self.assertEqual(at('2')['state'],'libre')
  db=sqlite3.connect(DATA+'/bares/%d/rockola.db'%A['id']); self.assertEqual(db.execute("SELECT status FROM services WHERE kind='cuenta' ORDER BY id DESC").fetchone()[0],'served'); self.assertEqual(db.execute("SELECT COUNT(*) FROM pos_items i LEFT JOIN pos_sales s ON s.id=i.sale WHERE s.id IS NULL").fetchone()[0],0); db.close()
  # El otro bar sigue vacío y nadie cruza.
  self.assertEqual({x['state'] for x in acc(b,pb)['places']},{'libre'}); self.ok(m(pa+'charge',{'place':'20','amount':7000})); s20=of('20')[0]['id']
  for act,d in (('charge',{'place':'1','amount':5000}),('move',{'sale':s20,'to':'1'}),('merge',{'sale':s20,'into':s20}),('fix',{'item':1,'amount':1,'reason':'xxx'}),('bill_ask',{'sale':s20,'on':True})):
   self.assertEqual(c(pb+act,d)[0],401,act); self.assertNotEqual(b(pa+act,d)[0],200,act)
  self.assertEqual(c(pb+'accounts')[0],401); self.assertEqual(at('20')['balance'],7000); self.assertEqual({x['state'] for x in acc(b,pb)['places']},{'libre'})
  # Supervisión central.
  st={q['id']:q['stats']['open'] for q in state()['bars']}; self.assertEqual((st[A['id']],st[B['id']]),({'count':1,'total':7000},{'count':0,'total':0}))
  self.assertEqual([(x['name'],x['balance']) for x in self.ok(SU('/api/super/sales?bar=%d&period=dia'%A['id']))['open']],[('Mesa 20',7000)])
  self.ok(a(pa+'void',{'sale':s20,'reason':'prueba terminada'})); self.assertEqual(at('20')['state'],'libre')
 def test_05d_codigos_e_inventario(self):
  import base64
  A,B=T.bars[2],T.bars[3]; a,b=A['owner'],B['owner']; pa,pb=A['base']+'/api/pos/',B['base']+'/api/pos/'
  c=Person(); m=Person(); self.ok(c(pa+'login',{'username':'caro','password':'caja-2026'})); self.ok(m(pa+'login',{'username':'memo','password':'mesero-2026'}))
  look=lambda code,who=a,p=pa: self.ok(who(p+'code?code='+urllib.parse.quote(code))); left=lambda pid: next(x for x in self.ok(a(pa+'products'))['items'] if x['id']==pid)['stock']
  code='7702004003508'; img='data:image/jpeg;base64,'+base64.b64encode(b'\xff\xd8\xff'+b'x'*30000).decode()
  # Código nuevo: no existe, se crea con foto y cantidad inicial.
  self.assertEqual(look(code),{'code':code,'product':None})
  r=self.ok(a(pa+'product',{'name':'Cerveza lata','category':'Cervezas','price':6000,'cost':3500,'stock':10,'minimum':3,'code':code,'photo':img})); pid=r['id']; p=look(code)['product']; self.assertEqual((p['id'],p['stock'],p['price'],r['code']),(pid,10,6000,code)); self.assertTrue(p['photo'])
  self.assertEqual(a(pa+'photo?id=%d'%pid,raw=True)[1][:3],b'\xff\xd8\xff'); self.assertEqual(Person()(pa+'photo?id=%d'%pid)[0],404); self.assertNotIn('cost',look(code,c)['product'])
  # Códigos repetidos, mal escritos y equivalentes.
  self.assertEqual(a(pa+'product',{'name':'Otra','price':1,'code':code})[0],409); self.assertEqual(a(pa+'product',{'name':'Otra','price':1,'code':'7702004003509'})[0],400); self.assertEqual(a(pa+'product',{'name':'Otra','price':1,'code':'<b>'})[0],400)
  self.ok(a(pa+'product',{'name':'Gaseosa importada','price':5000,'track':False,'code':'036000291452'})); self.assertEqual(look('0036000291452')['product']['name'],'Gaseosa importada')
  self.assertNotIn('Otra',[x['name'] for x in self.ok(a(pa+'products'))['items']])   # el intento fallido no dejó nada a medias
  self.assertEqual(a(pa+'product',{'name':'Foto rara','price':1,'photo':'data:image/svg+xml;base64,PHN2Zz4='})[0],400); self.assertEqual(m(pa+'product',{'name':'Sin permiso','price':1})[0],403)
  # Código interno único y válido.
  x=self.ok(a(pa+'product',{'name':'Shot de la casa','price':9000,'track':False,'auto_code':True})); y=self.ok(a(pa+'product',{'name':'Picada','price':30000,'track':False,'code':'','auto_code':True})); self.assertNotEqual(x['code'],y['code']); self.assertRegex(x['code'],r'^20\d{11}$'); self.assertEqual(look(x['code'])['product']['name'],'Shot de la casa')
  # Entrada de unidades: suma una sola vez y queda en el historial.
  self.assertEqual(self.ok(a(pa+'receive',{'product':pid,'qty':24,'cost':3600,'key':'e1'}))['stock'],34); self.assertEqual(self.ok(a(pa+'receive',{'product':pid,'qty':24,'cost':3600,'key':'e1'}))['stock'],34); self.assertEqual(left(pid),34)
  for bad in (0,-5,'3',1.5,None): self.assertEqual(a(pa+'receive',{'product':pid,'qty':bad})[0],400,bad)
  self.assertEqual(m(pa+'receive',{'product':pid,'qty':5})[0],403); self.assertEqual(look(code)['product']['cost'],3600)
  # Cobro directo: descuenta una vez aunque se repita; precio cambiado o sin existencias no registra nada.
  sale={'items':[{'product':pid,'qty':30}],'method':'Efectivo','expected':180000,'key':'v1'}; r=self.ok(c(pa+'sale',sale)); self.assertEqual(self.ok(c(pa+'sale',sale))['sale'],r['sale']); self.assertEqual(left(pid),4); self.assertEqual(r['low'],[])
  n=self.ok(c(pa+'sales?period=dia'))['count']; self.assertEqual(c(pa+'sale',{'items':[{'product':pid,'qty':1}],'method':'Efectivo','expected':5500})[0],409); self.assertEqual(c(pa+'sale',{'items':[{'product':pid,'qty':5}],'method':'Efectivo'})[0],409); self.assertEqual((left(pid),self.ok(c(pa+'sales?period=dia'))['count']),(4,n))
  # A mesa y a barra, sobre una cuenta ya abierta; avisa cuando queda poco.
  self.ok(m(pa+'charge',{'place':'14','amount':1000})); q=self.ok(m(pa+'add',{'mesa':'14','items':[{'product':pid,'qty':1}],'expected':6000,'key':'m1'})); self.assertEqual((q['place'],q['balance'],q['low']),('Mesa 14',7000,[{'name':'Cerveza lata','stock':3,'minimum':3}])); self.ok(m(pa+'add',{'mesa':'14','items':[{'product':pid,'qty':1}],'expected':6000,'key':'m1'})); self.assertEqual(left(pid),3)
  w=self.ok(m(pa+'add',{'mesa':'barra 4','items':[{'product':pid,'qty':2}]})); self.assertEqual((w['place'],left(pid)),('Barra 4',1)); self.assertEqual(self.ok(a(pa+'me'))['low'],1)
  self.assertTrue(self.ok(c(pa+'pay',{'sale':q['sale'],'method':'Efectivo','amount':7000}))['closed']); self.assertEqual(left(pid),1)   # cobrar no vuelve a descontar
  # Anular devuelve existencias, una sola vez.
  self.ok(a(pa+'void',{'sale':r['sale'],'reason':'prueba terminada'})); self.assertEqual(a(pa+'void',{'sale':r['sale'],'reason':'prueba terminada'})[0],409); self.assertEqual(left(pid),31); self.ok(a(pa+'void',{'sale':w['sale'],'reason':'prueba terminada'})); self.assertEqual(left(pid),33)
  moves=[(x['delta'],x['reason']) for x in self.ok(a(pa+'inventory?product=%d'%pid))['moves']][::-1]; self.assertEqual(moves,[(10,'inventario inicial'),(24,'entrada de mercancía'),(-30,'venta'),(-1,'cuenta abierta'),(-2,'cuenta abierta'),(30,'anulación'),(2,'anulación')]); self.assertEqual(sum(x[0] for x in moves),33)
  # Dos cajas venden a la vez las últimas unidades: nunca queda en negativo.
  self.ok(a(pa+'stock',{'product':pid,'delta':-30,'reason':'conteo'})); got=[]; ts=[threading.Thread(target=lambda:got.append(c(pa+'sale',{'items':[{'product':pid,'qty':1}],'method':'Efectivo'})[0])) for _ in range(8)]; [x.start() for x in ts]; [x.join() for x in ts]; self.assertEqual((sorted(got),left(pid)),([200]*3+[409]*5,0))
  # El otro bar: mismo código, producto, precio y existencias propios.
  self.assertEqual(look(code,b,pb)['product'],None); z=self.ok(b(pb+'product',{'name':'Lata tres','price':8000,'stock':5,'code':code})); self.assertEqual(look(code,b,pb)['product']['price'],8000); self.assertEqual(look(code)['product']['price'],6000)
  self.assertEqual((left(pid),[x['name'] for x in self.ok(b(pb+'inventory'))['items']]),(0,['Lata tres'])); self.assertEqual({x['name'] for x in self.ok(b(pb+'inventory'))['moves']},{'Lata tres'})
  for path in ('code?code='+code,'products','inventory'): self.assertEqual(c(pb+path)[0],401,path); self.assertNotEqual(b(pa+path)[0],200,path)
  for act,d in (('receive',{'product':z['id'],'qty':5}),('product',{'name':'Intruso','price':1}),('sale',{'items':[{'product':z['id'],'qty':1}],'method':'Efectivo'})): self.assertEqual(c(pb+act,d)[0],401,act); self.assertNotEqual(b(pa+act,d)[0],200,act)
  self.assertNotEqual(b(pa+'photo?id=%d'%pid,raw=True)[0],200); self.assertEqual(self.ok(b(pb+'products'))['items'][0]['stock'],5)
  # Un envío grande solo se acepta al guardar un producto con sesión.
  self.assertEqual(Person()(pa+'product',{'name':'x','photo':img})[0],400); self.assertEqual(c(pa+'sale',{'items':[],'x':'y'*20000})[0],400)
 def test_05e_cantidades_y_existencias(self):
  A,B=T.bars[2],T.bars[3]; a,b=A['owner'],B['owner']; pa,pb=A['base']+'/api/pos/',B['base']+'/api/pos/'; c=Person(); m=Person(); k=Person()
  self.ok(a(pa+'user',{'name':'Tina Turno','username':'tina','role':'cajero','password':'turno-2026'})); self.ok(c(pa+'login',{'username':'tina','password':'turno-2026'})); self.ok(m(pa+'login',{'username':'memo','password':'mesero-2026'})); self.ok(a(pa+'user',{'name':'Pepa Pedidos','username':'pepa','role':'atencion','password':'pedidos-2026'})); self.ok(k(pa+'login',{'username':'pepa','password':'pedidos-2026'}))
  new=lambda n,price,stock:self.ok(a(pa+'product',{'name':n,'price':price,'cost':1000,'stock':stock,'auto_code':True}))['id']; ron,agua=new('Botella ron',50000,20),new('Agua fría',3000,10); left=lambda p:next(x for x in self.ok(a(pa+'products'))['items'] if x['id']==p)['stock']
  acc=lambda key:[x for x in self.ok(a(pa+'accounts'))['accounts'] if x['mesa']==key and x['items']][0]; it=lambda *v:[{'product':p,'qty':q} for p,q in v]
  # 12 unidades de una lectura: precio, total e inventario exactos, y un solo renglón aunque el producto venga dos veces.
  r=self.ok(c(pa+'sale',{'items':it((ron,12),(agua,2),(ron,1)),'method':'Efectivo','expected':13*50000+6000})); s=self.ok(a(pa+'sale?id=%d'%r['sale'])); self.assertEqual([(x['name'],x['qty'],x['price']) for x in s['items']],[('Botella ron',13,50000),('Agua fría',2,3000)]); self.assertEqual((s['total'],s['balance'],left(ron),left(agua)),(656000,0,7,8))
  # Mesa y barra: el mismo producto se suma en su renglón; el de otro empleado queda aparte.
  for key in ('17','barra 8'):
   self.ok(m(pa+'add',{'mesa':key,'items':it((agua,1)),'expected':3000})); self.ok(m(pa+'add',{'mesa':key,'items':it((agua,2)),'expected':6000})); x=acc(key); self.assertEqual([(i['qty'],i['actor']) for i in x['items']],[(3,'Memo Mesero')]); self.assertEqual(x['balance'],9000)
  self.assertEqual(left(agua),2); self.ok(a(pa+'add',{'mesa':'17','items':it((agua,1))})); self.assertEqual(len(acc('17')['items']),2); self.assertEqual((acc('17')['balance'],left(agua)),(12000,1))
  # Sin existencias: ni el cajero ni un permiso inventado; con la clave del administrador, solo ese producto.
  sale={'items':it((agua,4)),'method':'Efectivo','expected':12000}
  for extra in ({},{'force':True},{'over':[agua]},{'over':[agua],'grant':'inventado'}): self.assertEqual(c(pa+'sale',{**sale,**extra})[0],409,extra)
  self.assertEqual(c(pa+'over',{'products':[agua]})[0],403); self.assertEqual(c(pa+'over',{'products':[agua],'admin_password':'mala'})[0],403); self.assertEqual(Person()(pa+'over',{'products':[agua],'admin_password':'mando-2026'})[0],401); self.assertEqual(left(agua),1)
  g=self.ok(c(pa+'over',{'products':[agua],'admin_password':'mando-2026'}))['grant']; self.assertEqual(m(pa+'add',{'mesa':'17','items':it((agua,4)),'over':[agua],'grant':g})[0],409)   # no sirve para otro empleado
  self.assertEqual(c(pa+'sale',{'items':it((ron,8)),'method':'Efectivo','over':[ron],'grant':g})[0],409); self.assertEqual(left(ron),7)   # ni para otro producto
  self.ok(c(pa+'sale',{**sale,'over':[agua],'grant':g})); self.assertEqual(left(agua),-3); self.assertTrue(any(x['action']=='Autorizó vender sin existencias' and 'Jefa Barra' in x['detail'] for x in self.ok(a(pa+'log'))['items'])); self.ok(a(pa+'stock',{'product':agua,'delta':13,'reason':'conteo'}))
  for bad in (0,-1,1.5,'3',1000,None): self.assertEqual(c(pa+'sale',{'items':it((ron,bad)),'method':'Efectivo'})[0],400,bad)
  # Pedido pendiente: se corrige sin tocar inventario, conserva el precio acordado y descuenta una vez al confirmarlo.
  db=sqlite3.connect(DATA+'/bares/%d/rockola.db'%A['id'])
  with db: oid=db.execute("INSERT INTO orders(mesa,items,status,origin,phone,created) VALUES('18',?,'pending','carta','',?)",(json.dumps([{'name':'Agua fría','qty':2,'product':agua,'price':2500},{'name':'Hielo de la casa','qty':1}]),int(time.time()))).lastrowid
  db.close(); o=lambda:next(x for x in self.ok(k(pa+'orders'))['items'] if x['id']==oid); was=o()['items']; e={'order':oid,'was':was,'items':it((agua,5),(ron,2)),'expected':5*2500+100000}
  self.assertEqual(k(pa+'order_edit',{**e,'expected':1})[0],409); self.assertEqual(k(pa+'order_edit',{**e,'items':it((ron,99)),'expected':99*50000})[0],409); self.ok(k(pa+'order_edit',e)); self.assertEqual((left(agua),left(ron)),(10,7))
  self.assertEqual([(x['name'],x['qty'],x.get('price')) for x in o()['items']],[('Hielo de la casa',1,None),('Agua fría',5,2500),('Botella ron',2,50000)]); self.assertEqual(o()['total'],112500); self.assertEqual(k(pa+'order_edit',e)[0],409)   # otra persona lo cambió antes
  self.ok(k(pa+'order',{'id':oid,'state':'preparing'})); self.assertEqual((left(agua),left(ron),acc('18')['balance']),(5,5,112500)); self.assertEqual(k(pa+'order_edit',{**e,'was':o()['items']})[0],409); self.ok(k(pa+'order',{'id':oid,'state':'delivered'})); self.assertEqual((left(agua),left(ron)),(5,5))
  # El otro bar no ve ni toca nada.
  self.assertNotEqual(b(pa+'order_edit',e)[0],200); self.assertEqual(c(pb+'over',{'products':[1],'admin_password':'mando-2026'})[0],401); self.assertEqual(b(pb+'order_edit',{'order':oid,'was':[],'items':[]})[0],404)
  for key in ('17','18','barra 8'): self.ok(a(pa+'void',{'sale':acc(key)['id'],'reason':'prueba terminada'}))
  self.assertEqual((left(agua),left(ron)),(5+3+1+3+5,7))
 def test_05f_cuentas_pendientes_y_cobro(self):
  A,B=T.bars[2],T.bars[3]; a,b=A['owner'],B['owner']; pa,pb=A['base']+'/api/pos/',B['base']+'/api/pos/'; c=Person(); m=Person(); k=Person()
  for who,u,p in ((c,'tina','turno-2026'),(m,'memo','mesero-2026'),(k,'pepa','pedidos-2026')): self.ok(who(pa+'login',{'username':u,'password':p}))
  new=lambda n,price,stock:self.ok(a(pa+'product',{'name':n,'price':price,'stock':stock,'auto_code':True}))['id']; pk,cc=new('Poker lata',4000,20),new('Coca vidrio',5000,10); get=lambda p:next(x for x in self.ok(a(pa+'products'))['items'] if x['id']==p); it=lambda *v:[{'product':p,'qty':q} for p,q in v]
  day=lambda:(lambda r:(r['count'],r['total']))(self.ok(a(pa+'sales?period=dia'))); n0,t0=day(); pend=lambda who=c,p=pa:self.ok(who(p+'accounts'))['pending']; free={'product':0,'qty':1,'price':7000,'name':'Cóctel <b>especial'}
  # Guardar no vende: aparta unidades. La misma clave no crea dos cuentas.
  h={'title':'Pedro','items':it((pk,3),(cc,2))+[free],'expected':29000,'key':'h1'}; r=self.ok(m(pa+'hold',h)); self.assertEqual(self.ok(m(pa+'hold',h))['sale'],r['sale']); sid=r['sale']; self.assertEqual([(x['key'],x['name'],x['balance'],x['items']) for x in pend()],[('#%d'%sid,'Pedro',29000,6)]); self.assertEqual((get(pk)['stock'],get(pk)['held'],day()),(17,3,(n0,t0)))
  self.assertEqual(m(pa+'hold',{**h,'key':'h2','expected':1})[0],409); self.assertEqual(m(pa+'hold',{'items':[]})[0],400); self.assertEqual(k(pa+'hold',h)[0],403); self.assertEqual(m(pa+'hold',{'items':it((pk,18))})[0],409); self.assertEqual(len(pend()),1)
  for bad in ({**free,'price':0},{**free,'price':'7000'},{**free,'qty':0},{'product':False,'qty':1,'price':5}): self.assertIn(m(pa+'hold',{'items':[bad]})[0],(400,404),bad)
  # Precio distinto: solo quien maneja precios.
  self.assertEqual(c(pa+'sale',{'items':[{'product':pk,'qty':1,'price':1}],'method':'Efectivo'})[0],403); r=self.ok(a(pa+'sale',{'items':[{'product':pk,'qty':1,'price':3500}],'method':'Efectivo','expected':3500})); self.ok(a(pa+'void',{'sale':r['sale'],'reason':'prueba precio'}))
  # Continuar desde otro equipo y cobrar todo junto, una sola vez aunque se toque muchas veces a la vez.
  self.assertEqual(self.ok(c(pa+'add',{'sale':sid,'items':it((pk,1)),'expected':4000}))['balance'],33000); pay={'sale':sid,'items':it((cc,1)),'method':'Tarjeta','expected':38000}
  self.assertEqual(m(pa+'checkout',pay)[0],403); self.assertEqual(c(pa+'checkout',{**pay,'expected':33000})[0],409); self.assertEqual(c(pa+'checkout',{**pay,'method':'Trueque'})[0],400); self.assertEqual(c(pa+'checkout',{**pay,'items':it((cc,99)),'expected':33000+99*5000})[0],409); self.assertEqual((get(cc)['stock'],day()),(8,(n0,t0)))
  got=[]; ts=[threading.Thread(target=lambda i=i:got.append(c(pa+'checkout',{**pay,'key':'p%d'%(i%2)})[0])) for i in range(6)]; [x.start() for x in ts]; [x.join() for x in ts]; self.assertEqual((sorted(got),day()),([200]*3+[409]*3,(n0+1,t0+38000)))
  s=self.ok(a(pa+'sale?id=%d'%sid)); self.assertEqual((s['status'],s['place'],s['balance'],[p['method'] for p in s['payments']]),('paid','Pedro',0,['Tarjeta'])); self.assertEqual((get(pk)['stock'],get(pk)['held'],get(cc)['stock'],pend()),(16,0,7,[]))
  # Mesa: cobra lo guardado y lo nuevo; una mesa sin cuenta también sirve.
  self.ok(m(pa+'add',{'mesa':'19','items':it((pk,2))})); self.ok(c(pa+'checkout',{'mesa':'19','items':it((cc,1)),'method':'Efectivo','expected':13000})); self.ok(c(pa+'checkout',{'mesa':'barra 10','items':it((cc,1)),'method':'Efectivo','expected':5000})); self.assertEqual(c(pa+'checkout',{'mesa':'20','items':[],'method':'Efectivo','expected':0})[0],400); self.assertEqual(c(pa+'checkout',{'mesa':'999','items':it((cc,1)),'method':'Efectivo','expected':5000})[0],404); self.assertEqual(day(),(n0+3,t0+56000))
  # Cancelar exige motivo y administrador; lo apartado vuelve y queda en el registro.
  sid=self.ok(m(pa+'hold',{'items':it((pk,4))}))['sale']; self.assertEqual(pend()[0]['name'],'Cuenta %d'%sid); v={'sale':sid,'reason':'se fueron sin pagar'}; self.assertEqual(m(pa+'void',v)[0],403); self.assertEqual(m(pa+'void',{**v,'reason':'','admin_password':'mando-2026'})[0],400); self.assertEqual(get(pk)['stock'],10); self.ok(m(pa+'void',{**v,'admin_password':'clave-dueno-2'}))
  self.assertEqual((get(pk)['stock'],pend(),day()),(14,[],(n0+3,t0+56000))); self.assertTrue(any(x['action']=='Canceló cuenta' and 'se fueron sin pagar' in x['detail'] for x in self.ok(a(pa+'log'))['items']))
  # Pasar una pendiente a una mesa; dos pendientes cuentan como dos cuentas abiertas en la central; el otro bar no ve nada.
  one,two=[self.ok(m(pa+'hold',{'title':x,'items':it((cc,1))}))['sale'] for x in ('Ana','Luis')]; self.assertEqual(next(q for q in state()['bars'] if q['id']==A['id'])['stats']['open'],{'count':2,'total':10000}); self.assertEqual({x['name'] for x in self.ok(SU('/api/super/sales?bar=%d&period=dia'%A['id']))['open']},{'Ana','Luis'})
  self.assertEqual(pend(b,pb),[]); self.assertEqual(c(pb+'hold',h)[0],401); self.assertNotEqual(b(pa+'checkout',{'sale':one,'method':'Efectivo','expected':5000})[0],200); self.assertEqual(self.ok(c(pa+'move',{'sale':one,'to':'16'}))['place'],'Mesa 16'); self.assertEqual([x['name'] for x in pend()],['Luis'])
  for x in (one,two): self.ok(a(pa+'void',{'sale':x,'reason':'prueba terminada'}))
 def test_05g_catalogo_central(self):
  A,B=T.bars[2],T.bars[3]; a,b=A['owner'],B['owner']; pa,pb=A['base']+'/api/pos/',B['base']+'/api/pos/'; m=Person(); self.ok(m(pa+'login',{'username':'memo','password':'mesero-2026'}))
  cat=lambda:self.ok(SU('/api/super/catalog')); look=lambda code,who=a,p=pa:self.ok(who(p+'code?code='+code)); C=cat(); L=C['items']; codes=[x['code'] for x in L]
  # Los 39 están en la base, sin repetidos, con dígito de control válido, y cada verificado dice con qué se comprobó.
  self.assertEqual((C['total'],C['verified'],C['pending'],len(set(codes)),len({x['full'].lower() for x in L})),(39,32,7,39,39)); c=platform(); self.assertEqual(c.execute('SELECT COUNT(*) FROM catalog_products').fetchone()[0],39); c.close()
  for x in L:
   self.assertRegex(x['code'],r'^\d{13}$'); self.assertEqual(sum(int(n)*(3 if i%2 else 1) for i,n in enumerate(x['code']))%10,0,x['code']); self.assertTrue(x['name'] and x['presentation'] and x['category'] and x['brand']); self.assertTrue(x['source'] if x['status']=='verificado' else x['note'] and not x['source'],x['code'])
  self.assertEqual({k:sum(x['category']==k for x in L) for k in {x['category'] for x in L}},{'Gaseosas, aguas y bebidas':18,'Cervezas':7,'Aguardientes y licores':14})
  # Todos los bares lo consultan; sin sesión nadie, y solo el control central lo edita.
  for who,p in ((a,pa),(b,pb),(m,pa)): self.assertEqual(len(self.ok(who(p+'catalog'))['items']),39)
  for path in ('/api/super/catalog',pa+'catalog'): self.assertEqual(Person()(path)[0],401)
  self.assertEqual(a('/api/super/catalog_save',{})[0],401)
  # Los 39 se reconocen al escanear; en el bar no existe nada hasta que él ponga precio.
  for x in L: r=look(x['code']); self.assertEqual((r['product'],r['catalog']['full'],r['catalog']['status']),(None,x['full'],x['status']))
  coca='7702535001752'; self.assertEqual(look(coca,m)['catalog']['full'],'Coca-Cola 600 ml'); self.assertEqual(m(pa+'product',{'name':'Coca-Cola 600 ml','price':4000,'code':coca})[0],403)
  x=self.ok(a(pa+'product',{'name':'Coca-Cola 600 ml','category':'Gaseosas, aguas y bebidas','price':4500,'cost':2500,'stock':24,'code':coca}))['id']; y=self.ok(b(pb+'product',{'name':'Coca-Cola 600 ml','price':7000,'stock':5,'code':coca}))['id']
  r=look(coca); self.assertNotIn('catalog',r); self.assertEqual((r['product']['price'],r['product']['stock'],look(coca,b,pb)['product']['price'],look(coca,b,pb)['product']['stock']),(4500,24,7000,5))
  self.ok(a(pa+'sale',{'items':[{'product':x,'qty':3}],'method':'Efectivo','expected':13500})); self.ok(a(pa+'receive',{'product':x,'qty':10})); self.assertEqual((look(coca)['product']['stock'],look(coca,b,pb)['product']['stock']),(31,5))
  # Pendiente: no entra sin validación explícita, ni al crear ni al poner el código a un producto que ya existe.
  corona='7702004111548'; d={'name':'Corona Extra six pack','price':30000,'stock':4,'code':corona}; r=a(pa+'product',d); self.assertEqual(r[0],409); self.assertIn('SIX PACK',r[1]['error']); self.assertEqual(a(pa+'product',{**d,'validated':'si'})[0],409); self.assertIsNone(look(corona)['product'])
  old=self.ok(b(pb+'product',{'name':'Corona suelta','price':6000}))['id']; e={'id':old,'name':'Corona suelta','price':6000,'code':corona}; self.assertEqual(b(pb+'product',e)[0],409)
  z=self.ok(a(pa+'product',{**d,'validated':True}))['id']; self.assertEqual(look(corona)['product']['name'],'Corona Extra six pack'); self.assertTrue(any(q['action']=='Validó código pendiente' for q in self.ok(a(pa+'log'))['items'])); self.ok(a(pa+'product',{**d,'id':z,'price':31000}))   # ya validado en este bar: editar no vuelve a preguntar
  k=next(q for q in cat()['items'] if q['code']==corona); self.assertEqual((k['status'],[q['name'] for q in k['checks']]),('pendiente',['Corona Extra six pack'])); self.assertEqual(b(pb+'product',e)[0],409)   # la validación de un bar no vale para otro
  # Control central: verificar exige decir con qué; el código no cambia y los bares lo ven de inmediato.
  v={'code':corona,'name':'Corona Extra six pack','presentation':'6 × 330 ml','category':'Cervezas','brand':'Corona','status':'verificado','source':''}
  self.assertEqual(SU('/api/super/catalog_save',v)[0],400); self.assertEqual(SU('/api/super/catalog_save',{**v,'source':'Empaque','code':'7702004111549'})[0],404); self.ok(SU('/api/super/catalog_save',{**v,'source':'Empaque'})); self.ok(b(pb+'product',e)); self.assertEqual((cat()['verified'],cat()['pending']),(33,6))
  # Reiniciar no duplica ni pisa lo corregido, ni toca los productos de los bares.
  before=(cat(),self.ok(a(pa+'products')),self.ok(b(pb+'products'))); stop(); start(); self.assertEqual((cat(),self.ok(a(pa+'products')),self.ok(b(pb+'products'))),before)
 def test_05h_agotados_fiados_domicilios_alertas_y_ranking(self):
  A,B=T.bars[2],T.bars[3]; a,b=A['owner'],B['owner']; pa,pb=A['base']+'/api/pos/',B['base']+'/api/pos/'; ok=self.ok
  mk=lambda n,price,stock,**k: ok(a(pa+'product',{'name':n,'category':'Pruebas 22','price':price,'cost':1000,'stock':stock,**k}))['id']
  beer,rum,soda=mk('Cerveza 22',5000,20),mk('Ron 22',60000,0,track=False),mk('Gaseosa 22',3000,1)
  if not ok(a(pa+'me'))['cash_open']: ok(a(pa+'cash_open',{'base':0}))
  c=Person(); ok(c(A['base']+'/api/access',{'phone':'3105552201','name':'Ana Fiel','mesa':'7'})); menu=lambda: {p['id']:p['soldout'] for p in ok(c(A['base']+'/api/menu'))['items']}; order=lambda items,**k: c(A['base']+'/api/menu/order',{'items':items,**k})
  # Agotados: a mano o por inventario; el cliente no los puede pedir y vuelven al ingresar mercancía.
  self.assertEqual((menu()[beer],menu()[rum]),(0,0)); ok(a(pa+'soldout',{'id':beer,'on':True})); ok(a(pa+'soldout',{'id':rum,'on':True})); self.assertEqual((menu()[beer],menu()[rum]),(1,1)); self.assertEqual(order([{'product':beer,'qty':1}])[0],409)
  ok(a(pa+'soldout',{'id':rum,'on':False})); ok(a(pa+'receive',{'product':beer,'qty':5})); self.assertEqual((menu()[beer],menu()[rum]),(0,0)); ok(a(pa+'stock',{'product':soda,'delta':-1,'reason':'daño'})); self.assertEqual(menu()[soda],1); self.assertEqual(a(pa+'soldout',{'id':soda,'on':False})[0],409); self.assertEqual(b(pb+'soldout',{'id':beer,'on':True})[0],404)
  # Alertas: siguen hasta que alguien las revisa, también tras reiniciar; cada bar ve las suyas.
  for x in ok(a(pa+'alerts'))['items']: ok(a(pa+'alert',{'id':x['id'],'do':'seen'}))
  ok(order([{'product':beer,'qty':3},{'product':rum,'qty':1}])); x=ok(a(pa+'alerts'))['items']; self.assertEqual([(i['name'],i['where'],i['total'],[(p['qty'],p['name']) for p in i['items']]) for i in x],[('Ana Fiel','Mesa 7',75000,[(3,'Cerveza 22'),(1,'Ron 22')])])
  self.assertNotIn(x[0]['id'],[i['id'] for i in ok(b(pb+'alerts'))['items'] if i['name']=='Ana Fiel']); stop(); start(); self.assertEqual(len(ok(a(pa+'alerts'))['items']),1); self.assertEqual(len(ok(a(A['base']+'/api/admin/alerts'))['items']),1)
  ok(c(pa+'alerts'),401); ok(c(A['base']+'/api/admin/alerts'),401); ok(a(pa+'alert',{'id':x[0]['id'],'do':'accept'})); self.assertEqual(ok(a(pa+'alerts'))['items'],[]); self.assertEqual(a(pa+'alert',{'id':x[0]['id'],'do':'serve'})[0],409)
  sale=next(s for s in ok(a(pa+'accounts'))['accounts'] if s['mesa']=='7' and s['items']); self.assertEqual(sale['balance'],75000)
  # Fiado: la mesa pasa a la deuda del cliente; el abono entra a caja y el pago completo cierra la venta.
  who=ok(a(pa+'fiado_client',{'name':'Ana Fiel','phone':'3105552201'}))['id']; self.assertEqual(a(pa+'fiado_client',{'name':'ana fiel'})[0],409); cash=ok(a(pa+'cash'))['open']['expected']
  self.assertEqual(ok(a(pa+'fiado_move',{'sale':sale['id'],'client':who}))['balance'],75000); self.assertFalse(any(s['mesa']=='7' and s['items'] for s in ok(a(pa+'accounts'))['accounts']))
  r=ok(a(pa+'fiado_add',{'client':who,'items':[{'product':beer,'qty':2},{'product':0,'name':'Deuda del cuaderno','price':10000,'qty':1}]})); self.assertEqual(r['balance'],95000); d=ok(a(pa+'fiado?id=%d'%who)); self.assertEqual((d['balance'],d['fiado'],sorted(m['name'] for m in d['moves'])),(95000,95000,['Cerveza 22','Cerveza 22','Deuda del cuaderno','Ron 22'])); self.assertTrue(all(m['created'] and m['actor'] for m in d['moves']))
  self.assertEqual(next(p for p in ok(a(pa+'products'))['items'] if p['id']==beer)['stock'],20); self.assertEqual(a(pa+'pay',{'sale':d['sale'],'method':'Efectivo','amount':95001})[0],400); self.assertFalse(ok(a(pa+'pay',{'sale':d['sale'],'method':'Efectivo','amount':20000}))['closed']); self.assertEqual(ok(a(pa+'fiado?id=%d'%who))['balance'],75000); self.assertEqual(ok(a(pa+'cash'))['open']['expected'],cash+20000)
  l=ok(a(pa+'fiados')); self.assertEqual([(x['name'],x['balance']) for x in l['items'] if x['balance']],[('Ana Fiel',75000)]); self.assertEqual((l['total'],l['debtors']),(75000,1)); self.assertEqual(ok(b(pb+'fiados'))['items'],[]); self.assertEqual(b(pb+'fiado?id=%d'%who)[0],404); self.assertEqual(a(pa+'fiado_toggle',{'client':who})[0],409)
  for act,x in (('move',{'to':'9'}),('split',{'items':[{'item':1,'qty':1}]}),('merge',{'into':d['sale']})): self.assertEqual(a(pa+act,{'sale':d['sale'],**x})[0],409)
  ok(a(pa+'user',{'name':'Mesera22','username':'mesera22','role':'mesero','password':'turno-2026'})); e=Person(); ok(e(pa+'login',{'username':'mesera22','password':'turno-2026'}))
  for act,x in (('fiado_add',{'client':who,'items':[{'product':beer,'qty':1}]}),('fiado_client',{'name':'Otro Más'}),('add',{'sale':d['sale'],'items':[{'product':beer,'qty':1}]}),('soldout',{'id':beer,'on':True}),('delivery',{'on':True})): self.assertEqual(e(pa+act,x)[0],403,act)
  for path in ('fiados','top?period=dia'): self.assertEqual(e(pa+path)[0],403)
  ok(e(pa+'alerts')); before=ok(a(pa+'top?period=dia')); self.assertTrue(ok(a(pa+'pay',{'sale':d['sale'],'method':'Efectivo','amount':75000}))['closed']); self.assertEqual(ok(a(pa+'fiado?id=%d'%who))['balance'],0)
  # Más vendidos: unidades y valor, por período y por fechas.
  units=lambda r: {x['name']:(x['units'],x['total']) for x in r['items'] if x['category']=='Pruebas 22'}; self.assertEqual(units(before),{}); want={'Cerveza 22':(5,25000),'Ron 22':(1,60000)}
  for q in ('period=dia','period=semana','period=mes','from=2020-01-01&to=2099-12-31'): r=ok(a(pa+'top?'+q)); self.assertEqual(units(r),want); self.assertEqual([x['units'] for x in r['items']],sorted((x['units'] for x in r['items']),reverse=True)); self.assertEqual(r['units'],sum(x['units'] for x in r['items']))
  self.assertEqual(ok(a(pa+'top?from=2020-01-01&to=2020-01-02'))['items'],[]); self.assertFalse(units(ok(b(pb+'top?period=mes')))); self.assertGreaterEqual(ok(a(pa+'top?period=dia'))['free'],10000)
  ok(a(pa+'delivery',{'on':False})); self.assertFalse(ok(a(A['base']+'/api/state'))['delivery'])
  # Domicilios: el negocio los apaga y los enciende; con dirección, sin mesa, cinco estados y su propia cuenta.
  home={'address':'Calle 10 # 5-20','note':'Portón azul','phone':'3001112233'}; self.assertEqual(order([{'product':beer,'qty':1}],delivery=home)[0],409); h=Person(); self.assertEqual(h(A['base']+'/api/access',{'phone':'3105552202','name':'Leo Lejos','mesa':'','delivery':True})[0],400)
  ok(a(pa+'delivery',{'on':True})); self.assertEqual(h(A['base']+'/api/access',{'phone':'3105552202','name':'Leo Lejos','mesa':''})[0],400); ok(h(A['base']+'/api/access',{'phone':'3105552202','name':'Leo Lejos','mesa':'','delivery':True})); send=lambda n=1,**k: h(A['base']+'/api/menu/order',{'items':[{'product':beer,'qty':n}],'delivery':{**home,**k}})
  self.assertEqual(h(A['base']+'/api/menu/order',{'items':[{'product':beer,'qty':1}]})[0],400); self.assertEqual(send(address='x')[0],400); ok(send(2)); al=ok(a(pa+'alerts'))['items'][-1]; self.assertEqual((al['where'],al['address'],al['note'],al['contact'],al['total']),('Domicilio','Calle 10 # 5-20','Portón azul','3001112233',10000)); oid=al['id']
  mine=lambda who=h: ok(who(A['base']+'/api/my/deliveries'))['items']; seen=[mine()[0]['state']]; self.assertEqual(ok(h(A['base']+'/api/state'))['me']['delivery'],{'id':oid,'state':'recibido'}); self.assertEqual(a(pa+'order',{'id':oid,'state':'ready'})[0],400)
  ok(a(pa+'alert',{'id':oid,'do':'accept'})); seen.append(mine()[0]['state']); ok(e(pa+'order',{'id':oid,'state':'onway'})); seen.append(mine()[0]['state']); o=next(x for x in ok(a(pa+'orders'))['items'] if x['id']==oid); p=next(x for x in ok(a(pa+'accounts'))['pending'] if x['number']==o['sale']); self.assertEqual((p['name'],p['balance']),('Domicilio %d · Leo Lejos'%oid,10000))
  ok(a(pa+'order',{'id':oid,'state':'delivered'})); seen.append(mine()[0]['state']); ok(send()); no=ok(a(pa+'alerts'))['items'][-1]['id']; ok(a(pa+'order',{'id':no,'state':'cancelled'})); seen.append(mine()[0]['state']); self.assertEqual(seen,['recibido','preparacion','camino','entregado','cancelado']); self.assertEqual(a(pa+'pay',{'sale':o['sale'],'method':'Efectivo','amount':10000})[1]['closed'],True)
  # El link de pedidos es el del propio bar y abre su página de cliente.
  la,lb=[ok(w(p+'orders'))['link'] for w,p in ((a,pa),(b,pb))]; self.assertTrue(la.endswith(A['base']+'/pedir')); self.assertTrue(lb.endswith(B['base']+'/pedir')); self.assertIn('<svg',ok(a(pa+'orders'))['qr'])
  for path in (A['base']+'/pedir','/pedir'): s,page=Person()(path); self.assertEqual(s,200); self.assertNotIn('api/admin/',str(page))
  import re; raw=open(ROOT+'/index.html',encoding='utf-8').read()
  for k in 'AC': marks=re.findall(r'/\*(/?%s)\*/'%k,raw); self.assertEqual(marks,[k,'/'+k]*(len(marks)//2))
  # Nadie más ve la dirección: ni otro cliente ni quien entra con ese número desde otro celular.
  self.assertEqual(mine(c),[]); z=Person(); ok(z(A['base']+'/api/access',{'phone':'3105552202','name':'x y','mesa':'','delivery':True})); self.assertEqual(mine(z)[0]['address'],''); self.assertEqual(mine()[0]['address'],'Calle 10 # 5-20'); w=Person(); ok(w(A['base']+'/api/access',{'phone':'3105552203','name':'Uno Fuera','mesa':'','delivery':True}))
  for path in ('/api/my/history','/api/my/table'): self.assertEqual(ok(w(A['base']+path))['orders'],[]); self.assertNotIn('Calle 10',json.dumps(ok(z(A['base']+path))))
  ok(a(pa+'delivery',{'on':False})); self.assertEqual(send()[0],409); self.assertTrue(ok(b(B['base']+'/api/state'))['delivery'])
  # Tres seguidos sin confirmar es el máximo, y la edición de perfil sigue abierta para todos.
  for who_,path in ((c,A['base']+'/api/perfil/cliente'),(e,A['base']+'/api/perfil/empleado'),(a,'/api/owner/perfil'),(SU,'/api/super/perfil')): self.assertIn('photo',ok(who_(path)))
 def test_06_mensajes_y_tiempo_real_separados(self):
  # Solo el Premium tiene Solos y Solas; se da otro bar Premium para comprobar que los mensajes no cruzan.
  r=self.ok(SU('/api/super/onboard',{'name':'Bar Cuatro','plan':T.P['premium']['id'],'owner_name':'Dueño 4'})); o=Person(); self.ok(o('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-dueno-4','invite':True})); self.ok(o('/api/owner/login',{'login':r['username'],'password':'clave-dueno-4'}))
  T.bars[4]={'id':r['bar'],'slug':r['slug'],'owner':o,'base':'/bar/'+r['slug'],'user':r['username']}
  for i in (3,4):
   b=T.bars[i]; c=b.setdefault('client',Person()); self.ok(b['owner'](b['base']+'/api/chat/admin/toggle',{'on':True})); self.ok(c(b['base']+'/api/access',{'phone':'300000000%d'%i,'name':'Cliente %d'%i,'mesa':'1'})); self.ok(c(b['base']+'/api/chat/join',{'alias':'Apodo%d'%i,'adult':True})); self.ok(c(b['base']+'/api/chat/send',{'text':'secreto del bar %d'%i}))
  for i,j in ((3,4),(4,3)):
   b=T.bars[i]; text=json.dumps(self.ok(b['client'](b['base']+'/api/chat/state')))+json.dumps(self.ok(b['owner'](b['base']+'/api/chat/admin'))); self.assertIn('secreto del bar %d'%i,text); self.assertNotIn('secreto del bar %d'%j,text)
  for i in (1,2):
   b=T.bars[i]; r=urllib.request.urlopen(BASE+b['base']+'/api/tv/events',timeout=5); line=r.readline().decode(); r.close(); self.assertIn('Canción %d'%i,line)
 def test_07_nadie_entra_en_otro_bar(self):
  o=T.bars[1]['owner']
  for i in (2,3):
   B=T.bars[i]['base']
   for p in ('/api/admin/clients','/api/admin/stats','/api/admin/orders','/api/admin/history','/api/party/admin','/api/wheel/admin','/api/parques/admin','/api/pos/products','/api/pos/backup','/api/admin/genre'): self.assertIn(o(B+p)[0],(401,403),p)
   for p,d in (('/api/credits',{'phone':'57300000000%d'%i,'amount':5}),('/api/settings',{'room':'X'}),('/api/control',{'action':'next'}),('/api/pos/product',{'name':'X','price':1})): self.assertIn(o(B+p,{**d,'bar_id':T.bars[i]['id']})[0],(401,403),p)
  self.assertIn(T.bars[2]['client'](T.bars[3]['base']+'/api/my/table')[0],(401,403))   # la sesión de un cliente tampoco cruza
  # La marca se cambia solo en el bar de la sesión, aunque el navegador envíe otro.
  self.ok(o('/api/owner/brand',{'name':'Bar Uno Nuevo','bar':T.bars[2]['id'],'bar_id':T.bars[2]['id'],'id':T.bars[2]['id'],'slug':'hack'})); names={b['id']:(b['name'],b['slug']) for b in state()['bars']}
  self.assertEqual(names[T.bars[1]['id']],('Bar Uno Nuevo',T.bars[1]['slug'])); self.assertEqual(names[T.bars[2]['id']][0],'Bar Dos')
 def test_08_panel_central_cerrado(self):
  adm=Person(); self.ok(adm('/api/login',{'password':'admin-prueba-1'}))
  for who in (Person(),T.bars[3]['owner'],adm):
   self.assertEqual(who('/api/super/state')[0],401)
   for a in ('create','onboard','plan_save','settings_save','sub_assign','sub_exempt','sub_extend','sub_pay','lead_status','owner_create','owner_invite','status','enter','modules','pay_reconcile'): self.assertEqual(who('/api/super/'+a,{'bar':T.bars[3]['id'],'days':30})[0],401,a)
  self.assertTrue(sub(T.bars[3]['id'])['state']=='pendiente')
 # ---- módulos por plan ----
 def test_09_modulos_segun_plan(self):
  B={i:T.bars[i]['base'] for i in (1,2,3)}; code=lambda i,p:T.bars[i]['owner'](B[i]+p)[0]
  self.assertEqual([code(i,'/api/pos/me') for i in (1,2,3)],[403,200,200]); self.assertEqual([code(i,'/api/party/admin') for i in (1,2,3)],[403,200,200]); self.assertEqual([code(i,'/api/chat/admin') for i in (1,2,3)],[403,403,200]); self.assertEqual([code(i,'/api/tv/state') for i in (1,2,3)],[200]*3)
  st={m['key']:m['state'] for m in self.ok(T.bars[1]['owner']('/api/owner/state'))['modules']}; self.assertEqual((st['pos'],st['musica']),('off','on'))
  self.ok(SU('/api/super/modules',{'bar':T.bars[3]['id'],'off':['games']})); self.assertEqual(code(3,'/api/party/admin'),403); self.ok(SU('/api/super/modules',{'bar':T.bars[3]['id'],'off':[]})); self.assertEqual(code(3,'/api/party/admin'),200)
 # ---- pagos ----
 def start_pay(self,i,plan,cycle='mensual'):
  r=self.ok(T.bars[i]['owner']('/api/owner/pay',{'plan':T.P[plan]['id'],'cycle':cycle,'amount':1,'bar':999})); q=dict(urllib.parse.parse_qsl(urllib.parse.urlparse(r['url']).query)); return r['reference'],q
 def test_10_firma_y_valor_del_servidor(self):
  ref,q=self.start_pay(2,'profesional'); T.ref=ref; self.assertEqual(q['amount-in-cents'],'12000000'); self.assertEqual(q['signature:integrity'],hashlib.sha256((ref+'12000000COP'+q['expiration-time']+INTEGRITY).encode()).hexdigest()); self.assertNotIn(INTEGRITY,json.dumps(q)); self.assertEqual(sub(T.bars[2]['id'])['state'],'pendiente')
 def test_11_pago_falso_no_activa(self):
  b=T.bars[2]; fake={'id':'falso-1','reference':T.ref,'amount_in_cents':12000000,'currency':'COP','status':'APPROVED'}
  self.ok(event(fake,secret='otro'),403); self.ok(event(fake,env='prod'),403)   # firma mala o ambiente equivocado
  self.ok(event(fake),503)                                                    # firma buena, pero Wompi no conoce la transacción
  self.assertEqual(b['owner']('/api/owner/pay_check',{'id':'falso-1'})[0],502); self.ok(b['owner']('/api/owner/pay_check',{'id':'../../x'}),400)
  self.ok(event(pay('barato-1',T.ref,100))); self.assertEqual(sub(b['id'])['state'],'pendiente'); self.assertEqual([p['status'] for p in state()['payments'] if p['reference']==T.ref],['revisar'])
  self.assertIn('pago no coincide',[x['kind'] for x in state()['security']])
 def test_12_pago_real_activa_una_vez(self):
  b=T.bars[2]; ref,_=self.start_pay(2,'profesional'); self.ok(event(pay('mal-1',ref,120000,'DECLINED'))); self.assertEqual(sub(b['id'])['state'],'pendiente')
  tx=pay('bien-1',ref,120000); DOWN[0]=True; self.ok(event(tx),503); DOWN[0]=False; self.assertEqual(sub(b['id'])['state'],'pendiente')   # Wompi caído: ni activa ni pierde el pago
  self.ok(event(tx)); s=sub(b['id']); self.assertEqual(s['state'],'activa'); self.assertAlmostEqual(s['expires'],time.time()+30*86400,delta=60)
  self.ok(event(tx)); self.ok(event(tx,stamp=1)); self.ok(b['owner']('/api/owner/pay_check',{'id':'bien-1'})); self.assertEqual(sub(b['id'])['expires'],s['expires'])
  self.ok(T.bars[3]['owner']('/api/owner/pay_check',{'id':'bien-1'}),404)   # otro bar no puede usar ese pago
  h=self.ok(b['owner']('/api/owner/state'))['subscription']; self.assertEqual(h['payments'][0]['status'],'aprobado'); self.assertGreater(h['expires'],time.time())
 def test_13_renovar_cambiar_y_anular(self):
  b=T.bars[2]; before=sub(b['id'])['expires']; ref,_=self.start_pay(2,'profesional'); self.ok(event(pay('bien-2',ref,120000))); self.assertAlmostEqual(sub(b['id'])['expires'],before+30*86400,delta=5)
  void=pay('bien-2',ref,120000,'VOIDED'); self.ok(event(void)); self.assertAlmostEqual(sub(b['id'])['expires'],before,delta=5); self.ok(event(pay('bien-2',ref,120000))); self.assertAlmostEqual(sub(b['id'])['expires'],before,delta=5)
  ref,q=self.start_pay(2,'premium'); self.ok(event(pay('bien-3',ref,180000))); s=sub(b['id']); self.assertEqual(s['plan'],'PREMIUM'); self.assertAlmostEqual(s['expires'],time.time()+30*86400+(before-time.time())*0.6,delta=120)   # 30 días a $4.000 = 18 días a $6.667
  self.assertEqual(b['owner'](b['base']+'/api/chat/admin')[0],200)
 def test_14_pago_manual_y_anual(self):
  b=T.bars[3]; self.ok(SU('/api/super/sub_pay',{'bar':b['id'],'plan':T.P['premium']['id'],'cycle':'anual','amount':1800000,'note':'x'}),400); self.ok(SU('/api/super/sub_pay',{'bar':b['id'],'plan':T.P['premium']['id'],'cycle':'anual','amount':1800000,'note':'transferencia 4821'})); s=sub(b['id']); self.assertEqual(s['state'],'activa'); self.assertAlmostEqual(s['expires'],time.time()+365*86400,delta=60); self.assertGreaterEqual(state()['income_month'],1800000)
 def test_15_base_protege_los_pagos(self):
  for q in ("UPDATE payments SET amount=1","UPDATE payments SET bar_id=1","UPDATE payments SET status='rechazado' WHERE status='aprobado'","DELETE FROM payments","INSERT INTO payments(reference,bar_id,plan_id,cycle,amount,method,status,created) VALUES('x',999,1,'mensual',1,'x','creado',1)"):
   with self.assertRaises(sqlite3.Error,msg=q): sql(q)
 # ---- vencimiento, suspensión y reactivación ----
 def tick(self,env=''): 
  code="import os,sys;sys.path.insert(0,'.');import multibar;multibar.MAIN_DB=os.environ['DB_PATH'];import billing;billing.tick()"
  r=subprocess.run([sys.executable,'-c',code],cwd=ROOT,env=ENV,capture_output=True,text=True); self.assertEqual(r.returncode,0,r.stderr)
 def test_16_vencer_no_suspende_por_defecto(self):
  b=T.bars[1]; sql('UPDATE subscriptions SET expires=? WHERE bar_id=?',int(time.time())-86400,b['id']); self.assertEqual(sub(b['id'])['state'],'pendiente')
  sql('UPDATE subscriptions SET expires=? WHERE bar_id=?',int(time.time())-20*86400,b['id']); self.assertEqual(sub(b['id'])['state'],'vencida'); self.tick(); self.assertEqual(sub(b['id'])['state'],'vencida'); self.ok(b['owner'](b['base']+'/api/admin/clients'))
 def test_17_suspension_automatica_solo_con_estado_real(self):
  b=T.bars[1]; self.ok(SU('/api/super/settings_save',{'auto_suspend':True})); ref,_=self.start_pay(1,'basico')
  DOWN[0]=True; self.tick(); DOWN[0]=False; self.assertEqual(sub(b['id'])['state'],'vencida')   # Wompi caído: no suspende
  pay('lento-1',ref,60000,'PENDING'); self.tick(); self.assertEqual(sub(b['id'])['state'],'vencida')   # pago en proceso: tampoco
  pay('lento-1',ref,60000,'DECLINED'); self.tick(); s=sub(b['id']); self.assertEqual((s['state'],s['by_payment']),('suspendida',True))
  self.assertEqual(b['owner'](b['base']+'/api/admin/clients')[0],503); self.assertEqual(Person()(b['base']+'/api/tv/state')[0],503); self.assertEqual(sub(1)['state'],'activa')   # el primer bar no se toca
  self.assertEqual(self.ok(b['owner']('/api/owner/state'))['subscription']['state'],'suspendida')   # el dueño sí puede entrar a pagar
  ref,_=self.start_pay(1,'basico'); self.ok(event(pay('bien-4',ref,60000))); self.assertEqual(sub(b['id'])['state'],'activa'); self.assertEqual(self.ok(b['owner'](b['base']+'/api/admin/clients'))['items'][0]['credits'],10)   # vuelve con sus datos
 def test_18_suspension_manual_se_respeta(self):
  b=T.bars[1]; self.ok(SU('/api/super/status',{'bar':b['id'],'active':False})); ref,_=self.start_pay(1,'basico'); self.ok(event(pay('bien-5',ref,60000))); self.assertEqual(sub(b['id'])['state'],'suspendida'); self.ok(SU('/api/super/status',{'bar':b['id'],'active':True})); self.assertEqual(sub(b['id'])['state'],'activa')
 def test_19_pago_sin_aviso_se_recupera(self):
  b=T.bars[4]; ref,_=self.start_pay(4,'premium'); pay('perdido-1',ref,180000); self.tick(); self.assertEqual(sub(b['id'])['state'],'activa')
 # ---- Nequi ----
 def nq(self,i,phone='300 111 2233',code=200):
  """El propietario pide el cobro. Devuelve (referencia, transacción en Nequi)."""
  sql("UPDATE subscriptions SET plan_id=?,cycle='mensual' WHERE bar_id=?",T.P['basico']['id'],T.bars[i]['id']); r=self.ok(T.bars[i]['owner']('/api/owner/pay_nequi',{'phone':phone,'amount':60000,'bar':1,'plan':999}),code); return (r['reference'],NQ['sent'][-1][0]) if code==200 else r
 def nq_state(self,i,ref): return self.ok(T.bars[i]['owner']('/api/owner/pay_nequi_state',{'reference':ref}))['status']
 def again(self): sql('UPDATE nequi_requests SET checked=0')
 def test_19a_nequi_renueva_solo_con_confirmacion(self):
  b=T.bars[1]; o=b['owner']; sql('UPDATE subscriptions SET expires=?,hold_until=0 WHERE bar_id=?',int(time.time())-20*86400,b['id']); self.tick(); self.assertEqual(sub(b['id'])['state'],'suspendida')
  sql("UPDATE subscriptions SET plan_id=?,cycle='mensual' WHERE bar_id=?",T.P['basico']['id'],b['id']); B=self.ok(o('/api/owner/state'))['bill']; self.assertEqual((B['plan'],B['amount'],B['ready'],B['open']),('BÁSICO',60000,True,None))
  self.assertEqual(o('/api/owner/pay_nequi',{'phone':'3001112233','amount':1})[0],409); self.assertEqual(o('/api/owner/pay_nequi',{'phone':'601','amount':60000})[0],400); self.assertEqual(Person()('/api/owner/pay_nequi',{'phone':'3001112233','amount':60000})[0],401); self.assertEqual(NQ['sent'],[])
  ref,tx=self.nq(1); q=NQ['sent'][-1][1]; h=next(c for c in NQ['calls'] if c[0]=='unregisteredpayment')[1]; self.assertEqual((q['phoneNumber'],q['value'],q['code'],q['reference1']),('3001112233','60000','NIT_1',ref)); self.assertEqual((len(h['MessageID']),h['Destination']['ServiceVersion']),(10,'1.2.0'))
  self.assertEqual(self.nq_state(1,ref),'pendiente'); self.assertEqual(sub(b['id'])['state'],'suspendida'); self.assertNotIn('3001112233',json.dumps(self.ok(o('/api/owner/state'))['bill']))
  self.nq(1,code=409); self.assertEqual(o('/api/owner/pay',{'plan':T.P['basico']['id'],'cycle':'mensual'})[0],409); self.assertEqual(len(NQ['sent']),1)   # no hay dos cobros a la vez
  before=state()['collected']; NQ['tx'][tx][0]='35'; self.again(); self.assertEqual(self.nq_state(1,ref),'aprobado'); s=sub(b['id']); self.assertEqual(s['state'],'activa'); self.assertAlmostEqual(s['expires'],time.time()+30*86400,delta=60); self.ok(o(b['base']+'/api/admin/clients'))
  after=state()['collected']; self.assertEqual([after[k]['total']-before[k]['total'] for k in ('all','today','month','open')],[60000,60000,60000,-60000])
  for _ in range(3): self.again(); self.nq_state(1,ref); self.tick(); self.ok(Person()('/api/pagos/nequi/'+HOOK,{'transactionId':tx}))
  self.assertEqual(sub(b['id'])['expires'],s['expires'])   # la misma factura no renueva dos veces
  p=o('/propietarios/comprobante?ref='+ref); self.assertEqual(p[0],200); self.assertIn('$60.000',p[1]); self.assertIn(tx,p[1]); self.assertEqual(SU('/super/comprobante?ref='+ref)[0],200)
  self.assertEqual([T.bars[2]['owner']('/propietarios/comprobante?ref='+ref)[0],Person()('/propietarios/comprobante?ref='+ref)[0],Person()('/super/comprobante?ref='+ref)[0],T.bars[2]['owner']('/api/owner/pay_nequi_state',{'reference':ref})[0]],[404,401,401,404])
  self.assertIn('Pago aprobado',[x['action'] for x in state()['audit']])
 def test_19b_nequi_no_renueva_lo_demas(self):
  b=T.bars[1]; end=sub(b['id'])['expires']
  for said,want in (('10-455','rechazado'),('10-454','abandonado'),('71','rechazado')):
   ref,tx=self.nq(1); NQ['tx'][tx][0]=said; self.again(); self.assertEqual(self.nq_state(1,ref),want); self.assertEqual(sub(b['id'])['expires'],end)
  ref,tx=self.nq(1); NQ['tx'][tx][0]='77'; self.again(); self.assertEqual(self.nq_state(1,ref),'pendiente')   # estado desconocido: ni renueva ni inventa
  NQ['down']=True; self.again(); self.assertEqual(self.nq_state(1,ref),'pendiente'); NQ['down']=False
  NQ['tx'][tx]=['35','100']; self.again(); self.assertEqual(self.nq_state(1,ref),'revisar'); self.assertEqual(sub(b['id'])['expires'],end)   # valor distinto
  stop(); start()   # el freno de 12 intentos por hora vive en memoria
  self.assertIn('no tiene cuenta Nequi',self.nq(1,'3000000000',409)['error'])
  ref,tx=self.nq(1); r=self.ok(b['owner']('/api/owner/pay_nequi_cancel',{'reference':ref})); self.assertEqual(r['status_name'],'Cancelado'); self.assertEqual(sub(b['id'])['expires'],end)
  ref,tx=self.nq(1); NQ['tx'][tx][0]='35'; self.assertEqual(self.ok(b['owner']('/api/owner/pay_nequi_cancel',{'reference':ref}))['status'],'aprobado'); self.assertAlmostEqual(sub(b['id'])['expires'],end+30*86400,delta=5)   # aprobado justo antes de cancelar
 def test_19c_nequi_avisos_y_doble_toque(self):
  b=T.bars[2]; o=b['owner']; sql("UPDATE subscriptions SET plan_id=?,cycle='mensual' WHERE bar_id=?",T.P['basico']['id'],b['id']); n=len(NQ['sent']); got=[]
  ts=[threading.Thread(target=lambda:got.append(o('/api/owner/pay_nequi',{'phone':'3001112244','amount':60000})[0])) for _ in range(5)]; [t.start() for t in ts]; [t.join() for t in ts]; self.assertEqual((sorted(got),len(NQ['sent'])),([200]+[409]*4,n+1))
  tx,q=NQ['sent'][-1]; end=sub(b['id'])['expires']; hook='/api/pagos/nequi/'; body={'paymentStatus':'SUCCESS','transactionId':tx}
  self.ok(Person()(hook+'mala',body),403); self.ok(Person()('/api/pagos/nequi',body),403); self.assertEqual(self.ok(Person()(hook+HOOK,body))['result'],'pendiente'); self.assertEqual(sub(b['id'])['expires'],end)   # el aviso dice pagado, Nequi dice que no
  self.assertEqual(self.ok(Person()(hook+HOOK,{'transactionId':'otra-cosa-123'}))['result'],'desconocido'); NQ['down']=True; self.ok(Person()(hook+HOOK,body),503); NQ['down']=False
  NQ['tx'][tx][0]='35'; got=[]; ts=[threading.Thread(target=lambda:got.append(Person()(hook+HOOK,body)[1]['result'])) for _ in range(6)]; [t.start() for t in ts]; [t.join() for t in ts]; self.assertEqual(got.count('aprobado'),1,got); self.assertAlmostEqual(sub(b['id'])['expires'],end+30*86400,delta=5)
  self.assertEqual(sql("SELECT COUNT(*) AS n FROM payments WHERE reference=? AND status='aprobado'",q['reference1'])[0]['n'],1); self.assertIn('aviso de Nequi rechazado',[x['kind'] for x in state()['security']])
 def test_19d_nequi_envio_sin_respuesta(self):
  b=T.bars[3]; o=b['owner']; sql("UPDATE subscriptions SET plan_id=?,cycle='mensual' WHERE bar_id=?",T.P['basico']['id'],b['id']); end=sub(b['id'])['expires']; pay=lambda:self.ok(o('/api/owner/pay_nequi',{'phone':'3001112255','amount':60000}))
  NQ['mode']='lento'; r=pay(); self.assertFalse(r['sent']); self.assertEqual(o('/api/owner/pay_nequi',{'phone':'3001112255','amount':60000})[0],409); tx=NQ['sent'][-1][0]; NQ['tx'][tx][0]='35'
  self.assertEqual(self.ok(Person()('/api/pagos/nequi/'+HOOK,{'reference1':r['reference'],'transactionId':'350-1-1-0000000000'}))['result'],'sin identificador'); self.assertEqual(sub(b['id'])['expires'],end)
  self.assertEqual(self.ok(Person()('/api/pagos/nequi/'+HOOK,{'reference1':r['reference'],'transactionId':tx}))['result'],'aprobado'); self.assertGreater(sub(b['id'])['expires'],end); end=sub(b['id'])['expires']
  r=pay(); self.tick(); self.assertEqual(NQ['reversed'],[]); sql('UPDATE payments SET created=created-3000 WHERE reference=?',r['reference']); self.tick(); self.assertEqual(len(NQ['reversed']),1); self.assertEqual(self.nq_state(3,r['reference']),'abandonado')
  NQ['mode']='lento'; r=pay(); NQ['mode']='sinreverso'; sql('UPDATE payments SET created=created-3000 WHERE reference=?',r['reference']); self.tick(); self.assertEqual(self.nq_state(3,r['reference']),'revisar'); NQ['mode']=''; self.assertEqual(sub(b['id'])['expires'],end)
 def test_19e_nequi_sin_navegador_y_avisos_de_vencimiento(self):
  stop(); start(); b=T.bars[1]; ref,tx=self.nq(1); NQ['tx'][tx][0]='35'; sql('UPDATE nequi_requests SET checked=0')
  for _ in range(40):
   if sql('SELECT status FROM payments WHERE reference=?',ref)[0]['status']=='aprobado': break
   time.sleep(.5)
  self.assertEqual(sql('SELECT status FROM payments WHERE reference=?',ref)[0]['status'],'aprobado')   # nadie tenía la página abierta
  code="import os,sys,time;sys.path.insert(0,'.');import multibar;multibar.MAIN_DB=os.environ['DB_PATH'];import billing;out=[];billing.notify=lambda bar,t,x:out.append(t) if bar==%d else None;end=int(time.time())+6*86400\nwith multibar.platform() as c: c.execute(\"UPDATE subscriptions SET expires=?,noticed='' WHERE bar_id=%d\",(end,))\nfor left in (6,4.9,4.5,.9,.5,-.1,-.2):\n billing.time.time=lambda:end-left*86400\n billing.tick()\nprint('|'.join(out))"%(b['id'],b['id'])
  r=subprocess.run([sys.executable,'-c',code],cwd=ROOT,env=ENV,capture_output=True,text=True); self.assertEqual(r.returncode,0,r.stderr); self.assertEqual(r.stdout.strip().split('\n')[-1],'Tu mensualidad vence en 5 días|Tu mensualidad vence en 1 día|Tu mensualidad venció')
 def test_19f_nequi_sin_claves_y_en_pruebas(self):
  b=T.bars[1]; o=b['owner']; stop(); start({'NEQUI_API_KEY':'','NEQUI_WEBHOOK_SECRET':''}); N=state()['nequi']; self.assertEqual((N['ready'],[x['name'] for x in N['missing']],N['hook']),(False,['NEQUI_API_KEY'],False)); self.nq(1,code=503); self.ok(Person()('/api/pagos/nequi/'+HOOK,{}),503); self.assertFalse(self.ok(o('/api/owner/state'))['bill']['ready'])
  stop(); start({'NEQUI_ENV':'pruebas','NEQUI_TEST_BARS':str(T.bars[3]['id'])}); self.nq(1,code=503); before=state()['collected']; ref,tx=self.nq(3); NQ['tx'][tx][0]='35'; self.again(); self.assertEqual(self.nq_state(3,ref),'aprobado'); self.assertEqual(state()['collected'],before)   # una prueba no es dinero
  self.assertIn('SIN VALOR',T.bars[3]['owner']('/propietarios/comprobante?ref='+ref)[1]); stop(); start(); dump=json.dumps(state(),ensure_ascii=False); self.assertNotIn('secreto-nequi',dump); self.assertNotIn(HOOK,dump)
 # ---- página comercial ----
 def test_20_pagina_y_dominio(self):
  html=self.ok(Person()('/nebula-club')); self.assertIn('NEBULA CLUB',html); self.assertIn('"monthly": 60000',html); self.assertNotIn('welcomeMenu',html)
  self.assertIn('Solicitar demostración',self.ok(Person()('/',host='nebula.example'))); self.assertIn('MI NEGOCIO',self.ok(Person()('/'))); self.assertIn('welcomeMenu',self.ok(Person()('/cliente'))); self.assertIn('welcomeMenu',self.ok(Person()('/cliente',host='nebula.example')))
  for f in ('logo-claro.svg','favicon.svg','montserrat.woff','cap-cliente.webp','cap-tv.webp','cap-portal.webp','cap-pos.webp','cap-juegos.webp'): self.assertEqual(Person()('/nebula/'+f,raw=True)[0],200,f)
  for f in ('../app.py','..%2fapp.py','app.py','x.svg'): self.assertEqual(Person()('/nebula/'+f,raw=True)[0],404,f)
 def test_20a_precios_internos(self):
  o=T.bars[1]['owner']; mine=sub(T.bars[1]['id'])['plan_id']; self.ok(SU('/api/super/settings_save',{'public_prices':False}))
  html=self.ok(Person()('/nebula-club')); self.assertIn('PREMIUM',html); self.assertIn('"prices": false',html)
  for word in ('"monthly"','"yearly"','"price"','"discount"','60000','180000'): self.assertNotIn(word,html)
  P=self.ok(o('/api/owner/state'))['plans']; self.assertEqual([p['id'] for p in P],[mine])
  other=next(p for p in T.P.values() if p['id']!=mine); self.ok(o('/api/owner/pay',{'plan':other['id'],'cycle':'mensual'}),409)
  self.ok(o('/api/owner/pay',{'plan':mine,'cycle':'mensual'})); self.ok(SU('/api/super/settings_save',{'public_prices':True}))
 def test_20b_manuales(self):
  self.assertIn('Preparar el bar',self.ok(Person()('/manual'))); code,page=Person()('/super/manual'); self.assertEqual(code,401); self.assertIn('href="/super"',page); self.assertNotIn('Incorporar un bar',page); self.assertIn('<svg',Person()('/favicon.ico')[1]); self.assertIn('Incorporar un bar',self.ok(SU('/super/manual')))
 def test_20d_enlace_comercial(self):
  self.assertIn('/nebula-club',self.ok(Person()('/cliente'))); self.assertNotIn('LLEVA NEBULA CLUB',self.ok(Person()(T.bars[1]['base']))); self.assertIn('/nebula-club',self.ok(Person()('/super')))
 def test_20c_imagen(self):
  for page in ('/cliente','/tv','/pos','/parques','/propietarios','/super'): self.assertIn('/nebula/imagen.css',self.ok(Person()(page)),page)
  for f,kind in (('imagen.css','text/css'),('iconos.js','text/javascript'),('atras.js','text/javascript')):
   p=Person(); self.ok(p('/nebula/'+f+'?v=1')); self.assertIn(kind,p.headers['Content-Type'])
  for page in ('/cliente','/pos','/parques','/propietarios','/super'): self.assertIn('/nebula/atras.js',self.ok(Person()(page)),page)
  p=Person(); bar=next(b for b in state()['bars'] if b['color1']) if any(b.get('color1') for b in state()['bars']) else None
  if bar: self.assertIn(':root{--a:'+bar['color1'],self.ok(p('/bar/'+bar['slug'])))
 def test_20e_secciones_dentro_del_panel(self):
  for page,own in (('/pos',1),('/parques',1),('/propietarios',1),('/super',1),('/bar/nebula/pos',1),('/admin',0),('/',0),('/tv',0),('/nebula-club',0),('/api/state',0)):
   p=Person(); self.ok(p(page)); self.assertEqual(p.headers['X-Frame-Options'],'SAMEORIGIN' if own else 'DENY',page); self.assertIn("frame-ancestors 'self'" if own else "frame-ancestors 'none'",p.headers['Content-Security-Policy'],page)
 def test_20f_poner_de_primera(self):
  A=Person(); self.ok(A('/api/login',{'password':'admin-prueba-1'})); c=sqlite3.connect(DATA+'/rockola.db',timeout=10)
  def put(video,phone,status): return c.execute("INSERT INTO requests(video,title,thumb,mesa,status,created,seconds,started,artist,phone) VALUES(?,?,'','4',?,1,200,1,'',?)",(video,video,status,phone)).lastrowid
  with c: a=put('aaaaaaaaaaa','3001112233','playing'); b=put('bbbbbbbbbbb','3001112244','queued'); d=put('ddddddddddd',None,'queued'); c.execute("UPDATE settings SET value=? WHERE key='current'",(str(a),)); c.execute("UPDATE settings SET value='1' WHERE key='paused'")
  st=lambda i:c.execute('SELECT status FROM requests WHERE id=?',(i,)).fetchone()[0]
  self.ok(A('/api/control',{'action':'play','id':d})); s=self.ok(A('/api/state')); self.assertEqual((s['current'],s['paused']),(str(a),True)); self.assertEqual((st(a),st(b),st(d)),('playing','queued','queued'))   # no corta lo que suena
  self.assertEqual([x['id'] for x in s['requests']][:3],[a,d,b])   # pasa a ser la primera de la fila
  self.assertIn(Person()('/api/control',{'action':'play','id':b})[0],(401,403)); self.assertEqual(st(b),'queued')
  # Quién está dando sonido
  self.assertEqual(s['sound'],''); self.ok(A('/api/state?equipo=eaaaaaaa&suena=1')); self.assertEqual(self.ok(A('/api/state?equipo=eaaaaaaa&suena=1'))['sound'],''); self.assertEqual(self.ok(A('/api/state?equipo=ebbbbbbb'))['sound'],'equipo')
  self.ok(A('/api/state?equipo=eaaaaaaa')); self.assertEqual(self.ok(A('/api/state?equipo=ebbbbbbb'))['sound'],''); self.ok(Person()('/api/state?equipo=eccccccc&suena=1')); self.assertEqual(self.ok(A('/api/state?equipo=ebbbbbbb'))['sound'],''); self.assertNotIn('sound',self.ok(Person()('/api/state')))
  self.ok(Person()('/api/tv/state')); self.assertEqual(self.ok(A('/api/state'))['sound'],''); self.ok(Person()('/api/tv/alive')); self.assertEqual(self.ok(A('/api/state'))['sound'],'tv')
  with c: c.execute('DELETE FROM requests WHERE id IN (?,?,?)',(a,b,d)); c.execute("UPDATE settings SET value='' WHERE key='current'")
  c.close()
 def test_20g_empleados(self):
  b=T.bars[1]['base'] if 1 in T.bars else ''; o=Person(); self.ok(o('/api/login',{'password':'admin-prueba-1'})); P='/api/pos/'
  page=self.ok(Person()('/cliente')); self.assertIn('id="staffLink"',page); self.assertIn('/vendedores',page); other=self.ok(Person()(T.bars[2]['base'])); self.assertIn(T.bars[2]['base']+'/pos',other); self.assertNotIn('/vendedores',other.split('const GATE')[0].split('sellerLink')[0])
  new={'name':'Luisa Barra','username':'luisa','role':'mesero','password':'clave-segura-1'}
  self.ok(o(P+'user',{**new,'username':'l u'}),400); self.ok(o(P+'user',{**new,'password':'corta'}),400); self.ok(o(P+'user',{**new,'password':'luisa-12345'}),400); self.ok(o(P+'user',new)); self.ok(o(P+'user',{**new,'name':'Otra Luisa'}),409); self.ok(o(P+'user',{**new,'username':'luisa2'}),409)
  u=next(x for x in self.ok(o(P+'users'))['items'] if x['username']=='luisa'); self.assertFalse({'pin','password'}&set(u))
  c=sqlite3.connect(DATA+'/rockola.db',timeout=10); self.assertNotIn('clave-segura-1',str(c.execute('SELECT * FROM pos_users').fetchall()))
  e=Person(); self.ok(e(P+'login',{'username':'luisa','password':'otra-clave-1'}),403); self.ok(e(P+'login',{'password':'clave-segura-1'}),403); self.ok(e(P+'login',{'username':'LUISA','password':'clave-segura-1'})); self.assertIn('HttpOnly',e.headers['Set-Cookie'])
  me=self.ok(e(P+'me'))['user']; self.assertEqual((me['name'],me['admin']),('Luisa Barra',False)); self.assertEqual(set(me['perms']),{'ventas','pedidos','mesas'})
  # Solo sus funciones, solo su bar y ningún panel
  for a,d in (('users',None),('log',None),('report',None),('user',new),('product',{'name':'X1','price':1}),('cash_open',{'base':0}),('config',{'name':'Hola bar'})): self.assertIn(e(P+a,d)[0],(403,),a)
  self.assertIn(Person()(T.bars[2]['base']+P+'login',{'username':'luisa','password':'clave-segura-1'})[0],(403,)); self.assertIn(e(T.bars[2]['base']+P+'me')[0],(401,403))
  for x in ('/api/admin/clients','/api/super/state','/api/owner/state','/api/admin/stats','/api/vendedor/state'): self.assertIn(e(x)[0],(401,403),x)
  # Su venta queda a su nombre
  self.ok(e(P+'charge',{'key':'emp-1','place':'7','amount':5000})); r=c.execute("SELECT actor FROM pos_items ORDER BY id DESC LIMIT 1").fetchone(); self.assertEqual(r[0],'Luisa Barra')
  # Al entrar en un equipo con sesión de administrador, esa sesión se cierra
  shared=Person(); self.ok(shared('/api/login',{'password':'admin-prueba-1'})); self.ok(shared(P+'login',{'username':'luisa','password':'clave-segura-1'})); self.assertNotIn('session',shared.jar); self.assertFalse(self.ok(shared('/api/state'))['admin']); self.assertEqual(self.ok(shared(P+'me'))['user']['name'],'Luisa Barra')
  # Editar, restablecer, desactivar y activar surten efecto al instante
  self.ok(o(P+'user',{'id':u['id'],'name':'Luisa Barra','username':'luisa','role':'mesero','perms':['pedidos']})); self.assertEqual(self.ok(e(P+'me'))['user']['perms'],['pedidos']); self.ok(e(P+'charge',{'key':'emp-2','place':'7','amount':5000}),403)
  self.ok(o(P+'user',{'id':u['id'],'reset':True,'password':'nueva-segura-2'})); self.ok(e(P+'me'),401); self.ok(e(P+'login',{'username':'luisa','password':'clave-segura-1'}),403); self.ok(e(P+'login',{'username':'luisa','password':'nueva-segura-2'}))
  self.ok(o(P+'user',{'id':u['id'],'toggle':True})); self.ok(e(P+'me'),401); self.ok(e(P+'login',{'username':'luisa','password':'nueva-segura-2'}),403); self.ok(o(P+'user',{'id':u['id'],'toggle':True})); self.ok(e(P+'login',{'username':'luisa','password':'nueva-segura-2'}))
  # Un empleado administrador no toca a otros administradores ni sus propios permisos
  self.ok(o(P+'user',{'name':'Jefe Piso','username':'jefep','role':'administrador','password':'clave-jefe-01'})); j=Person(); self.ok(j(P+'login',{'username':'jefep','password':'clave-jefe-01'})); ji=next(x for x in self.ok(j(P+'users'))['items'] if x['username']=='jefep')['id']
  self.ok(j(P+'user',{'id':ji,'name':'Jefe Piso','username':'jefep','role':'administrador'}),403); self.ok(j(P+'user',{'id':ji,'reset':True,'password':'clave-jefe-02'}),403); self.ok(j(P+'user',{'name':'Nuevo Jefe','username':'nuevoj','role':'administrador','password':'clave-jefe-01'}),403); self.assertIn(j('/api/admin/clients')[0],(401,403))
  # Las claves antiguas, sin usuario, siguen entrando hasta que se les cree contraseña
  import hashlib as h; salt=c.execute("SELECT value FROM settings WHERE key='pos_salt'").fetchone()[0]
  with c: c.execute("INSERT INTO pos_users(name,role,perms,pin,created) VALUES('Antiguo','mesero','[\"ventas\"]',?,1)",(h.pbkdf2_hmac('sha256',b'vieja-1',bytes.fromhex(salt),100000).hex(),))
  self.ok(Person()(P+'login',{'password':'vieja-1'}))
  acts=[r[0] for r in c.execute('SELECT action FROM pos_log')]; 
  for x in ('Creó empleado','Editó empleado','Restableció contraseña','Desactivó empleado','Activó empleado','Ingreso fallido de empleado','Inició sesión'): self.assertIn(x,acts)
  for _ in range(9): last=Person()(P+'login',{'username':'jefep','password':'mala-mala'})[0]
  self.assertEqual(last,429); c.close(); stop(); start()
 def test_20h_vendedores(self):
  V='/api/vendedor/'; X='/api/super/'; mk=lambda n:self.ok(SU(X+'seller_create',{'name':'Vende '+n.title(),'username':n,'password':'temporal-2026','city':'Cali'}))['id']
  self.ok(Person()(X+'seller_create',{'name':'Intruso Uno','username':'intruso','password':'temporal-2026'}),401); self.ok(SU(X+'seller_create',{'name':'Corta Clave','username':'cortac','password':'corta'}),400)
  ia,ib=mk('ana'),mk('beto'); self.ok(SU(X+'seller_create',{'name':'Ana Dos','username':'ana','password':'temporal-2026'}),409)
  def enter(u,p='temporal-2026'): x=Person(); self.ok(x(V+'login',{'username':u,'password':p})); return x
  a=enter('ana'); self.assertIn('HttpOnly',a.headers['Set-Cookie']); st=self.ok(a(V+'state')); self.assertTrue(st['must_change']); self.assertNotIn('prospects',st); good={'bar':'La Rumba','owner':'Pedro Pérez','phone':'300 111 2233','city':'Medellín','address':'Calle 10 # 5-20','consent':True}; self.ok(a(V+'prospect',good),403)
  self.ok(a(V+'password',{'current':'mala','password':'propia-segura-1'}),403); self.ok(a(V+'password',{'current':'temporal-2026','password':'propia-segura-1'})); b=enter('beto'); self.ok(b(V+'password',{'current':'temporal-2026','password':'propia-segura-2'}))
  self.ok(a(V+'prospect',{**good,'consent':False}),400); self.ok(a(V+'prospect',{**good,'phone':'123'}),400); self.ok(a(V+'prospect',good)); self.ok(a(V+'prospect',good),409); self.ok(b(V+'prospect',{**good,'bar':'LA RUMBA','city':'medellin','phone':'3009998877'}),409)
  pid=self.ok(a(V+'state'))['prospects'][0]['id']; day=time.strftime('%Y-%m-%d',time.gmtime(time.time()-18000)); visit={'prospect':pid,'kind':'demostracion','day':day,'note':'Vio el POS'}
  # Un vendedor no ve ni toca lo del otro
  self.assertEqual(self.ok(b(V+'state'))['prospects'],[])
  for act,d in (('prospect',{**good,'id':pid}),('visit',visit),('discard',{'prospect':pid}),('affiliate',{'prospect':pid,'plan':'PREMIUM'})): self.ok(b(V+act,d),404)
  self.ok(a(V+'visit',visit)); self.ok(a(V+'visit',{**visit,'day':'2999-01-01'}),400); self.ok(a(V+'affiliate',{'prospect':pid,'plan':'NO EXISTE'}),400); self.ok(a(V+'affiliate',{'prospect':pid,'plan':'PREMIUM'})); self.ok(a(V+'affiliate',{'prospect':pid,'plan':'PREMIUM'}),409)
  # Ni aprobar, ni pagar, ni ver paneles
  for act in ('seller_approve','seller_pay','seller_tiers','seller_void'): self.ok(a(X+act,{'seller':ia}),401); self.ok(a(V+act,{'seller':ia}),404)
  for x in ('/api/super/state','/api/super/seller?id=%d'%ia,'/api/admin/clients','/api/owner/state','/api/pos/me'): self.assertIn(a(x)[0],(401,403),x)
  # 23 afiliaciones: comisiona solo desde la 21 y solo con pago aprobado
  now=int(time.time()); plan=sql('SELECT id FROM plans')[0]['id']; bars=[self.ok(SU(X+'onboard',{'name':'Venta %d'%i,'plan':plan,'cycle':'mensual','trial':False,'owner_name':'Dueño %d'%i}))['bar'] for i in range(24)]
  paid=lambda bar,amount=100000:sql("INSERT INTO payments(reference,bar_id,plan_id,cycle,amount,method,status,created,paid_at) VALUES(?,?,?,'mensual',?,'Manual','aprobado',?,?)",'T-%d-%d'%(bar,time.time_ns()),bar,plan,amount,now,now)
  aff=lambda:self.ok(a(V+'state'))['affiliations']; self.ok(SU(X+'seller_approve',{'affiliation':aff()[0]['id'],'bar':999999}),400); self.ok(SU(X+'seller_approve',{'affiliation':aff()[0]['id'],'bar':bars[0]})); self.assertEqual(self.ok(a(V+'state'))['totals']['paid'],0); paid(bars[0]); self.assertEqual(self.ok(a(V+'state'))['totals']['paid'],1)
  for i in range(1,23):
   self.ok(a(V+'prospect',{**good,'bar':'Bar %d'%i,'phone':'31000000%02d'%i})); p=self.ok(a(V+'state'))['prospects'][0]['id']; self.ok(a(V+'affiliate',{'prospect':p,'plan':'PREMIUM'})); x=aff()[0]['id']
   if i==1: self.ok(SU(X+'seller_approve',{'affiliation':x,'bar':bars[0]}),409)   # un bar no cuenta dos veces
   self.ok(SU(X+'seller_approve',{'affiliation':x,'bar':bars[i]}))
   if i<22: paid(bars[i])
  s=self.ok(a(V+'state')); self.assertEqual((s['totals']['approved'],s['totals']['paid'],s['totals']['generated']),(23,22,0))   # sin tabla no se inventan comisiones
  T1=[{'to':21,'kind':'valor','value':30000},{'to':100,'kind':'porcentaje','value':40},{'to':None,'kind':'valor','value':70000}]
  for bad in ([],[{'to':50,'kind':'valor','value':1}],[{'to':20,'kind':'valor','value':1},{'to':None,'kind':'valor','value':1}],[{'to':None,'kind':'porcentaje','value':101}],[{'to':None,'kind':'valor','value':0}]): self.ok(SU(X+'seller_tiers',{'tiers':bad}),400)
  self.ok(SU(X+'seller_tiers',{'tiers':T1})); s=self.ok(a(V+'state')); self.assertEqual([(m['number'],m['amount'],m['status']) for m in s['commissions']],[(22,40000,'pendiente'),(21,30000,'pendiente')])
  for _ in range(3): self.ok(a(V+'state')); state()
  self.assertEqual(len(self.ok(a(V+'state'))['commissions']),2); paid(bars[0]); self.assertEqual(self.ok(a(V+'state'))['totals']['paid'],22)   # la mensualidad siguiente no es otra afiliación
  # Pago: total exacto, una sola vez y solo las suyas
  ids=[m['id'] for m in s['commissions']]; pay={'seller':ia,'commissions':ids,'expected':70000,'method':'Transferencia','reference':'4821'}
  self.ok(SU(X+'seller_pay',{**pay,'expected':1}),409); self.ok(SU(X+'seller_pay',{**pay,'seller':ib}),409); self.ok(SU(X+'seller_pay',{**pay,'commissions':ids+ids[:1]}),400)
  got=[]; threads=[threading.Thread(target=lambda:got.append(SU(X+'seller_pay',pay)[0])) for _ in range(4)]; [t.start() for t in threads]; [t.join() for t in threads]; self.assertEqual(sorted(got),[200,409,409,409])
  s=self.ok(a(V+'state')); self.assertEqual((s['totals']['pending'],s['totals']['settled'],len(s['payouts'])),(0,70000,1)); self.ok(SU(X+'seller_void',{'seller':ia,'commission':ids[0],'reason':'prueba'}),409)
  for q in ('UPDATE seller_commissions SET amount=1','UPDATE seller_payouts SET amount=1','DELETE FROM seller_payouts','DELETE FROM seller_commissions',"UPDATE seller_commissions SET status='pendiente'"): self.assertRaises(sqlite3.IntegrityError,sql,q)
  # Si el pago del bar se anula, su comisión pendiente también
  paid(bars[22]); self.assertEqual(self.ok(a(V+'state'))['totals']['pending'],40000); sql("UPDATE payments SET status='anulado' WHERE bar_id=?",bars[22]); s=self.ok(a(V+'state')); self.assertEqual((s['totals']['pending'],s['commissions'][0]['status']),(0,'anulada'))
  # Sin límite después de 100, y el tramo correcto en cada borde
  sys.path.insert(0,ROOT); import vendedores
  pick=lambda n:next(t['value'] for t in json.loads(sql("SELECT value FROM platform_settings WHERE key='commission_tiers'")[0]['value']) if n>=t['from'] and (t['to'] is None or n<=t['to'])); self.assertEqual([pick(n) for n in (21,22,100,101,5000)],[30000,40,40,70000,70000])
  # Central: ve todo; suspender corta la sesión al instante
  S=state()['sellers']; self.assertEqual((S['totals']['approved'],len(S['team'])),(23,2)); self.ok(SU(X+'seller_status',{'seller':ia,'status':'suspendido'})); self.ok(a(V+'state'),401); self.ok(Person()(V+'login',{'username':'ana','password':'propia-segura-1'}),403); self.ok(SU(X+'seller_status',{'seller':ia,'status':'activo'})); a=enter('ana','propia-segura-1')
  self.ok(SU(X+'seller_password',{'seller':ia,'password':'temporal-nueva'})); self.ok(a(V+'state'),401); self.assertTrue(self.ok(enter('ana','temporal-nueva')(V+'state'))['must_change'])
  log=[x['action'] for x in self.ok(SU(X+'seller?id=%d'%ia))['log']]
  for w in ('Registró pago de comisiones','Aprobó afiliación','Cambió el estado','Comisión generada'): self.assertIn(w,log)
 def test_20i_fila_y_prioridades(self):
  stop(); start({'YOUTUBE_API_KEY':'clave-simulada'})
  try: self.fila()
  finally: stop(); start()
 def fila(self):
  bars=[]
  for n in (6,7):
   r=self.ok(SU('/api/super/onboard',{'name':'Bar Fila %d'%n,'plan':T.P['premium']['id'],'owner_name':'Dueño %d'%n})); o=Person(); self.ok(o('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-dueno-%d'%n,'invite':True})); self.ok(o('/api/owner/login',{'login':r['username'],'password':'clave-dueno-%d'%n})); bars.append((o,'/bar/'+r['slug'],DATA+'/bares/%d/rockola.db'%r['bar']))
  (A,B,F),(A2,B2,F2)=bars; c=sqlite3.connect(F,timeout=10); c.row_factory=sqlite3.Row
  def client(b,phone,name,mesa):
   p=Person(); self.ok(p(b+'/api/access',{'phone':phone,'name':name,'mesa':mesa})); return p
  ana=client(B,'3005550001','Ana Ruiz','4'); leo=client(B,'3005550002','Leo Gil','9'); otro=client(B2,'3005550003','Eva Paz','4')
  for who,b,ph in ((A,B,'3005550001'),(A,B,'3005550002'),(A2,B2,'3005550003')): self.ok(who(b+'/api/credits',{'phone':ph,'amount':20}))
  vid=lambda n:('v%010d'%n); ask=lambda p,n,b=B:p(b+'/api/request',{'video':vid(n)}); adm=lambda n,mode='priority':A(B+'/api/admin/play',{'video':vid(n),'mode':mode})
  S=lambda p=A,b=B:self.ok(p(b+'/api/state')); now=lambda:next((x['video'] for x in S()['requests'] if x['status']=='playing'),None); line=lambda p=A,b=B:[x['video'] for x in S(p,b)['requests'] if x['status']=='queued']; V=lambda *n:[vid(x) for x in n]
  end=lambda:self.ok(A(B+'/api/control',{'action':'finish','id':int(S()['current'])})); started=lambda:c.execute("SELECT id,started FROM requests WHERE status='playing'").fetchall()
  # Automática con tres canciones: suena sola cuando no hay solicitudes.
  for n in (1,2,3): self.ok(A(B+'/api/admin/playlist',{'video':vid(n)}))
  self.ok(A(B+'/api/settings',{'autodj':True})); self.ok(Person()(B+'/api/tv/state')); self.assertIn(now(),V(1,2,3)); self.assertEqual(S()['requests'][0]['kind'],'AUTOMÁTICA'); was=[tuple(x) for x in started()]
  # El administrador pide con el automático sonando: a la fila, en todos los modos, sin cortar ni reiniciar.
  r=self.ok(adm(10)); self.assertEqual((r['playing'],r['position']),(False,1)); self.ok(adm(11)); self.ok(adm(12,'replace')); self.assertEqual(line(),V(10,11,12)); self.assertEqual([tuple(x) for x in started()],was)
  # Los clientes van antes aunque pidan después; entre ellos, por orden de llegada.
  self.assertEqual(self.ok(ask(ana,20))['position'],1); self.assertEqual(self.ok(ask(leo,21))['position'],2); self.assertEqual(self.ok(ask(ana,22))['position'],3); self.assertEqual(line(),V(20,21,22,10,11,12))
  self.assertEqual(self.ok(adm(13,'next'))['position'],4); self.assertEqual(line(),V(20,21,22,13,10,11,12))
  # Sin repetidas: ni la del cliente, ni la propia, ni la que suena.
  for x in (20,10): self.assertEqual(adm(x)[0],409)
  self.assertIn('mesa 4',adm(20)[1]['error']); self.assertEqual(adm(20,'next')[0],409); self.assertEqual(ask(leo,20)[0],409); self.assertEqual(self.ok(adm(11,'next'))['position'],4); self.assertEqual(line(),V(20,21,22,11,13,10,12)); self.assertEqual(ask(leo,int(now()[1:]))[0],409)
  # Un cliente pide una que el administrador tenía: queda solo la del cliente, antes que las del administrador, y se cobra una vez.
  before=self.ok(leo(B+'/api/state'))['me']['credits']; self.assertEqual(self.ok(ask(leo,12))['position'],4); self.assertEqual(line(),V(20,21,22,12,11,13,10)); self.assertEqual(before-self.ok(leo(B+'/api/state'))['me']['credits'],S()['cost'])
  # Subir, bajar o poner de primera no salta la prioridad ni corta la canción.
  idof=lambda n:next(x['id'] for x in S()['requests'] if x['video']==vid(n)); go=lambda a,n:A(B+'/api/control',{'action':a,'id':idof(n)})
  for act,n in (('up',11),('play',10),('down',12)): go(act,n)
  self.assertEqual(line(),V(20,21,22,12,10,11,13)); self.ok(go('play',21)); self.assertEqual(line(),V(21,20,22,12,10,11,13)); self.assertEqual([tuple(x) for x in started()],was)
  # Todos ven la misma fila: administrador, clientes, TV y empleados del POS. Los nombres solo los ve el personal.
  tv=self.ok(Person()(B+'/api/tv/state')); want=line(); self.assertEqual(line(ana),want); self.assertEqual(line(Person()),want); self.assertEqual([x['id'] for x in tv['queue']],[x['id'] for x in S()['requests'][1:]])
  P=self.ok(A(B+'/api/admin/music')); self.assertEqual([(x['kind'],x['name']) for x in P['queue'][1:]],[('CLIENTE','Leo Gil'),('CLIENTE','Ana Ruiz'),('CLIENTE','Ana Ruiz'),('CLIENTE','Leo Gil')]+[('ADMINISTRADOR',None)]*3); self.assertEqual(P['queue'][5]['asked_by'],'Dueño 6'); self.assertTrue(P['autodj'])
  self.ok(A(B+'/api/pos/user',{'name':'Tomás','username':'tomas','role':'mesero','password':'mesero-2026'})); w=Person(); self.ok(w(B+'/api/pos/login',{'username':'tomas','password':'mesero-2026'})); m=self.ok(w(B+'/api/pos/music')); self.assertEqual([x['id'] for x in m['queue']],[x['id'] for x in P['queue']]); self.assertNotIn('phone',json.dumps(m)); self.assertEqual(Person()(B+'/api/pos/music')[0],401)
  for p in (S(ana),tv): self.assertNotIn('Ruiz',json.dumps(p['requests'] if 'requests' in p else p['queue'])); self.assertNotIn('Dueño',json.dumps(p.get('requests') or p['queue']))
  # El otro bar tiene su propia fila.
  self.assertEqual(line(A2,B2),[]); self.ok(ask(otro,20,B2)); self.ok(Person()(B2+'/api/tv/state')); self.assertEqual([x['video'] for x in S(A2,B2)['requests']],V(20)); self.assertEqual(line(),want); self.assertNotEqual(A2(B+'/api/admin/play',{'video':vid(40),'mode':'priority'})[0],200)
  # Se cierran todas, en orden, y vuelve la automática. Un cliente que llega a mitad pasa antes que el administrador.
  heard=[]
  for i in range(5): end(); heard.append(now())
  self.assertEqual(heard,V(21,20,22,12,10)); self.ok(ask(ana,23)); self.assertEqual(line(),V(23,11,13)); end(); self.assertEqual(now(),vid(23)); end(); self.assertEqual(now(),vid(11)); end(); end(); self.assertIn(now(),V(1,2,3)); self.assertEqual(line(),[])
  # El mismo final avisado por dos equipos a la vez avanza una sola vez.
  self.ok(ask(ana,24)); self.ok(ask(ana,25)); cur=int(S()['current']); ts=[threading.Thread(target=lambda:A(B+'/api/control',{'action':'finish','id':cur})) for _ in range(6)]; [x.start() for x in ts]; [x.join() for x in ts]; self.assertEqual((now(),line()),(vid(24),V(25)))
  # Muchos pidiendo a la vez la misma canción: una sola en la fila.
  got=[]; ts=[threading.Thread(target=lambda p=p:got.append(p())) for p in [lambda:adm(30),lambda:ask(leo,30),lambda:adm(30),lambda:ask(ana,30),lambda:adm(30,'next')]]; [x.start() for x in ts]; [x.join() for x in ts]; self.assertEqual(line().count(vid(30)),1); self.assertEqual(next(x['kind'] for x in S()['requests'] if x['video']==vid(30)),'CLIENTE')
  # Automática en pausa: al terminar la fila queda en silencio, y una del administrador arranca de una vez.
  self.ok(A(B+'/api/settings',{'autodj':False}))
  while line(): end()
  end(); self.assertIsNone(now()); r=self.ok(adm(50)); self.assertTrue(r['playing']); self.assertEqual(now(),vid(50))
  # Reiniciar conserva la fila y lo que suena.
  self.ok(adm(51)); self.ok(ask(ana,52)); before=[(x['id'],x['status']) for x in S()['requests']]; stop(); start({'YOUTUBE_API_KEY':'clave-simulada'}); self.assertEqual([(x['id'],x['status']) for x in S()['requests']],before); self.assertEqual(line(),V(52,51)); c.close()
 def test_20j_editar_perfil(self):
  import base64
  PNG='data:image/png;base64,'+base64.b64encode(b'\x89PNG\r\n\x1a\n'+b'0'*300).decode(); JPG='data:image/jpeg;base64,'+base64.b64encode(b'\xff\xd8\xff'+b'1'*300).decode()
  bars=[]
  for n in (8,9):
   r=self.ok(SU('/api/super/onboard',{'name':'Bar Perfil %d'%n,'plan':T.P['premium']['id'],'owner_name':'Dueña %d'%n,'owner_username':'duena%d'%n})); o=Person(); self.ok(o('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-duena-%d'%n,'invite':True})); self.ok(o('/api/owner/login',{'login':'duena%d'%n,'password':'clave-duena-%d'%n})); bars.append((o,'/bar/'+r['slug'],r['bar']))
  (O,B,bid),(O2,B2,bid2)=bars; val=lambda v:{x['k']:x['value'] for x in v['fields']}; get=lambda who,u:self.ok(who(u))
  # Sin sesión no hay perfil, y la sesión de uno no abre el de otro.
  for u in ('admin','bar','empleado','cliente'): self.assertEqual((Person()(B+'/api/perfil/'+u)[0],Person()(B+'/api/perfil/'+u,{'name':'Intruso'})[0]),(401,401),u)
  for u in ('/api/owner/perfil','/api/vendedor/perfil','/api/super/perfil','/api/super/perfil_de?tipo=bar&id=1'): self.assertEqual(Person()(u)[0],401,u)
  self.assertEqual(O2(B+'/api/perfil/admin')[0],401); self.assertEqual(O2(B+'/api/perfil/bar',{'name':'Robado'})[0],401)
  # Propietaria: guarda en la base, y lo que no le toca se ignora.
  oid=next(x['id'] for x in state()['owners'] if x['username']=='duena8'); c=platform(); before=dict(c.execute('SELECT * FROM owners WHERE id=?',(oid,)).fetchone())
  self.ok(O('/api/owner/perfil',{'name':'Ana María Ruiz','phone':'300 111 2233','photo':PNG,'perms':'','role':'super','bar_id':bid2,'active':0,'id':1})); after=dict(c.execute('SELECT * FROM owners WHERE id=?',(oid,)).fetchone())
  self.assertEqual({k for k in after if after[k]!=before[k]},{'name','phone'}); v=get(O,'/api/owner/perfil'); self.assertEqual((val(v)['name'],val(v)['phone'],v['photo']),('Ana María Ruiz','300 111 2233',PNG)); self.assertEqual(get(O,B+'/api/perfil/admin'),v)
  for d,code in (({'username':'nuevo8'},403),({'username':'nuevo8','current':'mala'},403),({'username':'duena9','current':'clave-duena-8'},409),({'username':'superadmin','current':'clave-duena-8'},409),({'username':'a b','current':'clave-duena-8'},400),({'email':'malo','current':'clave-duena-8'},400),({'phone':'abc'},400),({'name':'A'},400),({'photo':'data:image/png;base64,'+base64.b64encode(b'<svg>').decode()},400),({'password':'corta','current':'clave-duena-8'},400),({'password':'clave-duena-8','current':'clave-duena-8'},400)): self.assertEqual(O('/api/owner/perfil',d)[0],code,d)
  other=Person(); self.ok(other('/api/owner/login',{'login':'duena8','password':'clave-duena-8'}))
  self.ok(O('/api/owner/perfil',{'username':'ana.ruiz','email':'ana@bar8.co','password':'otra-clave-larga','current':'clave-duena-8'})); self.ok(O('/api/owner/state')); self.assertEqual(other('/api/owner/state')[0],401)
  self.assertEqual(Person()('/api/owner/login',{'login':'duena8','password':'otra-clave-larga'})[0],403); self.ok(Person()('/api/owner/login',{'login':'ana.ruiz','password':'otra-clave-larga'})); r=c.execute('SELECT password,email_verified FROM owners WHERE id=?',(oid,)).fetchone(); self.assertNotIn('otra-clave',r['password']); self.assertEqual(r['email_verified'],0)
  # Datos del bar: la dueña y su administrador sí; sin permiso de configuración, no; el otro bar no cambia.
  self.ok(O(B+'/api/perfil/bar',{'name':'Bar Ocho','address':'Calle 1','phone':'6011234567','phone2':'3001112233','hours':'Jueves a sábado','about':'Rumba crossover','photo':JPG,'logo':PNG,'status':'x','off':'pos','slug':'otro','plan_id':1})); b=c.execute('SELECT * FROM bars WHERE id=?',(bid,)).fetchone()
  self.assertEqual((b['name'],b['phone2'],b['hours'],b['about'],b['off'],b['status'],'/bar/'+b['slug']),('Bar Ocho','3001112233','Jueves a sábado','Rumba crossover','','active',B)); self.assertEqual(c.execute('SELECT name FROM bars WHERE id=?',(bid2,)).fetchone()[0],'Bar Perfil 9'); self.assertEqual(get(O,'/api/owner/perfil_bar')['photo'],JPG)
  u=next(x for x in state()['owners'] if x['id']==oid); base={'owner':oid,'bar':bid,'name':u['name'],'username':u['username'],'email':u['email']}; self.ok(SU('/api/super/owner_update',{**base,'perms':['pos','clientes']})); self.assertEqual((O('/api/owner/perfil_bar',{'name':'No'})[0],O(B+'/api/perfil/bar',{'name':'No'})[0]),(403,401)); self.ok(O('/api/owner/perfil',{'phone':'3009998877'})); self.ok(SU('/api/super/owner_update',{**base,'perms':u['perms']}))
  # Administradores del bar: cada uno edita lo suyo y cambiar la clave no saca al compañero.
  for n in ('jefe','jefa'): self.ok(SU('/api/super/admin_create',{'bar':bid,'admin_name':'Admin '+n,'username':n,'password':'secreta-2026'}))
  J,K,J2=Person(),Person(),Person()
  for p,n in ((J,'jefe'),(K,'jefa'),(J2,'jefe')): self.ok(p(B+'/api/login',{'username':n,'password':'secreta-2026'}))
  self.assertEqual(J(B+'/api/perfil/admin',{'username':'jefa','current':'secreta-2026'})[0],409); self.ok(J(B+'/api/perfil/admin',{'name':'Jorge Díaz','email':'jorge@x.co','photo':JPG,'username':'jorge','password':'nueva-2026','current':'secreta-2026','active':0,'bar_id':1})); self.assertEqual((val(get(J,B+'/api/perfil/admin'))['name'],val(get(K,B+'/api/perfil/admin'))['name']),('Jorge Díaz','Admin jefa')); self.assertEqual(J2(B+'/api/perfil/admin')[0],401); self.ok(Person()(B+'/api/login',{'username':'jorge','password':'nueva-2026'})); self.ok(K(B+'/api/perfil/bar',{'about':'Karaoke'}))
  # El superadministrador dentro de un bar no se confunde con sus administradores.
  self.ok(SU('/api/super/enter',{'bar':bid})); self.assertEqual(SU(B+'/api/perfil/admin')[0],409); self.ok(SU(B+'/api/perfil/bar'))
  # Empleado: edita sus datos, no su rol, sus permisos ni el nombre que firma las ventas.
  self.ok(O(B+'/api/pos/user',{'name':'Tina','username':'tina','role':'mesero','password':'turno-2026'})); self.ok(O(B+'/api/pos/user',{'name':'Memo','username':'memo','role':'cajero','password':'turno-2027'})); E,E2=Person(),Person(); self.ok(E(B+'/api/pos/login',{'username':'tina','password':'turno-2026'})); self.ok(E2(B+'/api/pos/login',{'username':'memo','password':'turno-2027'}))
  self.ok(E(B+'/api/perfil/empleado',{'full_name':'Cristina Gómez Paz','phone':'3012223344','email':'tina@x.co','current':'turno-2026','photo':PNG,'name':'Memo','role':'administrador','perms':'["finanzas"]'})); d=bar_db(bid); r=dict(d.execute("SELECT * FROM pos_users WHERE username='tina'").fetchone()); self.assertEqual((r['name'],r['role'],r['full_name'],r['phone']),('Tina','mesero','Cristina Gómez Paz','3012223344')); self.assertNotIn('finanzas',r['perms'])
  self.assertEqual(E(B+'/api/perfil/empleado',{'username':'memo','current':'turno-2026'})[0],409); self.assertEqual(E(B+'/api/perfil/admin')[0],401); self.assertEqual(E(B+'/api/pos/user',{'id':r['id'],'name':'Tina','username':'tina','role':'administrador'})[0],403); self.ok(E(B+'/api/perfil/empleado',{'password':'noche-2028','current':'turno-2026'})); self.ok(E(B+'/api/pos/me')); self.ok(Person()(B+'/api/pos/login',{'username':'tina','password':'noche-2028'})); self.assertEqual(val(get(E2,B+'/api/perfil/empleado'))['full_name'],'Memo')
  # El administrador gestiona a sus empleados; editar sin mandar la ficha no la borra.
  U=lambda:next(x for x in self.ok(O(B+'/api/pos/users'))['items'] if x['id']==r['id']); self.ok(O(B+'/api/pos/user',{'id':r['id'],'name':'Tina','username':'tina','role':'mesero'})); self.assertEqual((U()['full_name'],U()['photo']),('Cristina Gómez Paz',PNG)); self.ok(O(B+'/api/pos/user',{'id':r['id'],'name':'Tina','username':'tina','role':'mesero','full_name':'Cristina G. Paz','phone':'3010000000','photo':''})); self.assertEqual((U()['full_name'],U()['phone'],U()['photo']),('Cristina G. Paz','3010000000',''))
  # El dueño no puede tomar el nombre con el que firma un empleado.
  self.assertEqual(O('/api/owner/perfil',{'name':'Tina'})[0],409); self.ok(O(B+'/api/pos/user',{'name':'Luis Mora','username':'luis','role':'mesero','password':'turno-2029'})); self.assertEqual(O('/api/owner/perfil',{'name':'luis mora'})[0],409)
  # Cliente: datos, contraseña opcional y cambio de número sin perder créditos ni historial.
  C,C2=Person(),Person(); self.ok(C(B+'/api/access',{'phone':'3105550001','name':'Eva Luz','mesa':'3'})); self.ok(C2(B+'/api/access',{'phone':'3105550002','name':'Otro Más','mesa':'4'})); self.ok(O(B+'/api/credits',{'phone':'3105550001','amount':7})); money=self.ok(C(B+'/api/state'))['me']['credits']
  self.ok(C(B+'/api/my/songs',{'video':'abcdefghijk','title':'Tema'})); self.ok(C(B+'/api/perfil/cliente',{'name':'Eva Luz Marín','email':'eva@x.co','photo':JPG,'credits':999,'blocked':0,'mesa':'99'})); m=self.ok(C(B+'/api/state'))['me']; self.assertEqual((m['name'],m['credits'],m['mesa']),('Eva Luz Marín',money,'3')); self.assertEqual(self.ok(C(B+'/api/perfil/cliente'))['bar']['name'],'Bar Ocho')
  self.assertEqual(C2(B+'/api/perfil/cliente',{'email':'eva@x.co'})[0],409); self.assertEqual(C(B+'/api/perfil/cliente',{'phone':'3105550002'})[0],409); self.assertEqual(C(B+'/api/perfil/cliente',{'phone':'12'})[0],400)
  self.ok(C(B+'/api/perfil/cliente',{'phone':'3105550009','password':'luna-26'})); m=self.ok(C(B+'/api/state'))['me']; self.assertEqual((m['phone'],m['credits'],m['name']),('573105550009',money,'Eva Luz Marín')); self.assertEqual(len(self.ok(C(B+'/api/my/songs'))['items']),1); self.assertEqual(self.ok(C(B+'/api/perfil/cliente'))['photo'],JPG); self.assertEqual(d.execute("SELECT COUNT(*) FROM credits WHERE phone='573105550001'").fetchone()[0],0)
  X=Person(); r=X(B+'/api/access',{'phone':'3105550009','name':'Ladrón','mesa':'9'}); self.assertEqual((r[0],r[1]['clave']),(403,True)); self.assertEqual(X(B+'/api/access',{'phone':'3105550009','name':'Ladrón','mesa':'9','clave':'no'})[0],403); self.ok(X(B+'/api/access',{'phone':'3105550009','name':'Eva','mesa':'9','clave':'luna-26'})); self.assertEqual(C(B+'/api/perfil/cliente',{'phone':'3105550010'})[0],403)
  self.assertEqual(C2(B+'/api/admin/unlock',{'phone':'3105550009'})[0],401); self.assertTrue(self.ok(O(B+'/api/admin/client_detail?phone=573105550009'))['client']['locked']); self.ok(O(B+'/api/admin/unlock',{'phone':'3105550009'})); self.ok(Person()(B+'/api/access',{'phone':'3105550009','name':'Eva','mesa':'9'}))
  # Vendedor.
  self.ok(SU('/api/super/seller_create',{'name':'Vera Sol','username':'vera','phone':'','city':'Cali','password':'temporal-2026'})); V=Person(); self.ok(V('/api/vendedor/login',{'username':'vera','password':'temporal-2026'})); self.assertEqual(V('/api/vendedor/perfil')[0],401); self.assertEqual(V('/api/vendedor/perfil',{'name':'Antes De Tiempo'})[0],401); self.ok(V('/api/vendedor/password',{'current':'temporal-2026','password':'propia-larga-1'}))
  self.ok(V('/api/vendedor/perfil',{'name':'Vera Sol Díaz','email':'vera@x.co','city':'Pasto','photo':PNG,'status':'inactivo','password':'propia-larga-2','current':'propia-larga-1'})); v=get(V,'/api/vendedor/perfil'); self.assertEqual((val(v)['name'],val(v)['city'],v['photo']),('Vera Sol Díaz','Pasto',PNG)); self.assertEqual(c.execute("SELECT status FROM sellers WHERE username='vera'").fetchone()[0],'activo')
  # El superadministrador gestiona las fichas de todos, sin tocar contraseñas ni permisos por esta vía.
  for tipo,i in (('propietario',oid),('administrador',c.execute("SELECT id FROM bar_admins WHERE username='jefa'").fetchone()[0]),('vendedor',c.execute("SELECT id FROM sellers WHERE username='vera'").fetchone()[0])):
   tab={'propietario':'owners','administrador':'bar_admins','vendedor':'sellers'}[tipo]; q=lambda:dict(c.execute('SELECT * FROM '+tab+' WHERE id=?',(i,)).fetchone()); a=q(); self.assertIsNone(get(SU,'/api/super/perfil_de?tipo=%s&id=%d'%(tipo,i))['password']); self.ok(SU('/api/super/perfil_de',{'tipo':tipo,'id':i,'phone':'6012345678','password':'intento-largo-99','perms':''})); z=q(); self.assertEqual({k for k in z if z[k]!=a[k]},{'phone'})
  self.ok(SU('/api/super/perfil_de',{'tipo':'bar','id':bid2,'about':'Desde el centro'})); self.assertEqual(SU('/api/super/perfil_de?tipo=super&id=0')[0],404); self.assertEqual(O('/api/super/perfil_de',{'tipo':'bar','id':bid2,'about':'x'})[0],401); self.assertTrue(any(x['action']=='Editó el perfil de un propietario' for x in state()['audit']))
  # Las dos cuentas principales: cambian aquí y la variable de Railway sirve de rescate.
  M=Person(); self.ok(M('/api/login',{'password':ADMIN_KEY})); self.ok(M('/api/perfil/admin',{'name':'Carlos Dueño','photo':JPG,'username':'carlos','password':'panel-nuevo-26','current':ADMIN_KEY})); self.assertEqual(Person()('/api/login',{'password':ADMIN_KEY})[0],403); self.ok(Person()('/api/login',{'password':'panel-nuevo-26'})); self.ok(Person()('/api/login',{'username':'carlos','password':'panel-nuevo-26'}))
  self.assertEqual(SU('/api/super/perfil',{'password':'panel-nuevo-26','current':SUPER_KEY})[0],400); self.assertEqual(SU('/api/super/perfil',{'username':'gran.jefe','current':'no'})[0],403); G=Person(); self.ok(G('/api/super/login',{'username':'superadmin','password':SUPER_KEY}))
  self.ok(SU('/api/super/perfil',{'name':'Carlos A.','phone':'3000000000','username':'gran.jefe','password':'control-nuevo-26','current':SUPER_KEY})); self.ok(SU('/api/super/state')); self.assertEqual(G('/api/super/state')[0],401); self.assertEqual(Person()('/api/super/login',{'username':'superadmin','password':SUPER_KEY})[0],403); self.ok(Person()('/api/super/login',{'username':'gran.jefe','password':'control-nuevo-26'}))
  dump=' '.join(l for l in c.iterdump())+' '.join(l for l in d.iterdump())
  for x in ('control-nuevo-26','panel-nuevo-26','noche-2028','luna-26','nueva-2026','propia-larga-2'): self.assertNotIn(x,dump)
  stop(); start(); self.ok(Person()('/api/super/login',{'username':'gran.jefe','password':'control-nuevo-26'})); self.assertEqual(val(get(O,'/api/owner/perfil'))['name'],'Ana María Ruiz')
  stop(); start({'SUPERADMIN_PASSWORD':'rescate-super-26','ADMIN_PASSWORD':'rescate-admin-26'}); self.ok(Person()('/api/super/login',{'username':'superadmin','password':'rescate-super-26'})); self.ok(Person()('/api/login',{'password':'rescate-admin-26'})); self.assertEqual(Person()('/api/super/login',{'username':'gran.jefe','password':'control-nuevo-26'})[0],403)
  stop(); start(); c.close(); d.close(); q=platform()
  with q: q.execute('DELETE FROM main_accounts')
  q.close(); self.ok(SU('/api/super/login',{'username':'superadmin','password':SUPER_KEY}))
 def test_21_solicitudes(self):
  lead={'kind':'contratar','name':'Ana <b>Ruiz</b>','bar':'La Esquina','phone':'300 123 4567','plan':'PREMIUM','consent':True}; url='/api/sitio/solicitud'
  self.ok(Person()(url,lead),503)   # sin responsable identificado no se reciben datos
  self.ok(SU('/api/super/settings_save',{'legal_name':'Empresa de Prueba','email':'hola@x.co','whatsapp':'300 555 1234'})); self.assertIn('Empresa de Prueba',self.ok(Person()('/privacidad')))
  self.ok(Person()(url,{**lead,'consent':False}),400); self.ok(Person()(url,{**lead,'phone':'12'}),400); self.ok(Person()(url,{**lead,'web':'robot'})); self.assertEqual(state()['leads'],[])
  self.ok(Person()(url,lead)); L=state()['leads']; self.assertEqual(len(L),1); self.assertNotIn('<',L[0]['name']); self.ok(SU('/api/super/lead_status',{'lead':L[0]['id'],'status':'contactada'}))
  self.assertEqual([Person()(url,lead)[0] for _ in range(5)][-1],429); self.ok(SU('/api/super/lead_status',{'lead':L[0]['id'],'delete':True}))
 # ---- seguridad ----
 def test_22_cookies_cabeceras_y_claves(self):
  p=Person(); self.ok(p('/api/owner/login',{'login':T.bars[2]['user'],'password':'clave-dueno-2'})); c=p.headers['Set-Cookie']; self.assertIn('HttpOnly',c); self.assertIn('SameSite=Strict',c); self.assertEqual(p.headers['X-Frame-Options'],'DENY'); self.assertIn('frame-ancestors',p.headers['Content-Security-Policy'])
  a=Person(); self.ok(a('/api/login',{'password':'admin-prueba-1'})); db=sqlite3.connect(DATA+'/rockola.db'); tokens=[r[0] for r in db.execute('SELECT token FROM sessions')]; db.close(); self.assertNotIn(a.jar['session'],tokens); self.assertIn(hashlib.sha256(a.jar['session'].encode()).hexdigest(),tokens); self.ok(a('/api/logout',{})); self.assertFalse(self.ok(a('/api/state'))['admin'])
  dump=json.dumps(state(),ensure_ascii=False); self.assertNotIn('clave-dueno',dump); self.assertNotIn(EVENTS,dump); self.assertNotIn('prv_test',dump); self.assertTrue(all(':' in r['password'] and len(r['password'])==97 for r in sql('SELECT password FROM owners')))
 def test_22b_datos_de_acceso(self):
  b,other=T.bars[2],T.bars[3]; X='/api/super/'; me='super-prueba-123'; row=lambda i:sql('SELECT * FROM owners WHERE bar_id=?',T.bars[i]['id'])[0]; o=row(2); keep=row(3); body={'owner':o['id'],'bar':b['id']}
  for act,d in (('owner_temp',{}),('owner_password',{'password':'escrita-a-mano-1'}),('owner_invite',{}),('admin_reset',{'admin':1,'password':'otra-clave-9'})):
   self.ok(Person()(X+act,{**body,**d,'auth':me}),401); self.ok(b['owner'](X+act,{**body,**d,'auth':me}),401); self.ok(SU(X+act,{**body,**d}),403)
  self.assertEqual(row(2)['password'],o['password']); stop(); start()   # el freno de intentos vive en memoria
  self.ok(SU(X+'owner_temp',{**body,'bar':other['id'],'auth':me}),409)
  r=self.ok(SU(X+'owner_temp',{**body,'auth':me})); pw=r['password']; self.assertRegex(pw,r'^[a-z2-9]{4}(-[a-z2-9]{4}){2}$'); self.assertNotEqual(pw,self.ok(SU(X+'owner_temp',{**body,'auth':me}))['password'])
  pw=self.ok(SU(X+'owner_temp',{**body,'auth':me}))['password']; self.ok(b['owner']('/api/owner/state'),401)   # se cierran sus sesiones
  self.assertNotIn(pw,json.dumps(state(),ensure_ascii=False)); dump=b''.join(__import__('pathlib').Path(DATA,n).read_bytes() for n in os.listdir(DATA) if n.startswith('plataforma.db')); self.assertNotIn(pw.encode(),dump); self.assertEqual(len(row(2)['password']),97)
  p=Person(); self.ok(p('/api/owner/login',{'login':b['user'],'password':'clave-dueno-2'}),403); self.ok(p('/api/owner/login',{'login':b['user'],'password':pw})); s=self.ok(p('/api/owner/state')); self.assertTrue(s['must_change']); self.assertNotIn('bar',s); self.ok(p('/api/owner/pay_nequi',{}),403)
  self.ok(p('/api/owner/password',{'current':pw,'password':'clave-dueno-2'})); self.assertFalse(self.ok(p('/api/owner/state'))['must_change']); b['owner']=p
  self.assertEqual(row(3),keep); self.ok(other['owner']('/api/owner/state'))   # el otro bar no cambia
  a=[x for x in state()['audit'] if x['action']=='Generó contraseña temporal'][0]; self.assertIn('por superadmin',a['detail']); self.assertIn('IP',a['detail'])
  codes=[SU(X+'owner_temp',{**body,'auth':'mala'})[0] for _ in range(6)]; self.assertEqual((codes[0],codes[-1]),(403,429)); self.ok(SU(X+'owner_temp',{**body,'auth':me}),429); self.ok(p('/api/owner/state')); stop(); start()
 def test_22c_logo_desde_cada_perfil(self):
  import base64
  img=lambda n:'data:image/png;base64,'+base64.b64encode(b'\x89PNG\r\n\x1a\n'+bytes([n])*60).decode()
  row=lambda i:sql('SELECT * FROM bars WHERE id=?',i)[0]; same=lambda i,n:self.assertEqual(bytes(row(i)['logo']),base64.b64decode(img(n).split(',')[1]))
  b,other=T.bars[2],T.bars[3]; i=b['id']; o=b['owner']; X='/api/super/'; oid=sql('SELECT id FROM owners WHERE bar_id=?',i)[0]['id']; keep=row(other['id'])['logo']
  self.ok(o('/api/owner/perfil',{'logo':img(1)})); same(i,1); self.assertEqual(self.ok(o('/api/owner/perfil'))['logo'],img(1))
  self.ok(o('/api/owner/perfil',{'photo':'data:image/jpeg;base64,'+base64.b64encode(b'\xff\xd8\xff'+b'x'*40).decode()})); same(i,1)   # la foto personal no toca el logo
  self.ok(SU(X+'perfil_de',{'tipo':'propietario','id':oid,'logo':img(2)})); same(i,2)
  self.ok(SU(X+'perfil_de',{'tipo':'bar','id':i,'logo':img(3)})); same(i,3); self.assertEqual(row(other['id'])['logo'],keep)
  first=row(1)['logo']; self.assertTrue(self.ok(SU(X+'perfil'))['logo']); self.ok(SU(X+'perfil',{'logo':img(4)})); same(1,4); same(i,3)
  self.assertGreaterEqual(o('/api/owner/perfil',{'logo':'data:image/png;base64,aG9sYQ==','phone':'3000000000'})[0],400); same(i,3); self.assertNotEqual(self.ok(o('/api/owner/perfil'))['fields'][1]['value'],'3000000000')
  perms=sql('SELECT perms FROM owners WHERE id=?',oid)[0]['perms']
  with platform() as c: c.execute('UPDATE owners SET perms=? WHERE id=?',(perms.replace('configuracion','nada'),oid))
  self.assertNotIn('logo',self.ok(o('/api/owner/perfil'))); o('/api/owner/perfil',{'logo':img(5)}); same(i,3)   # sin permiso no se cambia
  with platform() as c: c.execute('UPDATE owners SET perms=? WHERE id=?',(perms,oid)); c.execute('UPDATE bars SET logo=? WHERE id=1',(first,))
 def test_22e_entrar_con_el_correo(self):
  ok=self.ok; X='/api/super/'; r=ok(SU(X+'onboard',{'name':'Bar Entradas','plan':T.P['premium']['id'],'owner_name':'Olga Correo','owner_username':'olga22'})); bid=r['bar']; B='/bar/'+r['slug']; o=Person(); ok(o('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-olga-22','invite':True})); go=lambda path,who,pw,field='username': Person()(path,{field:who,'password':pw})[0]
  ok(o('/api/owner/login',{'login':'olga22','password':'clave-olga-22'})); ok(o('/api/owner/perfil',{'email':'olga@correo.co','current':'clave-olga-22'})); self.assertEqual(go('/api/owner/login','OLGA@correo.co','clave-olga-22','login'),200)
  old=ok(SU(X+'perfil')); self.assertEqual(SU(X+'perfil',{'email':'jefe@nebula.co'})[0],403); ok(SU(X+'perfil',{'email':'jefe@nebula.co','current':SUPER_KEY})); self.assertEqual([go(X+'login',w,p) for w,p in (('Jefe@Nebula.co',SUPER_KEY),('superadmin',SUPER_KEY),('otro@nebula.co',SUPER_KEY),('jefe@nebula.co','mala-clave-1'),('',SUPER_KEY))],[200,200,403,403,403])
  for n in ('uno22','dos22'): ok(SU(X+'admin_create',{'bar':bid,'admin_name':'Admin '+n,'username':n,'password':'secreta-'+n}))
  L=B+'/api/login'; a=Person(); ok(a(L,{'username':'uno22','password':'secreta-uno22'})); ok(a(B+'/api/perfil/admin',{'email':'uno@correo.co','current':'secreta-uno22'})); e=Person(); ok(e(L,{'username':'uno@correo.co','password':'secreta-uno22'})); self.assertEqual([f['value'] for f in ok(e(B+'/api/perfil/admin'))['fields'] if f['k']=='username'],['uno22'])
  # El correo no salta de cuenta ni de bar: cada uno entra solo con su contraseña y en su página.
  self.assertEqual([go(L,'uno@correo.co','secreta-dos22'),go(L,'jefe@nebula.co',SUPER_KEY),go('/api/login','uno@correo.co','secreta-uno22'),go(T.bars[3]['base']+'/api/login','uno@correo.co','secreta-uno22'),go(L,'','secreta-uno22')],[403]*5)
  b=Person(); ok(b(L,{'username':'dos22','password':'secreta-dos22'})); self.assertEqual(b(B+'/api/perfil/admin',{'email':'uno@correo.co','current':'secreta-dos22'})[0],409)
  q=B+'/api/pos/'; ok(a(q+'user',{'name':'Pia','username':'pia22','role':'mesero','password':'turno-2026'})); p=Person(); ok(p(q+'login',{'username':'pia22','password':'turno-2026'})); ok(p(B+'/api/perfil/empleado',{'email':'pia@correo.co','current':'turno-2026'})); w=Person(); ok(w(q+'login',{'username':'Pia@Correo.co','password':'turno-2026'})); self.assertEqual(ok(w(q+'me'))['user']['name'],'Pia'); self.assertEqual([go(q+'login','pia@correo.co','otra-clave'),go(q+'login','nadie@correo.co','turno-2026')],[403,403])
  ok(SU(X+'seller_create',{'name':'Vito Sol','username':'vito22','phone':'','city':'Cali','password':'temporal-2026'})); v=Person(); ok(v('/api/vendedor/login',{'username':'vito22','password':'temporal-2026'})); ok(v('/api/vendedor/password',{'current':'temporal-2026','password':'propia-vito-22'})); ok(v('/api/vendedor/perfil',{'email':'vito@correo.co','current':'propia-vito-22'})); self.assertEqual(go('/api/vendedor/login','vito@correo.co','propia-vito-22'),200)
 def test_22f_usuarios_centralizados(self):
  ok=self.ok; X='/api/super/'; IN='/api/entrar'; key=lambda u:{'kind':u['kind'],'bar':u['bar_id'],'ref':u['ref']}; find=lambda mail: next((u for u in ok(SU(X+'usuarios'))['items'] if u['email']==mail),None)
  enter=lambda mail,pw,**k:(lambda p:(p,p(IN,{'email':mail,'password':pw,**k})))(Person()); code=lambda mail,pw:enter(mail,pw)[1][0]; before={(u['kind'],u['bar_id'],u['ref']) for u in ok(SU(X+'usuarios'))['items']}
  # 1. El súper administrador entra con su correo, y su usuario de Railway sigue sirviendo de respaldo.
  su,r=enter('jefe@nebula.co',SUPER_KEY); self.assertEqual(ok(r)['url'],'/super'); ok(su(X+'state')); self.assertEqual(code('superadmin',SUPER_KEY),200); self.assertEqual([code('jefe@nebula.co','mala-clave'),code('nadie@correo.co',SUPER_KEY),code('olga22','clave-olga-22')],[403,403,400])
  # 2 a 4. Todos entran directo, sin códigos, y cada uno llega a su panel.
  o,r=enter('olga@correo.co','clave-olga-22'); self.assertEqual(ok(r),{'ok':True,'url':'/propietarios'}); ok(o('/api/owner/state')); a,r=enter('uno@correo.co','secreta-uno22'); base=ok(r)['url'][:-6]; bid=find('uno@correo.co')['bar_id']; ok(a(base+'/api/admin/orders')); e,r=enter('pia@correo.co','turno-2026'); self.assertEqual(ok(r)['url'],base+'/pos'); self.assertEqual(ok(e(base+'/api/pos/me'))['user']['name'],'Pia'); v,r=enter('vito@correo.co','propia-vito-22'); self.assertEqual(ok(r)['url'],'/vendedores'); ok(v('/api/vendedor/state'))
  self.assertEqual(ok(SU(X+'usuarios'))['items'][0]['kind'],'super'); self.assertGreater(find('uno@correo.co')['last_login'],0); self.assertNotIn(':',''.join(str(u) for u in ok(SU(X+'usuarios'))['items']).replace("': ",'').replace(', ','')[:0]); self.assertNotIn('password',json.dumps(ok(SU(X+'usuarios'))['items'])); self.assertNotIn('hash',json.dumps(ok(SU(X+'usuarios'))['items']))
  # Solo el súper administrador llega a la gestión.
  for w in (o,a,e,v,Person()):
   self.assertEqual(w(X+'usuarios')[0],401)
   for act in ('usuario_crear','usuario_clave','usuario_eliminar','usuario_codigo'): self.assertEqual(w(X+act,{'auth':SUPER_KEY})[0],401)
  # Crear cada tipo, con contraseña temporal que se cambia al entrar.
  other=T.bars[3]['id']; made={}
  for kind,extra in (('propietario',{'bar':bid}),('administrador',{'bar':bid}),('empleado',{'bar':bid,'role':'cajero'}),('vendedor',{})):
   mail=kind+'@nuevo.co'; r=ok(SU(X+'usuario_crear',{'kind':kind,'name':'Nuevo '+kind.title(),'email':mail.upper(),'phone':'3001112233','generate':True,**extra})); made[kind]=r['password']; u=find(mail); self.assertEqual((u['kind'],u['must_change'],u['active']),(kind,True,True)); self.assertEqual(ok(enter(mail,r['password'])[1]),{'change':True,'min':10}); self.assertEqual(enter(mail,r['password'],new='corta')[1][0],400); self.assertEqual(enter(mail,r['password'],new=r['password'])[1][0],400)
   w,x=enter(mail,r['password'],new='propia-larga-'+kind[:3]); self.assertIn('url',ok(x)); self.assertEqual(code(mail,r['password']),403); self.assertEqual(code(mail,'propia-larga-'+kind[:3]),200); self.assertEqual(SU(X+'usuario_crear',{'kind':kind,'name':'Doble Correo','email':mail,'generate':True,**extra})[0],409)
  for bad in ({'kind':'super'},{'email':''},{'email':'mal'},{'name':'x'},{'bar':999},{'password':'corta','generate':False}): self.assertGreaterEqual(SU(X+'usuario_crear',{'kind':'administrador','name':'Alguien Más','email':'alguien@nuevo.co','bar':bid,'generate':True,**bad})[0],400)
  # Editar: el correo es de una sola cuenta en toda NEBULA, también al crear empleados desde otro bar.
  u=find('empleado@nuevo.co'); self.assertEqual(SU(X+'usuario_editar',{**key(u),'email':'olga@correo.co'})[0],409); ok(SU(X+'usuario_editar',{**key(u),'name':'Nuevo Cajero','email':'cajero@nuevo.co','role':'mesero','perms':['pedidos']})); u=find('cajero@nuevo.co'); self.assertEqual((u['name'],u['role'],u['perms']),('Nuevo Cajero','mesero',['pedidos'])); self.assertEqual(code('empleado@nuevo.co','propia-larga-emp'),403); w,_=enter('cajero@nuevo.co','propia-larga-emp'); self.assertEqual(ok(w(base+'/api/pos/me'))['user']['perms'],['pedidos']); self.assertEqual(w(base+'/api/pos/report?period=dia')[0],403); self.assertIn(w(T.bars[3]['base']+'/api/pos/me')[0],(401,403))
  self.assertEqual(T.bars[3]['owner'](T.bars[3]['base']+'/api/pos/user',{'name':'Robo','role':'mesero','password':'turno-2026','email':'cajero@nuevo.co'})[0] in (403,409),True)
  # 5. Restablecer: exige la clave del súper administrador, cierra sesiones y queda en el historial sin la contraseña.
  self.assertEqual(SU(X+'usuario_clave',{**key(u),'password':'asignada-22-x','auth':'mala'})[0],403); ok(SU(X+'usuario_clave',{**key(u),'password':'asignada-22-x','force':False,'auth':SUPER_KEY})); self.assertEqual(w(base+'/api/pos/me')[0],401); self.assertEqual(code('cajero@nuevo.co','asignada-22-x'),200); h=json.dumps(ok(SU(X+'usuarios'))['history'],ensure_ascii=False); self.assertIn('Restableció contraseña',h); self.assertNotIn('asignada-22-x',h); self.assertNotIn(made['empleado'],h)
  adm=find('administrador@nuevo.co'); ok(SU(X+'usuario_forzar',{**key(adm),'on':True})); self.assertIn('change',enter('administrador@nuevo.co','propia-larga-adm')[1][1]); self.assertEqual(Person()(base+'/api/login',{'username':adm['username'],'password':'propia-larga-adm'})[0],403); ok(SU(X+'usuario_forzar',{**key(adm),'on':False})); w,_=enter('administrador@nuevo.co','propia-larga-adm'); ok(w(base+'/api/admin/orders')); ok(SU(X+'usuario_sesiones',key(adm))); self.assertEqual(w(base+'/api/admin/orders')[0],401)
  # Bloqueo por intentos repetidos, y desbloqueo. Al súper administrador nadie lo puede bloquear desde afuera.
  for n in range(8): self.assertEqual(code('cajero@nuevo.co','mal%d-clave'%n),403)
  self.assertTrue(find('cajero@nuevo.co')['locked']); self.assertEqual(code('cajero@nuevo.co','asignada-22-x'),429); stop(); start(); self.assertEqual(code('cajero@nuevo.co','asignada-22-x'),429); ok(SU(X+'usuario_desbloquear',key(find('cajero@nuevo.co')))); self.assertEqual(code('cajero@nuevo.co','asignada-22-x'),200)
  for n in range(9): self.assertEqual(code('jefe@nebula.co','mal%d-clave'%n),403)
  self.assertEqual(code('jefe@nebula.co',SUPER_KEY),200)
  # Desactivar, reactivar, cambiar de tipo y de bar.
  u=find('cajero@nuevo.co'); w,_=enter('cajero@nuevo.co','asignada-22-x'); ok(SU(X+'usuario_estado',{**key(u),'active':False})); self.assertEqual((w(base+'/api/pos/me')[0],code('cajero@nuevo.co','asignada-22-x')),(401,403)); ok(SU(X+'usuario_estado',{**key(u),'active':True})); self.assertEqual(code('cajero@nuevo.co','asignada-22-x'),200)
  total=len(ok(SU(X+'usuarios'))['items']); r=ok(SU(X+'usuario_mover',{**key(u),'to_kind':'empleado','to_bar':other,'auth':SUPER_KEY})); w,x=enter('cajero@nuevo.co','asignada-22-x'); self.assertEqual(ok(x)['url'],T.bars[3]['base']+'/pos'); self.assertEqual(w(base+'/api/pos/me')[0],401); self.assertEqual(find('cajero@nuevo.co')['perms'],['pedidos'])
  r=ok(SU(X+'usuario_mover',{**{k:r[k] for k in ('kind','bar','ref')},'to_kind':'administrador','to_bar':bid,'auth':SUPER_KEY})); self.assertEqual(ok(enter('cajero@nuevo.co','asignada-22-x')[1])['url'],base+'/admin'); ow=find('propietario@nuevo.co'); ok(SU(X+'usuario_mover',{**key(ow),'to_kind':'propietario','to_bar':other,'auth':SUPER_KEY})); self.assertEqual(find('propietario@nuevo.co')['bar_id'],other); self.assertEqual(len(ok(SU(X+'usuarios'))['items']),total)
  # Las cuentas principales no se tocan por accidente; borrar pide confirmación y clave.
  for u in ok(SU(X+'usuarios'))['items']:
   if u['fixed']:
    for act in ('usuario_eliminar','usuario_estado','usuario_mover'): self.assertEqual(SU(X+act,{**key(u),'confirm':True,'auth':SUPER_KEY,'to_kind':'empleado','to_bar':bid})[0],409)
  self.assertEqual(SU(X+'usuario_eliminar',{**key(find('cajero@nuevo.co')),'auth':SUPER_KEY})[0],400)
  for mail in ('cajero@nuevo.co','propietario@nuevo.co','administrador@nuevo.co','vendedor@nuevo.co'): ok(SU(X+'usuario_eliminar',{**key(find(mail)),'confirm':True,'auth':SUPER_KEY})); self.assertIsNone(find(mail)); self.assertEqual(code(mail,'asignada-22-x'),403)
  self.assertEqual({(u['kind'],u['bar_id'],u['ref']) for u in ok(SU(X+'usuarios'))['items']},before)
  # El propietario crea empleados con correo y contraseña inicial, solo en su bar.
  q=base+'/api/pos/user'; import http; self.assertEqual(o(q,{'name':'Sin Correo','role':'mesero','password':'turno-2026','email':''})[0],400); ok(o(q,{'name':'Lina','role':'mesero','password':'inicial-22','email':'lina@nuevo.co','force':True})); self.assertIn('change',enter('lina@nuevo.co','inicial-22')[1][1]); self.assertIn('url',enter('lina@nuevo.co','inicial-22',new='de-lina-2026')[1][1]); self.assertIn(o(T.bars[3]['base']+'/api/pos/users')[0],(401,403))
  # Recuperación del súper administrador con código de un solo uso.
  R=IN+'/recuperar'; self.assertEqual(SU(X+'usuario_codigo',{'auth':'mala'})[0],403); c=ok(SU(X+'usuario_codigo',{'auth':SUPER_KEY}))['code']; self.assertNotIn(c,json.dumps(sql('SELECT * FROM super_recovery'))); self.assertEqual(Person()(R,{'code':'AAAA-BBBB-CCCC-DDDD-EEEE','password':'recuperada-2026'})[0],403); self.assertEqual(Person()(R,{'code':c,'password':ADMIN_KEY})[0],400); ok(Person()(R,{'code':c,'password':'recuperada-2026'})); self.assertEqual(SU(X+'state')[0],401); self.assertEqual(Person()(R,{'code':c,'password':'otra-vez-2026'})[0],403); self.assertEqual([code('jefe@nebula.co',SUPER_KEY),code('jefe@nebula.co','recuperada-2026')],[403,200])
  ok(SU(X+'login',{'username':'superadmin','password':'recuperada-2026'})); ok(SU(X+'perfil',{'password':SUPER_KEY,'current':'recuperada-2026'})); ok(SU(X+'state'))
 def test_22g_crear_cuenta_y_nuevas_credenciales(self):
  ok=self.ok; X='/api/super/'; IN='/api/entrar'; C=IN+'/crear'; N=IN+'/credenciales'; stop(); start()   # límites de intentos en cero
  users=lambda: ok(SU(X+'usuarios')); find=lambda mail: next((u for u in users()['items'] if u['email']==mail),None); asks=lambda: {r['email']:r for r in users()['registros']}
  def enter(mail,pw): p=Person(); return p,p(IN,{'email':mail,'password':pw})
  code=lambda mail,pw: enter(mail,pw)[1][0]; bid=find('olga@correo.co')['bar_id']; own=Person(); ok(own(IN,{'email':'olga@correo.co','password':'clave-olga-22'})); bar={'id':bid,'owner':own,'base':'/bar/'+next(b['slug'] for b in state()['bars'] if b['id']==bid)}; base=bar['base']; name=next(b['name'] for b in state()['bars'] if b['id']==bar['id'])
  new=lambda kind,mail,**k: Person()(C,{'kind':kind,'name':'Persona '+mail.split('@')[0],'email':mail,'password':'mi-clave-propia','confirm':'mi-clave-propia','bar':name,**k})
  total=len(users()['items'])
  # Nadie se registra como súper administrador, ni con un correo usado, ni con datos malos.
  self.assertEqual([new(k,'intruso@g.co')[0] for k in ('super','admin','otro')],[403,403,400]); self.assertIn('intento de registro como súper administrador',[x['kind'] for x in state()['security']])
  self.assertEqual([new('empleado','x@g.co',**bad)[0] for bad in ({'email':''},{'email':'mal'},{'password':'corta','confirm':'corta'},{'confirm':'otra-distinta'},{'bar':''},{'name':'x'},{'email':'OLGA@correo.co'})],[400]*6+[409])
  # Registrar no da acceso ni permisos, y la contraseña solo queda como huella.
  for kind,mail in (('empleado','caja@g.co'),('empleado','mesa@g.co'),('propietario','dueno@g.co'),('administrador','admin@g.co'),('vendedor','vende@g.co')): ok(new(kind,mail,role='cajero',perms=['todo'],active=True))
  self.assertEqual(new('empleado','CAJA@g.co')[0],409); self.assertEqual(ok(new('empleado','jefe@g.co',role='administrador')),{'ok':True}); self.assertEqual(asks()['jefe@g.co']['role'],'mesero')
  self.assertEqual(len(users()['items']),total); r=enter('caja@g.co','mi-clave-propia')[1]; self.assertEqual(r[0],403); self.assertIn('espera aprobación',r[1]['error']); self.assertNotIn('aprobación',enter('caja@g.co','mala-clave-22')[1][1]['error'])
  self.assertNotIn('mi-clave-propia',json.dumps(sql('SELECT * FROM registros'))); self.assertNotIn('password',json.dumps(users()['registros'])); self.assertEqual(state()['registros'],6)
  # El bar aprueba solo a sus empleados; nadie más puede.
  q=base+'/api/pos/'; mine={r['email']:r for r in ok(own(q+'registros'))['items']}; self.assertEqual(set(mine),{'caja@g.co','mesa@g.co','jefe@g.co'}); one=Person(); ok(one('/api/login',{'password':ADMIN_KEY})); two={'owner':one,'base':''}; self.assertEqual(ok(two['owner'](two['base']+'/api/pos/registros'))['items'],[])
  self.assertEqual(two['owner'](two['base']+'/api/pos/registro',{'id':mine['caja@g.co']['id'],'approve':True})[0],404); self.assertEqual(own(q+'registro',{'id':asks()['dueno@g.co']['id'],'approve':True})[0],404)
  for w in (Person(),two['owner']): self.assertIn(w(q+'registros')[0],(401,403)); self.assertIn(w(q+'registro',{'id':mine['caja@g.co']['id'],'approve':True})[0],(401,403)); self.assertEqual(w(X+'usuario_aprobar',{'id':mine['caja@g.co']['id']})[0],401)
  ok(own(q+'registro',{'id':mine['caja@g.co']['id'],'approve':True})); caja,r=enter('caja@g.co','mi-clave-propia'); self.assertEqual(ok(r)['url'],base+'/pos'); me=ok(caja(q+'me'))['user']; self.assertEqual((me['role'],me['admin']),('cajero',False)); self.assertEqual(own(q+'registro',{'id':mine['caja@g.co']['id'],'approve':True})[0],404)
  self.assertEqual([caja(q+'registros')[0],caja(q+'registro',{'id':mine['mesa@g.co']['id'],'approve':True})[0]],[403,403]); ok(own(q+'registro',{'id':mine['jefe@g.co']['id'],'approve':False})); self.assertEqual(code('jefe@g.co','mi-clave-propia'),403)
  self.assertEqual(own(q+'registro',{'id':mine['mesa@g.co']['id'],'approve':True,'name':'Persona caja'})[0],409); self.assertIn('mesa@g.co',asks())   # si algo falla, la solicitud no se pierde
  # El súper administrador aprueba a los demás; el dueño puede nacer con su bar nuevo.
  A=asks(); self.assertEqual(SU(X+'usuario_aprobar',{'id':A['admin@g.co']['id'],'kind':'super','bar':bar['id']})[0],400); self.assertEqual(SU(X+'usuario_aprobar',{'id':A['admin@g.co']['id'],'bar':999})[0],404)
  for mail in ('admin@g.co','mesa@g.co','vende@g.co'): ok(SU(X+'usuario_aprobar',{'id':A[mail]['id'],'bar':bar['id']}))
  body={'name':'Bar Registrado','plan':T.P['premium']['id'],'owner_name':'Persona dueno','owner_email':'dueno@g.co','registro':A['dueno@g.co']['id']}; self.assertEqual(SU(X+'onboard',{**body,'owner_email':'otro@g.co'})[0],409); r=ok(SU(X+'onboard',body)); self.assertTrue(r['ready']); self.assertNotIn('link',r); nb=r['bar']
  self.assertEqual([ok(enter(m,'mi-clave-propia')[1])['url'] for m in ('admin@g.co','mesa@g.co','vende@g.co','dueno@g.co')],[base+'/admin',base+'/pos','/vendedores','/propietarios']); self.assertEqual(asks(),{}); self.assertEqual(len(users()['items']),total+5)
  # Nuevas credenciales para cada tipo: misma cuenta, mismo bar, mismos permisos; lo viejo deja de servir.
  stop(); start()
  for mail,to in (('caja@g.co','caja2@g.co'),('admin@g.co','admin2@g.co'),('vende@g.co','vende2@g.co'),('dueno@g.co','dueno2@g.co')):
   u=find(mail); w,_=enter(mail,'mi-clave-propia'); self.assertEqual(ok(Person()(N,{'email':mail,'password':'mi-clave-propia','new_email':to.upper(),'new_password':'clave-nueva-2027','confirm':'clave-nueva-2027'}))['email'],to)
   v=find(to); self.assertEqual({k:v[k] for k in ('kind','bar_id','ref','perms','role','name','active','bar')},{k:u[k] for k in ('kind','bar_id','ref','perms','role','name','active','bar')}); self.assertIsNone(find(mail)); self.assertEqual([code(mail,'mi-clave-propia'),code(to,'mi-clave-propia'),code(to,'clave-nueva-2027')],[403,403,200])
  self.assertEqual(caja(q+'me')[0],401); self.assertEqual(find('dueno2@g.co')['bar_id'],nb); self.assertEqual(len(users()['items']),total+5); h=json.dumps(users()['history'],ensure_ascii=False); self.assertIn('caja2@g.co (antes caja@g.co)',h); self.assertIn('Aprobó usuario nuevo',h); self.assertNotIn('clave-nueva-2027',h)
  stop(); start(); g=lambda **k: Person()(N,{'email':'mesa@g.co','password':'mi-clave-propia',**k})[0]
  self.assertEqual([g(),g(new_email='caja2@g.co'),g(new_email='mal'),g(new_password='corta',confirm='corta'),g(new_password='clave-larga-1',confirm='clave-larga-2'),g(new_password='mi-clave-propia',confirm='mi-clave-propia'),g(password='mala',new_email='m@g.co')],[400,409,400,400,400,400,403]); self.assertEqual(code('mesa@g.co','mi-clave-propia'),200)
  # Una cuenta antigua sin correo estrena el suyo con su usuario.
  ref=find('mesa@g.co')['ref']; c=bar_db(bar['id']); c.execute("UPDATE pos_users SET email='',username='viejo22' WHERE id=?",(ref,)); c.commit(); c.close(); old=lambda **k: Person()(N,{'email':'viejo22','password':'mi-clave-propia',**k}); self.assertEqual(old(new_password='clave-nueva-2027',confirm='clave-nueva-2027')[0],400); ok(old(new_email='estreno@g.co')); self.assertEqual((find('estreno@g.co')['ref'],code('estreno@g.co','mi-clave-propia')),(ref,200))
  # Súper administrador: cambia su correo y contraseña y conserva el control; otro no puede sin su contraseña actual.
  stop(); start(); self.assertEqual(Person()(N,{'email':'jefe@nebula.co','password':'adivinada-1','new_email':'robo@g.co'})[0],403); self.assertEqual(Person()(N,{'email':'jefe@nebula.co','password':SUPER_KEY,'new_password':ADMIN_KEY,'confirm':ADMIN_KEY})[0],400)
  ok(Person()(N,{'email':'jefe@nebula.co','password':SUPER_KEY,'new_email':'maestra@nebula.co','new_password':'maestra-nueva-2027','confirm':'maestra-nueva-2027'})); self.assertEqual(SU(X+'state')[0],401); self.assertEqual([code('jefe@nebula.co',SUPER_KEY),code('maestra@nebula.co',SUPER_KEY)],[403,403]); w,r=enter('maestra@nebula.co','maestra-nueva-2027'); self.assertEqual(ok(r)['url'],'/super'); ok(w(X+'state'))
  self.assertEqual(w(X+'perfil',{'email':'jefe@nebula.co','password':SUPER_KEY,'current':'mala'})[0],403); ok(w(X+'perfil',{'email':'jefe@nebula.co','password':SUPER_KEY,'current':'maestra-nueva-2027'})); ok(SU(X+'login',{'username':'superadmin','password':SUPER_KEY})); self.assertEqual(code('jefe@nebula.co',SUPER_KEY),200)
  for n in range(12): last=new('empleado','lleno%d@g.co'%n)[0]
  self.assertEqual(last,429)
 def test_22h_pantalla_de_ingreso(self):
  ok=self.ok; stop(); start(); IN='/api/entrar'; X='/api/super/'; page=ok(Person()('/')); self.assertEqual(page,ok(Person()('/entrar')))
  for text in ('Tu Bar en la Nube','MI NEGOCIO','EMPLEADOS','CLIENTES','Súper administrador'): self.assertIn(text,page)
  for text in ('CREAR NUEVA CUENTA','Crear cuenta','Olvid','Recuperar'): self.assertNotIn(text,page)
  other=ok(Person()('/cuenta')); self.assertIn('CREAR NUEVA CUENTA',other); self.assertIn('Olvidé mi contraseña',other); self.assertIn('cuenta.html',open(ROOT+'/Dockerfile').read())
  # Cada acceso deja pasar solo a su tipo de cuenta, y no revela nada sin la contraseña correcta.
  who={'bar':('olga@correo.co','clave-olga-22','/propietarios'),'equipo':('vito@correo.co','propia-vito-22','/vendedores'),'maestra':('jefe@nebula.co',SUPER_KEY,'/super')}
  for mine,(mail,pw,url) in who.items():
   for door in who:
    p=Person(); r=p(IN,{'email':mail,'password':pw,'door':door})
    if door==mine: self.assertEqual(ok(r)['url'],url)
    else: self.assertEqual((r[0],p.jar),(403,{})); self.assertIn('no entra por aquí',r[1]['error'])
  self.assertEqual(Person()(IN,{'email':'olga@correo.co','password':'mala-clave-1','door':'equipo'})[1]['error'],'Correo o contraseña incorrectos.'); self.assertEqual([Person()(IN,{'email':'olga@correo.co','password':'clave-olga-22','door':x})[0] for x in ('otra',['bar'])],[400,400])
  ok(SU(X+'usuario_crear',{'kind':'empleado','name':'Eva Puerta','email':'eva@p.co','bar':1,'role':'mesero','password':'clave-eva-2026','force':True})); self.assertIn('change',ok(Person()(IN,{'email':'eva@p.co','password':'clave-eva-2026','door':'equipo'}))); e=Person(); self.assertEqual(ok(e(IN,{'email':'eva@p.co','password':'clave-eva-2026','new':'propia-eva-2026','door':'equipo'}))['url'],'/pos'); self.assertEqual(ok(e('/api/pos/me'))['user']['perms'],['ventas','pedidos','mesas'])
  # Clientes: solo bares activos, solo datos públicos, y quien ya entró llega directo.
  items=ok(Person()(IN+'/bares'))['items']; self.assertEqual({tuple(sorted(i)) for i in items},{('base','city','delivery','name')}); self.assertEqual(len(items),sum(b['status']=='active' for b in state()['bars'])); self.assertEqual(items[0]['base'],'')
  c=Person(); ok(c('/api/access',{'name':'Cliente Portada','phone':'3017654321','mesa':'4'})); self.assertIn('welcomeMenu',ok(c('/'))); self.assertIn('MI NEGOCIO',ok(c('/entrar')))
 def test_22i_categorias_del_pos(self):
  ok=self.ok; stop(); start(); a=Person(); ok(a('/api/login',{'password':ADMIN_KEY})); P='/api/pos/'; self.assertIn('categorias.py',open(ROOT+'/Dockerfile').read()); cats=lambda: {c['name']:c for c in ok(a(P+'categories'))['items']}; prod=lambda n: next(p for p in ok(a(P+'products'))['items'] if p['name']==n)
  self.assertIn('Nequi',ok(a(P+'me'))['methods']); first=cats(); self.assertIn('Cócteles',first); self.assertIn('Promociones',first)
  pid=ok(a(P+'product',{'name':'Prueba cat','category':'  zumos  raros ','price':1000,'stock':5}))['id']; ok(a(P+'product',{'name':'Prueba cat 2','category':'ZUMOS RAROS','price':1000,'stock':5})); self.assertEqual(prod('Prueba cat 2')['category'],'zumos raros'); c=cats()['zumos raros']; self.assertEqual(c['count'],2)
  img='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='
  ok(a(P+'category',{'id':c['id'],'name':'Jugos naturales','kind':'refresco','photo':img,'hidden':True})); n=cats()['Jugos naturales']; self.assertEqual((n['kind'],n['hidden'],n['count'],prod('Prueba cat')['category']),('refresco',1,2,'Jugos naturales')); self.assertTrue(n['photo']); self.assertEqual(a(P+'photo?cat=%d'%c['id'])[0],200); self.assertEqual(Person()(P+'photo?cat=%d'%c['id'])[0],404)
  self.assertEqual([a(P+'category',{'name':'jugos NATURALES'})[0],a(P+'category',{'name':'x'})[0],a(P+'category',{'id':99999,'name':'Nada'})[0],a(P+'category',{'name':'Mala foto','photo':'aGVsbG8='})[0]],[409,400,404,400]); self.assertNotIn('Mala foto',cats())
  order=lambda: list(cats()); was=order(); i=was.index('Jugos naturales'); ok(a(P+'category_move',{'id':c['id'],'up':True})); self.assertEqual(order().index('Jugos naturales'),i-1)
  self.assertEqual(a(P+'category_remove',{'id':c['id']})[0],400); ok(a(P+'category_remove',{'id':c['id'],'to':first['Cócteles']['id']})); self.assertNotIn('Jugos naturales',cats()); self.assertEqual((prod('Prueba cat')['category'],prod('Prueba cat')['stock'],prod('Prueba cat')['id']),('Cócteles',5,pid))
  m=Person(); ok(a(P+'user',{'name':'Mina Cat','email':'mina@c.co','role':'mesero','perms':['ventas'],'password':'segura-2027-x','force':False})); ok(m('/api/entrar',{'email':'mina@c.co','password':'segura-2027-x'})); ok(m(P+'categories')); self.assertEqual([m(P+x,{'id':1,'name':'Robo'})[0] for x in ('category','category_move','category_remove')],[403]*3); self.assertEqual(Person()(P+'categories')[0],401)
  # Un medio de pago que el bar quitó no vuelve solo.
  me=ok(a(P+'me')); ok(a(P+'config',{'name':me['name'],'nit':me['nit'],'methods':['Tarjeta']})); stop(); start(); self.assertEqual(ok(a(P+'me'))['methods'],['Efectivo','Tarjeta']); ok(a(P+'config',{'name':me['name'],'nit':me['nit'],'methods':me['methods']}))
 def test_22j_archivar_y_eliminar_bares(self):
  ok=self.ok; stop(); start(); X='/api/super/'; IN='/api/entrar'; self.assertIn('bajas.py',open(ROOT+'/Dockerfile').read()); names=lambda: {b['name']:b for b in state()['bars']}; plan=T.P['premium']['id']
  def bar(name,mail):
   r=ok(SU(X+'onboard',{'name':name,'plan':plan,'owner_name':'Dueño '+name,'owner_email':mail})); ref=find('propietario',r['bar']); ok(SU(X+'usuario_clave',{'kind':'propietario','bar':r['bar'],'ref':ref,'password':'segura-2027-y','force':False,'auth':SUPER_KEY})); p=Person(); ok(p(IN,{'email':mail,'password':'segura-2027-y'})); return r['bar'],'/bar/'+names()[name]['slug'],p
  find=lambda kind,b: next(u['ref'] for u in ok(SU(X+'usuarios'))['items'] if u['kind']==kind and u['bar_id']==b)
  one,b1,o1=bar('Baja Con Ventas','v1@b.co'); two,b2,o2=bar('Baja Vacío','v2@b.co'); check=lambda b: ok(SU(X+'bar_check?bar=%d'%b)); arch=lambda b,**k: SU(X+'bar_archive',{'bar':b,'reason':'Cerró el local','auth':SUPER_KEY,**k}); kill=lambda b,n,**k: SU(X+'bar_delete',{'bar':b,'reason':'Era una prueba','name':n,'confirm':True,'auth':SUPER_KEY,**k})
  ok(o1(b1+'/api/pos/cash_open',{'base':0,'key':'c1'})); pid=ok(o1(b1+'/api/pos/product',{'name':'Cerveza baja','price':5000,'stock':9}))['id']; ok(o1(b1+'/api/pos/sale',{'items':[{'product':pid,'qty':2}],'method':'Efectivo'})); guest=Person(); ok(guest(b1+'/api/access',{'phone':'3107654321','name':'Cliente Baja','mesa':'1'}))
  c=Person(); ok(c('/api/access',{'phone':'3107654399','name':'Cliente Uno','mesa':'1'}))
  others=lambda: json.dumps([{k:b[k] for k in ('id','name','slug','status','off')}|{'c':b['stats']['clients'],'s':b['stats']['sold']} for b in state()['bars'] if b['id'] not in (one,two)]); before=others(); users=lambda: sorted((u['kind'],u['bar_id'],u['ref'],u['email']) for u in ok(SU(X+'usuarios'))['items'] if u['bar_id'] not in (one,two)); team=users()
  # Nadie más que el súper administrador, y con su contraseña.
  for w in (Person(),o1,o2):
   for action in ('bar_archive','bar_delete','bar_restore','status'): self.assertEqual(w(X+action,{'bar':two,'reason':'robo robo','auth':SUPER_KEY,'name':'Baja Vacío','confirm':True})[0],401)
   self.assertEqual([w(X+'bajas')[0],w(X+'bar_check?bar=%d'%two)[0]],[401,401])
  self.assertEqual([arch(one,auth='mala')[0],arch(one,reason='x')[0],arch(9999)[0],arch('1')[0],kill(two,'Baja Vacío')[0]],[403,400,404,404,409])
  # Con suscripción pagada pide una confirmación aparte.
  sql('UPDATE subscriptions SET trial=0,expires=? WHERE bar_id=?',int(time.time())+20*86400,one); self.assertEqual(arch(one)[0],409); self.assertTrue(check(one)['paying']); ok(arch(one,paying=True)); self.assertEqual(arch(one,paying=True)[0],409)
  # Archivado: no opera, nadie entra, no cuenta como activo, y conserva todo.
  self.assertEqual([o1(b1+'/api/pos/me')[0],o1('/api/owner/state')[0],guest(b1+'/api/state')[0],Person()(b1+'/cliente')[0]],[503,401,503,503]); r=Person()(IN,{'email':'v1@b.co','password':'segura-2027-y'}); self.assertEqual(r[0],403); self.assertIn('archivado',r[1]['error']); self.assertNotIn(b1,[x['base'] for x in ok(Person()(IN+'/bares'))['items']])
  self.assertEqual([SU(X+'enter',{'bar':one})[0],SU(X+'status',{'bar':one,'active':True})[0]],[409,409]); T_=state()['totals']; self.assertEqual((T_['archived'],T_['bars']),(1,len(state()['bars'])-1)); self.assertEqual(names()['Baja Con Ventas']['stats']['sold']['dia']['total'],10000)
  sql('UPDATE subscriptions SET suspended=1 WHERE bar_id=?',one); ok(SU(X+'sub_extend',{'bar':one,'days':5})); self.assertEqual(names()['Baja Con Ventas']['status'],'archived')   # un pago tardío no lo revive
  # Con contabilidad reciente no se puede eliminar.
  sql('UPDATE subscriptions SET trial=1 WHERE bar_id=?',one); r=kill(one,'Baja Con Ventas'); self.assertEqual(r[0],409); self.assertIn('962',r[1]['error']); self.assertTrue(check(one)['cash_open'])
  ok(SU(X+'bar_restore',{'bar':one})); self.assertEqual(SU(X+'bar_restore',{'bar':one})[0],409); o1=Person(); ok(o1(IN,{'email':'v1@b.co','password':'segura-2027-y'})); self.assertEqual(next(p['stock'] for p in ok(o1(b1+'/api/pos/products'))['items'] if p['id']==pid),7); self.assertEqual(ok(o1(b1+'/api/pos/sales?period=dia'))['total'],10000)
  # El primer bar sostiene la plataforma: se archiva, no se elimina, y la portada sigue abriendo a sus clientes.
  ok(arch(1,paying=True)); self.assertIn('MI NEGOCIO',ok(c('/'))); self.assertEqual(kill(1,names()['NEBULA CLUB BAR']['name'] if 'NEBULA CLUB BAR' in names() else 'x')[0] in (400,409),True); ok(SU(X+'bar_restore',{'bar':1})); self.assertIn('welcomeMenu',ok(c('/')))
  # Eliminación definitiva de un bar sin contabilidad.
  ok(SU(X+'status',{'bar':two,'active':False})); ok(arch(two)); self.assertEqual(check(two)['blockers'],[]); self.assertEqual([kill(two,'Otro nombre')[0],kill(two,'Baja Vacío',confirm=False)[0],kill(two,'Baja Vacío',auth='mala')[0],kill(two,'Baja Vacío',reason='')[0]],[400,400,403,400])
  folder=DATA; where=os.path.join(folder,'bares',str(two)); self.assertTrue(os.path.isdir(where)); r=ok(kill(two,'baja vacío')); copy=os.path.join(folder,'bajas',r['backup']); self.assertTrue(os.path.isfile(copy)); self.assertFalse(os.path.exists(where)); db=sqlite3.connect(copy); self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok'); db.close()
  self.assertNotIn('Baja Vacío',names()); self.assertEqual([kill(two,'Baja Vacío')[0],SU(X+'bar_restore',{'bar':two})[0],Person()(b2+'/cliente')[0],o2('/api/owner/state')[0],Person()(IN,{'email':'v2@b.co','password':'segura-2027-y'})[0]],[404,404,404,401,403])
  h=ok(SU(X+'bajas'))['items']; mine=[x for x in h if x['bar_id']==two]; self.assertEqual([(x['before'],x['after']) for x in mine],[('archived','deleted'),('suspended','archived'),('active','suspended')]); self.assertEqual((mine[0]['name'],mine[0]['reason']),('Baja Vacío','Era una prueba')); self.assertTrue(mine[0]['actor'] and mine[0]['created'])
  with self.assertRaises(Exception): sql('DELETE FROM bar_bajas')
  self.assertEqual(others(),before); self.assertEqual(users(),team); stop(); start(); self.assertNotIn('Baja Vacío',names()); self.assertFalse(os.path.exists(where)); again=ok(SU(X+'onboard',{'name':'Baja Vacío','plan':plan,'owner_name':'Otra Persona','owner_email':'v2@b.co'})); self.assertGreater(again['bar'],two)
  big='data:image/jpeg;base64,'+__import__('base64').b64encode(b'\xff\xd8\xff'+b'x'*60000).decode(); a=Person(); ok(a('/api/login',{'password':ADMIN_KEY})); ok(a('/api/pos/category',{'name':'Foto grande','photo':big}))
 def test_22k_logos_de_los_bares(self):
  ok=self.ok; import base64; stop(); start(); X='/api/super/'; plan=T.P['premium']['id']; r=ok(SU(X+'onboard',{'name':'Bar Sin Logo','plan':plan,'owner_name':'Lola Logo','owner_email':'lola@logo.co'})); base='/bar/'+r['slug']
  self.assertEqual(ok(Person()(base+'/api/logo')),{'name':'Bar Sin Logo','has':False}); self.assertTrue(ok(Person()('/api/logo'))['has'])
  raw=b'\x89PNG'+bytes(range(256))*1100; self.assertLess(len(raw),300000); ok(SU(X+'update',{'bar':r['bar'],'name':'Bar Sin Logo','logo':'data:image/png;base64,'+base64.b64encode(raw).decode()}))
  self.assertEqual(ok(Person()(base+'/api/logo')),{'name':'Bar Sin Logo','has':True}); self.assertEqual(Person()(base+'/logo.jpg',raw=True)[1],raw)   # sale el archivo exacto que se cargó
  self.assertNotEqual(Person()('/logo.jpg',raw=True)[1],raw)
  for page in ('/cliente','/admin','/pos','/parques','/propietarios','/super','/vendedores'): self.assertIn('/nebula/logos.js',ok(Person()(page)),page)
  self.assertEqual(Person()('/nebula/logos.js',raw=True)[0],200)
 def test_22l_catalogo_que_aprende_de_los_bares(self):
  ok=self.ok; X='/api/super/'; plan=T.P['premium']['id']; now=int(time.time()); bars=[]
  for n in ('Uno','Dos','Tres','Cuatro'):
   r=ok(SU(X+'onboard',{'name':'Aprende '+n,'plan':plan,'owner_name':'Dueño '+n,'owner_email':'aprende%s@cat.co'%n.lower()})); o=Person(); ok(o('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-aprende-1','invite':True})); ok(o('/api/owner/login',{'login':r['username'],'password':'clave-aprende-1'})); bars.append((r['bar'],'/bar/%s/api/pos/'%r['slug'],o))
  def ean(n): s='770999%06d'%n; return s+str(-sum(int(x)*(3 if i%2==0 else 1) for i,x in enumerate(reversed(s)))%10)
  def until(f,want):
   for _ in range(80):
    if f()==want: return
    time.sleep(.1)
   self.assertEqual(f(),want)
  def q(s,*a):
   c=platform(); r=[tuple(x) for x in c.execute(s,a)]; c.commit(); c.close(); return r
  (i1,p1,o1),(i2,p2,o2),(i3,p3,o3),(i4,p4,o4)=bars; code=ean(1); look=lambda o,p,c=code: ok(o(p+'code?code='+c))
  # Un código que nadie conoce: queda guardado con su bar de origen, sin nombre ni precio inventados.
  r=look(o1,p1); self.assertEqual((r['product'],r.get('catalog'),r.get('reference')),(None,None,None)); until(lambda:q('SELECT bar_id,name,scans FROM catalog_sources WHERE code=?',code),[(i1,'',1)])
  self.assertIn(code,[x['code'] for x in ok(SU(X+'catalog'))['unknown']]); self.assertIsNone(look(o2,p2).get('catalog'))
  # Un bar lo registra: los demás lo reconocen y ven su precio como referencia, sin saber de quién es ni nada privado.
  pid=ok(o1(p1+'product',{'name':'Cola Prueba 350 ml','category':'Gaseosas','price':4000,'cost':1777,'stock':37,'code':code}))['id']; until(lambda:q('SELECT bar_id,price FROM catalog_prices WHERE code=?',code),[(i1,4000)])
  r=look(o2,p2); self.assertEqual((r['catalog']['name'],r['catalog']['presentation'],r['catalog']['category'],r['catalog']['status'],r['reference']['last'],r['reference']['bars']),('Cola Prueba','350 ml','Gaseosas','aprendido',4000,1)); self.assertNotIn('average',r['reference']); self.assertLess(abs(r['reference']['at']-now),120)
  text=json.dumps([r,ok(o2(p2+'catalog'))]); [self.assertNotIn(x,text) for x in ('Aprende Uno','1777','"stock"','bar_id','"cost"')]
  self.assertNotIn('reference',look(o1,p1)); self.assertIsNone(ok(o1(p1+'reference?code='+code))['reference'])   # su propio precio no es referencia para él
  # Aceptar o poner el propio: cada bar guarda el suyo y nadie cambia el de otro.
  ok(o2(p2+'product',{'name':'Cola Prueba 350 ml','price':5000,'code':code})); ok(o3(p3+'product',{'name':'cola prueba 350 ml','price':6000,'code':code})); until(lambda:q('SELECT COUNT(*) FROM catalog_prices WHERE code=?',code),[(3,)])
  self.assertEqual([look(o,p)['product']['price'] for _,p,o in bars[:3]],[4000,5000,6000]); self.assertEqual(q('SELECT COUNT(DISTINCT code),COUNT(*) FROM catalog_sources WHERE code=?',code),[(1,3)])
  # Tres bares: ya hay promedio y rango; el último es el más reciente.
  q('UPDATE catalog_prices SET seen=? WHERE code=? AND bar_id=?',now-5*86400,code,i1); q('UPDATE catalog_prices SET seen=? WHERE code=? AND bar_id=?',now-2*86400,code,i2)
  f=look(o4,p4)['reference']; self.assertEqual({k:f[k] for k in ('last','bars','average','low','high','many','days')},{'last':6000,'bars':3,'average':5000,'low':4000,'high':6000,'many':3,'days':30})
  # Viejo: a los 90 días deja de contar. Si nada es reciente no se sugiere nada.
  q('UPDATE catalog_prices SET seen=? WHERE code=? AND bar_id=?',now-91*86400,code,i1); f=look(o4,p4)['reference']; self.assertEqual((f['last'],f['bars']),(6000,2)); self.assertNotIn('average',f)
  q('UPDATE catalog_prices SET seen=? WHERE code=?',now-200*86400,code); r=look(o4,p4); self.assertNotIn('reference',r); self.assertEqual(r['catalog']['name'],'Cola Prueba')
  # Volver a escanearlo en el bar que lo vende renueva su fecha; cambiar el precio agrega una referencia nueva.
  look(o1,p1); until(lambda:look(o4,p4).get('reference',{}).get('last'),4000); ok(o1(p1+'product',{'id':pid,'name':'Cola Prueba 350 ml','category':'Gaseosas','price':4500,'cost':1777,'code':code})); until(lambda:look(o4,p4)['reference']['last'],4500)
  self.assertEqual(q('SELECT price FROM catalog_prices WHERE code=? AND bar_id=? ORDER BY id',code,i1),[(4000,),(4500,)])
  # Quien no maneja productos ve la ficha pero no la referencia.
  ok(o1(p1+'user',{'name':'Mesera','username':'mesera22l','password':'mesera-2026','role':'mesero'})); w=Person(); ok(w(p1+'login',{'username':'mesera22l','password':'mesera-2026'})); two=ean(2); ok(o2(p2+'product',{'name':'Galleta Prueba 50 g','price':2000,'code':two})); until(lambda:look(w,p1,two).get('catalog',{}).get('name'),'Galleta Prueba'); self.assertNotIn('reference',look(w,p1,two)); self.assertEqual(w(p1+'reference?code='+two)[0],403)
  # Códigos internos, de balanza o inventados y precios en cero no entran.
  n=q('SELECT COUNT(*) FROM catalog_sources')[0]; ok(o2(p2+'product',{'name':'Coctel de la casa','price':18000,'auto_code':True,'code':''})); ok(o2(p2+'product',{'name':'Con letras','price':900,'code':'ABC-22'})); ok(o2(p2+'product',{'name':'Corto','price':900,'code':'12345'})); three=ean(3); ok(o2(p2+'product',{'name':'Sin precio aún','price':0,'code':three}))
  until(lambda:q('SELECT COUNT(*) FROM catalog_sources WHERE code=?',three),[(1,)]); self.assertEqual(q('SELECT COUNT(*) FROM catalog_sources')[0],(n[0]+1,)); self.assertEqual(q('SELECT COUNT(*) FROM catalog_prices WHERE code=?',three),[(0,)]); self.assertNotIn('reference',look(o1,p1,three))
  # Control de calidad: el superadministrador ve el origen, retira un aporte malo y lo repone; nadie más puede.
  S=ok(SU(X+'catalog')); self.assertEqual({x['bar'] for x in S['sources'][code]},{'Aprende Uno','Aprende Dos','Aprende Tres','Aprende Cuatro'}); self.assertEqual(o1(X+'catalog_source',{'code':code,'bar':i1,'hide':True})[0],401)
  ok(SU(X+'catalog_source',{'code':code,'bar':i1,'hide':True})); self.assertNotIn('reference',look(o4,p4)); ok(SU(X+'catalog_source',{'code':code,'bar':i1,'hide':False})); self.assertEqual(look(o4,p4)['reference']['last'],4500); self.assertEqual(SU(X+'catalog_source',{'code':code,'bar':99999,'hide':True})[0],404)
  # Fijar la ficha: deja de depender de cómo la llamen los bares. Los verificados nunca los cambia un bar.
  ok(SU(X+'catalog_save',{'code':code,'name':'Cola Oficial','presentation':'350 ml','category':'Gaseosas','brand':'Cola','status':'verificado','source':'Empaque'})); self.assertEqual(look(o4,p4)['catalog']['full'],'Cola Oficial 350 ml')
  ok(o4(p4+'product',{'name':'Mi Coca rara','price':3300,'code':'7702535001752'})); until(lambda:q("SELECT name FROM catalog_sources WHERE code='7702535001752' AND bar_id=?",i4),[('Mi Coca rara',)]); self.assertEqual(look(o1,p1,'7702535001752')['catalog']['full'],'Coca-Cola 600 ml')
  # Reiniciar no duplica ni pierde nada. Un bar archivado deja de contar.
  time.sleep(.5); a=(q('SELECT * FROM catalog_prices ORDER BY id'),q('SELECT * FROM catalog_sources ORDER BY code,bar_id')); stop(); start(); time.sleep(1); self.assertEqual((q('SELECT * FROM catalog_prices ORDER BY id'),q('SELECT * FROM catalog_sources ORDER BY code,bar_id')),a)
  q("UPDATE bars SET status='archived' WHERE id=?",i1); self.assertNotIn('reference',look(o4,p4)); q("UPDATE bars SET status='active' WHERE id=?",i1)
 def test_22m_reproductor_con_la_marca_de_cada_bar(self):
  ok=self.ok; import base64; X='/api/super/'; plan=T.P['premium']['id']; bars=[]; tv=lambda b: ok(Person()(b+'/api/tv/state')); pic=lambda n: b'\x89PNG'+bytes([n])*900; up=lambda r,n,**k: ok(SU(X+'update',{'bar':r['bar'],'name':r['n'],**({'logo':'data:image/png;base64,'+base64.b64encode(pic(n)).decode()} if n else {}),**k}))
  for i,n in enumerate(('Tele Uno','Tele Dos','Tele Tres')): r=ok(SU(X+'onboard',{'name':n,'plan':plan,'owner_name':'Dueño '+n,'owner_email':'tele%d@tv.co'%i})); bars.append({**r,'n':n,'b':'/bar/'+r['slug']})
  up(bars[0],1,address='Calle 1 # 2-3',city='Bogotá',phone='6011111111',phone2='3001112233'); up(bars[1],2,address='Carrera 9',phone='3009998877')
  A,B,C=[tv(r['b']) for r in bars]; self.assertEqual([x['bar']['id'] for x in (A,B,C)],[r['bar'] for r in bars]); self.assertEqual([x['bar']['name'] for x in (A,B,C)],['Tele Uno','Tele Dos','Tele Tres'])
  self.assertEqual({k:A['bar'][k] for k in ('whatsapp','address')},{'whatsapp':'3001112233','address':'Calle 1 # 2-3, Bogotá'}); self.assertEqual((B['bar']['whatsapp'],B['bar']['phone'],B['bar']['address']),('','3009998877','Carrera 9'))
  # Cada pantalla: su archivo exacto, distinto del de los demás. Sin logo propio no hay huella: sale el nombre, nunca un logo ajeno o genérico.
  self.assertTrue(A['bar']['logo'] and B['bar']['logo'] and A['bar']['logo']!=B['bar']['logo']); self.assertEqual(C['bar']['logo'],''); self.assertEqual([Person()(r['b']+'/logo.jpg?v=x',raw=True)[1] for r in bars[:2]],[pic(1),pic(2)])
  for x,others in ((A,('Tele Dos','Tele Tres','Carrera 9')),(B,('Tele Uno','Tele Tres','Calle 1')),(C,('Tele Uno','Tele Dos'))): self.assertFalse([o for o in others if o in json.dumps(x,ensure_ascii=False)])
  page=ok(Person()(bars[1]['b']+'/tv')); self.assertIn("'"+bars[1]['b']+"/logo.jpg?v='",page); self.assertNotIn('PRÓXIMAS CANCIONES',page); self.assertNotIn('id="side"',page)
  up(bars[0],3); n=tv(bars[0]['b'])['bar']['logo']; self.assertNotEqual(n,A['bar']['logo']); self.assertEqual(tv(bars[1]['b'])['bar'],B['bar'])   # cambió el logo de uno; el otro sigue igual
  r=urllib.request.urlopen(BASE+bars[0]['b']+'/api/tv/events',timeout=5); self.assertIn(n,r.readline().decode()); r.close()
  # Preferencias por bar, solo del administrador, y sobreviven al reinicio.
  o=Person(); ok(o('/api/owner/reset',{'token':bars[0]['link'].split('=')[1],'password':'clave-tele-1','invite':True})); ok(o('/api/owner/login',{'login':bars[0]['username'],'password':'clave-tele-1'}))
  self.assertEqual(A['screen'],{'mode':'logo','info':True}); S=bars[0]['b']+'/api/settings'; self.assertEqual(Person()(S,{'tv_mode':'limpia'})[0],401); self.assertEqual(o(S,{'tv_mode':'otra'})[0],400); self.assertNotEqual(o(bars[1]['b']+'/api/settings',{'tv_mode':'limpia'})[0],200)
  ok(o(S,{'tv_mode':'limpia','tv_info':False})); stop(); start(); self.assertEqual([tv(r['b'])['screen'] for r in bars],[{'mode':'limpia','info':False},{'mode':'logo','info':True},{'mode':'logo','info':True}]); ok(o(S,{'tv_mode':'franja'})); self.assertEqual(tv(bars[0]['b'])['screen'],{'mode':'franja','info':False})
 def test_22n_canciones_no_disponibles(self):
  ok=self.ok; X='/api/super/'; YT.update(on=True,v={},s=[],calls=[]); stop(); start({'YOUTUBE_API_KEY':'clave-simulada','RESCUE_EVERY':'1','RESCUE_SEARCHES':'4'})
  try:
   r=ok(SU(X+'onboard',{'name':'Bar Rescate','plan':T.P['premium']['id'],'owner_name':'Rosa Rescate','owner_email':'rosa@r.co'})); B='/bar/'+r['slug']; o=Person(); ok(o('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-rescate-1','invite':True})); ok(o('/api/owner/login',{'login':r['username'],'password':'clave-rescate-1'})); ok(o(B+'/api/settings',{'autodj':False,'cost':1}))
   def song(v,title,channel,licensed=True,dur='PT3M20S',**k): YT['v'][v]={'id':v,'snippet':{'title':title,'channelTitle':channel,'thumbnails':{}},'status':{'embeddable':k.get('embed',True),'privacyStatus':k.get('privacy','public'),'uploadStatus':'processed'},'contentDetails':{'duration':dur,'licensedContent':licensed,**({'regionRestriction':k['region']} if 'region' in k else {})}}
   V=lambda n:'R%010d'%n; tv=Person(); st=lambda: ok(tv(B+'/api/tv/state')); err=lambda rid,code=150: ok(tv(B+'/api/tv/ended',{'id':rid,'error':True,'code':code}))['advanced']; W=lambda sql_,*a:[tuple(x) for x in db_(sql_,a)]
   def db_(q,a=()):
    c=sqlite3.connect(DATA+'/bares/%d/rockola.db'%r['bar'],timeout=10); x=c.execute(q,a).fetchall(); c.commit(); c.close(); return x
   old=lambda n=10: db_("UPDATE requests SET started=started-? WHERE status='playing'",(n,)); P=[]
   for i in range(3): p=Person(); ok(p(B+'/api/access',{'phone':'31055599%02d'%i,'name':'Cliente %d'%i,'mesa':str(i+1)})); ok(o(B+'/api/credits',{'phone':'31055599%02d'%i,'amount':20})); P.append(p)
   credit=lambda p: ok(p(B+'/api/state'))['me']['credits']; mine=lambda p: ok(p(B+'/api/my/requests'))['items'][0]
   song(V(1),'Yeison Jiménez - Vete (Video Oficial)','Yeison Jimenez'); song(V(2),'Canción Dos (Video Oficial)','Artista Dos'); song(V(3),'Canción Tres','Artista Tres'); start_credit=credit(P[0])
   # Al pedir: lo que YouTube no deja insertar, está bloqueado en Colombia o es privado no entra a la fila ni cuesta.
   song(V(90),'Sin permiso','X',embed=False); song(V(91),'Bloqueada','X',region={'blocked':['CO']}); song(V(92),'Solo USA','X',region={'allowed':['US']}); song(V(93),'Privada','X',privacy='private')
   for n in (90,91,92,93,94): self.assertEqual(P[0](B+'/api/request',{'video':V(n)})[0],400)
   self.assertEqual(credit(P[0]),start_credit)
   for i in range(3): ok(P[i](B+'/api/request',{'video':V(i+1),'dedication':'Hola' if i==0 else ''}))
   a=st(); rid=a['current']['id']; self.assertEqual((a['current']['video'],[x['title'] for x in a['queue']]),(V(1),['Canción Dos (Video Oficial)','Canción Tres'])); old()
   # El dueño la bloqueó después: se reemplaza por la misma canción de una fuente autorizada. Mismo puesto, misma dedicatoria, sin cobrar de nuevo.
   song(V(1),'Yeison Jiménez - Vete (Video Oficial)','Yeison Jimenez',embed=False)
   song(V(10),'Yeison Jiménez - Vete (Karaoke)','Yeison Jimenez'); song(V(11),'Yeison Jiménez - Vete','Copias Piratas',licensed=False); song(V(12),'Vete','Otro Cantante'); song(V(13),'Yeison Jiménez - Vete en vivo','Yeison Jimenez'); song(V(14),'Yeison Jiménez - Vete','Yeison Jimenez',region={'blocked':['CO']}); song(V(15),'Yeison Jiménez - Vete 1 hora','Yeison Jimenez',dur='PT1H'); song(V(16),'Vete - Yeison Jimenez (Audio Oficial)','Yeison Jimenez - Topic')
   YT['s']=[V(n) for n in range(10,17)]; before=credit(P[0]); self.assertTrue(err(rid)); a=st(); self.assertEqual((a['current']['id'],a['current']['video'],a['current']['dedication'],len(a['queue'])),(rid,V(16),'Hola',2)); self.assertEqual(credit(P[0]),before)
   self.assertIn('otra versión',mine(P[0])['note']); self.assertEqual(ok(P[0](B+'/api/state'))['me']['song_note']['id'],rid); self.assertIsNone(ok(P[1](B+'/api/state'))['me']['song_note'])
   # Un aviso repetido no gasta más ni cambia nada: sin ciclos.
   n=len(YT['calls']); song(V(16),'Vete - Yeison Jimenez (Audio Oficial)','Yeison Jimenez - Topic',embed=False); YT['s']=[]; old(); self.assertTrue(err(rid)); a=st(); self.assertNotEqual(a['current']['id'],rid)
   # Sin otra versión: se avisa, se devuelve el crédito y sigue la próxima en su orden.
   x=mine(P[0]); self.assertEqual(x['status'],'rejected'); self.assertIn('No fue posible',x['note']); self.assertIn('Te devolvimos 1 crédito',x['note']); self.assertEqual(credit(P[0]),start_credit); self.assertEqual((a['current']['video'],[y['title'] for y in a['queue']]),(V(2),['Canción Tres']))
   # YouTube dice que sí se puede pero la pantalla falla: se intenta una vez; repetir el aviso no hace nada más. Error del sitio (153) nunca culpa a la canción.
   two=a['current']['id']; old(); self.assertFalse(err(two,153)); n=len(YT['calls'])
   for _ in range(4): self.assertFalse(err(two,150))
   self.assertEqual((len(YT['calls']),st()['current']['id']),(n,two)); self.assertFalse(ok(tv(B+'/api/tv/ended',{'id':two}))['advanced'])
   # Termina normal y cuenta como reproducida.
   old(1000); self.assertTrue(ok(tv(B+'/api/tv/ended',{'id':two}))['advanced']); three=st()['current']['id']; old(); self.assertTrue(err(three,101)); self.assertIsNone(st()['current']); self.assertIn('No fue posible',mine(P[2])['note'])
   # Revisión previa: una solicitud vieja en fila que se dañó se cambia ANTES de sonar, en su mismo puesto.
   for n,t in ((21,'Banda Uno - Tema Largo'),(22,'Banda Dos - Tema Viejo (Official Video)'),(23,'Banda Tres - Tema Final')): song(V(n),t,t.split(' - ')[0])
   for i in range(3): ok(P[i](B+'/api/request',{'video':V(21+i)}))
   ids=[x['id'] for x in [st()['current']]+st()['queue']]; song(V(30),'Banda Dos - Tema Viejo','BandaDosVEVO'); YT['s']=[V(30)]; YT['v'].pop(V(22)); db_('UPDATE requests SET created=created-7200 WHERE id=?',(ids[1],))
   for _ in range(60):
    if W('SELECT video FROM requests WHERE id=?',ids[1])[0][0]==V(30): break
    time.sleep(.2)
   a=st(); self.assertEqual([a['current']['id']]+[x['id'] for x in a['queue']],ids); self.assertEqual(W('SELECT video,status,swaps FROM requests WHERE id=?',ids[1]),[(V(30),'queued',1)])
   # Panel: cuentas y errores, solo para el administrador.
   H=ok(o(B+'/api/admin/music'))['health']; self.assertEqual(H['today'],{'played':1,'missing':4,'replaced':2,'errors':5}); self.assertEqual({x['result'] for x in H['faults']},{'reemplazada','sin alternativa','observada'}); self.assertEqual(tv(B+'/api/admin/music')[0],401)
   self.assertLessEqual(YT['calls'].count('search'),4)
   # Automática: se salta al instante y no vuelve; YouTube caído o muchos fallos sin confirmar no vacían la fila.
   db_("UPDATE requests SET status='rejected' WHERE status IN ('queued','playing')"); db_("UPDATE settings SET value='' WHERE key='current'"); db_("UPDATE settings SET value='1' WHERE key='autodj'"); db_("DELETE FROM auto_library")
   for n in range(40,52): song(V(n),'Auto %d'%n,'Auto'); db_("INSERT INTO auto_songs(video,title,artist,thumb,seconds,created) VALUES(?,?,?,'',200,?)",(V(n),'Auto %d'%n,'Auto',n))
   v=st()['current']; YT['v'].pop(v['video']); old(); self.assertTrue(err(v['id'],100)); self.assertNotEqual(st()['current']['video'],v['video']); self.assertEqual(W('SELECT COUNT(*) FROM no_disponible WHERE video=?',v['video']),[(1,)])
   moved=0
   for _ in range(8): old(); moved+=err(st()['current']['id'],150)
   self.assertLessEqual(moved,5); last=st()['current']['id']; self.assertEqual(W("SELECT result FROM music_fallas WHERE request=?",last),[('en espera',)]); old(1000); ok(tv(B+'/api/tv/ended',{'id':last})); self.assertEqual(W('SELECT status FROM requests WHERE id=?',last),[('rejected',)])
  finally: YT.update(on=False,v={},s=[],calls=[]); stop(); start()
 def test_22o_edicion_total_de_cuentas_y_establecimientos(self):
  ok=self.ok; stop(); start(); X='/api/super/'; plan=T.P['premium']['id']; bars=[]
  for i,n in enumerate(('Edita Uno','Edita Dos')):
   r=ok(SU(X+'onboard',{'name':n,'city':'Cali','plan':plan,'owner_name':'Dueña Total %d'%i,'owner_email':'total%d@ed.co'%i})); o=Person(); ok(o('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-total-%d'%i,'invite':True})); bars.append({**r,'b':'/bar/'+r['slug']})
  A,B=bars; items=lambda: ok(SU(X+'usuarios'))['items']; find=lambda mail: next(u for u in items() if u['email']==mail); key=lambda u:{'kind':u['kind'],'bar':u['bar_id'],'ref':u['ref']}; sheet=lambda k: ok(SU(X+'ficha?kind=%s&bar=%d&ref=%d'%(k['kind'],k['bar'],k['ref']))); put=lambda k,**v: SU(X+'ficha_guardar',{**k,**v})
  def enter(m,p,**k): w=Person(); return w,w('/api/entrar',{'email':m,'password':p,**k})
  mk=lambda kind,name,mail,bar,**k: ok(SU(X+'usuario_crear',{'kind':kind,'name':name,'email':mail,'bar':bar,'password':'inicial-22-o','force':False,**k})); mk('empleado','Eva Empleada','eva@ed.co',A['bar'],role='mesero'); mk('administrador','Ada Admin','ada@ed.co',A['bar']); mk('vendedor','Vito Vende','vito@ed.co',0)
  mails=('total0@ed.co','eva@ed.co','ada@ed.co','vito@ed.co'); own,emp,adm,ven=(key(find(m)) for m in mails); ident=lambda m: sheet(key(find(m)))['account']['id']; before={m:ident(m) for m in mails}; count=len(items())
  # Nadie más puede leer ni guardar una ficha, y sin la contraseña del súper no se toca el acceso, el rol, el estado ni los módulos.
  w,_=enter('total0@ed.co','clave-total-0')
  for who in (Person(),w): self.assertEqual(who(X+'ficha?kind=propietario&bar=%d&ref=%d'%(own['bar'],own['ref']))[0],401); self.assertEqual(who(X+'ficha_guardar',{**own,'person':{'name':'Intruso Total'}})[0],401)
  for v in ({'access':{'email':'x@ed.co'}},{'role':{'perms':[]}},{'role':{'status':'inactivo'}},{'config':{'off':['pos']}}): self.assertEqual(put(own,**v)[0],403,v)
  # El correo cambia el ingreso de verdad y conserva la contraseña y el número de cuenta.
  JPG='data:image/jpeg;base64,/9j/4AAQSkZJRg=='
  ok(put(own,person={'name':'Dora Nueva','phone':'3001234567','photo':JPG})); ok(put(own,access={'email':'dora@ed.co','username':'doranueva'},auth=SUPER_KEY)); s=sheet(own); self.assertEqual((s['account']['name'],s['account']['email'],s['account']['username'],bool(s['photo'])),('Dora Nueva','dora@ed.co','doranueva',True))
  self.assertEqual(ok(enter('dora@ed.co','clave-total-0')[1])['url'],'/propietarios'); self.assertEqual(enter('total0@ed.co','clave-total-0')[1][0],403); self.assertEqual(ident('dora@ed.co'),before['total0@ed.co'])
  for mail in ('eva@ed.co','TOTAL1@ed.co','vito@ed.co'): self.assertEqual(put(own,access={'email':mail},auth=SUPER_KEY)[0],409)
  self.assertEqual(put(own,access={'email':''},auth=SUPER_KEY)[0],400); self.assertEqual(put(own,person={'phone':'abc'})[0],400)
  # Todo o nada: si una parte está mal no se guarda ninguna.
  for v in ({'establishment':{'name':'x'}},{'config':{'cost':999}},{'establishment':{'phone':'abc'}}): self.assertEqual(put(own,person={'name':'No Queda'},**v)[0],400); self.assertEqual(sheet(own)['account']['name'],'Dora Nueva')
  # Rol y permisos: solo valores que existen; un campo inventado no cuela nada.
  ok(put(emp,person={'full_name':'Eva María Empleada','sign':'Eva M.'},role={'role':'cajero','perms':['ventas','cobrar']},auth=SUPER_KEY)); s=sheet(emp); self.assertEqual((s['account']['role'],sorted(s['account']['perms']),s['account']['name'],s['person'][1]['value']),('cajero',['cobrar','ventas'],'Eva María Empleada','Eva M.'))
  for v in ({'role':'dios'},{'perms':['todo']},{'status':'x'}): self.assertEqual(put(emp,role=v,auth=SUPER_KEY)[0],400)
  ok(put(emp,person={'admin':1,'password':'zzz','role':'administrador','active':0})); self.assertEqual(sheet(emp)['account']['role'],'cajero')
  e,x=enter('eva@ed.co','inicial-22-o'); ok(x); me=ok(e(A['b']+'/api/pos/me'))['user']; self.assertEqual((me['name'],sorted(me['perms'])),('Eva M.',['cobrar','ventas']))
  ok(put(emp,role={'status':'inactivo'},auth=SUPER_KEY)); self.assertEqual(e(A['b']+'/api/pos/me')[0],401); self.assertEqual(enter('eva@ed.co','inicial-22-o')[1][0],403); ok(put(emp,role={'status':'activo'},auth=SUPER_KEY)); e,x=enter('eva@ed.co','inicial-22-o'); ok(x)
  ok(put(ven,person={'city':'Pasto'},role={'status':'suspendido'},auth=SUPER_KEY)); self.assertEqual(find('vito@ed.co')['city'],'Pasto'); self.assertEqual(enter('vito@ed.co','inicial-22-o')[1][0],403); self.assertEqual(put(ven,establishment={'name':'Nada'})[0],400)
  # El establecimiento: se ve en recibos, clientes, TV y panel. El otro bar no cambia en nada.
  PNG='data:image/png;base64,iVBORw0KGgo='; other=lambda: (sheet({'kind':'bar','bar':B['bar'],'ref':0})['bar'],ok(Person()(B['b']+'/api/tv/state'))['bar']); was=other(); slug=sheet(own)['bar']['slug']
  ok(put(own,establishment={'name':'Bar Renombrado','department':'Valle del Cauca','category':'Discoteca','city':'Palmira','phone2':'3009990000','address':'Calle 5 # 6-7','about':'Salsa','logo':PNG},config={'cost':3,'tv_mode':'franja','autodj':False,'pos_nit':'900123'}))
  tv=ok(Person()(A['b']+'/api/tv/state')); self.assertEqual((tv['bar']['name'],tv['bar']['whatsapp'],tv['bar']['address'],tv['screen']['mode'],tv['room'],bool(tv['bar']['logo'])),('Bar Renombrado','3009990000','Calle 5 # 6-7, Palmira','franja','Bar Renombrado',True))
  me=ok(e(A['b']+'/api/pos/me')); self.assertEqual((me['name'],me['nit']),('Bar Renombrado','900123')); self.assertEqual(Person()(A['b']+'/logo.jpg',raw=True)[1],b'\x89PNG\r\n\x1a\n')
  c=Person(); ok(c(A['b']+'/api/access',{'phone':'3105550999','name':'Cliente Edita','mesa':'1'})); card=ok(c(A['b']+'/api/perfil/cliente'))['bar']; self.assertEqual((card['name'],card['department'],card['category']),('Bar Renombrado','Valle del Cauca','Discoteca')); self.assertEqual(ok(c(A['b']+'/api/state'))['cost'],3)
  self.assertEqual(sheet(own)['bar']['slug'],slug); self.assertEqual(other(),was)
  bar={'kind':'bar','bar':A['bar'],'ref':0}; ok(put(bar,config={'off':['games']},auth=SUPER_KEY)); self.assertEqual(sheet(own)['bar']['off'],['games']); self.assertEqual(put(bar,person={'name':'Nadie Aquí'})[0],400)
  # Cambiar de bar no cambia el número de la cuenta, su correo ni su contraseña.
  r=ok(SU(X+'usuario_mover',{**adm,'to_kind':'administrador','to_bar':B['bar'],'auth':SUPER_KEY})); self.assertEqual((r['ref'],ident('ada@ed.co')),(adm['ref'],before['ada@ed.co'])); self.assertEqual(ok(enter('ada@ed.co','inicial-22-o')[1])['url'],B['b']+'/admin')
  ok(SU(X+'usuario_mover',{**emp,'to_kind':'empleado','to_bar':B['bar'],'auth':SUPER_KEY})); self.assertEqual(ident('eva@ed.co'),before['eva@ed.co']); self.assertEqual(ok(enter('eva@ed.co','inicial-22-o')[1])['url'],B['b']+'/pos'); emp=key(find('eva@ed.co'))
  # Demostración es solo una marca. No se crearon ni borraron cuentas.
  ok(put(emp,demo=True)); self.assertTrue(find('eva@ed.co')['demo']); self.assertEqual(len(items()),count)
  p=ok(SU(X+'usuario_clave',{**emp,'generate':True,'force':True,'auth':SUPER_KEY}))['password']; self.assertTrue(ok(enter('eva@ed.co',p)[1]).get('change')); ok(enter('eva@ed.co',p,new='la-mia-propia-22')[1])
  # Súper administrador: siempre pide la contraseña, y no se puede degradar, desactivar ni mover.
  sup=key(next(u for u in items() if u['kind']=='super')); self.assertEqual(put(sup,person={'name':'Jefe Nuevo'})[0],403); ok(put(sup,person={'name':'Jefe Nuevo'},auth=SUPER_KEY)); self.assertEqual(sheet(sup)['account']['name'],'Jefe Nuevo'); self.assertEqual(put(sup,role={'status':'inactivo'},auth=SUPER_KEY)[0],409); self.assertEqual(put(sup,establishment={'name':'Otro Nombre'},auth=SUPER_KEY)[0],400)
  # Registro: quién, qué cuenta, qué campo, antes y después. Nunca contraseñas ni imágenes.
  L=ok(SU(X+'usuarios'))['changes']; text=json.dumps(L,ensure_ascii=False)+str([list(r) for r in sql('SELECT * FROM cambios')]); row=next(x for x in L if x['field'].startswith('Correo') and x['after']=='dora@ed.co'); self.assertEqual(row['before'],'total0@ed.co'); self.assertTrue(row['actor'] and row['created'])
  for x in (p,'la-mia-propia-22',SUPER_KEY,'inicial-22-o','base64','iVBOR'): self.assertNotIn(x,text)
  self.assertTrue(any(x['field']=='Nombre del bar' and (x['before'],x['after'])==('Edita Uno','Bar Renombrado') for x in L)); a=[sheet(key(find(m)))['account'] for m in ('dora@ed.co','eva@ed.co')]; stop(); start(); self.assertEqual([sheet(key(find(m)))['account'] for m in ('dora@ed.co','eva@ed.co')],a)
 def test_22p_categoria_obligatoria_y_productos_en_su_lugar(self):
  ok=self.ok; stop(); start(); X='/api/super/'; plan=T.P['premium']['id']; B=[]
  for i in (1,2): r=ok(SU(X+'onboard',{'name':'Bar Categoria %d'%i,'plan':plan,'owner_name':'Dueña Cat','owner_email':'cat%d@c.co'%i})); o=Person(); ok(o('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-cat-22p','invite':True})); ok(o('/api/owner/login',{'login':r['username'],'password':'clave-cat-22p'})); B.append(('/bar/'+r['slug']+'/api/pos/',o,r['bar']))
  (P,a,bid),(Q,b,_)=B; cats=lambda o=a,p=P:{c['name']:c for c in ok(o(p+'categories'))['items']}; prod=lambda i:next(x for x in ok(a(P+'products'))['items'] if x['id']==i); mk=lambda n,c,**k: ok(a(P+'product',{'name':n,'category':c,'price':5000,'cost':2000,'stock':10,**k}))['id']
  for n in ('Cervezas','Cócteles','Licores','Whisky','Ron','Aguardiente','Tequila','Ginebra','Vinos','Refrescos','Aguas','Energizantes','Comidas','Snacks','Otros'): self.assertIn(n,cats())
  # Obligatoria al crear; al editar sin mandarla se conserva la que tiene (antes caía en «General»).
  r=a(P+'product',{'name':'Sin nada','price':1000,'sin':1}); self.assertEqual(r[0],400); self.assertIn('categoría',r[1]['error']); self.assertEqual(a(P+'product',{'name':'Sin nada','price':1000,'category':'  '})[0],400); self.assertNotIn('General',cats())
  code='7709990005554'; code=code[:12]+str(-sum(int(x)*(3 if i%2==0 else 1) for i,x in enumerate(reversed(code[:12])))%10); beer=mk('Águila','Cervezas',code=code); guaro=mk('Aguardiente Antioqueño','Aguardiente'); coke=mk('Coca-Cola','Refrescos'); ok(a(P+'product',{'id':beer,'name':'Águila','price':5000,'cost':2000,'code':code})); self.assertEqual(prod(beer)['category'],'Cervezas'); self.assertEqual(cats()['Cervezas']['count'],1)
  # Se vende, y después se cambia de categoría: precio, existencias, código, ventas y movimientos siguen iguales.
  ok(a(P+'cash_open',{'base':0})); ok(a(P+'sale',{'items':[{'product':beer,'qty':3}],'method':'Efectivo','expected':15000})); was=prod(beer); inv=ok(a(P+'inventory?product=%d'%beer))['moves']; n=len(ok(a(P+'products'))['items']); db=sqlite3.connect(DATA+'/bares/%d/rockola.db'%bid); sold=lambda: db.execute('SELECT id,product,name,qty,price FROM pos_items ORDER BY id').fetchall(); before=sold()
  ids={k:v['id'] for k,v in cats().items()}; self.assertEqual(ok(a(P+'category_assign',{'items':[{'product':beer,'to':ids['Otros']},{'product':coke,'to':ids['Refrescos']}]}))['moved'],1); now=prod(beer); self.assertEqual({k:v for k,v in now.items() if k!='category'},{k:v for k,v in was.items() if k!='category'}); self.assertEqual((now['category'],now['stock'],len(ok(a(P+'products'))['items'])),('Otros',7,n)); self.assertEqual((ok(a(P+'inventory?product=%d'%beer))['moves'],sold()),(inv,before)); self.assertEqual((cats()['Cervezas']['count'],cats()['Otros']['count']),(0,1))
  # Todo o nada, y solo con lo de este bar.
  self.assertEqual(a(P+'category_assign',{'items':[{'product':beer,'to':ids['Ron']},{'product':99999,'to':ids['Ron']}]})[0],404); self.assertEqual(prod(beer)['category'],'Otros'); self.assertEqual([a(P+'category_assign',{'items':v})[0] for v in ([],'x',[{'product':beer,'to':99999}])],[400]*3)
  other=cats(b,Q); self.assertEqual(sum(c['count'] for c in other.values()),0); ok(a(P+'category',{'name':'Solo Mía'})); self.assertNotIn('Solo Mía',cats(b,Q)); self.assertEqual(b(Q+'category_assign',{'items':[{'product':beer,'to':other['Ron']['id']}]})[0],404); self.assertNotEqual(b(P+'category_assign',{'items':[{'product':beer,'to':ids['Ron']}]})[0],200)
  # Desactivar no borra ni mueve nada; eliminar con productos exige decir a dónde pasan; cambiar el nombre los lleva.
  ok(a(P+'category_toggle',{'id':ids['Otros']})); self.assertEqual((cats()['Otros']['hidden'],prod(beer)['category']),(1,'Otros')); ok(a(P+'category_toggle',{'id':ids['Otros']})); self.assertEqual(cats()['Otros']['hidden'],0); self.assertEqual(a(P+'category_remove',{'id':ids['Aguardiente']})[0],400); ok(a(P+'category',{'id':ids['Aguardiente'],'name':'Guaros','kind':'aguardiente'})); self.assertEqual(prod(guaro)['category'],'Guaros')
  ok(a(P+'category_remove',{'id':ids['Tequila']})); names=list(cats()); m=Person(); ok(a(P+'user',{'name':'Mesera Cat','email':'mesera@cat22.co','role':'mesero','perms':['ventas'],'password':'segura-22p-x','force':False})); ok(m('/api/entrar',{'email':'mesera@cat22.co','password':'segura-22p-x'})); self.assertEqual([m(P+x,{'id':ids['Ron'],'items':[{'product':beer,'to':ids['Ron']}]})[0] for x in ('category_assign','category_toggle')],[403]*2)
  db.close(); stop(); start(); self.assertEqual(list(cats()),names)   # al reiniciar no vuelven las que el bar eliminó
  # La propuesta por nombre acierta con los ejemplos y no adivina lo que no reconoce.
  import importlib; sys.path.insert(0,ROOT); C=importlib.import_module('categorias'); say=lambda n: next((h for h,w in C.HINTS if re.search(w,C.plain(n))),'')
  for n,c in (('Águila','Cervezas'),('Aguardiente Antioqueño','Aguardiente'),('Coca-Cola','Refrescos'),('Agua Cristal','Aguas'),('Aguardiente Cristal','Aguardiente'),('Old Parr 12','Whisky'),('Ron Medellín Añejo','Ron'),('Red Bull','Energizantes'),('Papas Margarita','Snacks'),('Margarita de fresa','Cócteles'),('Servicio de mesa','')): self.assertEqual(say(n),c,n)
 def test_22q_hora_del_ultimo_pedido_por_mesa(self):
  ok=self.ok; stop(); start(); X='/api/super/'; plan=T.P['premium']['id']; B=[]
  for i in (1,2):
   r=ok(SU(X+'onboard',{'name':'Bar Horas %d'%i,'plan':plan,'owner_name':'Dueña Horas','owner_email':'horas%d@c.co'%i})); o=Person(); ok(o('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-horas-22q','invite':True})); ok(o('/api/owner/login',{'login':r['username'],'password':'clave-horas-22q'})); B.append(('/bar/%s/api/pos/'%r['slug'],o,r['bar']))
  (P,a,bid),(Q,b,_)=B; beer,coke=[ok(a(P+'product',{'name':n,'price':v,'cost':1000,'stock':50}))['id'] for n,v in (('Cerveza H',5000),('Gaseosa H',3000))]; db=sqlite3.connect(DATA+'/bares/%d/rockola.db'%bid); db.row_factory=sqlite3.Row
  spot=lambda k,p=P,o=a: next(x for x in ok(o(p+'accounts'))['places'] if x['key']==k); hist=lambda k,p=P,o=a: ok(o(p+'rounds?place='+urllib.parse.quote(k)))['items']; send=lambda k,items,**e: ok(a(P+'add',{'mesa':k,'items':items,**e})); acc=lambda sid: next(x for x in ok(a(P+'accounts'))['accounts'] if x['id']==sid)
  m=Person(); ok(a(P+'user',{'name':'Mesera Horas','email':'mh@h.co','role':'mesero','perms':['ventas','mesas'],'password':'segura-22q-x','force':False})); ok(m('/api/entrar',{'email':'mh@h.co','password':'segura-22q-x'}))
  # Un primer pedido guarda su hora; el segundo la cambia; el historial conserva los dos, aunque sea el mismo producto.
  self.assertEqual((spot('5')['last'],hist('5')),(0,[])); t0=int(time.time()); sid=ok(m(P+'add',{'mesa':'5','items':[{'product':beer,'qty':2}]}))['sale']; one=spot('5')['last']; self.assertTrue(t0<=one<=time.time()); time.sleep(1.2)
  send('5',[{'product':beer,'qty':3},{'product':0,'name':'Cover','price':7000,'qty':1}],key='misma-22q'); two=spot('5')['last']; self.assertGreater(two,one); a(P+'add',{'mesa':'5','items':[{'product':beer,'qty':3},{'product':0,'name':'Cover','price':7000,'qty':1}],'key':'misma-22q'})
  h=hist('5'); self.assertEqual([(x['created'],x['actor'],[(i['name'],i['qty'],i['price']) for i in x['items']],x['open']) for x in h][1],(one,'Mesera Horas',[('Cerveza H',2,5000)],True)); self.assertEqual((len(h),h[0]['created'],[(i['name'],i['qty']) for i in h[0]['items']]),(2,two,[('Cerveza H',3),('Cover',1)]))
  row=db.execute('SELECT * FROM pos_rounds ORDER BY id').fetchone(); self.assertEqual((row['bar'],row['mesa'],row['sale']),(bid,'5',sid)); self.assertTrue(row['user'])
  # Un pedido que falla no deja registro; la venta de mostrador no es de ninguna mesa.
  self.assertNotEqual(a(P+'add',{'mesa':'5','items':[{'product':beer,'qty':1},{'product':99999,'qty':1}]})[0],200); ok(a(P+'cash_open',{'base':0})); ok(a(P+'sale',{'items':[{'product':coke,'qty':1}],'method':'Efectivo','expected':3000})); self.assertEqual(db.execute('SELECT COUNT(*) FROM pos_rounds').fetchone()[0],2)
  # Ni la base permite cambiarlo o borrarlo.
  for q in ('UPDATE pos_rounds SET created=1','UPDATE pos_rounds SET items=\'[]\'','DELETE FROM pos_rounds'):
   with self.assertRaises(sqlite3.DatabaseError): db.execute(q)
   db.rollback()
  # Cada mesa y cada bar, lo suyo.
  send('6',[{'product':coke,'qty':1}]); self.assertEqual((len(hist('6')),len(hist('5')),hist('5',Q,b),spot('5',Q,b)['last']),(1,2,[],0)); self.assertNotEqual(b(P+'rounds?place=5')[0],200); self.assertEqual(Person()(P+'rounds?place=5')[0],401)
  for bad in ("x' OR 1=1 --",'#abc','#','','%'): self.assertEqual(hist(bad),[])
  # Trasladar: la hora sigue a la cuenta y el pedido conserva la mesa donde se hizo. Unir: gana el más reciente.
  ok(a(P+'move',{'sale':sid,'to':'7'})); self.assertEqual((spot('7')['last'],spot('5')['last'],len(hist('5')),{x['mesa'] for x in hist('7')}),(two,0,2,{'5'}))
  six=next(x['id'] for x in ok(a(P+'accounts'))['accounts'] if x['mesa']=='6'); late=spot('6')['last']; ok(a(P+'merge',{'sale':six,'into':sid})); self.assertEqual((spot('7')['last'],len(hist('7'))),(max(late,two),3))
  # Reiniciar el sistema, cobrar (la mesa queda libre) y volver a abrirla: nada se pierde.
  before=hist('7'); stop(); start(); self.assertEqual(hist('7'),before); self.assertEqual(acc(sid)['last']['created'],late)
  ok(a(P+'pay',{'sale':sid,'method':'Efectivo','amount':acc(sid)['balance']})); self.assertEqual((spot('7')['state'],spot('7')['last'],len(hist('5'))),('libre',0,2)); ok(a(P+'close_table',{'mesa':'5'})); send('5',[{'product':coke,'qty':2}]); h=hist('5'); self.assertEqual([x['open'] for x in h],[True,False,False]); self.assertEqual([x['created'] for x in h[1:]],[two,one])
  # Cuenta anterior a esta función: muestra la hora de su último producto, sin inventar pedidos en el historial.
  ok(a(P+'add',{'mesa':'9','items':[{'product':coke,'qty':1}]})); old=next(x['id'] for x in ok(a(P+'accounts'))['accounts'] if x['mesa']=='9'); db.execute('UPDATE pos_rounds SET account=0 WHERE account=?',(old,)); db.commit(); self.assertEqual((acc(old)['last']['id'],acc(old)['last']['items']),(0,[])); self.assertGreater(spot('9')['last'],0)
  # Muchos envíos: por páginas, sin saltos ni repetidos.
  for _ in range(42): send('20',[{'product':0,'price':100,'qty':1}])
  r=ok(a(P+'rounds?place=20')); s=ok(a(P+'rounds?place=20&before=%d'%r['items'][-1]['id'])); self.assertEqual((len(r['items']),r['more'],len(s['items']),s['more'],len({x['id'] for x in r['items']+s['items']})),(40,True,2,False,42)); db.close()
 def test_22r_orden_de_los_botones_del_panel(self):
  ok=self.ok; stop(); start(); X='/api/super/'; plan=T.P['premium']['id']; B=[]; U='api/panel/botones'
  for i in (1,2):
   r=ok(SU(X+'onboard',{'name':'Bar Botones %d'%i,'plan':plan,'owner_name':'Dueña','owner_email':'botones%d@c.co'%i})); o=Person(); ok(o('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-botones-22r','invite':True})); ok(o('/api/owner/login',{'login':r['username'],'password':'clave-botones-22r'})); B.append(('/bar/%s/'%r['slug'],o,r['bar']))
  (P,a,bid),(Q,b,_)=B; dump=lambda:[x for x in sqlite3.connect(DATA+'/bares/%d/rockola.db'%bid).iterdump() if 'botones:' not in x and 'sqlite_sequence' not in x]
  self.assertEqual(ok(a(P+U))['orden'],[]); before=dump(); mine=['Mesas','POS – PUNTO DE VENTA','Configuración']
  self.assertEqual(ok(a(P+U,{'orden':mine}))['orden'],mine); self.assertEqual(before,dump()); stop(); start(); self.assertEqual(ok(a(P+U))['orden'],mine)
  # Nadie sin sesión, de otro bar o empleado lo ve ni lo cambia; el otro bar conserva el suyo.
  ok(a(P+'api/pos/user',{'name':'Mesera B','email':'mb22r@c.co','role':'mesero','perms':['ventas','mesas'],'password':'segura-22r-x','force':False})); m=Person(); ok(m('/api/entrar',{'email':'mb22r@c.co','password':'segura-22r-x'}))
  for who in (Person(),b,m): self.assertEqual((who(P+U)[0],who(P+U,{'orden':[]})[0]),(401,401))
  self.assertEqual((ok(b(Q+U))['orden'],ok(a(P+U))['orden']),([],mine))
  for bad in (None,'x',{},[1],[''],['a','a'],['x'*81],[str(i) for i in range(61)]): self.assertEqual(a(P+U,{'orden':bad})[0],400,bad)
  self.assertEqual(ok(a(P+U))['orden'],mine); self.assertEqual(ok(a(P+U,{'orden':[]}))['orden'],[]); self.assertEqual(before[:1],dump()[:1])
  # El portal del propietario guarda el suyo aparte, y solo lo cambia el propietario de ese bar.
  G=P+U+'?panel=portal'; two=['Música','Sistema POS']; ok(a(P+U,{'orden':mine})); self.assertEqual(ok(a(G))['orden'],[]); self.assertEqual(ok(a(P+U,{'orden':two,'panel':'portal'}))['orden'],two); self.assertEqual((ok(a(G))['orden'],ok(a(P+U))['orden']),(two,mine))
  for who in (Person(),b,m): self.assertEqual((who(G)[0],who(P+U,{'orden':[],'panel':'portal'})[0]),(401,401))
  self.assertIn('/nebula/ordenar.js',ok(Person()('/propietarios'))); self.assertIn('/nebula/ordenar.js',ok(Person()('/admin'))); self.assertNotIn('ordenar.js',ok(Person()('/cliente')))
 def test_22s_enviar_a_mesa_o_barra_con_descuento(self):
  ok=self.ok; stop(); start(); r=ok(SU('/api/super/onboard',{'name':'Bar Envios','plan':T.P['premium']['id'],'owner_name':'Dueña','owner_email':'envios@c.co'})); a=Person(); ok(a('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-envios-22s','invite':True})); ok(a('/api/owner/login',{'login':r['username'],'password':'clave-envios-22s'})); P='/bar/%s/api/pos/'%r['slug']
  x=ok(a(P+'product',{'name':'Cerveza E','price':5000,'cost':1000,'stock':20}))['id']; acc=lambda k:next(s for s in ok(a(P+'accounts'))['accounts'] if s['mesa']==k); send=lambda k,q,**e:a(P+'add',{'mesa':k,'items':[{'product':x,'qty':q}],**e}); stock=lambda:next(p['stock'] for p in ok(a(P+'products'))['items'] if p['id']==x)
  ok(send('4',2)); self.assertEqual((acc('4')['discount'],acc('4')['balance']),(0,10000))
  # Se suma a lo que había: productos y descuento. El mismo envío repetido no se registra dos veces.
  for _ in range(2): ok(send('4',1,expected=5000,discount=1000,key='envio-22s-1'))
  ok(send('4',1,discount=500)); s=acc('4'); self.assertEqual((s['subtotal'],s['discount'],s['balance'],sum(i['qty'] for i in s['items']),stock()),(20000,1500,18500,4,16))
  ok(send('barra 2',3,discount=2000)); s=acc('barra 2'); self.assertEqual((s['balance'],len(ok(a(P+'rounds?place=barra%202'))['items'])),(13000,1))
  # Un descuento imposible no deja nada a medias.
  for bad in (5001,-1,'x',True): self.assertNotEqual(send('4',1,discount=bad)[0],200,bad)
  ok(a(P+'user',{'name':'Mesero E','email':'me22s@c.co','role':'mesero','perms':['ventas','mesas'],'password':'segura-22s-x','force':False})); m=Person(); ok(m('/api/entrar',{'email':'me22s@c.co','password':'segura-22s-x'}))
  self.assertEqual(m(P+'add',{'mesa':'4','items':[{'product':x,'qty':1}],'discount':100})[0],403); ok(m(P+'add',{'mesa':'4','items':[{'product':x,'qty':1}],'discount':0}))
  s=acc('4'); self.assertEqual((s['subtotal'],s['discount'],stock()),(25000,1500,12))
 def test_22t_autorregistro_y_prueba_de_24_horas(self):
  import base64,struct,zlib
  ok=self.ok; stop(); start(); R='/api/sitio/registro'; chunk=lambda k,d:struct.pack('>I',len(d))+k+d+struct.pack('>I',zlib.crc32(k+d))
  png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',4,4,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+b'\xff\0\0'*4)*4))+chunk(b'IEND',b''); logo='data:image/png;base64,'+base64.b64encode(png).decode()
  form={'name':'Lucía Prueba','email':'Lucia22t@c.co','phone':'300 555 2201','password':'clave-auto-22t','confirm':'clave-auto-22t','bar':'Bar Autónomo','city':'Cali','address':'','type':'Bar','logo':logo,'terms':True}
  count=lambda:sql('SELECT COUNT(*) n FROM bars')[0]['n']; was=count(); old=sql("SELECT * FROM subscriptions ORDER BY bar_id"); page=ok(Person()('/admin'))
  bad=[('terms',False),('name','L'),('email','no-es'),('email',''),('phone','123'),('password','corta'),('confirm','otra-clave-22t'),('bar','a'),('city',''),('type','Nave'),('logo',''),('logo','data:image/png;base64,'+base64.b64encode(png[:30]).decode()),('logo',base64.b64encode(b'<svg onload=1>').decode()),('email','horas1@c.co'),('web','x')]
  for k,v in bad: self.assertIn(Person()(R,{**form,k:v})[0],(400,409),(k,v))
  self.assertEqual(count(),was)
  # Dos envíos a la vez: un solo bar.
  got=[]; one,two=Person(),Person(); th=[threading.Thread(target=lambda q=q:got.append((q,q(R,form)))) for q in (one,two)]; [x.start() for x in th]; [x.join() for x in th]
  self.assertEqual(sorted(g[1][0] for g in got),[200,409]); a=next(q for q,r in got if r[0]==200); self.assertEqual(count(),was+1); s=ok(a('/api/owner/state')); P='/bar/%s/'%s['bar']['slug']; i=s['bar']['id']
  self.assertEqual((s['bar']['name'],s['must_change'],s['subscription']['state'],s['trial']['state'],s['trial']['ends']-s['trial']['starts'],all(m['state']=='on' for m in s['modules'])),('Bar Autónomo',False,'prueba','activa',86400,True)); self.assertTrue(86390<s['trial']['left']<=86400)
  self.assertEqual(Person()(P+'logo.jpg',raw=True)[1],png); r=sql('SELECT * FROM autorregistro WHERE bar_id=?',i)[0]; self.assertEqual((r['state'],r['ends']-r['starts'],r['registered']),('activa',86400,r['starts'])); self.assertNotIn('clave-auto-22t',str(sql('SELECT * FROM owners')))
  # Duplicados, incluso con otro correo.
  for e in ({'phone':'3005552299','bar':'Otro Bar T'},{'email':'x22t@c.co','bar':'Otro Bar T'},{'email':'x22t@c.co','phone':'3005552299','bar':'BAR autonomo','city':'cali'}): self.assertEqual(Person()(R,{**form,**e})[0],409,e)
  b=Person(); ok(b(R,{**form,'email':'b22t@c.co','phone':'3005552202','city':'Pasto'})); sb=ok(b('/api/owner/state')); self.assertEqual(sb['bar']['slug'],'bar-autonomo-2'); Q='/bar/bar-autonomo-2/'
  # Módulos reales, y cada bar lo suyo.
  ok(a(P+'api/pos/product',{'name':'Cerveza T','price':5000,'cost':2000,'stock':9})); self.assertEqual(ok(b(Q+'api/pos/products'))['items'],[]); self.assertNotEqual(b(P+'api/pos/products')[0],200); self.assertNotEqual(b(P+'api/admin/clients')[0],200); self.assertEqual(b('/api/super/autorregistros')[0],401)
  self.assertIn('PRUEBA=',ok(a(P+'admin'))); self.assertNotIn('Bar Autónomo',[x['name'] for x in ok(Person()('/api/entrar/bares'))['items']])
  # Salir y volver a entrar por el acceso de siempre.
  ok(a('/api/owner/logout',{})); self.assertEqual(a('/api/owner/state')[0],401); ok(a('/api/owner/login',{'login':'lucia22t@c.co','password':'clave-auto-22t'})); self.assertEqual(ok(Person()('/api/entrar',{'email':'lucia22t@c.co','password':'clave-auto-22t'}))['url'],'/propietarios')
  row=lambda:next(x for x in ok(SU('/api/super/autorregistros'))['items'] if x['bar']==i); x=row(); self.assertEqual((x['name'],x['owner'],x['email'],x['city'],x['state'],x['contracted'],x['logo']),('Bar Autónomo','Lucía Prueba','lucia22t@c.co','Cali','activa',False,True)); self.assertEqual(SU('/api/super/autorregistro_logo?bar=%d'%i,raw=True)[1],png); self.assertEqual(Person()('/api/super/autorregistro_logo?bar=%d'%i)[0],401)
  # Un segundo antes sigue abierto; al cumplirse, se cierra en la siguiente solicitud y no se borra nada.
  now=int(time.time()); sql('UPDATE subscriptions SET expires=? WHERE bar_id=?',now+3,i); self.assertEqual(a(P+'api/pos/products')[0],200); time.sleep(4); code,err=a(P+'api/pos/products'); self.assertEqual(code,503); self.assertIn('prueba gratuita',err['error'])
  s=ok(a('/api/owner/state')); self.assertEqual((s['trial']['state'],s['trial']['left'],s['subscription']['state_name'],s['bar']['active']),('finalizada',0,'Prueba finalizada',False)); self.assertEqual((row()['state'],sql('SELECT state FROM autorregistro WHERE bar_id=?',i)[0]['state']),('finalizada','finalizada')); stop(); start(); self.assertEqual(a(P+'api/pos/products')[0],503)
  self.assertEqual(ok(a('/api/entrar',{'email':'lucia22t@c.co','password':'clave-auto-22t'}))['url'],'/propietarios'); self.assertEqual(b(Q+'api/pos/products')[0],200)
  # Ampliar, activar a mano, suspender y contratar.
  ok(SU('/api/super/sub_extend',{'bar':i,'days':1})); self.assertEqual((row()['state'],[p['name'] for p in ok(a(P+'api/pos/products'))['items']]),('activa',['Cerveza T'])); self.assertTrue(86380<ok(a('/api/owner/state'))['trial']['left']<=86400)
  ok(SU('/api/super/status',{'bar':i,'active':False})); self.assertEqual((row()['state'],a(P+'api/pos/products')[0]),('suspendida',503)); ok(SU('/api/super/status',{'bar':i,'active':True})); self.assertEqual(row()['state'],'activa')

  sql('UPDATE subscriptions SET hold_until=0,expires=? WHERE bar_id=?',int(time.time())-1,i); self.assertEqual(a(P+'api/pos/products')[0],503); ok(SU('/api/super/status',{'bar':i,'active':True})); self.assertEqual(a(P+'api/pos/products')[0],200)
  sql('UPDATE subscriptions SET hold_until=0 WHERE bar_id=?',i); self.assertEqual(a(P+'api/pos/products')[0],503); ok(SU('/api/super/sub_pay',{'bar':i,'plan':T.P['premium']['id'],'cycle':'mensual','amount':90000,'note':'transferencia 22t'}))
  self.assertEqual([p['name'] for p in ok(a(P+'api/pos/products'))['items']],['Cerveza T']); s=ok(a('/api/owner/state')); self.assertNotIn('trial',s); self.assertEqual(s['subscription']['state'],'activa'); x=row(); self.assertEqual((x['state'],x['contracted']),('contratada',True)); self.assertNotIn('PRUEBA=',ok(a(P+'admin')))
  # Los bares de siempre, igual: ni su suscripción ni su página cambiaron.
  self.assertEqual(old,[r for r in sql('SELECT * FROM subscriptions ORDER BY bar_id') if r['bar_id'] in {o['bar_id'] for o in old}]); self.assertEqual(page,ok(Person()('/admin'))); self.assertNotIn('PRUEBA=',page)
  self.assertIn('id="registro">Solicitar demostración</a>',ok(Person()('/nebula-club'))); self.assertIn('24 horas',ok(Person()('/terminos')))
 def test_22u_traslado_completo_de_cuentas(self):
  ok=self.ok; stop(); start(); X='/api/super/'; r=ok(SU(X+'onboard',{'name':'Bar Traslados','plan':T.P['premium']['id'],'owner_name':'Dueña T','owner_email':'traslados@c.co'})); a=Person(); ok(a('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-traslado-22u','invite':True})); ok(a('/api/owner/login',{'login':r['username'],'password':'clave-traslado-22u'}))
  B='/bar/%s'%r['slug']; P=B+'/api/pos/'; beer,rum,coke=[ok(a(P+'product',{'name':n,'price':v,'cost':1000,'stock':200}))['id'] for n,v in (('Cerveza T',5000),('Ron T',60000),('Gaseosa T',3000))]; db=sqlite3.connect(DATA+'/bares/%d/rockola.db'%r['bar'],timeout=15); db.row_factory=sqlite3.Row
  def staff(n):
   m=Person(); ok(a(P+'user',{'name':'Mesero %d'%n,'email':'mt%d@t.co'%n,'role':'mesero','perms':['ventas','mesas','cobrar','pedidos'],'password':'segura-22u-x','force':False})); ok(m('/api/entrar',{'email':'mt%d@t.co'%n,'password':'segura-22u-x'})); return m
  m1,m2=staff(1),staff(2); ok(a(P+'cash_open',{'base':0}))
  Q=lambda q,*v:[tuple(x) for x in db.execute(q,v)]; accs=lambda k:[x for x in ok(a(P+'accounts'))['accounts'] if x['mesa']==k and (x['items'] or x['paid'])]; spot=lambda k:next(x for x in ok(a(P+'accounts'))['places'] if x['key']==k)
  same=lambda x:([(i['id'],i['product'],i['name'],i['qty'],i['price'],i['order_id'],i['actor'],i['created']) for i in x['items']],x['payments'],x['subtotal'],x['discount'],x['total'],x['paid'],x['balance'],x['last'])
  every=lambda:'\n'.join(l for l in db.iterdump() if 'pos_keys' not in l); stockof=lambda:(Q('SELECT id,stock FROM pos_products ORDER BY id'),Q('SELECT COUNT(*) FROM pos_stock'))
  def client(mesa,n):
   c=Person(); ok(c(B+'/api/access',{'phone':'30055500%02d'%n,'name':'Cliente Traslado','mesa':mesa})) ; return c
  # Cuenta con de todo: repetidos, tres equipos, pedido aceptado, pedido por confirmar, descuento, abono y solicitud de la cuenta.
  ana=client('5',1); ok(m1(P+'add',{'mesa':'5','items':[{'product':beer,'qty':2},{'product':rum,'qty':1}]})); ok(m2(P+'add',{'mesa':'5','items':[{'product':beer,'qty':3}]})); ok(a(P+'add',{'mesa':'5','items':[{'product':beer,'qty':1},{'product':0,'name':'Cover','price':7000,'qty':2}]}))
  ok(ana(B+'/api/menu/order',{'items':[{'product':coke,'qty':2}]})); first=Q('SELECT MAX(id) FROM orders')[0][0]; ok(m1(P+'order',{'id':first,'state':'preparing'})); ok(ana(B+'/api/menu/order',{'items':[{'product':coke,'qty':1},{'product':beer,'qty':1}]})); wait=first+1
  s=accs('5')[0]; ok(a(P+'discount',{'sale':s['id'],'value':4000})); ok(m1(P+'pay',{'sale':s['id'],'method':'Efectivo','amount':20000})); ok(ana(B+'/api/service',{'kind':'cuenta'}))
  was=accs('5')[0]; units=stockof(); self.assertEqual((was['total'],was['paid'],was['balance']),(106000,20000,86000)); cash=ok(a(P+'cash'))['open']['expected']
  # Mesa → barra: todo igual, la mesa de origen limpia y la de destino con sus solicitudes.
  x=ok(m1(P+'move',{'sale':s['id'],'from':'5','to':'barra 3','key':'t1'})); now=accs('barra 3'); self.assertEqual((x['sale'],len(now),same(now[0])),(s['id'],1,same(was))); self.assertEqual((accs('5'),spot('5')['state'],spot('5')['clients'],spot('barra 3')['state'],spot('barra 3')['clients']),([],'libre',0,'cobrar',1))
  self.assertEqual(Q('SELECT id,mesa,status FROM orders ORDER BY id'),[(first,'barra 3','accepted'),(wait,'barra 3','pending')]); self.assertEqual(Q("SELECT mesa,kind,status FROM services"),[('barra 3','cuenta','pending')]); self.assertEqual((stockof(),ok(a(P+'cash'))['open']['expected']),(units,cash))
  # Repetir el envío (misma clave, u otra después de perder la conexión) no mueve ni duplica nada.
  photo=every(); self.assertEqual(ok(m1(P+'move',{'sale':s['id'],'from':'5','to':'barra 3','key':'t1'})),x); self.assertEqual(ok(m1(P+'move',{'sale':s['id'],'from':'5','to':'barra 3','key':'t1-otra'}))['sale'],s['id']); self.assertEqual(every(),photo)
  # Otro empleado que aún la veía en la mesa 5 no la arrastra a otra parte.
  e=m2(P+'move',{'sale':s['id'],'from':'5','to':'9'}); self.assertEqual(e[0],409); self.assertIn('Barra 3',e[1]['error']); self.assertEqual(every(),photo)
  # Aceptar después el pedido pendiente, o pedir otra vez desde el celular, llega a la cuenta trasladada y no abre otra.
  ok(m2(P+'order',{'id':wait,'state':'preparing'})); ok(ana(B+'/api/menu/order',{'items':[{'product':coke,'qty':1}]})); ok(m2(P+'order',{'id':wait+1,'state':'preparing'})); self.assertEqual((accs('5'),len(accs('barra 3')),accs('barra 3')[0]['balance']),([],1,86000+8000+3000))
  log=Q("SELECT actor,detail,created FROM pos_log WHERE action='Trasladó cuenta'"); self.assertEqual((len(log),log[0][0]),(1,'Mesero 1')); self.assertIn('Mesa 5 → Barra 3',log[0][1]); self.assertIn('$106.000',log[0][1]); self.assertAlmostEqual(log[0][2],time.time(),delta=60)
  # Destino ocupado: avisa, y al confirmar suma exactamente las dos cuentas.
  ok(m2(P+'add',{'mesa':'8','items':[{'product':beer,'qty':2}]})); ok(m2(P+'pay',{'sale':accs('8')[0]['id'],'method':'Transferencia','amount':1000})); one,two=accs('barra 3')[0],accs('8')[0]; photo=every(); self.assertEqual(m1(P+'move',{'sale':one['id'],'from':'barra 3','to':'8'})[0],409); self.assertEqual(every(),photo)
  u=ok(m1(P+'move',{'sale':one['id'],'from':'barra 3','to':'8','merge':True,'key':'t2'})); j=accs('8'); self.assertEqual((u['sale'],len(j),accs('barra 3')),(two['id'],1,[])); j=j[0]
  for k in ('subtotal','discount','total','paid','balance'): self.assertEqual(j[k],one[k]+two[k],k)
  self.assertEqual(sorted(i['id'] for i in j['items']),sorted(i['id'] for i in one['items']+two['items'])); self.assertEqual((ok(m1(P+'move',{'sale':one['id'],'from':'barra 3','to':'8','merge':True,'key':'t2-otra'}))['sale'],accs('8')[0]['balance']),(two['id'],j['balance'])); self.assertEqual(m2(P+'move',{'sale':one['id'],'from':'barra 3','to':'12'})[0],409)
  # Un equipo que tenía abierta la cuenta anterior guarda en la cuenta unida, no en una nueva.
  z=ok(m2(P+'add',{'sale':one['id'],'items':[{'product':coke,'qty':1}]})); self.assertEqual((z['sale'],z['place'],accs('8')[0]['balance'],accs('barra 3'),accs('5')),(two['id'],'Mesa 8',j['balance']+3000,[],[])); self.assertEqual(ok(a(P+'accounts'))['merged'][str(one['id'])],two['id'])
  self.assertEqual((spot('8')['clients'],Q("SELECT DISTINCT mesa FROM orders"),Q("SELECT mesa FROM services WHERE status='pending'")),(1,[('8',)],[('8',)]))
  # Error a mitad del traslado: todo vuelve a como estaba.
  for what in ('BEFORE INSERT ON pos_log','BEFORE UPDATE OF mesa ON customers','BEFORE UPDATE OF mesa ON orders'):
   photo=every(); db.execute("CREATE TRIGGER falla %s BEGIN SELECT RAISE(ABORT,'falla de prueba'); END"%what); db.commit()
   try: code=m1(P+'move',{'sale':two['id'],'from':'8','to':'14'})[0]
   except Exception: code=0
   self.assertNotEqual(code,200); db.execute('DROP TRIGGER falla'); db.commit(); self.assertEqual(every(),photo)
  # Mesa con la cuenta dividida: solo pasa la elegida; clientes y pedidos por confirmar se quedan con la otra.
  bob=client('10',2); ok(m1(P+'add',{'mesa':'10','items':[{'product':beer,'qty':4}]})); d=accs('10')[0]; ok(m1(P+'split',{'sale':d['id'],'items':[{'item':d['items'][0]['id'],'qty':1}]})); ok(bob(B+'/api/menu/order',{'items':[{'product':coke,'qty':1}]})); half=accs('10'); ok(m1(P+'move',{'sale':half[1]['id'],'from':'10','to':'11'})); self.assertEqual((accs('10')[0]['balance'],accs('11')[0]['balance'],spot('10')['clients'],spot('11')['clients'],Q('SELECT mesa FROM orders ORDER BY id DESC LIMIT 1')),(15000,5000,1,0,[('10',)]))
  # Ocho equipos a la vez: unos trasladan la misma cuenta y otros le agregan. Queda una sola cuenta con todo.
  ok(m1(P+'add',{'mesa':'15','items':[{'product':beer,'qty':1}]})); sid=accs('15')[0]['id']; out=[]
  def go(k):
   p=m1 if k%2 else m2; out.append((k,p(P+'move',{'sale':sid,'from':'15','to':str(16+k)})[0]) if k<4 else (k,p(P+'add',{'sale':sid,'items':[{'product':beer,'qty':1}]})[0]))
  import threading; th=[threading.Thread(target=go,args=(k,)) for k in range(8)]; [t.start() for t in th]; [t.join() for t in th]
  self.assertEqual((sorted(c for k,c in out if k<4),[c for k,c in out if k>3]),([200,409,409,409],[200]*4)); alive=[x for k in range(15,20) for x in accs(str(k))]; self.assertEqual([(x['id'],x['balance']) for x in alive],[(sid,25000)])
  # Cobrada después del traslado: un solo comprobante por el total, y sin permiso no se traslada.
  ok(m1(P+'pay',{'sale':two['id'],'method':'Efectivo','amount':accs('8')[0]['balance']})); self.assertEqual((Q('SELECT status,mesa FROM pos_sales WHERE id=?',two['id']),spot('8')['state']),([('paid','8')],'libre')); self.assertEqual(m1(P+'move',{'sale':two['id'],'from':'8','to':'9'})[0],409); self.assertEqual(Person()(P+'move',{'sale':sid,'to':'9'})[0],401); db.close()
 def test_22v_mesa_confirmada_en_la_alarma(self):
  ok=self.ok; stop(); start(); X='/api/super/'; r=ok(SU(X+'onboard',{'name':'Bar Alarma','plan':T.P['premium']['id'],'owner_name':'Dueña A','owner_email':'alarma@c.co'})); a=Person(); ok(a('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-alarma-22v','invite':True})); ok(a('/api/owner/login',{'login':r['username'],'password':'clave-alarma-22v'}))
  B='/bar/%s'%r['slug']; P=B+'/api/pos/'; beer,rum=[ok(a(P+'product',{'name':n,'price':v,'cost':1000,'stock':100}))['id'] for n,v in (('Cerveza V',5000),('Ron V',60000))]; db=sqlite3.connect(DATA+'/bares/%d/rockola.db'%r['bar'],timeout=15); Q=lambda q,*v:[tuple(x) for x in db.execute(q,v)]; ok(a(P+'cash_open',{'base':0}))
  def staff(n,perms):
   m=Person(); ok(a(P+'user',{'name':'Mesero V%d'%n,'email':'mv%d@v.co'%n,'role':'mesero','perms':perms,'password':'segura-22v-x','force':False})); ok(m('/api/entrar',{'email':'mv%d@v.co'%n,'password':'segura-22v-x'})); return m
  def client(mesa,n):
   c=Person(); ok(c(B+'/api/access',{'phone':'30055511%02d'%n,'name':'Cliente Alarma','mesa':mesa})); return c
  m,solo=staff(1,['pedidos','mesas']),staff(2,['pedidos']); ask=lambda c,p,q=1: ok(c(B+'/api/menu/order',{'items':[{'product':p,'qty':q}]})); al=lambda: ok(m(P+'alerts')); do=lambda who,i,what,**e: who(P+'alert',{'id':i,'do':what,**e})
  live=lambda k:[(x['id'],x['total'],x['paid'],x['balance'],[(i['name'],i['qty'],i['price']) for i in x['items']]) for x in ok(a(P+'accounts'))['accounts'] if x['mesa']==k and x['items']]; every=lambda:'\n'.join(l for l in db.iterdump() if 'pos_keys' not in l)
  # Misma mesa: el proceso de siempre.
  ana=client('5',1); ask(ana,beer,2); x=al()['items'][0]; self.assertEqual((x['mesa'],x['account'],'phone' in x,len(al()['places'])),('5',None,False,30)); ok(do(m,x['id'],'accept',mesa='5')); self.assertEqual(live('5')[0][1:],(10000,0,10000,[('Cerveza V',2,5000)])); sale=live('5')[0][0]
  # Cambió de mesa con su cuenta: pasa completa, el pedido nuevo entra una sola vez y la mesa anterior queda libre.
  ok(a(P+'pay',{'sale':sale,'method':'Efectivo','amount':3000})); ask(ana,rum); ask(ana,beer); x,y=al()['items']; self.assertEqual(x['account'],{'sale':sale,'mesa':'5','place':'Mesa 5','balance':7000})
  photo=every(); self.assertEqual(do(solo,x['id'],'place',to='barra 2',sale=sale,**{'from':'5'})[0],403); self.assertEqual(do(m,x['id'],'place',to='99')[0],404); self.assertEqual(every(),photo)
  move=dict(to='barra 2',sale=sale,**{'from':'5'}); ok(do(m,x['id'],'place',**move)); self.assertEqual((live('5'),live('barra 2')[0][:4]),([],(sale,10000,3000,7000))); photo=every(); ok(do(m,x['id'],'place',**move)); self.assertEqual(every(),photo)
  self.assertEqual([(i['mesa'],i['where']) for i in al()['items']],[('barra 2','Barra 2')]*2); self.assertEqual(Q('SELECT status FROM orders WHERE id=?',x['id']),[('pending',)])
  # Otro equipo que confirmó la mesa vieja debe mirar de nuevo; y dos empleados no registran dos veces el mismo pedido.
  e=do(a,x['id'],'accept',mesa='5'); self.assertEqual(e[0],409); self.assertIn('Barra 2',e[1]['error']); out=[]
  import threading; th=[threading.Thread(target=lambda w=w:out.append(do(w,x['id'],'accept',mesa='barra 2')[0])) for w in (m,a,solo,m,a)]; [t.start() for t in th]; [t.join() for t in th]
  self.assertEqual((sorted(out),live('barra 2')[0][1:4],len(live('barra 2'))),([200,409,409,409,409],(70000,3000,67000),1)); ok(do(m,y['id'],'serve',mesa='barra 2')); self.assertEqual((live('barra 2')[0][3],live('5'),Q('SELECT mesa FROM customers WHERE phone LIKE ?','%3005551101')),(72000,[],[('barra 2',)]))
  s=next(x for x in ok(a(P+'accounts'))['places'] if x['key']=='5'); self.assertEqual((s['state'],s['clients']),('libre',0))
  # El cliente cambió la mesa en su celular, pero su cuenta sigue en la otra: la alarma lo sabe.
  ok(ana(B+'/api/my/mesa',{'mesa':'9'})); ask(ana,beer); x=al()['items'][0]; self.assertEqual((x['mesa'],x['account']['mesa']),('9','barra 2')); ok(do(m,x['id'],'place',to='9',sale=sale,**{'from':'barra 2'})); ok(do(m,x['id'],'accept',mesa='9')); self.assertEqual((live('barra 2'),live('9')[0][3]),([],77000))
  # Solo el pedido: la cuenta de la mesa anterior, que es de otras personas, no se toca. Destino ocupado: solo se une si se confirma.
  bob=client('12',2); ok(a(P+'add',{'mesa':'12','items':[{'product':beer,'qty':1}]})); ask(bob,beer); x=al()['items'][0]; self.assertEqual(x['account']['mesa'],'12'); ok(do(solo,x['id'],'place',to='14')); ok(do(solo,x['id'],'accept',mesa='14')); self.assertEqual((live('12')[0][3],live('14')[0][3]),(5000,5000))
  ask(bob,beer); x=al()['items'][0]; go=dict(to='9',sale=x['account']['sale'],**{'from':'14'}); photo=every(); self.assertEqual(do(m,x['id'],'place',**go)[0],409); self.assertEqual(every(),photo); ok(do(m,x['id'],'place',merge=True,**go)); ok(do(m,x['id'],'accept',mesa='9')); self.assertEqual((live('14'),len(live('9')),live('9')[0][3]),([],1,87000))
  # Desde el panel del administrador es la misma alarma; un equipo con la versión anterior sigue recibiendo pedidos.
  cat=client('15',3); ask(cat,beer); i=ok(a(B+'/api/admin/alerts'))['items'][0]['id']; ok(a(B+'/api/admin/alert',{'id':i,'do':'place','to':'16'})); ok(a(B+'/api/admin/alert',{'id':i,'do':'accept'})); self.assertEqual((live('15'),live('16')[0][3]),([],5000))
  self.assertEqual(Q('SELECT stock FROM pos_products ORDER BY id'),[(100-2-1-1-1-1-1-1,),(99,)]); self.assertEqual(len(Q("SELECT 1 FROM pos_log WHERE action='Cambió la mesa de un pedido'")),4); db.close()
 def test_22w_trasladar_productos(self):
  ok=self.ok; stop(); start(); X='/api/super/'; r=ok(SU(X+'onboard',{'name':'Bar Productos','plan':T.P['premium']['id'],'owner_name':'Dueña P','owner_email':'productos@c.co'})); a=Person(); ok(a('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-mover-22w','invite':True})); ok(a('/api/owner/login',{'login':r['username'],'password':'clave-mover-22w'}))
  B='/bar/%s'%r['slug']; P=B+'/api/pos/'; beer,rum,coke=[ok(a(P+'product',{'name':n,'price':v,'cost':1000,'stock':100}))['id'] for n,v in (('Cerveza W',5000),('Ron W',60000),('Gaseosa W',3000))]; db=sqlite3.connect(DATA+'/bares/%d/rockola.db'%r['bar'],timeout=15); db.row_factory=sqlite3.Row
  def staff(n,perms):
   m=Person(); ok(a(P+'user',{'name':'Mesera %d'%n,'email':'mw%d@w.co'%n,'role':'mesero','perms':perms,'password':'segura-22w-x','force':False})); ok(m('/api/entrar',{'email':'mw%d@w.co'%n,'password':'segura-22w-x'})); return m
  m,solo=staff(1,['ventas','mesas','cobrar']),staff(2,['ventas']); ok(a(P+'cash_open',{'base':0}))
  Q=lambda q,*v:[tuple(x) for x in db.execute(q,v)]; accs=lambda k:[x for x in ok(a(P+'accounts'))['accounts'] if x['mesa']==k and (x['items'] or x['paid'])]; spot=lambda k:next(x for x in ok(a(P+'accounts'))['places'] if x['key']==k)
  every=lambda:'\n'.join(l for l in db.iterdump() if 'pos_keys' not in l); line=lambda i:{k:v for k,v in i.items() if k!='id'}
  still=lambda:(Q('SELECT id,stock FROM pos_products ORDER BY id'),Q('SELECT * FROM pos_stock'),Q('SELECT * FROM pos_cash'),Q("SELECT COUNT(*) FROM pos_sales WHERE status='paid'"),Q('SELECT SUM(amount) FROM pos_payments'),Q('SELECT SUM(qty),SUM(qty*price) FROM pos_items'),Q('SELECT id,mesa,items,status FROM orders'))
  # Un pedido de cliente aceptado y dos envíos, con hora de hace rato.
  c=Person(); ok(c(B+'/api/access',{'phone':'3006660001','name':'Cliente W','mesa':'5'})); ok(c(B+'/api/menu/order',{'items':[{'product':coke,'qty':2}]})); ok(a(P+'order',{'id':Q('SELECT id FROM orders')[0][0],'state':'preparing'}))
  ok(m(P+'add',{'mesa':'5','items':[{'product':beer,'qty':3},{'product':rum,'qty':1}]})); db.execute('UPDATE pos_items SET created=created-5000'); db.commit(); five=accs('5')[0]; by={i['name']:i for i in five['items']}; self.assertEqual(five['balance'],81000); base=still()
  go=lambda who,items,frm='5',to='8',sale=None,**k: who(P+'transfer',{'sale':sale or five['id'],'from':frm,'to':to,'items':[{'item':i,'qty':q} for i,q in items],**k})
  # Lo que no se puede deja todo igual.
  photo=every(); B1,R1,C1=(by[n]['id'] for n in ('Cerveza W','Ron W','Gaseosa W'))
  for want,res in ((403,go(solo,[(R1,1)])),(400,go(m,[])),(400,go(m,[(R1,1)],to='5')),(404,go(m,[(R1,1)],to='99')),(409,go(m,[(R1,2)])),(400,go(m,[(B1,0)])),(400,go(m,[(B1,1),(B1,1)])),(409,go(m,[(999999,1)])),(409,go(m,[(R1,1)],frm='7')),(400,go(m,[(R1,'1')]))): self.assertEqual(res[0],want,res)
  self.assertEqual(every(),photo)
  # Un producto a una mesa libre: el mismo renglón, con su hora. Repetir la misma operación no lo duplica.
  for _ in range(2): self.assertEqual(ok(go(m,[(R1,1)],key='una'))['place'],'Mesa 8')
  eight=accs('8')[0]; self.assertEqual((eight['items'],eight['balance'],eight['opened'],accs('5')[0]['balance']),([by['Ron W']],60000,by['Ron W']['created'],21000)); self.assertEqual(still(),base)
  # Parte de un renglón y un pedido de cliente, juntos, a la mesa que ya tenía cuenta.
  ok(go(m,[(B1,2),(C1,2)])); eight=accs('8'); self.assertEqual(len(eight),1); self.assertEqual([line(i) for i in eight[0]['items']],[line(x) for x in sorted([by['Ron W'],by['Gaseosa W'],{**by['Cerveza W'],'qty':2}],key=lambda x:(x['name']=='Cerveza W',x['id']))]); self.assertEqual((eight[0]['balance'],accs('5')[0]['balance']),(76000,5000)); self.assertEqual(still(),base)
  # Queda vacía: la mesa pasa a libre, sin mover al cliente registrado ahí.
  self.assertTrue(ok(go(m,[(B1,1)]))['empty']); self.assertEqual((accs('5'),spot('5')['state'],spot('5')['clients'],spot('8')['state'],accs('8')[0]['balance']),([],'libre',1,'ocupada',81000)); self.assertEqual(still(),base)
  # Descuento y abono: no dejan la cuenta por debajo; si pasa todo, pasan también.
  ok(m(P+'add',{'mesa':'10','items':[{'product':beer,'qty':4},{'product':rum,'qty':1}]})); s=accs('10')[0]; b,r_=[(i['id'],i['qty']) for i in s['items']]; ok(a(P+'discount',{'sale':s['id'],'value':1000})); ok(m(P+'pay',{'sale':s['id'],'method':'Efectivo','amount':20000})); base=still(); photo=every()
  e=go(m,[r_],'10','barra 2',s['id']); self.assertEqual(e[0],409); self.assertIn('$21.000',e[1]['error']); self.assertEqual(every(),photo)
  ok(go(m,[b,r_],'10','barra 2',s['id'])); z=accs('barra 2')[0]; self.assertEqual((accs('10'),spot('10')['state'],z['discount'],z['paid'],z['balance']),([],'libre',1000,20000,59000)); self.assertEqual(still(),base)
  # Lo que queda ya estaba pagado: esa cuenta se cierra, como hoy.
  ok(m(P+'add',{'mesa':'11','items':[{'product':beer,'qty':2},{'product':coke,'qty':1}]})); s=accs('11')[0]; ok(m(P+'pay',{'sale':s['id'],'method':'Efectivo','amount':10000})); x=ok(go(m,[(s['items'][1]['id'],1)],'11','12',s['id'])); self.assertEqual((x['closed'],spot('11')['state'],accs('12')[0]['balance']),(True,'libre',3000))
  # Seis equipos a la vez con el mismo producto: pasa una sola vez.
  ok(m(P+'add',{'mesa':'14','items':[{'product':beer,'qty':1},{'product':rum,'qty':1}]})); s=accs('14')[0]; out=[]; base=still(); th=[threading.Thread(target=lambda n=n:out.append(go(m,[(s['items'][1]['id'],1)],'14',str(n),s['id'])[0])) for n in range(15,21)]; [t.start() for t in th]; [t.join() for t in th]
  self.assertEqual((sorted(out),sum(len(accs(str(n))) for n in range(15,21)),accs('14')[0]['balance']),([200]+[409]*5,1,5000)); self.assertEqual(still(),base)
  # Historial: origen, destino, productos, fecha y quién. Nadie lo cambia. La cuenta trasladada se cobra una sola vez.
  h=ok(m(P+'transfers?place=5'))['items']; self.assertEqual([(x['from'],x['to'],x['actor'],[(i['name'],i['qty']) for i in x['items']],x['total']) for x in h],[('Mesa 5','Mesa 8','Mesera 1',[('Cerveza W',1)],5000),('Mesa 5','Mesa 8','Mesera 1',[('Cerveza W',2),('Gaseosa W',2)],16000),('Mesa 5','Mesa 8','Mesera 1',[('Ron W',1)],60000)]); self.assertAlmostEqual(h[0]['created'],time.time(),delta=60); self.assertEqual(ok(m(P+'transfers?place=8'))['items'],h)
  for q in ('UPDATE pos_transfers SET actor=1','DELETE FROM pos_transfers'):
   with self.assertRaises(sqlite3.IntegrityError): db.execute(q)
  db.rollback(); s=accs('8')[0]; self.assertTrue(ok(m(P+'pay',{'sale':s['id'],'method':'Efectivo','amount':81000}))['closed']); db.close()
 def test_22x_youtube_sin_cuota_y_con_fallas(self):
  ok=self.ok; daily=(429,{'error':{'code':429,'message':"Quota exceeded for quota metric 'Search Queries' and limit 'Search Queries per day' of service 'youtube.googleapis.com' for consumer 'project_number:1'.",'errors':[{'reason':'rateLimitExceeded'}]}}); busy=(503,{'error':{'errors':[{'reason':'backendError'}]}})
  V=lambda n:'yt22x%06d'%n; card=lambda i,t,a:{'id':i,'snippet':{'title':t,'channelTitle':a,'thumbnails':{'medium':{'url':'http://x/%s.jpg'%i}}},'status':{'embeddable':True,'privacyStatus':'public'},'contentDetails':{'duration':'PT3M20S'}}
  YT.update(on=True,v={V(n):card(V(n),t,a) for n,t,a in ((1,'La Plata - Diomedes Díaz','Diomedes'),(2,'Ausencia - Rafael Orozco','Binomio'))},s=[V(1)],calls=[],fail=[]); stop(); start({'YOUTUBE_API_KEY':'clave-simulada'})
  X='/api/super/'; bars=[]
  for i in (1,2):
   r=ok(SU(X+'onboard',{'name':'Bar Tube %d'%i,'plan':T.P['premium']['id'],'owner_name':'Dueña Y','owner_email':'tube%d@c.co'%i})); o=Person(); ok(o('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-tube-22x','invite':True})); ok(o('/api/owner/login',{'login':r['username'],'password':'clave-tube-22x'})); ok(o('/bar/%s/api/settings'%r['slug'],{'autodj':False,'cost':1})); bars.append((o,'/bar/%s'%r['slug']))
  (a,A),(b,B)=bars; look=lambda who,base,q:who(base+'/api/search?q='+urllib.parse.quote(q)); n=lambda:YT['calls'].count('search')
  try:
   # Una búsqueda igual (tildes, mayúsculas, otro bar) no gasta cuota otra vez.
   YT['calls'].clear(); one=ok(look(a,A,'Diomedes  Díaz')); self.assertEqual([x['video'] for x in one['items']],[V(1)]); self.assertNotIn('aviso',one); self.assertEqual((ok(look(b,B,'diomedes diaz')),n()),(one,1))
   # Falla pasajera: se reintenta sola, también si se corta la conexión.
   YT['fail']=[busy,'corte']; self.assertEqual([x['video'] for x in ok(look(a,A,'vallenato nuevo'))['items']],[V(1)]); self.assertEqual((YT['fail'],n()),([],2))
   YT['fail']=[busy]*3; e=look(a,A,'zzz nada'); self.assertEqual(e[0],502); self.assertIn('ocupado',e[1]['error']); YT['fail']=[]
   # La clave mal puesta no se reintenta.
   YT['fail']=[(400,{'error':{'errors':[{'reason':'keyInvalid'}]}}),busy]; e=look(a,A,'otra nada'); self.assertIn('rechazó la clave',e[1]['error']); self.assertEqual(YT['fail'],[busy]); YT['fail']=[]
   # Cuota agotada: mensaje claro con la hora, no se insiste, y lo ya buscado o conocido sigue saliendo.
   ok(a(A+'/api/admin/play',{'video':V(2),'mode':'next'})); YT['quota']=daily; c0=n(); e=look(a,A,'cancion inexistente'); self.assertEqual(e[0],502); self.assertRegex(e[1]['error'],r'cuota diaria.*Vuelve a las [23]:00 a\. m\.'); self.assertEqual(n(),c0+1)
   r=ok(look(a,A,'rafael orozco')); self.assertEqual([x['video'] for x in r['items']],[V(2)]); self.assertIn('ya conocemos',r['aviso']); self.assertEqual(look(b,B,'rafael orozco')[0],502); self.assertEqual(ok(look(b,B,'DIOMEDES DÍAZ')),one); self.assertEqual(n(),c0+1)
   # Pedir y reproducir usa otra cuota y sigue funcionando; el resto del sistema también.
   ok(a(A+'/api/admin/play',{'video':V(1),'mode':'next'})); ok(a(A+'/api/pos/accounts')); st=ok(a(A+'/api/tv/state')); self.assertEqual(st['current']['video'],V(2)); self.assertNotIn('clave-simulada',open(DATA+'/log').read())
  finally: YT.update(on=False,v={},s=[],fail=[],quota=None); stop(); start()
 def test_22y_datos_de_youtube_maximo_30_dias(self):
  ok=self.ok; V=lambda n:'yt22y%06d'%n; card=lambda i,t,a:{'id':i,'snippet':{'title':t,'channelTitle':a,'thumbnails':{'medium':{'url':'http://x/%s.jpg'%i}}},'status':{'embeddable':True,'privacyStatus':'public'},'contentDetails':{'duration':'PT3M20S'}}
  YT.update(on=True,v={V(n):card(V(n),'Tema %d'%n,'Canal %d'%n) for n in (1,2,3)},s=[],calls=[],fail=[]); env={'YOUTUBE_API_KEY':'clave-simulada','RESCUE_EVERY':'0.3','WELCOME_CREDITS':'5'}; stop(); start(env)
  try:
   r=ok(SU('/api/super/onboard',{'name':'Bar Vigencia','plan':T.P['premium']['id'],'owner_name':'Dueña V','owner_email':'vigencia@c.co'})); a=Person(); ok(a('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-vigente-22y','invite':True})); ok(a('/api/owner/login',{'login':r['username'],'password':'clave-vigente-22y'})); B='/bar/%s'%r['slug']; ok(a(B+'/api/settings',{'autodj':False}))
   c=Person(); ok(c(B+'/api/access',{'phone':'3007770001','name':'Cliente V','mesa':'4'}))
   for n in (1,2,3): ok(c(B+'/api/request',{'video':V(n)}))
   ok(c(B+'/api/my/songs',{'action':'add','video':V(2),'title':'Tema 2','thumb':''})) if c(B+'/api/my/songs',{'action':'add','video':V(2),'title':'Tema 2','thumb':''})[0]==200 else None
   db=sqlite3.connect(DATA+'/bares/%d/rockola.db'%r['bar'],timeout=15); Q=lambda q,*v:[tuple(x) for x in db.execute(q,v)]; now=int(time.time())
   # 1 y 2 sonaron hace 25 días; la 3 es de hoy. YouTube cambió el título de la 1 y retiró la 2.
   db.execute("UPDATE requests SET status='done',created=?,started=? WHERE video IN (?,?)",(now-25*86400,now-25*86400,V(1),V(2))); db.execute('UPDATE music_log SET created=? WHERE request IN (SELECT id FROM requests WHERE video IN (?,?))',(now-25*86400,V(1),V(2))); db.execute("UPDATE settings SET value='' WHERE key='current'"); db.commit()
   money=lambda:(Q('SELECT phone,delta,reason,request FROM credits ORDER BY id'),Q('SELECT id,video,mesa,phone,created FROM requests ORDER BY id')); before=money()
   YT['v'][V(1)]['snippet']['title']='Tema 1 (nuevo)'; del YT['v'][V(2)]
   def again():
    db.execute("UPDATE settings SET value='0' WHERE key='youtube_renewed'"); db.commit()
    for _ in range(60):
     time.sleep(.2)
     if Q("SELECT value FROM settings WHERE key='youtube_renewed'")[0][0] not in ('0',) and int(Q("SELECT value FROM settings WHERE key='youtube_renewed'")[0][0])>now-60: return True
    return False
   # Con YouTube caído no se borra nada.
   YT['fail']=[(400,{'error':{'errors':[{'reason':'keyInvalid'}]}})]*400; db.execute("UPDATE settings SET value='0' WHERE key='youtube_renewed'"); db.commit(); time.sleep(1.5); self.assertEqual(Q('SELECT title FROM requests ORDER BY id'),[('Tema 1',),('Tema 2',),('Tema 3',)]); YT['fail']=[]
   self.assertTrue(again()); self.assertEqual(Q('SELECT title,artist,thumb FROM requests ORDER BY id'),[('Tema 1 (nuevo)','Canal 1','http://x/%s.jpg'%V(1)),('Canción no disponible','',''),('Tema 3',Q('SELECT artist FROM requests WHERE video=?',V(3))[0][0],'http://x/%s.jpg'%V(3))])
   self.assertEqual(money(),before); self.assertEqual(Q('SELECT COUNT(*) FROM favorites WHERE video=?',V(2)),[(0,)]); self.assertEqual({x[0] for x in Q("SELECT title FROM music_log WHERE request IN (SELECT id FROM requests WHERE video IN (?,?))",V(1),V(2))}-{'Tema 1 (nuevo)','Canción no disponible'},set()); self.assertEqual(Q('SELECT video FROM datos_youtube'),[(V(1),)])
   n=len(YT['calls']); self.assertTrue(again()); self.assertEqual([x for x in YT['calls'][n:] if x=='search'],[]); db.close()
  finally: YT.update(on=False,v={},s=[],fail=[]); stop(); start()
  # Lo que pide YouTube está a la vista.
  for page in ('/privacidad','/terminos'): x=ok(Person()(page)); self.assertIn('https://www.youtube.com/t/terms',x); self.assertIn('https://policies.google.com/privacy',x)
  self.assertIn('security.google.com/settings/security/permissions',ok(Person()('/privacidad'))); self.assertIn('/privacidad',ok(Person()('/'))); self.assertIn('vigencia.py',open(ROOT+'/Dockerfile').read())
 def test_22z_mensajeros(self):
  ok=self.ok; X='/api/super/'; import threading
  # Servicio de push simulado: anota a quién se le escribió y con qué credencial.
  got=[]; dead=set()
  class Push(http.server.BaseHTTPRequestHandler):
   def do_POST(self): got.append((self.path,dict(self.headers),self.rfile.read(int(self.headers.get('Content-Length') or 0)))); self.send_response(410 if self.path in dead else 201); self.send_header('Content-Length','0'); self.end_headers()
   def log_message(self,*a): pass
  ps=http.server.ThreadingHTTPServer(('127.0.0.1',0),Push); threading.Thread(target=ps.serve_forever,daemon=True).start(); PU='http://127.0.0.1:%d/'%ps.server_port; stop(); start({'PUSH_TEST_URL':PU})
  def wait(n,limit=5):
   end=time.time()+limit
   while len(got)<n and time.time()<end: time.sleep(.05)
   time.sleep(.15); out=sorted(g[0][1:] for g in got); got.clear(); return out
  def bar(name,mail,**e):
   r=ok(SU(X+'onboard',{'name':name,'plan':T.P['premium']['id'],'owner_name':'Dueña '+name,'owner_email':mail,**e})); ok(SU(X+'domicilios_control',{'bar':r['bar'],'pay':'pagado'})); ok(SU(X+'domicilios_control',{'bar':r['bar'],'authorized':True})); a=Person(); ok(a('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-mensajero-22','invite':True})); ok(a('/api/owner/login',{'login':r['username'],'password':'clave-mensajero-22'})); return a,'/bar/%s/api/pos/'%r['slug'],r['bar']
  a,pa,ia=bar('Bar Uno Z','z1@c.co'); b,pb,ib=bar('Bar Dos Z','z2@c.co'); ok(a('/api/owner/brand',{'name':'Bar Uno Z','address':'Calle 10 # 5-20','city':'Pasto'}))
  def staff(o,p,n,role,**e):
   ok(o(p+'user',{'name':n,'full_name':n+' Completo','email':n.lower()+'@z.co','role':role,'password':'segura-22z-x','force':False,**e})); m=Person(); ok(m('/api/entrar',{'email':n.lower()+'@z.co','password':'segura-22z-x'})); return m
  D='domiciliario'; O='/api/owner/'+D; mz=staff(a,pa,'Memo','mesero'); base=dict(address='Carrera 5 # 10-20',client='Laura',phone='3005559901',note='Llevar <b>datáfono',lat=1.22,lng=-77.29)
  j=staff(a,pa,'Juan','mensajero'); l=staff(b,pb,'Luis','mensajero'); k=staff(b,pb,'Kira','mensajero'); ok(a('/bar/%s/api/geo/sitio'%pa.split('/')[2],{'address':'Calle 10 # 5-20','city':'Pasto','lat':1.2136,'lng':-77.2811}))
  who={'j':(j,pa),'l':(l,pb),'k':(k,pb)}; B_=lambda n:ok(who[n][0](who[n][1]+D)); mine=lambda n:B_(n)['items']; free=lambda n:[x['id'] for x in B_(n)['offers']]; act=lambda n,do,i:who[n][0](who[n][1]+D,{'id':i,'do':do}); note=lambda n:ok(Person()('/api/avisos',{'endpoint':PU+n}))['items']; ask=lambda o,key,**e:ok(o(O,{'key':'clave-'+key,**base,**e}))
  # Alertas: activas por defecto; solo un mensajero registra su celular, y solo en un servicio de push conocido.
  s=ok(j(pa+'avisos')); self.assertEqual((s['push'],s['sound'],s['vibrate'],s['devices'],len(s['key'])),(True,True,True,0,87)); self.assertEqual(j(pa+'avisos',{'do':'test'})[0],409)
  for bad in ('http://fcm.googleapis.com/x','https://169.254.169.254/','https://fcm.googleapis.com.evil.co/x','https://evil.co/fcm.googleapis.com','',None): self.assertEqual(j(pa+'avisos',{'do':'on','endpoint':bad})[0],400)
  for w,p in ((mz,pa),(a,pa),(Person(),pa)): self.assertIn(w(p+'avisos')[0],(401,404)); self.assertNotEqual(w(p+'avisos',{'do':'on','endpoint':PU+'x'})[0],200)
  for n in who: ok(who[n][0](who[n][1]+'avisos',{'do':'on','endpoint':PU+n}))
  # Llega a TODOS los mensajeros a la vez, con push vacío y firmado; repetir el envío no la duplica ni avisa dos veces.
  r=ask(a,'001'); self.assertEqual((r['couriers'],ok(a(O,{'key':'clave-001',**base}))['id']),(3,r['id'])); 
  end=time.time()+5
  while len(got)<3 and time.time()<end: time.sleep(.05)
  h=got[0][1]; self.assertTrue(h['Authorization'].startswith('vapid t=')); self.assertEqual((h['Urgency'],h['Topic'],got[0][2]),('high','S-%d'%r['id'],b'')); self.assertEqual(wait(3),['j','k','l'])
  x=note('j'); self.assertEqual((len(x),x[0]['title'],x[0]['body'],x[0]['quiet'],x[0]['vibrate']),(1,'NEBULA CLUB – NUEVA SOLICITUD DE DOMICILIO','Recoger: Bar Uno Z, Calle 10 # 5-20 · Entregar: Carrera 5 # 10-20 · 1,2 km en línea recta',False,True)); self.assertEqual((note('j'),Person()('/api/avisos',{'endpoint':PU+'nadie'})[0]),([],404)); self.assertNotIn('Laura',str(note('k'))+str(x))
  # Disponible: recogida, entrega y distancia; el cliente, el teléfono y las observaciones solo los ve quien acepta.
  for n in who:
   x=B_(n); self.assertEqual((x['items'],[(y['business'],y['pickup'],y['delivery'],y['far']) for y in x['offers']]),([],[('Bar Uno Z',{'address':'Calle 10 # 5-20','city':'Pasto'},'Carrera 5 # 10-20','1,2 km en línea recta')])); self.assertFalse(any(z in json.dumps(x) for z in ('Laura','3005559901','datáfono','1.22')))
  for w,p in ((mz,pa),(a,pa),(b,pb)): self.assertEqual((w(p+D)[0],w(p+D,{'id':r['id'],'do':'accept'})[0]),(403,403))
  self.assertEqual((Person()(pa+D)[0],Person()(O)[0],l(pa+D)[0],ok(b(O))['items'],b(O+'_cancelar',{'id':r['id']})[0]),(401,401,401,[],404)); self.assertNotIn('Kira',json.dumps(ok(a(O))))
  # Rechazar solo la quita a quien rechaza; antes de aceptar no se puede avanzar.
  ok(act('k','reject',r['id'])); self.assertEqual((free('k'),free('j'),free('l')),([],[r['id']],[r['id']])); self.assertEqual([act('j',x,r['id'])[0] for x in ('picked','onway','finish','release')],[404]*4)
  # Todos aceptan a la vez: gana exactamente uno, y los demás reciben DOMICILIO YA ASIGNADO.
  for n in range(6):
   i=ask(b,'1%02d'%n)['id']; got.clear(); out={}; th=[threading.Thread(target=lambda m=m:out.__setitem__(m,act(m,'accept',i))) for m in who for _ in range(3)]; [z.start() for z in th]; [z.join() for z in th]; win=[m for m in who if any(y['id']==i for y in mine(m))]; self.assertEqual(len(win),1); w=win[0]
   for m in who: self.assertEqual(free(m).count(i),0); m!=w and self.assertEqual((act(m,'accept',i),B_(m)['gone'][str(i)]),((409,{'error':'DOMICILIO YA ASIGNADO'}),'asignado'))
   self.assertEqual(sum(1 for y in ok(b(O))['items'] if y['id']==i and y['state']=='Aceptado' and y['accepted'] and y['courier']),1); time.sleep(.2); got.clear()
   for m in who: (lambda v:m!=w and self.assertEqual((v[-1]['title'],v[-1]['quiet']),('DOMICILIO YA ASIGNADO',True)))([y for y in note(m) if y['tag']=='S-%d'%i])
   for do in ('picked','onway','finish'): ok(act(w,do,i))
  # Quien acepta ve todo, sigue los pasos en orden, y el bar ve cada uno. Al terminar ya no tiene el teléfono.
  ok(act('l','accept',r['id'])); x=next(y for y in mine('l') if y['id']==r['id']); self.assertEqual((x['number'],x['pickup'],x['client'],x['delivery'],x['contact'],x['note'],x['state']),('S-%d'%r['id'],{'address':'Calle 10 # 5-20','city':'Pasto','lat':1.2136,'lng':-77.2811},'Laura',{'address':'Carrera 5 # 10-20','lat':1.22,'lng':-77.29},'3005559901','Llevar bdatáfono','Aceptado'))
  it=lambda o,i:next(x for x in ok(o(O))['items'] if x['id']==i); self.assertEqual([act('l',x,r['id'])[0] for x in ('accept','onway','finish','borrar')],[200,409,409,400])
  for do,state in (('picked','Recogido'),('onway','En camino'),('finish','Entregado')): self.assertEqual((act('l',do,r['id'])[0],act('l',do,r['id'])[0],it(a,r['id'])['state']),(200,200,state))
  x=next(y for y in mine('l') if y['id']==r['id']); self.assertEqual((x['contact'],x['delivery']['lat'],act('l','release',r['id'])[0],a(O+'_cancelar',{'id':r['id']})[0]),('',None,409,409)); self.assertIn('Aceptó el domicilio',str(sqlite3.connect(DATA+'/plataforma.db').execute('SELECT actor,action FROM courier_log WHERE request=?',(r['id'],)).fetchall()))
  # Quien no puede lo devuelve: vuelve a los demás con aviso nuevo. Cancelar avisa a quien lo tenía.
  got.clear(); i=ask(a,'300')['id']; self.assertEqual(wait(3),['j','k','l']); ok(act('j','accept',i)); self.assertEqual(wait(2),['k','l']); ok(act('j','release',i)); self.assertEqual((wait(2),free('j'),free('l'),it(a,i)['state'],it(a,i)['declined']),(['k','l'],[],[i],'Buscando mensajero','Juan Completo')); ok(act('l','accept',i)); wait(1); note('l'); ok(a(O+'_cancelar',{'id':i})); self.assertEqual((wait(1),note('l')[-1]['title'],act('l','picked',i)[0]),(['l'],'DOMICILIO CANCELADO',409))
  # Reintentos configurables, solo por el súper administrador; no molestan a quien rechazó ni siguen después de aceptar.
  self.assertEqual((ok(SU(X+'domicilios')),a(X+'domicilios')[0],a(X+'domicilios_reintentos',{'every':1,'times':1})[0]),({'every':2,'times':10},401,401)); self.assertEqual([SU(X+'domicilios_reintentos',v)[0] for v in ({'every':0,'times':1},{'every':1,'times':101},{'every':'1','times':1})],[400]*3); ok(SU(X+'domicilios_reintentos',{'every':1,'times':1}))
  i=ask(a,'400')['id']; self.assertEqual(wait(3),['j','k','l']); ok(act('k','reject',i)); db=sqlite3.connect(DATA+'/plataforma.db',timeout=15); older=lambda:(db.execute('UPDATE courier_requests SET notified=notified-61 WHERE id=?',(i,)),db.commit()); older(); self.assertEqual(wait(2,8),['j','l']); older(); self.assertEqual(wait(1,6.5),[]); self.assertEqual(free('j'),[i])
  # Preferencias, celular que ya no existe, cambio de cargo y salida.
  self.assertEqual(j(pa+'avisos',{'do':'prefs','push':1,'sound':True,'vibrate':True})[0],400); ok(j(pa+'avisos',{'do':'prefs','push':True,'sound':False,'vibrate':False})); note('j'); dead.add('/k'); got.clear(); i=ask(a,'500')['id']; self.assertEqual(wait(3),['j','k','l']); x=note('j')[0]; self.assertEqual((x['quiet'],x['vibrate'],Person()('/api/avisos',{'endpoint':PU+'k'})[0]),(True,False,404)); ok(j(pa+'avisos',{'do':'prefs','push':False,'sound':True,'vibrate':True})); ask(a,'501'); self.assertEqual(wait(1),['l'])
  uid=next(u['id'] for u in ok(b(pb+'users'))['items'] if u['name']=='Luis'); ok(b(pb+'user',{'id':uid,'name':'Luis','role':'mesero'})); ask(a,'502'); self.assertEqual((wait(1,1),l(pb+D)[0]),([],403)); ok(j(pa+'avisos',{'do':'prefs','push':True,'sound':True,'vibrate':True})); ok(j(pa+'avisos',{'do':'test'})); self.assertEqual((wait(1),note('j')[-1]['title']),(['j'],'NEBULA CLUB – ALERTA DE PRUEBA')); ok(j(pa+'avisos',{'do':'off','endpoint':PU+'j'})); ask(a,'503'); self.assertEqual(wait(1,1),[])
  self.assertEqual([a(O,{'key':'clave-60%d'%n,**{**base,**e}})[0] for n,e in enumerate(({'address':''},{'phone':'x'},{'lat':99}))],[400]*3); m=ok(Person()('/bar/%s/avisos.webmanifest'%pa.split('/')[2])); self.assertEqual((m['start_url'],m['display'],len(m['icons'])),(pa.replace('/api/pos/','/pos'),'standalone',2)); ok(Person()('/avisos-sw.js',raw=True)) if False else None
  # Lista cerrada: un mensajero no lee ni cambia nada más, aunque escriba la dirección o le marquen permisos a mano.
  uid=next(u['id'] for u in ok(a(pa+'users'))['items'] if u['name']=='Juan'); ok(a(pa+'user',{'id':uid,'name':'Juan','role':'mensajero','perms':['ventas','cobrar','caja','inventario','productos','reportes','pedidos','mesas']})); me=ok(j(pa+'me')); self.assertEqual((me['user']['perms'],me['roles'],me['methods'],me['nit'],me['cash_open']),([],{},[],'',False))
  for x in ('categories','products','lookup?code=123','reference?code=123','catalog','music','accounts','rounds','transfers','sales','sales?period=dia','sale?id=1','orders','inventory','cash','bills','report','users','log','alerts','fiados','fiado?id=1','top','registros','inventado'): self.assertEqual(j(pa+x)[0],403,x)
  for x in ('category','product','receive','adjust','sell','open','add','pay','void','move','merge','discount','order','cash_open','cash_close','cash_move','supplier','bill','user','config','alert','fiado','fiado_pay','edit_order','registro','inventado'): self.assertEqual(j(pa+x,{'id':1,'do':'seen','name':'x','approve':True})[0],403,x)
  g=pa.replace('pos/',''); 
  for x in ('geo/panel?from=2026-01-01&to=2026-01-02','admin/clients','admin/stats','admin/alerts','admin/orders'): self.assertIn(j(g+x)[0],(401,403),x)
  for x in ('geo/sitio','geo/domicilio','geo/plazo','geo/borrar','settings','credits','admin/client','admin/order','control'): self.assertIn(j(g+x,{'id':1})[0],(400,401,403),x); self.assertNotEqual(j(g+x,{'id':1})[0],200)
  self.assertEqual((j(pa+'photo?id=1')[0],j(pa+'backup')[0],j('/api/owner/state')[0],j('/api/super/state')[0],j(X+'usuarios')[0],j(pb+'me')[0]),(404,401,j('/api/owner/state')[0],401,401,401)); self.assertNotIn('owner',j('/api/owner/state')[1])
  ok(a(pa+'user',{'id':uid,'name':'Juan','role':'mesero'})); ok(j(pa+'accounts')); self.assertEqual((j(pa+D)[0],j(pa+'avisos')[0]),(403,404)); self.assertEqual((ok(a(pa+'accounts'))['accounts'],ok(a(pa+'orders'))['items']),([],[]))
  sig=subprocess.run([sys.executable,'-c',"import avisos as a;print(a.sign(0xC9AFA9D845BA75166B5C215767B1D6934E50C3DB36E89B127B8A622B120F6721,b'sample').hex())"],cwd=ROOT,env=ENV,capture_output=True,text=True).stdout.strip(); self.assertEqual(sig,'efd48b2aacb6a8fd1140dd9cd45e81d69d2c877b56aaf991c34d0ea84eaf3716f7cb1c942d657c41d436c7a1b6e29f65f3e900dbb9aff4064dc4ab2f843acda8'); ps.shutdown()
 def test_22zz_geolocalizacion(self):
  ok=self.ok; stop(); start(); X='/api/super/'; import threading; now=lambda:int(time.time()); D=time.strftime('%Y-%m-%d',time.gmtime(time.time()-18000)); n=[0]
  def key(): n[0]+=1; return 'clave-geo-%d'%n[0]
  def bar(name,mail):
   r=ok(SU(X+'onboard',{'name':name,'plan':T.P['premium']['id'],'owner_name':'Dueña '+name,'owner_email':mail})); a=Person(); ok(a('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-geo-22zz','invite':True})); ok(a('/api/owner/login',{'login':r['username'],'password':'clave-geo-22zz'})); return a,'/bar/%s'%r['slug'],r['bar']
  a,A,ia=bar('Bar Geo Uno','g1@c.co'); b,B,ib=bar('Bar Geo Dos','g2@c.co'); G=A+'/api/geo/'; H=B+'/api/geo/'
  def staff(o,base,name,role):
   ok(o(base+'/api/pos/user',{'name':name,'email':name.lower()+'@geo.co','role':role,'password':'segura-geo-1','force':False})); m=Person(); ok(m('/api/entrar',{'email':name.lower()+'@geo.co','password':'segura-geo-1'})); return m
  memo,juan,rita=staff(a,A,'Memo','mesero'),staff(a,A,'Juan','mensajero'),staff(b,B,'Rita','mensajero'); ids={u['name']:u['id'] for u in ok(a(A+'/api/pos/users'))['items']}; other={u['name']:u['id'] for u in ok(b(B+'/api/pos/users'))['items']}
  P=lambda o=a,g=G,**q: ok(o(g+'panel?'+urllib.parse.urlencode({'from':D,'to':D,**q}))); here=dict(lat=1.2136,lng=-77.2811,acc=12)
  # Establecimiento: propio de cada bar.
  ok(a(G+'sitio',{'address':'Calle 18 # 24-30','city':'Pasto',**here})); self.assertEqual((P()['site']['lat'],P()['site']['address'],P(b,H)['site']['lat']),(1.2136,'Calle 18 # 24-30',None)); self.assertEqual(a(G+'sitio',{'address':'x','city':'','lat':95,'lng':0})[0],400)
  # Entrada con GPS; repetirla, o entrar desde otro equipo, no la duplica. Salida con GPS, unida a su entrada.
  k=key(); t0=now()-3600; r=ok(memo(G+'turno',{'kind':'in','key':k,'at':t0,**here})); self.assertEqual(r['at'],t0); ok(memo(G+'turno',{'kind':'in','key':k,'at':t0,**here})); self.assertTrue(ok(memo(G+'turno',{'kind':'in','key':key(),'at':now()}))['already']); self.assertEqual(ok(memo(G+'mio'))['open']['at'],t0)
  o=key(); ok(memo(G+'turno',{'kind':'out','key':o,'entry':k,'at':now(),'lat':1.2137,'lng':-77.2812,'acc':9})); ok(memo(G+'turno',{'kind':'out','key':o,'entry':k,'at':now()})); t=P()['turns']; self.assertEqual((len(t),t[0]['name'],t[0]['in_at'],t[0]['in_lat'],t[0]['out_lat'],t[0]['in_state'],t[0]['late_in'],t[0]['late_out']),(1,'Memo',t0,1.2136,1.2137,'ok',True,False)); self.assertIsNone(ok(memo(G+'mio'))['open'])
  # Permiso negado: queda la hora, sin ubicación, y el POS sigue igual.
  k=key(); ok(memo(G+'turno',{'kind':'in','key':k,'at':now(),'state':'denegado'})); t=P()['turns'][0]; self.assertEqual((t['in_state'],t['in_lat'],t['out_at']),('denegado',None,None)); ok(memo(A+'/api/pos/accounts'))
  # Registros guardados sin internet: llegan juntos y a la vez, con su hora original y sin duplicarse; ni viejos ni del futuro.
  k,o=key(),key(); out=[]; th=[threading.Thread(target=lambda:out.append(juan(G+'turno',{'kind':'in','key':k,'at':now()-7200,**here})[0])) for _ in range(5)]; [x.start() for x in th]; [x.join() for x in th]; ok(juan(G+'turno',{'kind':'out','key':o,'entry':k,'at':now()-600,**here})); t=[x for x in P(user=ids['Juan'])['turns']]; self.assertEqual((out,len(t),t[0]['late_in'],t[0]['late_out']),([200]*5,1,True,True)); self.assertAlmostEqual(t[0]['out_at']-t[0]['in_at'],6600,delta=3)
  self.assertEqual(juan(G+'turno',{'kind':'in','key':key(),'at':now()-8*86400})[0],410); self.assertEqual(juan(G+'turno',{'kind':'out','key':key(),'entry':'no-existe','at':now()})[0],409); self.assertEqual(juan(G+'turno',{'kind':'in','key':key(),'at':now(),'lat':'x','lng':1})[0],400)
  # Cliente: comparte su ubicación si quiere; con la dirección basta; una ubicación dañada no tumba el pedido.
  pr=ok(a(A+'/api/pos/product',{'name':'Cerveza Geo','price':5000,'cost':1000,'stock':50}))['id']; ok(a(A+'/api/pos/delivery',{'on':True})); c=Person(); ok(c(A+'/api/access',{'phone':'3005559901','name':'Cliente Geo','mesa':'','delivery':True})); order=lambda **e: ok(c(A+'/api/menu/order',{'items':[{'product':pr,'qty':1}],'delivery':{'address':'Carrera 5 # 10-20','note':'','phone':''},**e}))
  order(geo={'lat':1.22,'lng':-77.29,'acc':20}); order(); order(geo={'lat':999,'lng':'x'}); x=P(); self.assertEqual([(w['address'],w['lat']) for w in x['waiting']],[('Carrera 5 # 10-20',1.22),('Carrera 5 # 10-20',None),('Carrera 5 # 10-20',None)]); self.assertEqual([y['lat'] for y in x['clients']],[1.22]); O=ok(a(A+'/api/pos/orders'))['items']; self.assertEqual([y['geo'] for y in O][::-1],[{'lat':1.22,'lng':-77.29},None,None]); first,second,third=[w['order_id'] for w in x['waiting']]
  # Asignar: solo mensajeros activos de este bar. El mensajero avanza su domicilio y comparte ubicación solo si quiere.
  self.assertEqual([y['name'] for y in x['couriers']],['Juan']); self.assertEqual(a(G+'domicilio',{'do':'create','key':key(),'order':first,'courier':ids['Memo']})[0],409); self.assertEqual(len(P()['waiting']),3)
  k=key(); e=ok(a(G+'domicilio',{'do':'create','key':k,'order':first,'courier':ids['Juan']}))['id']; self.assertEqual(ok(a(G+'domicilio',{'do':'create','key':key(),'order':first}))['id'],e); J=ok(juan(G+'entregas')); x=J['items'][0]; self.assertEqual((len(J['items']),x['id'],x['number'],x['state'],x['delivery']['lat'],x['pickup']['address'],x['pickup']['lat'],x['business'],x['contact']),(1,e,'D-%d'%e,'Asignado',1.22,'Calle 18 # 24-30',1.2136,'Bar Geo Uno','+573005559901')); ok(a(G+'domicilio',{'do':'assign','id':e,'courier':ids['Juan'],'phone':False})); self.assertEqual(ok(juan(G+'entregas'))['items'][0]['contact'],'')
  adv=lambda who,g,i,do,**q: who(g+'entrega',{'id':i,'do':do,'key':q.pop('key',None) or key(),'at':now(),**q}); self.assertEqual((adv(memo,G,e,'onway')[0],adv(a,G,e,'onway')[0],adv(rita,H,e,'onway')[0]),(403,403,409)); self.assertEqual([adv(juan,G,e,z)[0] for z in ('picked','onway','delivered')],[409]*3); ok(adv(juan,G,e,'accept')); self.assertEqual(ok(juan(G+'entregas'))['items'][0]['state'],'Aceptado'); ok(adv(juan,G,e,'picked')); self.assertEqual(next(y for y in P()['jobs'] if y['id']==e)['state'],'Recogido'); k=key(); ok(adv(juan,G,e,'onway',key=k,lat=1.215,lng=-77.28)); ok(adv(juan,G,e,'onway',key=k)); self.assertEqual(adv(juan,G,e,'share')[0],400); ok(adv(juan,G,e,'delivered')); x=P(); j=next(y for y in x['jobs'] if y['id']==e); self.assertEqual((j['state'],[v['action'] for v in j['events']],[v['lat'] for v in j['events']]),('Entregado',['Asignado a Juan','Aceptado','Recogió el pedido','En camino','Entregado'],[None,None,None,1.215,None])); self.assertEqual([(w['name'],w['lat']) for w in x['where']],[('Juan',1.215)]); self.assertEqual(next(y for y in ok(a(A+'/api/pos/orders'))['items'] if y['id']==first)['status'],'pending')
  e2=ok(a(G+'domicilio',{'do':'create','key':key(),'order':second,'courier':ids['Juan']}))['id']; ok(adv(juan,G,e2,'release')); self.assertEqual((ok(juan(G+'entregas'))['items'][0]['id'],next(y for y in P()['jobs'] if y['id']==e2)['state']),(e,'Pendiente')); ok(a(A+'/api/pos/order',{'id':second,'state':'cancelled'})); self.assertEqual(next(y for y in P()['jobs'] if y['id']==e2)['state'],'Cancelado')
  m=ok(a(G+'domicilio',{'do':'create','key':key(),'address':'Avenida Las Américas 5','client':'Ana'}))['id']; ok(a(G+'domicilio',{'do':'place','id':m,'lat':1.2,'lng':-77.3})); ok(a(G+'domicilio',{'do':'cancel','id':m})); self.assertEqual(a(G+'domicilio',{'do':'assign','id':m,'courier':ids['Juan']})[0],409)
  # Aislamiento y permisos.
  x=P(b,H); self.assertEqual((x['turns'],x['jobs'],x['waiting'],x['clients'],x['where'],[y['name'] for y in x['couriers']]),([],[],[],[],[],['Rita'])); q='panel?from=%s&to=%s'%(D,D)
  for who,g in ((b,G),(rita,G),(Person(),G),(c,G)): self.assertEqual((who(g+q)[0],who(g+'sitio',{'address':'z','city':'z'})[0]),(401,401))
  for who in (memo,juan): self.assertEqual([who(G+q)[0],who(G+'sitio',{'address':'z','city':'z'})[0],who(G+'borrar',{'all':True})[0],who(G+'plazo',{'days':30})[0],who(G+'domicilio',{'do':'cancel','id':1})[0]],[403]*5)
  self.assertEqual((a(G+'turno',{'kind':'in','key':key(),'at':now()})[0],memo(G+'entregas')[0]),(403,403))
  # Queda quién consultó; el plazo borra las coordenadas y conserva las horas; y se pueden borrar a mano.
  self.assertIn('Dueña Bar Geo Uno',{l['who'] for l in P()['log']}); db=sqlite3.connect(DATA+'/bares/%d/rockola.db'%ia,timeout=15); db.execute('UPDATE geo_turnos SET in_at=in_at-40*86400,out_at=out_at-40*86400 WHERE user=?',(ids['Juan'],)); db.commit(); ok(a(G+'plazo',{'days':30})); self.assertEqual(a(G+'plazo',{'days':7})[0],400); self.assertEqual(db.execute('SELECT in_lat,out_lng,in_state,in_at>0 FROM geo_turnos WHERE user=?',(ids['Juan'],)).fetchall(),[(None,None,'eliminada',1)])
  ok(a(G+'borrar',{'all':True})); x=P(); self.assertEqual((sum(y['in_lat'] is not None for y in x['turns']),x['clients'],x['where'],len(x['turns']),x['site']['lat']),(0,[],[],2,1.2136)); db.close()
  p=Person(); ok(p(A+'/geo')); self.assertEqual(p.headers['X-Frame-Options'],'SAMEORIGIN')
 def test_22zzz_mensajero_control_central(self):
  ok=self.ok; stop(); start(); X='/api/super/'; Y=[]
  for n in ('Uno','Dos'): Y.append(ok(SU(X+'onboard',{'name':'Bar Mens '+n,'plan':T.P['premium']['id'],'owner_name':'Dueña Mens '+n,'owner_email':'mens%s@c.co'%n})))
  A,B=Y; find=lambda m: next(u for u in ok(SU(X+'usuarios'))['items'] if u['email']==m); key=lambda u:{'kind':u['kind'],'bar':u['bar_id'],'ref':u['ref']}; enter=lambda m,p=Person: (lambda o:(o,o('/api/entrar',{'email':m,'password':'inicial-22-m'})))(p())
  self.assertEqual(list(ok(SU(X+'usuarios'))['kinds'].values()),['Propietario','Administrador','Empleado','Vendedor','Mensajero'])
  new=lambda kind,mail,**e: SU(X+'usuario_crear',{'name':'Persona '+mail.split('@')[0],'email':mail,'phone':'3001234567','kind':kind,'bar':A['bar'],'role':'mesero','password':'inicial-22-m','force':False,**e})
  self.assertEqual(new('mensajero','sin@mens.co',bar=0)[0],404); self.assertEqual(new('otro','sin@mens.co')[0],400)
  r=ok(new('mensajero','moto@mens.co',perms=['cobrar','caja'])); self.assertEqual((r['kind'],r['bar']),('empleado',A['bar'])); u=find('moto@mens.co'); self.assertEqual((u['type'],u['role'],u['perms'],u['bar'],u['phone'],u['active']),('Mensajero','mensajero',[],'Bar Mens Uno',u['phone'],True)); self.assertIn('3001234567',u['phone'])
  # Entra al POS de su bar, lo ven domicilios y geolocalización de ese bar, y no entra a otro.
  a,b='/bar/'+A['slug'],'/bar/'+B['slug']; o,x=enter('moto@mens.co'); self.assertEqual(ok(x)['url'],a+'/pos'); ok(o(a+'/api/geo/entregas')); self.assertEqual((o(a+'/api/pos/accounts')[0],o(b+'/api/pos/accounts')[0]),(403,401)); self.assertEqual(o(b+'/api/geo/entregas')[0],401)
  # Desactivar y activar.
  ok(SU(X+'usuario_estado',{**key(u),'active':False})); self.assertEqual((enter('moto@mens.co')[1][0],o(a+'/api/geo/entregas')[0]),(403,401)); ok(SU(X+'usuario_estado',{**key(u),'active':True})); ok(enter('moto@mens.co')[1])
  # Los otros tipos siguen igual.
  for kind,url in (('propietario','/propietarios'),('administrador',a+'/admin'),('empleado',a+'/pos'),('vendedor','/vendedores')):
   r=ok(new(kind,kind+'@mens.co',**({'perms':['ventas','mesas']} if kind=='empleado' else {}))); w=find(kind+'@mens.co'); self.assertEqual((r['kind'],w['kind'],w['type'],ok(enter(kind+'@mens.co')[1])['url']),(kind,kind,{'propietario':'Propietario','administrador':'Administrador','empleado':'Empleado','vendedor':'Vendedor'}[kind],url))
  self.assertEqual((find('empleado@mens.co')['role'],find('empleado@mens.co')['perms']),('mesero',['ventas','mesas']))
  # Editar el tipo: empleado -> mensajero -> empleado en el mismo bar, y cambio de bar conservando el rol.
  mv=lambda m,to,bar,**e: SU(X+'usuario_mover',{**key(find(m)),'to_kind':to,'to_bar':bar,'auth':SUPER_KEY,**e}); e='empleado@mens.co'; ref=find(e)['ref']; ok(mv(e,'mensajero',A['bar'])); self.assertEqual((find(e)['type'],find(e)['perms'],find(e)['ref']),('Mensajero',[],ref)); self.assertEqual(mv(e,'mensajero',A['bar'])[0],400)
  ok(mv(e,'empleado',A['bar'],role='cajero')); self.assertEqual((find(e)['type'],find(e)['role'],find(e)['ref']),('Empleado','cajero',ref)); self.assertEqual(mv(e,'empleado',A['bar'],role='mesero')[0],400); ok(mv(e,'empleado',B['bar'],role='mesero')); self.assertEqual((find(e)['role'],find(e)['bar_id']),('cajero',B['bar']))
  ok(mv('moto@mens.co','mensajero',B['bar'])); u=find('moto@mens.co'); self.assertEqual((u['type'],u['bar_id']),('Mensajero',B['bar'])); o,x=enter('moto@mens.co'); self.assertEqual(ok(x)['url'],b+'/pos'); self.assertEqual(o(a+'/api/geo/entregas')[0],401)
  ok(mv('vendedor@mens.co','mensajero',A['bar'])); self.assertEqual(find('vendedor@mens.co')['type'],'Mensajero'); ok(mv('vendedor@mens.co','administrador',A['bar'])); self.assertEqual(find('vendedor@mens.co')['type'],'Administrador')
 def test_22zzzz_autorregistro_empleados(self):
  ok=self.ok; stop(); start(); X='/api/super/'; import threading; Y=[]; K='clave-inscrita-1'
  for n in ('Uno','Dos'): Y.append(ok(SU(X+'onboard',{'name':'Bar Ins '+n,'plan':T.P['premium']['id'],'owner_name':'Dueña Ins '+n,'owner_email':'ins%s@c.co'%n})))
  A,B=Y; a,b='/bar/'+A['slug'],'/bar/'+B['slug']; own=Person(); ok(own('/api/owner/reset',{'token':A['link'].split('=')[1],'password':'clave-duena-1','invite':True})); ok(own('/api/owner/login',{'login':A['username'],'password':'clave-duena-1'}))
  box=lambda: ok(SU(X+'inscripciones')); row=lambda u: next(x for x in box()['items'] if x['username']==u); users=lambda: ok(SU(X+'usuarios'))['items']; find=lambda u: next((x for x in users() if x['username']==u),None)
  # Solo el súper administrador: ni el dueño ni un visitante ven, generan ni aprueban.
  for w in (own,Person()):
   for q in ('','/bar/'+A['slug']): self.assertIn(w(q+X+'inscripciones')[0],(401,404))
   for act in ('inscripcion_enlace','inscripcion_activar','inscripcion_aprobar','inscripcion_rechazar'): self.assertEqual(w(X+act,{'id':1,'name':'Intruso','type':'propietario','bar':A['bar'],'active':True})[0],401)
  self.assertEqual(SU(X+'inscripcion_enlace',{'name':'x'})[0],400); one=ok(SU(X+'inscripcion_enlace',{'name':'Personal','bar':0}))['id']; two=ok(SU(X+'inscripcion_enlace',{'name':'Del Uno','bar':A['bar']}))['id']; L={l['id']:l for l in box()['links']}; self.assertIn('<svg',L[one]['qr']); self.assertTrue(L[one]['url'].endswith('/unirse/'+L[one]['token'])); self.assertNotEqual(L[one]['token'],L[two]['token']); t,t2=L[one]['token'],L[two]['token']
  p=Person(); ok(p('/unirse/'+t)); r=ok(p('/api/unirse/enlace',{'token':t2})); self.assertEqual((r['bar'],[x[1] for x in r['types']]),('Bar Ins Uno',['Propietario','Administrador','Empleado','Vendedor','Mensajero']))
  for bad in ('','x'*20,None,5,"' OR 1=1 --padding"): self.assertEqual(p('/api/unirse/enlace',{'token':bad})[0],404)
  docs=[0]
  def ask(user,kind='empleado',tk=t,**e):
   docs[0]+=1; return p('/api/unirse',{'token':tk,'names':'Ana '+user.capitalize().rstrip('0123456789'),'surnames':"D'Ávila Núñez",'document':'10.%06d'%docs[0],'phone':'3001234567','email':'','username':user,'type':kind,'password':K,'confirm':K,**e})
  for e in (dict(names='4'),dict(surnames=''),dict(document='12'),dict(phone=''),dict(email='malo'),dict(username='con espacio'),dict(password='corta',confirm='corta'),dict(confirm='otra-distinta-1'),dict(kind='super'),dict(kind='admin'),dict(kind='')): self.assertEqual(ask(e.pop('username','prueba'),**e)[0],400,e)
  self.assertEqual(box()['items'],[])
  # Pendiente: no hay cuenta ni acceso, y la contraseña no se guarda ni se muestra.
  tick=ok(ask('insmesa','propietario',document='1.085.999.111',role='administrador',bar=B['bar'],perms=['caja'],status='aprobada'))['ticket']; x=row('insmesa'); self.assertEqual((x['status'],x['state'],x['document'],x['asked_name'],x['bar_id'],x['account']),('pendiente','Pendiente de aprobación','1085999111','Propietario',0,None)); self.assertNotIn('password',json.dumps(box())); self.assertIsNone(find('insmesa')); self.assertEqual(ok(SU(X+'state'))['inscripciones'],1)
  raw=json.dumps([list(r) for r in sqlite3.connect(DATA+'/plataforma.db').execute('SELECT * FROM inscripciones')]); self.assertNotIn(K,raw); self.assertNotIn(tick,raw)
  self.assertEqual(ok(p('/api/unirse/estado',{'ticket':tick}))['status'],'pendiente'); self.assertEqual(p('/api/unirse/estado',{'ticket':'otro'})[0],404)
  tries=lambda u: [Person()(q+w,{k:u,'password':K})[0] for q,w,k in ((a,'/api/pos/login','username'),(a,'/api/login','username'),('','/api/owner/login','login'),('','/api/vendedor/login','username'))]
  self.assertTrue(all(z in (400,401,403) for z in tries('insmesa')))
  # Duplicados: documento, usuario y correo, pendientes o de cuentas que ya existen.
  self.assertEqual([ask('otro1',document='1085999111')[0],ask('insmesa')[0],ask(A['username'])[0],ask('otro2',email='insuno@c.co')[0],ask('superadmin')[0]],[409]*5)
  # El súper administrador define el tipo, el rol y el bar: pidió propietario y queda mesero.
  i=x['id']; go=lambda i,**e: SU(X+'inscripcion_aprobar',{'id':i,'name':'Ana Mesa','username':'insmesa','type':'empleado','role':'mesero','bar':A['bar'],**e}); self.assertEqual([go(i,type='super')[0],go(i,role='jefe')[0],go(i,bar=0)[0],go(i,bar=99999)[0],go(i,username=A['username'])[0]],[400,400,404,404,409]); self.assertEqual(row('insmesa')['status'],'pendiente')
  out=[]; th=[threading.Thread(target=lambda: out.append(go(i)[0])) for _ in range(4)]; [z.start() for z in th]; [z.join() for z in th]; self.assertEqual(sorted(out),[200,404,404,404]); u=find('insmesa'); self.assertEqual((u['kind'],u['role'],u['perms'],u['bar_id'],u['email']),('empleado','mesero',['ventas','pedidos','mesas'],A['bar'],'')); self.assertEqual(len([z for z in users() if z['username']=='insmesa']),1)
  y=row('insmesa'); self.assertEqual((y['status'],y['account']['bar_name'],y['actor']),('aprobada','Bar Ins Uno','superadmin')); self.assertEqual(sqlite3.connect(DATA+'/plataforma.db').execute('SELECT password FROM inscripciones WHERE id=?',(i,)).fetchone()[0],'')
  s=ok(p('/api/unirse/estado',{'ticket':tick})); self.assertEqual((s['status'],s['enter'],s['bar']),('aprobada',a+'/pos','Bar Ins Uno')); w=Person(); ok(w(a+'/api/pos/login',{'username':'insmesa','password':K})); ok(w(a+'/api/pos/accounts')); self.assertEqual((w(b+'/api/pos/accounts')[0],Person()(b+'/api/pos/login',{'username':'insmesa','password':K})[0]),(401,403))
  self.assertEqual(w(a+'/api/pos/user',{'id':u['ref'],'name':'Ana Mesa','role':'administrador','perms':['caja']})[0],403); self.assertIn('insmesa',[z['username'] for z in ok(own(a+'/api/pos/users'))['items']]); self.assertEqual(ask('nuevo1',document='1085999111')[0],409)
  # Desactivar y activar; y cada tipo entra solo por su puerta, con usuario o con correo.
  k={'kind':u['kind'],'bar':u['bar_id'],'ref':u['ref']}; ok(SU(X+'usuario_estado',{**k,'active':False})); self.assertEqual((w(a+'/api/pos/accounts')[0],Person()(a+'/api/pos/login',{'username':'insmesa','password':K})[0],row('insmesa')['account']['active']),(401,403,False)); ok(SU(X+'usuario_estado',{**k,'active':True}))
  for kind,url,q,key in (('propietario','/propietarios','/api/owner/login','login'),('administrador',a+'/admin',a+'/api/login','username'),('vendedor','/vendedores','/api/vendedor/login','username'),('mensajero',a+'/pos',a+'/api/pos/login','username')):
   n='ins'+kind; mail=n+'@ins.co'; tk=ok(ask(n,'empleado',tk=t2,email=mail))['ticket']; self.assertEqual(row(n)['bar_id'],A['bar']); r=ok(go(row(n)['id'],name='Ana '+kind,username=n,type=kind,bar=A['bar'])); s=ok(p('/api/unirse/estado',{'ticket':tk})); self.assertEqual((s['enter'],s['active']),(url,True)); ok(Person()(q,{key:n,'password':K})); self.assertEqual(ok(Person()('/api/entrar',{'email':mail,'password':K}))['url'],url)
  self.assertEqual((find('insmensajero')['type'],find('insmensajero')['perms']),('Mensajero',[]))
  # Rechazo: queda en el historial, sin contraseña ni cuenta, y puede volver a pedirlo.
  tk=ok(ask('insno',document='77007700'))['ticket']; ok(SU(X+'inscripcion_rechazar',{'id':row('insno')['id'],'reason':'No trabaja aquí'})); y=row('insno'); self.assertEqual((y['status'],y['reason'],y['account']),('rechazada','No trabaja aquí',None)); self.assertEqual((go(y['id'],username='insno')[0],ok(p('/api/unirse/estado',{'ticket':tk}))['status']),(404,'rechazada')); self.assertNotIn('No trabaja',json.dumps(ok(p('/api/unirse/estado',{'ticket':tk})))); ok(ask('insno',document='77007700'))
  # Enlace desactivado: no recibe a nadie; al activarlo vuelve a servir. Cuenta eliminada: el documento queda libre.
  ok(SU(X+'inscripcion_activar',{'id':one,'active':False})); self.assertEqual((p('/api/unirse/enlace',{'token':t})[0],ask('tarde')[0]),(404,404)); ok(SU(X+'inscripcion_activar',{'id':one,'active':True})); ok(ask('tarde'))
  ok(SU(X+'usuario_eliminar',{**k,'confirm':True,'auth':SUPER_KEY})); self.assertEqual((row('insmesa')['status'],row('insmesa')['account']),('aprobada',None)); ok(ask('insmesa',document='1085999111'))
  acts={r[0] for r in sqlite3.connect(DATA+'/plataforma.db').execute('SELECT action FROM audit')}; self.assertTrue({'Aprobó usuario por autorregistro','Rechazó usuario por autorregistro','Generó enlace de autorregistro de empleados'}<=acts)
 def test_22zzzzz_colaboradores(self):
  ok=self.ok; stop(); start(); X='/api/super/'; Y=[]
  for n in ('Uno','Dos'): Y.append(ok(SU(X+'onboard',{'name':'Bar Col '+n,'plan':T.P['premium']['id'],'owner_name':'Dueña Col '+n,'owner_email':'col%s@c.co'%n})))
  A,B=Y; get=lambda: ok(SU(X+'colaboradores')); before=ok(SU(X+'usuarios'))['items']; snap=lambda: [[sqlite3.connect(DATA+f).execute(q).fetchall() for q in Q] for f,Q in (('/plataforma.db',('SELECT * FROM owners ORDER BY id','SELECT * FROM bar_admins ORDER BY id','SELECT * FROM sellers ORDER BY id','SELECT * FROM usuarios ORDER BY id','SELECT * FROM inscripciones')),('/bares/%d/rockola.db'%A['bar'],('SELECT * FROM pos_users','SELECT * FROM settings ORDER BY key')))]
  for kind,role,bar,name in (('administrador','',A,'Col Admin'),('empleado','administrador',A,'Col Jefe'),('empleado','cajero',A,'Col Cajera'),('empleado','mesero',A,'Col Mesero'),('mensajero','',B,'Col Moto'),('empleado','atencion',B,'Col Atención'),('vendedor','',A,'Col Comercial')): ok(SU(X+'usuario_crear',{'name':name,'email':name.split()[1].lower().replace('ó','o')+'@col.co','phone':'3001112233','kind':kind,'role':role,'bar':bar['bar'],'password':'inicial-22-c','force':False}))
  u=next(x for x in ok(SU(X+'usuarios'))['items'] if x['email']=='mesero@col.co'); ok(SU(X+'usuario_estado',{'kind':u['kind'],'bar':u['bar_id'],'ref':u['ref'],'active':False}))
  ok(SU(X+'inscripcion_enlace',{'name':'Col','bar':B['bar']})); tk=ok(SU(X+'inscripciones'))['links'][0]['token']; ok(Person()('/api/unirse',{'token':tk,'names':'Col','surnames':'Espera','document':'99887766','phone':'3009990000','email':'','username':'colespera','type':'mensajero','password':'clave-espera-1','confirm':'clave-espera-1'}))
  ok(Person()('/api/entrar/crear',{'name':'Col Pide','email':'pide@col.co','phone':'','password':'clave-pide-123','confirm':'clave-pide-123','kind':'empleado','role':'mesero','bar':'Bar Col Uno'}))
  s=snap(); r=get(); self.assertEqual([x['name'] for x in r['areas']],['Propietarios','Administradores','Vendedores','Meseros','Mensajeros','Otros roles']); I={x['name']:x for x in r['items']}; pick=lambda n:(I[n]['area'],I[n]['job'],I[n]['bar'],I[n]['status'],bool(I[n]['created']))
  self.assertEqual({n:pick(n) for n in I if n.startswith(('Col ','Dueña Col'))},{'Dueña Col Uno':('propietarios','Propietario','Bar Col Uno','activo',True),'Dueña Col Dos':('propietarios','Propietario','Bar Col Dos','activo',True),'Col Admin':('administradores','Administrador del bar','Bar Col Uno','activo',True),'Col Jefe':('administradores','Administrador del POS','Bar Col Uno','activo',True),'Col Cajera':('vendedores','Cajero','Bar Col Uno','activo',True),'Col Comercial':('vendedores','Vendedor comercial de NEBULA','','activo',True),'Col Mesero':('meseros','Mesero','Bar Col Uno','inactivo',True),'Col Moto':('mensajeros','Mensajero','Bar Col Dos','activo',True),'Col Atención':('otros','Personal de atención','Bar Col Dos','activo',True),'Col Espera':('mensajeros','Mensajero','Bar Col Dos','pendiente',True),'Col Pide':('meseros','Mesero','Bar Col Uno','pendiente',True)})
  # Cada cuenta una sola vez, todas, sin contraseñas, y consultar no cambia nada.
  acc=[x['key'] for x in r['items'] if x['account']]; self.assertEqual((len(acc),len(set(acc)),set(acc)),(len(before)+7,)*2+({'%s-%d-%d'%(x['kind'],x['bar_id'],x['ref']) for x in ok(SU(X+'usuarios'))['items']},)); self.assertFalse(any(k in json.dumps(r) for k in ('password','hash','clave-'))); get(); self.assertEqual(snap(),s)
  # Foto real de la persona; y solo el súper administrador entra.
  f=I['Col Moto']['account']; self.assertFalse(I['Col Moto']['photo']); png=b'\x89PNG\r\n\x1a\nfoto'; db=sqlite3.connect(DATA+'/bares/%d/rockola.db'%B['bar'],timeout=15); db.execute("INSERT INTO profile_photos VALUES('empleado',?,?)",(str(f['ref']),png)); db.commit(); db.close(); self.assertTrue(next(x for x in get()['items'] if x['name']=='Col Moto')['photo']); url=X+'colaborador_foto?kind=empleado&bar=%d&ref=%d'
  self.assertEqual((SU(url%(f['bar'],f['ref']),raw=True)[1],SU(url%(A['bar'],f['ref']+500))[0],SU(X+'colaborador_foto?kind=x&bar=1&ref=1')[0]),(png,404,404)); own=Person(); ok(own('/api/owner/reset',{'token':A['link'].split('=')[1],'password':'clave-duena-c','invite':True})); emp=Person(); ok(emp('/api/entrar',{'email':'cajera@col.co','password':'inicial-22-c'}))
  for w in (own,emp,Person()): self.assertEqual([w(q)[0] for q in (X+'colaboradores',url%(f['bar'],f['ref']))],[401,401])
 def test_22zzzzzz_control_de_domicilios(self):
  ok=self.ok; X='/api/super/'; O='/api/owner/domiciliario'; P=DATA+'/plataforma.db'; import threading
  def bar(n):
   r=ok(SU(X+'onboard',{'name':'Bar Dom '+n,'plan':T.P['premium']['id'],'owner_name':'Dueña Dom '+n,'owner_email':'dom%s@c.co'%n})); a=Person(); ok(a('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-dom-2027','invite':True})); ok(a('/api/owner/login',{'login':r['username'],'password':'clave-dom-2027'})); return a,'/bar/'+r['slug'],r['bar']
  AUTO(False); self.addCleanup(AUTO,True); a,pa,ia=bar('Uno')
  # Al estrenar el módulo, los negocios que ya existían siguen pidiendo, sin inventarles un pago. Los que llegan después empiezan apagados.
  stop(); db=sqlite3.connect(P); db.execute('DROP TABLE IF EXISTS courier_control'); db.commit(); db.close(); start(); b,pb,ib=bar('Dos')
  row=lambda i:next(x for x in ok(SU(X+'domicilios_negocios'))['items'] if x['bar']==i); st=lambda i:(lambda x:(x['authorized'],x['pay_name'],x['can']))(row(i)); new=lambda o,n:o(O,{'key':'clave-dom-'+n,'address':'Carrera 9 # 1-20'}); put=lambda i,**v:SU(X+'domicilios_control',{'bar':i,**v}); num=lambda i:(lambda x:(x['total'],x['done'],x['open'],x['cancelled']))(row(i))
  self.assertEqual((st(ia),st(ib)),((True,'SIN DEFINIR',True),(False,'PENDIENTE DE PAGO',False))); stop(); start(); self.assertEqual(st(ib),(False,'PENDIENTE DE PAGO',False)); self.assertEqual((row(ia)['last'],num(ia)),(0,(0,0,0,0)))
  r=ok(new(a,'1')); self.assertEqual(num(ia),(1,0,1,0)); self.assertAlmostEqual(row(ia)['last'],time.time(),delta=30); self.assertEqual(new(b,'1')[0],403); self.assertIn('pendiente de pago',ok(b(O))['blocked']); self.assertEqual((ok(a(O))['blocked'],num(ib)),('',(0,0,0,0)))
  # Solo con el pago al día se enciende; solo con las dos cosas se pide. Rige de inmediato.
  self.assertEqual(put(ib,authorized=True)[0],409); ok(put(ib,pay='pagado')); self.assertEqual((st(ib),new(b,'2')[0]),((False,'PAGADO',False),403)); ok(put(ib,authorized=True)); ok(new(b,'3'))
  for pay in ('pendiente','vencido'): ok(put(ib,pay=pay)); self.assertEqual((new(b,'4')[0],st(ib)[2]),(403,False)); ok(b(O))
  ok(put(ib,pay='pagado')); ok(new(b,'5')); ok(put(ib,authorized=False)); self.assertEqual(new(b,'6')[0],403); ok(put(ib,pay='vencido')); ok(put(ib,pay='pagado')); self.assertEqual((st(ib),new(b,'7')[0]),((False,'PAGADO',False),403)); self.assertEqual(st(ia),(True,'SIN DEFINIR',True))
  self.assertEqual([put(ib,**v)[0] for v in ({'pay':'gratis'},{'pay':''},{'authorized':1},{})]+[put(99999,pay='pagado')[0]],[400,400,400,400,404])
  # Nadie más lo ve ni lo cambia, y el negocio no se salta la puerta.
  for w in (a,b,Person()): self.assertEqual([w(X+q)[0] for q in ('domicilios_negocios','domicilios_negocio?bar=%d'%ib,'negocio_logo?bar=%d'%ib)]+[w(X+'domicilios_control',{'bar':ib,'authorized':True})[0]],[401]*4)
  self.assertEqual(b(O,{'key':'clave-dom-8','address':'Carrera 9 # 1-20','authorized':True,'pay':'pagado','bar':ia})[0],403); self.assertEqual(num(ia)[0],1)
  # Apagarlo mientras se piden: después de apagado no entra ninguna más.
  ok(put(ib,authorized=True)); th=[threading.Thread(target=lambda n=n:new(b,'r%d'%n)) for n in range(8)]; [z.start() for z in th]; ok(put(ib,authorized=False)); mark=time.time(); [z.join() for z in th]; n=num(ib)[0]; self.assertEqual(new(b,'z')[0],403); self.assertEqual(num(ib)[0],n)
  # Historial con mensajero y estados; un negocio apagado o suspendido lo conserva y lo pedido sigue su curso.
  ok(a(pa+'/api/pos/user',{'name':'Dom Moto','full_name':'Dom Moto','email':'dommoto@c.co','role':'mensajero','password':'segura-dom-1','force':False})); m=Person(); ok(m('/api/entrar',{'email':'dommoto@c.co','password':'segura-dom-1'})); D=pa+'/api/pos/domiciliario'; ok(put(ia,pay='vencido'))
  for do in ('accept','picked','onway','finish'): ok(m(D,{'id':r['id'],'do':do}))
  ok(put(ia,pay='pagado')); q=ok(new(a,'9')); ok(a(O+'_cancelar',{'id':q['id']})); self.assertEqual(num(ia),(2,1,0,1)); x=ok(SU(X+'domicilios_negocio?bar=%d'%ia)); self.assertEqual([(h['id'],h['state'],h['courier'],bool(h['created']),bool(h['closed'])) for h in x['history']],[(q['id'],'Cancelado','',True,True),(r['id'],'Entregado','Dom Moto',True,True)]); self.assertEqual((x['total'],x['authorized'],x['pay_name'],x['more']),(2,True,'PAGADO',False)); self.assertNotIn('Carrera',json.dumps(x))
  ok(SU(X+'status',{'bar':ia,'status':'suspended'})); self.assertEqual((num(ia),row(ia)['can'],new(a,'10')[0],len(ok(SU(X+'domicilios_negocio?bar=%d'%ia))['history'])),((2,1,0,1),False,403,2))
  db=sqlite3.connect(P,timeout=15); db.executemany('INSERT INTO courier_requests(bar_id,key,bar_name,asked_by,status,created,closed) VALUES(?,?,?,?,?,?,?)',[(ib,'vieja-%d'%z,'Bar Dom Dos','x','cancelado',1000+z,2000) for z in range(60)]); db.commit(); x=ok(SU(X+'domicilios_negocio?bar=%d'%ib)); y=ok(SU(X+'domicilios_negocio?bar=%d&before=%d'%(ib,x['history'][-1]['id']))); self.assertEqual((len(x['history']),x['more'],y['more'],len(x['history'])+len(y['history'])),(50,True,False,x['total'])); acts={z[0] for z in db.execute('SELECT action FROM audit')}; self.assertTrue({'Cambió el pago de domicilios','Encendió la autorización de domicilios','Apagó la autorización de domicilios'}<=acts)
 def test_22zzzzzzz_vista_de_cliente(self):
  ok=self.ok; stop(); start(); X='/api/super/'
  def bar(n):
   r=ok(SU(X+'onboard',{'name':'Bar Vista '+n,'plan':T.P['premium']['id'],'owner_name':'Dueña Vista '+n,'owner_email':'vista%s@c.co'%n})); a=Person(); ok(a('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-vista-27','invite':True})); ok(a('/api/owner/login',{'login':r['username'],'password':'clave-vista-27'})); return a,'/bar/'+r['slug'],r['bar']
  a,pa,ia=bar('Uno'); b,pb,ib=bar('Dos'); V=pa+'/api/vista/'; add=lambda n,**e:ok(a(pa+'/api/pos/product',{'name':n,'category':'Cervezas','price':5000,'cost':2000,'stock':3,**e}))['id']; i=add('Cerveza Vista'); z=add('Ron Vista',price=60000,stock=0); ok(a(pa+'/api/pos/delivery',{'on':True}))
  # Es la misma página pública: solo se le agrega la protección, antes de todo lo demás.
  public=ok(Person()(pa+'/cliente')); page=ok(a(pa+'/cliente?vista=1')); tag='<script src="/nebula/vista.js?v=2"></script>'; self.assertEqual((page.replace(tag,''),tag in public,ok(a(pa+'/cliente'))==public),(public,False,True)); self.assertLess(page.index(tag),page.index('</head>'))
  # La carta es la que ve un cliente, y cambia al momento.
  c=Person(); ok(c(pa+'/api/access',{'phone':'3004445566','name':'Cliente Vista','mesa':'4'})); same=lambda:(ok(a(V+'carta'))['items'],ok(a(V+'carta'))['delivery'])==((lambda m:(m['items'],m['delivery']))(ok(c(pa+'/api/menu')))); self.assertTrue(same()); ok(a(pa+'/api/pos/product',{'id':i,'name':'Cerveza Vista','category':'Cervezas','price':6500,'cost':2000})); self.assertTrue(same()); self.assertEqual([(x['name'],x['price'],x['soldout']) for x in ok(a(V+'carta'))['items']],[('Cerveza Vista',6500,0),('Ron Vista',60000,1)]); self.assertNotIn('cost',str(ok(a(V+'carta'))))
  # Probar un pedido usa las reglas reales y no deja rastro en la base.
  F=DATA+'/bares/%d/rockola.db'%ia
  def dump():
   d=sqlite3.connect(F); r=[l for l in d.iterdump()]; d.close(); return r
  was=dump(); home={'address':'Calle 1 # 2-30','note':'','phone':''}; ask=lambda **e:a(V+'pedido',{'items':[{'product':i,'qty':2}],'mesa':'4',**e})
  r=ok(ask()); self.assertEqual((r['total'],r['items']),(13000,[{'name':'Cerveza Vista','qty':2,'price':6500}])); self.assertEqual(ok(ask(delivery=home,mesa=''))['total'],13000)
  for e,code in (({'items':[]},400),({'items':[{'product':i,'qty':9}]},409),({'items':[{'product':z,'qty':1}]},409),({'items':[{'product':99999,'qty':1}]},404),({'mesa':''},400),({'delivery':{'address':'x'}},400)): self.assertEqual(ask(**e)[0],code,e)
  self.assertEqual(dump(),was); self.assertEqual(ok(a(pa+'/api/pos/orders'))['items'],[])
  # Solo el dueño de ese bar: ni un cliente, ni un empleado, ni el dueño de otro bar, ni un visitante.
  ok(a(pa+'/api/pos/user',{'name':'Vis Mesa','email':'vismesa@c.co','role':'mesero','password':'segura-vis-1','force':False})); m=Person(); ok(m('/api/entrar',{'email':'vismesa@c.co','password':'segura-vis-1'}))
  for w in (b,c,m,Person()): self.assertEqual([w(pa+'/cliente?vista=1')[0],w(V+'carta')[0],w(V+'pedido',{'items':[{'product':i,'qty':1}],'mesa':'1'})[0]],[401]*3)
  ok(SU(X+'status',{'bar':ia,'status':'suspended'})); self.assertEqual((a(pa+'/cliente?vista=1')[0],a(V+'carta')[0]),(503,503))
 def test_22zzzzzzzz_pide_desde_casa(self):
  ok=self.ok; stop(); start(); X='/api/super/'; AUTO(False); self.addCleanup(AUTO,True)
  def bar(n):
   r=ok(SU(X+'onboard',{'name':'Bar Casa '+n,'plan':T.P['premium']['id'],'owner_name':'Dueña Casa '+n,'owner_email':'casa%s@c.co'%n})); a=Person(); ok(a('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-casa-27','invite':True})); ok(a('/api/owner/login',{'login':r['username'],'password':'clave-casa-27'})); p='/bar/'+r['slug']; i=ok(a(p+'/api/pos/product',{'name':'Cerveza '+n,'category':'Cervezas','price':5000,'cost':2000,'stock':10}))['id']; return a,p,r['bar'],i
  a,pa,ia,i=bar('Uno'); b,pb,ib,j=bar('Dos'); put=lambda x,**v:ok(SU(X+'domicilios_control',{'bar':x,**v})); on=lambda p:ok(Person()(p+'/api/state'))['delivery']; q=pa+'/api/pos/'; num=lambda x:next(y for y in ok(SU(X+'domicilios_negocios'))['items'] if y['bar']==x)['orders']
  c=Person(); home={'address':'Calle 1 # 2-30','note':'Torre 2','phone':'3001234567','remark':'Bien fría','pay':'Nequi'}; ask=lambda p=pa,x=None,n=2,w=c,**e:w(p+'/api/menu/order',{'items':[{'product':x or i,'qty':n}],'delivery':{**home,**e}}); come=lambda p,w=c:w(p+'/api/access',{'phone':'3007778899','name':'Clara Casa','mesa':'','delivery':True})
  # Encendido de fábrica en todos, pero sin autorización o sin pago nadie puede pedirle, ni saltándose la pantalla.
  self.assertEqual((on(pa),on(pb),come(pa)[0]),(False,False,400)); put(ia,pay='pagado'); self.assertFalse(on(pa)); put(ia,authorized=True); self.assertEqual((on(pa),on(pb)),(True,False)); ok(come(pa)); self.assertEqual(come(pb)[0],400)
  # Cada carta es la de su negocio; costo, medio de pago y observaciones.
  m=ok(c(pa+'/api/menu')); self.assertEqual(([x['name'] for x in m['items']],m['fee'],'Nequi' in m['methods']),(['Cerveza Uno'],None,True)); ok(a(q+'delivery',{'fee':4000})); self.assertEqual(ok(c(pa+'/api/menu'))['fee'],4000)
  self.assertEqual([a(q+'delivery',{'fee':v})[0] for v in (-1,'4000',True,999999)],[400]*4); self.assertEqual([ask(pay='Trueque')[0],ask(fee=1)[0],ask(address='x')[0]],[400,409,400]); self.assertEqual(ok(a(q+'orders'))['items'],[])
  ok(ask(fee=4000)); o=ok(a(q+'orders'))['items'][0]; self.assertEqual((o['delivery'],o['total'],o['fee'],o['pay'],o['remark'],o['address'],o['run']),(1,14000,4000,'Nequi','Bien fría','Calle 1 # 2-30',None)); self.assertEqual(ok(b(pb+'/api/pos/orders'))['items'],[]); self.assertEqual(num(ia),{'asked':1,'taken':0,'waiting':1,'done':0,'cancelled':0}); self.assertEqual(num(ib)['asked'],0)
  # Se acepta, cae a su cuenta con el domicilio y se pide el mensajero una sola vez.
  C=q+'order_courier'; self.assertEqual(a(C,{'id':o['id'],'key':'casa-key-01'})[0],409); ok(a(q+'order',{'id':o['id'],'state':'preparing'})); acc=lambda:[(x['name'],x['balance']) for x in ok(a(q+'accounts'))['pending']]; self.assertEqual(acc(),[('Domicilio %d · Clara Casa'%o['id'],14000)]); self.assertEqual(b(pb+'/api/pos/order_courier',{'id':o['id'],'key':'casa-key-02'})[0],404)
  r=[ok(a(C,{'id':o['id'],'key':'casa-key-1%d'%z}))['id'] for z in range(2)]; self.assertEqual(r[0],r[1]); P=sqlite3.connect(DATA+'/plataforma.db'); P.row_factory=sqlite3.Row; z=dict(P.execute('SELECT * FROM courier_requests WHERE id=?',(r[0],)).fetchone()); self.assertEqual((z['bar_id'],z['order_id'],z["to_address"],z['client'],z['contact']),(ia,o['id'],'Calle 1 # 2-30','Clara Casa','3001234567')); self.assertIn('Cobrar 14.000 pesos · Nequi',z['note']); self.assertIn('Bien fría',z['note'])
  # Lo que marca el mensajero se ve en el pedido, para el negocio y para el cliente.
  ok(b(pb+'/api/pos/user',{'name':'Casa Moto','full_name':'Casa Moto','email':'casamoto@c.co','role':'mensajero','password':'segura-casa-1','force':False})); w=Person(); ok(w('/api/entrar',{'email':'casamoto@c.co','password':'segura-casa-1'})); D=pb+'/api/pos/domiciliario'; st=lambda:(ok(c(pa+'/api/my/deliveries'))['items'][0]['state'],ok(a(q+'orders'))['items'][0]['run']['courier'])
  self.assertEqual(st(),('preparacion','')); ok(w(D,{'id':r[0],'do':'accept'})); self.assertEqual(st(),('preparacion','Casa Moto')); ok(w(D,{'id':r[0],'do':'picked'})); ok(w(D,{'id':r[0],'do':'onway'})); self.assertEqual(st()[0],'camino'); ok(w(D,{'id':r[0],'do':'finish'})); self.assertEqual(st()[0],'entregado'); self.assertEqual((num(ia)['done'],acc()[0][1]),(1,14000)); self.assertEqual(ok(c(pa+'/api/my/deliveries'))['items'][0]['total'],14000)
  # Cancelar un aceptado: devuelve inventario, quita el domicilio de la cuenta y retira la solicitud al mensajero.
  ok(ask()); o=ok(a(q+'orders'))['items'][0]; ok(a(q+'order',{'id':o['id'],'state':'preparing'})); s=ok(a(C,{'id':o['id'],'key':'casa-key-20'}))['id']; ok(a(q+'order',{'id':o['id'],'state':'cancelled'})); self.assertEqual(P.execute('SELECT status FROM courier_requests WHERE id=?',(s,)).fetchone()[0],'cancelado'); self.assertEqual(sum(x[1] for x in acc()),14000); self.assertEqual(next(x['stock'] for x in ok(a(q+'products'))['items'] if x['id']==i),8); self.assertEqual(num(ia)['cancelled'],1)
  # Foto de la carta: solo la de un producto activo de ese negocio.
  self.assertEqual([Person()(pa+'/api/menu/photo?id='+v)[0] for v in (str(i),'x','999')],[404]*3); f=sqlite3.connect(DATA+'/bares/%d/rockola.db'%ia,timeout=15); f.execute('INSERT INTO pos_photos(product,data) VALUES(?,?)',(i,b'\x89PNGfoto')); f.commit(); self.assertEqual(Person()(pa+'/api/menu/photo?id=%d'%i,raw=True)[1],b'\x89PNGfoto'); self.assertEqual(Person()(pb+'/api/menu/photo?id=%d'%j)[0],404); f.execute('UPDATE pos_products SET active=0 WHERE id=?',(i,)); f.commit(); self.assertEqual(Person()(pa+'/api/menu/photo?id=%d'%i)[0],404); f.execute('UPDATE pos_products SET active=1 WHERE id=?',(i,)); f.commit(); f.close()
  # Apagar en el Control Central rige de inmediato y conserva lo pedido; volver a encender lo deja igual. Lo apagado por el negocio no revive al reiniciar.
  put(ia,pay='vencido'); self.assertEqual((on(pa),ask()[0]),(False,409)); r=ok(a(q+'orders')); self.assertTrue(r['blocked']); self.assertEqual((len(r['items']),num(ia)['asked']),(2,2)); put(ia,pay='pagado'); put(ia,authorized=True); self.assertTrue(on(pa)); ok(a(q+'delivery',{'on':False})); stop(); start(); self.assertFalse(on(pa))
 def test_22zzzzzzzz_modulo_domicilios(self):
  # La casilla DOMICILIOS de MÓDULOS: cada negocio por aparte y solo el súper administrador.
  ok=self.ok; stop(); start(); X='/api/super/'; AUTO(False); self.addCleanup(AUTO,True)
  def bar(n):
   r=ok(SU(X+'onboard',{'name':'Bar Mod '+n,'plan':T.P['premium']['id'],'owner_name':'Dueña Mod '+n,'owner_email':'mod%s@c.co'%n})); a=Person(); ok(a('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-mod-2027','invite':True})); ok(a('/api/owner/login',{'login':r['username'],'password':'clave-mod-2027'})); return a,'/bar/'+r['slug'],r['bar']
  bars=[bar(n) for n in ('A','B','C')]; put=lambda i,**v:SU(X+'domicilios_control',{'bar':i,**v}); box=lambda i:next(x for x in state()['bars'] if x['id']==i)['delivery']
  see=lambda z:(box(z[2])['on'],ok(Person()(z[1]+'/api/state'))['delivery'],not ok(z[0](z[1]+'/api/pos/orders'))['off'],not ok(z[0]('/api/owner/state'))['delivery_off'],z[0]('/api/owner/domiciliario',{'key':'mod-%d-%s'%(z[2],time.time_ns()),'address':'Carrera 9 # 1-20'})[0]==200)
  yes,no=(True,)*5,(False,)*5; off=lambda i:next(x for x in state()['bars'] if x['id']==i)['off']; self.assertEqual([see(z) for z in bars],[no]*3); self.assertEqual(put(bars[0][2],authorized=True)[0],409)
  for z in bars: ok(put(z[2],pay='pagado'))
  for k in (0,2): ok(put(bars[k][2],authorized=True))
  self.assertEqual([see(z) for z in bars],[yes,no,yes]); self.assertEqual([off(z[2]) for z in bars],[[]]*3); self.assertNotIn('DOMICILIOS',state()['modules'].values())
  # Apagado, guardar la configuración del bar no estropea nada: al encenderlo vuelve a funcionar.
  a,p,i=bars[0]; ok(put(i,authorized=False)); self.assertEqual([see(z) for z in bars],[no,no,yes]); ok(a(p+'/api/settings',{'delivery':False})); ok(a(p+'/api/pos/delivery',{'on':False})); ok(put(i,authorized=True)); self.assertEqual([see(z) for z in bars],[yes,no,yes])
  # Encendido, el negocio puede pausar y reanudar; un pago atrasado pausa sin desmarcar la casilla.
  ok(a(p+'/api/pos/delivery',{'on':False})); self.assertEqual(see(bars[0])[:3],(True,False,True)); ok(a(p+'/api/pos/delivery',{'on':True})); ok(put(i,pay='vencido')); self.assertEqual((box(i),see(bars[0])[1]),({'on':True,'pay':'vencido','paused':False,'live':False},False)); ok(put(i,pay='pagado'))
  for w in (a,Person()): self.assertEqual(w(X+'domicilios_control',{'bar':bars[1][2],'authorized':True})[0],401)
  stop(); start(); self.assertEqual([see(z) for z in bars],[yes,no,yes])
 def test_22zzzzzzzz_permiso_de_carta(self):
  # PERMITIR VER CARTA y PERMITIR SOLICITAR DOMICILIOS: independientes entre sí y en cada negocio.
  ok=self.ok; stop(); start(); X='/api/super/'; AUTO(False); self.addCleanup(AUTO,True); home={'delivery':{'address':'Calle 1 # 2-30','note':'','phone':''}}
  def bar(n):
   r=ok(SU(X+'onboard',{'name':'Bar Carta '+n,'plan':T.P['premium']['id'],'owner_name':'Dueña Carta '+n,'owner_email':'carta%s@c.co'%n})); a=Person(); ok(a('/api/owner/reset',{'token':r['link'].split('=')[1],'password':'clave-carta-27','invite':True})); ok(a('/api/owner/login',{'login':r['username'],'password':'clave-carta-27'})); p='/bar/'+r['slug']; i=ok(a(p+'/api/pos/product',{'name':'Agua','category':'Bebidas','price':3000,'cost':1000,'stock':90}))['id']; c=Person(); ok(c(p+'/api/access',{'phone':'3005550011','name':'Clara Carta','mesa':'2'})); return a,p,r['bar'],i,c
  A,B=bar('Uno'),bar('Dos'); carta=lambda z,on:ok(SU(X+'carta',{'bar':z[2],'on':on})); dom=lambda z,on:ok(SU(X+'domicilios_control',{'bar':z[2],'authorized':on}))
  def see(z):
   a,p,_,i,c=z; s=ok(c(p+'/api/state')); m=c(p+'/api/menu'); order=lambda **e:c(p+'/api/menu/order',{'items':[{'product':i,'qty':1}],**e})[0]; r=(s['carta'],s['delivery'],m[0],order(),order(**home)); self.assertEqual(a(p+'/api/vista/carta')[0],m[0])
   for o in ok(a(p+'/api/pos/orders'))['items']:
    if o['status']=='pending': ok(a(p+'/api/pos/order',{'id':o['id'],'state':'cancelled'}))
   return r
  for z in (A,B): ok(SU(X+'domicilios_control',{'bar':z[2],'pay':'pagado'}))
  full,table,house,none=(True,True,200,200,200),(True,False,200,200,409),(False,True,200,403,200),(False,False,403,403,409)
  self.assertEqual((see(A),see(B)),(table,table)); dom(A,True); self.assertEqual((see(A),see(B)),(full,table)); carta(A,False); self.assertEqual((see(A),see(B)),(house,table)); dom(A,False); self.assertEqual((see(A),see(B)),(none,table))
  # Lo demás sigue: atención, tanda, POS y productos. Tampoco toca los módulos.
  a,p,i,_,c=A; ok(c(p+'/api/service',{'kind':'servicio'})); self.assertNotEqual(c(p+'/api/repeat',{})[0],403); self.assertEqual(len(ok(a(p+'/api/pos/products'))['items']),1); x=next(x for x in state()['bars'] if x['id']==i); self.assertEqual((x['off'],x['carta'],x['menu']),([],0,False)); self.assertNotIn('link',ok(a(p+'/api/pos/orders')))
  for w in (a,c,Person()): self.assertEqual(w(X+'carta',{'bar':i,'on':True})[0],401)
  self.assertEqual([SU(X+'carta',{'bar':i,'on':1})[0],SU(X+'carta',{'bar':99999,'on':True})[0]],[400,404]); stop(); start(); self.assertEqual((see(A),see(B)),(none,table)); carta(A,True); self.assertEqual(see(A),table)
  # Los permisos mandan aunque «Carta y repetir tanda» esté apagado o el plan no lo tenga; apagar el módulo vuelve a ocultar la carta.
  mod=lambda off:ok(SU(X+'modules',{'bar':i,'off':off})); eff=lambda:(lambda x:(x['menu'],x['delivery']['live']))(next(x for x in state()['bars'] if x['id']==i)); pub=lambda:Person()(p+'/api/carta')[0]
  mod(['orders']); self.assertEqual((see(A),eff(),pub(),c(p+'/api/repeat',{})[0]),(none,(False,False),403,403)); carta(A,True); self.assertEqual((see(A),eff(),pub(),c(p+'/api/repeat',{})[0]),(table,(True,False),200,403)); dom(A,True); self.assertEqual((see(A),eff()),(full,(True,True))); carta(A,False); self.assertEqual((see(A),pub()),(house,403)); mod([]); self.assertEqual(see(A),house); carta(A,True)
  ok(a(p+'/api/pos/delivery',{'on':False})); self.assertEqual(eff(),(True,False)); dom(A,True); self.assertEqual((see(A),eff()),(full,(True,True))); mod(['orders']); self.assertEqual(see(A),house); mod([])
  q=Person()(p+'/api/carta')[1]; self.assertEqual([set(x) for x in q['items']],[{'id','name','category','price','photo','soldout'}]); self.assertEqual(see(B),table)
 def test_22zzzzzzzzz_centro_de_servicios(self):
  # Ninguna herramienta del portal queda por fuera ni repetida: cada una vive en una sola categoría.
  import re; page=self.ok(Person()('/propietarios')); parts=re.split(r'<div class="svcIn" id="svc-(\w+)" hidden>',page.split('<script>\nconst $=')[0]); S=dict(zip(parts[1::2],parts[2::2])); self.assertEqual(list(S),['negocio','carta','pedidos','domicilios','portal','operacion','cuenta'])
  where={'negocio':('brandForm','moreBrand','negocioTiles'),'carta':('cartaTiles',),'pedidos':('pedChips','pedidosTiles'),'domicilios':('domiciliario',),'portal':('seeClient','qr','printQr','copyLink','waLink','saveQr','prevBtn'),'operacion':('tiles',),'cuenta':('plan','payForm','help','payHist','passForm','mailForm')}
  for k,ids in where.items():
   for i in ids: self.assertEqual(([x for x in S if 'id="%s"'%i in S[x]],page.count('id="%s"'%i)),([k],1),i)
  for i in ('payNow','billBox','verify','due','paused','posGo','groups','profileActs','out'): self.assertIn('id="%s"'%i,parts[0])
  import owners
  for k in owners.PERMS: self.assertRegex(page,r"\b%s:\['"%k)
 def test_23_limites_e_inyeccion(self):
  p=Person(); codes=[p('/api/owner/login',{'login':"x' OR 1=1 --",'password':'nada'})[0] for _ in range(12)]; self.assertEqual(codes[0],403); self.assertEqual(codes[-1],429); self.assertIn('demasiados intentos de propietario',[x['kind'] for x in state()['security']])
  self.ok(Person()("/bar/uno'--/api/state"),404); r=urllib.request.Request(BASE+'/api/owner/pay',b'plan=1',{'Content-Type':'application/x-www-form-urlencoded'})
  with self.assertRaises(urllib.error.HTTPError) as e: urllib.request.urlopen(r)
  self.assertEqual(e.exception.code,415)
 def test_24_reinicio_conserva_todo_y_correos(self):
  before=(state()['subs'],[p['reference'] for p in state()['payments']]); stop(); start({'BREVO_API_KEY':'x','MAIL_FROM':'a@b.co'}); after=state(); self.assertEqual((after['subs'],[p['reference'] for p in after['payments']]),before)
  r=self.ok(SU('/api/super/onboard',{'name':'Bar Correo','plan':T.P['basico']['id'],'owner_name':'Dueña Correo','owner_email':'correo@x.co'})); self.assertTrue(r['sent']); self.assertNotIn('link',r); text=MAILS[-1]['textContent']; self.assertEqual(MAILS[-1]['sender']['name'],'NEBULA CLUB'); token=re.search(r'activar=([\w-]+)',text)[1]
  o=Person(); self.ok(o('/api/owner/reset',{'token':token,'password':'clave-correo-1','invite':True})); self.ok(o('/api/owner/login',{'login':'correo@x.co','password':'clave-correo-1'})); self.assertTrue(self.ok(o('/api/owner/state'))['verified'])
if __name__=='__main__': unittest.main(verbosity=2)
