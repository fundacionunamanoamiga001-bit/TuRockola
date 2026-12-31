"""Edición total desde el Control Central: una sola ficha con los datos de la persona, su acceso, sus permisos, su establecimiento y los ajustes.
No crea ni borra nada: cambia los campos en su sitio. Todo se revisa antes de guardar y cada cambio queda en «cambios» con el valor anterior y el nuevo.
Las contraseñas, los códigos y las imágenes nunca se escriben en ese registro."""
import json, re, time
import cuentas, multibar, owners, perfiles, radio
from multibar import Stop, clean

SELLER={'activo':'Activo','suspendido':'Suspendido','inactivo':'Desactivado'}
YES=lambda v:'Sí' if v else 'No'
# Ajustes de cada bar: clave en su base, etiqueta, tipo, opciones o largo. Son los mismos que usa el panel del bar.
CONFIG=(('room','Nombre en la pantalla de los clientes','text',60),('pos_name','Nombre en recibos y punto de venta','text',60),('pos_nit','NIT o cédula para los recibos','text',30),
 ('tv_mode','Pantalla de TV','select',{'logo':'Video y franja con el logo','limpia':'Video y franja sin logo','franja':'Video y franja con el logo (igual a la primera)'}),('tv_info','Mostrar en la TV el nombre, el WhatsApp y la dirección','bool',0),
 ('autodj','Música automática cuando nadie pide','bool',0),('auto_genre','Género de la música automática','select',{'':'Sin elegir',**radio.NAMES}),('show_next','Avisar en la TV qué canción sigue','bool',0),('cost','Créditos que cuesta cada canción','int',100),
 ('domicilios','Recibir pedidos a domicilio','bool',0),('chat_on','Chat de solos y solas','bool',0),('pq_on','Parqués','bool',0),('party','Juegos de la fiesta','bool',0),('wheel_title','Título de la ruleta','text',40))

def setup():
 with multibar.platform() as c: fresh=not c.execute("SELECT 1 FROM sqlite_master WHERE name='cambios'").fetchone()
 if fresh: cuentas.safe_copy()   # copia de todas las bases antes de estrenar la edición total
 with multibar.platform() as c:
  c.executescript("""CREATE TABLE IF NOT EXISTS cambios(id INTEGER PRIMARY KEY AUTOINCREMENT,actor TEXT NOT NULL,ip TEXT NOT NULL DEFAULT '',account TEXT NOT NULL,kind TEXT NOT NULL,bar_id INTEGER NOT NULL,ref INTEGER NOT NULL,field TEXT NOT NULL,before TEXT NOT NULL DEFAULT '',after TEXT NOT NULL DEFAULT '',created INTEGER NOT NULL);
  CREATE INDEX IF NOT EXISTS cambios_cuenta ON cambios(kind,bar_id,ref);""")
  if 'demo' not in [r['name'] for r in c.execute('PRAGMA table_info(usuarios)')]: c.execute('ALTER TABLE usuarios ADD COLUMN demo INTEGER NOT NULL DEFAULT 0')

def record(c,ip,who,rows):
 """rows: (campo, antes, después). Quien llama nunca manda contraseñas, códigos ni imágenes."""
 kind,bar_id,ref,account=who; me=multibar.main_account('super'); now=int(time.time())
 c.executemany('INSERT INTO cambios(actor,ip,account,kind,bar_id,ref,field,before,after,created) VALUES(?,?,?,?,?,?,?,?,?,?)',[((me['email'] or me['username'])[:80],str(ip)[:60],account[:80],kind,bar_id,ref,f[:80],str(a)[:300],str(b)[:300],now) for f,a,b in rows])
def recent(kind=None,bar_id=0,ref=0,most=80):
 with multibar.platform() as c:
  q='SELECT x.actor,x.ip,x.account,x.field,x.before,x.after,x.created,b.name AS bar FROM cambios x LEFT JOIN bars b ON b.id=x.bar_id %s ORDER BY x.id DESC LIMIT ?'
  return [dict(r) for r in (c.execute(q%'WHERE x.kind=? AND x.bar_id=? AND x.ref=?',(kind,bar_id,ref,most)) if kind else c.execute(q%'',(most,)))]
ACTS={'usuario_clave':'Contraseña','usuario_forzar':'Cambio obligatorio de contraseña','usuario_sesiones':'Sesiones','usuario_estado':'Estado de la cuenta','usuario_desbloquear':'Bloqueo','usuario_mover':'Tipo de usuario y establecimiento','usuario_eliminar':'Cuenta','usuario_editar':'Datos de la cuenta','usuario_crear':'Cuenta'}
def acted(action,d,out,before,ip):
 """Deja también en el registro las acciones con botón propio (contraseña, estado, bloqueo, cambio de bar…)."""
 if action not in ACTS: return
 name=lambda k,b,r:cuentas.type_of(k,r)+(' · '+multibar.get(b)['name'] if b and multibar.get(b) else '')
 who=before and (before['kind'],before['bar_id'],before['ref'],before['email'] or before['username'])
 a,b={'usuario_clave':('','Restablecida'+(' · debe cambiarla al entrar' if d.get('force') is not False else '')),'usuario_forzar':(YES(d.get('on') is not True),YES(d.get('on') is True)),'usuario_sesiones':('','Cerradas'),'usuario_desbloquear':('','Desbloqueada'),
  'usuario_estado':(YES(before and before['active']).replace('Sí','Activa').replace('No','Desactivada'),'Activa' if d.get('active') is True else 'Desactivada'),'usuario_eliminar':(before and before['name'],'Eliminada'),'usuario_crear':('','Creada')}.get(action,('',''))
 if action=='usuario_mover': who=(out['kind'],out['bar'],out['ref'],who[3]); a,b=name(before['kind'],before['bar_id'],before['role']),name(out['kind'],out['bar'],out['role'])
 if action=='usuario_crear': who=(out['kind'],out['bar'],out['ref'],str(d.get('email') or ''))
 if action=='usuario_editar':
  now=cuentas.get(before['kind'],before['bar_id'],before['ref']); rows=[(t,before[k],now[k]) for k,t in (('name','Nombre'),('email','Correo electrónico'),('phone','Teléfono'),('role','Rol')) if before[k]!=now[k]]
  if before['perms']!=now['perms']: rows.append(('Permisos',perm_names(before['kind'],before['perms']),perm_names(before['kind'],now['perms'])))
 else: rows=[(ACTS[action],a,b)]
 with multibar.platform() as c: record(c,ip,who,rows)
def perm_names(kind,perms):
 import pos
 names=owners.PERMS if kind=='propietario' else pos.PERMS; return ', '.join(names[p] for p in perms if p in names) or 'Ninguno'

# ---------- la ficha ----------
def label_of(a): return a['email'] or a['username']
def person_fields(kind,r):
 shown={**r,'full_name':r.get('full_name') or r['name']} if kind=='empleado' else r
 out=[{'k':k,'label':label,'type':t,'max':m,'value':shown.get(k) or ''} for k,label,t,m in perfiles.FIELDS[kind] if k not in ('email','username')]
 if kind=='empleado': out.insert(1,{'k':'sign','label':'Nombre con el que firma las ventas','type':'text','max':40,'value':r['name'],'help':'Las ventas ya hechas conservan la firma que tenían.'})
 return out
def bar_part(bar_id):
 b=multibar.get(bar_id); v=perfiles.bar_view(bar_id)
 with cuentas.bar_db(bar_id) as c: s={r['key']:r['value'] for r in c.execute('SELECT key,value FROM settings')}
 return {'id':b['id'],'name':b['name'],'slug':b['slug'],'status':b['status'],'created':b['created'],'fields':v['fields'],'photo':v['photo'],'logo':v['logo'],'own_logo':bool(b['logo']),'color1':b['color1'],'color2':b['color2'],
  'config':[{'k':k,'label':t,'type':kind,'max':x if type(x) is int else 0,'options':x if isinstance(x,dict) else {},'value':s.get(k,'')=='1' if kind=='bool' else int(s.get(k) or 0) if kind=='int' else s.get(k,'')} for k,t,kind,x in CONFIG],
  'modules':multibar.MODULES,'off':multibar.switched_off(b),'plan_off':multibar.plan_off(bar_id),'log':recent('bar',bar_id,0,40)}
def sheet(kind,bar_id,ref):
 if kind=='bar':
  if not multibar.get(bar_id): raise Stop('Establecimiento no encontrado.',404)
  return {'account':None,'bar':bar_part(bar_id)}
 a=cuentas.get(kind,bar_id,ref)
 with cuentas.photo_db(kind,a['bar_id']) as c: r=perfiles.row(c,kind,ref); pic=perfiles.photo(c,kind,ref)
 code=0
 if kind=='super':
  with multibar.platform() as c: x=c.execute('SELECT created FROM super_recovery').fetchone(); code=x['created'] if x else 0
 return {'account':{'kind':kind,'bar_id':bar_id,'ref':ref,'id':a['row']['id'],'type':cuentas.type_of(kind,a['role']),'name':a['name'],'email':a['email'],'username':a['username'],'role':a['role'],'perms':a['perms'],'active':a['active'],'status':r.get('status',''),'fixed':kind in cuentas.MAIN,'demo':bool(a['row']['demo'])},
  'person':person_fields(kind,r),'photo':pic,'recovery':code,'log':recent(kind,bar_id,ref,40),'bar':bar_part(a['bar_id']) if a['bar_id'] else None}

# ---------- guardar ----------
SENSITIVE={'email':'el correo de ingreso','username':'el usuario','role':'el rol','perms':'los permisos','status':'el estado','off':'los módulos del bar'}
def sensitive(d):
 """Lo que exige escribir otra vez la contraseña del súper administrador."""
 if d.get('kind')=='super': return True
 return any(k in (d.get('access') or {}) for k in ('email','username')) or bool(d.get('role')) or 'off' in (d.get('config') or {})
def part(d,k):
 v=d.get(k)
 if v is None: return {}
 if not isinstance(v,dict): raise Stop('Solicitud no válida.')
 return dict(v)
def config_of(d,now):
 """Revisa los ajustes que llegaron. Devuelve {clave: texto para guardar} y las líneas del registro."""
 out={}; rows=[]
 for k,label,kind,x in CONFIG:
  if k not in d: continue
  v=d[k]
  if kind=='bool':
   if type(v) is not bool: raise Stop('Solicitud no válida.')
   new='1' if v else '0'; show=lambda s:YES(s=='1')
  elif kind=='int':
   if type(v) is not int or not 0<=v<=x: raise Stop('%s: escribe un número entre 0 y %d.'%(label,x))
   new=str(v); show=str
  elif kind=='select':
   if v not in x: raise Stop('%s: opción no válida.'%label)
   new=v; show=lambda s,x=x:x.get(s,s)
  else:
   new=clean(v,x); show=str
   if k in ('room','pos_name','wheel_title') and len(new)<3: raise Stop('%s: escribe al menos 3 letras.'%label)
  if new!=now.get(k,''): out[k]=new; rows.append((label,show(now.get(k,'')),show(new)))
 return out,rows
def save(d,ip=''):
 """Todo o nada: primero se revisa cada parte y después se escribe. La contraseña del súper ya se comprobó si hacía falta."""
 import pos
 kind=str(d.get('kind')); number=cuentas.number; bar_id,ref=number(d.get('bar')),number(d.get('ref'))
 person,access,role,bar,config=(part(d,k) for k in ('person','access','role','establishment','config')); a=None
 if kind=='bar':
  if not multibar.get(bar_id): raise Stop('Establecimiento no encontrado.',404)
  if person or access or role or 'demo' in d: raise Stop('Solicitud no válida.')
 else: a=cuentas.get(kind,bar_id,ref); bar_id=a['bar_id']
 if not bar_id and (bar or config): raise Stop('Esta cuenta no tiene un establecimiento.')
 rows=[]; bar_rows=[]; mine=set(k for k,*_ in perfiles.FIELDS[kind]) if a else set()
 # 1. Persona y acceso
 data={k:v for k,v in person.items() if k in mine-{'email','username'} or k=='photo'}; data.update({k:v for k,v in access.items() if k in ('email','username')})
 if 'email' in data: data['email']=cuentas.required(data['email'])
 if a and kind=='super' and 'username' in data and any(x['username']==perfiles.user_of(data['username']) for x in cuentas.every() if x['kind']!='super'): raise Stop('Ese usuario ya está en uso.',409)
 sign=None
 if kind=='empleado' and 'sign' in person:
  sign=clean(person['sign'],40)
  if len(sign)<2 or sign.lower() in ('administrador','sistema'): raise Stop('Escribe otro nombre para firmar las ventas.')
 # 2. Rol, permisos y estado: solo lo que existe para ese tipo de cuenta. Las principales no se pueden cambiar.
 change={}
 if role:
  if kind in cuentas.MAIN: raise Stop('Los permisos y el estado de la cuenta principal no se cambian.',409)
  if 'role' in role:
   if kind!='empleado' or role['role'] not in pos.ROLES: raise Stop('Rol no válido.')
   change['role']=role['role']
  if 'perms' in role:
   names=owners.PERMS if kind=='propietario' else pos.PERMS if kind=='empleado' else {}
   if not names or not isinstance(role['perms'],list) or any(p not in names for p in role['perms']): raise Stop('Permisos no válidos.')
   change['perms']=[p for p in names if p in role['perms']]
  if 'status' in role:
   if role['status'] not in (SELLER if kind=='vendedor' else ('activo','inactivo')): raise Stop('Estado no válido.')
   change['status']=role['status']
 # 3. Establecimiento y ajustes
 old=multibar.get(bar_id) if bar_id else None; keys=[k for k,*_ in perfiles.BAR]; new={}; pic=None; off=None; values={}
 if bar:
  new=multibar.fields({k:bar[k] for k in keys+['color1','color2'] if k in bar}|({'logo':bar['logo']} if bar.get('logo') else {}),old)
  for k in ('phone','phone2'):
   if k in bar: new[k]=perfiles.phone_of(bar[k])
  if bar.get('email'): new['email']=owners.email_of(bar['email'])
  pic=perfiles.picture(bar.get('photo'),160000); new={k:v for k,v in new.items() if v!=(bytes(old[k]) if k=='logo' and old[k] else old[k])}
  names={**{k:label for k,label,*_ in perfiles.BAR},'color1':'Color 1','color2':'Color 2'}
  bar_rows+=[('Logo','(imagen anterior)' if old['logo'] else 'Sin logo','(imagen nueva)') if k=='logo' else (names[k],old[k],v) for k,v in new.items()]
  if pic is not None: bar_rows.append(('Foto del bar','(imagen anterior)','(imagen nueva)' if pic else 'Sin foto'))
 if 'off' in config:
  if not isinstance(config['off'],list) or any(m not in multibar.MODULES for m in config['off']): raise Stop('Módulos no válidos.')
  was=multibar.switched_off(old); off=[m for m in multibar.MODULES if m in config['off']]
  if off!=was: bar_rows.append(('Módulos apagados',', '.join(multibar.MODULES[m] for m in was) or 'Ninguno',', '.join(multibar.MODULES[m] for m in off) or 'Ninguno'))
  else: off=None
 with cuentas.photo_db('empleado' if kind=='empleado' or config else 'x',bar_id) as inner, multibar.platform() as c:
  c.execute('BEGIN IMMEDIATE')
  if kind=='empleado' or config: inner.execute('BEGIN IMMEDIATE')
  mydb=inner if kind=='empleado' else c
  if config:
   now={r['key']:r['value'] for r in inner.execute('SELECT key,value FROM settings')}; values,more=config_of(config,now); bar_rows+=more
   for k,v in values.items(): inner.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(k,v))
  if a:
   before=dict(perfiles.row(mydb,kind,ref)); before['full_name']=before.get('full_name') or before['name']
   if data: perfiles.save(mydb,kind,ref,data,own=False)
   after=dict(perfiles.row(mydb,kind,ref)) if kind not in cuentas.MAIN else {**before,**{k:perfiles.read(kind,data,before).get(k,before[k]) for k in mine}}
   rows+=[(label,before[k],after[k] or before[k] if k=='full_name' else after[k]) for k,label,*_ in perfiles.FIELDS[kind] if k in data and before[k]!=after[k]]
   if data.get('photo') is not None: rows.append(('Fotografía de perfil','(imagen anterior)','(imagen nueva)' if data['photo'] else 'Sin foto'))
   if sign and sign!=before['name']:
    if any(x['name'].lower()==sign.lower() for x in inner.execute('SELECT name FROM pos_users WHERE id!=?',(ref,))): raise Stop('Ya hay alguien que firma con ese nombre en ese bar.',409)
    inner.execute('UPDATE pos_users SET name=? WHERE id=?',(sign,ref)); rows.append(('Nombre con el que firma',before['name'],sign))
   table=perfiles.TABLE.get(kind)
   if 'role' in change and change['role']!=a['role']: mydb.execute('UPDATE pos_users SET role=? WHERE id=?',(change['role'],ref)); rows.append(('Rol',a['role'],change['role']))
   if 'perms' in change and set(change['perms'])!=set(a['perms']):
    mydb.execute('UPDATE %s SET perms=? WHERE id=?'%table,(json.dumps(change['perms']) if kind=='empleado' else ','.join(change['perms']),ref)); rows.append(('Permisos',perm_names(kind,a['perms']),perm_names(kind,change['perms'])))
   was=before.get('status') if kind=='vendedor' else 'activo' if a['active'] else 'inactivo'
   if 'status' in change and change['status']!=was:
    mydb.execute('UPDATE %s SET %s=? WHERE id=?'%(table,'status' if kind=='vendedor' else 'active'),(change['status'] if kind=='vendedor' else 1 if change['status']=='activo' else 0,ref)); rows.append(('Estado de la cuenta',SELLER[was],SELLER[change['status']]))
   else: change.pop('status',None)
   if 'demo' in d and bool(d['demo'])!=bool(a['row']['demo']): c.execute('UPDATE usuarios SET demo=? WHERE id=?',(1 if d['demo'] is True else 0,a['row']['id'])); rows.append(('Cuenta de demostración',YES(a['row']['demo']),YES(d['demo'] is True)))
  if new: c.execute('UPDATE bars SET %s WHERE id=?'%','.join(k+'=?' for k in new),list(new.values())+[bar_id])
  if pic is not None: perfiles.set_photo(c,'bar',bar_id,pic)
  if off is not None: c.execute('UPDATE bars SET off=? WHERE id=?',(','.join(off),bar_id))
  if rows:
   record(c,ip,(kind,bar_id,ref,data.get('email') or label_of(a)),rows); multibar.audit(c,bar_id,'Editó la información de una cuenta','%s · %s'%(data.get('email') or label_of(a),', '.join(r[0] for r in rows)))
   if kind=='super' and {'email','username'}&set(data): multibar.security(c,'cambió el acceso del superadministrador',', '.join(k for k in ('email','username') if k in data),ip)
  if bar_rows: record(c,ip,('bar',bar_id,0,new.get('name') or old['name']),bar_rows); multibar.audit(c,bar_id,'Editó el establecimiento',', '.join(r[0] for r in bar_rows))
 if new.get('name'): multibar.renamed(bar_id,old['name'],new['name'],skip=values)
 if a:
  if change.get('status') in ('inactivo','suspendido'): cuentas.revoke(a)
  elif change.get('status'): cuentas.unlock(a)
  cuentas.sync()
  if data.get('email') and data['email']!=a['email']: cuentas.unlock(a)
 if {'autodj','auto_genre'}&set(values): radio.wake.set()
 return {'ok':True,'changed':[r[0] for r in rows+bar_rows]}
