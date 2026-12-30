# Live2D Cubism 5.3 MCP

<p align="right">
    <a href="../README.md">English</a> | <a href="./README_CN.md">中文</a> | <strong>日本語</strong>
</p>

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)

Live2D Cubism 5.3 MCP は、Windows、macOS、Linux（Wine 経由）で Live2D Cubism Editor 5.3.03、5.3.04、5.3.05 を操作する MCP stdio サーバーです。97 個のツールが、起動中のエディタのプロセス内でモデリング、アニメーション、物理演算、レンダリング、書き出しの各機能を呼び出します。書き出したランタイムモデルの比較と、モデルファイルのコピーに記録されるエディタバージョンの変更は、エディタなしで行えます。キャンバスのプレビューには Cubism 公式のローカル WebSocket API を使用します。

このプロジェクトは、[@OranImp](https://github.com/OranImp) による [cubism53-native-mcp](https://github.com/OranImp/cubism53-native-mcp) のフォークで、主にメンテナー個人が macOS で使うために保守しています。最も多くテストしているプラットフォームも macOS です。

## 目次

- [特徴](#特徴)
- [前提条件](#前提条件)
- [インストール](#インストール)
- [使い方](#使い方)
- [ツール](#ツール)
- [呼び出し時の仕様](#呼び出し時の仕様)
- [テスト](#テスト)
- [互換性](#互換性)
- [免責事項](#免責事項)
- [ライセンス](#ライセンス)

## 特徴

- **ネイティブ編集**：パーツ、パラメータ、キーフォーム、アートメッシュ、デフォーマ、グルー、アートパス、ブレンドシェイプ、物理演算、アニメーションシーンをエディタ自身の機能で編集します。どの編集もエディタの取り消しに対応します。
- **3 つのプラットフォーム**：Windows と macOS では、アダプターが起動中のエディタにアタッチします。Linux では、Wine 上のエディタの起動時にアダプターが読み込まれます。
- **レンダリングと評価**：オフスクリーンの PNG 描画、ポーズの一括描画、キーフォームの補間、物理演算のシミュレーションは独立したコピー上で実行され、ドキュメントのプレビューを変更しません。
- **ランタイム書き出し**：SDK 用モデル、テクスチャ、物理演算、モーション、表情を、モデルに保存された書き出し設定で書き出します。書き出し前の事前確認は、テクスチャアトラスに競合があると中断します。
- **ピクセル単位のアトラス検査**：アトラスの競合は、アートメッシュが実際にサンプリングするピクセルで判定します。矩形が透明な領域でだけ重なるマテリアルは問題になりません。
- **ランタイムモデルの比較**：MOC3 ファイルを直接読み、2 つの書き出し結果をオブジェクト単位で比較します（階層、キー、キーフォームの形状、描画順、マスク、サンプリングされるアトラスのピクセル）。
- **認証付きのローカルブリッジ**：ブリッジは `127.0.0.1` で待ち受け、ツールの引数を送る前に相互認証を行います。

## 前提条件

- Live2D Cubism Editor 5.3.03、5.3.04、5.3.05 のいずれか（別途インストール。macOS 27 では 5.3.05 が必要）
- Python ≥3.11
- JDK ≥17（アダプターは Java 17 向けにコンパイルされます）
- Linux のみ：Wine と、Wine プレフィックスにインストールした Windows 版エディタ

Python パッケージ（`requirements.txt` からインストール）：

- `mcp >=1.30,<2`
- `numpy >=2,<3`
- `pillow >=11,<13`

## インストール

### ソースからインストール

1. リポジトリをクローンし、環境を作成します。

   macOS と Linux：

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

2. サーバーを MCP クライアントに追加します。設定は [`mcp.example.json`](../mcp.example.json) にあります。プレースホルダーを置き換えてください。

   | プレースホルダー | 値 |
   | --- | --- |
   | `<REPO_DIR>` | クローンしたリポジトリ。Windows ではコマンドが `<REPO_DIR>/.venv/Scripts/python.exe` になります。 |
   | `<EDITOR_HOME>` | エディタのインストール先。Windows と Wine プレフィックスでは `app/lib/Live2D_Cubism.jar` を含むディレクトリ、macOS では `Live2D Cubism Editor 5.3.app` を含むディレクトリです。 |
   | `<MODEL_DIR>` | モデルファイルを置くディレクトリ。ツールが読み書きするファイルは、すべてこの中にある必要があります。 |

   `CUBISM53_EDITOR_HOME` を指定しない場合、エディタは Windows では `Program Files`、macOS では `/Applications` と `~/Applications`、Linux では Wine プレフィックスの `Program Files` から検出されます。

   `"alwaysLoad": false` は、Claude Code 2.1.287 以降に対して、このサーバーのツールをすべて遅延読み込みにするよう指定します。セッションの開始時にはツール名だけが読み込まれ、ツールの定義はタスクで必要になった時点で読み込まれます。クライアントがこの行を受け付けない場合は削除してください。

3. プラットフォームごとの手順：

   - **Linux**：エディタをアダプター付きで起動する必要があります。[Linux（Wine）](#linuxwine) を参照してください。
   - **Windows**：`launcher.py setup` が各クライアント用の設定を生成します。[Windows のセットアップ](#windows-のセットアップ) を参照してください。

アダプターは、サーバーの初回接続時にインストール済みのエディタに合わせてコンパイルされます。アダプターのソースやエディタが変わると、再度コンパイルされます。

### Windows ポータブル版

ポータブル版は、CPython、MCP の依存パッケージ、対応する全ビルド用のビルド済みアダプター、Attach モジュールを含む Java ランタイムを収めた ZIP です。セットアップと起動はオフラインで行えます。Windows x64 上で、公式の CPython 3.13.17 Windows x64 組み込み用 ZIP、Eclipse Temurin JDK 17.0.19+10、対応する全ビルドのエディタ、`portable/wheels-win-x64.txt` に記載されたハッシュ固定の wheel からビルドします。

```powershell
python -m pip download --require-hashes --no-deps --only-binary=:all: --platform win_amd64 --implementation cp --python-version 3.13 --abi cp313 -r portable/wheels-win-x64.txt -d wheelhouse
python portable/build.py --python-zip <PYTHON_EMBED_ZIP> --wheelhouse wheelhouse --editor-home <EDITOR_HOME_5_3_03> --editor-home <EDITOR_HOME_5_3_04> --editor-home <EDITOR_HOME_5_3_05> --output dist/Cubism53-Native-MCP-win-x64.zip
```

ZIP と SHA-256 ファイルが生成されます。同梱されるランタイムとそのライセンスは [`portable/THIRD_PARTY.md`](../portable/THIRD_PARTY.md) に記載されており、同じファイルがポータブル版のルートにも置かれます。ポータブル版を使うには、今後も使用するディレクトリに展開して `Setup.cmd` を実行します。オプションは [Windows のセットアップ](#windows-のセットアップ) の `launcher.py setup` と同じです。

## 使い方

Cubism Editor を起動し、クライアントから `cubism_native_connect` を呼び出します。`cubism_native_status` は開いている各ドキュメントの UID を返し、編集ツールはこの UID で対象を指定します。MCP クライアントとエディタは同じユーザーセッションで実行してください。

同じエディタプロセスに接続したクライアントは、開いているドキュメントとエディタの取り消し履歴を共有します。ブリッジが受け付ける JSON リクエストは 32 MiB までです。キャンバスプレビューを使うには、エディタで「外部アプリケーション連携」を有効にし、MCP セッションを接続したまま、各プレビューポートの初回使用時に **Cubism53 Native MCP** を承認します。同じ設定で同じプレビューポートを使う場合は、登録済みのトークンが再利用されます。

### 環境変数

| 環境変数 | 用途 |
| --- | --- |
| `CUBISM53_EDITOR_HOME` | Cubism Editor のインストール先。 |
| `CUBISM53_EDITOR_BUILD` | エディタの JAR のチェックサムが[互換性](#互換性)の表にない場合に、そのクラスがどの対応ビルド（`5.3.05` など）のものかを指定します。チェックサムが表にある場合は不要です。 |
| `CUBISM53_JDK_HOME` | アダプターのビルドとアタッチを行う JDK。省略時は `JAVA_HOME` と `PATH` を確認します。 |
| `CUBISM53_WORKSPACE` | ファイル操作の基準となる作業ディレクトリ。既定値はリポジトリです。 |
| `CUBISM53_BRIDGE_STATE` | ブリッジの状態とトークンを保存するディレクトリ。既定では `Cubism53MCP/source-state` 以下にソースディレクトリごとの保存先を使用します。その場所は `%LOCALAPPDATA%`（Windows）、`~/Library/Application Support`（macOS）、`$XDG_STATE_HOME`（Linux、既定値は `~/.local/state`）です。 |
| `CUBISM53_BRIDGE_PORT` | ネイティブブリッジのポート。既定値は `22055` です。 |
| `CUBISM53_EDITOR_PID` | 複数のエディタが起動している場合に指定する、対象エディタのプロセス ID。 |
| `CUBISM53_PORT` | キャンバスプレビュー用の外部アプリケーション連携ポート。既定値は `22033` です。 |
| `CUBISM53_ATTACH_DIR` | Attach の一時設定ディレクトリ。既定値は `CUBISM53_BRIDGE_STATE` の行にある各システムのユーザーディレクトリです。 |
| `CUBISM53_WINE` | Linux での Wine コマンド。既定値は `wine` です。 |
| `WINEPREFIX` | Linux でエディタをインストールした Wine プレフィックス。既定値は `~/.wine` です。 |

2 つのエディタを同時に操作するには、それぞれに異なるブリッジポートと状態保存ディレクトリを指定します。

### Linux（Wine）

Linux では、エディタは Wine 上で動く Windows 版で、サーバーはネイティブで動作します。アダプターはエディタの起動時に Java エージェントとして JVM に渡されるため、エディタは次のコマンドで起動します。

```bash
CUBISM53_EDITOR_HOME=<EDITOR_HOME> CUBISM53_WORKSPACE=<MODEL_DIR> .venv/bin/python -m bridge.wine
```

このコマンドはアダプターをビルドし、ブリッジの設定を書き出して、Wine 上で `CubismEditor5.exe` を実行します。両者は同じ状態保存ディレクトリを読むため、`CUBISM53_*` 変数にはクライアントのサーバー設定と同じ値を指定してください。作業ディレクトリは Wine プレフィックスからアクセスできる必要があり、パスは `winepath` で変換されます。その後は他のシステムと同様に `cubism_native_connect` を呼び出します。

### Windows のセットアップ

Windows では、`launcher.py setup` がエディタを検出し（起動中のプロセス、インストール情報、一般的なインストール先）、プロファイルを保存して、対応するクライアント用の設定を書き出します。

```powershell
.\.venv\Scripts\python.exe .\launcher.py setup --non-interactive --editor-home <EDITOR_HOME> --workspace <MODEL_DIR>
```

既定のプロファイルは `%LOCALAPPDATA%\Cubism53MCP\profiles\default\settings.json` に保存されます。`--profile` と `--bridge-port` で、別の作業ディレクトリやもう一方のエディタバージョン用に個別の設定を作成できます。両方のバージョンをインストールしている場合は、`--editor-home` でインストール先を選びます。ディレクトリを移動した場合は、セットアップを再実行して生成されるパスを更新します。

生成されたファイルはプロファイルの `client-configs` ディレクトリにあります。

| クライアント | 設定方法 |
| --- | --- |
| CC Switch | `cubism53-native-mcp` という stdio MCP サーバーを追加します。`cc-switch.json` のコマンドと引数を設定し、同期先のクライアントを選びます。 |
| Claude Code およびその他の stdio クライアント | `mcp.json` のサーバー設定をクライアントの設定に追加します。Claude Code はモデルプロジェクトの `.mcp.json` を読み込みます。 |
| Codex | 生成された `codex.ps1` を実行するか、CC Switch で同じサーバーを Codex に対して有効にします。 |
| DeepSeek Harness | `dsh.patch.yml` をローカルプロファイルへの追加設定として適用します。コマンドの例は `dsh web --patch <FILE>` です。デスクトップ版では、同じファイルの `insert` にある `@deepseek-ai/dsh-mcp-client` プラグイン設定を使用します。 |

`doctor` は、エディタのプロセスとビルド、作業ディレクトリ、Attach ランタイム、ポート、ブリッジプロトコル、アダプターのビルドを確認します。`doctor` を `stop` に置き換えると、起動中のブリッジを停止します。

```powershell
.\.venv\Scripts\python.exe .\launcher.py doctor --profile-file <PROFILE_FILE>
```

### トラブルシューティング

- `Unsupported Cubism editor JAR`：エディタの JAR のチェックサムが表にありません。`CUBISM53_EDITOR_HOME` に対応するインストール先を指定してください。JAR のクラスが対応ビルドのものである場合は、`CUBISM53_EDITOR_BUILD` を設定します。
- `Expected one running Cubism`：条件に合うエディタのプロセスが存在しないか、複数存在します。エディタを起動するか、`CUBISM53_EDITOR_PID` を設定します。
- `No bridge in a running editor`（Linux）：エディタがアダプターなしで起動されています。`python -m bridge.wine` で起動してください。
- ポートが使用中：同時に使う設定ごとに異なる `CUBISM53_BRIDGE_PORT` を指定します。
- ソースの更新後にブリッジやアダプターが一致しない：実行中のジョブが完了するまで待ち、ブリッジを停止するかエディタを再起動して、接続し直します。

## ツール

ツール名はすべて `cubism_native_` で始まります。

| ツール | 用途 |
| --- | --- |
| `connect` | 起動中の対応エディタを検出して接続します。 |
| `status`、`document` | ドキュメントのパス、UID、オブジェクト数、取り消し履歴の状態を取得します。 |
| `objects`、`object` | パーツ ID、パラメータ範囲、キーフォーム、UV、メッシュを取得します。絞り込みにも対応します。 |
| `import_png` | ピクセルからキャンバスへのアフィン変換を指定して、PNG をマテリアルとアートメッシュとして読み込みます。 |
| `export_mesh_texture` | アートメッシュの埋め込みマテリアルを可逆 PNG として書き出し、画像から元のメッシュへの変換を返します。 |
| `replace_mesh_texture` | 同じサイズの PNG でマテリアルの画像を差し替えます。そのマテリアルを共有するアートメッシュにも反映されます。 |
| `set_visibility`、`set_clipping` | 表示状態やクリッピングを変更します。取り消しに対応します。 |
| `create_blank_project` | 指定したキャンバスサイズで空のモデルを作成します。 |
| `open_project`、`save_as_new`、`close_saved` | CMO3 や CAN3 を開く、新しいファイルに保存する、保存済みドキュメントを閉じる、の各操作を行います。 |
| `create_warp`、`create_rotation` | ワープデフォーマや回転デフォーマを作成します。 |
| `reparent` | 既定のパラメータ値で形状を保ったまま親を変更し、操作後にプレビューのパラメータ値を復元します。 |
| `add_parameter_keys` | 既存の通常パラメータにキーフォームを追加します。 |
| `set_form_positions` | アートメッシュやワープデフォーマのキーフォーム内にある既存の頂点を移動します。 |
| `set_form_properties` | アートメッシュのキーフォームの描画順や不透明度、デフォーマのキーフォームの不透明度、回転デフォーマの角度・中心・拡大率を設定します。 |
| `set_mesh_topology` | エディタのメッシュ編集機能でトポロジーを再構築し、UV とキーフォームを再割り当てします。 |
| `auto_generate_mesh`、`auto_mesh_status` | メッシュを自動生成し、ジョブの状態や生成前後の頂点数・三角形数を取得します。 |
| `evaluate` | 独立したモデルインスタンスで補間とキャンバス座標を計算し、元のドキュメントのプレビュー値を保持します。 |
| `render_png` | 独立したパラメータのコピーを使い、オフスクリーンで透過 PNG を描画します。 |
| `release_renderers` | 指定したドキュメントのレンダリングキャッシュを解放します。 |
| `redraw_windows` | エディタのウィンドウを描き直します。画面ロック中に起動したエディタで、ロック解除後もウィンドウが灰色のままのときに使います。各ウィンドウは一瞬消えてから再表示されます。 |
| `undo`、`redo` | エディタのドキュメント操作を取り消す、またはやり直します。 |
| `create_parameter` | 通常パラメータをルートグループに作成します。取り消しに対応します。 |
| `update_parameter` | 通常パラメータの名前、説明、範囲、既定値を変更します。 |
| `move_parameter_keys`、`remove_parameter_keys` | オブジェクトとパラメータを指定し、キーフォームのキーを移動または削除します。 |
| `move_to_part`、`rename_object` | パーツツリー内でオブジェクトを移動・並べ替えたり、表示名を変更したりします。 |
| `set_blend_mode`、`set_part_offscreen` | アートメッシュやパーツのブレンドモード、パーツのオフスクリーン描画を設定します。 |
| `physics` | 物理演算グループ、入出力、粒子、正規化設定を取得します。 |
| `update_physics_group` | `physics` が返すリストのインデックスを使って、単一の物理演算グループを編集します。 |
| `import_physics3` | エディタのインポーターで物理演算 JSON を読み込みます。取り消しに対応します。 |
| `simulate_physics` | 独立したコピー上で Cubism の物理演算を実行し、フレームごとの出力を返します。 |
| `list_glues`、`create_glue` | グルーの頂点ペア・ウェイト・強度を調べるか、2 つのアートメッシュの頂点 UID ペアでグルーを作成します。 |
| `update_glue_weights`、`remove_glue_pairs`、`set_glue_intensity` | 頂点ペアのウェイトを変更する、ペアを解除する、キーフォームのグルー強度を設定する、の各操作を行います。 |
| `set_preview_parameters`、`clear_preview_parameters` | 公式のローカル WebSocket API を使い、モデルビューのパラメータを一時的に設定または解除します。 |
| `create_part`、`duplicate_objects` | パーツを作成するか、オブジェクトとその子孫を複製して GUID の対応表を返します。 |
| `create_parameter_group`、`move_parameter_to_group` | パラメータグループを作成するか、既存のパラメータをグループ間で移動します。 |
| `add_glue_pairs`、`suggest_glue_pairs` | 既存のグルーに頂点ペアを追加するか、キャンバス上の距離から対応候補と重複候補を調べます。 |
| `fit_warp_to_children` | Cubism 5.3 の機能を使用し、子オブジェクトを囲むようにワープデフォーマを拡張します。 |
| `import_psd`、`plan_psd_reimport`、`reimport_psd` | PSD からモデルを作成し、レイヤーの対応を事前確認して再読み込みします。 |
| `edit_texture_atlas` | テクスチャアトラスの確認、ページの追加やサイズ変更、マテリアルの自動配置や手動配置・回転を行います。 |
| `create_animation_scene`、`set_timeline_keys` | モデルをリンクしたシーンの作成・追加や、パラメータカーブへのキーの書き込みを行います。 |
| `edit_canvas_info` | キャンバスの寸法、ピクセル原点、PPU を取得・変更します。すべて省略すると取得のみ行います。寸法を変えても画像のピクセル座標は保持されます。 |
| `export_physics3`、`export_runtime_model`、`export_motion3` | 物理演算ファイル、SDK 用モデルとテクスチャ、単一トラックのモーションを書き出します。 |
| `compare_runtime_models` | 書き出した 2 つのランタイムモデルを、エディタを使わずにオブジェクト単位で比較します。 |
| `set_file_version` | 記録されたエディタバージョンを 5.3.03、5.3.04、5.3.05 のいずれかに変えた `.cmo3` のコピーを、エディタを使わずに書き出します。それ以外の内容は変わりません。 |
| `render_pose_set`、`job_status` | 名前付きポーズをまとめて描画し、レンダリング、メッシュ自動生成、PSD、SDK 書き出しのジョブ状態を確認します。 |
| `inspect_model_dependencies`、`edit_batch` | モデルの依存関係を調べ、複数の編集を事前検証して、1 回で取り消せる単位で適用します。 |
| `get_timeline_keys`、`remove_timeline_keys`、`sample_timeline_parameters` | CAN3 のパラメータカーブのキーを取得・削除するか、フレームごとの値を取得します。 |
| `edit_animation_tracks`、`edit_animation_events` | 既存のシーンにモデルトラックを追加し、トラックの移動やトリミング、シーンフレーム上のイベント編集を行います。 |
| `preflight_model_edit` | 通常パラメータのバインド追加、キーフォーム数、共有マテリアルへの影響を事前確認します。 |
| `edit_physics_groups` | 物理演算グループの追加・削除・並べ替えと、入出力の割り当て、重力、風、FPS の編集を行います。 |
| `edit_blend_shape` | 既存のブレンドシェイプパラメータを再利用し、対象の形状を編集したり、オブジェクトのバインドを解除したりします。 |
| `edit_art_path` | アートパスのブラシ、開閉状態、制御点、アートメッシュとのバインドを編集します。 |
| `list_preview_views`、`get_preview_parameters` | モデルビューの UID を一覧表示し、承認済みの公式 API でパラメータを取得します。 |
| `list_jobs` | 現在のブリッジセッションのジョブを、ドキュメント、種類、状態で絞り込んでページ単位で取得します。 |
| `preflight_runtime_export`、`export_runtime_package` | SDK との互換性を確認し、モデル、モーション、表情、物理演算をまとめて書き出します。 |
| `set_form_colors`、`replace_mesh_texture_resized` | キーフォームの乗算色やスクリーン色を変更するか、異なるサイズのテクスチャに差し替えます。 |
| `create_blend_shape` | 通常のアートメッシュのキーフォームを基に、ブレンドシェイプを作成します。 |
| `export_expression3` | パラメータ ID、合成方法、フェードイン・フェードアウト時間を指定して SDK 用の表情ファイルを書き出します。 |
| `edit_animation_scene`、`batch_edit_timeline` | シーンの FPS、長さ、ループ、フェードを設定するか、複数のパラメータカーブを 1 回で取り消せる単位で編集します。 |
| `edit_part_rendering` | パーツのオフスクリーン描画、クリッピング、マスク反転、描画順グループを設定します。 |
| `mirror_keyforms` | キャンバス上の基準位置を指定し、アートメッシュやワープデフォーマのキーフォームを対象のキーフォームに反転コピーします。 |
| `plan_delete_objects`、`delete_objects` | オブジェクト削除の影響を確認し、その結果に基づいて 1 回で取り消せる単位で削除します。 |
| `inspect_art_paths`、`create_art_path` | アートパス、ブラシ、点、バインドを確認するか、キャンバス座標を指定してアートパスを作成します。 |

## 呼び出し時の仕様

- 編集対象はドキュメント UID で指定します。別名保存と書き出しには、作業ディレクトリ内の新しいパスを指定します。取り消しの対象にはエディタ上の手動操作も含まれます。
- 一括レンダリングとランタイムパッケージの書き出しには `request_id` が必要です。`reimport_psd` と `export_runtime_model` で `execution=job` を指定する場合も同様です。進捗は `job_status` で確認できます。完了したジョブは直近 256 件まで、最長 24 時間保持されます。保持期間内に同じ引数とリクエスト ID を指定すると、既存のジョブが返ります。有効期限切れの記録は直近 4,096 件まで、最長 7 日間保持されます。ジョブの記録が期限切れになった場合は、ドキュメントや成果物を確認し、再実行が必要なジョブに新しい ID を指定してください。
- ジョブの状態確認には専用チャネルを使用します。通常のリクエストが混み合うと、再試行可能なビジーエラーが返る場合があります。処理開始後に同期編集がタイムアウトした場合は、ドキュメントや成果物の状態を確認してから再試行します。
- `export_runtime_model` と `export_runtime_package` は、モデルに保存されているエディタの書き出しダイアログの設定（非表示のパーツとアートメッシュ、テクスチャの縮尺、1 ユニットあたりのピクセル数、原点、5.3.05 では `.cdi3.json` にアートメッシュを含めるかどうか）で書き出します。モデルに設定が保存されていない場合は、ダイアログの既定値を使います。`export_hidden_parts` と `export_hidden_meshes` は同じ意味の 2 つのオプションを上書きし、結果には適用した設定と各段階の所要時間が含まれます。書き出し中はエディタがアトラスの全ページを合成し、その間ウィンドウは応答しません。アトラスのページが大きいモデルは `execution=job` で書き出してください。
- 書き出しを行うと、エディタの JVM はヒープを数 GB 広げます。JVM の既定の設定では、書き出しが終わってもこのヒープはシステムに返されません。アダプタは読み込まれたときに JVM の `MinHeapFreeRatio` を 10、`MaxHeapFreeRatio` を 30 に下げ（すでにそれより低い比率はそのままにします）、ランタイム書き出しが終わるたびに2 秒の間隔を空けてガベージコレクションを 2 回実行して、書き出しで使ったヒープをシステムに返します。この 2 つの比率は、エディタを終了するまで有効です。
- テクスチャアトラスの競合はピクセル単位で判定します。あるマテリアルの可視ピクセル（アルファ値が 255 段階で 8 以上）が、別のマテリアルをサンプリングする三角形の内側にある場合、両者は重なっています。可視ピクセルまたはサンプリングされるピクセルがページの外にある場合、そのマテリアルはページからはみ出しています。各競合にはピクセル数と範囲が含まれます。ランタイム書き出しの事前確認は競合があると中断します。`edit_texture_atlas` の `place` と `resize_page` では、`preflight=true` で適用前に競合を確認できます。非表示のアートメッシュだけがサンプリングするマテリアルには、アトラス上の配置は不要です。
- `compare_runtime_models` には作業ディレクトリ内の 2 つの `.model3.json`（または `.moc3`）を指定します。キャンバス、パラメータ、パーツ、デフォーマ、アートメッシュ、グルーを ID で対応付け、階層、キー、キーフォームの形状、不透明度、描画順、色、マスク、三角形を比較します。同じパラメータにバインドされていてキーが異なるオブジェクトは `keys_changed` に入り、共通のキーでキーフォームが一致するかどうかも示されます。`compare_textures=true` では、各アートメッシュの三角形の内側にあるアトラスのピクセルも比較し、アトラス上で移動したマテリアルにも対応します。片方だけにある空のパーツは `empty_only_in_old` と `empty_only_in_new` に入り、差分とは見なしません。書き出される空のパーツがエディタのビルドごとに異なるためです。`identical_except_changed_keys` が全体の結論です。同じ比較はシェルからも実行できます。コマンドは `python -m bridge.moc3 <OLD_MODEL3_JSON> <NEW_MODEL3_JSON> [--no-textures]` です。
- PSD の再読み込み前に `plan_psd_reimport` で競合を確認します。見つからないレイヤーに対応する既存のオブジェクトは保持されます。復帰したレイヤーが同じ PSD の履歴と一意に対応する場合は、元のマテリアルを更新します。競合を解消するには候補の `key` を `layer_map` に入れてもう一度事前確認します。履歴のキーは `ソースGUID:レイヤーキー` の形式です。新しいレイヤーとして作成する場合は、対応先に `new` を指定します。
- `edit_batch` では `mode=plan` で計画を作り、同じ編集内容と `plan_id` を送信して適用します。パーツの移動は指定した順番で検証されます。関連するドキュメントの状態が変わると計画は無効になります。
- エディタの SDK 書き出しではアートパスが省略されます。表示中のアートパスやクリッピングに使われるアートパスがあるモデルは、`export_runtime_package` で書き出しが中断されます。`export_runtime_model` では省略に関する警告が返ります。
- `preflight_runtime_export`、`export_runtime_model`、`export_runtime_package` では `target_version="5.0"` または `"5.3"` を指定できます（既定値は 5.3）。書き出した MOC3 の形式を検証し、`moc_version` として返します。5.0 を指定した場合、パーツのオフスクリーン描画や、通常・加算・乗算以外のブレンドモードを使うモデルは拒否されます。
- `simulate_physics(execution="job", compact=true)` と `job_status(compact=true)` は状態とフレーム数だけを返します。フレームの内容は `job_status` のページ指定で取得します。`batch_edit_timeline` と `remove_timeline_keys` で `compact=true` を指定すると、書き込んだキーや削除したキーだけが返ります。
- ポーズ比較では、マニフェストに記録された SHA-256 で比較元の PNG を検証し、結果を `baseline_sha256_verified` で返します。
- `objects` では `sections`、`part_guid`、`parameter_id`、`object_types` を指定できます。型には `CArtMeshSource` のように、ツールが返した名前を使います。`parameter_id` は通常パラメータやブレンドシェイプへの直接のバインドを対象とします。`object` では `form_guids` でキーフォームを絞り込み、`geometry=false` で頂点、トポロジー、UV を省略できます。
- `simulate_physics` は既定でフレームごとの出力を返します。`result_mode=summary` で出力の範囲を取得でき、`output_parameter_ids` で出力を絞り込めます。`execution=job` と `request_id` を指定すると、状態を非同期で確認できます。4K 以上のレンダリングはレンダリング枠を専有します。メモリが不足する場合は、描画用バッファを確保する前にエラーが返ります。
- 表情データの `Add` は加算、`Multiply` は乗算、`Overwrite` は絶対値での上書きです。ランタイムパッケージの事前確認と書き出しでは同じ添付ファイル検証が使われ、診断結果には対象ファイルとフィールドが含まれます。
- `edit_animation_scene` で FPS を変更しても、キーフレームの整数フレーム位置は保持されます。カーブ操作の `frame_space` の既定値は `track` です。`scene` を指定するとシーンフレームで読み書きできます。イベント操作にはシーンフレームを使用します。Motion3 では、エディタの書き出し機能を使ってトラックイベントを含めます。
- `document` は並行編集の検出に使う `revision` を返します。`undo`、`redo`、`edit_batch` の `expected_revision` に指定できます。`open_project` と `close_saved` は既定で直ちに応答します。完了を待つには `wait_seconds` を指定します。
- `objects(offset, limit)` で一覧をページ単位で取得できます。`evaluate(poses=...)` で複数のポーズをまとめて計算し、`status(lightweight=true)` でドキュメント UID を確認できます。物理演算の出力を新しい JSON に保存するには `trace_path`、結果をページ単位で取得するには `job_status(frame_offset=..., frame_limit=...)` を使います。
- メッシュのトポロジー変更と物理演算の読み込みでは `preflight=true` を使えます。自動メッシュ生成は、対象のグルーやアートパスのバインドを報告します。
- ミラー操作では `axis=x` が X 座標、`axis=y` が Y 座標を反転します。`vertex_indices` には反転先の頂点順に元の頂点インデックスを指定します。削除の事前確認では、削除対象に含まれていない子孫や削除後も残るオブジェクトからの参照がある場合に処理を中断します。`cascade` と `detach_references` で削除や参照解除の範囲を明示できます。残すアートパスの点のバインドは、先に `edit_art_path` で解除してください。新しいモデルにカスタムブラシがない場合は、`brush_guid` を省略して既定の線を使用できます。

## テスト

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Windows ではインタープリターが `.\.venv\Scripts\python.exe` になります。テストでは一時ローカルポートを使い、stdio のツール検出、構造化されたエラー、公式プレビュープロトコルによる再登録を確認します。比較機能のテストでは、合成した MOC3 ファイルを生成します。

実機のスモークテストでは、分離した空のエディタセッションを起動し、`CUBISM53_EDITOR_PID`、`CUBISM53_WORKSPACE`、`CUBISM53_BRIDGE_STATE`、専用の `CUBISM53_BRIDGE_PORT` を設定して、同じインタープリターで `tests/native_smoke.py` を実行します。一時生成した画像とモデルだけを扱います。Windows での 5.3.03 と 5.3.04 の回帰記録（ポータブル版のセットアップ、一括編集、PSD 再読み込み、グルー検索の性能）は [`VALIDATION.md`](../VALIDATION.md)（中国語）にあります。

ほかに 2 つの検査があります。

```bash
.venv/bin/python tests/live_model_check.py --model <CMO3> --baseline <MODEL3_JSON>
.venv/bin/python tests/symbol_check.py <SUPPORTED_LIB_DIR> <OTHER_LIB_DIR>
```

- `live_model_check.py` は、ドキュメントを開いていない起動中のエディタで実行します。モデルのコピーを開き、編集と取り消しを行い、別名で保存して書き出し、その結果を `<MODEL3_JSON>` と比較します。`<MODEL3_JSON>` は、同じファイルを別のビルドのエディタで書き出したものです。どちらのパスもワークスペースの外でかまいません。結果は `CUBISM53_WORKSPACE` 内の新しいフォルダーに保存されます。
- `symbol_check.py` はエディタを起動しません。アダプターが使うエディタのクラスのうち、2 つのビルドの間で名前や内容が変わったものを表示します。引数はどちらも `Live2D_Cubism.jar` があるフォルダーです。

## 互換性

対応するエディタのビルドは、`Live2D_Cubism.jar` の SHA-256 で識別します。チェックサムは Windows 版と macOS 版（Apple シリコン）で同じです。

| ビルド | `Live2D_Cubism.jar` の SHA-256 |
| --- | --- |
| 5.3.03 | `bd0a23b9f21a56271d31e6f7f5aed0202661c4fe12444469d093bcdeb4cbf166` |
| 5.3.04 | `c9bb3e9960bf49908a531b7010421c393a8dd5f9376745eb6fdb273f41a1cf5d` |
| 5.3.05 | `8017d699d5fb77c5c6716bbb91c5c1d6945407416ca486ea6cf5f0a07056834b` |

より新しいビルドで保存したファイルを開くと、エディタは警告を表示します。`open_project` で開く場合も同じで、エディタのウィンドウで確認してからファイルが開きます。古いビルドを使う人に `.cmo3` を渡すときは、`set_file_version` でコピーを作成してください。そのビルドは警告なしでコピーを開きます。そのビルドで読めない内容がファイルにあると、呼び出しは失敗します。読み飛ばされ、保存し直すと失われる設定は `ignored_by_target` に示されます。`.can3` ファイルには対応していません。

テスト環境：

- macOS 27.2.1（Apple M5 Max）
  - Live2D Cubism Editor 5.3.05 macOS 版
  - OpenJDK 25.0.5.1、Python 3.13.18、`mcp` 1.30.0
- macOS 15.7.9（Apple M4）
  - Live2D Cubism Editor 5.3.03 macOS 版（`CUBISM53_EDITOR_BUILD=5.3.03` を設定）
  - OpenJDK 25.0.5.1、Python 3.13.18、`mcp` 1.30.0
- Ubuntu 24.04.4 LTS
  - Wine 11.0（winehq-stable）
  - Live2D Cubism Editor 5.3.03 Windows 版、OpenJDK 17
- Windows x64
  - Live2D Cubism Editor 5.3.03 と 5.3.04（[`VALIDATION.md`](../VALIDATION.md) を参照）

## 免責事項

This project is not affiliated with, endorsed by, or sponsored by Live2D Inc. "Live2D" and "Live2D Cubism" are trademarks of Live2D Inc. and are referenced here solely for descriptive purposes.

## ライセンス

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
