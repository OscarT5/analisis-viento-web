import csv
import tempfile
import unittest
from pathlib import Path

import openpyxl

from app.exporting import build_moment_export_rows, write_moments_workbook
from app.models import Analysis
from app.services import calculate_moments, iter_moment_samples


class CalculateMomentsTests(unittest.TestCase):
    def test_export_rows_preserve_full_date_and_optional_exact_time(self):
        analysis = Analysis(
            id="test-analysis",
            original_filename="moments.csv",
            file_path="unused",
            parameters={
                "start_datetime": "2026-01-11T00:00:00.100000",
                "result_metadata": {
                    "sample_count": 1,
                    "sum_v": 2.0,
                    "sum_v2": 4.0,
                    "sum_v3": 8.0,
                    "sum_v4": 16.0,
                },
            },
            status="completed",
        )

        with_timestamp = build_moment_export_rows([analysis], True)[0]
        without_timestamp = build_moment_export_rows([analysis], False)[0]

        self.assertEqual(with_timestamp["Fecha"], "2026-01-11")
        self.assertEqual(with_timestamp["fecha_hora_inicio"].microsecond, 100000)
        self.assertNotIn("fecha_hora_inicio", without_timestamp)

    def test_writes_average_sheet_first_and_daily_sheets(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "moments.xlsx"
            first_source = Path(directory) / "2026-01-11.csv"
            first_source.write_text(
                "TIMESTAMP,Ux,Uy,Uz\n"
                "00:00:00.1,3,4,0\n"
                "00:00:00.2,,,\n"
                "00:00:00.3,1,2,2\n",
                encoding="utf-8",
            )
            second_source = Path(directory) / "2026-01-12.csv"
            second_source.write_text(
                "TIMESTAMP,Ux,Uy,Uz\n00:00:00.1,0,0,2\n",
                encoding="utf-8",
            )
            rows = [
                {"Fecha": "2026-01-11", "ni": 10, "sum vi": 20.0, "sum vi^2": 40.0, "sum vi^3": 80.0, "sum vi^4": 160.0},
                {"Fecha": "2026-01-12", "ni": 30, "sum vi": 60.0, "sum vi^2": 120.0, "sum vi^3": 240.0, "sum vi^4": 480.0},
            ]
            analyses = [
                Analysis(
                    id="first",
                    original_filename="first.csv",
                    file_path=str(first_source),
                    parameters={"start_datetime": "2026-01-11T00:00:00.1", "components": ["u", "v", "w"]},
                    status="completed",
                ),
                Analysis(
                    id="second",
                    original_filename="second.csv",
                    file_path=str(second_source),
                    parameters={"start_datetime": "2026-01-12T00:00:00.1", "components": ["u", "v", "w"]},
                    status="completed",
                ),
            ]
            write_moments_workbook(path, analyses, rows, True, True)

            workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
            self.assertEqual(workbook.sheetnames, ["promedio", "2026-01-11", "2026-01-12"])
            self.assertEqual(list(workbook["promedio"].values)[1], (
                "Promedio de días", 20, 40.0, 80.0, 160.0, 320.0,
            ))
            self.assertEqual(next(workbook["2026-01-11"].values)[0], "Fecha y hora")
            first_day = list(workbook["2026-01-11"].values)
            sample = first_day[1]
            self.assertEqual(sample[0].microsecond, 100000)
            self.assertEqual(sample[1:], (3, 4, 0, 5, 25, 125, 625))
            self.assertEqual(first_day[2][0].microsecond, 300000)
            self.assertEqual(first_day[2][1:], (1, 2, 2, 3, 9, 27, 81))
            workbook.close()

    def test_writes_only_daily_table_when_average_sheets_are_excluded(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "moments.xlsx"
            rows = [{"Fecha": "2026-01-11", "ni": 10, "sum vi": 20.0, "sum vi^2": 40.0, "sum vi^3": 80.0, "sum vi^4": 160.0}]
            analysis = Analysis(
                id="summary-only",
                original_filename="missing.csv",
                file_path="missing.csv",
                parameters={"start_datetime": "2026-01-11T00:00:00", "components": ["u", "v"]},
                status="completed",
            )
            write_moments_workbook(path, [analysis], rows, True, False)

            workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
            self.assertEqual(workbook.sheetnames, ["momentos"])
            self.assertEqual(list(workbook["momentos"].values)[1], tuple(rows[0].values()))
            workbook.close()

    def test_imported_calculated_rows_keep_components_and_existing_powers(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "calculated.csv"
            path.write_text(
                "TIMESTAMP,Ux,Uy,Uz,Magnitud horizontal,vi^2,vi^3,vi^4\n"
                "00:00:00.1,3,4,0,5,26,130,650\n",
                encoding="utf-8",
            )
            sample = next(iter_moment_samples(path, "calculated"))

        self.assertEqual(sample.components, {"u": 3.0, "v": 4.0, "w": 0.0})
        self.assertEqual(sample.speed, 5.0)
        self.assertEqual(sample.powers, (26.0, 130.0, 650.0))

    def test_reads_campbell_csv_and_skips_missing_samples(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "raw.csv"
            with path.open("w", encoding="utf-8", newline="") as output:
                writer = csv.writer(output)
                writer.writerows([
                    ["TOA5", "station"],
                    ["TIMESTAMP", "RECORD", "Ux", "Uy", "Uz"],
                    ["TS", "RN", "m/s", "m/s", "m/s"],
                    ["00:00.1", 1, 3, 4, 0],
                    ["00:00.2", 2, None, None, None],
                    ["00:00.3", 3, 0, 0, 0],
                ])

            result = calculate_moments(path)

        self.assertEqual(result, {
            "sample_count": 2,
            "sum_v": 5.0,
            "sum_v2": 25.0,
            "sum_v3": 125.0,
            "sum_v4": 625.0,
        })

    def test_calculates_moments_using_only_selected_w_component(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "components.csv"
            with path.open("w", encoding="utf-8", newline="") as output:
                writer = csv.writer(output)
                writer.writerows([
                    ["TIMESTAMP", "Ux", "Uy", "Uz"],
                    ["00:00.1", 3, 4, 12],
                ])

            result = calculate_moments(path, components=["w"])

        self.assertEqual(result, {
            "sample_count": 1,
            "sum_v": 12.0,
            "sum_v2": 144.0,
            "sum_v3": 1728.0,
            "sum_v4": 20736.0,
        })

    def test_rejects_selected_component_missing_from_header(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "components.csv"
            with path.open("w", encoding="utf-8", newline="") as output:
                writer = csv.writer(output)
                writer.writerows([
                    ["TIMESTAMP", "Ux", "Uy"],
                    ["00:00.1", 3, 4],
                ])

            with self.assertRaisesRegex(ValueError, "no contiene las componentes seleccionadas: W"):
                calculate_moments(path, components=["w"])

    def test_accepts_headerless_xlsx_and_returns_null_for_empty_data(self):
        with tempfile.TemporaryDirectory() as directory:
            raw_path = Path(directory) / "raw.xlsx"
            workbook = openpyxl.Workbook()
            sheet = workbook.active
            sheet.append([3, 4, 100])
            sheet.append([None, None, None])
            workbook.save(raw_path)
            workbook.close()

            empty_path = Path(directory) / "empty.xlsx"
            workbook = openpyxl.Workbook()
            sheet = workbook.active
            sheet.append(["TIMESTAMP", "RECORD", "Ux", "Uy"])
            sheet.append(["TS", "RN", "m/s", "m/s"])
            workbook.save(empty_path)
            workbook.close()

            raw_result = calculate_moments(raw_path)
            empty_result = calculate_moments(empty_path)

        self.assertEqual(raw_result["sample_count"], 1)
        self.assertEqual(raw_result["sum_v"], 5.0)
        self.assertEqual(raw_result["sum_v2"], 25.0)
        self.assertEqual(raw_result["sum_v3"], 125.0)
        self.assertEqual(raw_result["sum_v4"], 625.0)
        self.assertEqual(empty_result, {
            "sample_count": 0,
            "sum_v": None,
            "sum_v2": None,
            "sum_v3": None,
            "sum_v4": None,
        })

    def test_imports_existing_magnitude_and_power_columns(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "calculated.csv"
            with path.open("w", encoding="utf-8", newline="") as output:
                writer = csv.writer(output)
                writer.writerows([
                    ["TIMESTAMP", "Magnitud horizontal", "vi^2", "vi^3", "vi^4"],
                    ["00:00.1", 5, 26, 130, 650],
                    ["00:00.2", 2, None, None, None],
                ])

            result = calculate_moments(path, source_kind="calculated")

        self.assertEqual(result, {
            "sample_count": 2,
            "sum_v": 7.0,
            "sum_v2": 30.0,
            "sum_v3": 138.0,
            "sum_v4": 666.0,
        })

    def test_imports_calculated_excel_columns(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "calculated.xlsx"
            workbook = openpyxl.Workbook()
            sheet = workbook.active
            sheet.append(["TOA5", "station"])
            sheet.append(["TIMESTAMP", "RECORD", "Ux", "Uy", None, "Magnitud horizontal", None, "vi^2", "vi^3", "Vi^4"])
            sheet.append(["TS", "RN", "m/s", "m/s", None, None, None, None, None, None])
            sheet.append(["02/01/2017 0:00", 1, 3, 4, None, 5, None, 25, 125, 625])
            sheet.append([None, None, None, None, None, 5, None, 25, 125, 625])
            workbook.save(path)
            workbook.close()

            result = calculate_moments(path, source_kind="calculated")

        self.assertEqual(result, {
            "sample_count": 1,
            "sum_v": 5.0,
            "sum_v2": 25.0,
            "sum_v3": 125.0,
            "sum_v4": 625.0,
        })


if __name__ == "__main__":
    unittest.main()
