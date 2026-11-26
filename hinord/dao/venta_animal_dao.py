"""Venta de animales: equivale a la lógica de interfaz/mdiVentaAnimal.java, ahora en una sola transacción.
Anular una venta (en lugar de borrarla, como en Java) deja constancia del motivo y reactiva al animal."""
from contextlib import closing
from datetime import date
from decimal import Decimal
from ..conexion import conectar, transaccion
from ..reglas import (DESTINOS_VENTA, MODALIDADES_CARNE, TIPOS_COMPRADOR, TIPOS_VENTA, precio_por_peso, rendimiento_canal)
from .esquema import asegurar
from .insumo_dao import ErrorInsumo, errores, fecha_valida, numero, texto


class ErrorVenta(ErrorInsumo):
    pass


def _peso(valor, nombre):
    if valor in (None, '', 0, '0'):
        return None
    p = numero(valor)
    if p <= 0 or p > Decimal('10000'):
        raise ErrorVenta(f'El {nombre} debe estar entre 0 y 10.000 kg.')
    return p


def _opcion(valor, validas, nombre):
    if valor not in validas:
        raise ErrorVenta(f'{nombre} no es válido.')
    return valor


class VentaAnimalDAO:
    def __init__(self):
        asegurar('venta_animal')

    def consultar(self, sql, params=()):
        with errores(), closing(conectar()) as con, con.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())

    def animales_disponibles(self):
        return self.consultar("SELECT idregistro,nombre,IDICA,raza,clasificacion,sexo,edad FROM registro WHERE estado_animal='Activo' ORDER BY nombre")

    def partos_en_finca(self, id_animal):
        return self.consultar('SELECT COUNT(p.id_parto) AS n FROM partos_reproductivo p JOIN gestacion g ON g.id_gestacion=p.id_gestacion WHERE g.id_vaca=%s', (id_animal,))[0]['n']

    def listar(self, desde=None, hasta=None, incluir_anuladas=True):
        return self.consultar(
            "SELECT v.*,r.nombre,r.IDICA,CASE WHEN a.id_venta IS NULL THEN 'Vigente' ELSE 'Anulada' END AS estado,a.motivo AS motivo_anulacion "
            'FROM venta_animal v JOIN registro r ON r.idregistro=v.id_animal LEFT JOIN hinord_anulacion_venta_animal a ON a.id_venta=v.id_venta '
            'WHERE (%s IS NULL OR v.fecha_venta>=%s) AND (%s IS NULL OR v.fecha_venta<=%s) AND (%s=1 OR a.id_venta IS NULL) '
            'ORDER BY v.fecha_venta DESC,v.id_venta DESC', (desde, desde, hasta, hasta, int(incluir_anuladas)))

    def registrar(self, d):
        id_animal = d.get('id_animal')
        if not id_animal:
            raise ErrorVenta('Seleccione un animal.')
        fecha = fecha_valida(d.get('fecha_venta'))
        tipo = _opcion(d.get('tipo_venta'), TIPOS_VENTA, 'El tipo de venta')
        destino = _opcion(d.get('destino'), DESTINOS_VENTA, 'El destino')
        comp_tipo = _opcion(d.get('comprador_tipo'), TIPOS_COMPRADOR, 'El tipo de comprador')
        comprador = texto(d.get('comprador_nombre'), 100, True)
        tel, nit = texto(d.get('comprador_tel'), 30), texto(d.get('comprador_nit'), 30)
        obs = texto(d.get('observaciones'), 255)
        modalidad = vivo = canal = kg = rend = None
        precio = d.get('precio_total')
        if tipo == 'carne':
            modalidad = _opcion(d.get('modalidad_carne'), MODALIDADES_CARNE, 'La modalidad de carne')
            vivo, canal = _peso(d.get('peso_vivo_kg'), 'peso vivo'), _peso(d.get('peso_canal_kg'), 'peso en canal')
            kg = numero(d.get('precio_por_kg')) if d.get('precio_por_kg') not in (None, '', 0, '0') else None
            try:
                rend = rendimiento_canal(vivo, canal)
                if modalidad == 'por_peso':
                    precio = precio_por_peso(vivo, canal, kg)
            except ValueError as e:
                raise ErrorVenta(str(e)) from None
        precio = numero(precio, True)
        with errores(), transaccion() as cur:
            cur.execute('SELECT idregistro,estado_animal FROM registro WHERE idregistro=%s FOR UPDATE', (id_animal,))
            animal = cur.fetchone()
            if not animal or animal['estado_animal'] != 'Activo':
                raise ErrorVenta('El animal no existe o ya no está activo (¿ya fue vendido?).')
            cur.execute('SELECT COUNT(p.id_parto) AS n FROM partos_reproductivo p JOIN gestacion g ON g.id_gestacion=p.id_gestacion WHERE g.id_vaca=%s', (id_animal,))
            partos = cur.fetchone()['n']
            cur.execute('INSERT INTO venta_animal(id_animal,fecha_venta,tipo_venta,destino,comprador_tipo,comprador_nombre,comprador_tel,comprador_nit,'
                        'modalidad_carne,peso_vivo_kg,peso_canal_kg,precio_por_kg,precio_total,rendimiento_canal,tenia_cria,cria_vendida,num_partos_finca,observaciones) '
                        'VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',
                        (id_animal, fecha, tipo, destino, comp_tipo, comprador, tel, nit or None, modalidad, vivo, canal, kg, precio, rend,
                         int(bool(d.get('tenia_cria'))), int(bool(d.get('cria_vendida'))), partos, obs))
            nueva = cur.lastrowid
            cur.execute("UPDATE registro SET estado_animal='Vendido' WHERE idregistro=%s", (id_animal,))
            return nueva

    def anular(self, id_venta, motivo):
        motivo = texto(motivo, 200, True)
        with errores(), transaccion() as cur:
            cur.execute('SELECT id_venta,id_animal FROM venta_animal WHERE id_venta=%s FOR UPDATE', (id_venta,))
            v = cur.fetchone()
            if not v:
                raise ErrorVenta('La venta no existe.')
            cur.execute('SELECT 1 FROM hinord_anulacion_venta_animal WHERE id_venta=%s', (id_venta,))
            if cur.fetchone():
                raise ErrorVenta('La venta ya estaba anulada.')
            cur.execute('INSERT INTO hinord_anulacion_venta_animal(id_venta,motivo) VALUES(%s,%s)', (id_venta, motivo))
            cur.execute("UPDATE registro SET estado_animal='Activo' WHERE idregistro=%s AND estado_animal='Vendido'", (v['id_animal'],))
            return cur.rowcount
