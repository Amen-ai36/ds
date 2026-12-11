"""Offline build: Python 3 + JDK 17+, no Ant or Internet required."""
import argparse, os, pathlib, shutil, subprocess, json

BASE = pathlib.Path(__file__).resolve().parents[1]
def jdk():
    candidates = []
    if os.environ.get('JAVA_HOME'): candidates.append(pathlib.Path(os.environ['JAVA_HOME']) / 'bin')
    candidates += [pathlib.Path.home() / '.jdks/ms-17.0.17/bin']
    candidates += sorted((pathlib.Path.home() / '.jdks').glob('*/bin'))
    on_path = shutil.which('javac')
    if on_path: candidates.append(pathlib.Path(on_path).resolve().parent)
    for p in candidates:
        if (p / ('javac.exe' if os.name == 'nt' else 'javac')).exists(): return p
    raise SystemExit('Set JAVA_HOME to a complete JDK installation.')

def tool(name): return str(jdk() / (name + ('.exe' if os.name == 'nt' else '')))
def build(version, candidate=None):
    target = BASE / 'build' / version
    target.mkdir(parents=True, exist_ok=True)
    # Delete only this builder's resolved intermediate paths, never caller source directories.
    for name in ['src','classes']:
        intermediate=target/name
        if not intermediate.resolve().is_relative_to((BASE/'build').resolve()):
            raise RuntimeError('Build intermediate escaped the build directory')
        if intermediate.exists(): shutil.rmtree(intermediate)
    # Fresh source copy: the baseline replaces the sole changed upstream file and excludes BParameters.
    source = target / 'src'
    shutil.copytree(pathlib.Path(candidate).resolve() if candidate else BASE / 'openchord/src', source, dirs_exist_ok=True)
    if version == 'original':
        impl = source / 'de/uniba/wiai/lspi/chord/service/impl'
        shutil.copy2(BASE / 'baseline/ChordImpl.java', impl / 'ChordImpl.java')
        (impl / 'BParameters.java').unlink(missing_ok=True)
    classes = target / 'classes'; classes.mkdir(exist_ok=True)
    sources = sorted(source.rglob('*.java')) + sorted((BASE / 'experiments').rglob('*.java'))
    # Upstream comments contain Latin-1 German characters; preserve original source bytes.
    args = ['-encoding', 'ISO-8859-1', '--release', '8', '-cp', 'openchord/lib/log4j.jar', '-d', classes.relative_to(BASE).as_posix()]
    args += [p.relative_to(BASE).as_posix() for p in sources]
    # Argument file avoids Windows' command-line length limit and quotes paths containing spaces.
    argfile = target / 'javac.args'
    argfile.write_text('\n'.join('"' + a.replace('\\', '/') + '"' for a in args), encoding='utf-8')
    result = subprocess.run([tool('javac'), '-J-XX:-UsePerfData', '@' + argfile.relative_to(BASE).as_posix()], cwd=BASE, capture_output=True, timeout=90)
    (target / 'build.log').write_bytes(result.stdout + result.stderr)
    (BASE/'results').mkdir(exist_ok=True)
    output=result.stdout+result.stderr
    try:readable=output.decode('utf-8')
    except UnicodeDecodeError:readable=output.decode('gb18030',errors='replace')
    (BASE/'results'/('build-'+version+'.log')).write_text(readable,encoding='utf-8')
    if result.returncode: raise SystemExit((result.stdout + result.stderr).decode(errors='replace'))
    for f in (BASE / 'openchord/config').glob('*.properties'): shutil.copy2(f, classes / f.name)
    jar = BASE / 'dist' / ('openchord-' + version + '.jar'); jar.parent.mkdir(exist_ok=True)
    subprocess.run([tool('jar'), '--create', '--file', str(jar), '--main-class', 'de.uniba.wiai.lspi.chord.console.Main', '-C', str(classes), '.'], check=True, timeout=60)
    print(version, 'compiled:', len(sources), 'Java files ->', jar.name, flush=True)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--version', choices=['original','b','both','integrated'], default='both')
    parser.add_argument('--source-dir', help='Merged B+C src directory, required for --version integrated')
    args = parser.parse_args()
    if args.version == 'integrated' and not args.source_dir: parser.error('--version integrated requires --source-dir')
    for version in (['original','b'] if args.version == 'both' else [args.version]): build(version,args.source_dir)
    env = subprocess.run([tool('java'), '-XX:-UsePerfData', '-version'],capture_output=True,timeout=20)
    environment=json.dumps({'java':tool('java'),'javac':tool('javac'),'java_version':env.stderr.decode(errors='replace'),'platform':__import__('platform').platform()},ensure_ascii=False,indent=2)
    (BASE / 'build/environment.json').write_text(environment,encoding='utf-8')
    (BASE / 'results/environment.json').write_text(environment,encoding='utf-8')
