"""Orden visual de los botones del panel del bar y de los del portal del propietario (cada pantalla, su orden). Cada cuenta tiene el suyo: mover los botones de una no cambia los de otra.
Solo se guarda la lista de nombres en su orden, en la tabla de ajustes del bar que ya existe. No toca permisos, módulos ni funciones."""
import json

def key(admin,owner,portal=False):
 if portal: return 'botones:portal:%d'%owner['id'] if owner else ''
 return 'botones:admin' if admin else 'botones:propietario:%d'%owner['id'] if owner else ''
def read(c,who):
 r=c.execute('SELECT value FROM settings WHERE key=?',(who,)).fetchone()
 try: v=json.loads(r[0]) if r else []
 except ValueError: v=[]
 return v if isinstance(v,list) else []
def save(c,who,order):
 """Devuelve False si la lista no sirve. Una lista vacía vuelve al orden original."""
 if not isinstance(order,list) or len(order)>60 or not all(isinstance(x,str) and 0<len(x)<=80 for x in order) or len(set(order))!=len(order): return False
 if order: c.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(who,json.dumps(order,ensure_ascii=False)))
 else: c.execute('DELETE FROM settings WHERE key=?',(who,))
 return True
