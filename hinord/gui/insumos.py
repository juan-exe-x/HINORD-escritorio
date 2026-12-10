"""Módulo MDI de insumos: inventario, compras por factura, consumos y estadísticas."""
from decimal import Decimal
from datetime import date, datetime
from PySide6.QtCore import QDate
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QTabWidget,QLineEdit,QComboBox,QDoubleSpinBox,
    QCheckBox,QLabel,QInputDialog,QAbstractItemView,QSizePolicy,QLayout)
from .reproduccion import Pantalla, fecha, rellenar, ESTILO_REPRODUCCION
from . import mensajes
from ..dao.insumo_dao import InsumoDAO, numero, total_linea
from ..dao.registro_dao import RegistroDAO

ETIQUETAS={'stock_actual':'Disponible','stock_minimo':'Stock mínimo','precio_unitario':'Precio unitario ($)',
    'unidad_medida':'Unidad','nombre':'Producto','categoria':'Categoría','activo':'Activo',
    'estado_stock':'Inventario','cantidad':'Cantidad','subtotal':'Subtotal ($)','valor_total':'Total ($)',
    'fecha_compra':'Fecha de compra','fecha_uso':'Fecha del consumo','inversion':'Inversión ($)',
    'motivo_anulacion':'Motivo de anulación','compras':'Compras','precio_sugerido':'Precio sugerido ($)'}


def selector():
    w=QComboBox()
    w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    w.setMinimumContentsLength(10)
    w.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
    w.setMinimumWidth(0)
    return w


def importe():
    w=QDoubleSpinBox();w.setDecimals(2);w.setRange(0,9999999999.99);w.setSingleStep(1)
    w.setGroupSeparatorShown(True)
    return w


def dinero(valor):
    return '$ '+format(Decimal(str(valor)),',.2f').replace(',','X').replace('.',',').replace('X','.')


class Pagina(Pantalla):
    def __init__(self,titulo,dao):
        super().__init__(titulo)
        self.dao=dao
        self.form.setSizeConstraint(QLayout.SetMinimumSize)
        self.layout.itemAt(1).widget().setText('HINORD · Compras, inventario y consumo de insumos')
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)

    def mostrar(self,filas,columnas):
        self.tabla.blockSignals(True)
        try:
            super().mostrar(filas,columnas)
            self.tabla.setHorizontalHeaderLabels([ETIQUETAS.get(c,c.replace('_',' ').capitalize()) for c in columnas])
            for i,f in enumerate(filas):
                for j,c in enumerate(columnas):
                    v=f.get(c)
                    if isinstance(v,Decimal): self.tabla.item(i,j).setText(f'{v:,.2f}')
                    elif isinstance(v,datetime): self.tabla.item(i,j).setText(v.strftime('%d/%m/%Y %H:%M'))
                    elif isinstance(v,date): self.tabla.item(i,j).setText(v.strftime('%d/%m/%Y'))
                    elif c=='activo': self.tabla.item(i,j).setText('Sí' if v else 'No')
                    if c=='estado_stock' and v!='Disponible':
                        self.tabla.item(i,j).setForeground(QColor('#a55910' if v=='Bajo stock' else '#b42e2e'))
            self.tabla.resizeColumnsToContents()
            for j,c in enumerate(columnas):
                if not self.tabla.isColumnHidden(j):
                    self.tabla.setColumnWidth(j,min(320,max(115,self.tabla.columnWidth(j)+12)))
            self.tabla.clearSelection()
            self.tabla.setCurrentCell(-1,-1)
        finally:
            self.tabla.blockSignals(False)

    def avisar(self,texto):
        mensajes.info(self,'Insumos',texto)


class Inventario(Pagina):
    def __init__(self,dao):
        super().__init__('Inventario de insumos',dao)
        self.id_insumo=None
        self.buscar=QLineEdit();self.buscar.setPlaceholderText('Producto o categoría')
        self.inactivos=QCheckBox('Mostrar también inactivos')
        self.nombre=QLineEdit();self.nombre.setMaxLength(100)
        self.categoria=selector();self.unidad=QLineEdit();self.unidad.setMaxLength(30)
        self.descripcion=QLineEdit();self.descripcion.setMaxLength(200)
        self.precio=importe();self.minimo=importe()
        for label,w in [('Buscar',self.buscar),('',self.inactivos),('Nombre',self.nombre),('Categoría',self.categoria),
                        ('Unidad',self.unidad),('Descripción',self.descripcion),('Precio vigente',self.precio),('Stock mínimo',self.minimo)]:self.form.addRow(label,w)
        ayuda=QLabel('Las existencias se registran mediante compras y consumos.');ayuda.setWordWrap(True);self.form.addRow(ayuda)
        self.boton('Buscar / actualizar',self.recargar)
        self.boton('Nuevo producto',self.nuevo)
        self.boton('Guardar producto',self.guardar)
        self.boton('Crear categoría',self.nueva_categoria)
        self.boton('Activar / desactivar seleccionado',self.activar)
        self.tabla.itemSelectionChanged.connect(self.cargar)
        self.buscar.returnPressed.connect(lambda:self.ejecutar(self.recargar))
        self.recargar();self.nuevo()

    def nuevo(self):
        self.id_insumo=None
        for w in [self.nombre,self.unidad,self.descripcion]:w.clear()
        self.precio.setValue(0);self.minimo.setValue(0)
        self.categoria.setCurrentIndex(0)
        self.tabla.clearSelection()
        self.titulo_form.setText('Nuevo producto')

    def cargar(self):
        if not self.tabla.selectedItems():return
        f=self.seleccionado();self.id_insumo=f['id_insumo']
        self.nombre.setText(f['nombre']);self.unidad.setText(f['unidad_medida'] or '')
        self.descripcion.setText(f['descripcion'] or '')
        self.categoria.setCurrentIndex(self.categoria.findData(f['id_categoria']))
        self.precio.setValue(float(f['precio_unitario']));self.minimo.setValue(float(f['stock_minimo']))
        self.titulo_form.setText('Editar producto seleccionado')

    def guardar(self):
        self.dao.guardar_insumo(dict(nombre=self.nombre.text(),unidad_medida=self.unidad.text(),
            descripcion=self.descripcion.text(),id_categoria=self.categoria.currentData(),
            precio_unitario=str(self.precio.value()),stock_minimo=str(self.minimo.value())),self.id_insumo)
        self.recargar();self.nuevo();self.avisar('Producto guardado. El stock se conserva; use Compras para agregar existencias.')

    def nueva_categoria(self):
        nombre,ok=QInputDialog.getText(self,'Categoría','Nombre de la categoría:')
        if ok:
            id=self.dao.categoria_nueva(nombre);self.recargar();self.categoria.setCurrentIndex(self.categoria.findData(id))

    def activar(self):
        f=self.seleccionado();accion='desactivar' if f['activo'] else 'activar'
        if mensajes.confirmar(self,'Insumos',f"¿Desea {accion} {f['nombre']}? Se conserva todo el historial."):
            self.dao.activar(f['id_insumo'],not f['activo']);self.recargar();self.nuevo()

    def recargar(self):
        """Actualiza la lista sin tocar el formulario: antes llamaba a nuevo() y la recarga automática por
        sincronización borraba el producto que se estaba escribiendo."""
        rellenar(self.categoria,[(c['nombre'],c['id_categoria']) for c in self.dao.categorias()])
        filas=self.dao.inventario(self.buscar.text(),self.inactivos.isChecked())
        activos=[f for f in filas if f['activo']]
        bajos=agotados=0
        for f in filas:
            f['estado_stock']='Agotado' if f['stock_actual']<=0 else 'Bajo stock' if f['stock_actual']<=f['stock_minimo'] else 'Disponible'
            if f['activo']:
                agotados+=f['stock_actual']<=0
                bajos+=0<f['stock_actual']<=f['stock_minimo']
        self.mostrar(filas,['id_insumo','nombre','categoria','stock_actual','unidad_medida','stock_minimo','precio_unitario','estado_stock','activo'])
        self.resumen.setText(f'{len(activos)} productos activos · {bajos} con stock bajo · {agotados} agotados (filtro actual)')


class Compras(Pagina):
    def __init__(self,dao):
        super().__init__('Registrar compra de insumos',dao)
        self.carrito=[];self.producto=selector();self.cantidad=importe();self.precio=importe()
        self.fecha=fecha();self.proveedor=QLineEdit();self.factura=QLineEdit();self.obs=QLineEdit()
        self.proveedor.setMaxLength(100);self.factura.setMaxLength(40);self.obs.setMaxLength(255)
        for label,w in [('Producto',self.producto),('Cantidad',self.cantidad),('Precio unitario',self.precio),
                        ('Fecha',self.fecha),('Proveedor',self.proveedor),('Factura',self.factura),('Observaciones',self.obs)]:self.form.addRow(label,w)
        self.ayuda=QLabel('Seleccione un producto existente o uno del catálogo.\nRevise el precio antes de agregarlo a la compra.')
        self.ayuda.setWordWrap(True);self.ayuda.setMinimumHeight(64);self.form.addRow(self.ayuda)
        self.boton('Agregar a la compra',self.agregar)
        self.boton('Quitar fila seleccionada',self.quitar)
        self.boton('Registrar compra completa',self.guardar)
        self.boton('Actualizar productos',self.recargar)
        self.producto.currentIndexChanged.connect(self.precio_sugerido)
        self.recargar()

    def precio_sugerido(self):
        p=self.producto.currentData()
        self.precio.setValue(float(p.get('precio_unitario',p.get('precio_sugerido',0)) or 0) if p else 0)
        if p:self.ayuda.setText('Unidad: '+str(p.get('unidad_medida') or '')+'\n'+str(p.get('uso_recomendado') or 'El precio de la última línea guardada será el precio vigente.'))

    def agregar(self):
        p=self.producto.currentData()
        if not p:raise ValueError('Seleccione un producto.')
        cantidad=numero(str(self.cantidad.value()),True);precio=numero(str(self.precio.value()))
        subtotal=total_linea(cantidad,precio)
        l=dict(producto=p['nombre'],unidad_medida=p['unidad_medida'],cantidad=cantidad,precio_unitario=precio,subtotal=subtotal)
        l['id_insumo' if 'id_insumo' in p else 'id_catalogo']=p.get('id_insumo',p.get('id'))
        self.carrito.append(l);self.cantidad.setValue(0);self.ver_carrito()

    def ver_carrito(self):
        self.mostrar(self.carrito,['producto','unidad_medida','cantidad','precio_unitario','subtotal'])
        self.resumen.setText(f'{len(self.carrito)} producto(s) · Total de compra: {dinero(sum((l["subtotal"] for l in self.carrito),Decimal(0)))}')

    def quitar(self):
        self.seleccionado();self.carrito.pop(self.tabla.currentRow());self.ver_carrito()

    def guardar(self):
        if not self.carrito:raise ValueError('Agregue al menos un producto a la compra.')
        total=dinero(sum((l['subtotal'] for l in self.carrito),Decimal(0)))
        if not mensajes.confirmar(self,'Confirmar compra',f'¿Guardar {len(self.carrito)} línea(s) por {total}? Todas se sumarán al inventario.'):return
        self.dao.comprar(self.carrito,self.fecha.date().toPython(),self.proveedor.text(),self.factura.text(),self.obs.text())
        self.carrito.clear();self.factura.clear();self.obs.clear();self.producto.setCurrentIndex(0);self.recargar()
        self.avisar('Compra registrada. Se actualizaron existencias y precios. Consulte el historial de compras.')

    def recargar(self):
        # Se conserva el producto elegido (por su id) sin volver a sugerir el precio: no se pisa el que escribió el usuario.
        rellenar(self.producto,[('Inventario · '+p['nombre']+' · '+p['unidad_medida'],p) for p in self.dao.inventario()]+
                 [('Catálogo · '+p['nombre']+' · '+str(p['unidad_medida'] or ''),p) for p in self.dao.catalogo()],
                 clave=lambda p:('inventario',p['id_insumo']) if 'id_insumo' in p else ('catalogo',p.get('id')))
        self.ver_carrito()


class HistorialCompras(Pagina):
    def __init__(self,dao):
        super().__init__('Historial de compras',dao)
        self.desde=fecha();self.hasta=fecha();self.filtrar=QCheckBox('Aplicar rango de fechas')
        self.form.addRow(self.filtrar);self.form.addRow('Desde',self.desde);self.form.addRow('Hasta',self.hasta)
        self.boton('Consultar compras',self.recargar);self.recargar()

    def recargar(self):
        filas=self.dao.compras(self.desde.date().toPython() if self.filtrar.isChecked() else None,self.hasta.date().toPython() if self.filtrar.isChecked() else None)
        self.mostrar(filas,['id_compra','fecha_compra','producto','cantidad','unidad_medida','precio_unitario','valor_total','proveedor','factura','observaciones'])
        self.resumen.setText(f'{len(filas)} línea(s) de compra · Total: {dinero(sum((f["valor_total"] for f in filas),Decimal(0)))}')


class Consumos(Pagina):
    def __init__(self,dao):
        super().__init__('Consumos de insumos',dao)
        self.producto=selector();self.herramienta=selector();self.animal=selector()
        self.cantidad=importe();self.fecha=fecha();self.lote=QLineEdit();self.motivo=QLineEdit()
        self.lote.setMaxLength(40);self.motivo.setMaxLength(200)
        self.detalle=QLabel();self.detalle.setWordWrap(True)
        for label,w in [('Producto',self.producto),('',self.detalle),('Cantidad',self.cantidad),('Fecha',self.fecha),
                        ('Animal (opcional)',self.animal),('Lote / potrero',self.lote),('Motivo',self.motivo),('Herramienta adicional',self.herramienta)]:self.form.addRow(label,w)
        aviso=QLabel('La herramienta descuenta 1 unidad y crea su propio consumo.\nCada fila se anula por separado, conservando su historial.')
        aviso.setWordWrap(True);self.form.addRow(aviso)
        self.filtrar_animal=QCheckBox('Filtrar historial por el animal seleccionado')
        self.form.addRow(self.filtrar_animal)
        self.boton('Registrar consumo',self.guardar)
        self.boton('Anular consumo seleccionado',self.anular)
        self.boton('Actualizar historial',self.recargar)
        self.producto.currentIndexChanged.connect(self.actualizar_detalle)
        self.recargar()

    def actualizar_detalle(self):
        p=self.producto.currentData()
        self.detalle.setText(f"Disponible: {p['stock_actual']} {p['unidad_medida']} · Precio: {dinero(p['precio_unitario'])}" if p else 'El precio del consumo se toma del inventario al guardar.')

    def guardar(self):
        p=self.producto.currentData()
        if not p:raise ValueError('Seleccione un producto.')
        cantidad=numero(str(self.cantidad.value()),True)
        if not mensajes.confirmar(self,'Confirmar consumo',f"¿Descontar {cantidad} {p['unidad_medida']} de {p['nombre']}?"+(' También se descontará 1 unidad de la herramienta.' if self.herramienta.currentData() else '')):return
        ids=self.dao.consumir(p['id_insumo'],cantidad,self.fecha.date().toPython(),self.animal.currentData(),self.lote.text(),self.motivo.text(),self.herramienta.currentData())
        self.cantidad.setValue(0);self.motivo.clear();self.producto.setCurrentIndex(0);self.herramienta.setCurrentIndex(0);self.recargar()
        self.avisar(f'Se guardaron {len(ids)} consumo(s) y se actualizó el inventario.')

    def anular(self):
        f=self.seleccionado()
        if f['estado']=='Anulado':raise ValueError('El consumo ya está anulado.')
        motivo,ok=QInputDialog.getText(self,'Anular consumo',f"Se devolverán {f['cantidad']} {f['unidad_medida']} al inventario.\nMotivo de la anulación:")
        if ok:self.dao.anular_uso(f['id_uso'],motivo);self.recargar();self.avisar('Consumo anulado. Se devolvió el stock y se conservó el registro original.')

    def recargar(self):
        # Se conservan producto, herramienta y animal elegidos; el detalle se recalcula con el stock nuevo.
        inventario=self.dao.inventario()
        rellenar(self.producto,[(p['nombre']+' · '+p['unidad_medida'],p) for p in inventario],clave=lambda p:p['id_insumo'])
        rellenar(self.herramienta,[(p['nombre']+' · '+p['unidad_medida'],p['id_insumo']) for p in inventario],vacio='Sin herramienta adicional')
        rellenar(self.animal,[(f'{a.nombre} · {a.idica}',a.idregistro) for a in RegistroDAO().listar(limite=100000) if a.estado_animal=='Activo'],
                 vacio='Finca / lote, sin animal')
        self.actualizar_detalle()
        if self.filtrar_animal.isChecked() and not self.animal.currentData():raise ValueError('Seleccione un animal para filtrar su historial.')
        filas=self.dao.usos(id_animal=self.animal.currentData() if self.filtrar_animal.isChecked() else None)
        self.mostrar(filas,['id_uso','fecha_uso','producto','cantidad','unidad_medida','precio_unitario','valor_total','animal','lote','motivo','estado','motivo_anulacion'])
        vigentes=[f for f in filas if f['estado']=='Vigente']
        self.resumen.setText(f'{len(vigentes)} consumo(s) vigente(s) · Valor: {dinero(sum((f["valor_total"] for f in vigentes),Decimal(0)))}')


class Estadisticas(Pagina):
    def __init__(self,dao):
        super().__init__('Estadísticas de compras',dao)
        self.totales={k:QLabel() for k in ('hoy','semana','mes')}
        for k,w in self.totales.items():
            w.setStyleSheet('font-size: 21px; font-weight: 700; color: #08652a;')
            self.form.addRow({'hoy':'Compras de hoy','semana':'Esta semana','mes':'Este mes'}[k],w)
        self.form.addRow(QLabel('Semana desde el lunes.\nLos totales corresponden a compras, no a consumos.'))
        self.boton('Actualizar estadísticas',self.recargar);self.recargar()

    def recargar(self):
        totales,filas=self.dao.estadisticas()
        for k,w in self.totales.items():w.setText(dinero(totales[k]))
        self.mostrar(filas,['producto','unidad_medida','cantidad','inversion','compras'])
        self.resumen.setText('Inversión acumulada por producto · todo el historial')


class Insumos(QWidget):
    def __init__(self):
        super().__init__();self.setWindowTitle('Gestión de insumos');self.setStyleSheet(ESTILO_REPRODUCCION)
        self.dao=InsumoDAO();layout=QVBoxLayout(self);layout.setContentsMargins(0,14,0,0)
        self.tabs=QTabWidget();layout.addWidget(self.tabs)
        self.paginas=[]
        for titulo,clase in [('Inventario',Inventario),('Registrar compra',Compras),('Historial de compras',HistorialCompras),('Consumos',Consumos),('Estadísticas',Estadisticas)]:
            pagina=clase(self.dao);self.paginas.append(pagina);self.tabs.addTab(pagina,titulo)
        self.tabs.currentChanged.connect(lambda _:self.ejecutar(self.recargar))

    def ejecutar(self,funcion):
        self.paginas[self.tabs.currentIndex()].ejecutar(funcion)

    def recargar(self):
        self.paginas[self.tabs.currentIndex()].recargar()
