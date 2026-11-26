"""Producción y ventas de leche: registros por turno y ventas completas por período."""
from contextlib import closing, contextmanager
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import unicodedata
import pymysql
from ..conexion import conectar, transaccion

TURNOS=('mañana','tarde','noche')

class ErrorLeche(ValueError):
    pass


def decimal_valido(valor,maximo,positivo=True):
    try:
        n=Decimal(str(valor))
        if not n.is_finite() or n<0 or n>Decimal(maximo) or n!=n.quantize(Decimal('.01')) or (positivo and n==0):
            raise ErrorLeche('Use una cantidad positiva, con máximo dos decimales, dentro del límite del campo.')
        return n.quantize(Decimal('.01'))
    except (InvalidOperation,TypeError):raise ErrorLeche('El número no es válido.') from None


def texto(valor,limite,obligatorio=False):
    v=str(valor or '').strip()
    if len(v)>limite or (obligatorio and not v):raise ErrorLeche(f'Complete el campo sin superar {limite} caracteres.')
    return v


def fecha_valida(d):
    if type(d) is not date or d>date.today():raise ErrorLeche('La fecha no debe ser futura.')
    return d


def rango(desde,hasta):
    fecha_valida(desde);fecha_valida(hasta)
    if desde>hasta:raise ErrorLeche('La fecha inicial debe ser anterior a la final.')


def normalizar(t):
    return ''.join(c for c in unicodedata.normalize('NFD',str(t or '').strip().lower()) if not unicodedata.combining(c))


@contextmanager
def errores():
    try:yield
    except pymysql.MySQLError as e:
        raise ErrorLeche(f'No se completó la operación de leche (MariaDB {e.args[0]}). Revise la conexión, permisos o estructura de tablas.') from e


class LecheDAO:
    def consultar(self,sql,params=()):
        with errores(),closing(conectar()) as con,con.cursor() as cur:
            cur.execute(sql,params);return list(cur.fetchall())

    @staticmethod
    def _bloquear(cur):
        # Un mismo bloqueo coordina ordeños, anulaciones y ventas entre instancias Python.
        cur.execute('SELECT id FROM hinord_leche_control WHERE id=1 FOR UPDATE')
        if not cur.fetchone():raise ErrorLeche('Falta inicializar el módulo de leche con su instalador.')

    @staticmethod
    def _vendido(cur,desde,hasta):
        cur.execute('SELECT v.id_venta FROM venta_leche v LEFT JOIN hinord_anulacion_venta_leche a ON a.id_venta=v.id_venta WHERE a.id_venta IS NULL AND v.fecha_desde<=%s AND v.fecha_hasta>=%s LIMIT 1',(hasta,desde))
        return cur.fetchone()

    def vacas(self):
        return self.consultar("SELECT idregistro,nombre,IDICA,raza FROM registro WHERE UPPER(sexo)='HEMBRA' AND estado_animal='Activo' ORDER BY nombre")

    def registrar(self,id_vaca,fecha,turno,litros,observaciones=''):
        fecha_valida(fecha)
        if turno not in TURNOS:raise ErrorLeche('Seleccione mañana, tarde o noche.')
        litros=decimal_valido(litros,'999999.99');obs=texto(observaciones,255)
        with errores(),transaccion() as cur:
            self._bloquear(cur)
            if self._vendido(cur,fecha,fecha):raise ErrorLeche('La fecha pertenece a una venta vigente. Anule primero esa venta si necesita corregir su producción.')
            cur.execute("SELECT idregistro FROM registro WHERE idregistro=%s AND UPPER(sexo)='HEMBRA' AND estado_animal='Activo' FOR UPDATE",(id_vaca,))
            if not cur.fetchone():raise ErrorLeche('Seleccione una hembra activa.')
            cur.execute('SELECT p.turno FROM produccion_leche p LEFT JOIN hinord_anulacion_produccion_leche a ON a.id_produccion=p.id_produccion WHERE p.idregistro=%s AND p.fecha=%s AND a.id_produccion IS NULL',(id_vaca,fecha))
            for p in cur.fetchall():
                anteriores={normalizar(t) for t in str(p['turno'] or '').split(',')}
                if not anteriores.issubset({'manana','tarde','noche'}):
                    raise ErrorLeche('Hay un registro antiguo con turno ambiguo en esa fecha. Revíselo antes de agregar otro ordeño.')
                if normalizar(turno) in anteriores:raise ErrorLeche('Ese animal ya tiene un ordeño vigente para la fecha y el turno seleccionados.')
            cur.execute('INSERT INTO produccion_leche(idregistro,fecha,litros,turno,observaciones) VALUES(%s,%s,%s,%s,%s)',(id_vaca,fecha,litros,turno,obs))
            return cur.lastrowid

    def produccion(self,desde=None,hasta=None,id_vaca=None,incluir_anulados=False):
        if desde is not None and hasta is not None:rango(desde,hasta)
        return self.consultar("SELECT p.*,r.nombre AS animal,r.IDICA AS idica,a.motivo AS motivo_anulacion,CASE WHEN a.id_produccion IS NULL THEN 'Vigente' ELSE 'Anulado' END AS estado,COALESCE(d.total_dia,0) AS total_dia FROM produccion_leche p JOIN registro r ON r.idregistro=p.idregistro LEFT JOIN hinord_anulacion_produccion_leche a ON a.id_produccion=p.id_produccion LEFT JOIN (SELECT p2.idregistro,p2.fecha,SUM(p2.litros) AS total_dia FROM produccion_leche p2 LEFT JOIN hinord_anulacion_produccion_leche a2 ON a2.id_produccion=p2.id_produccion WHERE a2.id_produccion IS NULL GROUP BY p2.idregistro,p2.fecha) d ON d.idregistro=p.idregistro AND d.fecha=p.fecha WHERE (%s IS NULL OR p.fecha>=%s) AND (%s IS NULL OR p.fecha<=%s) AND (%s IS NULL OR p.idregistro=%s) AND (%s=1 OR a.id_produccion IS NULL) ORDER BY p.fecha DESC,r.nombre,p.id_produccion DESC",(desde,desde,hasta,hasta,id_vaca,id_vaca,int(incluir_anulados)))

    def anular_produccion(self,id_produccion,motivo):
        motivo=texto(motivo,200,True)
        with errores(),transaccion() as cur:
            self._bloquear(cur)
            cur.execute('SELECT fecha FROM produccion_leche WHERE id_produccion=%s FOR UPDATE',(id_produccion,));p=cur.fetchone()
            if not p:raise ErrorLeche('El ordeño no existe.')
            if self._vendido(cur,p['fecha'],p['fecha']):raise ErrorLeche('El ordeño pertenece a una venta vigente. Anule primero la venta para corregirlo.')
            cur.execute('SELECT id_produccion FROM hinord_anulacion_produccion_leche WHERE id_produccion=%s',(id_produccion,))
            if cur.fetchone():raise ErrorLeche('El ordeño ya está anulado.')
            cur.execute('INSERT INTO hinord_anulacion_produccion_leche(id_produccion,motivo) VALUES(%s,%s)',(id_produccion,motivo))

    @staticmethod
    def _resumen(cur,desde,hasta,precio):
        # Incluye la producción histórica aunque el animal ya no esté activo.
        cur.execute('SELECT p.idregistro,r.nombre AS animal,r.IDICA AS idica,SUM(p.litros) AS litros FROM produccion_leche p JOIN registro r ON r.idregistro=p.idregistro LEFT JOIN hinord_anulacion_produccion_leche a ON a.id_produccion=p.id_produccion WHERE a.id_produccion IS NULL AND p.fecha BETWEEN %s AND %s GROUP BY p.idregistro,r.nombre,r.IDICA ORDER BY litros DESC,r.nombre',(desde,hasta))
        filas=list(cur.fetchall());litros=sum((f['litros'] for f in filas),Decimal(0))
        for f in filas:
            f['valor_estimado']=(f['litros']*precio).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
            f['porcentaje']=(f['litros']/litros*100).quantize(Decimal('.01'),rounding=ROUND_HALF_UP) if litros else Decimal(0)
        valor=(litros*precio).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
        return dict(litros=litros,valor=valor,animales=len(filas)),filas

    def calcular_venta(self,desde,hasta,precio):
        rango(desde,hasta);precio=decimal_valido(precio,'99999999.99')
        with errores(),closing(conectar()) as con,con.cursor() as cur:return self._resumen(cur,desde,hasta,precio)

    def vender(self,desde,hasta,precio,fecha_venta,entidad,observaciones='',litros_esperados=None):
        rango(desde,hasta);fecha_valida(fecha_venta)
        if fecha_venta<hasta:raise ErrorLeche('La fecha de venta no puede preceder al final del período.')
        precio=decimal_valido(precio,'99999999.99');entidad=texto(entidad,100,True);obs=texto(observaciones,255)
        with errores(),transaccion() as cur:
            self._bloquear(cur)
            cur.execute('SELECT v.id_venta FROM venta_leche v LEFT JOIN hinord_anulacion_venta_leche a ON a.id_venta=v.id_venta WHERE a.id_venta IS NULL AND (v.fecha_desde IS NULL OR v.fecha_hasta IS NULL OR v.fecha_desde>v.fecha_hasta) LIMIT 1')
            if cur.fetchone():raise ErrorLeche('Hay una venta antigua sin un período válido. Revísela antes de registrar nuevas ventas.')
            if self._vendido(cur,desde,hasta):raise ErrorLeche('El período se solapa con una venta vigente. No se puede vender dos veces la misma producción.')
            total,_=self._resumen(cur,desde,hasta,precio)
            decimal_valido(total['litros'],'9999999999.99');decimal_valido(total['valor'],'999999999999.99')
            if litros_esperados is not None and total['litros']!=Decimal(str(litros_esperados)):
                raise ErrorLeche('La producción cambió desde el cálculo. Vuelva a calcular y revisar la venta.')
            cur.execute('INSERT INTO venta_leche(fecha_venta,fecha_desde,fecha_hasta,entidad,precio_litro,litros_totales,valor_total,observaciones) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)',(fecha_venta,desde,hasta,entidad,precio,total['litros'],total['valor'],obs))
            return cur.lastrowid

    def ventas(self,incluir_anuladas=True):
        return self.consultar("SELECT v.*,a.motivo AS motivo_anulacion,CASE WHEN a.id_venta IS NULL THEN 'Vigente' ELSE 'Anulada' END AS estado FROM venta_leche v LEFT JOIN hinord_anulacion_venta_leche a ON a.id_venta=v.id_venta WHERE %s=1 OR a.id_venta IS NULL ORDER BY v.fecha_venta DESC,v.id_venta DESC",(int(incluir_anuladas),))

    def anular_venta(self,id_venta,motivo):
        motivo=texto(motivo,200,True)
        with errores(),transaccion() as cur:
            self._bloquear(cur)
            cur.execute('SELECT id_venta FROM venta_leche WHERE id_venta=%s FOR UPDATE',(id_venta,))
            if not cur.fetchone():raise ErrorLeche('La venta no existe.')
            cur.execute('SELECT id_venta FROM hinord_anulacion_venta_leche WHERE id_venta=%s',(id_venta,))
            if cur.fetchone():raise ErrorLeche('La venta ya está anulada.')
            cur.execute('INSERT INTO hinord_anulacion_venta_leche(id_venta,motivo) VALUES(%s,%s)',(id_venta,motivo))

    def estadisticas(self,hoy=None):
        hoy=hoy or date.today();semana=hoy-timedelta(days=hoy.weekday());mes=hoy.replace(day=1)
        return self.consultar('SELECT COALESCE(SUM(CASE WHEN p.fecha=%s THEN p.litros ELSE 0 END),0) AS hoy,COALESCE(SUM(CASE WHEN p.fecha BETWEEN %s AND %s THEN p.litros ELSE 0 END),0) AS semana,COALESCE(SUM(CASE WHEN p.fecha BETWEEN %s AND %s THEN p.litros ELSE 0 END),0) AS mes FROM produccion_leche p LEFT JOIN hinord_anulacion_produccion_leche a ON a.id_produccion=p.id_produccion WHERE a.id_produccion IS NULL',(hoy,semana,hoy,mes,hoy))[0]
