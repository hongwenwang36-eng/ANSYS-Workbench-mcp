import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import mcp_server


class AnsysMeshingTests(unittest.TestCase):
    def test_quality_retry_keeps_better_reopened_project(self):
        with tempfile.TemporaryDirectory() as folder:
            geometry = Path(folder) / "bar.step"
            geometry.touch()
            used = []

            def solve(journal, workdir, **kwargs):
                directory = Path(workdir)
                config = {}
                exec(Path(journal).read_text(encoding="utf-8").split("# Run with")[0], config)
                used.append(config["config"]["local_controls"][0]["size_mm"])
                (directory / "meshing_files").mkdir()
                (directory / "meshing.meshdat").write_bytes(b"mesh")
                (directory / "mesh-stats.json").write_text(json.dumps({
                    "element_quality": {"minimum": qualities[len(used) - 1]}}))
                return '{"ok": true}'

            for qualities, selected, passed in [([0.3, 0.71], 2, True),
                                                ([0.3, 0.2], 1, False),
                                                ([0.7], 1, True)]:
                used.clear()
                with patch.object(mcp_server, "run_workbench_journal", solve):
                    result = json.loads(mcp_server.generate_ansys_mesh(
                        str(geometry), folder, min_element_quality=0.7,
                        local_controls=[{"geometry_ids": [6], "size_mm": 2}],
                        repair_controls=[{"geometry_ids": [6], "size_mm": 1}]))
                self.assertEqual(result.get("selected_attempt", 1), selected)
                self.assertEqual(used, [2, 1][:len(qualities)])
                self.assertEqual(result["ok"], passed)
                self.assertTrue(result["reopened"])

    def test_invalid_controls_fail_before_launch(self):
        with patch.object(mcp_server, "run_workbench_journal") as run:
            for control in [{"size_mm": 1}, {"size_mm": 0, "geometry_ids": [1]},
                            {"size_mm": 1, "geometry_ids": [1], "named_selection": "end"}]:
                result = json.loads(mcp_server.generate_ansys_mesh(__file__, local_controls=[control]))
                self.assertFalse(result["ok"])
            run.assert_not_called()

    def test_invalid_size_fails_before_launch(self):
        with tempfile.TemporaryDirectory() as folder:
            geometry = Path(folder) / "bar.scdocx"
            geometry.touch()
            with patch.object(mcp_server, "run_workbench_journal") as launch:
                for invalid in (0, -1, float("nan"), float("inf")):
                    result = json.loads(mcp_server.generate_ansys_mesh(
                        str(geometry), folder, element_size_mm=invalid))
                    self.assertFalse(result["ok"])
                launch.assert_not_called()

    def test_missing_mesh_export_prevents_success(self):
        with tempfile.TemporaryDirectory() as folder:
            geometry = Path(folder) / "bar.scdocx"
            geometry.touch()

            def journal_runner(journal, workdir, **kwargs):
                directory = Path(workdir)
                (directory / "meshing_files").mkdir()
                return '{"ok": true}'

            with patch.object(mcp_server, "run_workbench_journal", journal_runner):
                result = json.loads(mcp_server.generate_ansys_mesh(str(geometry), folder))
            self.assertFalse(result["ok"])
            self.assertFalse(result["reopened"])
            self.assertTrue(Path(result["journal"]).is_file())
