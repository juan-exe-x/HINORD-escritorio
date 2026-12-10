"""Reglas y transacciones de leche. Solo escribe en bases explícitas *_test."""
import os
import random
import unittest
from contextlib import closing
from datetime import date,timedelta
from decimal import Decimal
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from hinord.dao.leche_dao import LecheDAO,ErrorLeche,decimal_valido,rango,normalizar
from hinord.dao.registro_dao import RegistroDAO
from hinord.conexion import conectar

DIAS_POR_PRUEBA=10
LARGO_PERIODO=400   # alcanza para todas las pruebas de IntegracionLeche (cada una usa 10 días)


def periodo_libre(intentos=200):
    """Primer día de un período elegido al azar (1996-2014) sin ordeños ni ventas de leche vigentes.

    Antes las fechas eran fijas (desde 2001-01-01): si la base de pruebas se reutilizaba, las ventas y ordeños que dejó
    una corrida anterior se solapaban con los nuevos y cinco pruebas fallaban sin que hubiera ningún error en el programa.
    """
    azar=random.Random()
    with closing(conectar()) as con,con.cursor() as cur:
        for _ in range(intentos):
            inicio=date(1996,1,1)+timedelta(days=azar.randrange(0,365*19))
            fin=inicio+timedelta(days=LARGO_PERIODO)
            cur.execute('SELECT COUNT(*) AS n FROM produccion_leche p LEFT JOIN hinord_anulacion_produccion_leche a ON a.id_produccion=p.id_produccion '
                        'WHERE a.id_produccion IS NULL AND p.fecha BETWEEN %s AND %s',(inicio,fin))
            ordenos=cur.fetchone()['n']
            cur.execute('SELECT COUNT(*) AS n FROM venta_leche v LEFT JOIN hinord_anulacion_venta_leche a ON a.id_venta=v.id_venta '
                        'WHERE a.id_venta IS NULL AND v.fecha_desde<=%s AND v.fecha_hasta>=%s',(fin,inicio))
            if not ordenos and not cur.fetchone()['n']:
                return inicio
    raise RuntimeError('No se encontró un período libre para las pruebas de leche en la base *_test.')

class ReglasLeche(unittest.TestCase):
    def test_limite_y_precision(self):
        self.assertEqual(decimal_valido('12.50','999999.99'),Decimal('12.50'))
        for n in ['0','-1','NaN','Infinity','0.001','1000000']:
            with self.subTest(n=n),self.assertRaises(ErrorLeche):decimal_valido(n,'999999.99')
    def test_rangos(self):
        with self.assertRaises(ErrorLeche):rango(date.today(),date.today()-timedelta(days=1))
        with self.assertRaises(ErrorLeche):rango(date.today(),date.today()+timedelta(days=1))
    def test_normaliza_legacy(self):
        self.assertEqual(normalizar(' MAÑANA '),'manana')

@unittest.skipUnless(os.environ.get('HINORD_TEST_DB')=='1' and os.environ.get('HINORD_DB_NAME','').endswith('_test'),'Solo base aislada *_test con HINORD_TEST_DB=1')
class IntegracionLeche(unittest.TestCase):
    contador=0
    @classmethod
    def setUpClass(cls):
        cls.inicio=periodo_libre()
    def setUp(self):
        type(self).contador+=1
        self.dia=self.inicio+timedelta(days=type(self).contador*DIAS_POR_PRUEBA)
        self.assertLess(type(self).contador*DIAS_POR_PRUEBA,LARGO_PERIODO-DIAS_POR_PRUEBA)
        self.dao=LecheDAO();self.nombre='LECHE-'+uuid4().hex[:10]
        self.vaca=self.crear_animal('HEMBRA')
    def tearDown(self):
        """Anula lo que dejó la prueba (primero las ventas, después los ordeños): así otra corrida sobre la misma base no
        encuentra ventas ni ordeños vigentes de esta. No se borra nada: queda como historial anulado."""
        desde,hasta=self.dia-timedelta(days=DIAS_POR_PRUEBA//2),self.dia+timedelta(days=DIAS_POR_PRUEBA-1)
        for v in self.dao.ventas(False):
            if v['fecha_desde'] and v['fecha_hasta'] and v['fecha_desde']<=hasta and v['fecha_hasta']>=desde:
                self.dao.anular_venta(v['id_venta'],'Limpieza de la prueba')
        for p in self.dao.produccion(None,None,self.vaca):
            self.dao.anular_produccion(p['id_produccion'],'Limpieza de la prueba')
    def crear_animal(self,sexo):
        idica=int(uuid4().hex[:10],16)
        id=RegistroDAO().guardar(self.nombre,idica,date(1995,1,1),'Holstein',sexo,6,450,'Vaca' if sexo=='HEMBRA' else 'Toro','Activo')
        self.assertGreater(id,0);return id
    def ordeño(self,turno='mañana',litros='10',dia=None):
        return self.dao.registrar(self.vaca,dia or self.dia,turno,litros,'Prueba')
    def venta(self,desde=None,hasta=None,esperados=None):
        return self.dao.vender(desde or self.dia,hasta or self.dia,'2000',self.dia+timedelta(days=2),'Comprador QA',litros_esperados=esperados)

    def test_turnos_separados_y_total_dia(self):
        self.ordeño();self.ordeño('tarde','8.25')
        filas=self.dao.produccion(self.dia,self.dia,self.vaca)
        self.assertEqual(len(filas),2)
        self.assertEqual({f['total_dia'] for f in filas},{Decimal('18.25')})
    def test_duplicado_se_rechaza_sin_sumar(self):
        self.ordeño()
        with self.assertRaises(ErrorLeche):self.ordeño(litros='3')
        self.assertEqual(self.dao.produccion(self.dia,self.dia,self.vaca)[0]['litros'],10)
    def test_concurrencia_registra_un_solo_turno(self):
        def guardar(_):
            try:self.ordeño();return True
            except ErrorLeche:return False
        with ThreadPoolExecutor(max_workers=2) as pool:resultados=list(pool.map(guardar,range(2)))
        self.assertEqual(sum(resultados),1)
    def test_no_machos_ni_inactivos(self):
        macho=self.crear_animal('MACHO')
        with self.assertRaises(ErrorLeche):self.dao.registrar(macho,self.dia,'mañana',10)
        with conectar() as c,c.cursor() as cur:cur.execute("UPDATE registro SET estado_animal='Inactivo' WHERE idregistro=%s",(self.vaca,))
        with self.assertRaises(ErrorLeche):self.ordeño()
    def test_anular_conserva_original_y_admite_corregir(self):
        id=self.ordeño();self.dao.anular_produccion(id,'Corregir litros')
        self.assertEqual(self.dao.produccion(self.dia,self.dia,self.vaca),[])
        with self.assertRaises(ErrorLeche):self.dao.anular_produccion(id,'Otra vez')
        self.ordeño(litros='9')
        filas=self.dao.produccion(self.dia,self.dia,self.vaca,True)
        self.assertEqual(len(filas),2)
        self.assertEqual({f['total_dia'] for f in filas},{Decimal(9)})
    def test_legacy_turno_no_se_duplica(self):
        with conectar() as c,c.cursor() as cur:
            cur.execute('INSERT INTO produccion_leche(idregistro,fecha,litros,turno) VALUES(%s,%s,20,%s)',(self.vaca,self.dia,'mañana'))
        with self.assertRaises(ErrorLeche):self.ordeño()
        self.ordeño('tarde',7)
        self.assertEqual(sum(f['litros'] for f in self.dao.produccion(self.dia,self.dia,self.vaca)),27)
    def test_legacy_turno_truncado_se_protege(self):
        with conectar() as c,c.cursor() as cur:
            cur.execute('INSERT INTO produccion_leche(idregistro,fecha,litros,turno) VALUES(%s,%s,20,%s)',(self.vaca,self.dia,'mañana, ta'))
        with self.assertRaises(ErrorLeche):self.ordeño('tarde')
    def test_venta_recalcula_total_decimal_y_guarda(self):
        self.ordeño(litros='12.50');id=self.venta(esperados='12.50')
        f=next(f for f in self.dao.ventas() if f['id_venta']==id)
        self.assertEqual((f['litros_totales'],f['valor_total']),(Decimal('12.50'),Decimal('25000')))
    def test_venta_sin_produccion_no_se_guarda(self):
        with self.assertRaises(ErrorLeche):self.venta()
    def test_calculo_obsoleto_no_se_guarda(self):
        self.ordeño();self.ordeño('tarde',2)
        with self.assertRaises(ErrorLeche):self.venta(esperados=10)
    def test_ventas_solapadas_se_rechazan(self):
        self.ordeño();self.venta()
        with self.assertRaises(ErrorLeche):self.venta(self.dia-timedelta(days=1),self.dia+timedelta(days=1))
    def test_ventas_concurrentes_solo_guardan_una(self):
        self.ordeño()
        def vender(_):
            try:self.venta();return True
            except ErrorLeche:return False
        with ThreadPoolExecutor(max_workers=2) as pool:resultados=list(pool.map(vender,range(2)))
        self.assertEqual(sum(resultados),1)
    def test_venta_bloquea_cambios_y_anulacion_la_libera(self):
        id_prod=self.ordeño();id_venta=self.venta()
        with self.assertRaises(ErrorLeche):self.dao.anular_produccion(id_prod,'Prueba')
        with self.assertRaises(ErrorLeche):self.ordeño('tarde')
        self.dao.anular_venta(id_venta,'Liquidación incorrecta')
        with self.assertRaises(ErrorLeche):self.dao.anular_venta(id_venta,'Repetida')
        self.dao.anular_produccion(id_prod,'Corregir');self.ordeño(litros=8);id=self.venta(esperados=8)
        self.assertEqual(next(v for v in self.dao.ventas() if v['id_venta']==id)['litros_totales'],8)
    def test_resumen_incluye_animales_ahora_inactivos(self):
        self.ordeño()
        with conectar() as c,c.cursor() as cur:cur.execute("UPDATE registro SET estado_animal='Inactivo' WHERE idregistro=%s",(self.vaca,))
        total,filas=self.dao.calcular_venta(self.dia,self.dia,2000)
        self.assertEqual(total['litros'],10);self.assertEqual(filas[0]['porcentaje'],100)
    def test_precio_y_fechas_invalidos(self):
        self.ordeño()
        with self.assertRaises(ErrorLeche):self.dao.vender(self.dia,self.dia,0,self.dia,'Entidad')
        with self.assertRaises(ErrorLeche):self.dao.vender(self.dia,self.dia,1,self.dia-timedelta(days=1),'Entidad')
        with self.assertRaises(ErrorLeche):self.dao.registrar(self.vaca,self.dia,'desconocido',10)
    def test_valor_venta_no_desborda(self):
        self.ordeño(litros='999999.99')
        with self.assertRaises(ErrorLeche):self.dao.vender(self.dia,self.dia,'99999999.99',self.dia,'Entidad')

    def test_recorrido_pantallas_ordeno_venta_anulacion(self):
        from unittest.mock import patch
        from PySide6.QtCore import QDate
        from hinord.gui.leche import Leche
        from tests.test_leche_gui import app
        with patch('hinord.gui.mensajes.info'),patch('hinord.gui.mensajes.confirmar',return_value=True),patch('hinord.gui.mensajes.error') as error:
            w=Leche();diaria=w.paginas[0]
            diaria.vaca.setCurrentIndex(diaria.vaca.findData(self.vaca))
            q=QDate(self.dia.year,self.dia.month,self.dia.day)
            diaria.fecha.setDate(q);diaria.litros.setValue(12.5);diaria.guardar()
            w.tabs.setCurrentIndex(2);venta=w.paginas[2]
            venta.desde.setDate(q);venta.hasta.setDate(q);venta.precio.setValue(2000);venta.entidad.setText('Cooperativa QA')
            venta.calcular();venta.guardar()
            w.tabs.setCurrentIndex(3);hist=w.paginas[3]
            fila=next(i for i,f in enumerate(hist.filas) if f['fecha_desde']==self.dia)
            self.assertEqual(hist.filas[fila]['valor_total'],Decimal('25000'))
            hist.tabla.selectRow(fila)
            with patch('hinord.gui.leche.QInputDialog.getText',return_value=('Corregir liquidación',True)):hist.anular()
            w.tabs.setCurrentIndex(0);diaria.buscar.setText(self.nombre);diaria.recargar();diaria.tabla.selectRow(0)
            with patch('hinord.gui.leche.QInputDialog.getText',return_value=('Corregir ordeño',True)):diaria.anular()
            self.assertEqual(self.dao.produccion(self.dia,self.dia,self.vaca),[])
            error.assert_not_called();w.close();w.deleteLater();app.processEvents()

    def test_venta_legacy_sin_periodo_se_detecta(self):
        self.ordeño()
        with conectar() as c,c.cursor() as cur:
            cur.execute('INSERT INTO venta_leche(fecha_venta,entidad,precio_litro,litros_totales,valor_total) VALUES(%s,%s,1,1,1)',(self.dia,'QA sin período'))
            id=cur.lastrowid
        try:
            with self.assertRaises(ErrorLeche):self.venta()
        finally:self.dao.anular_venta(id,'Prueba de protección legacy')
