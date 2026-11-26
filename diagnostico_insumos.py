import traceback
from hinord.dao.insumo_dao import InsumoDAO
d = InsumoDAO()
for nombre, f in [('categorias', d.categorias), ('inventario', d.inventario), ('catalogo', d.catalogo), ('compras', d.compras), ('usos', d.usos), ('estadisticas', d.estadisticas)]:
    try:
        r = f()
        print('OK ', nombre, len(r))
    except Exception as e:
        print('ERR', nombre, '->', repr(e.__cause__ or e))
