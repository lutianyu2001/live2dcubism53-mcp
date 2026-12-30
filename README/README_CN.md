# Live2D Cubism 5.3 MCP

<p align="right">
    <a href="../README.md">English</a> | <strong>中文</strong> | <a href="./README_JP.md">日本語</a>
</p>

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)

Live2D Cubism 5.3 MCP 是一个 MCP stdio 服务器，用来在 Windows、macOS 和 Linux（通过 Wine）上操作 Live2D Cubism Editor 5.3.03、5.3.04 和 5.3.05。它的 97 个工具在正在运行的编辑器进程内部调用建模、动画、物理、渲染和导出功能，还能不经过编辑器比较导出的运行时模型，或者给模型文件的副本改记编辑器版本。画布预览使用 Cubism 官方的本机 WebSocket API。

本项目 fork 自 [@OranImp](https://github.com/OranImp) 的 [cubism53-native-mcp](https://github.com/OranImp/cubism53-native-mcp)，主要供维护者个人在 macOS 上使用，测试最多的平台也是 macOS。

## 目录

- [功能特性](#功能特性)
- [前置要求](#前置要求)
- [安装](#安装)
- [用法](#用法)
- [工具](#工具)
- [调用约定](#调用约定)
- [测试](#测试)
- [兼容性](#兼容性)
- [免责声明](#免责声明)
- [许可证](#许可证)

## 功能特性

- **原生编辑**：部件、参数、关键形、ArtMesh、变形器、Glue、ArtPath、Blend Shape、物理和动画场景都通过编辑器自身的功能编辑，每次编辑都记录原生撤销。
- **三个平台**：在 Windows 和 macOS 上，适配器挂接到正在运行的编辑器；在 Linux 上，适配器随 Wine 里的编辑器一起启动。
- **渲染和求值**：离屏 PNG 渲染、批量姿态、关键形插值和物理模拟都在独立副本上运行，不改动文档的预览。
- **运行时导出**：SDK 模型、纹理、物理、动作和表情按模型里保存的导出设置导出，导出前的预检遇到图集冲突会拦截。
- **像素级图集检查**：图集冲突按 ArtMesh 实际采样的像素判定，矩形只在透明区域重叠的材质可以通过。
- **运行时模型比较**：直接读 MOC3 文件，逐个对象比较两份导出（层级、键、关键形形状、绘制顺序、遮罩、采样到的图集像素）。
- **带认证的本机桥接**：桥接监听 `127.0.0.1`，发送任何工具参数之前先做双向认证。

## 前置要求

- Live2D Cubism Editor 5.3.03、5.3.04 或 5.3.05，需另行安装（macOS 27 上要用 5.3.05）
- Python ≥3.11
- JDK ≥17（适配器按 Java 17 编译）
- 仅 Linux：Wine，并在 Wine prefix 里安装 Windows 版编辑器

Python 包（从 `requirements.txt` 安装）：

- `mcp >=1.30,<2`
- `numpy >=2,<3`
- `pillow >=11,<13`

## 安装

### 从源码安装

1. 克隆仓库并创建环境。

   macOS 和 Linux：

   ```bash
   git clone https://github.com/lutianyu2001/live2dcubism53-mcp
   cd live2dcubism53-mcp
   python3 -m venv .venv
   .venv/bin/python -m pip install -r requirements.txt
   ```

   Windows：

   ```powershell
   git clone https://github.com/lutianyu2001/live2dcubism53-mcp
   cd live2dcubism53-mcp
   py -3 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. 把服务器加进 MCP 客户端。条目在 [`mcp.example.json`](../mcp.example.json) 里，替换其中的占位符：

   | 占位符 | 值 |
   | --- | --- |
   | `<REPO_DIR>` | 克隆下来的仓库。Windows 上命令是 `<REPO_DIR>/.venv/Scripts/python.exe`。 |
   | `<EDITOR_HOME>` | 编辑器的安装目录：在 Windows 和 Wine prefix 里是含有 `app/lib/Live2D_Cubism.jar` 的目录，在 macOS 上是含有 `Live2D Cubism Editor 5.3.app` 的目录。 |
   | `<MODEL_DIR>` | 放模型文件的目录。工具读写的每个文件都必须在它里面。 |

   没有设置 `CUBISM53_EDITOR_HOME` 时，Windows 上在 `Program Files` 里找编辑器，macOS 上在 `/Applications` 和 `~/Applications` 里找，Linux 上在 Wine prefix 的 `Program Files` 里找。

   `"alwaysLoad": false` 让 Claude Code 2.1.287 及以上版本把这个服务器的工具全部延迟加载：会话开始时只加载工具名，任务用到某个工具时才加载它的定义。如果你的客户端不接受这一行，把它删掉。

3. 各平台另外要做的：

   - **Linux**：编辑器必须带着适配器启动，见 [Linux（Wine）](#linuxwine)。
   - **Windows**：`launcher.py setup` 可以为几种客户端生成现成的条目，见 [Windows 配置程序](#windows-配置程序)。

服务器第一次连接时，按已安装的编辑器编译适配器；适配器的源码或编辑器有变化时重新编译。

### Windows 便携包

便携包是一个 ZIP，里面有 CPython、MCP 依赖、每个受支持的编辑器构建的预编译适配器，以及带 Attach 模块的 Java 运行时，安装和启动都可以离线完成。它在 Windows x64 上构建，用到官方 CPython 3.13.17 Windows x64 嵌入式 ZIP、Eclipse Temurin JDK 17.0.19+10、每个受支持的编辑器构建的安装目录，以及 `portable/wheels-win-x64.txt` 里锁定的 wheel：

```powershell
python -m pip download --require-hashes --no-deps --only-binary=:all: --platform win_amd64 --implementation cp --python-version 3.13 --abi cp313 -r portable/wheels-win-x64.txt -d wheelhouse
python portable/build.py --python-zip <PYTHON_EMBED_ZIP> --wheelhouse wheelhouse --editor-home <EDITOR_HOME_5_3_03> --editor-home <EDITOR_HOME_5_3_04> --editor-home <EDITOR_HOME_5_3_05> --output dist/Cubism53-Native-MCP-win-x64.zip
```

构建写出 ZIP 和它的 SHA-256 文件。包里带的运行时及其许可列在 [`portable/THIRD_PARTY.md`](../portable/THIRD_PARTY.md) 里，这个文件也放在便携包的根目录。使用便携包时，把它解压到准备长期保留的目录并运行 `Setup.cmd`，它的选项和 [Windows 配置程序](#windows-配置程序) 一节的 `launcher.py setup` 相同。

## 用法

启动 Cubism Editor，然后在客户端调用 `cubism_native_connect`。`cubism_native_status` 返回每个已打开文档的 UID，编辑工具用它指定文档。MCP 客户端和编辑器要运行在同一个用户会话里。

连接到同一个编辑器进程的多个客户端共享打开的文档和原生撤销栈。桥接接受的单次 JSON 请求最大 32 MiB。使用画布预览时，在编辑器里启用「外部应用程序集成」，保持 MCP 会话连接，并在每个预览端口第一次使用时批准 **Cubism53 Native MCP**；同一配置的同一预览端口会复用已登记的令牌。

### 环境变量

| 环境变量 | 用途 |
| --- | --- |
| `CUBISM53_EDITOR_HOME` | Cubism Editor 的安装目录。 |
| `CUBISM53_EDITOR_BUILD` | 编辑器 JAR 的校验和不在[兼容性](#兼容性)的表里时，写明它的类属于哪个受支持的构建（例如 `5.3.05`）。校验和在表里时不用设置。 |
| `CUBISM53_JDK_HOME` | 编译和挂接适配器的 JDK。没有设置时依次查 `JAVA_HOME` 和 `PATH`。 |
| `CUBISM53_WORKSPACE` | 文件操作的根目录，默认是本仓库。 |
| `CUBISM53_BRIDGE_STATE` | 存放桥接状态和令牌的目录。默认按代码目录分配在 `Cubism53MCP/source-state` 下，它位于 `%LOCALAPPDATA%`（Windows）、`~/Library/Application Support`（macOS）或 `$XDG_STATE_HOME`（Linux，默认 `~/.local/state`）里。 |
| `CUBISM53_BRIDGE_PORT` | 原生桥接端口，默认 `22055`。 |
| `CUBISM53_EDITOR_PID` | 同时运行多个编辑器时，目标编辑器的进程 ID。 |
| `CUBISM53_PORT` | 画布预览使用的外部应用程序集成端口，默认 `22033`。 |
| `CUBISM53_ATTACH_DIR` | Attach 临时配置的目录，默认是 `CUBISM53_BRIDGE_STATE` 一行里说的各系统的用户目录。 |
| `CUBISM53_WINE` | Linux 上的 Wine 命令，默认 `wine`。 |
| `WINEPREFIX` | Linux 上装有编辑器的 Wine prefix，默认 `~/.wine`。 |

要同时操作两个编辑器，给每个分配各自的桥接端口和状态目录。

### Linux（Wine）

在 Linux 上，编辑器是运行在 Wine 里的 Windows 版，服务器则在本机直接运行。适配器在编辑器启动时作为 Java agent 交给它的 JVM，所以要这样启动编辑器：

```bash
CUBISM53_EDITOR_HOME=<EDITOR_HOME> CUBISM53_WORKSPACE=<MODEL_DIR> .venv/bin/python -m bridge.wine
```

它编译适配器、写出桥接配置，再在 Wine 里运行 `CubismEditor5.exe`。给它的 `CUBISM53_*` 变量要和客户端里服务器条目的一致，因为两边读同一个状态目录。工作区必须能从 Wine prefix 里访问，路径用 `winepath` 转换。之后和其他系统一样调用 `cubism_native_connect`。

### Windows 配置程序

在 Windows 上，`launcher.py setup` 查找编辑器（正在运行的进程、安装记录、常见目录），保存一个 profile，并为支持的客户端写出条目：

```powershell
.\.venv\Scripts\python.exe .\launcher.py setup --non-interactive --editor-home <EDITOR_HOME> --workspace <MODEL_DIR>
```

默认 profile 保存在 `%LOCALAPPDATA%\Cubism53MCP\profiles\default\settings.json`。`--profile` 和 `--bridge-port` 为其他工作区或另一个编辑器版本创建独立的配置；两个版本都安装时，用 `--editor-home` 选择安装目录。移动了目录以后重新运行 setup，让生成的路径跟着更新。

生成的文件在 profile 的 `client-configs` 目录里：

| 客户端 | 配置 |
| --- | --- |
| CC Switch | 添加名为 `cubism53-native-mcp` 的 stdio MCP 服务，使用 `cc-switch.json` 里的命令和参数，再选择要同步的客户端。 |
| Claude Code 和其他 stdio 客户端 | 把 `mcp.json` 的服务器条目合并进客户端的配置。Claude Code 读取模型项目里的项目级 `.mcp.json`。 |
| Codex | 运行生成的 `codex.ps1`，或在 CC Switch 里为 Codex 启用同一个服务。 |
| DeepSeek Harness | 把 `dsh.patch.yml` 用作本机的 profile overlay，例如 `dsh web --patch <FILE>`。桌面版使用同一文件里 `insert` 下的 `@deepseek-ai/dsh-mcp-client` 插件条目。 |

`doctor` 检查编辑器进程、编辑器构建、工作区、Attach 运行时、端口、桥接协议和适配器构建；把它换成 `stop` 可以停止正在运行的桥接：

```powershell
.\.venv\Scripts\python.exe .\launcher.py doctor --profile-file <PROFILE_FILE>
```

### 故障排查

- `Unsupported Cubism editor JAR`：编辑器 JAR 的校验和不在表里。让 `CUBISM53_EDITOR_HOME` 指向受支持的安装目录；JAR 的类确实属于某个受支持的构建时，设置 `CUBISM53_EDITOR_BUILD`。
- `Expected one running Cubism`：没有找到匹配的编辑器进程，或找到了多个。启动编辑器，或设置 `CUBISM53_EDITOR_PID`。
- `No bridge in a running editor`（Linux）：编辑器启动时没有带适配器。用 `python -m bridge.wine` 启动它。
- 端口被占用：给每个同时运行的配置分配各自的 `CUBISM53_BRIDGE_PORT`。
- 更新源码后桥接或适配器不匹配：等正在进行的作业结束，停止桥接或重启编辑器，再重新连接。

## 工具

所有工具名都以 `cubism_native_` 开头。

| 工具 | 用途 |
| --- | --- |
| `connect` | 发现并连接已经运行的指定版本编辑器 |
| `status`、`document` | 文档路径、UID、对象数量及撤销状态 |
| `objects`、`object` | 部件标识、参数范围、关键形、UV、网格数据，支持按需筛选 |
| `import_png` | 原生材质与 ArtMesh 导入，输入 PNG 像素到画布的仿射矩阵 |
| `export_mesh_texture` | 无损导出已嵌入的 ArtMesh 材质 PNG，返回图像到源网格变换；不改写源模型 |
| `replace_mesh_texture` | 用同尺寸 PNG 替换内嵌材质像素，共享该材质的 ArtMesh 会一同更新 |
| `set_visibility`、`set_clipping` | 部件显隐与原生裁剪，均记录原生撤销 |
| `create_blank_project` | 创建指定画布大小的空白模型 |
| `open_project`、`save_as_new`、`close_saved` | 原生打开 CMO3 或 CAN3、另存新文件、关闭已保存文档 |
| `create_warp`、`create_rotation` | 原生弯曲/旋转变形器 |
| `reparent` | 在默认参数下保形挂接，完成后恢复预览参数 |
| `add_parameter_keys` | 为现有普通参数建立关键形 |
| `set_form_positions` | 修改一个 Mesh/Warp 关键形的现有顶点 |
| `set_form_properties` | ArtMesh 关键形的绘制顺序或不透明度、变形器关键形的不透明度，或旋转变形器的角度、枢轴、缩放 |
| `set_mesh_topology` | 以原生 MeshEditor 方法重建拓扑、映射 UV 和全部关键形 |
| `auto_generate_mesh`、`auto_mesh_status` | 启动原生自动布网并查询任务状态、布网前后的顶点和三角形数量 |
| `evaluate` | 使用独立模型实例执行原生插值和画布顶点求值，保留当前文档预览参数 |
| `render_png` | 原生离屏透明 PNG，使用独立参数副本 |
| `release_renderers` | 释放指定文档的缓存渲染会话 |
| `redraw_windows` | 让编辑器的窗口重新绘制，用于锁屏时启动的编辑器在解锁后窗口一片灰的情况。每个窗口会消失一下再出现 |
| `undo`、`redo` | 原生文档撤销/重做 |
| `create_parameter` | 在根参数组创建普通参数，使用原生参数工厂与撤销 |
| `update_parameter` | 修改普通参数名称、说明、范围和默认值 |
| `move_parameter_keys`、`remove_parameter_keys` | 按对象和参数移动或删除原生关键形键 |
| `move_to_part`、`rename_object` | 在部件树归组和排序，或修改对象显示名 |
| `set_blend_mode`、`set_part_offscreen` | 设置 ArtMesh 或部件的混合模式、部件离屏绘制 |
| `physics` | 读取物理组、输入/输出链接、粒子及归一化设置 |
| `update_physics_group` | 修改单个物理组，索引取自 `physics` 的对应列表 |
| `import_physics3` | 使用编辑器自身的物理 JSON 导入器，记录原生撤销 |
| `simulate_physics` | 在独立副本上运行 Cubism 自身的物理求解器，返回逐帧输出 |
| `list_glues`、`create_glue` | 读取 Glue 配对、权重和强度，或用两张 ArtMesh 的显式顶点 UID 配对创建 Glue |
| `update_glue_weights`、`remove_glue_pairs`、`set_glue_intensity` | 调整配对的权重、解除配对，或设置关键形的 Glue 强度 |
| `set_preview_parameters`、`clear_preview_parameters` | 通过官方本机 WebSocket 暂时设置或清除指定视图的画布参数 |
| `create_part`、`duplicate_objects` | 创建部件或复制对象子树，返回 GUID 映射 |
| `create_parameter_group`、`move_parameter_to_group` | 创建参数组或在参数树中移动现有参数 |
| `add_glue_pairs`、`suggest_glue_pairs` | 向现有 Glue 追加配对，或按画布距离查询候选配对和歧义 |
| `fit_warp_to_children` | 使用 Cubism 5.3 的原生扩展助手包住子对象 |
| `import_psd`、`plan_psd_reimport`、`reimport_psd` | 从 PSD 新建模型、预检图层映射和应用重导入 |
| `edit_texture_atlas` | 检查图集、新建或调整页、自动排布、手动定位与旋转材质 |
| `create_animation_scene`、`set_timeline_keys` | 创建或追加关联模型的场景，写入原生参数曲线 |
| `edit_canvas_info` | 查询或设置画布尺寸、像素原点和 PPU，都不填时只查询。调整尺寸时保留图形的像素坐标 |
| `export_physics3`、`export_runtime_model`、`export_motion3` | 导出物理文件、SDK 模型及纹理、单轨动作 |
| `compare_runtime_models` | 不经过编辑器，逐个对象比较两份导出的运行时模型 |
| `set_file_version` | 不经过编辑器，写出一份 `.cmo3` 的副本，把其中记录的编辑器版本改为 5.3.03、5.3.04 或 5.3.05，其他内容不变 |
| `render_pose_set`、`job_status` | 批量渲染命名姿态，查询批量渲染、原生布网、PSD 和 SDK 导出任务 |
| `inspect_model_dependencies`、`edit_batch` | 反查模型依赖，预检并以一次原生撤销应用一组编辑 |
| `get_timeline_keys`、`remove_timeline_keys`、`sample_timeline_parameters` | 读回、删除和采样原生 CAN3 参数曲线 |
| `edit_animation_tracks`、`edit_animation_events` | 向已有场景追加模型轨道、移动或裁切轨道、编辑场景帧上的事件 |
| `preflight_model_edit` | 检查拟新增的普通参数绑定、关键形数量和共享材质影响 |
| `edit_physics_groups` | 增删和重排原生物理组，编辑输入输出绑定以及重力、风力、FPS |
| `edit_blend_shape` | 复用已有 Blend Shape 参数，编辑目标形状或解除一个对象的绑定 |
| `edit_art_path` | 编辑现有笔刷、开闭、控制点和 ArtMesh 绑定 |
| `list_preview_views`、`get_preview_parameters` | 列出画布模型 UID 并通过授权的官方 API 读取参数 |
| `list_jobs` | 按文档、类型或状态分页发现当前桥接会话中的作业 |
| `preflight_runtime_export`、`export_runtime_package` | 检查目标 SDK 兼容性并组装原生模型、动作、表情和物理 |
| `set_form_colors`、`replace_mesh_texture_resized` | 编辑关键形乘算色和滤色，为指定 ArtMesh 更换异尺寸贴图 |
| `create_blend_shape` | 以普通 ArtMesh 关键形为基准创建原生 Blend Shape |
| `export_expression3` | 按参数 ID、混合模式和淡入淡出时间写入 SDK 表情文件 |
| `edit_animation_scene`、`batch_edit_timeline` | 编辑场景帧率、时长、循环、淡入淡出，或一次撤销中编辑多条参数曲线 |
| `edit_part_rendering` | 设置部件离屏渲染、裁剪、反向遮罩和绘制顺序组 |
| `mirror_keyforms` | 按画布像素轴心把 ArtMesh 或 Warp 关键形镜像到明确指定的目标关键形 |
| `plan_delete_objects`、`delete_objects` | 查看对象删除的影响并按同一预检凭据执行原生撤销组 |
| `inspect_art_paths`、`create_art_path` | 查询路径、笔刷、点和绑定，或从画布坐标创建原生 ArtPath |

## 调用约定

- 编辑操作按文档 UID 执行。另存和导出要求工作区内的新路径。原生撤销也会纳入编辑器里的手工操作。
- 批量渲染和运行包组装需要 `request_id`。`reimport_psd`、`export_runtime_model` 使用 `execution=job` 时遵守同样约定。用 `job_status` 查询。桥接会话保留最近 256 条已完成作业，最长 24 小时。保留期内，相同请求 ID 和参数复用原作业。最近 4,096 条过期标记最多保留 7 天。记录过期后，先检查文档或产物，再为确实需要重新执行的作业生成新 ID。
- 作业状态查询使用独立通道。普通请求满载时会返回可重试的忙碌错误。同步编辑超时后，若响应表明操作已开始，请先读回文档或检查输出再决定是否重试。
- `export_runtime_model` 和 `export_runtime_package` 按模型里保存的编辑器导出对话框设置导出（隐藏的部件和 ArtMesh、纹理缩放、每单位像素数、原点，5.3.05 还有 `.cdi3.json` 是否列出 ArtMesh）；模型没有保存设置时用对话框的默认值。`export_hidden_parts` 和 `export_hidden_meshes` 覆盖含义相同的两个选项，结果里列出实际采用的设置和各阶段耗时。导出时编辑器要合成每一页图集，期间窗口没有响应，图集页大的模型请用 `execution=job` 导出。
- 导出会让编辑器的 JVM 把堆扩大几个 GB，按 JVM 的默认设置，导出结束后这部分堆不会还给系统。适配器加载时把 JVM 的 `MinHeapFreeRatio` 调低到 10、`MaxHeapFreeRatio` 调低到 30（已经更低的比例保持不变），每次运行时导出结束后间隔两秒做两次垃圾回收，把导出占用的堆还给系统。这两个比例在编辑器退出前一直有效。
- 图集冲突按像素判定。一个材质的可见像素（alpha 在 255 中不低于 8）落进采样另一个材质的三角形里，算两者重叠；材质的可见像素或被采样的像素超出页面，算越界。每个冲突都报告像素数和范围。运行时导出的预检遇到冲突会拦截；`edit_texture_atlas` 的 `place` 和 `resize_page` 支持 `preflight=true`，在应用前报告冲突。只被隐藏的 ArtMesh 采样的材质不需要图集位置。
- `compare_runtime_models` 接受工作区内的两个 `.model3.json`（或 `.moc3`）文件，按 ID 匹配对象：画布、参数、部件、变形器、ArtMesh 和 Glue，比较层级、键、关键形形状、不透明度、绘制顺序、颜色、遮罩和三角形。绑定在相同参数上但键不同的对象列在 `keys_changed` 下，并说明共有的键上关键形是否一致。`compare_textures=true` 时还比较每个 ArtMesh 三角形内的图集像素，材质在图集上移动过也能对应。只在一份里有的空部件列在 `empty_only_in_old` 和 `empty_only_in_new` 下，不算差别，因为各版编辑器导出的空部件不一样。`identical_except_changed_keys` 给出总的结论。同样的比较可以在命令行运行：`python -m bridge.moc3 <OLD_MODEL3_JSON> <NEW_MODEL3_JSON> [--no-textures]`。
- PSD 重导入先用 `plan_psd_reimport` 检查冲突。缺失层保留原对象。图层重新出现且可唯一匹配同一来源的历史层时，会更新原材质。发生冲突时，把候选的 `key` 填入 `layer_map` 并重新预检。历史候选键形如 `来源GUID:图层键`。需要明确创建新层时，映射值可用 `new`。
- `edit_batch` 先用 `mode=plan` 获取凭据，再提交同一组编辑与 `plan_id`。部件移动按顺序预检，计划在相关文档状态改变后失效。
- 原生 SDK 导出会移除 ArtPath。`export_runtime_package` 会拦截使用可见 ArtPath 或将其用于裁剪的模型。`export_runtime_model` 会返回有关丢失的警告。
- `preflight_runtime_export`、`export_runtime_model` 和 `export_runtime_package` 可以指定 `target_version="5.0"` 或 `"5.3"`，默认是 5.3。导出后会核对写出的 MOC3 的实际版本，并以 `moc_version` 返回。目标为 5.0 时，使用部件离屏渲染或正常、加算、乘算以外混合模式的模型会被拒绝。
- `simulate_physics(execution="job", compact=true)` 和 `job_status(compact=true)` 只返回状态和帧数，逐帧内容用 `job_status` 分页读取。`batch_edit_timeline` 和 `remove_timeline_keys` 指定 `compact=true` 时，只返回实际写入或删除的关键帧。
- 姿态比较会用清单里记录的 SHA-256 核对基线 PNG，核对结果见 `baseline_sha256_verified`。
- `objects` 可指定 `sections`、`part_guid`、`parameter_id` 及 `object_types`。类型使用返回的名称，例如 `CArtMeshSource`。`parameter_id` 匹配对象的直接普通参数或 Blend Shape 绑定。`object` 可用 `form_guids` 限定关键形，或用 `geometry=false` 省略顶点、网格和 UV。
- `simulate_physics` 默认返回逐帧轨迹。`result_mode=summary` 返回选定输出的范围，`output_parameter_ids` 用来限定输出，`execution=job` 配合 `request_id` 可异步轮询。4K 及以上的渲染作业独占渲染额度，内存不足时会在分配缓冲前报错。
- 表情文件的 `Add` 是增量，`Multiply` 是倍率，`Overwrite` 是绝对值。运行包预检和打包使用相同的附件校验，诊断包含出错文件及字段。
- `edit_animation_scene` 改帧率时保留关键帧的整数帧位。曲线工具的 `frame_space` 默认为 `track`，用 `scene` 可按场景帧读写。事件工具使用场景帧，Motion3 按原生选项导出轨道事件。
- `document` 返回用于并发检查的 `revision`。调用 `undo`、`redo` 或 `edit_batch` 时可传 `expected_revision`。`open_project` 和 `close_saved` 的 `wait_seconds` 支持等待结果，默认立即返回。
- 用 `objects(offset, limit)` 分页读取对象，`evaluate(poses=...)` 批量求值，或用 `status(lightweight=true)` 查看文档 UID。物理轨迹可通过 `trace_path` 输出到新 JSON 文件，作业结果也支持 `job_status(frame_offset=..., frame_limit=...)`。
- 拓扑和物理导入可用 `preflight=true` 查看影响。自动布网遇到现有 Glue 或 ArtPath 绑定会返回关联项。
- 镜像的 `axis=x` 翻转横坐标，`axis=y` 翻转纵坐标。`vertex_indices` 按目标顶点顺序提供源顶点索引。删除预检默认阻止未包含的子对象或存活引用，可用 `cascade` 和 `detach_references` 明确扩展删除范围。删除仍被 ArtPath 使用的网格前，先用 `edit_art_path` 解除相应的点绑定。新模型没有自定义笔刷时，可省略 `brush_guid` 使用原生默认线条。

## 测试

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Windows 上解释器是 `.\.venv\Scripts\python.exe`。测试使用本机临时端口，验证 stdio 工具发现、结构化错误和官方预览协议的重新注册，并为比较功能生成合成的 MOC3 文件。

实机冒烟测试：启动一个独立的空白编辑器会话，设置 `CUBISM53_EDITOR_PID`、`CUBISM53_WORKSPACE`、`CUBISM53_BRIDGE_STATE` 和专用的 `CUBISM53_BRIDGE_PORT`，再用同一个解释器运行 `tests/native_smoke.py`。它只使用生成的临时图像和模型。5.3.03 和 5.3.04 在 Windows 上的回归记录（便携包配置、批量编辑、PSD 重导入、Glue 查找性能）在 [`VALIDATION.md`](../VALIDATION.md) 里。

另有两项检查：

```bash
.venv/bin/python tests/live_model_check.py --model <CMO3> --baseline <MODEL3_JSON>
.venv/bin/python tests/symbol_check.py <SUPPORTED_LIB_DIR> <OTHER_LIB_DIR>
```

- `live_model_check.py` 在一个已经启动、没有打开文档的编辑器里运行。它打开模型的副本，做几处编辑并逐一撤销，另存为新文件，再导出，并把导出结果和 `<MODEL3_JSON>` 比较；`<MODEL3_JSON>` 是同一个文件用另一个编辑器构建导出的结果。两个路径都可以在工作区之外，结果写入 `CUBISM53_WORKSPACE` 里新建的文件夹。
- `symbol_check.py` 不启动编辑器，列出适配器用到的编辑器类在两个构建之间有哪些改了名或改了内容。两个参数都是 `Live2D_Cubism.jar` 所在的文件夹。

## 兼容性

受支持的编辑器构建，按 `Live2D_Cubism.jar` 的 SHA-256 识别，Windows 版和 macOS 版（Apple 芯片）的校验和相同：

| 构建 | `Live2D_Cubism.jar` SHA-256 |
| --- | --- |
| 5.3.03 | `bd0a23b9f21a56271d31e6f7f5aed0202661c4fe12444469d093bcdeb4cbf166` |
| 5.3.04 | `c9bb3e9960bf49908a531b7010421c393a8dd5f9376745eb6fdb273f41a1cf5d` |
| 5.3.05 | `8017d699d5fb77c5c6716bbb91c5c1d6945407416ca486ea6cf5f0a07056834b` |

打开由更新的构建保存的文件时，编辑器会先弹出警告，用 `open_project` 打开时也一样。在编辑器窗口里确认之后，文件才会打开。要把 `.cmo3` 交给使用较旧构建的人，可以用 `set_file_version` 写一份副本，那个构建打开副本时不会警告。如果文件里有那个构建读不了的内容，调用会失败。那个构建会跳过、再保存时会丢掉的设置列在 `ignored_by_target` 里。不支持 `.can3` 文件。

测试环境：

- macOS 27.2.1（Apple M5 Max）
  - Live2D Cubism Editor 5.3.05 macOS 版
  - OpenJDK 25.0.5.1、Python 3.13.18、`mcp` 1.30.0
- macOS 15.7.9（Apple M4）
  - Live2D Cubism Editor 5.3.03 macOS 版，设置 `CUBISM53_EDITOR_BUILD=5.3.03`
  - OpenJDK 25.0.5.1、Python 3.13.18、`mcp` 1.30.0
- Ubuntu 24.04.4 LTS
  - Wine 11.0（winehq-stable）
  - Live2D Cubism Editor 5.3.03 Windows 版、OpenJDK 17
- Windows x64
  - Live2D Cubism Editor 5.3.03 和 5.3.04，见 [`VALIDATION.md`](../VALIDATION.md)

## 免责声明

This project is not affiliated with, endorsed by, or sponsored by Live2D Inc. "Live2D" and "Live2D Cubism" are trademarks of Live2D Inc. and are referenced here solely for descriptive purposes.

## 许可证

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
| [cubism53-native-mcp](https://github.com/OranImp/cubism53-native-mcp) | Forked from | [MIT](../LICENSES/cubism53-native-mcp-MIT.txt) | Copyright (c) 2026 OranImp | Yes |

All other code in this repository, including changes made to the code 
above, is licensed under the Apache License, Version 2.0. The commit history of 
this repository, together with snippets and file headers marked in the 
source files, identifies which code belongs to which project. Files that 
contain code from more than one project are subject to all applicable 
licenses. Contributions to this repository are accepted only under the 
Apache License, Version 2.0 ("inbound = outbound" principle).
