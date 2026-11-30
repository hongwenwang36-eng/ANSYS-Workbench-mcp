import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from ansys_mcp import setup
from ansys_mcp.installation import resolve_installation


class SetupTests(unittest.TestCase):
    def test_single_release_and_overrides(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            for version in ("251", "252"):
                exe = base / ("v" + version) / "ansys/bin/winx64" / ("ANSYS" + version + ".exe")
                exe.parent.mkdir(parents=True)
                exe.touch()
            env = {"AWP_ROOT261": str(base / "missing"), "AWP_ROOT251": str(base / "v251")}
            self.assertEqual(resolve_installation(env, [base])[1:3], ("251", "AWP_ROOT251"))
            self.assertEqual(resolve_installation({}, [base])[1], "252")
            env.update(ANSYS_ROOT=str(base / "v252"), ANSYS_FLUENT=str(base / "custom.exe"))
            _, _, _, tools = resolve_installation(env, [base])
            self.assertEqual(tools["FLUENT"], base / "custom.exe")
            self.assertEqual(tools["MAPDL"].name, "ANSYS252.exe")

    def test_config_preserves_existing_settings_and_is_repeatable(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(setup, "probe"):
            config = Path(folder) / "config.toml"
            config.write_text("# keep this\n[mcp_servers.other]\ncommand='abc'\n"
                              "[mcp_servers.ansys-workbench]\ntool_timeout_sec=85\n", encoding="utf-8")
            setup.configure(config, None, False)
            first = config.read_bytes()
            setup.configure(config, None, False)
            self.assertEqual(first, config.read_bytes())
            servers = tomllib.loads(first.decode())["mcp_servers"]
            self.assertEqual(servers["other"]["command"], "abc")
            self.assertEqual(servers["ansys-workbench"]["tool_timeout_sec"], 85)
            self.assertIn(b"# keep this", first)

    def test_failed_probe_preserves_original(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "config.toml"
            config.write_bytes(b"# original\n")
            with patch.object(setup, "probe", side_effect=ValueError("missing solver")):
                with self.assertRaisesRegex(ValueError, "missing solver"):
                    setup.configure(config, None, False)
            self.assertEqual(config.read_bytes(), b"# original\n")
