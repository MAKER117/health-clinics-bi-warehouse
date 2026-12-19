# health-clinics-bi-warehouse

Production-grade **Star Schema Data Warehouse & Power BI Analytics** portfolio project for private healthcare clinics (dentistry, aesthetics, dermatology, optometry).

> **LOPDP Ecuador Privacy Compliance:** Zero clinical diagnoses, prescriptions, or medical histories are stored. Only administrative, commercial, scheduling, and receivables data are modeled.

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
- **`src/build_warehouse.py`**: Deterministic Python stdlib ETL generating **5,200+ rows**, running foreign-key and balance integrity checks, and exporting Power BI-ready CSVs + JSON KPIs.
- **`docs/powerbi_dax_measures.md`**: 12 ready-to-use DAX measures and a 2-page executive dashboard layout.

## Quickstart & Tests

```bash
python3 src/build_warehouse.py --output-dir output
python3 -m unittest discover -s tests -v
```

---

## Resumen en Español
Data Warehouse en **esquema estrella** para clínicas privadas y centros ambulatorios en Ecuador: atribución por canal, mapa de calor de *no-show* por franja horaria, SLA de primera respuesta (`< 60 s`) y antigüedad de cartera de tratamientos por cuotas, listo para conectar con **Power BI** y **Supabase/PostgreSQL**.
