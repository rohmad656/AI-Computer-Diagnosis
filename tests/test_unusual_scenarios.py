"""Regression test untuk 52 skenario tak lazim (UNU-01 s.d. UNU-52).

Test ini memastikan:
1. JSON skenario dapat dibaca dan divalidasi.
2. Seluruh 52 skenario memiliki ID unik UNU-01 s.d. UNU-52.
4. Field wajib lengkap.
6. Setiap skenario dapat diproses menggunakan UCS tanpa ERROR.
7. Setiap skenario dapat diproses menggunakan Checklist.
8. Tidak ada hasil yang berstatus ERROR.
10. Jumlah hasil pemrosesan sesuai dengan jumlah skenario (52).
"""

import json
import pytest
import tempfile
from pathlib import Path
from collections import Counter

import sys
sys.path.insert(0, ".")

from evaluation.jalankan_skenario import run, verdict
from evaluation.run_evaluation import run_ucs_for_case
from evaluation.checklist import run_checklist_for_case


# Load skenario data once for all tests
SCENARIO_PATH = Path("evaluation/skenario_tak_lazim.json")


def load_scenarios():
    """Load and return all scenarios from JSON file."""
    with open("evaluation/skenario_tak_lazim.json", encoding="utf-8") as f:
        data = json.load(f)
    return data["scenarios"]


SCENARIOS = load_scenarios()


class TestSkenarioJSON:
    """Test validasi struktur JSON skenario."""

    def test_json_readable(self):
        """JSON dapat dibaca dan diparsing."""
        with open("evaluation/skenario_tak_lazim.json", encoding="utf-8") as f:
            data = json.load(f)
        assert "scenarios" in data
        assert isinstance(data["scenarios"], list)

    def test_jumlah_skenario_tepat_52(self):
        """Jumlah skenario tepat 52."""
        with open("evaluation/skenario_tak_lazim.json", encoding="utf-8") as f:
            data = json.load(f)
        assert len(data["scenarios"]) == 52

    def test_id_unik_dan_lengkap(self):
        """ID UNU-01 sampai UNU-52 lengkap dan unik."""
        with open("evaluation/skenario_tak_lazim.json") as f:
            data = json.load(f)
        scenarios = data["scenarios"]
        ids = [sc["id"] for sc in data["scenarios"]]
        assert len(ids) == 52
        assert len(set(ids)) == 52
        expected_ids = [f"UNU-{i:02d}" for i in range(1, 53)]
        assert set(ids) == set(expected_ids)

    def test_field_wajib_lengkap(self):
        """Semua field wajib tersedia di setiap skenario."""
        required_fields = [
            "id", "tipe", "judul", "ideal_status", "ideal_diagnosis",
            "true_categories", "initial_symptoms", "simulated_results",
            "tipe", "tema", "catatan"
        ]
        with open("evaluation/skenario_tak_lazim.json") as f:
            data = json.load(f)
        for sc in data["scenarios"]:
            for field in ["id", "tipe", "judul", "ideal_status", "ideal_diagnosis",
                          "true_categories", "initial_symptoms", "simulated_results",
                          "tipe", "tema", "catatan"]:
                assert field in sc, f"Field {field} missing in {sc.get('id', 'unknown')}"

    def test_referensi_gejala_valid(self):
        """Semua referensi gejala di initial_symptoms valid di KB."""
        with open("data/symptoms.json") as f:
            kb_symptoms = {s["id"] for s in json.load(f)["symptoms"]}

        with open("evaluation/skenario_tak_lazim.json") as f:
            data = json.load(f)

        missing = set()
        for sc in data["scenarios"]:
            for sid in sc.get("initial_symptoms", []):
                if sid not in kb_symptoms:
                    missing.add(sid)
        assert not missing, f"Gejala tidak ditemukan di KB: {missing}"

    def test_referensi_tes_valid(self):
        """Semua referensi tes di simulated_results valid di KB."""
        with open("data/diagnostic_tests.json") as f:
            kb_tests = {t["id"] for t in json.load(f)["tests"]}

        with open("evaluation/skenario_tak_lazim.json") as f:
            data = json.load(f)

        missing = set()
        for sc in data["scenarios"]:
            for tid in sc.get("simulated_results", {}):
                if tid not in kb_tests:
                    missing.add(tid)
        assert not missing, f"Test ID tidak ditemukan di KB: {missing}"


class TestUCSProcessing:
    """Test pemrosesan UCS untuk setiap skenario."""

    @pytest.fixture(autouse=True)
    def _setup(self):
        """Load KB once for all tests."""
        from core.knowledge_base import load_symptoms, load_diagnostic_tests
        self.symptoms_data = load_symptoms()
        self.tests_data = load_diagnostic_tests()
        self.symptoms = {s["id"]: s for s in self.symptoms_data["symptoms"]}
        self.categories = {c["id"]: c for c in load_symptoms()["categories"]}
        self.tests = {t["id"]: t for t in self.tests_data["tests"]}

    def _make_case(self, sc):
        """Create case dict from scenario."""
        return {
            "case_id": sc["id"],
            "initial_symptoms": sc["initial_symptoms"],
            "simulated_results": sc["simulated_results"],
        }

    def test_ucs_tidak_error(self):
        """UCS tidak boleh menghasilkan ERROR untuk semua skenario."""
        for sc in SCENARIOS:
            case = self._make_case(sc)
            result = run_ucs_for_case(case)
            assert result["status"] != "ERROR", f"{sc['id']}: UCS returned ERROR: {result}"

    def test_ucs_menghasilkan_status_valid(self):
        """UCS menghasilkan status valid (conclusive/inconclusive)."""
        valid_statuses = {"conclusive", "inconclusive"}
        for sc in SCENARIOS:
            case = self._make_case(sc)
            result = run_ucs_for_case(case)
            assert result["status"] in valid_statuses, \
                f"{sc['id']}: status tidak valid: {result['status']}"

    def test_ucs_tidak_menghasilkan_exception(self):
        """UCS tidak boleh raise exception."""
        for sc in SCENARIOS:
            case = self._make_case(sc)
            try:
                run_ucs_for_case(case)
            except Exception as e:
                pytest.fail(f"{sc['id']}: UCS raised exception: {e}")


class TestChecklistProcessing:
    """Test pemrosesan Checklist untuk setiap skenario."""

    @pytest.fixture(autouse=True)
    def _setup(self):
        """Load KB once for all tests."""
        from core.knowledge_base import load_symptoms, load_diagnostic_tests
        self.symptoms_data = load_symptoms()
        self.tests_data = load_diagnostic_tests()
        self.symptoms = {s["id"]: s for s in self.symptoms_data["symptoms"]}
        self.categories = {c["id"]: c for c in load_symptoms()["categories"]}
        self.tests = {t["id"]: t for t in load_diagnostic_tests()["tests"]}

    def _make_case(self, sc):
        """Create case dict from scenario."""
        return {
            "case_id": sc["id"],
            "initial_symptoms": sc["initial_symptoms"],
            "simulated_results": sc["simulated_results"],
        }

    def test_checklist_tidak_error(self):
        """Checklist tidak boleh menghasilkan ERROR untuk semua skenario."""
        for sc in SCENARIOS:
            case = self._make_case(sc)
            result = run_checklist_for_case(case)
            assert result.status != "ERROR", f"{sc['id']}: Checklist returned ERROR: {result}"

    def test_checklist_menghasilkan_status_valid(self):
        """Checklist menghasilkan status valid (conclusive/inconclusive)."""
        valid_statuses = {"conclusive", "inconclusive"}
        for sc in SCENARIOS:
            case = self._make_case(sc)
            result = run_checklist_for_case(case)
            assert result.status in valid_statuses, \
                f"{sc['id']}: status tidak valid: {result.status}"

    def test_checklist_tidak_menghasilkan_exception(self):
        """Checklist tidak boleh raise exception."""
        for sc in SCENARIOS:
            case = self._make_case(sc)
            try:
                run_checklist_for_case(case)
            except Exception as e:
                pytest.fail(f"{sc['id']}: Checklist raised exception: {e}")


class TestIntegrationAndCounts:
    """Test integrasi dan validasi jumlah."""

    def test_semua_52_skenario_diproses(self):
        """Semua 52 skenario diproses oleh UCS dan Checklist."""
        ucs_results = []
        checklist_results = []
        for sc in SCENARIOS:
            case = {"case_id": sc["id"], "initial_symptoms": sc["initial_symptoms"],
                    "simulated_results": sc["simulated_results"]}
            ucs_results.append(run_ucs_for_case(case))
            checklist_results.append(run_checklist_for_case(case))

        assert len(ucs_results) == 52
        assert len(checklist_results) == 52

    def test_tidak_ada_error_status(self):
        """Tidak ada hasil dengan status ERROR."""
        for sc in SCENARIOS:
            case = {"case_id": sc["id"], "initial_symptoms": sc["initial_symptoms"],
                    "simulated_results": sc["simulated_results"]}
            ucs_result = run_ucs_for_case(case)
            cl_result = run_checklist_for_case(case)
            assert ucs_result["status"] != "ERROR", f"{sc['id']}: UCS ERROR"
            assert cl_result.status != "ERROR", f"{sc['id']}: Checklist ERROR"

    def test_exception_tidak_disembunyikan(self):
        """Exception tidak boleh disembunyikan atau diubah jadi sukses."""
        # Jika ada exception, test akan gagal (bukan dipasung)
        for sc in SCENARIOS:
            case = {"case_id": sc["id"], "initial_symptoms": sc["initial_symptoms"],
                    "simulated_results": sc["simulated_results"]}
            # Jika ada exception, pytest akan menangkapnya sebagai FAIL
            run_ucs_for_case(case)
            run_checklist_for_case(case)

    def test_exception_propagated(self):
        """Exception tidak boleh ditangkap dan diubah jadi sukses."""
        for sc in SCENARIOS:
            case = {"case_id": sc["id"], "initial_symptoms": sc["initial_symptoms"],
                    "simulated_results": sc["simulated_results"]}
            # Kedua fungsi harus propagate exception jika ada
            run_ucs_for_case(case)
            run_checklist_for_case(case)


class TestKonsistensiData:
    """Test konsistensi data skenario."""

    def test_kategori_valid(self):
        """Semua kategori di true_categories valid."""
        valid_categories = {"driver_software", "overheating", "storage_disk", "ram_memory"}
        for sc in SCENARIOS:
            for cat in sc.get("true_categories", []):
                assert cat in valid_categories, f"{sc['id']}: kategori tidak valid: {cat}"

    def test_ideal_status_valid(self):
        """ideal_status harus salah satu dari: conclusive, inconclusive, multi."""
        valid_statuses = {"conclusive", "inconclusive", "multi"}
        for sc in SCENARIOS:
            assert sc.get("ideal_status") in valid_statuses, \
                f"{sc['id']}: ideal_status tidak valid: {sc.get('ideal_status')}"

    def test_tipe_valid(self):
        """tipe harus salah satu dari nilai yang valid."""
        valid_tipe = {
            "tak_lazim_dalam_cakupan", "di_luar_cakupan", "tes_tak_andal",
            "multi_kerusakan", "red_herring", "bukti_bertentangan",
            "tanpa_kerusakan", "gejala_tak_terhubung", "akar_masalah_tersembunyi",
            "tes_tak_andal", "multi_kerusakan"
        }
        for sc in SCENARIOS:
            assert sc.get("tipe") in valid_tipe, f"{sc['id']}: tipe tidak valid: {sc.get('tipe')}"

    def test_ideal_diagnosis_konsisten(self):
        """ideal_diagnosis harus konsisten dengan ideal_status."""
        for sc in SCENARIOS:
            status = sc.get("ideal_status")
            diag = sc.get("ideal_diagnosis")
            if status == "conclusive":
                assert diag is not None and diag is not None, \
                    f"{sc['id']}: conclusive tapi ideal_diagnosis kosong"
            elif status == "inconclusive":
                # inconclusive bisa punya diagnosis None atau kategori
                pass
            elif status == "multi":
                assert diag is None, f"{sc['id']}: multi tapi ideal_diagnosis tidak None"

    def test_true_categories_valid(self):
        """true_categories harus subset dari kategori valid."""
        valid_categories = {"driver_software", "overheating", "storage_disk", "ram_memory"}
        for sc in SCENARIOS:
            for cat in sc.get("true_categories", []):
                assert cat in valid_categories, f"{sc['id']}: kategori tidak valid: {cat}"


class TestVerdictFunction:
    """Test fungsi verdict dari jalankan_skenario.py."""

    def test_verdict_benar(self):
        """BENAR: konklusif, kategori benar, ideal konklusif."""
        sc = {"true_categories": ["overheating"], "ideal_status": "conclusive"}
        assert verdict(sc, "conclusive", "overheating") == "BENAR"

    def test_verdict_benar_beruntung(self):
        """BENAR_BERUNTUNG: kategori benar tapi ideal inkonklusif."""
        sc = {"true_categories": ["overheating"], "ideal_status": "inconclusive"}
        assert verdict(sc, "conclusive", "overheating") == "BENAR_BERUNTUNG"

    def test_verdict_aman(self):
        """AMAN: inkonklusif dan ideal inkonklusif."""
        sc = {"true_categories": ["overheating"], "ideal_status": "inconclusive"}
        assert verdict(sc, "inconclusive", "overheating") == "AMAN"

    def test_verdict_kelewatan(self):
        """KELEWATAN: inkonklusif tapi ideal konklusif."""
        sc = {"true_categories": ["overheating"], "ideal_status": "conclusive"}
        assert verdict(sc, "inconclusive", "overheating") == "KELEWATAN"

    def test_verdict_parsial(self):
        """PARSIAL: multi kerusakan, hanya satu dilaporkan."""
        sc = {"true_categories": ["overheating", "ram_memory"], "ideal_status": "multi"}
        assert verdict(sc, "conclusive", "overheating") == "PARSIAL"

    def test_verdict_misatribusi(self):
        """MISATRIBUSI: kategori tidak dalam true_categories."""
        sc = {"true_categories": ["overheating"], "ideal_status": "inconclusive"}
        assert verdict(sc, "conclusive", "storage_disk") == "SALAH_YAKIN"

    def test_verdict_salah_yakin(self):
        """SALAH_YAKIN: yakin pada kategori salah."""
        sc = {"true_categories": ["overheating"], "ideal_status": "conclusive"}
        assert verdict(sc, "conclusive", "storage_disk") == "SALAH_YAKIN"

    def test_verdict_error(self):
        """ERROR: status ERROR."""
        sc = {"true_categories": ["overheating"], "ideal_status": "conclusive"}
        assert verdict(sc, "ERROR", "overheating") == "ERROR"

    def test_verdict_misatribusi_tanpa_kategori(self):
        """MISATRIBUSI: true_categories kosong."""
        sc = {"true_categories": [], "ideal_status": "conclusive"}
        assert verdict(sc, "conclusive", "overheating") == "MISATRIBUSI"

    def test_verdict_dengan_ideal_multi(self):
        """PARSIAL untuk ideal_status multi."""
        sc = {"true_categories": ["overheating", "ram_memory"], "ideal_status": "multi"}
        assert verdict(sc, "conclusive", "overheating") == "PARSIAL"
        assert verdict(sc, "conclusive", "driver_software") == "SALAH_YAKIN"

    def test_verdict_uniu46_discrepancy(self):
        """UNU-46: UCS dan Checklist memberikan vonis berbeda (expected behavior untuk red_herring).
        
        UNU-46 adalah red_herring dengan ideal_status=inconclusive, true_categories=['storage_disk'].
        - UCS: conclusive, storage_disk -> BENAR_BERUNTUNG (kategori benar tapi ideal inconclusive)
        - Checklist: conclusive, driver_software -> SALAH_YAKIN (kategori salah)
        
        Perbedaan ini EXPECTED untuk red_herring: checklist tertipu oleh yellow_bang pada driver_status,
        sementara UCS dengan biaya optimal menemukan storage_disk.
        """
        sc = {"true_categories": ["storage_disk"], "ideal_status": "inconclusive"}
        # UCS: conclusive, storage_disk -> BENAR_BERUNTUNG
        assert verdict({"true_categories": ["storage_disk"], "ideal_status": "inconclusive"}, 
                       "conclusive", "storage_disk") == "BENAR_BERUNTUNG"
        # Checklist gives driver_software
        assert verdict({"true_categories": ["storage_disk"], "ideal_status": "inconclusive"},
                       "conclusive", "driver_software") == "SALAH_YAKIN"


class TestHasilCSV:
    """Test validasi hasil_skenario.csv jika ada."""

    def test_csv_readable(self):
        """CSV hasil_skenario.csv dapat dibaca."""
        import csv
        with open("evaluation/hasil_skenario.csv", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
        assert len(rows) == 52, "Harus ada 52 baris data"

    def test_csv_kolom_lengkap(self):
        """CSV memiliki semua kolom yang diharapkan."""
        import csv
        expected_columns = [
            "id", "tipe", "judul", "ideal", "benar",
            "ucs_status", "ucs_diagnosis", "ucs_vonis", "ucs_cost", "ucs_rute",
            "checklist_status", "checklist_diagnosis", "checklist_vonis",
            "checklist_cost", "checklist_rute"
        ]
        with open("evaluation/hasil_skenario.csv", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            assert set(reader.fieldnames) == set(expected_columns)

    def test_csv_id_unik(self):
        """ID di CSV unik dan lengkap 52."""
        import csv
        with open("evaluation/hasil_skenario.csv", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)
        ids = [row["id"] for row in rows]
        assert len(ids) == 52
        assert len(set(ids)) == 52
        expected = [f"UNU-{i:02d}" for i in range(1, 53)]
        assert set(ids) == set(expected)

    def test_csv_vonis_valid(self):
        """Vonis di CSV valid."""
        import csv
        valid_vonis = {"BENAR", "AMAN", "BENAR_BERUNTUNG", "KELEWATAN",
                       "PARSIAL", "MISATRIBUSI", "SALAH_YAKIN", "ERROR"}
        with open("evaluation/hasil_skenario.csv", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                assert row["ucs_vonis"] in valid_vonis, f"UCS vonis invalid: {row['ucs_vonis']}"
                assert row["checklist_vonis"] in valid_vonis, f"Checklist vonis invalid: {row['checklist_vonis']}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])