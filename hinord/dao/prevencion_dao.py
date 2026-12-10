"""Sanidad: equivale a clases/prevenciones.java. A diferencia de Java, el descuento del insumo se hace aquí,
dentro de la misma transacción que guarda la vacunación (todo se guarda junto o no se guarda nada)."""
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal
from ..conexion import conectar, transaccion
from ..reglas import estado_vacunacion
from .insumo_dao import ErrorInsumo, InsumoDAO, errores, fecha_valida, numero, texto

PREFIJO_LOTE = 'SAN-'
DOSIS_MAXIMA = Decimal('999999.99')      # prevenciones.dosis es DECIMAL(8,2): no cabe una dosis mayor


class ErrorSanidad(ErrorInsumo):
    pass


def _validar(d):
    enfermedad = texto(d.get('enfermedad'), 80, True)
    vacuna = texto(d.get('vacuna'), 80, True)
    via = texto(d.get('via'), 40, True)
    vet = texto(d.get('veterinario'), 80, True)
    dosis = numero(d.get('dosis'), True)
    if dosis > DOSIS_MAXIMA:
        raise ErrorSanidad(f'La dosis no puede ser mayor que {DOSIS_MAXIMA}.')
    aplicacion = fecha_valida(d.get('fecha_aplicacion'))
    proxima = d.get('fecha_proxima')
    if proxima is not None:
        if type(proxima) is not date:
            raise ErrorSanidad('La fecha de la próxima vacunación no es válida.')
        if proxima < aplicacion:
            raise ErrorSanidad('La próxima vacunación no puede ser anterior a la aplicación.')
    return enfermedad, vacuna, via, vet, dosis, aplicacion, proxima


class PrevencionDAO:
    def consultar(self, sql, params=()):
        with errores(), closing(conectar()) as con, con.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())

    @staticmethod
    def _con_estado(filas, hoy=None):
        for f in filas:
            f['estado'] = estado_vacunacion(f['fechaproxima'], hoy)
        return filas

    def listar(self, filtro='', id_animal=None):
        f = f'%{str(filtro).strip()}%'
        filas = self.consultar(
            'SELECT p.idprevenciones,p.idregistro,p.nombre,p.idica,p.enfermedadpreviene,p.vacunaaplicada,p.viaadministracion,p.dosis,'
            'p.fechaapli,p.fechaproxima,p.veteresponsable FROM prevenciones p '
            'WHERE (%s IS NULL OR p.idregistro=%s) AND (p.nombre LIKE %s OR p.vacunaaplicada LIKE %s OR p.enfermedadpreviene LIKE %s OR CAST(p.idica AS CHAR) LIKE %s) '
            'ORDER BY p.fechaapli DESC,p.idprevenciones DESC', (id_animal, id_animal, f, f, f, f))
        return self._con_estado(filas)

    def pendientes(self, dias=30, hoy=None):
        """Vacunas vencidas o que vencen en los próximos `dias`, solo de animales activos y con la última dosis de cada enfermedad."""
        hoy = hoy or date.today()
        filas = self.consultar(
            'SELECT p.idprevenciones,p.idregistro,p.nombre,p.idica,p.enfermedadpreviene,p.vacunaaplicada,p.fechaapli,p.fechaproxima,p.veteresponsable '
            'FROM prevenciones p JOIN registro r ON r.idregistro=p.idregistro AND r.estado_animal=%s '
            'WHERE p.fechaproxima IS NOT NULL AND p.fechaproxima<=%s AND NOT EXISTS ('
            'SELECT 1 FROM prevenciones q WHERE q.idregistro=p.idregistro AND q.enfermedadpreviene=p.enfermedadpreviene '
            'AND (q.fechaapli>p.fechaapli OR (q.fechaapli=p.fechaapli AND q.idprevenciones>p.idprevenciones))) '
            'ORDER BY p.fechaproxima,p.nombre', ('Activo', hoy + timedelta(days=int(dias))))
        return self._con_estado(filas, hoy)

    def insumos_disponibles(self):
        return self.consultar(
            'SELECT i.id_insumo,i.nombre,i.unidad_medida,i.stock_actual FROM insumo i JOIN categoria_insumo c ON c.id_categoria=i.id_categoria '
            'WHERE i.activo=1 AND i.stock_actual>0 ORDER BY c.nombre,i.nombre')

    @staticmethod
    def _revisar_trigger(cur):
        cur.execute("SELECT TRIGGER_NAME FROM information_schema.TRIGGERS WHERE EVENT_OBJECT_SCHEMA=DATABASE() "
                    "AND EVENT_OBJECT_TABLE='prevenciones' AND LOWER(ACTION_STATEMENT) LIKE '%insumo%'")
        t = cur.fetchone()
        if t:
            raise ErrorSanidad(f"La base tiene el trigger '{t['TRIGGER_NAME']}' que ya descuenta insumos al vacunar; "
                               'eliminarlo (DROP TRIGGER) evita descontar dos veces. No se guardó nada.')

    def registrar(self, datos):
        enfermedad, vacuna, via, vet, dosis, aplicacion, proxima = _validar(datos)
        id_animal, id_insumo = datos.get('id_animal'), datos.get('id_insumo')
        if not id_animal:
            raise ErrorSanidad('Seleccione el animal.')
        with errores(), transaccion() as cur:
            cur.execute('SELECT idregistro,nombre,IDICA FROM registro WHERE idregistro=%s AND estado_animal=%s FOR UPDATE', (id_animal, 'Activo'))
            animal = cur.fetchone()
            if not animal:
                raise ErrorSanidad('El animal no existe o no está activo.')
            if id_insumo:
                self._revisar_trigger(cur)
                producto = InsumoDAO._bloquear(cur, id_insumo)
                if producto['stock_actual'] < dosis:
                    raise ErrorSanidad(f"Stock insuficiente. Disponible: {producto['stock_actual']}; dosis requerida: {dosis}.")
            cur.execute('INSERT INTO prevenciones(nombre,idica,idregistro,vacunaaplicada,viaadministracion,dosis,fechaapli,fechaproxima,veteresponsable,enfermedadpreviene) '
                        'VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',
                        (animal['nombre'], animal['IDICA'], id_animal, vacuna, via, dosis, aplicacion, proxima, vet, enfermedad))
            nuevo = cur.lastrowid
            if id_insumo:
                precio = numero(producto['precio_unitario'])
                cur.execute('INSERT INTO uso_insumo(id_insumo,fecha_uso,cantidad,precio_unitario,id_animal,lote,motivo) VALUES(%s,%s,%s,%s,%s,%s,%s)',
                            (id_insumo, aplicacion, dosis, precio, id_animal, f'{PREFIJO_LOTE}{nuevo}', f'Vacunación: {enfermedad}'[:200]))
                cur.execute('UPDATE insumo SET stock_actual=stock_actual-%s WHERE id_insumo=%s', (dosis, id_insumo))
            return nuevo

    def actualizar(self, id_prevencion, datos):
        """Corrige los datos clínicos. No cambia el animal ni el descuento de inventario ya hecho."""
        enfermedad, vacuna, via, vet, dosis, aplicacion, proxima = _validar(datos)
        with errores(), transaccion() as cur:
            cur.execute('UPDATE prevenciones SET vacunaaplicada=%s,viaadministracion=%s,dosis=%s,fechaapli=%s,fechaproxima=%s,veteresponsable=%s,enfermedadpreviene=%s '
                        'WHERE idprevenciones=%s', (vacuna, via, dosis, aplicacion, proxima, vet, enfermedad, id_prevencion))
            cur.execute('SELECT COUNT(*) AS n FROM prevenciones WHERE idprevenciones=%s', (id_prevencion,))
            if not cur.fetchone()['n']:
                raise ErrorSanidad('La vacunación ya no existe.')

    def eliminar(self, id_prevencion):
        """Borra la vacunación y, en la misma transacción, anula el consumo de inventario que generó (el stock vuelve).

        Antes el consumo seguía vigente: el inventario quedaba descontado por una vacunación que ya no existía, a menos
        que alguien lo anulara a mano en Insumos. El consumo no se borra: queda «Anulado» con el motivo, como historial.
        Devuelve cuántos consumos se anularon (0 si no descontó inventario o si ya se había anulado).
        """
        with errores(), transaccion() as cur:
            cur.execute('SELECT idregistro FROM prevenciones WHERE idprevenciones=%s FOR UPDATE', (id_prevencion,))
            prevencion = cur.fetchone()
            if not prevencion:
                raise ErrorSanidad('La vacunación ya no existe.')
            cur.execute('SELECT u.id_uso FROM uso_insumo u LEFT JOIN hinord_anulacion_uso a ON a.id_uso=u.id_uso '
                        'WHERE u.lote=%s AND u.id_animal<=>%s AND a.id_uso IS NULL', (f'{PREFIJO_LOTE}{id_prevencion}', prevencion['idregistro']))
            usos = [f['id_uso'] for f in cur.fetchall()]
            for id_uso in usos:
                InsumoDAO._anular_uso(cur, id_uso, f'Se eliminó la vacunación n.º {id_prevencion}')
            cur.execute('DELETE FROM prevenciones WHERE idprevenciones=%s', (id_prevencion,))
            return len(usos)
