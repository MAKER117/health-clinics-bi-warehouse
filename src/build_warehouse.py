#!/usr/bin/env python3
"""
Health Clinics BI Warehouse — Deterministic ETL & Data Quality Pipeline
Zero external dependencies (Python 3.10+ stdlib + sqlite3).

Builds a reproducible Star Schema warehouse with 5,200+ synthetic rows,
runs data quality assertions, creates analytical views, and exports
Power BI-ready CSV tables + executive KPI JSON summary.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import random
import sqlite3
import statistics
from pathlib import Path
from typing import Any

MONTH_NAMES_ES = [
    "", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]
DAY_NAMES_ES = ["", "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]

CLINICAS = [
    (1, "CLI-KEN", "Sede Kennedy", "Ciudadela Kennedy", "Guayaquil"),
    (2, "CLI-URD", "Sede Urdesa", "Urdesa Central", "Guayaquil"),
    (3, "CLI-SAM", "Sede Samborondón", "La Puntilla", "Samborondón"),
    (4, "CLI-CEI", "Sede Ceibos", "Los Ceibos", "Guayaquil"),
    (5, "CLI-PSA", "Sede Puerto Santa Ana", "Puerto Santa Ana", "Guayaquil"),
]

CANALES = [
    (1, "IG_ADS", "Instagram Ads (WhatsApp)", 1),
    (2, "FB_ADS", "Facebook Ads (WhatsApp)", 1),
    (3, "GOOGLE_SEARCH", "Google Search / Maps", 1),
    (4, "ORG_IG", "Instagram Orgánico", 0),
    (5, "REFERIDOS", "Referidos de Pacientes", 0),
]

ESPECIALIDADES = [
    (1, "ODO", "Odontología y Diseño", 145.0, 45),
    (2, "EST", "Estética Facial", 190.0, 60),
    (3, "DER", "Dermatología Clínica", 95.0, 30),
    (4, "OPT", "Optometría Integral", 65.0, 30),
    (5, "ORT", "Ortodoncia y Alineadores", 280.0, 45),
]

SQLITE_DDL = """
DROP VIEW IF EXISTS vw_embudo_comercial_canal;
DROP VIEW IF EXISTS vw_noshow_horario_especialidad;
DROP VIEW IF EXISTS vw_speed_to_lead_sla;
DROP VIEW IF EXISTS vw_cartera_salud_antiguedad;
DROP TABLE IF EXISTS fact_cartera_tratamientos;
DROP TABLE IF EXISTS fact_citas;
DROP TABLE IF EXISTS fact_leads;
DROP TABLE IF EXISTS dim_clinica;
DROP TABLE IF EXISTS dim_especialidad;
DROP TABLE IF EXISTS dim_canal;
DROP TABLE IF EXISTS dim_fecha;

CREATE TABLE dim_fecha (
  fecha_id INTEGER PRIMARY KEY,
  fecha TEXT NOT NULL UNIQUE,
  anio INTEGER NOT NULL,
  trimestre INTEGER NOT NULL,
  mes INTEGER NOT NULL,
  nombre_mes TEXT NOT NULL,
  dia_semana INTEGER NOT NULL,
  nombre_dia TEXT NOT NULL,
  es_fin_semana INTEGER NOT NULL
);

CREATE TABLE dim_canal (
  canal_id INTEGER PRIMARY KEY,
  codigo_canal TEXT NOT NULL UNIQUE,
  nombre_canal TEXT NOT NULL,
  es_pagado INTEGER NOT NULL
);

CREATE TABLE dim_especialidad (
  especialidad_id INTEGER PRIMARY KEY,
  codigo TEXT NOT NULL UNIQUE,
  nombre TEXT NOT NULL,
  ticket_ref_usd REAL NOT NULL CHECK (ticket_ref_usd > 0),
  duracion_min INTEGER NOT NULL
);

CREATE TABLE dim_clinica (
  clinica_id INTEGER PRIMARY KEY,
  codigo_clinica TEXT NOT NULL UNIQUE,
  nombre_clinica TEXT NOT NULL,
  zona_ciudad TEXT NOT NULL,
  ciudad TEXT NOT NULL
);

CREATE TABLE fact_leads (
  lead_id INTEGER PRIMARY KEY,
  lead_code TEXT NOT NULL UNIQUE,
  fecha_id INTEGER NOT NULL REFERENCES dim_fecha(fecha_id),
  clinica_id INTEGER NOT NULL REFERENCES dim_clinica(clinica_id),
  canal_id INTEGER NOT NULL REFERENCES dim_canal(canal_id),
  especialidad_id INTEGER NOT NULL REFERENCES dim_especialidad(especialidad_id),
  hora_ingreso INTEGER NOT NULL CHECK (hora_ingreso BETWEEN 0 AND 23),
  fuera_horario INTEGER NOT NULL,
  tiempo_respuesta_s INTEGER NOT NULL CHECK (tiempo_respuesta_s >= 0),
  etapa_final TEXT NOT NULL CHECK (etapa_final IN ('nuevo_lead','calificado','cita_agendada','asistio_cerrado','descartado')),
  costo_lead_usd REAL NOT NULL CHECK (costo_lead_usd >= 0)
);

CREATE TABLE fact_citas (
  cita_id INTEGER PRIMARY KEY,
  cita_code TEXT NOT NULL UNIQUE,
  lead_id INTEGER NOT NULL REFERENCES fact_leads(lead_id),
  fecha_cita_id INTEGER NOT NULL REFERENCES dim_fecha(fecha_id),
  clinica_id INTEGER NOT NULL REFERENCES dim_clinica(clinica_id),
  especialidad_id INTEGER NOT NULL REFERENCES dim_especialidad(especialidad_id),
  franja_horaria TEXT NOT NULL CHECK (franja_horaria IN ('manana','tarde','nocturno')),
  recordatorio_24h INTEGER NOT NULL,
  estado_cita TEXT NOT NULL CHECK (estado_cita IN ('asistio','no_show','reprogramada','cancelada')),
  ingreso_usd REAL NOT NULL CHECK (ingreso_usd >= 0)
);

CREATE TABLE fact_cartera_tratamientos (
  cuenta_id INTEGER PRIMARY KEY,
  cuenta_code TEXT NOT NULL UNIQUE,
  cita_id INTEGER NOT NULL REFERENCES fact_citas(cita_id),
  fecha_corte_id INTEGER NOT NULL REFERENCES dim_fecha(fecha_id),
  clinica_id INTEGER NOT NULL REFERENCES dim_clinica(clinica_id),
  especialidad_id INTEGER NOT NULL REFERENCES dim_especialidad(especialidad_id),
  monto_total_usd REAL NOT NULL CHECK (monto_total_usd > 0),
  monto_pagado_usd REAL NOT NULL CHECK (monto_pagado_usd >= 0 AND monto_pagado_usd <= monto_total_usd),
  saldo_pendiente_usd REAL NOT NULL CHECK (saldo_pendiente_usd >= 0),
  dias_mora INTEGER NOT NULL CHECK (dias_mora >= 0),
  promesa_pago_activa INTEGER NOT NULL
);
"""

SQLITE_VIEWS = """
CREATE VIEW vw_embudo_comercial_canal AS
SELECT
  c.nombre_canal AS canal,
  c.es_pagado,
  COUNT(l.lead_id) AS total_leads,
  SUM(CASE WHEN l.etapa_final IN ('calificado','cita_agendada','asistio_cerrado') THEN 1 ELSE 0 END) AS leads_calificados,
  SUM(CASE WHEN l.etapa_final IN ('cita_agendada','asistio_cerrado') THEN 1 ELSE 0 END) AS citas_agendadas,
  SUM(CASE WHEN l.etapa_final = 'asistio_cerrado' THEN 1 ELSE 0 END) AS citas_asistidas,
  ROUND(CAST(SUM(CASE WHEN l.etapa_final = 'asistio_cerrado' THEN 1 ELSE 0 END) AS REAL) / NULLIF(COUNT(l.lead_id), 0), 4) AS tasa_lead_a_asistencia,
  ROUND(SUM(l.costo_lead_usd), 2) AS gasto_pauta_usd,
  ROUND(SUM(l.costo_lead_usd) / NULLIF(COUNT(l.lead_id), 0), 2) AS cpl_usd,
  ROUND(COALESCE(SUM(ct.ingreso_usd), 0.0), 2) AS ingresos_cerrados_usd
FROM fact_leads l
JOIN dim_canal c ON c.canal_id = l.canal_id
LEFT JOIN fact_citas ct ON ct.lead_id = l.lead_id AND ct.estado_cita = 'asistio'
GROUP BY c.nombre_canal, c.es_pagado
ORDER BY ingresos_cerrados_usd DESC;

CREATE VIEW vw_noshow_horario_especialidad AS
SELECT
  e.nombre AS especialidad,
  ct.franja_horaria,
  COUNT(ct.cita_id) AS total_citas,
  SUM(CASE WHEN ct.estado_cita = 'asistio' THEN 1 ELSE 0 END) AS asistencias,
  SUM(CASE WHEN ct.estado_cita = 'no_show' THEN 1 ELSE 0 END) AS no_shows,
  ROUND(CAST(SUM(CASE WHEN ct.estado_cita = 'no_show' THEN 1 ELSE 0 END) AS REAL) / NULLIF(COUNT(ct.cita_id), 0), 4) AS tasa_no_show,
  ROUND(CAST(SUM(CASE WHEN ct.estado_cita = 'no_show' AND ct.recordatorio_24h = 1 THEN 1 ELSE 0 END) AS REAL) / NULLIF(SUM(CASE WHEN ct.recordatorio_24h = 1 THEN 1 ELSE 0 END), 0), 4) AS tasa_no_show_con_recordatorio,
  ROUND(CAST(SUM(CASE WHEN ct.estado_cita = 'no_show' AND ct.recordatorio_24h = 0 THEN 1 ELSE 0 END) AS REAL) / NULLIF(SUM(CASE WHEN ct.recordatorio_24h = 0 THEN 1 ELSE 0 END), 0), 4) AS tasa_no_show_sin_recordatorio
FROM fact_citas ct
JOIN dim_especialidad e ON e.especialidad_id = ct.especialidad_id
GROUP BY e.nombre, ct.franja_horaria
ORDER BY tasa_no_show DESC;

CREATE VIEW vw_speed_to_lead_sla AS
SELECT
  cl.nombre_clinica,
  l.fuera_horario,
  COUNT(l.lead_id) AS leads,
  ROUND(AVG(l.tiempo_respuesta_s), 1) AS promedio_respuesta_seg,
  ROUND(CAST(SUM(CASE WHEN l.tiempo_respuesta_s <= 60 THEN 1 ELSE 0 END) AS REAL) / NULLIF(COUNT(l.lead_id), 0), 4) AS pct_dentro_sla_60s,
  ROUND(CAST(SUM(CASE WHEN l.etapa_final = 'asistio_cerrado' THEN 1 ELSE 0 END) AS REAL) / NULLIF(COUNT(l.lead_id), 0), 4) AS tasa_conversion_asistencia
FROM fact_leads l
JOIN dim_clinica cl ON cl.clinica_id = l.clinica_id
GROUP BY cl.nombre_clinica, l.fuera_horario
ORDER BY cl.nombre_clinica, l.fuera_horario;

CREATE VIEW vw_cartera_salud_antiguedad AS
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
  SUM(promesa_pago_activa) AS cuentas_con_promesa
FROM fact_cartera_tratamientos
GROUP BY 1
ORDER BY 1;
"""


def build_warehouse(output_dir: Path, num_leads: int = 3200, seed: int = 42) -> dict[str, Any]:
    rng = random.Random(seed)
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_dir = output_dir / "csv"
    csv_dir.mkdir(parents=True, exist_ok=True)
    db_path = output_dir / "clinics_dw.db"

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(SQLITE_DDL)

    # 1. Populate dim_fecha (full year 2026)
    start = dt.date(2026, 1, 1)
    fechas: list[tuple[Any, ...]] = []
    fecha_ids: list[int] = []
    for i in range(365):
        d = start + dt.timedelta(days=i)
        fid = int(d.strftime("%Y%m%d"))
        dow = d.isoweekday()
        fechas.append((
            fid, d.isoformat(), d.year, (d.month - 1) // 3 + 1, d.month,
            MONTH_NAMES_ES[d.month], dow, DAY_NAMES_ES[dow], 1 if dow >= 6 else 0,
        ))
        fecha_ids.append(fid)
    conn.executemany("INSERT INTO dim_fecha VALUES (?,?,?,?,?,?,?,?,?)", fechas)
    conn.executemany("INSERT INTO dim_canal VALUES (?,?,?,?)", CANALES)
    conn.executemany("INSERT INTO dim_especialidad VALUES (?,?,?,?,?)", ESPECIALIDADES)
    conn.executemany("INSERT INTO dim_clinica VALUES (?,?,?,?,?)", CLINICAS)

    # 2. Generate synthetic leads, appointments, and installment receivables
    leads_rows: list[tuple[Any, ...]] = []
    citas_rows: list[tuple[Any, ...]] = []
    cartera_rows: list[tuple[Any, ...]] = []

    ticket_by_esp = {e[0]: e[3] for e in ESPECIALIDADES}
    canal_weights = [0.34, 0.22, 0.18, 0.14, 0.12]
    canal_cpl = {1: 4.8, 2: 3.9, 3: 6.2, 4: 0.0, 5: 0.0}
    clinica_weights = [0.26, 0.21, 0.22, 0.17, 0.14]
    esp_weights = [0.28, 0.22, 0.18, 0.14, 0.18]
    corte_fecha_id = 20261215

    cita_id = 0
    cuenta_id = 0

    for lead_id in range(1, num_leads + 1):
        fid = rng.choice(fecha_ids[:345])
        clinica_id = rng.choices([c[0] for c in CLINICAS], weights=clinica_weights, k=1)[0]
        canal_id = rng.choices([c[0] for c in CANALES], weights=canal_weights, k=1)[0]
        esp_id = rng.choices([e[0] for e in ESPECIALIDADES], weights=esp_weights, k=1)[0]

        hora = rng.choices(list(range(8, 23)), weights=[5, 7, 8, 8, 7, 6, 7, 8, 9, 8, 7, 8, 7, 4, 2], k=1)[0]
        fuera_horario = 1 if (hora >= 18 or hora < 9) else 0

        # Simulate Botify-style fast SLA on ~60% of leads vs slow manual on ~40%
        fast_sla = rng.random() < (0.62 if fuera_horario else 0.58)
        if fast_sla:
            resp_s = rng.randint(4, 48)
        else:
            resp_s = rng.randint(900, 14400) if fuera_horario else rng.randint(420, 5400)

        base_cpl = canal_cpl[canal_id]
        costo_lead = round(base_cpl * rng.uniform(0.75, 1.3), 2) if base_cpl > 0 else 0.0

        # Conversion correlates strongly with fast response (< 60 s)
        p_agenda = 0.52 if fast_sla else 0.27
        if canal_id == 5:  # Referrals convert higher
            p_agenda += 0.18

        r = rng.random()
        if r < p_agenda:
            cita_id += 1
            lead_idx = fecha_ids.index(fid)
            cita_fid = fecha_ids[min(lead_idx + rng.randint(1, 7), len(fecha_ids) - 1)]
            franja = rng.choices(["manana", "tarde", "nocturno"], weights=[0.38, 0.40, 0.22], k=1)[0]
            recordatorio = 1 if (fast_sla or rng.random() < 0.35) else 0

            # Higher no-show probability at night and without 24h reminder (matches real pattern)
            p_noshow = 0.14
            if franja == "nocturno":
                p_noshow += 0.16
            if not recordatorio:
                p_noshow += 0.12
            if esp_id == 4:
                p_noshow += 0.04

            outcome_r = rng.random()
            if outcome_r < p_noshow:
                estado_cita = "no_show"
                etapa_final = "cita_agendada"
                ingreso = 0.0
            elif outcome_r < p_noshow + 0.08:
                estado_cita = "reprogramada"
                etapa_final = "cita_agendada"
                ingreso = 0.0
            elif outcome_r < p_noshow + 0.13:
                estado_cita = "cancelada"
                etapa_final = "descartado"
                ingreso = 0.0
            else:
                estado_cita = "asistio"
                etapa_final = "asistio_cerrado"
                ingreso = round(ticket_by_esp[esp_id] * rng.uniform(0.85, 1.35), 2)

            citas_rows.append((
                cita_id, f"CIT-{cita_id:05d}", lead_id, cita_fid,
                clinica_id, esp_id, franja, recordatorio, estado_cita, ingreso,
            ))

            # Installment receivables for higher-ticket treatments
            if estado_cita == "asistio" and rng.random() < 0.48:
                cuenta_id += 1
                monto_total = round(ingreso * rng.uniform(2.2, 4.5), 2)
                dias_mora = rng.choices([0, 12, 26, 44, 78], weights=[0.42, 0.22, 0.14, 0.12, 0.10], k=1)[0]
                pct_pagado = rng.uniform(0.55, 0.90) if dias_mora == 0 else rng.uniform(0.15, 0.65)
                monto_pagado = round(monto_total * pct_pagado, 2)
                saldo = round(monto_total - monto_pagado, 2)
                promesa = 1 if (dias_mora > 0 and rng.random() < 0.45) else 0
                cartera_rows.append((
                    cuenta_id, f"CTA-{cuenta_id:05d}", cita_id, corte_fecha_id,
                    clinica_id, esp_id, monto_total, monto_pagado, saldo, dias_mora, promesa,
                ))
        elif r < p_agenda + 0.26:
            etapa_final = "calificado"
        elif r < p_agenda + 0.40:
            etapa_final = "nuevo_lead"
        else:
            etapa_final = "descartado"

        leads_rows.append((
            lead_id, f"LD-{lead_id:05d}", fid, clinica_id, canal_id,
            esp_id, hora, fuera_horario, resp_s, etapa_final, costo_lead,
        ))

    conn.executemany("INSERT INTO fact_leads VALUES (?,?,?,?,?,?,?,?,?,?,?)", leads_rows)
    conn.executemany("INSERT INTO fact_citas VALUES (?,?,?,?,?,?,?,?,?,?)", citas_rows)
    conn.executemany("INSERT INTO fact_cartera_tratamientos VALUES (?,?,?,?,?,?,?,?,?,?,?)", cartera_rows)
    conn.executescript(SQLITE_VIEWS)
    conn.commit()

    # 3. Data quality assertions
    fk_errors = conn.execute("PRAGMA foreign_key_check;").fetchall()
    assert not fk_errors, f"Foreign key violations detected: {fk_errors}"
    neg_amounts = conn.execute(
        "SELECT COUNT(*) FROM fact_citas WHERE ingreso_usd < 0"
    ).fetchone()[0]
    assert neg_amounts == 0, "Negative appointment revenue found"

    # 4. Export views to CSV for Power BI Direct Import
    view_names = [
        "vw_embudo_comercial_canal",
        "vw_noshow_horario_especialidad",
        "vw_speed_to_lead_sla",
        "vw_cartera_salud_antiguedad",
    ]
    summary_views: dict[str, list[dict[str, Any]]] = {}
    for vname in view_names:
        cur = conn.execute(f"SELECT * FROM {vname}")
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        summary_views[vname] = [dict(zip(cols, r)) for r in rows]
        with (csv_dir / f"{vname}.csv").open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(cols)
            writer.writerows(rows)

    all_resp = [r[8] for r in leads_rows]
    fast_conv = conn.execute(
        "SELECT AVG(CASE WHEN etapa_final='asistio_cerrado' THEN 1.0 ELSE 0.0 END) FROM fact_leads WHERE tiempo_respuesta_s <= 60"
    ).fetchone()[0]
    slow_conv = conn.execute(
        "SELECT AVG(CASE WHEN etapa_final='asistio_cerrado' THEN 1.0 ELSE 0.0 END) FROM fact_leads WHERE tiempo_respuesta_s > 60"
    ).fetchone()[0]
    total_rows = len(fechas) + len(CLINICAS) + len(CANALES) + len(ESPECIALIDADES) + len(leads_rows) + len(citas_rows) + len(cartera_rows)

    kpis: dict[str, Any] = {
        "warehouse_total_rows": total_rows,
        "fact_leads_count": len(leads_rows),
        "fact_citas_count": len(citas_rows),
        "fact_cartera_count": len(cartera_rows),
        "median_speed_to_lead_sec": round(statistics.median(all_resp), 1),
        "conversion_sla_under_60s": round(float(fast_conv), 4),
        "conversion_sla_over_60s": round(float(slow_conv), 4),
        "views": summary_views,
    }
    (output_dir / "executive_kpis.json").write_text(
        json.dumps(kpis, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    conn.close()
    return kpis


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Health Clinics BI Warehouse")
    parser.add_argument("--output-dir", default="output", help="Output folder for SQLite DB, CSVs, and JSON")
    parser.add_argument("--leads", type=int, default=3200, help="Number of synthetic leads to generate")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed")
    args = parser.parse_args()

    kpis = build_warehouse(Path(args.output_dir), num_leads=args.leads, seed=args.seed)
    print(
        f"OK: built clinics_dw.db ({kpis['warehouse_total_rows']} total rows | "
        f"leads={kpis['fact_leads_count']}, citas={kpis['fact_citas_count']}, "
        f"cartera={kpis['fact_cartera_count']})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
