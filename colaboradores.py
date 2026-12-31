"""COLABORADORES del Control Central: todas las personas de NEBULA por área de trabajo. Solo consulta: no guarda nada propio ni cambia cuentas.
Sale de las mismas cuentas de siempre (cuentas.every) y de las solicitudes que esperan aprobación."""
import sqlite3
import cuentas, inscripciones, multibar
from multibar import Stop

AREAS=(('propietarios','Propietarios'),('administradores','Administradores'),('vendedores','Vendedores'),('meseros','Meseros'),('mensajeros','Mensajeros'),('otros','Otros roles'))
KIND={'propietario':('propietarios','Propietario'),'administrador':('administradores','Administrador del bar'),'admin':('administradores','Administrador principal'),'vendedor':('vendedores','Vendedor comercial de NEBULA'),'super':('otros','Súper administrador')}
ROLE={'administrador':('administradores','Administrador del POS'),'cajero':('vendedores','Cajero'),'mesero':('meseros','Mesero'),cuentas.COURIER:('mensajeros','Mensajero'),'atencion':('otros','Personal de atención')}
def area(kind,role=''): return ROLE.get(role,('otros','Empleado')) if kind=='empleado' else ROLE[cuentas.COURIER] if kind==cuentas.COURIER else KIND.get(kind,('otros','Otro'))
def listing():
 book,found=cuentas.sync(); bars={b['id']:b for b in multibar.all_bars()}; pics=set(); out=[]
 with multibar.platform() as c:
  pics|={(r['kind'],0,r['ref']) for r in c.execute('SELECT kind,ref FROM profile_photos')}
  asks=[dict(r) for r in c.execute("SELECT id,names,surnames,phone,email,username,asked,bar_id,created FROM inscripciones WHERE status='pendiente' ORDER BY id")]
 for i in bars:
  try:
   with cuentas.bar_db(i) as c: pics|={('empleado',i,r['ref']) for r in c.execute("SELECT ref FROM profile_photos WHERE kind='empleado'")}
  except sqlite3.Error: pass
 name=lambda i:(bars.get(i) or {}).get('name','')
 for a in found:
  where,job=area(a['kind'],a['role']); r=book[cuentas.key(a)]
  out.append({'key':'%s-%d-%d'%cuentas.key(a),'area':where,'job':job,'name':a['name'] or 'Sin nombre','phone':a['phone'],'email':a['email'],'username':a['username'],'bar_id':a['bar_id'],'bar':name(a['bar_id']),'created':a['created'],'last_login':max(a['last_login'],r['last_login']),'status':'activo' if a['active'] else 'inactivo','photo':(a['kind'],a['bar_id'] if a['kind']=='empleado' else 0,str(a['ref'])) in pics,'account':{'kind':a['kind'],'bar':a['bar_id'],'ref':a['ref']},'from':''})
 # Quien espera aprobación todavía no tiene cuenta: se muestra como pendiente, con lo que pidió.
 wait=[{'key':'r%d'%q['id'],'kind':q['kind'],'role':q['role'],'name':q['name'],'phone':q['phone'],'email':q['email'],'username':'','bar_id':q['bar_id'],'bar':name(q['bar_id']) or q['bar_text'],'created':q['created'],'from':'usuarios'} for q in cuentas.requests()]
 wait+=[{'key':'i%d'%q['id'],'kind':q['asked'],'role':'','name':q['names']+' '+q['surnames'],'phone':q['phone'],'email':q['email'],'username':q['username'],'bar_id':q['bar_id'],'bar':name(q['bar_id']),'created':q['created'],'from':'inscripciones'} for q in asks]
 for q in wait: where,job=area(q.pop('kind'),q.pop('role')); out.append({**q,'area':where,'job':job,'last_login':0,'status':'pendiente','photo':False,'account':None})
 return {'areas':[{'key':k,'name':n} for k,n in AREAS],'items':sorted(out,key=lambda x:multibar.slugify(x['name']))}
def picture(kind,bar_id,ref):
 """Foto de perfil de una cuenta, tal como está guardada."""
 if kind not in cuentas.KINDS or kind=='empleado' and not multibar.get(bar_id): raise Stop('Sin foto.',404)
 with cuentas.photo_db(kind,bar_id) as c: r=c.execute('SELECT data FROM profile_photos WHERE kind=? AND ref=?',(kind,str(ref))).fetchone()
 if not r: raise Stop('Sin foto.',404)
 return bytes(r['data'])
