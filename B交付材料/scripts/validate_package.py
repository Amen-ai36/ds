"""Check baseline integrity, real experiment receipts and packaged parameter values."""
import hashlib,json,os,pathlib,subprocess,zipfile
from build import BASE,tool

def require(ok,message):
    print(('PASS ' if ok else 'FAIL ')+message,flush=True)
    if not ok:raise SystemExit(1)

if __name__=='__main__':
    manifest=json.loads((BASE/'baseline/original-source-sha256.json').read_text())
    for rel,digest in manifest.items():
        file=BASE/'baseline/ChordImpl.java' if rel.endswith('/ChordImpl.java') else BASE/'openchord'/rel
        require(hashlib.sha256(file.read_bytes()).hexdigest()==digest,'original bytes: '+rel)
    records=json.loads((BASE/'results/summary.json').read_text(encoding='utf-8'))
    require(len(records)==13 and all(r['passed'] for r in records),'13 required runs passed')
    for path in ['results/console-original/result.json','results/basic-baseline-1/result.json']:
        require(json.loads((BASE/path).read_text(encoding='utf-8'))['passed'],path)
    for version in ['original','b']:
        with zipfile.ZipFile(BASE/'dist'/('openchord-'+version+'.jar')) as archive:
            require(archive.testzip() is None,version+' jar CRC')
            require('chord.properties' in archive.namelist(),version+' embedded config')
    temp=BASE/'build/BArtifactSmoke.java';temp.parent.mkdir(exist_ok=True)
    temp.write_text('''import java.lang.reflect.*;
public class BArtifactSmoke {
 public static void main(String[] a) throws Exception {
  System.getProperties().load(ClassLoader.getSystemResourceAsStream("chord.properties"));
  Class<?> c=Class.forName("de.uniba.wiai.lspi.chord.service.impl.ChordImpl");
  String[] names={"STABILIZE_TASK_INTERVAL","CHECK_PREDECESSOR_TASK_INTERVAL","NUMBER_OF_SUCCESSORS"};
  for(int i=0;i<names.length;i++) {Field f=c.getDeclaredField(names[i]); f.setAccessible(true);
   int actual=f.getInt(null); if(actual!=Integer.parseInt(a[i])) throw new AssertionError(names[i]+"="+actual);
   System.out.println(names[i]+"="+actual); }
 }
}''',encoding='ascii')
    checks=[('original','baseline',[12,12,2]),('b','baseline',[12,12,2]),('b','stabilize-fast',[3,12,2]),('b','predecessor-fast',[12,3,2]),('b','successors-3',[12,12,3])]
    for version,profile,expected in checks:
        cp=os.pathsep.join([str(BASE/'dist'/('openchord-'+version+'.jar')),str(BASE/'openchord/lib/log4j.jar')])
        cmd=[tool('java'),'-XX:-UsePerfData','-Dlab.b.profile='+profile,'--class-path',cp,str(temp)]+[str(v) for v in expected]
        result=subprocess.run(cmd,capture_output=True,timeout=25)
        require(result.returncode==0,'packaged parameters: '+version+'/'+profile)
        if result.returncode:print(result.stderr.decode(errors='replace'))
    print('PACKAGE_VALIDATION_PASS',flush=True)
