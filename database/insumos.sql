-- Ampliación de auditoría; no elimina ni modifica tablas o registros existentes.
CREATE TABLE IF NOT EXISTS hinord_anulacion_uso (
 id_uso INT NOT NULL PRIMARY KEY,
 motivo VARCHAR(200) NOT NULL,
 fecha_anulacion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_hinord_anulacion_uso FOREIGN KEY (id_uso) REFERENCES uso_insumo(id_uso)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
