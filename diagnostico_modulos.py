from datetime import date
from hinord.dao.venta_animal_dao import VentaAnimalDAO
from hinord.dao.prevencion_dao import PrevencionDAO
from hinord.dao.dashboard_dao import DashboardDAO
pruebas = [('ventas.listar', lambda: VentaAnimalDAO().listar()), ('ventas.animales_disponibles', lambda: VentaAnimalDAO().animales_disponibles()),
           ('sanidad.listar', lambda: PrevencionDAO().listar()), ('sanidad.pendientes', lambda: PrevencionDAO().pendientes(30)),
           ('sanidad.insumos', lambda: PrevencionDAO().insumos_disponibles()), ('dashboard.panel', lambda: DashboardDAO().panel(date(2000, 1, 1), date.today()))]
for nombre, f in pruebas:
    try:
        r = f()
        print('OK ', nombre, len(r))
    except Exception as e:
        print('ERR', nombre, '->', repr(e.__cause__ or e))
