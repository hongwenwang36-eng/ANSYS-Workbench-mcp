"""Configure Codex after a smoke test against the actual MCP stdio server."""
import argparse
import asyncio
import csv
import json
import math
import os
import re
import subprocess
from pathlib import Path
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import tomlkit

from .installation import PROGRAMS, resolve_installation

ROOT = Path(__file__).resolve().parents[1]


async def probe(python, env, check_license):
    params = StdioServerParameters(command=python, args=[str(ROOT / "mcp_server.py")],
                                  cwd=str(ROOT), env=env)
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()

        async def call(name, args):
            reply = await client.call_tool(name, args)
            if reply.isError:
                raise ValueError(f"{name}: {reply.content}")
            return json.loads(reply.content[0].text)

        report = await call("check_ansys_installation", {})
        print(f"Ansys directory: {report['install_root']} ({report['discovery']})")
        print(f"Release: {report['detected_release'] or 'unknown'}; {report['compatibility']}.")
        for key in PROGRAMS:
            path = report[key.lower()]
            found = report[key.lower() + "_exists"]
            print(f"  {key}: {path}" if found else f"  {key}: missing ({path}). Override with ANSYS_{key}.")
        if not any(report[key.lower() + "_exists"] for key in PROGRAMS):
            raise ValueError("No Ansys program found. Run setup.ps1 -AnsysRoot 'C:/.../v251'.")
        if not check_license:
            print("License not checked. Use -CheckLicense for a small MAPDL thermal solve.")
            return
        if not report["mapdl_exists"]:
            raise ValueError("The license check needs MAPDL. Set ANSYS_MAPDL to its executable.")
        runs = Path(report["mcp_home"]) / "runs"
        runs.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="setup-license-", dir=runs))
        job = await call("run_mapdl_input", {"input_file": str(ROOT / "examples/thermal/steady.dat"),
                                             "workdir": str(folder), "job_name": "licensecheck",
                                             "timeout_seconds": 120})
        metrics = folder / "steady_metrics.csv"
        if not job["ok"] or not metrics.is_file():
            log = folder / "licensecheck.out"
            output = log.read_text(errors="replace") if log.is_file() else ""
            error = re.search(r"FlexNet Licensing error:[^\r\n]*", output, re.I)
            if error:
                raise ValueError(f"{error[0]}. Check the Ansys License Manager service "
                                 f"and license server address. Log: {log}")
            raise ValueError(f"MAPDL could not finish the thermal test. Inspect {folder}")
        with metrics.open() as stream:
            mid = float(next(csv.reader(stream))[0])
        if not math.isclose(mid, 60.0, abs_tol=1e-5):
            raise ValueError(f"MAPDL returned {mid} degC; expected 60 degC. Inspect {folder}")
        print(f"MAPDL license checkout and thermal solve passed ({mid:g} degC). Evidence: {folder}")


def configure(config, ansys_root, check_license):
    original = config.read_bytes() if config.exists() else None
    doc = tomlkit.parse(original.decode("utf-8-sig") if original else "")
    entry = doc.setdefault("mcp_servers", {}).setdefault("ansys-workbench", {})
    if "url" in entry:
        raise ValueError("The ansys-workbench entry uses a remote URL. Rename that entry before local setup.")
    env = entry.setdefault("env", {})
    if ansys_root:
        root = Path(ansys_root).expanduser().resolve()
        if not root.is_dir():
            raise ValueError(f"Ansys installation folder does not exist: {root}")
        env["ANSYS_ROOT"] = str(root)
    # Persist the selected release so a GUI-launched client can find it too.
    effective = {**os.environ, **env}
    root, _, source, paths = resolve_installation(effective)
    if source != "not detected":
        env["ANSYS_ROOT"] = str(root)
    for key, path in paths.items():
        var = "ANSYS_" + key
        if var in effective:
            env[var] = str(path)
    env.setdefault("ANSYS_WORKBENCH_MCP_HOME", str(ROOT))
    python = str(Path(sys.executable).resolve())
    entry.update(command=python, args=[str(ROOT / "mcp_server.py")], cwd=str(ROOT))
    entry.setdefault("startup_timeout_sec", 30)
    entry.setdefault("tool_timeout_sec", 600)
    asyncio.run(asyncio.wait_for(probe(python, {**os.environ, **env}, check_license), timeout=180))
    updated = tomlkit.dumps(doc).encode("utf-8")
    if updated != original:
        config.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=config.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(updated)
        try:
            if (config.read_bytes() if config.exists() else None) != original:
                raise ValueError("Codex configuration changed during setup. Run setup again.")
            temporary.replace(config)
        finally:
            temporary.unlink(missing_ok=True)
    print(f"Codex configuration: {config}. Restart Codex to load the server.")
    if entry.get("enabled") is False:
        print("This entry is disabled in your config. Set enabled = true to use it.")


def main():
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=home / "config.toml")
    parser.add_argument("--ansys-root")
    parser.add_argument("--check-license", action="store_true")
    parser.add_argument("--qwen-rag", action="store_true")
    args = parser.parse_args()
    try:
        config = args.config.expanduser().resolve()
        configure(config, args.ansys_root, args.check_license)
        if args.qwen_rag:
            env = tomlkit.parse(config.read_text(encoding="utf-8-sig"))["mcp_servers"]["ansys-workbench"]["env"]
            subprocess.run([sys.executable, "-m", "ansys_mcp.rag.setup"], cwd=ROOT,
                           env={**os.environ, **env}, check=True)
    except Exception as exc:
        # AnyIO may wrap the underlying client/solver diagnosis in exception groups.
        while isinstance(exc, BaseExceptionGroup):
            exc = exc.exceptions[0]
        sys.exit(f"Setup failed: {exc or type(exc).__name__}")


if __name__ == "__main__":
    main()
