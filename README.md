# health-clinics-bi-warehouse

[![CI](https://github.com/MAKER117/health-clinics-bi-warehouse/actions/workflows/ci.yml/badge.svg)](https://github.com/MAKER117/health-clinics-bi-warehouse/actions/workflows/ci.yml) ![License: MIT](https://img.shields.io/badge/License-MIT-0F6E56.svg)

Production-grade **Star Schema Data Warehouse & Power BI Analytics** portfolio project for private healthcare clinics (dentistry, aesthetics, dermatology, optometry).

> **LOPDP Ecuador Privacy Compliance:** Zero clinical diagnoses, prescriptions, or medical histories are stored. Only administrative, commercial, scheduling, and receivables data are modeled.

![Executive Dashboard Preview](docs/assets/dashboard_preview.svg)

## Verified Sample Output (`seed=42`, 5,435 Total Rows)

| Channel | Leads | Attended | Conv. % | Ad Spend (USD) | Closed Revenue (USD) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Instagram Ads (WhatsApp) | 1,101 | 325 | 29.5% | $5,406 | $56,740 |
| Facebook Ads (WhatsApp) | 701 | 183 | 26.1% | $2,792 | $32,096 |
| Google Search / Maps | 605 | 171 | 28.3% | $3,852 | $29,745 |
| Referidos de Pacientes | 354 | 145 | 41.0% | $0 | $25,315 |
| Instagram Orgánico | 439 | 133 | 30.3% | $0 | $24,251 |

- **Speed-to-Lead SLA Impact:** **38.4%** attendance conversion when answered in `<= 60s` vs **17.9%** when `> 60s`.

## Architecture

```mermaid
flowchart LR
  A["Synthetic ETL (Python)"] --> B["Star Schema (PostgreSQL / SQLite)"]
  B --> C["dim_fecha · dim_canal · dim_especialidad · dim_clinica"]
  B --> D["fact_leads · fact_citas · fact_cartera_tratamientos"]
  D --> E["4 Executive SQL Views"]
  E --> F["Power BI CSV Exports + DAX Catalog"]
```

## Key Features
- **`sql/01_postgres_star_schema.sql`**: Production PostgreSQL/Supabase DDL with `CHECK` constraints, indexes, generated balance columns, and Row Level Security (RLS).
- **`sql/02_analytical_views.sql`**: 4 executive SQL views (`vw_embudo_comercial_canal`, `vw_noshow_horario_especialidad`, `vw_speed_to_lead_sla`, `vw_cartera_salud_antiguedad`).
- **`src/build_warehouse.py`**: Deterministic Python stdlib ETL generating **5,435 rows**, running foreign-key and balance integrity checks, and exporting Power BI-ready CSVs + JSON KPIs.
- **`docs/powerbi_dax_measures.md`**: 12 ready-to-use DAX measures and a 2-page executive dashboard layout.

## Quickstart & Tests

```bash
python3 src/build_warehouse.py --output-dir output
python3 -m unittest discover -s tests -v
```

---

## Resumen en Español
Data Warehouse en **esquema estrella** para clínicas privadas y centros ambulatorios en Ecuador: atribución por canal, mapa de calor de *no-show* por franja horaria, SLA de primera respuesta (`< 60 s`) y antigüedad de cartera de tratamientos por cuotas, listo para conectar con **Power BI** y **Supabase/PostgreSQL**.
