-- Reparación repetible: solo vistas; sin USE, UPDATE, ALTER, DELETE ni DROP TABLE.
-- Seleccionar explícitamente la base existente al ejecutar.
CREATE OR REPLACE SQL SECURITY INVOKER VIEW v_gestaciones_activas AS
SELECT g.id_vaca, g.id_toro, g.id_lote_semen, g.id_donante, g.tipo_confirmacion, g.observaciones, g.id_gestacion, r.IDICA AS idica_vaca, r.nombre AS nombre_vaca, g.tipo_fecundacion,
  CASE WHEN g.tipo_fecundacion = 'Monta Natural' THEN CONCAT(rt.nombre, ' (', rt.IDICA, ')')
       WHEN g.tipo_fecundacion = 'Inseminacion Artificial' THEN CONCAT('IA: ', ls.codigo_lote)
       ELSE CONCAT('TE: ', rd.nombre) END AS origen_genetico,
  g.fecha_servicio, g.fecha_parto_estimada, DATEDIFF(g.fecha_parto_estimada, CURDATE()) AS dias_para_parto,
  CASE WHEN DATEDIFF(g.fecha_parto_estimada, CURDATE()) < 0 THEN 'Vencida'
       WHEN DATEDIFF(g.fecha_parto_estimada, CURDATE()) <= 15 THEN 'Parto próximo' ELSE 'Normal' END AS alerta,
  g.estado, g.numero_servicio, g.fecha_confirmacion
FROM gestacion g
JOIN registro r ON r.idregistro = g.id_vaca
LEFT JOIN registro rt ON rt.idregistro = g.id_toro
LEFT JOIN lote_semen ls ON ls.id_lote = g.id_lote_semen
LEFT JOIN registro rd ON rd.idregistro = g.id_donante
WHERE g.estado IN ('pendiente_confirmacion', 'gestante_confirmada', 'confirmada', 'en_curso');

CREATE OR REPLACE SQL SECURITY INVOKER VIEW v_estado_reproductivo_actual AS
SELECT r.idregistro, r.IDICA, r.nombre,
  CASE WHEN EXISTS (SELECT 1 FROM gestacion g WHERE g.id_vaca = r.idregistro AND g.estado IN ('pendiente_confirmacion', 'gestante_confirmada', 'confirmada', 'en_curso'))
       THEN 'Gestante' ELSE 'Vacía' END AS estado_reproductivo,
  (SELECT MAX(p.fecha_hora_parto) FROM partos_reproductivo p JOIN gestacion g ON g.id_gestacion = p.id_gestacion
   WHERE g.id_vaca = r.idregistro) AS ultimo_parto
FROM registro r
WHERE r.sexo = 'HEMBRA' AND r.estado_animal = 'Activo';

CREATE OR REPLACE SQL SECURITY INVOKER VIEW v_historial_reproductivo AS
SELECT g.id_vaca, r.IDICA AS idica_vaca, r.nombre AS nombre_vaca, g.id_gestacion, g.numero_servicio, g.tipo_fecundacion,
  CASE WHEN g.tipo_fecundacion = 'Monta Natural' THEN CONCAT(rt.nombre, ' (', rt.IDICA, ')')
       WHEN g.tipo_fecundacion = 'Inseminacion Artificial' THEN CONCAT('IA: ', ls.codigo_lote)
       ELSE CONCAT('TE: ', rd.nombre) END AS origen_genetico,
  g.fecha_servicio, g.fecha_parto_estimada, g.fecha_confirmacion, g.tipo_confirmacion, g.estado AS estado_gestacion,
  p.id_parto, p.fecha_hora_parto, p.tipo_parto, p.duracion_trabajo, p.estado_vaca_posparto, p.expulsion_placenta, CASE WHEN LOWER(CAST(p.asistencia_veterinaria AS CHAR)) IN ('1','si','sí','true') THEN 1 ELSE 0 END AS asistencia_veterinaria,
  c.id_cria, c.sexo_cria, c.peso_nacimiento, c.condicion_nacimiento,
  (SELECT DATEDIFF(p.fecha_hora_parto, MAX(p2.fecha_hora_parto)) FROM partos_reproductivo p2
     JOIN gestacion g2 ON g2.id_gestacion = p2.id_gestacion
     WHERE g2.id_vaca = g.id_vaca AND p2.fecha_hora_parto < p.fecha_hora_parto) AS dias_intervalo_partos,
  (SELECT COUNT(*) FROM partos_reproductivo p3 JOIN gestacion g3 ON g3.id_gestacion = p3.id_gestacion
     WHERE g3.id_vaca = g.id_vaca) AS total_partos
FROM gestacion g
JOIN registro r ON r.idregistro = g.id_vaca
LEFT JOIN registro rt ON rt.idregistro = g.id_toro
LEFT JOIN lote_semen ls ON ls.id_lote = g.id_lote_semen
LEFT JOIN registro rd ON rd.idregistro = g.id_donante
LEFT JOIN partos_reproductivo p ON p.id_gestacion = g.id_gestacion
LEFT JOIN cria c ON c.id_parto = p.id_parto;
