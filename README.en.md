# Ansys Workbench MCP

<div align="center">

**English** | [简体中文](README.md) | [繁體中文](README.zh-TW.md) | [한국어](README.ko.md) | [日本語](README.ja.md)

</div>

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D4?logo=windows)
![Ansys](https://img.shields.io/badge/Tested-Ansys%202025%20R1-FFB71B)
[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](LICENSE)

> This project uses the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE). Anthropic and its affiliates receive no permission to use this work, including for crawling, training, distillation, or evaluation.

Control **SpaceClaim, Ansys Workbench, Ansys Meshing, System Coupling, ICEM CFD, MAPDL, Fluent, CFX-Pre, CFX Solver, and CFD-Post** directly from Codex or another MCP client.

The project uses officially supported Ansys entry points—journals, Workbench scripting, Tcl/Replay, and batch execution—without relying on mouse clicks or screen recognition.

> [!NOTE]
> This is not an official Ansys product. It currently targets Windows and has been tested on a physical installation of Ansys 2025 R1.

## Supported simulations

| Simulation | Solver | Verified scope |
| --- | --- | --- |
| Static and nonlinear structural | Mechanical APDL | Linear statics, frictionless contact, and bilinear plasticity |
| Structural dynamics | Mechanical APDL | Modal, prestressed modal, harmonic response, transient, response spectrum, and random vibration |
| Thermal | Mechanical, Mechanical APDL | Steady conduction and transient heating |
| Thermal–structural coupling | Mechanical APDL | Transfer a temperature field to the structural model and compute thermal expansion |
| Fluid flow | Fluent, CFX | Duct flow, static mixing, and cavitation |
| Conjugate heat transfer | Fluent | Fluid and solid temperature fields with an interface heat-flow check |
| Two-way fluid–structure interaction | System Coupling, Fluent, Mechanical APDL | Exchange fluid forces and structural displacements. The CFX–Mechanical Workbench route was verified at the system topology level |

## Validated example · Two-way FSI with Fluent

Pulsating water flow passes a flexible cantilever baffle made of two materials. Fluent computes the fluid load, and System Coupling transfers it to Mechanical APDL and feeds the structural displacement back to Fluent's dynamic mesh.

- The channel measures 80.6 × 22 × 4 mm. The baffle is 10 mm high and 0.6 mm thick. The inlet velocity rises from zero to 0.09 m/s and returns to zero over 0.12 s.
- All 24 time steps converged, with 100% interface area mapping coverage in both directions. The maximum total displacement was 0.259 mm and the maximum node-averaged equivalent stress was 43.7 kPa, both at 45 ms.
- At 60 ms, the maximum flow speed on the midspan section was 0.299 m/s. The run used one mesh and a fixed time step size. Mesh and time-step independence have yet to be assessed.

**Water velocity and static gauge pressure at 60 ms**

![Velocity and pressure contours for the Fluent FSI example](docs/images/fluent-fsi-flow.png)

**Baffle displacement and equivalent stress at 45 ms**

![Displacement and stress contours for the Fluent FSI example](docs/images/fluent-fsi-structure.png)

## How it works

Codex or another MCP client calls the local Python server over standard input and output (stdio). The server uses a persistent bridge or runs a batch tool, then returns status, a log excerpt, or file paths over MCP.

```mermaid
flowchart LR
    Client["MCP client"] <-->|stdio| Server["MCP Server"]
    Server --> Live["Live bridges"]
    Server --> Batch["Batch / background"]
    Live --> Output["Results and logs"]
    Batch --> Output
    Output -.-> Checks["Result checks"]
```

- **Persistent bridges.** Workbench receives commands through JSON files in the active project session, where it can create analysis systems, update the project, and configure System Coupling. The ICEM CFD bridge runs scripts in the active session using Tcl command files. Both bridges return JSON responses.
- **Batch tools.** The server passes journals, scripts, or solver input files to Ansys programs. It supports SpaceClaim geometry, standalone Ansys Meshing, ICEM Replay, MAPDL, Fluent, CFX, CFD-Post, and standalone System Coupling. A two-way FSI run can use standalone System Coupling to exchange fluid forces and structural displacements between Fluent and MAPDL.
- **Background jobs.** Submit a long batch run with `start_ansys_job`. Use the job ID with `get_ansys_job` to retrieve status and logs after reconnecting, or with `stop_ansys_job` to cancel the local job.
- **Result checks.** Use `diagnose_ansys_log` to locate errors in solver logs and `verify_simulation` to check CSV metrics against limits in matching units. The server creates default runtime directories such as `commands/`, `results/`, `icem/`, and `runs/` as needed. Git ignores those directories.

## Quick start

Install 64-bit Python (3.13 recommended) and the Ansys products you need. Copy the clone URL from the **Code** menu of this GitHub repository, clone it, and run this command from the project directory in PowerShell.

```powershell
.\setup.cmd
```

Setup creates the Python environment, locates Ansys and tests the MCP connection before updating your Codex configuration. Restart Codex to load the server.

Use `-AnsysRoot 'C:\Program Files\ANSYS Inc\v251'` to select a release. Per-program overrides such as `ANSYS_FLUENT` take precedence. Use `-CheckLicense` to run a licensed MAPDL thermal test (60 °C at the midpoint), or `-ConfigPath` to select another TOML file.

If your pip mirror returns HTTP 403, run `.\setup.cmd -UsePyPI` to download from the public index.

Run `.\setup.cmd -QwenRag` for local Qwen3 hybrid search on CPU. Setup downloads about 1.93 GB of models once and builds the index. Ask the MCP client to find an ANSYS command or case for the installed release and cite the source. The basic installation includes lightweight offline search.

### Check the connection

Call `check_ansys_installation` to check the executable paths. Start and check the bridge when working with the current Workbench project.

```text
start_workbench_bridge
check_workbench_connection
```

Standalone Ansys Meshing and solver batch tools can run directly.

## Skills and examples

The 12 project skills cover workflows, geometry, meshing, structural and dynamic analysis, thermal analysis, CFD, coupling, parameter studies, diagnosis, verification, and postprocessing. [Skill catalog and examples](docs/skills-and-validation.md)

[Full validation record](docs/validation-record.md) · [Ansys Meshing and ICEM examples](examples/meshing/README.md)

## MCP tools

<details>
<summary>Show all 79 tools</summary>

| Tool | Description |
| --- | --- |
| `check_ansys_installation` | Check Ansys executable and bridge paths |
| `write_ansys_script` | Safely write a supported Ansys script file; overwrite is disabled by default |
| `check_icem_installation` | Check ICEM CFD and the Tcl bridge |
| `start_icem_bridge` | Start a persistent ICEM CFD session |
| `stop_icem_bridge` | Stop the persistent ICEM CFD session |
| `check_icem_connection` | Check the ICEM bridge connection |
| `execute_icem_script` | Execute Tcl/Replay in ICEM |
| `get_icem_session_info` | Inspect the ICEM session |
| `list_icem_commands` | Discover ICEM Tcl commands |
| `run_icem_replay` | Run a Replay file in batch mode |
| `start_workbench_bridge` | Start the Workbench bridge |
| `stop_workbench_bridge` | Stop the Workbench bridge |
| `check_workbench_connection` | Check the Workbench connection |
| `execute_workbench_script` | Execute a script in Workbench |
| `get_project_info` | Get information about the current project |
| `open_project` | Open a `.wbpj` project |
| `save_project` | Save the current project |
| `update_project` | Update the current project |
| `probe_workbench_analysis_templates_live` | Discover available analysis templates |
| `probe_system_coupling_live` | Inspect the System Coupling template and scripting interface |
| `create_cfx_mechanical_fsi_project_live` | Create and connect a CFX–Mechanical–System Coupling project |
| `connect_system_coupling_participants_live` | Connect existing systems as coupling participants |
| `get_system_coupling_status_live` | Inspect participants, regions, variables, transfers, and settings |
| `configure_system_coupling_settings_live` | Configure coupling step size, duration, and iteration controls |
| `create_system_coupling_data_transfer_live` | Create a generic data transfer |
| `configure_cfx_mechanical_two_way_fsi_live` | Create the displacement and force transfers for two-way FSI |
| `export_system_coupling_setup_live` | Export a System Coupling `.sci` setup |
| `run_system_coupling_solution_live` | Update and run the coupled Solution |
| `create_workbench_analysis_system_live` | Create a generic analysis system |
| `create_steady_state_thermal_system_live` | Create a Steady-State Thermal system |
| `create_transient_thermal_system_live` | Create a Transient Thermal system |
| `create_static_structural_system_live` | Create a Static Structural system |
| `create_transient_structural_system_live` | Create a Transient Structural system |
| `create_modal_analysis_system_live` | Create a Modal system |
| `create_harmonic_response_system_live` | Create a Harmonic Response system |
| `create_response_spectrum_system_live` | Create a Response Spectrum system |
| `create_random_vibration_system_live` | Create a Random Vibration system |
| `create_cfx_flow_system_live` | Create a CFX system |
| `create_fluent_flow_system_live` | Attempt to create a Fluent system |
| `create_thermal_bar_demo_live` | Create and solve the thermal-bar demo |
| `run_spaceclaim_script` | Run SpaceClaim Python in batch mode and verify the geometry output |
| `run_cfx_pre_session` | Run a CFX-Pre session in batch mode and verify `.cfx/.def` output |
| `run_cfx_post_session` | Run a CFD-Post `.cse` file in batch mode and verify exported output |
| `generate_ansys_mesh` | Generate and export a mesh in a standalone Ansys Meshing system |
| `run_workbench_journal` | Run a Workbench journal in batch mode with optional marker and output checks |
| `create_workbench_analysis_system` | Create an analysis system in batch mode |
| `create_steady_state_thermal_system` | Create a Steady-State Thermal system in batch mode |
| `run_system_coupling_script` | System Coupling Python batch |
| `start_ansys_job` | Submit an idempotent background batch job |
| `get_ansys_job` | Read persistent job status and console |
| `stop_ansys_job` | Stop a background process tree |
| `diagnose_ansys_log` | Locate solver messages and line numbers |
| `verify_simulation` | Check CSV metrics against bounds and units |
| `run_mapdl_input` | Run a MAPDL input file |
| `run_fluent_journal` | Run a Fluent journal |
| `run_cfx_solver` | Run a CFX `.def` file |
| `create_and_run_thermal_bar_demo` | Run the thermal-analysis demo in batch mode |
| `update_knowledge_base` | Rebuild the local knowledge index |
| `search_knowledge` | Retrieve cited knowledge |
| `search_commands` | Find commands and journals |
| `search_examples` | Find simulation examples |
| `search_errors` | Retrieve diagnostic evidence |
| `get_document` | Read indexed excerpts by ID |
| `inspect_model` | Inspect a native model copy |
| `edit_model` | Edit a selected model setting |
| `inspect_geometry` | List body and face IDs |
| `inspect_mesh` | Read mesh statistics |
| `get_boundary_conditions` | Read boundary conditions and scopes |
| `audit_model` | Audit model settings |
| `compare_model` | Compare model reports |
| `snapshot_model` | Snapshot a model with file hashes |
| `restore_model` | Verify and restore into a new directory |
| `start_workflow` | Start a persistent workflow |
| `get_workflow` | Read step status and accepted outputs |
| `resume_workflow` | Resume orchestration |
| `stop_workflow` | Stop the active job and later stages |
| `verify_physics` | Check balances and references |
| `verify_refinement` | Check mesh or time-step refinement |
| `verify_coupling` | Verify two-way coupling histories |

</details>

## MCP resources

| URI | Content |
| --- | --- |
| `ansys-workbench://status` | Workbench bridge status |
| `ansys-workbench://installation` | Ansys installation-path check |
| `ansys-workbench://icem/status` | ICEM CFD bridge status |

## Troubleshooting

| Problem | Resolution |
| --- | --- |
| Codex cannot see the tools | Check the paths in `config.toml` and restart Codex |
| Ansys path does not exist | Update the corresponding `ANSYS_*` environment variable |
| Workbench bridge times out | Run `stop_workbench_bridge`, start it again, and inspect `mcp.log` |
| ICEM bridge times out | Start with `start_icem_bridge(batch=true)` and inspect `icem/icem_bridge.log` |
| Fluent template is unavailable | Use `run_fluent_journal` or specify an installed template with `template_name` |

If the MCP client is unavailable, run `.\.venv\Scripts\python.exe stop_mcp.py` from the repository root to send a stop signal to the bridge runtime directory.

## Development and testing

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The tests validate the README, all 79 registered tools, all 3 resources, bridge-version alignment, safe script writing, CFX pre/post command construction, and ICEM IPC behavior.

## License

[MIT + NO CLAUDE License (MITNC-1.0)](LICENSE)

Section 2 also covers people acting on Anthropic’s behalf and systems such as Claude, Claude Code, and crawlers operating for its benefit. Independent users may choose their own tools, including Claude, for their own purposes. This grants Anthropic no right to retain or use the work.

Redistributions must preserve the copyright and permission notices and the Section 2 exclusion. Versions previously released under MIT retain those terms. Third-party files such as the [cavitation example](examples/fluids/cavitation.py) carry their own licenses.

## Changes in this version

### Development snapshot (2026-12-04)

- Ansys Meshing supports local sizing by named selection or geometry ID, low-quality element inspection, and one retry with user-supplied sizing controls. ICEM CFD supports a persistent Tcl bridge and batch Replay. The validated ICEM blocking example generates 64 hexahedral elements and checks the exported mesh after reloading it. [Meshing examples](examples/meshing/README.md)
- Background jobs report elapsed time and the latest log message. For MAPDL, they also report load steps, substeps and iterations as those values appear in the solver log. [Background jobs and skills](docs/skills-and-validation.md)
- The development machine's Ansys 2025 R1 index covers 143 documents and 812 passages, including 68 newly added official help topics and the complete ICEM CFD manual. Official downloads and the built index are stored on that machine. A new installation builds its own index from installed and imported sources. [Knowledge base setup](docs/workflows-and-knowledge.md)

### 0.6.0

Adds local hybrid retrieval, native model inspection and editing, snapshots, recoverable workflows and physics checks. Updates all 12 skills. [Usage and validation](docs/workflows-and-knowledge.md)

### 0.5.0

#### Added

- Added 12 ANSYS skills covering geometry, meshing, simulation, verification, and postprocessing.
- Added `generate_ansys_mesh` to create a standalone Mesh project, apply mesh controls, export `.meshdat`, and check its statistics after reopening.
- Added background job submission, status and cancellation, log diagnostics, CSV verification, and standalone System Coupling batch execution. The MCP tool count grew from 50 to 57.
- Added reproducible examples and validation records for structures, dynamics, thermal analysis, meshing, Fluent, CFX, and coupling.

#### Changed and fixed

- Batch output checks reject empty files. Cancelling a background task stops processes belonging to its Windows job.
- Fixed Fluent batch image export, Mechanical nodal CSV export, and image refresh after reopening a project.
- Reorganized the five language editions around supported simulations, verified contour plots, and version changes.
