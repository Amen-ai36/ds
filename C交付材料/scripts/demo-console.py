"""Drive the two real interactive OpenChord consoles, one prompt at a time."""

import argparse
import os
import subprocess
from contextlib import ExitStack
from pathlib import Path

from run import LOG4J, MAIN, ROOT, await_network_log, tool


def stop(process):
    if process.poll() is None:
        process.kill()
    process.wait(timeout=5)
    process.stdin.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jar-dir", type=Path, default=ROOT / "build/recheck-dist")
    parser.add_argument("--output", type=Path, default=ROOT / "build/recheck")
    parser.add_argument("--capture", type=Path, help="Snapshot both live consoles using Windows PowerShell 7")
    args = parser.parse_args()
    commands = (ROOT / "experiments/console-commands.txt").read_text(encoding="utf-8").splitlines()
    args.output.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        consoles = {}
        for variant in ("original", "c"):
            jar = (args.jar_dir / f"openchord-{variant}.jar").resolve()
            if not jar.is_file():
                parser.error(f"Missing {jar}. First run run.py --suite local --jar-dir build/recheck-dist")
            log = (args.output / f"{variant}-console.log").resolve()
            command = [tool("java"), "-XX:-UsePerfData", "-Dfile.encoding=UTF-8",
                       "-Dopenchord.lookup.trace=true", "-cp", os.pathsep.join(map(str, (jar, LOG4J))), MAIN]
            with log.open("wb") as stream:
                process = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.PIPE, stdout=stream,
                                           stderr=subprocess.STDOUT)
            stack.callback(stop, process)
            consoles[variant] = process, log
            await_network_log(process, log, "oc > ")

        for command in commands + ["y"]:
            print(f"\n> {command}", flush=True)
            offsets = {}
            for variant, (process, log) in consoles.items():
                offsets[variant] = log.stat().st_size
                process.stdin.write((command + "\n").encode("utf-8"))
                process.stdin.flush()
            for variant, (process, log) in consoles.items():
                if command == "y":
                    if process.wait(timeout=10) != 0:
                        raise RuntimeError(f"Console did not exit cleanly. See {log}")
                else:
                    prompt = "shutdown? " if command == "exit" else "oc > "
                    await_network_log(process, log, prompt, offsets[variant], timeout=55)
                reply = log.read_bytes()[offsets[variant]:].decode("utf-8")
                print(f"[{variant}] {reply}", flush=True)
                if "Exception" in reply or "Could not" in reply:
                    raise RuntimeError(f"Console command failed. See {log}")
                if command.startswith("retrieve "):
                    hit = "-node n1 " in command
                    if ("distributed" in reply) != hit or "Values retrieved from node" not in reply:
                        raise AssertionError(f"Unexpected query result in {log}")
                    if variant == "c" and (f"event=complete values={int(hit)}" not in reply
                                           or (hit and "event=forward" not in reply)):
                        raise AssertionError(f"Missing query trace in {log}")
            if args.capture and command.startswith("retrieve -node n1 "):
                # Both JVMs are still at the next prompt. Capture before deleting the key.
                subprocess.run(["pwsh", "-NoProfile", "-STA", "-File", str(ROOT / "scripts/capture-evidence.ps1"),
                                "-Results", str(args.output.resolve()), "-Output", str(args.capture.resolve()),
                                "-LiveConsole"], check=True, timeout=30)
    print("Both interactive consoles passed.")


if __name__ == "__main__":
    main()
