"""Tests for exporters."""

import csv
import json
import tempfile
from pathlib import Path

import openpyxl
import pytest

from sf_releasenote.exporters.csv_exporter import CsvExporter
from sf_releasenote.exporters.excel import ExcelExporter
from sf_releasenote.exporters.json_exporter import JsonExporter


@pytest.fixture
def tmp_dir(tmp_path):
    return tmp_path


class TestJsonExporter:
    def test_creates_file(self, sample_result, tmp_dir):
        exporter = JsonExporter()
        out = exporter.export(sample_result, tmp_dir, "test")
        assert out.exists()
        assert out.suffix == ".json"

    def test_structure(self, sample_result, tmp_dir):
        exporter = JsonExporter()
        out = exporter.export(sample_result, tmp_dir, "test")
        data = json.loads(out.read_text(encoding="utf-8"))
        assert "metadata" in data
        assert "notes" in data
        meta = data["metadata"]
        assert meta["version"] == "Spring '26"
        assert meta["total_count"] == 2
        assert len(data["notes"]) == 2

    def test_metadata_fields(self, sample_result, tmp_dir):
        exporter = JsonExporter()
        out = exporter.export(sample_result, tmp_dir, "test")
        data = json.loads(out.read_text(encoding="utf-8"))
        meta = data["metadata"]
        assert "fetched_at" in meta
        assert "error_count" in meta


class TestCsvExporter:
    def test_creates_file(self, sample_result, tmp_dir):
        exporter = CsvExporter()
        out = exporter.export(sample_result, tmp_dir, "test")
        assert out.exists()
        assert out.suffix == ".csv"

    def test_utf8_bom(self, sample_result, tmp_dir):
        exporter = CsvExporter()
        out = exporter.export(sample_result, tmp_dir, "test")
        raw = out.read_bytes()
        assert raw[:3] == b"\xef\xbb\xbf", "File must start with UTF-8 BOM"

    def test_row_count(self, sample_result, tmp_dir):
        exporter = CsvExporter()
        out = exporter.export(sample_result, tmp_dir, "test")
        with out.open(encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
        # 1 header + 2 data rows
        assert len(rows) == 3

    def test_header_columns(self, sample_result, tmp_dir):
        exporter = CsvExporter()
        out = exporter.export(sample_result, tmp_dir, "test")
        with out.open(encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            headers = next(reader)
        assert "カテゴリ" in headers
        assert "機能名" in headers
        assert "URL" in headers


class TestExcelExporter:
    def test_creates_file(self, sample_result, tmp_dir):
        exporter = ExcelExporter()
        out = exporter.export(sample_result, tmp_dir, "test")
        assert out.exists()
        assert out.suffix == ".xlsx"

    def test_sheets_per_category(self, sample_result, tmp_dir):
        exporter = ExcelExporter()
        out = exporter.export(sample_result, tmp_dir, "test")
        wb = openpyxl.load_workbook(out)
        # Should have summary + one sheet per category
        categories = {n.category for n in sample_result.notes}
        for cat in categories:
            # Sheet name may be truncated
            assert any(cat[:10] in sn for sn in wb.sheetnames), (
                f"Expected sheet for category '{cat}'"
            )

    def test_has_summary_sheet(self, sample_result, tmp_dir):
        exporter = ExcelExporter()
        out = exporter.export(sample_result, tmp_dir, "test")
        wb = openpyxl.load_workbook(out)
        assert "サマリー" in wb.sheetnames

    def test_data_rows(self, sample_result, tmp_dir):
        exporter = ExcelExporter()
        out = exporter.export(sample_result, tmp_dir, "test")
        wb = openpyxl.load_workbook(out)
        total_data_rows = 0
        for sheet_name in wb.sheetnames:
            if sheet_name == "サマリー":
                continue
            ws = wb[sheet_name]
            # Skip header row
            total_data_rows += ws.max_row - 1
        assert total_data_rows == 2
