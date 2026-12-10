"""Datos del dashboard general: todo se consulta aquí y la pantalla y el Excel solo lo dibujan."""
from datetime import date
from decimal import Decimal
from ..reglas import ESTADOS_FUERA_DEL_HATO
from .gestacion_dao import EN_EL_HATO
from .prevencion_dao import PrevencionDAO
from .reporte_dao import ReporteDAO, rango_valido


class DashboardDAO(ReporteDAO):
    def hato_por_clasificacion(self):
        return self.consultar("SELECT COALESCE(NULLIF(TRIM(clasificacion),''),'Sin clasificar') AS etiqueta,COUNT(*) AS n FROM registro WHERE estado_animal='Activo' GROUP BY etiqueta ORDER BY n DESC")

    def hato_por_estado(self):
        return self.consultar('SELECT estado_animal AS etiqueta,COUNT(*) AS n FROM registro GROUP BY estado_animal ORDER BY n DESC')

    def hato_por_raza(self):
        return self.consultar("SELECT COALESCE(NULLIF(TRIM(raza),''),'Sin raza') AS etiqueta,COUNT(*) AS n FROM registro WHERE estado_animal='Activo' GROUP BY etiqueta ORDER BY n DESC")

    def estado_reproductivo(self):
        return self.consultar('SELECT estado_reproductivo AS etiqueta,COUNT(*) AS n FROM v_estado_reproductivo_actual GROUP BY estado_reproductivo ORDER BY n DESC')

    def partos_proximos(self, dias=30):
        """Partos esperados en los próximos `dias` (o ya vencidos) de vacas que siguen en la finca."""
        return self.consultar('SELECT v.nombre_vaca,v.idica_vaca,v.fecha_parto_estimada,v.dias_para_parto,v.alerta FROM v_gestaciones_activas v '
                              f'JOIN registro r ON r.idregistro=v.id_vaca WHERE v.dias_para_parto<=%s AND {EN_EL_HATO} ORDER BY v.dias_para_parto',
                              (int(dias), *ESTADOS_FUERA_DEL_HATO))

    def inventario_critico(self):
        return self.consultar("SELECT i.nombre AS producto,c.nombre AS categoria,i.unidad_medida,i.stock_actual,i.stock_minimo,"
                              "CASE WHEN i.stock_actual<=0 THEN 'Agotado' ELSE 'Bajo' END AS estado FROM insumo i JOIN categoria_insumo c ON c.id_categoria=i.id_categoria "
                              'WHERE i.activo=1 AND i.stock_actual<=i.stock_minimo ORDER BY i.stock_actual,i.nombre')

    def valor_inventario(self):
        return self.consultar('SELECT COALESCE(SUM(stock_actual*precio_unitario),0) AS t FROM insumo WHERE activo=1')[0]['t']

    def panel(self, desde, hasta, hoy=None):
        desde, hasta = rango_valido(desde, hasta)
        hoy = hoy or date.today()
        r = self.resumen(desde, hasta, hoy)
        diaria = list(reversed(self.produccion_diaria(desde, hasta)))
        dias_con_leche = len(diaria)
        r['promedio_litros_dia'] = (r['litros'] / dias_con_leche).quantize(Decimal('0.01')) if dias_con_leche else Decimal('0.00')
        critico = self.inventario_critico()
        r['insumos_agotados'] = sum(1 for f in critico if f['estado'] == 'Agotado')
        r['insumos_bajos'] = sum(1 for f in critico if f['estado'] == 'Bajo')
        r['valor_inventario'] = self.valor_inventario()
        partos = self.partos_proximos(30)
        r['partos_proximos'] = len(partos)
        ventas = self.ventas(desde, hasta)
        r['ventas_cantidad'] = len(ventas)
        return dict(desde=desde, hasta=hasta, resumen=r, meses=self.por_mes(desde, hasta), leche_diaria=diaria,
                    gastos_categoria=self.gastos_por_categoria(desde, hasta), gastos_producto=self.gastos_por_producto(desde, hasta),
                    top_vacas=self.produccion_por_vaca(desde, hasta), hato_clasificacion=self.hato_por_clasificacion(), hato_estado=self.hato_por_estado(),
                    hato_raza=self.hato_por_raza(), reproductivo=self.estado_reproductivo(), partos=partos,
                    vacunas=PrevencionDAO().pendientes(30, hoy), inventario_critico=critico, ventas=ventas)
