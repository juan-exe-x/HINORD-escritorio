"""Pantallas MDI de ordeños diarios y liquidación de ventas de leche por período."""
from datetime import date
from decimal import Decimal
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QWidget,QVBoxLayout,QTabWidget,QLabel,QLineEdit,QCheckBox,QInputDialog
from .insumos import Pagina,selector,importe,dinero
from .reproduccion import fecha,ESTILO_REPRODUCCION
from . import mensajes
from ..dao.leche_dao import LecheDAO,TURNOS

ETIQUETAS={'idica':'IDICA','animal':'Animal','fecha':'Fecha','turno':'Turno','litros':'Litros',
 'total_dia':'Total animal / día (L)','fecha_venta':'Fecha de venta','fecha_desde':'Desde','fecha_hasta':'Hasta',
 'precio_litro':'Precio / litro ($)','litros_totales':'Litros vendidos','valor_total':'Valor de venta ($)',
 'valor_estimado':'Valor estimado ($)','porcentaje':'Participación (%)','motivo_anulacion':'Motivo de anulación'}

class PaginaLeche(Pagina):
    def __init__(self,titulo,dao):
        super().__init__(titulo,dao)
        self.layout.itemAt(1).widget().setText('HINORD · Ordeños, producción por animal y ventas de leche')

    def mostrar(self,filas,columnas):
        super().mostrar(filas,columnas)
        self.tabla.setHorizontalHeaderLabels([ETIQUETAS.get(c,c.replace('_',' ').capitalize()) for c in columnas])
        self.tabla.resizeColumnsToContents()
        for j,c in enumerate(columnas):
            if not self.tabla.isColumnHidden(j):self.tabla.setColumnWidth(j,min(310,max(115,self.tabla.columnWidth(j)+12)))

    def mes_actual(self):
        self.desde.setDate(QDate.currentDate().addDays(1-QDate.currentDate().day()))
        self.hasta.setDate(QDate.currentDate())


class ProduccionDiaria(PaginaLeche):
    def __init__(self,dao):
        super().__init__('Registro de leche diaria',dao)
        self.vaca=selector();self.fecha=fecha();self.turno=selector();self.turno.addItems(TURNOS)
        self.litros=importe();self.litros.setMaximum(999999.99)
        self.obs=QLineEdit();self.obs.setMaxLength(255)
        self.buscar=QLineEdit();self.buscar.setPlaceholderText('Nombre o IDICA en historial')
        self.solo_vaca=QCheckBox('Solo la vaca seleccionada')
        self.ver_anulados=QCheckBox('Mostrar también anulados')
        self.rango=QCheckBox('Filtrar por fechas')
        self.desde=fecha();self.hasta=fecha();self.mes_actual()
        for label,w in [('Vaca',self.vaca),('Fecha del ordeño',self.fecha),('Turno',self.turno),('Litros',self.litros),
                        ('Observaciones',self.obs),('Buscar historial',self.buscar),('',self.solo_vaca),('',self.ver_anulados),('',self.rango),('Desde',self.desde),('Hasta',self.hasta)]:self.form.addRow(label,w)
        aviso=QLabel('Un registro por vaca, fecha y turno.\nPara corregir, anule el registro y cree uno nuevo.');aviso.setWordWrap(True);self.form.addRow(aviso)
        self.boton('Registrar ordeño',self.guardar)
        self.boton('Anular ordeño seleccionado',self.anular)
        self.boton('Actualizar historial',self.recargar)
        self.buscar.returnPressed.connect(lambda:self.ejecutar(self.recargar))
        self.recargar()

    def guardar(self):
        if not self.vaca.currentData():raise ValueError('Seleccione una vaca.')
        if self.litros.value()<=0:raise ValueError('Indique los litros producidos.')
        if not mensajes.confirmar(self,'Confirmar ordeño',f'¿Registrar {self.litros.value():.2f} litros de {self.vaca.currentText()} en el turno {self.turno.currentText()}?'):return
        self.dao.registrar(self.vaca.currentData(),self.fecha.date().toPython(),self.turno.currentText(),str(self.litros.value()),self.obs.text())
        self.litros.setValue(0);self.obs.clear();self.recargar();self.avisar('Ordeño registrado. No se acumulan automáticamente entradas repetidas del mismo turno.')

    def anular(self):
        f=self.seleccionado()
        if f['estado']=='Anulado':raise ValueError('Este ordeño ya está anulado.')
        motivo,ok=QInputDialog.getText(self,'Anular ordeño',f"Se excluirán {f['litros']} litros de los totales sin borrar el registro.\nMotivo:")
        if ok:self.dao.anular_produccion(f['id_produccion'],motivo);self.recargar();self.avisar('Ordeño anulado. Se conserva su historial.')

    def recargar(self):
        id=self.vaca.currentData();self.vaca.clear();self.vaca.addItem('Seleccione una vaca…',None)
        for v in self.dao.vacas():self.vaca.addItem(f"{v['nombre']} · {v['IDICA']}",v['idregistro'])
        self.vaca.setCurrentIndex(max(0,self.vaca.findData(id)))
        if self.solo_vaca.isChecked() and not self.vaca.currentData():raise ValueError('Seleccione una vaca para filtrar.')
        filas=self.dao.produccion(self.desde.date().toPython() if self.rango.isChecked() else None,self.hasta.date().toPython() if self.rango.isChecked() else None,self.vaca.currentData() if self.solo_vaca.isChecked() else None,self.ver_anulados.isChecked())
        filtro=self.buscar.text().strip().casefold()
        if filtro:filas=[f for f in filas if filtro in f['animal'].casefold() or filtro in str(f['idica'])]
        self.mostrar(filas,['id_produccion','animal','idica','fecha','turno','litros','total_dia','estado','observaciones','motivo_anulacion'])
        total=sum((f['litros'] for f in filas if f['estado']=='Vigente'),Decimal(0))
        self.resumen.setText(f'{len(filas)} registro(s) · {total:,.2f} L vigentes en la consulta')


class ResumenLeche(PaginaLeche):
    def __init__(self,dao):
        super().__init__('Resumen de producción de leche',dao)
        self.desde=fecha();self.hasta=fecha();self.mes_actual()
        self.precio=importe();self.precio.setMaximum(99999999.99);self.precio.setValue(1)
        self.form.addRow('Desde',self.desde);self.form.addRow('Hasta',self.hasta)
        self.form.addRow('Precio de referencia / L',self.precio)
        self.kpis={k:QLabel() for k in ('hoy','semana','mes')}
        for k,w in self.kpis.items():
            w.setStyleSheet('font-size: 18px; font-weight: 700; color: #08652a;')
            self.form.addRow({'hoy':'Litros de hoy','semana':'Esta semana','mes':'Este mes'}[k],w)
        ayuda=QLabel('Los indicadores corresponden al hato completo.\nLa tabla usa el rango seleccionado.\nEl valor estimado no registra una venta.');ayuda.setWordWrap(True);self.form.addRow(ayuda)
        self.boton('Consultar producción',self.recargar)
        self.boton('Seleccionar mes actual',self.mes_actual)
        self.recargar()

    def recargar(self):
        total,filas=self.dao.calcular_venta(self.desde.date().toPython(),self.hasta.date().toPython(),str(self.precio.value()))
        self.mostrar(filas,['idregistro','animal','idica','litros','valor_estimado','porcentaje'])
        self.tabla.setColumnHidden(0,True)
        self.resumen.setText(f"{total['animales']} animal(es) · {total['litros']:,.2f} L · Valor estimado: {dinero(total['valor'])}")
        for k,v in self.dao.estadisticas().items():self.kpis[k].setText(f'{v:,.2f} L')


class VentaLeche(PaginaLeche):
    def __init__(self,dao):
        super().__init__('Venta de leche por período',dao)
        self.desde=fecha();self.hasta=fecha();self.mes_actual()
        self.precio=importe();self.precio.setMaximum(99999999.99)
        self.fecha_venta=fecha();self.entidad=QLineEdit();self.entidad.setMaxLength(100)
        self.obs=QLineEdit();self.obs.setMaxLength(255)
        self.calculo=None
        for label,w in [('Desde',self.desde),('Hasta',self.hasta),('Precio por litro',self.precio),('Fecha de venta',self.fecha_venta),('Comprador / entidad',self.entidad),('Observaciones',self.obs)]:self.form.addRow(label,w)
        aviso=QLabel('La venta comprende toda la producción vigente del período.\nNo se permite solapar ventas vigentes.\nRevise el cálculo antes de confirmar.');aviso.setWordWrap(True);self.form.addRow(aviso)
        self.boton('Calcular venta',self.calcular)
        self.btn_guardar=self.boton('Registrar venta',self.guardar);self.btn_guardar.setEnabled(False)
        self.boton('Nueva venta',self.nueva)
        for w in [self.desde,self.hasta]:w.dateChanged.connect(self.invalidar)
        self.precio.valueChanged.connect(self.invalidar)
        self.recargar()

    def invalidar(self,*_):
        self.calculo=None;self.btn_guardar.setEnabled(False)
        self.mostrar([],['animal','idica','litros','valor_estimado','porcentaje'])
        self.resumen.setText('Seleccione el período y el precio. Luego pulse Calcular venta.')

    def firma(self):return (self.desde.date().toPython(),self.hasta.date().toPython(),str(self.precio.value()))

    def calcular(self):
        self.invalidar()
        total,filas=self.dao.calcular_venta(*self.firma())
        if total['litros']<=0:raise ValueError('No hay producción vigente en ese período.')
        self.calculo=(self.firma(),total)
        self.mostrar(filas,['idregistro','animal','idica','litros','valor_estimado','porcentaje']);self.tabla.setColumnHidden(0,True)
        self.resumen.setText(f"{total['litros']:,.2f} L · Total de venta: {dinero(total['valor'])}")
        self.btn_guardar.setEnabled(True)

    def guardar(self):
        if not self.calculo or self.calculo[0]!=self.firma():raise ValueError('Calcule y revise la venta antes de guardarla.')
        total=self.calculo[1]
        if not self.entidad.text().strip():raise ValueError('Indique el comprador o entidad.')
        if not mensajes.confirmar(self,'Confirmar venta',f"¿Registrar {total['litros']} litros por {dinero(total['valor'])} a {self.entidad.text().strip()}?"):return
        self.dao.vender(*self.firma(),self.fecha_venta.date().toPython(),self.entidad.text(),self.obs.text(),litros_esperados=total['litros'])
        self.nueva();self.avisar('Venta guardada. El período queda protegido contra cambios de producción hasta anular la venta.')

    def nueva(self):
        self.entidad.clear();self.obs.clear();self.invalidar()

    def recargar(self):self.invalidar()


class HistorialVentasLeche(PaginaLeche):
    def __init__(self,dao):
        super().__init__('Historial de ventas de leche',dao)
        self.ver_anuladas=QCheckBox('Mostrar también anuladas');self.ver_anuladas.setChecked(True)
        self.form.addRow(self.ver_anuladas)
        self.boton('Actualizar ventas',self.recargar)
        self.boton('Anular venta seleccionada',self.anular)
        ayuda=QLabel('La anulación conserva la venta original y libera el período para corregir o liquidar de nuevo.');ayuda.setWordWrap(True);self.form.addRow(ayuda)
        self.recargar()

    def anular(self):
        f=self.seleccionado()
        if f['estado']=='Anulada':raise ValueError('La venta ya está anulada.')
        motivo,ok=QInputDialog.getText(self,'Anular venta',f"Venta a {f['entidad']} por {dinero(f['valor_total'])}.\nMotivo de la anulación:")
        if ok:self.dao.anular_venta(f['id_venta'],motivo);self.recargar();self.avisar('Venta anulada sin borrar sus datos.')

    def recargar(self):
        filas=self.dao.ventas(self.ver_anuladas.isChecked())
        self.mostrar(filas,['id_venta','fecha_venta','fecha_desde','fecha_hasta','entidad','precio_litro','litros_totales','valor_total','estado','observaciones','motivo_anulacion'])
        total=sum((f['valor_total'] for f in filas if f['estado']=='Vigente'),Decimal(0))
        self.resumen.setText(f'{len(filas)} venta(s) · Valor vigente: {dinero(total)}')


class Leche(QWidget):
    def __init__(self):
        super().__init__();self.setWindowTitle('Producción y ventas de leche');self.setStyleSheet(ESTILO_REPRODUCCION + 'QPushButton:disabled { background: #dce6df; color: #7c8d81; }')
        layout=QVBoxLayout(self);layout.setContentsMargins(0,14,0,0);self.tabs=QTabWidget();layout.addWidget(self.tabs)
        self.dao=LecheDAO();self.paginas=[]
        for titulo,clase in [('Leche diaria',ProduccionDiaria),('Resumen',ResumenLeche),('Registrar venta',VentaLeche),('Historial de ventas',HistorialVentasLeche)]:
            pagina=clase(self.dao);self.paginas.append(pagina);self.tabs.addTab(pagina,titulo)
        self.tabs.currentChanged.connect(lambda _:self.ejecutar(self.recargar))

    def ejecutar(self,funcion):self.paginas[self.tabs.currentIndex()].ejecutar(funcion)
    def recargar(self):self.paginas[self.tabs.currentIndex()].recargar()
