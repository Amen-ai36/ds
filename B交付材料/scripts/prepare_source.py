"""Record supplied sources and apply only member B's three parameter hooks."""
from pathlib import Path
import hashlib, json, difflib, argparse

BASE = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--source', required=True, help='Path to the supplied OpenChord reference directory')
SOURCE = Path(parser.parse_args().source).resolve()
relative = Path('src/de/uniba/wiai/lspi/chord/service/impl/ChordImpl.java')
original = (SOURCE / relative).read_bytes()
(BASE / 'baseline').mkdir(exist_ok=True)
(BASE / 'baseline/ChordImpl.java').write_bytes(original)
text = original.decode('utf-8')
for suffix in ['StabilizeTask.interval', 'CheckPredecessorTask.interval']:
    old = 'Integer\n\t\t\t.parseInt(System\n\t\t\t\t\t.getProperty("de.uniba.wiai.lspi.chord.service.impl.ChordImpl.' + suffix + '"))'
    # Text mode handles the supplied CRLF files consistently.
    text = text.replace('\r\n', '\n')
    if old not in text:
        raise RuntimeError('Expected parameter expression missing: ' + suffix)
    text = text.replace(old, 'BParameters.value("' + suffix + '")', 1)
start = text.index('\tprivate static final int NUMBER_OF_SUCCESSORS =')
end = text.index(';', start) + 1
text = text[:start] + '\tprivate static final int NUMBER_OF_SUCCESSORS = Math.max(1, BParameters.value("successors"));' + text[end:]
(BASE / 'openchord' / relative).write_bytes(text.replace('\n', '\r\n').encode('utf-8'))
diff = ''.join(difflib.unified_diff(original.decode().replace('\r\n','\n').splitlines(True), text.splitlines(True), fromfile='original/ChordImpl.java', tofile='B/ChordImpl.java'))
(BASE / 'baseline/parameter-changes.patch').write_text(diff, encoding='utf-8')
manifest = {p.relative_to(SOURCE).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (SOURCE / 'src').rglob('*.java')}
(BASE / 'baseline/original-source-sha256.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
print('Recorded', len(manifest), 'supplied Java files; applied three isolated parameter hooks.')
