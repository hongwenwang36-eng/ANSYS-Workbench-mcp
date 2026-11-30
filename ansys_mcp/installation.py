"""Locate a single Ansys release and honor individual executable overrides."""
import os
import re
from pathlib import Path

PROGRAMS = {
    "RUNWB2": "Framework/bin/Win64/RunWB2.exe",
    "MECHANICAL": "aisol/bin/winx64/AnsysWBU.exe",
    "MAPDL": "ansys/bin/winx64/ANSYS{release}.exe",
    "FLUENT": "fluent/ntbin/win64/fluent.exe",
    "SPACECLAIM": "scdm/SpaceClaim.exe",
    "CFX_SOLVE": "CFX/bin/cfx5solve.exe",
    "CFX_PRE": "CFX/bin/cfx5pre.exe",
    "CFX_POST": "CFX/bin/cfx5post.exe",
    "ICEM_CFD": "icemcfd/win64_amd/bin/icemcfd.bat",
    "SYSTEM_COUPLING": "SystemCoupling/bin/systemcoupling.bat",
}


def resolve_installation(env=None, locations=None):
    env = os.environ if env is None else env
    if locations is None:
        locations = [Path(env.get("ProgramFiles", "C:/Program Files")) / "ANSYS Inc",
                     Path("D:/Program Files/ANSYS Inc")]
    candidates = []
    if env.get("ANSYS_ROOT"):
        root = Path(env["ANSYS_ROOT"])
        match = re.fullmatch(r"v(\d{3})", root.name, re.I)
        candidates.append((root, match[1] if match else "", "ANSYS_ROOT"))
    else:
        if env.get("ANSYS_RUNWB2"):
            exe = Path(env["ANSYS_RUNWB2"])
            for parent in exe.parents:
                match = re.fullmatch(r"v(\d{3})", parent.name, re.I)
                if match and exe.is_file():
                    candidates.append((parent, match[1], "ANSYS_RUNWB2"))
                    break
        for key in sorted(env, reverse=True):
            match = re.fullmatch(r"AWP_ROOT(\d{3})", key, re.I)
            if match and env[key]:
                candidates.append((Path(env[key]), match[1], key))
        found = []
        for location in locations:
            for path in location.glob("v[0-9][0-9][0-9]"):
                found.append((path, path.name[1:], "standard directory"))
        candidates.extend(sorted(found, key=lambda entry: entry[1], reverse=True))

    def binaries(root, release):
        return {key: root / suffix.format(release=release) for key, suffix in PROGRAMS.items()}

    for root, release, source in candidates:
        paths = binaries(root, release)
        if source == "ANSYS_ROOT" or any(path.is_file() for path in paths.values()):
            break
    else:
        root, release, source = Path(locations[0]) / "v251", "251", "not detected"
        paths = binaries(root, release)

    for key in PROGRAMS:
        override = env.get("ANSYS_" + key)
        if override:
            paths[key] = Path(override)
    return root, release, source, paths
