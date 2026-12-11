"""Replay real commands through the supplied console, not through a mock."""
import json, os, pathlib, subprocess, time
from build import BASE, tool

COMMANDS = [
    'create -names n0',
    'create -names n1_n2_n3_n4 -bootstraps n0',
    'wait -millis 36000',
    'show',
    'refs -node n0',
    'successors -node n0',
    'insert -node n0 -key book:7 -value distributed',
    'retrieve -node n3 -key book:7',
    'entries',
    'remove -node n2 -key book:7 -value distributed',
    'retrieve -node n1 -key book:7',
    'shutdown -names n2',
    'wait -millis 24000',
    'show',
    'crash -names n4',
    'wait -millis 24000',
    'refs -node n0',
    'shutdown -all',
    'exit',
]
if __name__ == '__main__':
    out=BASE/'results/console-original';out.mkdir(parents=True,exist_ok=True)
    (out/'commands.txt').write_text('\n'.join(COMMANDS)+'\n',encoding='utf-8')
    cp=os.pathsep.join([str(BASE/'dist/openchord-original.jar'),str(BASE/'openchord/lib/log4j.jar')])
    cmd=[tool('java'),'-XX:-UsePerfData','--add-opens=java.base/java.util.concurrent=ALL-UNNAMED','-cp',cp,'de.uniba.wiai.lspi.chord.service.impl.BConsoleReplay'] + COMMANDS
    # Main supports an array of commands. The wrapper avoids the old console's EOF loop.
    with (out/'console.log').open('wb') as output:
        result=subprocess.run(cmd,stdout=output,stderr=subprocess.STDOUT,cwd=BASE,timeout=130)
    print('Console exit:',result.returncode,flush=True)
    text=(out/'console.log').read_text(errors='replace')
    errors=[line for line in text.splitlines() if 'Exception' in line or 'Could not' in line or 'Unknown command' in line]
    # ConsoleThread redirects global System.out; acceptance uses its real command output.
    expected=["Value 'distributed' with key 'book:7' inserted successfully", "Values retrieved from node 'n3'",
              "Value 'distributed' with key 'book:7' removed successfully",'oclocal://n2/ left.',
              'oclocal://n4/ crashed.','Bye, bye!']
    passed=result.returncode==0 and not errors and all(marker in text for marker in expected)
    result_json={'passed':passed,'exit_code':result.returncode,'potential_errors':errors,'commands':COMMANDS}
    (out/'result.json').write_text(json.dumps(result_json,indent=2),encoding='utf-8')
    print('Potential errors:',errors,flush=True)
    raise SystemExit(0 if passed else 1)
