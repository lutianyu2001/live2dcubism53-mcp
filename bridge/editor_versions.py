# SPDX-FileCopyrightText: Copyright (c) 2026 OranImp
# SPDX-FileCopyrightText: 2026 Tianyu (Sky) Lu
# SPDX-License-Identifier: MIT AND Apache-2.0
# Modified by Tianyu (Sky) Lu in 2026: locate the editor JAR per platform and accept an unlisted JAR as a declared build
"""Exact editor builds and their version-specific Java symbols."""
from __future__ import annotations

from dataclasses import dataclass, replace
import hashlib
import os
from pathlib import Path

from .settings import editor_jar


@dataclass(frozen=True)
class EditorBuild:
    # file_version is the number a project file records as the build that saved it. added_settings are the values
    # this build saves in a model file and earlier ones skip when they read it; no build adds a saved class.
    version: str
    sha256: str
    evaluation_options: str
    mesh_editor: str
    model_exporter: str
    export_result: str
    file_version: int
    added_settings: tuple[str, ...] = ()

    def adapt_source(self, name: str, text: str) -> str:
        # The sources name the classes of 5.3.03.
        if name == 'NativeBridge.java':
            return text.replace('com.live2d.cubism.doc.model.ax', self.evaluation_options).replace(
                'com.live2d.cubism.view.context.action.action_meshEditor.p.', self.mesh_editor + '.')
        if name == 'NativeBridgeAssets.java':
            return text.replace('com.live2d.cubism.doc.model.exporter.w(', self.model_exporter + '(').replace(
                'com.live2d.cubism.doc.model.exporter.dD.class', self.export_result + '.class')
        return text


BUILDS = (
    EditorBuild('5.3.03', 'bd0a23b9f21a56271d31e6f7f5aed0202661c4fe12444469d093bcdeb4cbf166',
                'com.live2d.cubism.doc.model.ax', 'com.live2d.cubism.view.context.action.action_meshEditor.p',
                'com.live2d.cubism.doc.model.exporter.w', 'com.live2d.cubism.doc.model.exporter.dD', 503030001),
    EditorBuild('5.3.04', 'c9bb3e9960bf49908a531b7010421c393a8dd5f9376745eb6fdb273f41a1cf5d',
                'com.live2d.cubism.doc.model.az', 'com.live2d.cubism.view.context.action.action_meshEditor.r',
                'com.live2d.cubism.doc.model.exporter.w', 'com.live2d.cubism.doc.model.exporter.dD', 503040001),
    EditorBuild('5.3.05', '8017d699d5fb77c5c6716bbb91c5c1d6945407416ca486ea6cf5f0a07056834b',
                'com.live2d.cubism.doc.model.az', 'com.live2d.cubism.view.context.action.action_meshEditor.r',
                'com.live2d.cubism.doc.model.exporter.x', 'com.live2d.cubism.doc.model.exporter.dE', 503050001,
                ('exportArtMeshNameOnDisplayInfo',)),
)
# The class versions a project file can list, with the highest one the builds above read, the same in all of them.
CLASS_VERSIONS = {
    'ACDeformerOriginalShape': 1, 'BrushExportData': 1, 'CAnimation': 4, 'CArtMeshSource': 5, 'CArtPathBrush': 1,
    'CArtPathBrush_TextureInput': 1, 'CArtPathDefaultBrushSetting': 1, 'CArtPathForm': 1, 'CArtPathPoint': 1,
    'CArtPathPointToArtMeshExtension_BindingData_version': 1, 'CArtPathPointToArtMeshExtension_version': 1,
    'CArtPathSource': 1, 'CBezierCtrlPt': 2, 'CFloatColor': 1, 'CGuide_Modeling': 1, 'CLabelColor': 0,
    'CModelImage': 3, 'CModelSource': 15, 'CMvEffect_VisualDefault': 1, 'CMvMovieInfo': 3, 'CMvParameter_Group': 1,
    'com.live2d.cubism.doc.model.texture.textureAtlas.ModelImageEntry': 2, 'CParameterGroup': 4, 'CPartForm': 2,
    'CPartSource': 2, 'CRotationDeformerForm': 1, 'CSceneSource': 3, 'CSplineCurvePoint': 1, 'FixWidthData': 1,
    'FramePosAndForm': 1, 'KeyformGridSource': 1, 'KeyFormMorphTarget': 2, 'RotationDeformerOriginalShape': 1,
    'SelectedAttrRowInfo': 4, 'SerializeFormatVersion': 2, 'SpriteData': 1, 'TextureUvData': 1,
    'WarpDeformerOriginalShape': 1,
}
BY_HASH = {build.sha256: build for build in BUILDS}
SUPPORTED_VERSIONS = ', '.join(build.version for build in BUILDS)


def file_digest(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify_editor(home: Path) -> EditorBuild:
    digest = file_digest(editor_jar(home))
    if digest in BY_HASH:
        return BY_HASH[digest]
    # A JAR whose checksum is not listed is used only when the user names the build whose symbols it has.
    declared = os.environ.get('CUBISM53_EDITOR_BUILD')
    for build in BUILDS:
        if build.version == declared:
            return replace(build, sha256=digest)
    raise RuntimeError(f'Unsupported Cubism editor JAR: {digest}. Supported builds: {SUPPORTED_VERSIONS}. '
                       'Set CUBISM53_EDITOR_BUILD to one of them if this JAR has that build\'s classes.')
