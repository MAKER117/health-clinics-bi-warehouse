#!/usr/bin/env python3
"""Unit tests for Health Clinics BI Warehouse ETL and SQL analytical views."""

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from build_warehouse import build_warehouse  # noqa: E402


class TestHealthClinicsWarehouse(unittest.TestCase):
    def test_etl_build_volume_and_business_invariants(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            kpis = build_warehouse(out_dir, num_leads=3200, seed=42)

            # Volume check (> 5,000 rows across star schema)
            self.assertGreater(kpis["warehouse_total_rows"], 5000)
            self.assertEqual(kpis["fact_leads_count"], 3200)
            self.assertGreater(kpis["fact_citas_count"], 800)
            self.assertGreater(kpis["fact_cartera_count"], 200)

            # Fast SLA must outperform slow SLA in appointment attendance
            self.assertGreater(kpis["conversion_sla_under_60s"], kpis["conversion_sla_over_60s"])

            # Verify exported CSVs and SQLite views
            for view_name in (
                "vw_embudo_comercial_canal",
                "vw_noshow_horario_especialidad",
                "vw_speed_to_lead_sla",
                "vw_cartera_salud_antiguedad",
            ):
                self.assertTrue((out_dir / "csv" / f"{view_name}.csv").exists())
                self.assertGreater(len(kpis["views"][view_name]), 0)

            conn = sqlite3.connect(out_dir / "clinics_dw.db")
            try:
                no_show_night = conn.execute(
                    "SELECT AVG(tasa_no_show) FROM vw_noshow_horario_especialidad WHERE franja_horaria='nocturno'"
                ).fetchone()[0]
                no_show_morning = conn.execute(
                    "SELECT AVG(tasa_no_show) FROM vw_noshow_horario_especialidad WHERE franja_horaria='manana'"
                ).fetchone()[0]
                self.assertGreater(no_show_night, no_show_morning)

                # Balance integrity check
                bad_balances = conn.execute(
                    "SELECT COUNT(*) FROM fact_cartera_tratamientos WHERE ABS((monto_total_usd - monto_pagado_usd) - saldo_pendiente_usd) > 0.02"
                ).fetchone()[0]
                self.assertEqual(bad_balances, 0)
            finally:
                conn.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
