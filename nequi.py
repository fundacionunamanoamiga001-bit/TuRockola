"""Conector con la API oficial de Nequi (pagos con notificación push, versión 2).
Documentación: https://developer.nequi.com.co/documentacion/pagos-notificaciones-push
Aquí solo se habla con Nequi. Qué se cobra y cuándo se renueva lo decide billing.py.

Pruebas y certificación, siempre en el ambiente de pruebas:
  python3 nequi.py enviar 3001234567 1000 | estado ID | cancelar 3001234567 ID | revertir 3001234567 1000 MENSAJE"""
import base64, json, os, re, secrets, socket, ssl, string, sys, threading, time, urllib.error, urllib.request

env=lambda k:os.environ.get(k,'').strip()
CLIENT_ID=env('NEQUI_CLIENT_ID'); CLIENT_SECRET=env('NEQUI_CLIENT_SECRET'); API_KEY=env('NEQUI_API_KEY')
CODE=env('NEQUI_COMMERCE_CODE'); HOOK=env('NEQUI_WEBHOOK_SECRET'); ENV=env('NEQUI_ENV').lower() or 'pruebas'
SANDBOX=ENV!='produccion'
TEST_BARS={int(x) for x in re.findall(r'\d+',env('NEQUI_TEST_BARS'))}
API=(env('NEQUI_API_URL') or ('https://api.sandbox.nequi.com' if SANDBOX else 'https://api.nequi.com')).rstrip('/')
AUTH=(env('NEQUI_AUTH_URL') or ('https://oauth.sandbox.nequi.com/oauth2/token' if SANDBOX else 'https://oauth.nequi.com/oauth2/token')).rstrip('/')
METHOD='Nequi pruebas' if SANDBOX else 'Nequi'   # así un pago de prueba nunca suma como dinero recaudado
EXPIRES=45*60   # la solicitud vence en la app de Nequi a los 45 minutos

NEED=(('NEQUI_CLIENT_ID',CLIENT_ID,'Client ID que entrega Nequi'),('NEQUI_CLIENT_SECRET',CLIENT_SECRET,'Client Secret que entrega Nequi'),
 ('NEQUI_API_KEY',API_KEY,'API Key que entrega Nequi'),('NEQUI_COMMERCE_CODE',CODE,'código del comercio que asigna Nequi'))
def missing():
 """Qué falta configurar. Solo nombres: nunca valores."""
 out=[{'name':k,'what':t} for k,v,t in NEED if not v]
 if ENV not in ('pruebas','produccion'): out.append({'name':'NEQUI_ENV','what':'debe ser «pruebas» o «produccion»'})
 return out
def ready(): return not missing()
def open_for(bar_id): return ready() and (not SANDBOX or bar_id in TEST_BARS)   # en pruebas nadie más renueva gratis
def hook_ready(): return len(HOOK)>=24

class Refused(Exception):
 """Nequi (o la conexión) dejó claro que la operación NO se hizo."""
 def __init__(self,code,text=''): super().__init__(text or code); self.code=str(code)
class Unknown(Exception):
 """No se sabe si la operación se hizo: tiempo agotado, error 5xx o respuesta ilegible."""

_token={'value':'','until':0}; _lock=threading.Lock()
def token(fresh=False):
 with _lock:
  if not fresh and _token['value'] and time.time()<_token['until']: return _token['value']
  basic=base64.b64encode((CLIENT_ID+':'+CLIENT_SECRET).encode()).decode()
  req=urllib.request.Request(AUTH+'?grant_type=client_credentials',b'',{'Authorization':'Basic '+basic,'Content-Type':'application/x-www-form-urlencoded','Accept':'application/json'})
  try:
   with urllib.request.urlopen(req,timeout=10) as r: d=json.load(r)
   _token.update(value=str(d['access_token']),until=time.time()+max(30,int(d.get('expires_in',600))-120))
  except urllib.error.HTTPError as e: raise Refused('token','Nequi no aceptó las credenciales (%d)'%e.code)
  except Exception as e: raise Refused('conexion','No hubo conexión con Nequi (%s)'%type(e).__name__)   # sin token no se envió nada
  return _token['value']

def message_id(): return ''.join(secrets.choice(string.digits) for _ in range(10))
def message(service,operation,version,body,mid):
 now=time.time(); stamp=time.strftime('%Y-%m-%dT%H:%M:%S',time.gmtime(now))+'.%03dZ'%(now%1*1000)
 return {'RequestMessage':{'RequestHeader':{'Channel':'PNP04-C001','RequestDate':stamp,'MessageID':mid,'ClientID':'NEBULACLUB','Destination':{'ServiceName':service,'ServiceOperation':operation,'ServiceRegion':'C001','ServiceVersion':version}},'RequestBody':{'any':body}}}
def call(path,service,operation,body,version='1.0.0',mid=None):
 """Devuelve (código de Nequi, contenido). Un código distinto de '0' es una respuesta de negocio, no un error de red."""
 raw=json.dumps(message(service,operation,version,body,mid or message_id())).encode()
 for attempt in (0,1):
  req=urllib.request.Request(API+path,raw,{'Content-Type':'application/json','Accept':'application/json','x-api-key':API_KEY,'Authorization':'Bearer '+token(fresh=attempt==1)})
  try:
   with urllib.request.urlopen(req,timeout=20) as r: d=json.load(r)
   break
  except urllib.error.HTTPError as e:
   if e.code==401 and not attempt: continue   # el token venció antes de tiempo
   if e.code in (400,401,403,404): raise Refused(e.code,'Nequi rechazó la solicitud (%d)'%e.code)
   raise Unknown('HTTP %d'%e.code)
  except urllib.error.URLError as e:
   if isinstance(e.reason,(ConnectionRefusedError,socket.gaierror,ssl.SSLCertVerificationError)): raise Refused('conexion','No hubo conexión con Nequi')
   raise Unknown(type(e.reason).__name__)
  except Exception as e: raise Unknown(type(e).__name__)
 try: m=d['ResponseMessage']; code=str(m['ResponseHeader']['Status']['StatusCode']); inside=((m.get('ResponseBody') or {}).get('any') or {})
 except (KeyError,TypeError,AttributeError): raise Unknown('respuesta sin estado')
 return code,inside if isinstance(inside,dict) else {}

def push(phone,amount,mid,reference,detail='',plan=''):
 """Envía el cobro al celular. Devuelve el identificador de la transacción en Nequi."""
 code,d=call('/payments/v2/-services-paymentservice-unregisteredpayment','PaymentsService','unregisteredPayment',
  {'unregisteredPaymentRQ':{'phoneNumber':phone,'code':CODE,'value':str(amount),'reference1':reference,'reference2':detail,'reference3':plan}},'1.2.0',mid)
 if code!='0': raise Refused(code)
 tx=str((d.get('unregisteredPaymentRS') or {}).get('transactionId') or '')
 if not re.fullmatch(r'[A-Za-z0-9_-]{5,80}',tx): raise Unknown('sin identificador')
 return tx
STATUS={'33':'PENDING','35':'APPROVED','10-455':'DECLINED','10-454':'EXPIRED','71':'ERROR'}
def pesos(v):
 """'1000' o '1000.00' -> 1000. Cualquier otra cosa -> -1, que nunca coincide con un cobro."""
 m=re.fullmatch(r'(\d{1,12})(?:[.,]0{1,2})?',str(v).strip()); return int(m[1]) if m else -1
def status(tx):
 """Estado real según Nequi: (estado, valor). Solo es APPROVED si Nequi respondió bien y dijo 35."""
 code,d=call('/payments/v2/-services-paymentservice-getstatuspayment','PaymentsService','getStatusPayment',{'getStatusPaymentRQ':{'codeQR':tx}})
 body=d.get('getStatusPaymentRS') or {}; said=str(body.get('status','')) if code=='0' else code
 found=STATUS.get(said)
 if not found or (code!='0' and found in ('APPROVED','PENDING')): raise Unknown('estado '+said[:20])
 return found,pesos(body.get('value',''))
def cancel(phone,tx):
 code,_=call('/payments/v2/-services-paymentservice-cancelunregisteredpayment','PaymentsService','cancelUnregisteredPayment',{'cancelUnregisteredPaymentRQ':{'code':CODE,'phoneNumber':phone,'transactionId':tx}})
 if code!='0': raise Refused(code)
def reverse(phone,amount,mid):
 """Devuelve el dinero de un envío que quedó sin respuesta. Nequi solo lo permite el mismo día."""
 code,_=call('/payments/v2/-services-reverseservices-reversetransaction','ReverseServices','reverseTransaction',{'reversionRQ':{'phoneNumber':phone,'value':str(amount),'code':CODE,'messageId':mid,'type':'payment'}})
 if code!='0': raise Refused(code)

if __name__=='__main__':
 if not SANDBOX: sys.exit('Solo funciona con NEQUI_ENV=pruebas.')
 if missing(): sys.exit('Falta configurar: '+', '.join(x['name'] for x in missing()))
 a=sys.argv[1:]; original=urllib.request.urlopen; mid=message_id()
 class Shown:
  """Deja ver petición y respuesta para las evidencias de certificación. Sin claves ni token."""
  def __init__(self,raw): self.raw=raw
  def __enter__(self): return self
  def __exit__(self,*x): pass
  def read(self,*x): return self.raw
 def spy(req,timeout=20):
  with original(req,timeout=timeout) as r: raw=r.read()
  if req.full_url.startswith(API): print('PETICIÓN',req.full_url,'\n'+json.dumps(json.loads(req.data),indent=1),'\nRESPUESTA\n'+raw.decode('utf8','replace'))
  return Shown(raw)
 urllib.request.urlopen=spy
 try:
  if a[:1]==['enviar'] and len(a)==3: print('ID:',push(a[1],int(a[2]),mid,'PRUEBA-'+mid,'Prueba NEBULA CLUB'),'· MENSAJE:',mid)
  elif a[:1]==['estado'] and len(a)==2: print(status(a[1]))
  elif a[:1]==['cancelar'] and len(a)==3: cancel(a[1],a[2]); print('Cancelado')
  elif a[:1]==['revertir'] and len(a)==4: reverse(a[1],int(a[2]),a[3]); print('Revertido')
  else: print(__doc__)
 except (Refused,Unknown) as e: print(type(e).__name__,getattr(e,'code',''),e)
