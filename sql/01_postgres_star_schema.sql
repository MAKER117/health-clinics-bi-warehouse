-- ============================================================================
-- Health Clinics BI Warehouse — PostgreSQL / Supabase Star Schema DDL
-- Governance (LOPDP Ecuador): Stores ONLY administrative, commercial, and
-- operational metadata. Zero clinical diagnoses, prescriptions, or PII notes.
-- ============================================================================

-- 1. Dimensions
CREATE TABLE IF NOT EXISTS public.dim_fecha (
  fecha_id        INTEGER PRIMARY KEY,         -- YYYYMMDD
  fecha           DATE NOT NULL UNIQUE,
  anio            SMALLINT NOT NULL,
  trimestre       SMALLINT NOT NULL CHECK (trimestre BETWEEN 1 AND 4),
  mes             SMALLINT NOT NULL CHECK (mes BETWEEN 1 AND 12),
  nombre_mes      TEXT NOT NULL,
  dia_semana      SMALLINT NOT NULL CHECK (dia_semana BETWEEN 1 AND 7),
  nombre_dia      TEXT NOT NULL,
  es_fin_semana   BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS public.dim_canal (
  canal_id        SMALLSERIAL PRIMARY KEY,
  codigo_canal    TEXT NOT NULL UNIQUE,
  nombre_canal    TEXT NOT NULL,
  costo_pauta_dia NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (costo_pauta_dia >= 0),
  es_pagado       BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS public.dim_especialidad (
  especialidad_id   SMALLSERIAL PRIMARY KEY,
  codigo            TEXT NOT NULL UNIQUE,
  nombre            TEXT NOT NULL,
  ticket_ref_usd    NUMERIC(10, 2) NOT NULL CHECK (ticket_ref_usd > 0),
  duracion_min      SMALLINT NOT NULL DEFAULT 30 CHECK (duracion_min > 0)
);

CREATE TABLE IF NOT EXISTS public.dim_clinica (
  clinica_id      SMALLSERIAL PRIMARY KEY,
  codigo_clinica  TEXT NOT NULL UNIQUE,
  nombre_clinica  TEXT NOT NULL,
  zona_ciudad     TEXT NOT NULL,
  ciudad          TEXT NOT NULL DEFAULT 'Guayaquil'
);

-- 2. Facts
CREATE TABLE IF NOT EXISTS public.fact_leads (
  lead_id             BIGSERIAL PRIMARY KEY,
  lead_code           TEXT NOT NULL UNIQUE,
  fecha_id            INTEGER NOT NULL REFERENCES public.dim_fecha(fecha_id),
  clinica_id          SMALLINT NOT NULL REFERENCES public.dim_clinica(clinica_id),
  canal_id            SMALLINT NOT NULL REFERENCES public.dim_canal(canal_id),
  especialidad_id     SMALLINT NOT NULL REFERENCES public.dim_especialidad(especialidad_id),
  hora_ingreso        SMALLINT NOT NULL CHECK (hora_ingreso BETWEEN 0 AND 23),
  fuera_horario       BOOLEAN NOT NULL,
  tiempo_respuesta_s  INTEGER NOT NULL CHECK (tiempo_respuesta_s >= 0),
  etapa_final         TEXT NOT NULL CHECK (
                        etapa_final IN ('nuevo_lead', 'calificado', 'cita_agendada', 'asistio_cerrado', 'descartado')
                      ),
  costo_lead_usd      NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (costo_lead_usd >= 0),
  created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.fact_citas (
  cita_id             BIGSERIAL PRIMARY KEY,
  cita_code           TEXT NOT NULL UNIQUE,
  lead_id             BIGINT NOT NULL REFERENCES public.fact_leads(lead_id),
  fecha_cita_id       INTEGER NOT NULL REFERENCES public.dim_fecha(fecha_id),
  clinica_id          SMALLINT NOT NULL REFERENCES public.dim_clinica(clinica_id),
  especialidad_id     SMALLINT NOT NULL REFERENCES public.dim_especialidad(especialidad_id),
  franja_horaria      TEXT NOT NULL CHECK (franja_horaria IN ('manana', 'tarde', 'nocturno')),
  recordatorio_24h    BOOLEAN NOT NULL DEFAULT FALSE,
  estado_cita         TEXT NOT NULL CHECK (estado_cita IN ('asistio', 'no_show', 'reprogramada', 'cancelada')),
  ingreso_usd         NUMERIC(10, 2) NOT NULL DEFAULT 0 CHECK (ingreso_usd >= 0)
);

CREATE TABLE IF NOT EXISTS public.fact_cartera_tratamientos (
  cuenta_id           BIGSERIAL PRIMARY KEY,
  cuenta_code         TEXT NOT NULL UNIQUE,
  cita_id             BIGINT NOT NULL REFERENCES public.fact_citas(cita_id),
  fecha_corte_id      INTEGER NOT NULL REFERENCES public.dim_fecha(fecha_id),
  clinica_id          SMALLINT NOT NULL REFERENCES public.dim_clinica(clinica_id),
  especialidad_id     SMALLINT NOT NULL REFERENCES public.dim_especialidad(especialidad_id),
  monto_total_usd     NUMERIC(10, 2) NOT NULL CHECK (monto_total_usd > 0),
  monto_pagado_usd    NUMERIC(10, 2) NOT NULL CHECK (monto_pagado_usd >= 0 AND monto_pagado_usd <= monto_total_usd),
  saldo_pendiente_usd NUMERIC(10, 2) GENERATED ALWAYS AS (monto_total_usd - monto_pagado_usd) STORED,
  dias_mora           INTEGER NOT NULL DEFAULT 0 CHECK (dias_mora >= 0),
  promesa_pago_activa BOOLEAN NOT NULL DEFAULT FALSE
);

-- 3. Indexes for BI slicing
CREATE INDEX IF NOT EXISTS idx_fact_leads_fecha_canal ON public.fact_leads (fecha_id, canal_id);
CREATE INDEX IF NOT EXISTS idx_fact_citas_fecha_esp ON public.fact_citas (fecha_cita_id, especialidad_id, estado_cita);
CREATE INDEX IF NOT EXISTS idx_fact_cartera_mora ON public.fact_cartera_tratamientos (dias_mora, clinica_id);

-- 4. Row Level Security (strict service_role default)
ALTER TABLE public.fact_leads ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.fact_citas ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.fact_cartera_tratamientos ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "fact_leads_service_role" ON public.fact_leads;
CREATE POLICY "fact_leads_service_role" ON public.fact_leads
  FOR ALL USING (auth.role() = 'service_role') WITH CHECK (auth.role() = 'service_role');

DROP POLICY IF EXISTS "fact_citas_service_role" ON public.fact_citas;
CREATE POLICY "fact_citas_service_role" ON public.fact_citas
  FOR ALL USING (auth.role() = 'service_role') WITH CHECK (auth.role() = 'service_role');

DROP POLICY IF EXISTS "fact_cartera_service_role" ON public.fact_cartera_tratamientos;
CREATE POLICY "fact_cartera_service_role" ON public.fact_cartera_tratamientos
  FOR ALL USING (auth.role() = 'service_role') WITH CHECK (auth.role() = 'service_role');
