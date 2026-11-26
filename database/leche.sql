-- Solo tablas adicionales. No cambia ordeños, ventas ni columnas existentes.
CREATE TABLE IF NOT EXISTS hinord_leche_control (
 id TINYINT NOT NULL PRIMARY KEY
) ENGINE=InnoDB;
INSERT IGNORE INTO hinord_leche_control(id) VALUES(1);
CREATE TABLE IF NOT EXISTS hinord_anulacion_produccion_leche (
 id_produccion INT NOT NULL PRIMARY KEY,
 motivo VARCHAR(200) NOT NULL,
 fecha_anulacion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_hinord_anula_produccion FOREIGN KEY(id_produccion) REFERENCES produccion_leche(id_produccion)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS hinord_anulacion_venta_leche (
 id_venta INT NOT NULL PRIMARY KEY,
 motivo VARCHAR(200) NOT NULL,
 fecha_anulacion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_hinord_anula_venta_leche FOREIGN KEY(id_venta) REFERENCES venta_leche(id_venta)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
