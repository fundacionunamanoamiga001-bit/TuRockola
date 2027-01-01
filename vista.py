"""VER MI NEGOCIO COMO CLIENTE: la misma página pública, abierta por el dueño del bar para probarla.
Lee la carta real y revisa el pedido con las reglas de siempre, pero aquí NADA escribe: ni pedidos, ni clientes, ni inventario."""
import multibar, pos, servicio
from pos import Stop

TAG='<script src="/nebula/vista.js?v=2"></script>'
def page(raw): return raw.replace(b'</head>',TAG.encode()+b'</head>',1)   # va antes que cualquier otra cosa de la página: desde ahí nada se envía
def open_menu():
 off=multibar.module_off(multibar.get(multibar.current_id()),'/api/menu')
 if off: raise Stop('Este módulo no está habilitado en este bar: %s.'%off.lower(),403)
def menu(c,credits): open_menu(); servicio.menu_needed(c); return {'items':pos.menu(c),**servicio.terms(c),'credits':credits}
def check(c,d):
 """Lo mismo que revisa un pedido real, sin crearlo."""
 open_menu(); items=d.get('items'); delivery=d.get('delivery') if isinstance(d.get('delivery'),dict) else None; out=[]; cost=0
 if not isinstance(items,list) or not 1<=len(items)<=30: raise Stop('Elige al menos un producto.')
 if delivery is not None:
  if not servicio.delivers(c): raise Stop('Este bar no está recibiendo domicilios ahora.',409)
  servicio.address_of(delivery); cost=servicio.extras(c,delivery)[0]
 elif not servicio.menu_open(): raise Stop(servicio.NO_MENU,403)
 elif not pos.words(d.get('mesa'),24): raise Stop('Primero indica tu número de mesa.')
 for x in items:
  if not isinstance(x,dict): raise Stop('Producto no válido.')
  p=pos.product(c,x.get('product')); qty=pos.number(x.get('qty'),'Cantidad',1,99)
  if p['soldout'] or (p['track'] and p['stock']<qty): raise Stop('%s está agotado o no alcanza.'%p['name'],409)
  out.append({'name':p['name'],'qty':qty,'price':p['price']})
 return {'ok':True,'items':out,'fee':cost,'total':sum(x['qty']*x['price'] for x in out)+cost}
