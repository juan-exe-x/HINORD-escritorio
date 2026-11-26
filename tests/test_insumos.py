"""Reglas y transacciones de insumos. Integración solo con base desechable *_test."""
import os
import unittest
from datetime import date,timedelta
from decimal import Decimal
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
from hinord.dao.insumo_dao import InsumoDAO,ErrorInsumo,numero,fecha_valida
from hinord.conexion import conectar

class ReglasInsumos(unittest.TestCase):
    def test_decimales_exactos(self):
        self.assertEqual(numero('1.20')*numero('3'),Decimal('3.60'))
    def test_rechaza_invalidos(self):
        for v in ['NaN','Infinity','-1','0.001','10000000000','texto']:
            with self.subTest(v=v),self.assertRaises(ErrorInsumo):numero(v)
        with self.assertRaises(ErrorInsumo):numero(0,True)
    def test_fecha_futura(self):
        with self.assertRaises(ErrorInsumo):fecha_valida(date.today()+timedelta(days=1))

@unittest.skipUnless(os.environ.get('HINORD_TEST_DB')=='1' and os.environ.get('HINORD_DB_NAME','').endswith('_test'),'Solo base aislada *_test con HINORD_TEST_DB=1')
class IntegracionInsumos(unittest.TestCase):
    def setUp(self):
        self.dao=InsumoDAO();self.prefijo='QA-'+uuid4().hex[:10]
        self.cat=self.dao.categoria_nueva(self.prefijo)
        self.producto=self.crear('producto')

    def crear(self,nombre):
        return self.dao.guardar_insumo(dict(nombre=self.prefijo+nombre,id_categoria=self.cat,unidad_medida='kg',stock_minimo='2',precio_unitario='3.50'))

    def producto_actual(self,id=None):
        return next(f for f in self.dao.inventario(self.prefijo,True) if f['id_insumo']==(id or self.producto))

    def compra(self,cant='10',id=None):
        return self.dao.comprar([dict(id_insumo=id or self.producto,cantidad=cant,precio_unitario='4.25')],date.today(),'Proveedor','F-QA')

    def test_compra_multiple_y_precio(self):
        p2=self.crear('segundo')
        self.dao.comprar([dict(id_insumo=self.producto,cantidad='2.50',precio_unitario='4.25'),dict(id_insumo=p2,cantidad='1',precio_unitario='10')],date.today())
        self.assertEqual(self.producto_actual()['stock_actual'],Decimal('2.50'))
        self.assertEqual(self.producto_actual()['precio_unitario'],Decimal('4.25'))
        filas=[f for f in self.dao.compras() if f['id_insumo'] in (self.producto,p2)]
        self.assertEqual(sum(f['valor_total'] for f in filas),Decimal('20.63'))

    def test_compra_error_revierte_todas_las_lineas(self):
        with self.assertRaises(ErrorInsumo):
            self.dao.comprar([dict(id_insumo=self.producto,cantidad='3',precio_unitario='2'),dict(id_insumo=2147483647,cantidad='1',precio_unitario='2')],date.today())
        self.assertEqual(self.producto_actual()['stock_actual'],0)
        self.assertFalse([f for f in self.dao.compras() if f['id_insumo']==self.producto])

    def test_consumo_sin_stock_no_deja_historial(self):
        with self.assertRaises(ErrorInsumo):self.dao.consumir(self.producto,'1',date.today(),motivo='QA')
        self.assertFalse([f for f in self.dao.usos() if f['id_insumo']==self.producto])

    def test_consumo_y_anulacion_preservan_datos(self):
        self.compra()
        id=self.dao.consumir(self.producto,'2.50',date.today(),lote='Potrero',motivo='Alimento')[0]
        self.assertEqual(self.producto_actual()['stock_actual'],Decimal('7.50'))
        self.dao.anular_uso(id,'Registro duplicado')
        self.assertEqual(self.producto_actual()['stock_actual'],Decimal('10'))
        f=next(f for f in self.dao.usos() if f['id_uso']==id)
        self.assertEqual((f['estado'],f['cantidad'],f['motivo']),('Anulado',Decimal('2.50'),'Alimento'))
        with self.assertRaises(ErrorInsumo):self.dao.anular_uso(id,'Otra vez')
        self.assertEqual(self.producto_actual()['stock_actual'],Decimal('10'))

    def test_herramienta_insuficiente_revierte_consumo_principal(self):
        self.compra();herramienta=self.crear('herramienta')
        with self.assertRaises(ErrorInsumo):self.dao.consumir(self.producto,'1',date.today(),motivo='QA',id_herramienta=herramienta)
        self.assertEqual(self.producto_actual()['stock_actual'],10)
        self.assertFalse([f for f in self.dao.usos() if f['id_insumo']==self.producto])

    def test_herramienta_registra_dos_movimientos(self):
        self.compra();h=self.crear('herramienta');self.compra('3',h)
        ids=self.dao.consumir(self.producto,'2',date.today(),motivo='Aplicación',id_herramienta=h)
        self.assertEqual(len(ids),2)
        self.assertEqual(self.producto_actual(h)['stock_actual'],2)
        self.assertEqual(self.producto_actual()['stock_actual'],8)

    def test_consumos_concurrentes_no_producen_stock_negativo(self):
        self.compra('1')
        def consumir(_):
            try:self.dao.consumir(self.producto,'1',date.today(),motivo='Concurrente');return True
            except ErrorInsumo:return False
        with ThreadPoolExecutor(max_workers=2) as pool:resultados=list(pool.map(consumir,range(2)))
        self.assertEqual(sum(resultados),1)
        self.assertEqual(self.producto_actual()['stock_actual'],0)

    def test_desactivar_conserva_historial_y_bloquea_compra(self):
        self.compra();self.dao.activar(self.producto,False)
        with self.assertRaises(ErrorInsumo):self.compra()
        self.assertEqual(self.producto_actual()['stock_actual'],10)
        self.assertEqual(len([f for f in self.dao.compras() if f['id_insumo']==self.producto]),1)
        self.dao.activar(self.producto,True)

    def test_edicion_no_cambia_stock_y_unidad_con_movimientos_se_bloquea(self):
        self.compra()
        d=dict(nombre=self.prefijo+'editado',id_categoria=self.cat,unidad_medida='kg',stock_minimo=1,precio_unitario=5)
        self.dao.guardar_insumo(d,self.producto)
        self.assertEqual(self.producto_actual()['stock_actual'],10)
        d['unidad_medida']='litro'
        with self.assertRaises(ErrorInsumo):self.dao.guardar_insumo(d,self.producto)

    def test_catalogo_crea_producto_y_categoria_sin_duplicarlo(self):
        with conectar() as con,con.cursor() as cur:
            cur.execute('INSERT INTO catalogo_insumos_predefinidos(nombre,unidad_medida,precio_sugerido,categoria_sugerida,activo) VALUES(%s,%s,%s,%s,1)',(self.prefijo+'catalogo','ml',1,self.prefijo+'catalogo'))
            id=cur.lastrowid
        linea=dict(id_catalogo=id,cantidad='2',precio_unitario='1.50')
        self.dao.comprar([linea],date.today());self.dao.comprar([linea],date.today())
        filas=[f for f in self.dao.inventario(self.prefijo) if f['nombre']==self.prefijo+'catalogo']
        self.assertEqual(len(filas),1);self.assertEqual(filas[0]['stock_actual'],4)

    def test_filtros_fechas_y_estadisticas(self):
        self.compra()
        self.assertFalse(self.dao.compras(date.today()+timedelta(days=1),date.today()+timedelta(days=2)))
        with self.assertRaises(ErrorInsumo):self.dao.compras(date.today(),date.today()-timedelta(days=1))
        t,filas=self.dao.estadisticas()
        self.assertGreaterEqual(t['hoy'],Decimal('42.50'))
        f=next(f for f in filas if f['producto']==self.prefijo+'producto')
        self.assertEqual(f['inversion'],Decimal('42.50'))

    def test_gasto_animal_excluye_anulados(self):
        # IDICA único para no interferir con las pruebas previas.
        from hinord.dao.registro_dao import RegistroDAO
        from random import randrange
        animal=RegistroDAO().guardar(self.prefijo,randrange(600000000000,700000000000),date(2020,1,1),'Holstein','HEMBRA',6,450,'Vaca','Activo')
        self.assertGreater(animal,0);self.compra()
        id=self.dao.consumir(self.producto,'2',date.today(),id_animal=animal,motivo='QA')[0]
        self.assertEqual(self.dao.gasto_animal(animal),Decimal('8.50'))
        self.dao.anular_uso(id,'QA')
        self.assertEqual(self.dao.gasto_animal(animal),0)

    def test_recorrido_real_pantallas_compra_consumo_anulacion(self):
        from unittest.mock import patch
        from hinord.gui.insumos import Insumos
        from tests.test_insumos_gui import app
        with patch('hinord.gui.mensajes.info'),patch('hinord.gui.mensajes.confirmar',return_value=True),patch('hinord.gui.mensajes.error') as error:
            w=Insumos()
            compra=w.paginas[1]
            indice=next(i for i in range(1,compra.producto.count()) if compra.producto.itemData(i).get('id_insumo')==self.producto)
            compra.producto.setCurrentIndex(indice);compra.cantidad.setValue(5);compra.precio.setValue(8);compra.agregar();compra.guardar()
            self.assertEqual(self.producto_actual()['stock_actual'],5)
            w.tabs.setCurrentIndex(3)
            consumo=w.paginas[3]
            indice=next(i for i in range(1,consumo.producto.count()) if consumo.producto.itemData(i)['id_insumo']==self.producto)
            consumo.producto.setCurrentIndex(indice);consumo.cantidad.setValue(2);consumo.motivo.setText('Alimentación');consumo.guardar()
            self.assertEqual(self.producto_actual()['stock_actual'],3)
            fila=next(i for i,f in enumerate(consumo.filas) if f['id_insumo']==self.producto)
            consumo.tabla.selectRow(fila)
            with patch('hinord.gui.insumos.QInputDialog.getText',return_value=('Corregir prueba',True)):consumo.anular()
            self.assertEqual(self.producto_actual()['stock_actual'],5)
            error.assert_not_called()
            w.close();w.deleteLater();app.processEvents()
