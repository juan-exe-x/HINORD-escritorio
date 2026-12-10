"""Reportes: consultas de solo lectura (equivalen a PanelDashboard, PanelIngresos, PanelGastos, PanelProduccion y PanelVentas).
Excluyen siempre lo anulado en Hinord (ventas de leche, ventas de animales, ordeños y consumos)."""
import csv
from contextlib import closing
from datetime import date
from decimal import Decimal
from ..conexion import conectar
from ..reglas import ESTADOS_FUERA_DEL_HATO, ESTADOS_GESTACION_ACTIVA
from ..seguridad import texto_para_hoja
from .esquema import asegurar
from .gestacion_dao import EN_EL_HATO
from .insumo_dao import ErrorInsumo, errores
from .prevencion_dao import PrevencionDAO


def rango_valido(desde, hasta):
    if type(desde) is not date or type(hasta) is not date:
        raise ErrorInsumo('Indique las fechas del reporte.')
    if desde > hasta:
        raise ErrorInsumo('La fecha inicial debe ser anterior o igual a la final.')
    return desde, hasta


class ReporteDAO:
    def __init__(self):
        asegurar('venta_animal')

    def consultar(self, sql, params=()):
        with errores(), closing(conectar()) as con, con.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())

    def _suma(self, sql, desde, hasta):
        return self.consultar(sql, (desde, hasta))[0]['t']

    def resumen(self, desde, hasta, hoy=None):
        desde, hasta = rango_valido(desde, hasta)
        leche = self._suma('SELECT COALESCE(SUM(v.valor_total),0) AS t FROM venta_leche v LEFT JOIN hinord_anulacion_venta_leche a ON a.id_venta=v.id_venta '
                           'WHERE a.id_venta IS NULL AND v.fecha_venta BETWEEN %s AND %s', desde, hasta)
        animales = self._suma('SELECT COALESCE(SUM(v.precio_total),0) AS t FROM venta_animal v LEFT JOIN hinord_anulacion_venta_animal a ON a.id_venta=v.id_venta '
                              'WHERE a.id_venta IS NULL AND v.fecha_venta BETWEEN %s AND %s', desde, hasta)
        compras = self._suma('SELECT COALESCE(SUM(valor_total),0) AS t FROM compra_insumo WHERE fecha_compra BETWEEN %s AND %s', desde, hasta)
        litros = self._suma('SELECT COALESCE(SUM(p.litros),0) AS t FROM produccion_leche p LEFT JOIN hinord_anulacion_produccion_leche a ON a.id_produccion=p.id_produccion '
                            'WHERE a.id_produccion IS NULL AND p.fecha BETWEEN %s AND %s', desde, hasta)
        hato = self.consultar("SELECT COUNT(*) AS total,COALESCE(SUM(sexo='HEMBRA'),0) AS hembras,COALESCE(SUM(sexo='MACHO'),0) AS machos FROM registro WHERE estado_animal='Activo'")[0]
        # Solo vacas que siguen en la finca: una vendida o muerta con el servicio sin cerrar no cuenta como gestante.
        gestantes = self.consultar(f"SELECT COUNT(*) AS n FROM gestacion g JOIN registro r ON r.idregistro=g.id_vaca "
                                   f"WHERE g.estado IN ({','.join(['%s'] * len(ESTADOS_GESTACION_ACTIVA))}) AND {EN_EL_HATO}",
                                   (*ESTADOS_GESTACION_ACTIVA, *ESTADOS_FUERA_DEL_HATO))[0]['n']
        pendientes = PrevencionDAO().pendientes(30, hoy)
        return dict(ingresos_leche=leche, ingresos_animales=animales, ingresos=leche + animales, gastos=compras, balance=leche + animales - compras,
                    litros=litros, animales=hato['total'], hembras=int(hato['hembras']), machos=int(hato['machos']), gestantes=gestantes,
                    vacunas_vencidas=sum(1 for p in pendientes if p['estado'] == 'Vencida'), vacunas_proximas=sum(1 for p in pendientes if p['estado'] == 'Próxima'))

    def por_mes(self, desde, hasta):
        desde, hasta = rango_valido(desde, hasta)
        meses = {}
        consultas = [('ingresos_leche', "SELECT DATE_FORMAT(v.fecha_venta,'%%Y-%%m') AS mes,SUM(v.valor_total) AS t FROM venta_leche v LEFT JOIN hinord_anulacion_venta_leche a ON a.id_venta=v.id_venta WHERE a.id_venta IS NULL AND v.fecha_venta BETWEEN %s AND %s GROUP BY mes"),
                     ('ingresos_animales', "SELECT DATE_FORMAT(v.fecha_venta,'%%Y-%%m') AS mes,SUM(v.precio_total) AS t FROM venta_animal v LEFT JOIN hinord_anulacion_venta_animal a ON a.id_venta=v.id_venta WHERE a.id_venta IS NULL AND v.fecha_venta BETWEEN %s AND %s GROUP BY mes"),
                     ('gastos', "SELECT DATE_FORMAT(fecha_compra,'%%Y-%%m') AS mes,SUM(valor_total) AS t FROM compra_insumo WHERE fecha_compra BETWEEN %s AND %s GROUP BY mes")]
        for campo, sql in consultas:
            for f in self.consultar(sql, (desde, hasta)):
                meses.setdefault(f['mes'], dict(mes=f['mes'], ingresos_leche=Decimal(0), ingresos_animales=Decimal(0), gastos=Decimal(0)))[campo] = f['t']
        filas = []
        for mes in sorted(meses):
            m = meses[mes]
            m['balance'] = m['ingresos_leche'] + m['ingresos_animales'] - m['gastos']
            filas.append(m)
        return filas

    def ventas(self, desde, hasta):
        desde, hasta = rango_valido(desde, hasta)
        return self.consultar(
            "SELECT * FROM (SELECT v.fecha_venta AS fecha,'Leche' AS concepto,v.entidad AS tercero,CONCAT(v.litros_totales,' L') AS detalle,v.valor_total AS valor "
            'FROM venta_leche v LEFT JOIN hinord_anulacion_venta_leche a ON a.id_venta=v.id_venta WHERE a.id_venta IS NULL AND v.fecha_venta BETWEEN %s AND %s '
            "UNION ALL SELECT v.fecha_venta,CONCAT('Animal ',v.tipo_venta),v.comprador_nombre,r.nombre,v.precio_total FROM venta_animal v JOIN registro r ON r.idregistro=v.id_animal "
            'LEFT JOIN hinord_anulacion_venta_animal a ON a.id_venta=v.id_venta WHERE a.id_venta IS NULL AND v.fecha_venta BETWEEN %s AND %s) t ORDER BY fecha DESC,concepto',
            (desde, hasta, desde, hasta))

    def gastos_por_categoria(self, desde, hasta):
        desde, hasta = rango_valido(desde, hasta)
        return self.consultar('SELECT c.nombre AS categoria,COUNT(*) AS compras,SUM(k.valor_total) AS total FROM compra_insumo k JOIN insumo i ON i.id_insumo=k.id_insumo '
                              'JOIN categoria_insumo c ON c.id_categoria=i.id_categoria WHERE k.fecha_compra BETWEEN %s AND %s GROUP BY c.id_categoria,c.nombre ORDER BY total DESC', (desde, hasta))

    def gastos_por_producto(self, desde, hasta):
        desde, hasta = rango_valido(desde, hasta)
        return self.consultar('SELECT i.nombre AS producto,i.unidad_medida,SUM(k.cantidad) AS cantidad,SUM(k.valor_total) AS total FROM compra_insumo k JOIN insumo i ON i.id_insumo=k.id_insumo '
                              'WHERE k.fecha_compra BETWEEN %s AND %s GROUP BY i.id_insumo,i.nombre,i.unidad_medida ORDER BY total DESC', (desde, hasta))

    def produccion_diaria(self, desde, hasta):
        desde, hasta = rango_valido(desde, hasta)
        return self.consultar('SELECT p.fecha,SUM(p.litros) AS litros,COUNT(DISTINCT p.idregistro) AS vacas FROM produccion_leche p '
                              'LEFT JOIN hinord_anulacion_produccion_leche a ON a.id_produccion=p.id_produccion WHERE a.id_produccion IS NULL AND p.fecha BETWEEN %s AND %s '
                              'GROUP BY p.fecha ORDER BY p.fecha DESC', (desde, hasta))

    def produccion_por_vaca(self, desde, hasta):
        desde, hasta = rango_valido(desde, hasta)
        return self.consultar('SELECT r.nombre AS animal,r.IDICA AS idica,SUM(p.litros) AS litros,COUNT(DISTINCT p.fecha) AS dias,ROUND(SUM(p.litros)/COUNT(DISTINCT p.fecha),2) AS promedio_dia '
                              'FROM produccion_leche p JOIN registro r ON r.idregistro=p.idregistro LEFT JOIN hinord_anulacion_produccion_leche a ON a.id_produccion=p.id_produccion '
                              'WHERE a.id_produccion IS NULL AND p.fecha BETWEEN %s AND %s GROUP BY r.idregistro,r.nombre,r.IDICA ORDER BY litros DESC', (desde, hasta))


def exportar_csv(filas, columnas, ruta):
    """Guarda las filas en CSV con ';' y UTF-8 con BOM para que Excel en español abra bien las tildes.
    Los textos que Excel tomaría como fórmula (empiezan por = + - @) se guardan como texto."""
    with open(ruta, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f, delimiter=';')
        w.writerow(columnas)
        for fila in filas:
            w.writerow(['' if fila.get(c) is None else str(texto_para_hoja(fila.get(c))) for c in columnas])
    return len(filas)
