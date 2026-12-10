# Módulos de HINORD escritorio

Qué hace cada parte del programa y cómo se conectan. Para las tablas, ver [MODELO_DATOS.md](MODELO_DATOS.md). Para la sincronización con la página web, ver [GUIA_SINCRONIZACION.md](../GUIA_SINCRONIZACION.md).

## Capas

El programa está armado por capas. Cada una usa solo las de abajo:

```mermaid
flowchart TB
    gui["Interfaz — hinord/gui/<br>pantallas PySide6"]
    dao["Acceso a datos — hinord/dao/<br>un DAO por tema, SQL directo"]
    reglas["Reglas — hinord/reglas.py, hinord/seguridad.py<br>funciones puras, sin base ni ventanas"]
    modelos["Modelos — hinord/modelos/<br>dataclasses"]
    conexion["Conexión — hinord/config.py, hinord/conexion.py<br>config.ini → PyMySQL"]
    sync["Sincronización — hinord/sync/<br>hilo en segundo plano"]
    db[("MariaDB<br>ganadb")]
    web(["Página web<br>api/sync.php"])
    gui --> dao
    gui --> reglas
    dao --> reglas
    dao --> modelos
    dao --> conexion
    sync --> conexion
    gui -. "arranca y recibe avisos" .-> sync
    conexion --> db
    sync -- "HTTPS + token" --> web
```

| Capa | Archivos | Qué hace |
|---|---|---|
| Configuración y conexión | `config.py`, `conexion.py` | Lee `config.ini`, al que se le pueden imponer variables `HINORD_*`. `conectar()` abre la conexión y `transaccion()` confirma todo o deshace todo. Con la sincronización activa, los ids nuevos del escritorio son impares. `explicar_error()` traduce los errores de conexión a un mensaje que dice qué revisar. |
| Modelos | `modelos/animal.py`, `modelos/registro.py`, `modelos/reproduccion.py` | Clases de datos: `Animal`, `Registro`, `Gestacion`, `LoteSemen`, `CriaNueva`, `EstadoReproductivo`, `FilaHistorial`. |
| Reglas | `reglas.py`, `seguridad.py` | Cálculos y listas de valores permitidos, explicados abajo. `seguridad.py` guarda las contraseñas con hash PBKDF2-SHA256, el mismo formato que verifica la web. También protege el texto que se exporta para que una hoja de cálculo no lo lea como fórmula. |
| Acceso a datos | `dao/*.py` | Un DAO por tema. Si la base falla, lo registra en el log y devuelve `-1`, `False` o `[]`. Lo que va contra una regla se avisa con una excepción y su mensaje (`ReglaNegocioError`, `ErrorInsumo`, `ErrorLeche`, `ErrorSanidad`, `ErrorVenta`). Lo que tiene varios pasos va en una sola transacción. |
| Interfaz | `gui/*.py` | Ventana principal con menú lateral; cada módulo se abre como subventana. Los avisos pasan por `mensajes.py`. |
| Sincronización | `sync/agente.py`, `sync/hilo.py`, `sync/anti_bot.py` | Sube y baja cambios con la página web cada cierto tiempo (ver abajo). |

## Pantallas

Todas se abren desde el menú lateral de `gui/ventana_principal.py`. Si la sincronización baja cambios de la web, la ventana principal llama a `recargar()` en cada pantalla abierta. Las listas se actualizan sin borrar el formulario que se está llenando.

| Menú | Pantalla (archivo · clase) | DAO | Qué se hace ahí |
|---|---|---|---|
| Dashboard | `dashboard.py` · `Dashboard` | `DashboardDAO` (usa `ReporteDAO` y `PrevencionDAO`) | Indicadores y gráficos del hato, reproducción, leche, inventario y finanzas en un rango de fechas. Alertas de partos próximos (30 días), insumos en o bajo el mínimo y vacunas pendientes. **Exportar a Excel** (`exportar_excel.py`) con tablas, fórmulas y gráficos. |
| Animales | `registro_animales.py` · `RegistroAnimales` | `RegistroDAO` | Alta, cambio, baja y búsqueda por IDICA. La edad y la clasificación se calculan solas. El IDICA es único; nombre y raza tienen hasta 60 letras; la fecha de nacimiento no puede ser futura. No elimina un animal con historial: se le cambia el estado. |
| Lotes de semen | `reproduccion.py` · `LotesSemen` | `LoteSemenDAO` | Inventario de pajillas por lote (código único), con alta, cambio y desactivación. En Gestación solo se ofrecen los lotes activos que tienen dosis. |
| Gestación e inseminación | `reproduccion.py` · `Gestaciones` | `GestacionDAO`, `LoteSemenDAO`, `RegistroDAO` | **Nuevo servicio:** monta natural (toro), inseminación (lote) o transferencia de embriones (donante). Solo hembras activas y sin otro servicio abierto. La inseminación descuenta una dosis del lote en la misma transacción. Parto estimado = servicio + 283 días. **Confirmación:** «No Gestante» cierra el servicio; cualquier otro examen lo deja como gestante confirmada. |
| Partos y crías | `reproduccion.py` · `Partos` | `PartoDAO` | Registra el parto de una gestación abierta. En una sola transacción guarda el parto, cierra la gestación y crea cada cría como animal nuevo, con su fila en `cria`. Después se pueden agregar crías a un parto ya registrado. |
| Historial reproductivo | `reproduccion.py` · `HistorialReproductivo` | `HistorialDAO` | Estado reproductivo actual de cada vaca e historial completo de un animal (vistas `v_*` de `database/reproduccion.sql`). |
| Insumos | `insumos.py` · `Insumos` | `InsumoDAO`, `RegistroDAO` | Pestañas **Inventario**, **Registrar compra**, **Historial de compras**, **Consumos** y **Estadísticas**. Una compra por factura con varios productos, propios o del catálogo (crea el producto si no existe). Cada consumo descuenta stock sin dejarlo negativo y puede asignarse a un animal. Un consumo se anula con motivo y la cantidad vuelve al stock. La unidad de un producto con movimientos no se cambia. |
| Producción de leche | `leche.py` · `Leche` | `LecheDAO` | Pestañas **Leche diaria**, **Resumen**, **Registrar venta** e **Historial de ventas**. Un ordeño por vaca activa, fecha y turno (mañana, tarde o noche). La venta liquida los litros de un período, y un período no se vende dos veces. Para corregir un ordeño ya vendido, primero se anula la venta. Ordeños y ventas se anulan con motivo; no se borran. |
| Sanidad | `sanidad.py` · `Sanidad` | `PrevencionDAO`, `RegistroDAO` | Vacunación de animales activos. La próxima dosis sale del intervalo de cada enfermedad. Cada vacuna queda Vencida, Próxima (15 días) o Al día, y hay una lista de pendientes. Si se elige un insumo, se descuenta la dosis del inventario en la misma transacción; al eliminar la vacunación, ese consumo se anula y el stock vuelve. |
| Venta de animales | `venta_animal.py` · `VentaAnimal` | `VentaAnimalDAO` | Venta en pie o para carne: por peso (sobre el peso en canal, o el vivo si no hay canal) o a precio fijo. Calcula el rendimiento en canal. Solo vende animales activos, y el animal vendido queda «Vendido». Al anular la venta vuelve a «Activo». |
| Reportes | `reportes.py` · `Reportes` | `ReporteDAO` | Por rango de fechas: resumen mensual (ingresos, gastos, balance), ventas, gastos por categoría y por producto, y producción de leche por día y por vaca. Tarjetas con el total del período, incluidas las vacunas vencidas y próximas. **Exportar a CSV** para Excel. Lo anulado no cuenta. |

El menú superior repite estas entradas y suma **Sincronización → Sincronizar ahora** (Ctrl+Shift+S) y **Abrir página web** (Ctrl+Shift+W). La barra de estado muestra cómo va la sincronización.

### Piezas compartidas de la interfaz

| Archivo | Qué ofrece |
|---|---|
| `login.py` | `LoginDialog`. Distingue «usuario o contraseña incorrectos» de «la base de datos no responde» (con el motivo). |
| `ventana_principal.py` | `VentanaPrincipal`: menú lateral, área de subventanas, hilo de sincronización y cierre de sesión. Al salir no espera a que termine una subida lenta. |
| `reproduccion.py` | `Pantalla` (título, formulario y tabla), `combo`, `fecha` y `FechaHastaHoy` (fecha que no acepta días futuros, con el tope siempre en hoy), `elegir`, `rellenar` (vuelve a llenar una lista sin perder lo elegido) y `ESTILO_REPRODUCCION`. Las usan casi todas las pantallas. |
| `insumos.py` | `Pagina`, `selector`, `importe`, `dinero`, reutilizados por `leche.py`. |
| `mensajes.py` | `info`, `error`, `confirmar`: todos los cuadros de diálogo pasan por aquí (las pruebas los reemplazan). |
| `tema.py`, `graficos.py`, `recursos/` | Colores, hoja de estilos, estilo de tablas, imágenes y los gráficos dibujados con QPainter del Dashboard. |

## Acceso a datos (DAO)

| DAO | Tablas que usa | Notas |
|---|---|---|
| `registro_dao.py` · `RegistroDAO` | `registro` | Usa los procedimientos `insertar_animal`, `actualizar_animal` y `eliminar_animal`. `eliminar` se niega si el animal tiene historial. |
| `animal_dao.py` · `AnimalDAO` | `registro` | Listas de vacas y toros activos; lo usa `consola.py`. |
| `lote_semen_dao.py` · `LoteSemenDAO` | `lote_semen` | Solo descuenta dosis de lotes activos. `stock_bajo()` cuenta los lotes activos con 10 dosis o menos, pero hoy ninguna pantalla lo muestra. |
| `gestacion_dao.py` · `GestacionDAO` | `gestacion`, `lote_semen`, `registro`, `v_gestaciones_activas` | Servicio y descuento de la dosis en una transacción. |
| `parto_dao.py` · `PartoDAO` | `partos_reproductivo`, `cria`, `gestacion`, `registro` | Parto, cierre de la gestación y crías en una transacción. |
| `historial_dao.py` · `HistorialDAO` | `v_estado_reproductivo_actual`, `v_historial_reproductivo` | Solo lectura. |
| `insumo_dao.py` · `InsumoDAO` | `insumo`, `categoria_insumo`, `catalogo_insumos_predefinidos`, `compra_insumo`, `uso_insumo`, `hinord_anulacion_uso`, `registro` | Bloquea cada producto (`FOR UPDATE`) antes de mover su stock. Sus validadores (`numero`, `texto`, `fecha_valida`, `errores`) los reutilizan Sanidad y Ventas. |
| `leche_dao.py` · `LecheDAO` | `produccion_leche`, `venta_leche`, `hinord_anulacion_produccion_leche`, `hinord_anulacion_venta_leche`, `hinord_leche_control`, `registro` | Toda escritura bloquea primero la fila de `hinord_leche_control`. |
| `prevencion_dao.py` · `PrevencionDAO` | `prevenciones`, `registro`, `insumo`, `categoria_insumo`, `uso_insumo`, `hinord_anulacion_uso` | Se niega a descontar inventario si la base tiene un trigger antiguo en `prevenciones` que también lo descontaría. |
| `venta_animal_dao.py` · `VentaAnimalDAO` | `venta_animal`, `hinord_anulacion_venta_animal`, `registro`, `gestacion`, `partos_reproductivo` | Venta y cambio de estado del animal en una transacción. |
| `reporte_dao.py` · `ReporteDAO` | ventas, compras, producción, anulaciones, `registro`, `gestacion` | Solo lectura; `exportar_csv` escribe el CSV. |
| `dashboard_dao.py` · `DashboardDAO` | `registro`, `insumo`, `categoria_insumo`, vistas de reproducción | Junta lo de `ReporteDAO` y `PrevencionDAO` en `panel()`. |
| `usuario_dao.py` · `UsuarioDAO` | `usuario` | `autenticar` lanza `ErrorConexion` si la base no responde. Una contraseña antigua en texto plano se cambia por su hash al entrar. |
| `esquema.py` | `hinord_anulacion_venta_animal` | `asegurar()` crea las tablas auxiliares que falten. |

## Reglas de negocio (`reglas.py`)

- **Edad y clasificación:** hasta 12 meses, Ternero/a; hasta 24 meses, Novillo o Vaquillona; después, Toro o Vaca. Sin sexo no se clasifica y la fecha de nacimiento no puede ser futura.
- **Reproducción:** parto estimado = servicio + 283 días (`DIAS_GESTACION`). Tipos de fecundación: Monta Natural, Inseminacion Artificial y Transferencia de Embriones. Tipos de parto: eutócico, distócico asistido y cesárea. Alerta de parto: Vencida, «Parto próximo» (15 días o menos) o Normal. Los animales Vendidos o Muertos no generan alertas.
- **Sanidad:** intervalo de revacunación por enfermedad (`INTERVALOS_VACUNA`; por ejemplo, Fiebre Aftosa 180 días y Brucelosis 365), notas de cada vacuna y vías de administración. En el formulario se pueden cambiar los días hasta la próxima dosis. Estado de la vacuna: Vencida, Próxima (15 días o menos), Al día o Sin programar.
- **Venta de animales:** tipos (en pie, carne), destinos, tipo de comprador y modalidad (por peso, precio fijo). Rendimiento en canal = canal ÷ vivo × 100, y el peso en canal no puede superar el vivo. El precio por peso se calcula sobre el canal si existe y, si no, sobre el vivo.

## Sincronización (`hinord/sync/`)

- `agente.py` · `Sincronizador.ciclo()`: prepara la base la primera vez (tabla `hinord_cambios` y triggers), **sube** los cambios locales, **baja** los de la web y envía los usuarios (nombre y hash). Cada lote que baja se guarda completo o nada. Las filas se guardan por su llave primaria y gana la última escritura.
- `hilo.py` · `HiloSync`: repite el ciclo cada `intervalo` segundos (10 por defecto, mínimo 3) sin congelar la ventana. Avisa a la barra de estado y a las pantallas cuando bajan cambios, y se detiene entre lotes al cerrar sesión.
- `anti_bot.py`: resuelve el reto de cookies de algunos hostings gratuitos.

Solo funciona con una URL `https://` (o local) y un token. Detalles en [GUIA_SINCRONIZACION.md](../GUIA_SINCRONIZACION.md).

## Programas de la carpeta principal

| Archivo | Para qué |
|---|---|
| `app.py` | Abre el programa: inicio de sesión → ventana principal (vuelve al inicio de sesión al salir). Revisa primero que Python sea 3.10 o más nuevo. |
| `consola.py` | Menú de texto para probar consultas de animales sin abrir ventanas. |
| `sincronizar.py` | Hace una sincronización desde la terminal. Con `--reinstalar` vuelve a crear antes las tablas y los triggers de sincronización (hace falta después de agregar tablas). |
| `reiniciar_sincronizacion.py` | Vuelve a crear las tablas en la web y sube todos los datos locales. |
| `diagnostico_modulos.py`, `diagnostico_insumos.py` | Llaman a varios DAO y muestran OK o el error. |
| `ejecutar_pruebas.sh` | Copia `ganadb` en `ganadb_test` y corre todas las pruebas contra la copia, sin sincronizar. |
