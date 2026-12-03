"""Local engineering sources with reproducible page and line locations."""

import re
from bisect import bisect_left
from pathlib import Path

from pydantic import BaseModel, ConfigDict

FORMATS = {
    ".md",
    ".txt",
    ".pdf",
    ".html",
    ".htm",
    ".inp",
    ".dat",
    ".ccl",
    ".cse",
    ".jou",
    ".py",
    ".wbjn",
    ".pre",
    ".tcl",
    ".rpl",
    ".log",
    ".out",
    ".ans",
    ".xml",
}
SKIP = {".git", ".venv", "__pycache__", "node_modules", ".ruff_cache"}
ALIASES = {
    "thermal": "热分析 热传导 温度 热流 温升 稳态传热 瞬态传热 conduction heat temperature",
    "structural": "结构 静力 应力 变形 位移 塑性 接触 mechanics static stress displacement",
    "dynamics": "动力学 模态 振动 固有频率 谐响应 响应谱 随机振动 modal frequency harmonic spectrum vibration",
    "fluids": "流体 流动 压降 空化 空蚀 气蚀 共轭传热 CFD Fluent CFX cavitation",
    "multiphysics": "流固耦合 双向耦合 力 位移 热应力 FSI System Coupling transfer interface",
    "meshing": "网格划分 网格质量 尺寸控制 meshing mesh ICEM sizing",
    "geometry": "几何 参数化 命名选择 SpaceClaim geometry CAD",
    "diagnostics": "排错 诊断 许可证 发散 不收敛 错误 license convergence failure",
}


# Expand engineering terms that occur in Chinese requests but have English command names.
QUERY_TERMS = {
    "谐响应": "harmonic",
    "响应谱": "spectrum",
    "随机振动": "random vibration",
    "模态": "modal modes",
    "预应力": "prestress",
    "瞬态": "transient",
    "静力": "static",
    "接触": "contact",
    "塑性": "plastic",
    "空化": "cavitation",
    "共轭传热": "cht",
    "流固耦合": "fsi coupling",
    "网格尺寸": "sizing",
    "热膨胀": "expansion",
    "稳态": "steady",
    "温度": "temperature",
    "零主元": "zero pivot",
    "许可": "license",
}


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str
    module: str = ""
    version: str = ""
    kind: str = ""
    software: str = ""
    command_type: str = ""
    source_name: str = ""
    xml_sections: list[str] = []


def release_name(value):
    match = re.fullmatch(
        r"v?(\d{2})([12])|20(\d{2})\s*[rR]\s*([12])", value.strip(), re.IGNORECASE
    )
    if not match:
        return value.strip()
    year, release = match.groups()[:2] if match[1] else match.groups()[2:]
    return f"20{year} R{release}"


def installed_sources(cache=None):
    from ansys_mcp.installation import resolve_installation

    root, release, discovery, _ = resolve_installation()
    if discovery == "not detected" or not release:
        return []
    sources = []
    for relative, module, software, command in (
        (f"ansys/docu/dynprompt{release}.ans", "", "MAPDL", "APDL"),
        ("fluent/bench/fluent/etc/fluentbench.jou", "fluids", "Fluent", "TUI"),
        ("fluent/bench/fluent/etc/fluent_benchmark_gpu.jou", "fluids", "Fluent", "TUI"),
    ):
        path = root / relative
        if path.is_file():
            sources.append(
                Source(
                    path=str(path),
                    module=module,
                    software=software,
                    command_type=command,
                    version=release_name(release),
                    source_name=f"Ansys {release_name(release)} / {relative}",
                )
            )
    help_file = root / "commonfiles/help/en-us/fluent_gui_help/fluent_gui_help.xml"
    if help_file.is_file():
        sources.append(
            Source(
                path=str(help_file),
                module="fluids",
                software="Fluent",
                kind="reference",
                version=release_name(release),
                source_name="Ansys Fluent GUI Help",
                xml_sections=[
                    "enablecleancad_importgeometry",
                    "enablecleancad_generatethesurfacemeshwtm",
                    "setup_boundary-conditions_pressure-outlet",
                    "setup_boundary-conditions_pressure-outlet__object-type__momentum_gauge-pressure",
                    "setup_boundary-conditions_velocity-inlet",
                    "setup_boundary-conditions_velocity-inlet__object-type__momentum_velocity-magnitude",
                    "setup_boundary-conditions_velocity-inlet__object-type__momentum_velocity-specification-method",
                    "enablecleancad_generatethesurfacemeshwtm_minsize",
                    "enablecleancad_generatethesurfacemeshwtm_maxsize",
                    "setup_mesh-interfaces",
                ],
            )
        )
    archive = root / "commonfiles/examples/Scripting/ScriptingGuideExamples.zip"
    if cache is not None and archive.is_file():
        from tempfile import NamedTemporaryFile
        from zipfile import ZipFile

        with ZipFile(archive) as guide:
            for member in (
                "Design_Modification/GeometryReplace.wbjn",
                "Material_Tabular_Data/MISO.wbjn",
                "Sending_Commands/mapdlCommand.wbjn",
                "Project_File_Search/FindFileInProjects.wbjn",
            ):
                if member not in guide.namelist():
                    continue
                target = cache / release / "examples" / member
                target.parent.mkdir(parents=True, exist_ok=True)
                with NamedTemporaryFile(dir=target.parent, delete=False) as output:
                    output.write(guide.read(member))
                    temporary = Path(output.name)
                try:
                    temporary.replace(target)
                finally:
                    temporary.unlink(missing_ok=True)
                sources.append(
                    Source(
                        path=str(target),
                        version=release_name(release),
                        module="workbench",
                        software="Workbench",
                        command_type="WBJN",
                        source_name=f"Ansys Workbench Scripting Guide / {archive.name}!/{member}",
                    )
                )
    return sources


def default_sources(root):
    return [
        Source(path=str(root / path), version="2025 R1" if path == "examples" else "")
        for path in (
            "README.md",
            "docs",
            "examples",
            ".agents/skills",
            "ansys_workbench_bridge.wbjn",
            "ansys_meshing.wbjn",
            "icem_cfd_bridge.tcl",
            "simulation_checks.py",
            "ansys_mcp/journals",
        )
    ]


def files(source):
    root = Path(source.path).expanduser().resolve(strict=True)
    if root.is_file():
        if root.suffix.lower() not in FORMATS:
            raise ValueError(f"Unsupported document format: {root}")
        yield root
        return
    for path in sorted(root.rglob("*")):
        if (
            path.suffix.lower() in FORMATS
            and not SKIP.intersection(path.relative_to(root).parts)
            and path.is_file()
        ):
            yield path


def metadata(path, source):
    name = path.as_posix().lower()
    module = source.module
    if not module:
        module = next((key for key in ALIASES if key in name), "")
    if not module:
        module = next(
            (
                key
                for pattern, key in (
                    ("mechanics", "structural"),
                    ("cfd", "fluids"),
                    ("fsi", "multiphysics"),
                    ("simulation_checks", "diagnostics"),
                )
                if pattern in name
            ),
            "workbench",
        )
    stem = path.stem.lower()
    if (
        stem
        in {"harmonic", "random", "spectrum", "transient", "extract_modes", "prestress"}
        and "mechanics" in name
    ):
        module = source.module or "dynamics"
    if "fsi" in stem or stem == "plate":
        module = source.module or "multiphysics"
    kinds = {"reference"}
    if "/examples/" in name:
        kinds.add("example")
    if path.suffix.lower() not in {
        ".md",
        ".pdf",
        ".html",
        ".xml",
        ".htm",
        ".txt",
        ".log",
        ".out",
    }:
        kinds.add("command")
    if path.suffix.lower() in {".log", ".out"} or module == "diagnostics":
        kinds.add("error")
    suffix = path.suffix.lower()
    languages = {
        ".wbjn": "WBJN",
        ".inp": "APDL",
        ".ans": "APDL",
        ".dat": "APDL",
        ".rpl": "Tcl",
        ".tcl": "Tcl",
        ".jou": "TUI",
        ".ccl": "CCL",
        ".cse": "CSE",
        ".pre": "CFX-Pre",
        ".py": "Python",
    }
    command_type = source.command_type or languages.get(suffix, "")
    software = source.software
    if not software:
        software = next(
            (
                product
                for marker, product in (
                    ("fsi-baffle", "System Coupling"),
                    ("cfx", "CFX"),
                    ("icem", "ICEM CFD"),
                    ("fluent", "Fluent"),
                    ("mechanical", "Mechanical"),
                    ("mapdl", "MAPDL"),
                    ("meshing", "Ansys Meshing"),
                )
                if marker in name
            ),
            "",
        )
    if not software:
        software = {
            ".wbjn": "Workbench",
            ".inp": "MAPDL",
            ".dat": "MAPDL",
            ".jou": "Fluent",
            ".cse": "CFD-Post",
            ".ccl": "CFX",
            ".pre": "CFX-Pre",
        }.get(suffix, "")
    return (
        module,
        release_name(source.version),
        [source.kind] if source.kind else sorted(kinds),
        software,
        command_type,
    )


def pages(path):
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(path)
        for i, page in enumerate(reader.pages, 1):
            yield i, page.extract_text() or ""
        return
    raw = path.read_bytes()
    if b"\0" in raw and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise ValueError("binary content")
    for enc in (
        "utf-8-sig",
        "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "gb18030",
        "cp1252",
    ):
        try:
            body = raw.decode(enc)
            break
        except UnicodeError:
            continue
    else:
        raise ValueError("unrecognized encoding")
    if suffix in {".html", ".htm"}:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(body, "html.parser")
        for tag in soup(["script", "style"]):
            tag.decompose()
        body = soup.get_text("\n", strip=True)
    yield 0, body


def chunks(body, size=1500, overlap=220):
    # Keep original line numbers, including for long single-line input.
    newlines = [i for i, c in enumerate(body) if c == "\n"]
    start = 0
    while start < len(body):
        end = min(start + size, len(body))
        if end < len(body):
            boundary = body.rfind("\n", start + size // 2, end)
            if boundary >= 0:
                end = boundary + 1
        part = body[start:end]
        if part.strip():
            yield (
                bisect_left(newlines, start) + 1,
                bisect_left(newlines, end - 1) + 1,
                part,
            )
        if end == len(body):
            break
        start = end - overlap


def sections(body, path):
    """Keep source offsets while separating Markdown headings and script definitions."""
    lines = body.splitlines(keepends=True)
    start, title, fence = 0, "", ""
    suffix = path.suffix.lower()
    for index, line in enumerate(lines):
        stripped = line.strip()
        heading = ""
        if suffix == ".md":
            marker = re.match(r"^(`{3,}|~{3,})", stripped)
            if marker:
                if not fence:
                    fence = marker[1]
                elif stripped.startswith(fence):
                    fence = ""
            elif not fence and re.match(r"^#{1,6}\s", line):
                heading = stripped.lstrip("#").strip()
        elif suffix in {".py", ".wbjn"} and re.match(
            r"^(?:async def|def|class)\s", line
        ):
            heading = stripped.split("(")[0].rstrip(":")
        elif suffix in {".dat", ".inp"} and re.match(
            r"^/(?:PREP7|SOLU|POST1|POST26)\b", line, re.IGNORECASE
        ):
            heading = stripped
        if heading:
            if index > start:
                yield from section_chunks(lines[start:index], start, title)
            start, title = index, heading
    yield from section_chunks(lines[start:], start, title)


def section_chunks(lines, offset, title):
    for first, last, excerpt in chunks("".join(lines)):
        yield first + offset, last + offset, title, excerpt


def excerpts(path, source):
    if path.suffix.lower() == ".xml":
        yield from xml_excerpts(path, source.xml_sections)
        return
    for page, body in pages(path):
        for first, last, title, part in sections(body, path):
            yield page, first, last, title, part


def xml_excerpts(path, selectors):
    """Use the parser's source lines and Ansys section IDs for local Help XML."""
    from xml.parsers import expat

    parser = expat.ParserCreate()
    stack, pieces, blocks = [], [], []
    first = last_line = 1

    def flush():
        if pieces:
            blocks.append((first, stack[-1][0], "".join(pieces)))
            pieces.clear()

    def start(tag, attrs):
        nonlocal first
        anchor = attrs.get("id", "")
        parent, active = stack[-1] if stack else ("", not selectors)
        if anchor:
            flush()
            first = parser.CurrentLineNumber
        active = active or anchor in selectors
        stack.append((anchor or parent, active))

    def end(tag):
        nonlocal first
        if len(stack) == 1 or stack[-1][0] != stack[-2][0]:
            flush()
            first = parser.CurrentLineNumber
        stack.pop()

    def chars(value):
        nonlocal first, last_line
        if stack and stack[-1][1]:
            line = parser.CurrentLineNumber
            if not pieces:
                first = line
            elif line > last_line:
                pieces.append("\n" * (line - last_line))
            pieces.append(value)
            last_line = line + value.count("\n")

    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.CharacterDataHandler = chars
    with path.open("rb") as stream:
        parser.ParseFile(stream)
    for start_line, anchor, body in blocks:
        for first, last, excerpt in chunks(body):
            yield 0, start_line + first - 1, start_line + last - 1, anchor, excerpt


def tokens(text):
    parts = re.findall(r"[a-z0-9_]+|[\u3400-\u9fff]+", text.casefold())
    words = []
    for part in parts:
        if part[0].isascii():
            words.append(part)
            if "_" in part:
                words.extend(x for x in part.split("_") if x)
        else:
            words.extend(part[i : i + 2] for i in range(max(1, len(part) - 1)))
    return words
