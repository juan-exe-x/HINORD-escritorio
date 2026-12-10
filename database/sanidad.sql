-- Sanidad: solo índices de apoyo; no cambia tablas, datos ni triggers existentes.
-- Se puede ejecutar varias veces: si un índice ya existe, MariaDB solo deja una nota y sigue.
CREATE INDEX IF NOT EXISTS idx_prevenciones_animal_enfermedad ON prevenciones (idregistro, enfermedadpreviene, fechaapli);
CREATE INDEX IF NOT EXISTS idx_prevenciones_proxima ON prevenciones (fechaproxima);
