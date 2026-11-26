-- Solo una tabla adicional de auditoría. No cambia ni borra ventas existentes.
CREATE TABLE IF NOT EXISTS hinord_anulacion_venta_animal (
 id_venta INT NOT NULL PRIMARY KEY,
 motivo VARCHAR(200) NOT NULL,
 fecha_anulacion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_hinord_anula_venta_animal FOREIGN KEY (id_venta) REFERENCES venta_animal(id_venta)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
