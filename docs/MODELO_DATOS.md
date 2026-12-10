# Modelo de datos de HINORD

Base `ganadb` en MariaDB. El esquema base sale de `schema.sql` (repositorio de la página web, `Pagina-HINORD/database`). Encima se aplican los scripts de `database/` de este repositorio. Este diagrama se sacó de una base nueva creada con esos scripts, en el orden del README. Muestra las llaves (PK, FK, UK) y las columnas principales de cada tabla; la definición completa está en `schema.sql`.

```mermaid
erDiagram
    registro {
        int idregistro PK
        varchar nombre "máx. 60 letras"
        bigint IDICA UK "identificación del animal"
        date fecnac
        varchar raza "máx. 60 letras"
        varchar sexo "MACHO o HEMBRA"
        decimal peso
        varchar clasificacion "Ternero/a, Novillo, Vaca…"
        varchar estado_animal "Activo, Enfermo, Vendido, Muerto, Inactivo"
    }
    prevenciones {
        int idprevenciones PK
        int idregistro FK
        varchar nombre "copia del nombre del animal"
        bigint idica "copia del IDICA"
        varchar enfermedadpreviene
        varchar vacunaaplicada
        decimal dosis "DECIMAL(8,2)"
        date fechaapli
        date fechaproxima
    }
    produccion_leche {
        int id_produccion PK
        int idregistro FK
        date fecha
        varchar turno
        decimal litros
    }
    venta_leche {
        int id_venta PK
        date fecha_desde
        date fecha_hasta
        decimal precio_litro
        decimal litros_totales
        decimal valor_total
    }
    venta_animal {
        int id_venta PK
        int id_animal FK
        date fecha_venta
        varchar tipo_venta
        decimal peso_vivo_kg
        decimal precio_total
    }
    lote_semen {
        int id_lote PK
        varchar codigo_lote UK
        varchar nombre_toro
        int dosis_disponibles
        tinyint activo
    }
    gestacion {
        int id_gestacion PK
        int id_vaca FK
        int id_toro FK "monta natural"
        int id_lote_semen FK "inseminación artificial"
        int id_donante FK "transferencia de embriones"
        varchar tipo_fecundacion
        date fecha_servicio
        date fecha_parto_estimada "servicio + 283 días"
        varchar estado "pendiente_confirmacion, gestante_confirmada…"
        int numero_servicio
    }
    partos_reproductivo {
        int id_parto PK
        int id_gestacion FK
        datetime fecha_hora_parto
        varchar tipo_parto
        varchar estado_vaca_posparto
    }
    cria {
        int id_cria PK
        int id_parto FK
        int id_madre FK
        int id_animal_nuevo FK "la cría como animal nuevo"
        varchar sexo_cria
        decimal peso_nacimiento
    }
    categoria_insumo {
        int id_categoria PK
        varchar nombre
        tinyint activo
    }
    insumo {
        int id_insumo PK
        int id_categoria FK
        varchar nombre
        varchar unidad_medida
        decimal precio_unitario
        decimal stock_actual
        decimal stock_minimo
        tinyint activo
    }
    compra_insumo {
        int id_compra PK
        int id_insumo FK
        date fecha_compra
        decimal cantidad
        decimal valor_total
        varchar proveedor
    }
    uso_insumo {
        int id_uso PK
        int id_insumo FK
        int id_animal FK "opcional"
        date fecha_uso
        decimal cantidad
        decimal valor_total
        varchar lote "SAN-n = descontado por la vacunación n"
    }
    hinord_anulacion_venta_animal {
        int id_venta PK, FK
        varchar motivo
        timestamp fecha_anulacion
    }
    hinord_anulacion_venta_leche {
        int id_venta PK, FK
        varchar motivo
        timestamp fecha_anulacion
    }
    hinord_anulacion_produccion_leche {
        int id_produccion PK, FK
        varchar motivo
        timestamp fecha_anulacion
    }
    hinord_anulacion_uso {
        int id_uso PK, FK
        varchar motivo
        timestamp fecha_anulacion
    }

    registro ||--o{ prevenciones : "vacunaciones (se borran en cascada)"
    registro ||--o{ produccion_leche : "ordeños (se borran en cascada)"
    registro |o--o{ uso_insumo : "consumos (al borrar queda NULL)"
    registro ||--o{ gestacion : "id_vaca"
    registro |o--o{ gestacion : "id_toro"
    registro |o--o{ gestacion : "id_donante"
    lote_semen |o--o{ gestacion : "id_lote_semen"
    gestacion ||--o{ partos_reproductivo : "parto"
    partos_reproductivo ||--o{ cria : "crías"
    registro ||--o{ cria : "id_madre"
    registro ||--o{ cria : "id_animal_nuevo"
    registro ||--o{ venta_animal : "ventas"
    venta_animal ||--o| hinord_anulacion_venta_animal : "anulación"
    venta_leche ||--o| hinord_anulacion_venta_leche : "anulación"
    produccion_leche ||--o| hinord_anulacion_produccion_leche : "anulación"
    uso_insumo ||--o| hinord_anulacion_uso : "anulación"
    categoria_insumo ||--o{ insumo : "productos"
    insumo ||--o{ compra_insumo : "compras"
    insumo ||--o{ uso_insumo : "consumos"
```

## Cómo se borra (ON DELETE)

| Llave foránea | Al borrar la fila de arriba |
|---|---|
| `prevenciones.idregistro` → `registro` | **CASCADE**: se borran las vacunaciones del animal |
| `produccion_leche.idregistro` → `registro` | **CASCADE**: se borran los ordeños del animal |
| `uso_insumo.id_animal` → `registro` | **SET NULL**: el consumo queda sin animal |
| Las demás del diagrama | **RESTRICT**: MariaDB no deja borrar si hay filas que dependen |

Por esas dos cascadas, el programa **no elimina** un animal que tenga historial (`RegistroDAO.eliminar` lo rechaza y dice qué historial tiene). Para sacarlo del hato se cambia su estado (Vendido, Muerto, Inactivo). Cambiar esas dos llaves a RESTRICT en la base es opcional y no se hizo en la versión 1.1.

## Reglas que no están en el esquema

- **Ventas, ordeños y consumos no se borran: se anulan.** La anulación es una fila en la tabla `hinord_anulacion_*` correspondiente, con su motivo. Los reportes y el inventario ignoran lo anulado. Anular un consumo devuelve la cantidad al stock.
- **Gestación:** se sirven solo hembras activas, sin otro servicio abierto. El parto cierra la gestación (`estado = 'parto_registrado'`) y crea las crías en una sola transacción. Cada cría queda como animal nuevo en `registro`. El esquema admitiría varios partos por gestación y varias crías por animal nuevo; el programa registra un parto por gestación y un animal nuevo por cría.
- **Sanidad:** si la vacunación descuenta un insumo, se crea un `uso_insumo` con `lote = 'SAN-<n.º de vacunación>'` en la misma transacción. Al eliminar la vacunación, ese consumo se anula y el stock vuelve.
- **Ids:** con la sincronización activa, los ids nuevos del escritorio son impares y los de la web pares.

## Otras tablas, vistas y procedimientos

| Objeto | Para qué |
|---|---|
| `usuario` | Usuarios del programa (`user` único, `password`). La contraseña se guarda con hash PBKDF2-SHA256; una antigua en texto plano se acepta y se cambia por su hash la primera vez que ese usuario entra. No se sincroniza como tabla: a la web solo viajan el nombre y el hash. |
| `usuarios_web` | Solo en la base de la página web (`web.sql` del repositorio web). No se sincroniza como tabla: cada sincronización copia ahí el nombre y el hash de cada `usuario` del escritorio, para entrar a la web con la misma contraseña. |
| `catalogo_insumos_predefinidos` | Productos sugeridos en las compras de insumos. Al comprar uno, el programa crea su categoría y su producto si todavía no existen. |
| `hinord_leche_control` | Una sola fila (`id = 1`, de `database/leche.sql`) que el módulo de leche bloquea para que ordeños, anulaciones y ventas hechos a la vez en dos equipos no se crucen; así no se venden dos veces los litros del mismo período. |
| `mascotas`, `vacunas` | Heredadas del sistema Java; el programa de escritorio no las usa (`vacunas.idmascotas` → `mascotas`, en cascada). |
| `v_gestaciones_activas`, `v_estado_reproductivo_actual`, `v_historial_reproductivo` | Vistas de reproducción (`database/reproduccion.sql`). |
| `insertar_animal`, `actualizar_animal`, `eliminar_animal` | Procedimientos de `schema.sql` que usa `RegistroDAO`. |
| `registrar_prevencion` | Procedimiento de `schema.sql`; el escritorio no lo usa, porque vacuna y descuenta el insumo en una transacción propia. |
| `registrar_compra_insumo`, `registrar_uso_insumo` | Solo si se aplicó `inventario_piloto.sql` del repositorio web (que también agrega `insumo.dosis_recomendada`, `insumo.proveedor_habitual` y `uso_insumo.dosis_aplicada`). El escritorio no los usa. |
| `hinord_cambios`, `hinord_sync_estado` | Registro de cambios y estado de la sincronización. No están en los scripts: los crea el programa la primera vez que sincroniza, junto con los triggers `hs_<tabla>_i/u/d`. |
