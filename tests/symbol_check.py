# SPDX-FileCopyrightText: 2026 Tianyu (Sky) Lu
# SPDX-License-Identifier: MIT AND Apache-2.0
"""Compare the editor classes the adapter uses between a supported editor build and another one.

Reads the class files of both builds and starts no editor. Each argument is the folder of an installation that holds
Live2D_Cubism.jar. Obfuscated classes keep their original name in the Kotlin metadata, which tells where each one went.
"""
import argparse
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bridge.build import adapter_sources, jdk_bin
from bridge.editor_versions import BUILDS, BY_HASH, file_digest
from bridge.settings import executable

MODEL = 'com/live2d/cubism/doc/model/'
MESH_EDITOR = 'com/live2d/cubism/view/context/action/action_meshEditor/p'
# Members found by name while the adapter runs, as 5.3.03 names them. The compiler checks all the others.
REFLECTED = f'''
com/live2d/cubism/doc/gameData/importer/CPhysicsJsonLoader a (L{MODEL}CModelSource;Lcom/live2d/cubism/doc/gameData/importer/CPhysicsJsonLoader$PhysicsJson;)Z
com/live2d/util/j/a b Lcom/live2d/util/j/a$a;
com/live2d/util/j/a$a a ()Lcom/live2d/util/j/a;
{MESH_EDITOR} a (L{MODEL}drawable/artMesh/CArtMeshSource;Lcom/live2d/graphics3d/editableMesh/GEditableMesh2;Ljava/util/Map;Lcom/live2d/doc/selection/d;Lcom/live2d/util/j/a;)V
com/live2d/graphics/CWritableImage copyAs$default (Lcom/live2d/graphics/CWritableImage;Lcom/live2d/graphics/n;ZILjava/lang/Object;)Lcom/live2d/graphics/CWritableImage;
{MODEL}V <init> (L{MODEL}CModel;IILcom/live2d/type/CColor;)V
com/live2d/cubism/doc/animation/paramCtrl/b b Ljava/util/Map;
com/live2d/cubism/process/psd/CEPsdImport_Import$a a Lcom/live2d/cubism/process/psd/CEPsdImport_Import$a;
{MODEL}texture/LayeredImageWrapper setReplaced (Z)V
com/live2d/cubism/view/b/a a Lcom/live2d/cubism/view/b/a;
com/live2d/cubism/view/b/a a (L{MODEL}CModelSource;Ljava/lang/String;)Z
com/live2d/cubism/view/b/a a (IZ)Z
com/live2d/cubism/view/b/a l ()Z
com/live2d/cubism/doc/modeling/b <init> (Lcom/live2d/cubism/doc/modeling/CModelingDocument;Ljava/io/File;Z)V
com/live2d/cubism/doc/gameData/a/a a (L{MODEL}CModelSource;Lcom/live2d/cubism/doc/gameData/physics/CPhysicsSettingsSourceSet;)Ljava/lang/String;
com/live2d/cubism/doc/modeling/editor/Editor_Texture$a a (L{MODEL}texture/textureAtlas/CTextureAtlas;L{MODEL}CModelSource;IILjava/util/List;)V
{MODEL}exporter/b$b a L{MODEL}exporter/b$b;
{MODEL}exporter/b$a a (Ljava/lang/String;L{MODEL}CModelSource;L{MODEL}exporter/dD;L{MODEL}exporter/CModelJsonFormat;IZZZZZZZL{MODEL}exporter/b$b;)Ljava/util/List;
'''
PATH = re.compile(r'(?:[\w$]+/)+[\w$]+')


def javap(classpath, names):
    """What javap tells about each class: its original name, and the code of each member by name and descriptor."""
    output = subprocess.run([str(jdk_bin() / executable('javap')), '-v', '-p', '-cp', str(classpath),
                             *(name.replace('/', '.') for name in names)], stdout=subprocess.PIPE, text=True, encoding='utf8').stdout
    classes = {}
    for text in output.split('\nClassfile ' if output.startswith('Classfile ') else 'Classfile '):
        found = re.search(r'^  this_class: #\d+ +// "?([^"\s]+)', text, re.M)
        if not found:
            continue
        original = re.search(r'\bd2=\["L([^;"]+);', text)
        members = {}
        for declaration, descriptor, body in re.findall(
                r'^  (\S[^\n]*);\n    descriptor: (\S+)\n(.*?)(?=^$|^\}|\Z)', text, re.M | re.S):
            if declaration == 'static {}':
                continue
            name = re.search(r'([\w.$-]+)(?:\(.*|$)', declaration.split(' = ')[0].split(' throws ')[0])[1]
            name = '<init>' if name.replace('.', '/') == found[1] else name
            members[name, descriptor] = '\n'.join(re.findall(r'^ +\d+: ([a-z].*)', body.split('LineNumberTable')[0], re.M))
        classes[found[1]] = {'original': original and original[1], 'members': members,
                             'names': {name.replace('.', '/') for name in re.findall(r'(?:[\w$]+[/.])+[\w$]+', text)},
                             'uses': set(re.findall(r'= \w*(?:Method|Field)ref +\S+ +// ([^.\s]+)\."?([\w$<>]+)"?:(\S+)', text))}
    return classes


def moved_to(jar, name, original):
    """The class of the same package that has this original name."""
    package = name.rpartition('/')[0]
    with ZipFile(jar) as archive:
        candidates = [entry[:-6] for entry in archive.namelist() if entry.rpartition('/')[0] == package
                      and entry.endswith('.class') and f'L{original};'.encode() in archive.read(entry)]
    return next((found for found, details in javap(jar, candidates).items() if details['original'] == original), None) \
        if candidates else None


def plain(code):
    """Code without constant numbers and obfuscated names, which change from build to build."""
    code = PATH.sub(lambda path: '*' if any(len(part) < 3 for part in re.split(r'[/$]', path[0])[-2:]) else path[0], code)
    return re.sub(r'#\d+|\.[a-zA-Z]{1,2}(?=:)| +', ' ', code)


def compile_adapter(build, library, folder):
    sources = Path(folder, 'src')
    sources.mkdir(parents=True)
    for name, text in adapter_sources(build)[0].items():
        (sources / name).write_text(text, encoding='utf8')
    subprocess.run([str(jdk_bin() / executable('javac')), '-nowarn', '--release', '17', '-encoding', 'UTF-8', '-cp',
                    str(library / '*'), '-d', str(Path(folder, 'classes')), *map(str, sources.glob('*.java'))], check=True)
    return Path(folder, 'classes')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('supported', type=Path, help='library folder of a build that the adapter supports')
    parser.add_argument('other', type=Path, help='library folder of the build to check')
    options = parser.parse_args()
    old_jar, new_jar = (folder / 'Live2D_Cubism.jar' for folder in (options.supported, options.other))
    old_build, new_build = (BY_HASH.get(file_digest(jar)) for jar in (old_jar, new_jar))
    if old_build is None:
        raise SystemExit(f'{old_jar} is not a supported build')
    problems = []
    with TemporaryDirectory() as directory:
        compiled = compile_adapter(old_build, options.supported, Path(directory, 'old'))
        adapter = javap(compiled, [path.relative_to(compiled).as_posix()[:-6] for path in compiled.rglob('*.class')])
        if new_build is not None:
            compile_adapter(new_build, options.other, Path(directory, 'new'))
    listed = {getattr(BUILDS[0], field).replace('.', '/'): getattr(old_build, field).replace('.', '/')
              for field in ('evaluation_options', 'mesh_editor', 'model_exporter', 'export_result')}
    reflected = {tuple(PATH.sub(lambda path: listed.get(path[0].removeprefix('L'), path[0]) if path[0] in listed
                                else 'L' + listed[path[0][1:]] if path[0][1:] in listed else path[0], line).split())
                 for line in REFLECTED.strip().splitlines()}
    with ZipFile(old_jar) as archive:
        present = {entry[:-6] for entry in archive.namelist() if entry.endswith('.class')}
    names = {name for details in adapter.values() for name in details['names']} | {item[0] for item in reflected}
    names |= {name[1:] for name in names if name.startswith('L')}
    old = javap(old_jar, sorted(names & present))
    new = javap(new_jar, sorted(old))
    moved = {}
    for name, details in old.items():
        original = details['original']
        if name in new and new[name]['original'] == original:
            if original is None and any(len(part) < 3 for part in re.split(r'[/$]', name)[-2:]):
                if plain(str(details['members'])) != plain(str(new[name]['members'])):
                    problems.append(f'{name}: no original name, and its code differs')
            continue
        moved[name] = original and moved_to(new_jar, name, original)
        print(f'{"moved" if moved[name] else "GONE"}: {name} ({original}) -> {moved[name]}')
        if not moved[name]:
            problems.append(f'{name} has no counterpart')
    new |= javap(new_jar, sorted(filter(None, moved.values()))) if any(moved.values()) else {}
    if new_build is None and moved:
        problems.append('the build is not listed in bridge/editor_versions.py')

    def renamed(descriptor):
        return re.sub(r'L([^;]+);', lambda path: f'L{moved.get(path[1]) or path[1]};', descriptor)

    checked = 0
    for owner, name, descriptor in sorted(reflected | {use for details in adapter.values() for use in details['uses']}):
        if owner not in old or (name, descriptor) not in old[owner]['members']:
            if (owner, name, descriptor) in reflected:
                problems.append(f'{owner}.{name}{descriptor} is not in {old_build.version}')
            continue  # inherited: the compiler has found it
        members = new.get(moved.get(owner) or owner, {'members': {}})['members']
        # The adapter calls the package builder with the flags it has: seven before 5.3.05, eight from it on.
        counterpart = members.get((name, renamed(descriptor)),
                                  members.get((name, renamed(descriptor).replace('IZZZZZZZL', 'IZZZZZZZZL'))))
        checked += 1
        if counterpart is None and new_build is not None and (owner, name, descriptor) not in reflected:
            print(f'has another type, with which the adapter compiles: {owner}.{name}{descriptor}')
        elif counterpart is None:
            problems.append(f'{owner}.{name}{descriptor} is gone or has other parameters')
        elif plain(counterpart) != plain(old[owner]['members'][name, descriptor]):
            print(f'read its code, which differs: {owner}.{name}{descriptor}')
    print(f'{len(old)} classes and {checked} members compared, {len(problems)} problems', *problems, sep='\n')
    raise SystemExit(bool(problems))


if __name__ == '__main__':
    main()
