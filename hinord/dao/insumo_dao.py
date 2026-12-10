"""Insumos migrados de InsumoDAO y mdiInsumosNuevo. Importes exactos y stock transaccional."""
from contextlib import closing, contextmanager
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import pymysql
from ..conexion import conectar, transaccion


class ErrorInsumo(ValueError):
    pass


def numero(valor, positivo=False):
    try:
        n = Decimal(str(valor))
        if not n.is_finite() or n < 0 or n > Decimal('9999999999.99') or n != n.quantize(Decimal('.01')):
            raise ErrorInsumo('Use un número positivo con máximo dos decimales y diez cifras enteras.')
        if positivo and n <= 0:
            raise ErrorInsumo('La cantidad debe ser mayor que cero.')
        return n.quantize(Decimal('.01'))
    except (InvalidOperation, TypeError):
        raise ErrorInsumo('El número no es válido.') from None


def total_linea(cantidad, precio):
    total = (numero(cantidad, True)*numero(precio)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
    if total > Decimal('999999999999.99'):
        raise ErrorInsumo('El subtotal supera el límite permitido.')
    return total


def texto(valor, limite, obligatorio=False):
    v = str(valor or '').strip()
    if (obligatorio and not v) or len(v) > limite:
        raise ErrorInsumo(f'Complete el campo requerido sin superar {limite} caracteres.')
    return v


def fecha_valida(fecha):
    if type(fecha) is not date or fecha > date.today():
        raise ErrorInsumo('Seleccione una fecha válida que no sea futura.')
    return fecha


@contextmanager
def errores():
    try:
        yield
    except pymysql.MySQLError as e:
        raise ErrorInsumo(f'No se completó la operación de Insumos (MariaDB {e.args[0]}). Revise la conexión, los permisos o la estructura de las tablas.') from e


class InsumoDAO:
    def consultar(self, sql, params=()):
        with errores(), closing(conectar()) as con, con.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())

    def categorias(self):
        return self.consultar('SELECT id_categoria,nombre FROM categoria_insumo WHERE activo=1 ORDER BY nombre')

    def categoria_nueva(self, nombre):
        nombre = texto(nombre, 60, True)
        with errores(), transaccion() as cur:
            cur.execute('SELECT id_categoria,activo FROM categoria_insumo WHERE nombre=%s FOR UPDATE', (nombre,))
            filas = cur.fetchall()
            if len(filas) > 1: raise ErrorInsumo('Hay categorías duplicadas; seleccione una existente.')
            if filas:
                if not filas[0]['activo']: raise ErrorInsumo('La categoría existe pero está inactiva.')
                return filas[0]['id_categoria']
            cur.execute('INSERT INTO categoria_insumo(nombre,descripcion,activo) VALUES(%s,%s,1)', (nombre,'Creada desde HINORD Python'))
            return cur.lastrowid

    def inventario(self, filtro='', incluir_inactivos=False):
        return self.consultar('SELECT i.*,c.nombre AS categoria FROM insumo i JOIN categoria_insumo c ON c.id_categoria=i.id_categoria '
            'WHERE (%s=1 OR i.activo=1) AND (i.nombre LIKE %s OR c.nombre LIKE %s) ORDER BY c.nombre,i.nombre',
            (int(incluir_inactivos),f'%{filtro.strip()}%',f'%{filtro.strip()}%'))

    def catalogo(self):
        return self.consultar('SELECT id,nombre,unidad_medida,precio_sugerido,categoria_sugerida,uso_recomendado FROM catalogo_insumos_predefinidos WHERE activo=1 ORDER BY categoria_sugerida,nombre')

    def guardar_insumo(self, datos, id_insumo=None):
        nombre = texto(datos.get('nombre'),100,True)
        unidad = texto(datos.get('unidad_medida'),30,True)
        descripcion = texto(datos.get('descripcion'),200)
        minimo, precio = numero(datos.get('stock_minimo',0)),numero(datos.get('precio_unitario',0))
        cat = datos.get('id_categoria')
        if not cat: raise ErrorInsumo('Seleccione una categoría.')
        with errores(), transaccion() as cur:
            cur.execute('SELECT id_categoria FROM categoria_insumo WHERE id_categoria=%s AND activo=1 FOR UPDATE',(cat,))
            if not cur.fetchone(): raise ErrorInsumo('La categoría no está activa.')
            if id_insumo:
                cur.execute('SELECT stock_actual,unidad_medida FROM insumo WHERE id_insumo=%s FOR UPDATE',(id_insumo,))
                actual=cur.fetchone()
                if not actual: raise ErrorInsumo('El insumo ya no existe.')
                cur.execute('SELECT (SELECT COUNT(*) FROM compra_insumo WHERE id_insumo=%s)+(SELECT COUNT(*) FROM uso_insumo WHERE id_insumo=%s) AS n',(id_insumo,id_insumo))
                if unidad != actual['unidad_medida'] and (actual['stock_actual'] != 0 or cur.fetchone()['n']):
                    raise ErrorInsumo('No cambie la unidad de un producto con stock o movimientos; cree otro producto.')
                cur.execute('UPDATE insumo SET id_categoria=%s,nombre=%s,descripcion=%s,unidad_medida=%s,precio_unitario=%s,stock_minimo=%s WHERE id_insumo=%s',
                    (cat,nombre,descripcion,unidad,precio,minimo,id_insumo))
                return id_insumo
            cur.execute('SELECT id_insumo FROM insumo WHERE nombre=%s AND unidad_medida=%s AND id_categoria=%s FOR UPDATE',(nombre,unidad,cat))
            if cur.fetchone(): raise ErrorInsumo('Este producto ya existe, incluso si está inactivo. Búsquelo en inventario.')
            cur.execute('INSERT INTO insumo(id_categoria,nombre,descripcion,unidad_medida,precio_unitario,stock_actual,stock_minimo,activo) VALUES(%s,%s,%s,%s,%s,0,%s,1)',
                (cat,nombre,descripcion,unidad,precio,minimo))
            return cur.lastrowid

    def activar(self,id_insumo,activo):
        with errores(),transaccion() as cur:
            cur.execute('UPDATE insumo SET activo=%s WHERE id_insumo=%s',(int(activo),id_insumo))
            if cur.rowcount == 0: raise ErrorInsumo('El producto ya tenía ese estado o no existe.')

    @staticmethod
    def _producto_catalogo(cur, id_catalogo):
        cur.execute('SELECT * FROM catalogo_insumos_predefinidos WHERE id=%s AND activo=1 FOR UPDATE',(id_catalogo,))
        p = cur.fetchone()
        if not p: raise ErrorInsumo('El producto del catálogo no está activo.')
        nombre=texto(p['nombre'],100,True); unidad=texto(p['unidad_medida'],30,True)
        cat=texto(p['categoria_sugerida'],60,True)
        cur.execute('SELECT id_categoria,activo FROM categoria_insumo WHERE nombre=%s FOR UPDATE',(cat,))
        categorias=cur.fetchall()
        if len(categorias)>1: raise ErrorInsumo('Categoría ambigua: corrija los duplicados antes de comprar.')
        if categorias:
            c=categorias[0]
            if not c['activo']: raise ErrorInsumo('La categoría sugerida está inactiva.')
            id_cat=c['id_categoria']
        else:
            cur.execute('INSERT INTO categoria_insumo(nombre,descripcion,activo) VALUES(%s,%s,1)',(cat,'Creada desde el catálogo'))
            id_cat=cur.lastrowid
        cur.execute('SELECT id_insumo,activo FROM insumo WHERE nombre=%s AND id_categoria=%s AND unidad_medida=%s FOR UPDATE',(nombre,id_cat,unidad))
        candidatos=cur.fetchall()
        if len(candidatos)>1: raise ErrorInsumo('Producto ambiguo: seleccione el producto del inventario directamente.')
        if candidatos:
            if not candidatos[0]['activo']: raise ErrorInsumo('El producto existe pero está inactivo; reactívelo en inventario.')
            return candidatos[0]['id_insumo']
        cur.execute('INSERT INTO insumo(nombre,id_categoria,unidad_medida,precio_unitario,stock_actual,stock_minimo,activo) VALUES(%s,%s,%s,0,0,1,1)',(nombre,id_cat,unidad))
        return cur.lastrowid

    @staticmethod
    def _bloquear(cur,id_insumo):
        cur.execute('SELECT id_insumo,stock_actual,precio_unitario,activo FROM insumo WHERE id_insumo=%s FOR UPDATE',(id_insumo,))
        p=cur.fetchone()
        if not p or not p['activo']: raise ErrorInsumo('El insumo no existe o está inactivo.')
        return p

    def comprar(self,lineas,fecha,proveedor='',factura='',observaciones=''):
        fecha_valida(fecha)
        proveedor=texto(proveedor,100);factura=texto(factura,40);observaciones=texto(observaciones,255)
        if not lineas: raise ErrorInsumo('Agregue al menos un producto a la compra.')
        preparadas=[]
        for l in lineas:
            cantidad,precio=numero(l['cantidad'],True),numero(l['precio_unitario'])
            total_linea(cantidad, precio)
            if bool(l.get('id_insumo')) == bool(l.get('id_catalogo')): raise ErrorInsumo('Seleccione un único origen para cada producto.')
            preparadas.append((l,cantidad,precio))
        with errores(),transaccion() as cur:
            ids=[]
            # Orden estable reduce los bloqueos cruzados entre compras concurrentes.
            preparadas.sort(key=lambda v:(v[0].get('id_catalogo') or 0,v[0].get('id_insumo') or 0))
            for l,cantidad,precio in preparadas:
                id_insumo=l.get('id_insumo') or self._producto_catalogo(cur,l['id_catalogo'])
                p=self._bloquear(cur,id_insumo)
                numero(p['stock_actual']+cantidad)
                cur.execute('INSERT INTO compra_insumo(id_insumo,fecha_compra,cantidad,precio_unitario,proveedor,factura,observaciones) VALUES(%s,%s,%s,%s,%s,%s,%s)',
                    (id_insumo,fecha,cantidad,precio,proveedor,factura,observaciones))
                ids.append(cur.lastrowid)
                cur.execute('UPDATE insumo SET stock_actual=stock_actual+%s,precio_unitario=%s WHERE id_insumo=%s',(cantidad,precio,id_insumo))
            return ids

    def consumir(self,id_insumo,cantidad,fecha,id_animal=None,lote='',motivo='',id_herramienta=None):
        cantidad=numero(cantidad,True);fecha_valida(fecha)
        lote=texto(lote,40);motivo=texto(motivo,200,True)
        if id_herramienta == id_insumo: raise ErrorInsumo('Seleccione una herramienta distinta del producto principal.')
        with errores(),transaccion() as cur:
            productos={i:self._bloquear(cur,i) for i in sorted({id_insumo}|({id_herramienta} if id_herramienta else set()))}
            if id_animal:
                cur.execute('SELECT idregistro FROM registro WHERE idregistro=%s AND estado_animal=%s',(id_animal,'Activo'))
                if not cur.fetchone(): raise ErrorInsumo('El animal no existe o no está activo.')
            movimientos=[(id_insumo,cantidad)]
            if id_herramienta: movimientos.append((id_herramienta,Decimal('1.00')))
            ids=[]
            for i,cant in movimientos:
                p=productos[i]
                if p['stock_actual']<cant: raise ErrorInsumo(f"Stock insuficiente del producto {i}. Disponible: {p['stock_actual']}.")
                precio=numero(p['precio_unitario'])
                total_linea(cant, precio)
                cur.execute('INSERT INTO uso_insumo(id_insumo,fecha_uso,cantidad,precio_unitario,id_animal,lote,motivo) VALUES(%s,%s,%s,%s,%s,%s,%s)',
                    (i,fecha,cant,precio,id_animal,lote,motivo))
                ids.append(cur.lastrowid)
                cur.execute('UPDATE insumo SET stock_actual=stock_actual-%s WHERE id_insumo=%s',(cant,i))
            return ids

    def anular_uso(self,id_uso,motivo):
        motivo=texto(motivo,200,True)
        with errores(),transaccion() as cur:
            self._anular_uso(cur,id_uso,motivo)

    @staticmethod
    def _anular_uso(cur,id_uso,motivo):
        """Anula un consumo dentro de una transacción ya abierta: lo marca como anulado y devuelve su cantidad al stock.
        También lo usa Sanidad al eliminar una vacunación que había descontado inventario."""
        cur.execute('SELECT id_insumo,cantidad FROM uso_insumo WHERE id_uso=%s FOR UPDATE',(id_uso,))
        u=cur.fetchone()
        if not u: raise ErrorInsumo('El consumo no existe.')
        cur.execute('SELECT id_uso FROM hinord_anulacion_uso WHERE id_uso=%s',(id_uso,))
        if cur.fetchone(): raise ErrorInsumo('Este consumo ya fue anulado; no se devuelve stock dos veces.')
        cur.execute('SELECT stock_actual FROM insumo WHERE id_insumo=%s FOR UPDATE',(u['id_insumo'],))
        p=cur.fetchone()
        if not p: raise ErrorInsumo('El insumo ya no existe.')
        numero(p['stock_actual']+u['cantidad'])
        cur.execute('INSERT INTO hinord_anulacion_uso(id_uso,motivo) VALUES(%s,%s)',(id_uso,motivo))
        cur.execute('UPDATE insumo SET stock_actual=stock_actual+%s WHERE id_insumo=%s',(u['cantidad'],u['id_insumo']))

    @staticmethod
    def _rango(desde,hasta):
        if desde and hasta and desde>hasta: raise ErrorInsumo('La fecha inicial debe ser anterior a la final.')

    def compras(self,desde=None,hasta=None):
        self._rango(desde,hasta)
        return self.consultar('SELECT c.*,i.nombre AS producto,i.unidad_medida FROM compra_insumo c JOIN insumo i ON i.id_insumo=c.id_insumo WHERE (%s IS NULL OR c.fecha_compra>=%s) AND (%s IS NULL OR c.fecha_compra<=%s) ORDER BY c.fecha_compra DESC,c.id_compra DESC',(desde,desde,hasta,hasta))

    def usos(self,desde=None,hasta=None,id_animal=None):
        self._rango(desde,hasta)
        return self.consultar("SELECT u.*,i.nombre AS producto,i.unidad_medida,r.nombre AS animal,a.motivo AS motivo_anulacion,CASE WHEN a.id_uso IS NULL THEN 'Vigente' ELSE 'Anulado' END AS estado FROM uso_insumo u JOIN insumo i ON i.id_insumo=u.id_insumo LEFT JOIN registro r ON r.idregistro=u.id_animal LEFT JOIN hinord_anulacion_uso a ON a.id_uso=u.id_uso WHERE (%s IS NULL OR u.fecha_uso>=%s) AND (%s IS NULL OR u.fecha_uso<=%s) AND (%s IS NULL OR u.id_animal=%s) ORDER BY u.fecha_uso DESC,u.id_uso DESC",(desde,desde,hasta,hasta,id_animal,id_animal))

    def estadisticas(self,hoy=None):
        hoy=hoy or date.today();semana=hoy-timedelta(days=hoy.weekday());mes=hoy.replace(day=1)
        totales=self.consultar('SELECT COALESCE(SUM(CASE WHEN fecha_compra=%s THEN valor_total ELSE 0 END),0) AS hoy,COALESCE(SUM(CASE WHEN fecha_compra BETWEEN %s AND %s THEN valor_total ELSE 0 END),0) AS semana,COALESCE(SUM(CASE WHEN fecha_compra BETWEEN %s AND %s THEN valor_total ELSE 0 END),0) AS mes FROM compra_insumo',(hoy,semana,hoy,mes,hoy))[0]
        filas=self.consultar('SELECT i.nombre AS producto,i.unidad_medida,SUM(c.cantidad) AS cantidad,SUM(c.valor_total) AS inversion,COUNT(*) AS compras FROM compra_insumo c JOIN insumo i ON i.id_insumo=c.id_insumo GROUP BY i.id_insumo,i.nombre,i.unidad_medida ORDER BY inversion DESC')
        return totales,filas

    def gasto_animal(self,id_animal):
        return self.consultar('SELECT COALESCE(SUM(u.valor_total),0) AS total FROM uso_insumo u LEFT JOIN hinord_anulacion_uso a ON a.id_uso=u.id_uso WHERE u.id_animal=%s AND a.id_uso IS NULL',(id_animal,))[0]['total']
