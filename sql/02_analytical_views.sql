-- ============================================================================
-- Health Clinics BI Warehouse — Executive Analytical Views (PostgreSQL)
-- Feeds Power BI Page 1 (Funnel & Agenda) and Page 2 (Revenue & Receivables)
-- ============================================================================

-- 1. Commercial Funnel & Channel Attribution
CREATE OR REPLACE VIEW public.vw_embudo_comercial_canal AS
SELECT
  c.nombre_canal AS canal,
  c.es_pagado,
  COUNT(l.lead_id) AS total_leads,
  COUNT(l.lead_id) FILTER (WHERE l.etapa_final IN ('calificado', 'cita_agendada', 'asistio_cerrado')) AS leads_calificados,
  COUNT(l.lead_id) FILTER (WHERE l.etapa_final IN ('cita_agendada', 'asistio_cerrado')) AS citas_agendadas,
  COUNT(l.lead_id) FILTER (WHERE l.etapa_final = 'asistio_cerrado') AS citas_asistidas,
  ROUND(
    COUNT(l.lead_id) FILTER (WHERE l.etapa_final = 'asistio_cerrado')::NUMERIC
    / NULLIF(COUNT(l.lead_id), 0), 4
  ) AS tasa_lead_a_asistencia,
  ROUND(SUM(l.costo_lead_usd), 2) AS gasto_pauta_usd,
  ROUND(SUM(l.costo_lead_usd) / NULLIF(COUNT(l.lead_id), 0), 2) AS cpl_usd,
  ROUND(
    SUM(l.costo_lead_usd) / NULLIF(COUNT(l.lead_id) FILTER (WHERE l.etapa_final = 'asistio_cerrado'), 0), 2
  ) AS costo_por_cita_asistida_usd,
  COALESCE(ROUND(SUM(ct.ingreso_usd), 2), 0.00) AS ingresos_cerrados_usd
FROM public.fact_leads l
JOIN public.dim_canal c ON c.canal_id = l.canal_id
LEFT JOIN public.fact_citas ct ON ct.lead_id = l.lead_id AND ct.estado_cita = 'asistio'
GROUP BY c.nombre_canal, c.es_pagado
ORDER BY ingresos_cerrados_usd DESC;

-- 2. No-Show Rate by Time Slot & Specialty
CREATE OR REPLACE VIEW public.vw_noshow_horario_especialidad AS
SELECT
  e.nombre AS especialidad,
  ct.franja_horaria,
  COUNT(ct.cita_id) AS total_citas,
  COUNT(ct.cita_id) FILTER (WHERE ct.estado_cita = 'asistio') AS asistencias,
  COUNT(ct.cita_id) FILTER (WHERE ct.estado_cita = 'no_show') AS no_shows,
  ROUND(
    COUNT(ct.cita_id) FILTER (WHERE ct.estado_cita = 'no_show')::NUMERIC
    / NULLIF(COUNT(ct.cita_id), 0), 4
  ) AS tasa_no_show,
  ROUND(
    COUNT(ct.cita_id) FILTER (WHERE ct.estado_cita = 'no_show' AND ct.recordatorio_24h)::NUMERIC
    / NULLIF(COUNT(ct.cita_id) FILTER (WHERE ct.recordatorio_24h), 0), 4
  ) AS tasa_no_show_con_recordatorio,
  ROUND(
    COUNT(ct.cita_id) FILTER (WHERE ct.estado_cita = 'no_show' AND NOT ct.recordatorio_24h)::NUMERIC
    / NULLIF(COUNT(ct.cita_id) FILTER (WHERE NOT ct.recordatorio_24h), 0), 4
  ) AS tasa_no_show_sin_recordatorio
FROM public.fact_citas ct
JOIN public.dim_especialidad e ON e.especialidad_id = ct.especialidad_id
GROUP BY e.nombre, ct.franja_horaria
ORDER BY tasa_no_show DESC;

-- 3. Speed-to-Lead SLA Performance
CREATE OR REPLACE VIEW public.vw_speed_to_lead_sla AS
SELECT
  cl.nombre_clinica,
  l.fuera_horario,
  COUNT(l.lead_id) AS leads,
  ROUND(AVG(l.tiempo_respuesta_s)::NUMERIC, 1) AS promedio_respuesta_seg,
  PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY l.tiempo_respuesta_s) AS mediana_respuesta_seg,
  ROUND(
    COUNT(l.lead_id) FILTER (WHERE l.tiempo_respuesta_s <= 60)::NUMERIC
    / NULLIF(COUNT(l.lead_id), 0), 4
  ) AS pct_dentro_sla_60s,
  ROUND(
    COUNT(l.lead_id) FILTER (WHERE l.etapa_final = 'asistio_cerrado')::NUMERIC
    / NULLIF(COUNT(l.lead_id), 0), 4
  ) AS tasa_conversion_asistencia
FROM public.fact_leads l
JOIN public.dim_clinica cl ON cl.clinica_id = l.clinica_id
GROUP BY cl.nombre_clinica, l.fuera_horario
ORDER BY cl.nombre_clinica, l.fuera_horario;

-- 4. Receivables Aging for Installment Treatments
CREATE OR REPLACE VIEW public.vw_cartera_salud_antiguedad AS
SELECT
  CASE
    WHEN dias_mora = 0 THEN '0_corriente'
    WHEN dias_mora BETWEEN 1 AND 30 THEN '1_30_dias'
    WHEN dias_mora BETWEEN 31 AND 60 THEN '31_60_dias'
    ELSE 'mas_60_dias'
  END AS bucket_mora,
  COUNT(cuenta_id) AS cuentas,
  ROUND(SUM(monto_total_usd), 2) AS facturado_total_usd,
  ROUND(SUM(monto_pagado_usd), 2) AS cobrado_usd,
  ROUND(SUM(saldo_pendiente_usd), 2) AS saldo_pendiente_usd,
  ROUND(
    SUM(saldo_pendiente_usd) / NULLIF(SUM(SUM(saldo_pendiente_usd)) OVER (), 0), 4
  ) AS pct_exposicion_saldo,
  COUNT(cuenta_id) FILTER (WHERE promesa_pago_activa) AS cuentas_con_promesa
FROM public.fact_cartera_tratamientos
GROUP BY 1
ORDER BY 1;
