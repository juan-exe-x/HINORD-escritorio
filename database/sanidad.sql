-- Sanidad: solo índices de apoyo; no cambia tablas, datos ni triggers existentes.
-- Si ya existen, MariaDB responde "Duplicate key name" y se puede ignorar.
CREATE INDEX idx_prevenciones_animal_enfermedad ON prevenciones (idregistro, enfermedadpreviene, fechaapli);
CREATE INDEX idx_prevenciones_proxima ON prevenciones (fechaproxima);
