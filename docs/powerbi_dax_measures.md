# Power BI DAX Measures Catalog & 2-Page Executive Layout

All measures assume the Star Schema loaded from `output/csv/` or PostgreSQL (`sql/01_postgres_star_schema.sql`).

## Core Measures (Copy/Paste into Power BI)

```dax
Total Leads = COUNTROWS(fact_leads)

Qualified Leads =
CALCULATE(
    [Total Leads],
    fact_leads[etapa_final] IN {"calificado", "cita_agendada", "asistio_cerrado"}
)

Scheduled Appointments = COUNTROWS(fact_citas)

Attended Appointments =
CALCULATE(
    [Scheduled Appointments],
    fact_citas[estado_cita] = "asistio"
)

Lead-to-Show Rate % =
DIVIDE([Attended Appointments], [Total Leads], 0)

No-Show Count =
CALCULATE(
    [Scheduled Appointments],
    fact_citas[estado_cita] = "no_show"
)

No-Show Rate % =
DIVIDE([No-Show Count], [Scheduled Appointments], 0)

Speed-to-Lead Median (s) =
MEDIAN(fact_leads[tiempo_respuesta_s])

% Leads Within 60s SLA =
DIVIDE(
    CALCULATE([Total Leads], fact_leads[tiempo_respuesta_s] <= 60),
    [Total Leads],
    0
)

Ad Spend USD = SUM(fact_leads[costo_lead_usd])

Closed Revenue USD = SUM(fact_citas[ingreso_usd])

Cost per Attended Appointment USD =
DIVIDE([Ad Spend USD], [Attended Appointments], 0)

Receivables Balance +30d USD =
CALCULATE(
    SUM(fact_cartera_tratamientos[saldo_pendiente_usd]),
    fact_cartera_tratamientos[dias_mora] > 30
)
```

## Recommended 2-Page Dashboard Structure

1. **Page 1 — Commercial Funnel & Agenda Occupancy:** KPI cards (`Total Leads`, `Speed-to-Lead Median (s)`, `Lead-to-Show Rate %`, `No-Show Rate %`), funnel chart by stage, matrix heatmap of `No-Show Rate %` by `franja_horaria` × `especialidad`, and channel attribution table.
2. **Page 2 — Revenue, Acquisition Cost & Receivables:** `Closed Revenue USD` trend by month, `Cost per Attended Appointment USD` by channel, aging column chart (`0_corriente`, `1_30_dias`, `31_60_dias`, `mas_60_dias`), and executive action notes.
