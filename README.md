# Live2D Cubism 5.3 MCP

<p align="right">
    <strong>English</strong> | <a href="./README/README_CN.md">中文</a> | <a href="./README/README_JP.md">日本語</a>
</p>

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)

Live2D Cubism 5.3 MCP is an MCP stdio server for operating Live2D Cubism Editor 5.3.03, 5.3.04, and 5.3.05 on Windows, macOS, and Linux (through Wine). Its 97 tools call the modeling, animation, physics, rendering, and export functions of the running editor from inside the editor's own process, and compare exported runtime models and record another editor version in a copy of a model file without the editor. Canvas preview goes through Cubism's official local WebSocket API.

This project is a fork of [cubism53-native-mcp](https://github.com/OranImp/cubism53-native-mcp) by [@OranImp](https://github.com/OranImp), maintained mainly for the maintainer's personal use on macOS. macOS is the platform it is tested on most.

## Table of Contents

- [Features](#features)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Usage](#usage)
- [Tools](#tools)
- [Calling Conventions](#calling-conventions)
- [Testing](#testing)
- [Compatibility](#compatibility)
- [Disclaimer](#disclaimer)
- [License](#license)

## Features

- **Native editing**: parts, parameters, keyforms, ArtMeshes, deformers, Glue, ArtPaths, Blend Shapes, physics, and animation scenes are edited through the editor's own functions, each edit with native undo.
- **Three platforms**: the adapter attaches to a running editor on Windows and macOS, and is loaded with the editor when it starts under Wine on Linux.
- **Rendering and evaluation**: offscreen PNG renders, pose sets, keyform interpolation, and physics simulation run on independent copies and leave the document's preview untouched.
- **Runtime export**: SDK models, textures, physics, motions, and expressions are exported with the export settings saved in the model, after a preflight that blocks on texture atlas conflicts.
- **Pixel-exact atlas checks**: an atlas conflict is tested on the pixels that ArtMeshes sample, so materials whose rectangles overlap only in transparent areas pass.
- **Runtime model comparison**: two exports are compared object by object (hierarchy, keys, keyform shapes, draw order, masks, sampled atlas pixels) straight from the MOC3 files.
- **Authenticated local bridge**: the bridge listens on `127.0.0.1` and authenticates both sides before any tool argument is sent.

## Prerequisites

- Live2D Cubism Editor 5.3.03, 5.3.04, or 5.3.05, installed separately (macOS 27 needs 5.3.05)
- Python ≥3.11
- JDK ≥17 (the adapter is compiled for Java 17)
- Linux only: Wine, with the Windows build of the editor installed in a Wine prefix

Python packages (installed from `requirements.txt`):

- `mcp >=1.30,<2`
- `numpy >=2,<3`
- `pillow >=11,<13`

## Installation

### From Source

1. Clone the repository and create its environment.

   macOS and Linux:

   ```bash
   git clone https://github.com/lutianyu2001/live2dcubism53-mcp
   cd live2dcubism53-mcp
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```

   Windows:

   ```powershell
   git clone https://github.com/lutianyu2001/live2dcubism53-mcp
   cd live2dcubism53-mcp
   py -3 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. Add the server to your MCP client. [`mcp.example.json`](mcp.example.json) holds the entry; replace its placeholders:

   | Placeholder | Value |
   | --- | --- |
   | `<REPO_DIR>` | The cloned repository. On Windows the command is `<REPO_DIR>/.venv/Scripts/python.exe`. |
   | `<EDITOR_HOME>` | The editor's installation folder: the folder that holds `app/lib/Live2D_Cubism.jar` on Windows and in a Wine prefix, or the folder that holds `Live2D Cubism Editor 5.3.app` on macOS. |
   | `<MODEL_DIR>` | The folder with your model files. Every file a tool reads or writes must be inside it. |

   Without `CUBISM53_EDITOR_HOME`, the editor is looked for in `Program Files` on Windows, in `/Applications` and `~/Applications` on macOS, and in `Program Files` of the Wine prefix on Linux.

   `"alwaysLoad": false` tells Claude Code 2.1.287 and later to keep every tool of this server deferred: a session loads only the tool names at its start, and a tool's definition when a task calls for it. Remove the line if your client rejects it.

3. Platform-specific steps:

   - **Linux**: the editor has to be started with the adapter, see [Linux (Wine)](#linux-wine).
   - **Windows**: `launcher.py setup` writes ready-made entries for several clients, see [Windows Setup](#windows-setup).

The adapter is compiled against the installed editor the first time the server connects, and again whenever its sources or the editor change.

### Windows Portable Package

The portable package is a ZIP that carries CPython, the MCP dependencies, prebuilt adapters for every supported editor build, and a Java runtime with the Attach module, so that setup and startup work offline. It is built on Windows x64 from the official CPython 3.13.17 Windows x64 embeddable ZIP, Eclipse Temurin JDK 17.0.19+10, an installation of every supported editor build, and the pinned wheels listed in `portable/wheels-win-x64.txt`:

```powershell
python -m pip download --require-hashes --no-deps --only-binary=:all: --platform win_amd64 --implementation cp --python-version 3.13 --abi cp313 -r portable/wheels-win-x64.txt -d wheelhouse
python portable/build.py --python-zip <PYTHON_EMBED_ZIP> --wheelhouse wheelhouse --editor-home <EDITOR_HOME_5_3_03> --editor-home <EDITOR_HOME_5_3_04> --editor-home <EDITOR_HOME_5_3_05> --output dist/Cubism53-Native-MCP-win-x64.zip
```

The build writes the ZIP and its SHA-256 file. The runtimes it bundles and their licenses are listed in [`portable/THIRD_PARTY.md`](portable/THIRD_PARTY.md), which is also placed at the root of the package. To use the package, extract it to a folder you intend to keep and run `Setup.cmd`, which takes the options of `launcher.py setup` described under [Windows Setup](#windows-setup).

## Usage

Start Cubism Editor, then call `cubism_native_connect` from the client. `cubism_native_status` returns the UID of each open document, which the editing tools take. The MCP client and the editor run in the same user session.

Clients connected to the same editor process share its open documents and its native undo stack. The bridge accepts JSON requests of up to 32 MiB. For canvas preview, enable **External Application Integration** in the editor, keep the MCP session connected, and approve **Cubism53 Native MCP** the first time each preview port is used; the same preview port of the same configuration reuses its registered token.

### Environment Variables

| Environment variable | Purpose |
| --- | --- |
| `CUBISM53_EDITOR_HOME` | Cubism Editor installation folder. |
| `CUBISM53_EDITOR_BUILD` | The supported editor build (such as `5.3.05`) whose classes an editor JAR has. Only for a JAR whose checksum is not under [Compatibility](#compatibility). |
| `CUBISM53_JDK_HOME` | JDK that builds the adapter and attaches it. Falls back to `JAVA_HOME` and `PATH`. |
| `CUBISM53_WORKSPACE` | Root folder for file operations. Defaults to the repository. |
| `CUBISM53_BRIDGE_STATE` | Folder for bridge state and tokens. Defaults to a folder of this checkout under `Cubism53MCP/source-state` in `%LOCALAPPDATA%` (Windows), `~/Library/Application Support` (macOS), or `$XDG_STATE_HOME`, by default `~/.local/state` (Linux). |
| `CUBISM53_BRIDGE_PORT` | Native bridge port. Defaults to `22055`. |
| `CUBISM53_EDITOR_PID` | Process ID of the target editor when several are running. |
| `CUBISM53_PORT` | External Application Integration port for canvas preview. Defaults to `22033`. |
| `CUBISM53_ATTACH_DIR` | Folder for the temporary Attach configuration. Defaults to the per-user folder named under `CUBISM53_BRIDGE_STATE`. |
| `CUBISM53_WINE` | Wine command on Linux. Defaults to `wine`. |
| `WINEPREFIX` | Wine prefix that holds the editor on Linux. Defaults to `~/.wine`. |

To work with two editors at once, give each its own bridge port and state folder.

### Linux (Wine)

On Linux the editor is the Windows build running under Wine, while the server runs natively. The adapter is given to the editor's JVM as a Java agent when the editor starts, so start the editor with:

```bash
CUBISM53_EDITOR_HOME=<EDITOR_HOME> CUBISM53_WORKSPACE=<MODEL_DIR> .venv/bin/python -m bridge.wine
```

It builds the adapter, writes the bridge configuration, and runs `CubismEditor5.exe` under Wine. Give it the same `CUBISM53_*` variables as the server entry of your client, since both read the same state folder. The workspace has to be reachable from the Wine prefix; paths are translated with `winepath`. Then call `cubism_native_connect` as on the other systems.

### Windows Setup

On Windows, `launcher.py setup` finds the editor (running processes, installation records, common folders), stores a profile, and writes entries for the supported clients:

```powershell
.\.venv\Scripts\python.exe .\launcher.py setup --non-interactive --editor-home <EDITOR_HOME> --workspace <MODEL_DIR>
```

The default profile is stored at `%LOCALAPPDATA%\Cubism53MCP\profiles\default\settings.json`. `--profile` and `--bridge-port` create separate configurations for other workspaces or for a second editor version; choose the installation with `--editor-home` when both versions are installed. Run setup again after moving the folder so that the generated paths follow.

The generated files are in the profile's `client-configs` folder:

| Client | Configuration |
| --- | --- |
| CC Switch | Add a stdio MCP server named `cubism53-native-mcp` with the command and arguments in `cc-switch.json`, then select the clients to sync. |
| Claude Code and other stdio clients | Merge the server entry of `mcp.json` into the client's configuration. Claude Code reads a project-level `.mcp.json` in the model project. |
| Codex | Run the generated `codex.ps1`, or enable the same server for Codex through CC Switch. |
| DeepSeek Harness | Apply `dsh.patch.yml` as a local profile overlay, for example `dsh web --patch <FILE>`. For the desktop app, use the `@deepseek-ai/dsh-mcp-client` plugin entry under `insert` in the same file. |

`doctor` checks the editor process, the editor build, the workspace, the Attach runtime, the port, the bridge protocol, and the adapter build; `stop` in its place stops a running bridge:

```powershell
.\.venv\Scripts\python.exe .\launcher.py doctor --profile-file <PROFILE_FILE>
```

### Troubleshooting

- `Unsupported Cubism editor JAR`: the editor JAR's checksum is not one of the listed ones. Point `CUBISM53_EDITOR_HOME` at a supported installation, or set `CUBISM53_EDITOR_BUILD` when the JAR has the classes of a supported build.
- `Expected one running Cubism`: zero or several matching editor processes were found. Start the editor, or set `CUBISM53_EDITOR_PID`.
- `No bridge in a running editor` (Linux): the editor was started without the adapter. Start it with `python -m bridge.wine`.
- A port in use: give each configuration running at the same time its own `CUBISM53_BRIDGE_PORT`.
- A bridge or adapter mismatch after updating the sources: let active jobs finish, stop the bridge or restart the editor, and connect again.

## Tools

All tool names start with `cubism_native_`.

| Tools | Purpose |
| --- | --- |
| `connect` | Find and connect to a running supported editor. |
| `status`, `document` | Read document paths, UIDs, object counts, and undo state. |
| `objects`, `object` | Read part IDs, parameter ranges, keyforms, UVs, and mesh data with optional filters. |
| `import_png` | Import a PNG as a native material and ArtMesh using a pixel-to-canvas affine transform. |
| `export_mesh_texture` | Export an ArtMesh's embedded material as a lossless PNG and return the image-to-source transform. |
| `replace_mesh_texture` | Replace embedded material pixels with a PNG of the same size. All ArtMeshes sharing the material receive the update. |
| `set_visibility`, `set_clipping` | Set visibility and native clipping with undo. |
| `create_blank_project` | Create a blank model with the specified canvas dimensions. |
| `open_project`, `save_as_new`, `close_saved` | Open CMO3 or CAN3 files, save to a new file, and close saved documents. |
| `create_warp`, `create_rotation` | Create native warp and rotation deformers. |
| `reparent` | Preserve the object's shape at default parameter values while reparenting, then restore the preview parameters. |
| `add_parameter_keys` | Add keyforms for an existing normal parameter. |
| `set_form_positions` | Update the existing vertices of an ArtMesh or warp deformer keyform. |
| `set_form_properties` | Set an ArtMesh keyform's draw order or opacity, a deformer keyform's opacity, or a rotation deformer's angle, pivot, and scale. |
| `set_mesh_topology` | Rebuild topology and remap UVs and keyforms with the native Mesh Editor. |
| `auto_generate_mesh`, `auto_mesh_status` | Start native automatic mesh generation and check job status and vertex and triangle counts before and after. |
| `evaluate` | Evaluate interpolation and canvas vertices in an isolated model instance while preserving the document's preview parameters. |
| `render_png` | Render a transparent PNG offscreen with an independent parameter copy. |
| `release_renderers` | Release a document's cached render sessions. |
| `redraw_windows` | Make the editor's windows draw themselves again, for windows left grey after the editor started while the screen was locked. Each window disappears for a moment. |
| `undo`, `redo` | Undo or redo operations on the native document. |
| `create_parameter` | Create a normal parameter in the root group with the native factory and undo. |
| `update_parameter` | Change a normal parameter's name, description, range, or default. |
| `move_parameter_keys`, `remove_parameter_keys` | Move or remove native keys for an object and parameter. |
| `move_to_part`, `rename_object` | Reorder or move an object in the part tree, or change its display name. |
| `set_blend_mode`, `set_part_offscreen` | Set ArtMesh or part blend mode, or enable offscreen drawing for a part. |
| `physics` | Inspect physics groups, input and output links, particles, and normalization settings. |
| `update_physics_group` | Edit one physics group using the indices returned by `physics`. |
| `import_physics3` | Import physics JSON with the editor's native importer and undo. |
| `simulate_physics` | Run Cubism's physics solver on an independent copy and return the frame-by-frame output. |
| `list_glues`, `create_glue` | Inspect Glue pairs, weights, and intensity, or create a Glue from explicit vertex UID pairs on two ArtMeshes. |
| `update_glue_weights`, `remove_glue_pairs`, `set_glue_intensity` | Edit or remove Glue pairs, or set Glue intensity on a keyform. |
| `set_preview_parameters`, `clear_preview_parameters` | Temporarily set or clear canvas parameters in a model view through the official local WebSocket API. |
| `create_part`, `duplicate_objects` | Create a part or duplicate object subtrees with a returned GUID map. |
| `create_parameter_group`, `move_parameter_to_group` | Create a parameter group or move an existing parameter in the group tree. |
| `add_glue_pairs`, `suggest_glue_pairs` | Add pairs to an existing Glue or find potential matches and ambiguities by canvas distance. |
| `fit_warp_to_children` | Fit a warp deformer around its children with Cubism 5.3's native expansion function. |
| `import_psd`, `plan_psd_reimport`, `reimport_psd` | Create a model from a PSD, preflight its layer mappings, and reimport. |
| `edit_texture_atlas` | Inspect texture atlases, create or resize pages, lay out materials automatically, or place and rotate them manually. |
| `create_animation_scene`, `set_timeline_keys` | Create or append a scene with a linked model and write native parameter curves. |
| `edit_canvas_info` | Read or set the canvas size, pixel origin, and pixels per unit (PPU). Omit them all to read. Resizing keeps the artwork's pixel coordinates. |
| `export_physics3`, `export_runtime_model`, `export_motion3` | Export physics, an SDK model and textures, or a motion from one track. |
| `compare_runtime_models` | Compare two exported runtime models object by object, without the editor. |
| `set_file_version` | Write a copy of a `.cmo3` that records editor 5.3.03, 5.3.04, or 5.3.05, without the editor. Only the recorded version changes. |
| `render_pose_set`, `job_status` | Render named poses and check render, automatic mesh, PSD, and SDK export jobs. |
| `inspect_model_dependencies`, `edit_batch` | Look up model dependencies and preflight and apply edits in one native undo group. |
| `get_timeline_keys`, `remove_timeline_keys`, `sample_timeline_parameters` | Read, delete, or sample native CAN3 parameter curves. |
| `edit_animation_tracks`, `edit_animation_events` | Append model tracks to an existing scene, shift or trim tracks, and edit events in scene frames. |
| `preflight_model_edit` | Check planned normal parameter bindings, keyform counts, and shared material impact. |
| `edit_physics_groups` | Add, remove, or reorder physics groups and edit their input and output links, gravity, wind, and FPS. |
| `edit_blend_shape` | Reuse an existing Blend Shape parameter, edit the target shape, or unbind one object. |
| `edit_art_path` | Edit an ArtPath's brush, open or closed state, control points, and ArtMesh bindings. |
| `list_preview_views`, `get_preview_parameters` | List model view UIDs and read parameters through the authorized official API. |
| `list_jobs` | Find jobs in the current bridge session with paging and filters for document, type, and status. |
| `preflight_runtime_export`, `export_runtime_package` | Check SDK compatibility and bundle the native model, motions, expressions, and physics. |
| `set_form_colors`, `replace_mesh_texture_resized` | Edit multiply and screen colors on a keyform or replace an ArtMesh texture with a different size. |
| `create_blend_shape` | Create a native Blend Shape based on a normal ArtMesh keyform. |
| `export_expression3` | Write an SDK expression with parameter IDs, blend modes, and fade times. |
| `edit_animation_scene`, `batch_edit_timeline` | Edit scene FPS, duration, loop, and fade times, or edit multiple parameter curves in one undo group. |
| `edit_part_rendering` | Set part offscreen rendering, clipping, inverted masks, and draw order groups. |
| `mirror_keyforms` | Mirror ArtMesh or warp keyforms around a canvas position to explicit target keyforms. |
| `plan_delete_objects`, `delete_objects` | Review the impact of deleting objects and apply the matching plan as one native undo group. |
| `inspect_art_paths`, `create_art_path` | Inspect paths, brushes, points, and bindings, or create a native ArtPath from canvas coordinates. |

## Calling Conventions

- Edits target a document UID. Save-as and export operations require a new path inside the workspace. Native undo also includes manual edits made in the editor.
- Batch rendering and runtime package export require `request_id`. The same applies to `reimport_psd` and `export_runtime_model` with `execution=job`. Poll with `job_status`. A bridge session retains the 256 most recent completed jobs for up to 24 hours. Reusing a request ID with identical arguments returns the existing job during that period. The most recent 4,096 expiration markers are kept for up to seven days. Once a job record expires, check the document or output before assigning a new ID to a job that needs to run again.
- Job status uses a separate channel. Ordinary requests can return a retryable busy error when their queue is full. If a synchronous edit times out after starting, check the document or output before retrying.
- `export_runtime_model` and `export_runtime_package` export with the settings the model keeps from the editor's export dialog (hidden parts and ArtMeshes, texture scale, pixels per unit, origin, and in 5.3.05 whether the `.cdi3.json` lists the ArtMeshes), or with the dialog's defaults when the model keeps none. `export_hidden_parts` and `export_hidden_meshes` override the two options of the same meaning, and the result lists the settings applied and the time each stage took. The editor composes every atlas page during an export and its window does not respond meanwhile, so export a model with large atlas pages with `execution=job`.
- An export makes the editor's JVM grow its heap by several gigabytes, and with its default settings the JVM keeps that heap after the export. When the adapter is loaded it lowers the JVM's `MinHeapFreeRatio` to 10 and `MaxHeapFreeRatio` to 30 (a ratio that is already lower stays as it is), and after each runtime export it runs two garbage collections two seconds apart, which return the heap the export took to the system. The two ratios stay in effect until the editor quits.
- A texture atlas conflict is tested on pixels. Two materials overlap when visible pixels of one (alpha of 8 or more out of 255) lie inside the triangles that sample the other; a material is off its page when visible or sampled pixels lie beyond the page. Each conflict reports its pixel count and bounds. Runtime export preflight blocks on conflicts, and the `place` and `resize_page` actions of `edit_texture_atlas` accept `preflight=true` to report them before applying. Materials sampled only by hidden ArtMeshes need no atlas placement.
- `compare_runtime_models` takes two `.model3.json` (or `.moc3`) files inside the workspace and matches objects by ID: canvas, parameters, parts, deformers, ArtMeshes, and glues, with hierarchy, keys, keyform shapes, opacities, draw orders, colors, masks, and triangles. Objects keyed on the same parameters with other keys are listed under `keys_changed`, with whether their keyforms at the shared keys are identical. With `compare_textures=true` it also compares the atlas pixels inside each ArtMesh's triangles, following materials that moved on the atlas. Parts that hold nothing and are in one model only are listed under `empty_only_in_old` and `empty_only_in_new` and count as no difference, since editor builds differ in which empty parts they export. `identical_except_changed_keys` sums the result up. The same comparison runs from a shell: `python -m bridge.moc3 <OLD_MODEL3_JSON> <NEW_MODEL3_JSON> [--no-textures]`.
- Use `plan_psd_reimport` to check for conflicts before reimporting. Existing objects for missing layers stay in the model. When a restored layer uniquely matches a historical layer from the same PSD source, reimport updates the original material. To resolve a conflict, put the selected candidate's `key` in `layer_map` and run preflight again. Historical keys have the form `source_GUID:layer_key`. Use `new` as the mapping value to create a layer explicitly.
- Call `edit_batch` with `mode=plan`, then submit the same edits with `plan_id`. The tool checks part moves in sequence. Changes to relevant document state invalidate the plan.
- The native SDK exporter omits ArtPaths. `export_runtime_package` blocks models with visible ArtPaths or ArtPaths that clip other objects. `export_runtime_model` reports omissions as warnings.
- `preflight_runtime_export`, `export_runtime_model`, and `export_runtime_package` take `target_version="5.0"` or `"5.3"` (default 5.3). An export checks the format of the MOC3 it wrote and returns it as `moc_version`. The 5.0 target refuses parts rendered offscreen and blend modes beyond normal, add, and multiply.
- `simulate_physics(execution="job", compact=true)` and `job_status(compact=true)` return only the state and the frame count; page through the frames with `job_status`. With `compact=true`, `batch_edit_timeline` and `remove_timeline_keys` return only the keys written or removed.
- A pose comparison checks the baseline PNG against the SHA-256 in its manifest, and reports the result as `baseline_sha256_verified`.
- `objects` accepts `sections`, `part_guid`, `parameter_id`, and `object_types`. Use the returned type name, such as `CArtMeshSource`. `parameter_id` matches direct normal parameter or Blend Shape bindings. `object` accepts `form_guids` to restrict the keyforms returned and `geometry=false` to omit vertices, topology, and UVs.
- `simulate_physics` returns the frame-by-frame trace by default. Use `result_mode=summary` for ranges, `output_parameter_ids` to select outputs, or `execution=job` with `request_id` to poll asynchronously. Renders at 4K or higher reserve exclusive rendering capacity. If memory is insufficient, the render reports an error before allocating its buffers.
- For expressions, `Add` is a delta, `Multiply` is a factor, and `Overwrite` sets an absolute value. Runtime package preflight and export use the same attachment checks. Diagnostics identify the file and field.
- `edit_animation_scene` preserves integer keyframe positions when changing FPS. Curve tools use `frame_space=track` by default. Set `frame_space=scene` to work in scene frames. Event tools use scene frames. Motion3 exports track events through the native exporter.
- `document` returns a `revision` for concurrency checks. Pass it as `expected_revision` to `undo`, `redo`, or `edit_batch`. `open_project` and `close_saved` accept `wait_seconds` to wait for completion and return immediately by default.
- Page through objects with `objects(offset, limit)`, evaluate several poses with `evaluate(poses=...)`, or get document UIDs with `status(lightweight=true)`. Use `trace_path` to write a physics trace to a new JSON file. Use `job_status(frame_offset=..., frame_limit=...)` to page through physics job results.
- Mesh topology changes and physics imports support `preflight=true`. Automatic mesh generation reports existing Glue or ArtPath bindings on its target.
- For mirroring, `axis=x` flips the horizontal coordinate and `axis=y` flips the vertical coordinate. `vertex_indices` maps target vertex order to source indices. Deletion preflight blocks on omitted descendants or references from objects that would remain. Use `cascade` and `detach_references` to extend the requested deletion. Use `edit_art_path` to unbind points on ArtPaths that would remain. Omit `brush_guid` in new models without custom brushes to use the native default stroke.

## Testing

```bash
.venv/bin/python -m unittest discover -s tests -v
```

On Windows the interpreter is `.\.venv\Scripts\python.exe`. The tests use temporary local ports to exercise stdio tool discovery, structured errors, and preview re-registration through the official protocol, and build synthetic MOC3 files for the comparison.

For a live smoke test, start an isolated blank editor session, set `CUBISM53_EDITOR_PID`, `CUBISM53_WORKSPACE`, `CUBISM53_BRIDGE_STATE`, and a dedicated `CUBISM53_BRIDGE_PORT`, then run `tests/native_smoke.py` with the same interpreter. It works on generated temporary images and models. The regression record of 5.3.03 and 5.3.04 on Windows (portable setup, batch editing, PSD reimport, Glue search performance) is in [`VALIDATION.md`](VALIDATION.md) (Chinese).

Two more checks:

```bash
.venv/bin/python tests/live_model_check.py --model <CMO3> --baseline <MODEL3_JSON>
.venv/bin/python tests/symbol_check.py <SUPPORTED_LIB_DIR> <OTHER_LIB_DIR>
```

- `live_model_check.py` works in a running editor that has no open documents: it opens a copy of the model, edits it, undoes each edit, saves it under a new name, exports it, and compares the export with `<MODEL3_JSON>`, an export of the same file from another editor build. Both paths may lie outside the workspace; the results go into a new folder inside `CUBISM53_WORKSPACE`.
- `symbol_check.py` starts no editor. It tells which editor classes the adapter uses have moved or changed between two builds. Each argument is the folder that holds a build's `Live2D_Cubism.jar`.

## Compatibility

Supported editor builds, identified by the SHA-256 of `Live2D_Cubism.jar`, which is the same on Windows and on macOS (Apple silicon):

| Build | `Live2D_Cubism.jar` SHA-256 |
| --- | --- |
| 5.3.03 | `bd0a23b9f21a56271d31e6f7f5aed0202661c4fe12444469d093bcdeb4cbf166` |
| 5.3.04 | `c9bb3e9960bf49908a531b7010421c393a8dd5f9376745eb6fdb273f41a1cf5d` |
| 5.3.05 | `8017d699d5fb77c5c6716bbb91c5c1d6945407416ca486ea6cf5f0a07056834b` |

An editor warns before it opens a file saved by a newer build, also when `open_project` opens it, and opens the file only after the warning is confirmed in its window. To hand a `.cmo3` to someone with an older build, write a copy with `set_file_version`: that build opens the copy without the warning. The call fails if the build cannot read something in the file, and `ignored_by_target` lists the settings that build skips and drops when it saves. `.can3` files are not supported.

Tested on:

- macOS 27.2.1 (Apple M5 Max)
  - Live2D Cubism Editor 5.3.05 for macOS
  - OpenJDK 25.0.5.1, Python 3.13.18, `mcp` 1.30.0
- macOS 15.7.9 (Apple M4)
  - Live2D Cubism Editor 5.3.03 for macOS, with `CUBISM53_EDITOR_BUILD=5.3.03`
  - OpenJDK 25.0.5.1, Python 3.13.18, `mcp` 1.30.0
- Ubuntu 24.04.4 LTS
  - Wine 11.0 (winehq-stable)
  - Live2D Cubism Editor 5.3.03 for Windows, OpenJDK 17
- Windows x64
  - Live2D Cubism Editor 5.3.03 and 5.3.04, see [`VALIDATION.md`](VALIDATION.md)

## Disclaimer

This project is not affiliated with, endorsed by, or sponsored by Live2D Inc. "Live2D" and "Live2D Cubism" are trademarks of Live2D Inc. and are referenced here solely for descriptive purposes.

## License

Copyright 2026 Tianyu (Sky) Lu

Except for the third-party code listed below, this repository is 
licensed under the Apache License, Version 2.0 (the "License"); you may 
not use these files except in compliance with the License. You may 
obtain a copy of the License at

```plaintext
http://www.apache.org/licenses/LICENSE-2.0
```

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

### Third-Party Code

This repository includes the following third-party code, which remains under its respective original licenses:

| Code | Included As | License | Copyright | Modified |
|------|-------------|---------|-----------|----------|
| [cubism53-native-mcp](https://github.com/OranImp/cubism53-native-mcp) | Forked from | [MIT](LICENSES/cubism53-native-mcp-MIT.txt) | Copyright (c) 2026 OranImp | Yes |

All other code in this repository, including changes made to the code 
above, is licensed under the Apache License, Version 2.0. The commit history of 
this repository, together with snippets and file headers marked in the 
source files, identifies which code belongs to which project. Files that 
contain code from more than one project are subject to all applicable 
licenses. Contributions to this repository are accepted only under the 
Apache License, Version 2.0 ("inbound = outbound" principle).
