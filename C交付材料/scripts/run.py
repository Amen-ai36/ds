"""Build OpenChord offline and replay Member C's acceptance experiments."""

import argparse
import csv
import hashlib
import os
import re
import shutil
import socket
import subprocess
import time
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
B = ROOT.parent / "B交付材料"
PROJECT = B / "openchord"
LOG4J = ROOT / "lib" / "log4j.jar"
MAIN = "de.uniba.wiai.lspi.chord.console.Main"
EXPERIMENT = "de.uniba.wiai.lspi.chord.service.impl.CExperiment"
# Digest of all 99 Java sources in the course's OpenChord reference release.
ORIGINAL_SHA256 = "24286350327dd2e561a03af0e5f1b5542d803fe0acfd429a98e78230cf54d69e"


def tool(name):
    executable = name + (".exe" if os.name == "nt" else "")
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        candidate = Path(java_home) / "bin" / executable
        if candidate.is_file():
            return str(candidate)
    path = shutil.which(executable)
    if path is None:
        raise RuntimeError("Set JAVA_HOME to a complete JDK 17 installation.")
    return path


def capture(command, logfile, cwd, timeout=60):
    print(logfile.name, flush=True)
    try:
        proc = subprocess.run(command, cwd=cwd, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        logfile.write_bytes(error.stdout or b"")
        raise RuntimeError(f"Timed out. See {logfile}") from error
    logfile.write_bytes(proc.stdout)
    if proc.returncode != 0:
        raise RuntimeError(f"Exit {proc.returncode}. See {logfile}")
    return proc.stdout.decode("utf-8", errors="replace")


def source_digest(source):
    digest = hashlib.sha256()
    for path in sorted(source.rglob("*.java"), key=lambda p: p.relative_to(source).as_posix()):
        digest.update(path.relative_to(source).as_posix().encode("utf-8") + b"\0")
        digest.update(path.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return digest.hexdigest()


def source_directory(variant, directory):
    if variant == "c":
        return ROOT / "src"
    if variant == "bc" and not PROJECT.is_dir():
        raise RuntimeError("B+C requires the sibling B交付材料 folder. Use --suite local for original vs C.")
    source = directory / "src"
    shutil.copytree((PROJECT if variant == "bc" else ROOT) / "src", source)
    command = ["git", "apply", "--ignore-space-change", "--whitespace=nowarn"]
    if variant == "original":
        command.append("--reverse")
    result = subprocess.run(
        command + [str(ROOT / "changes.patch")], cwd=directory, capture_output=True, check=False,
        env={**os.environ, "GIT_CEILING_DIRECTORIES": str(directory.parent)},
    )
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace"))
    if variant == "original" and source_digest(source) != ORIGINAL_SHA256:
        raise AssertionError("Reversing changes.patch did not recover the course's 99 original Java files")
    return source


def javac(directory, sources, classpath, output, logfile):
    output.mkdir()
    arguments = ["-encoding", "ISO-8859-1", "--release", "8", "-cp", classpath, "-d", str(output)]
    arguments.extend(str(source) for source in sorted(sources))
    argfile = directory / "javac.args"
    argfile.write_text(
        "\n".join('"' + arg.replace("\\", "/") + '"' for arg in arguments),
        encoding="utf-8",
    )
    capture([tool("javac"), "-J-XX:-UsePerfData", "-J-Dfile.encoding=UTF-8", "@" + str(argfile)],
            logfile, directory, timeout=90)


def build(variant, working, logs):
    directory = working / variant
    directory.mkdir()
    source = source_directory(variant, directory)
    classes = directory / "classes"
    javac(directory, source.rglob("*.java"), str(LOG4J), classes, logs / f"build-{variant}.log")
    config_directory = (PROJECT if variant == "bc" else ROOT) / "config"
    for config in config_directory.glob("*.properties"):
        shutil.copy2(config, classes)
    jar = working / f"openchord-{variant}.jar"
    with ZipFile(jar, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("META-INF/MANIFEST.MF", f"Manifest-Version: 1.0\r\nMain-Class: {MAIN}\r\n\r\n")
        for compiled in sorted(classes.rglob("*")):
            if compiled.is_file():
                archive.write(compiled, compiled.relative_to(classes).as_posix())
    test_classes = directory / "experiments"
    tests = list((ROOT / "experiments").rglob("*.java"))
    if variant == "bc":
        tests += list((B / "experiments").rglob("BExperiment.java"))
    javac(directory, tests, os.pathsep.join(map(str, [jar, LOG4J])), test_classes,
          logs / f"build-tests-{variant}.log")
    with (logs / f"build-{variant}.log").open("a", encoding="utf-8") as report:
        report.write(f"PASS variant={variant} java_files={len(list(source.rglob('*.java')))} "
                     f"source_sha256={source_digest(source)}\n")
    with (logs / f"build-tests-{variant}.log").open("a", encoding="utf-8") as report:
        report.write(f"PASS test_sources={len(tests)} classes={len(list(test_classes.rglob('*.class')))}\n")
    return jar, test_classes


def java_command(artifact, flags):
    jar, tests = artifact
    return [tool("java"), "-XX:-UsePerfData", "-Dfile.encoding=UTF-8",
            "--add-opens=java.base/java.util.concurrent=ALL-UNNAMED",
            *flags, "-cp", os.pathsep.join(map(str, (jar, tests, LOG4J)))]


def loopback_ports():
    # Release these immediately before launching the JVM so the endpoints can bind.
    with ExitStack() as stack:
        ports = []
        for _ in range(4):
            sock = stack.enter_context(socket.socket())
            sock.bind(("127.0.0.1", 0))
            ports.append(str(sock.getsockname()[1]))
    return ports


def run_case(variant, artifact, logs, case, run=1, trace=True):
    flags = []
    if trace:
        flags = ["-Dopenchord.lookup.trace=true", "-Dopenchord.predecessor.trace=true"]
    if variant == "bc" and case == "route":
        flags.append("-Dlab.b.profile=successors-3")
    name = f"{variant}-{case}-oclocal-{run}" if case == "route" else f"{variant}-{case}-{run}"
    log = logs / (name + ".log")
    command = java_command(artifact, flags) + [EXPERIMENT, case, variant]
    result = capture(command, log, logs, timeout=45)
    if case == "boundary":
        status = "STACK_OVERFLOW" if variant == "original" else "PASS"
        if f"RESULT case=exact_owner status={status}" not in result:
            raise AssertionError(f"Unexpected inclusive upper bound result. See {log}")
        if variant != "original" and "reason=TARGET_EQUALS_CURRENT" not in result:
            raise AssertionError("Exact owner lookup did not resolve locally")
    return name, result


def await_network_log(process, logfile, marker, offset=0, timeout=12):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with logfile.open("rb") as stream:
            stream.seek(offset)
            if marker.encode() in stream.read():
                return
        if process.poll() is not None:
            break
        time.sleep(0.025)
    raise RuntimeError(f"No {marker!r}. See {logfile}")


def send_network_command(peer, command):
    process, logfile = peer
    offset = logfile.stat().st_size
    process.stdin.write((command + "\n").encode())
    process.stdin.flush()
    await_network_log(process, logfile, "DONE " + command, offset)


def stop_network_peer(process):
    if process.poll() is None:
        try:
            process.stdin.write(b"stop\n")
            process.stdin.flush()
            process.wait(timeout=5)
        except (BrokenPipeError, subprocess.TimeoutExpired):
            process.kill()
            process.wait(timeout=5)
    process.stdin.close()


def run_network(artifact, logs, protocol):
    print(f"c-route-{protocol} (4 JVMs)", flush=True)
    directory = logs / f"c-route-{protocol}"
    directory.mkdir(exist_ok=True)
    urls = [f"{protocol}://127.0.0.1:{port}/" for port in loopback_ports()]
    flags = ["-Dopenchord.lookup.trace=true"]
    prefix = java_command(artifact, flags) + [EXPERIMENT, "network", "c"]
    peers = []
    with ExitStack() as stack:
        for index, url in enumerate(urls):
            logfile = directory / f"peer-{chr(ord('a') + index)}.log"
            with logfile.open("wb") as output:
                args = [str(index), url, *([urls[0]] if index else [])]
                process = subprocess.Popen(prefix + args, cwd=directory, stdin=subprocess.PIPE,
                                           stdout=output, stderr=subprocess.STDOUT)
            stack.callback(stop_network_peer, process)
            peers.append((process, logfile))
            await_network_log(process, logfile, "READY ")
            for _ in range(4):
                for peer in peers:
                    send_network_command(peer, "stabilize")
        for index, peer in enumerate(peers):
            send_network_command(peer, f"successor {(index + 1) % len(peers)}")
        send_network_command(peers[0], "book")

    peer_logs = [logfile.read_text(encoding="utf-8") for _, logfile in peers]
    begin = next(line for line in peer_logs[0].splitlines() if 'key="[Key: book:7]"' in line)
    query = re.search(r"query=([^ ]+)", begin).group(1)
    if not any(f"query={query} attempt=1 hop=1 event=visit" in log for log in peer_logs[1:]):
        raise AssertionError("Query context did not reach a different JVM")
    return directory.name, "\n".join(peer_logs)


def lookup_evidence(log, traced):
    lines = [line for line in log.splitlines() if line.startswith("[C-LOOKUP]")]
    if not traced:
        if lines:
            raise AssertionError("Lookup tracing printed lines with the feature disabled")
        return
    begin = next(line for line in lines if 'key="[Key: book:7]"' in line)
    query = re.search(r"query=([^ ]+)", begin).group(1)
    events = [line for line in lines if f"query={query} " in line]
    target = "A5FD504C20F750E216241DE8A9CB2F66DE8056CE"
    required = ("hash=" + target, "hop=0 event=visit current=", "hop=1 event=visit current=",
                "source=successor_list reason=CLOSEST_PRECEDING", "finger=", "successors=",
                "predecessor=", "reason=TARGET_IN_(CURRENT,SUCCESSOR]", "event=complete values=1")
    for token in required:
        if not any(token in event for event in events):
            raise AssertionError(f"Missing lookup evidence: {token}")
    for step, first_byte in (("hop=0 event=visit current", "20"), ("event=forward next", "A0"),
                             ("hop=1 event=visit current", "A0"), ("event=resolve owner", "E0"),
                             ("event=read owner", "E0")):
        matches = [line.split(step + "=")[1].split()[0] for line in events if step + "=" in line]
        if len(matches) != 1 or not matches[0].endswith("@" + first_byte + "00" * 19):
            raise AssertionError(f"Unexpected node for {step}: {matches}")
    if "EVENT crash routing peer" in log:
        recovery = log.split("EVENT crash routing peer", 1)[1]
        retry = next(line for line in recovery.splitlines() if "event=route_retry failed=" in line)
        retry_query = re.search(r"query=([^ ]+)", retry).group(1)
        if retry_query == query or not any(f"query={retry_query} " in line and
                                            "event=complete values=1" in line for line in lines):
            raise AssertionError("Failed forward and recovery must share the second lookup's query ID")


def detection_evidence(variant, case, result):
    lines = [line for line in result.splitlines() if line.startswith("[C-PRED]")]
    if case == "transient" and "case=healthy ticks=3 evictions=0 reattachments=0" not in result:
        raise AssertionError("Healthy predecessor was not retained for three probes")
    if case == "crash" and "case=rejoin status=PASS" not in result:
        raise AssertionError("Missing recovery read after rejoin")
    if variant == "original":
        if case == "transient" and "case=transient ticks=6 evictions=2 reattachments=2" not in result:
            raise AssertionError("Expected two false evictions and two reattachments on the baseline")
        return
    if case == "transient":
        if "case=transient ticks=6 evictions=0 reattachments=0" not in result:
            raise AssertionError("Transient loss evicted a live predecessor")
        resets = [line for line in lines if "action=reset streak=2 " in line]
        if len(resets) != 2:
            raise AssertionError("Both transient bursts must be followed by a reset from two failures")
        if not any("action=discard_stale_probe" in line for line in lines):
            raise AssertionError("An in-flight probe was not discarded after predecessor replacement")
    elif case == "crash":
        failures = [line for line in lines if "observer=oclocal://crash-observer/" in line and "ping=failed" in line]
        decisions = [re.search(r"action=([^ ]+) streak=(\d+)", line).groups() for line in failures]
        if decisions != [("keep", "1"), ("keep", "2"), ("remove", "3")]:
            raise AssertionError(f"Unexpected crash probe decisions: {decisions}")


def write_metrics(logs, outcomes):
    columns = ("run", "case", "ticks", "evictions", "reattachments", "threshold", "elapsed_ms", "status")
    with (logs / "metrics.csv").open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for run, result in outcomes:
            for line in result.splitlines():
                if " RESULT case=" in line:
                    items = dict(item.split("=", 1) for item in line.split(" RESULT ", 1)[1].split())
                    writer.writerow({"run": run, **items})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=["standalone", "local", "transports", "integration", "all"], default="all")
    parser.add_argument("--repetitions", default=3, type=int, help="Repetitions for the before/after crash test")
    parser.add_argument("--output", type=Path, default=ROOT / "build" / "recheck")
    parser.add_argument("--jar-dir", type=Path, help="Copy the rebuilt application JARs here")
    args = parser.parse_args()
    if args.repetitions < 1:
        parser.error("--repetitions must be positive")
    logs = args.output.resolve()
    logs.mkdir(parents=True, exist_ok=True)
    capture([tool("java"), "-XX:-UsePerfData", "-version"], logs / "environment.log", logs)
    work_parent = ROOT / "build"
    work_parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=work_parent, prefix="run-") as temporary:
        working = Path(temporary).resolve()
        variants = {
            "all": ("original", "c", "bc"),
            "standalone": ("c",),
            "local": ("original", "c"),
            "transports": ("c",),
            "integration": ("bc",),
        }[args.suite]
        outcomes = []
        for variant in variants:
            artifact = build(variant, working, logs)
            if args.suite != "transports":
                route_result = run_case(variant, artifact, logs, "route")
                lookup_evidence(route_result[1], variant != "original")
                if variant == "bc" and "successor_capacity=3" not in route_result[1]:
                    raise AssertionError("Member B's successors-3 profile was not active")
                outcomes.append(route_result)
                outcomes.append(run_case(variant, artifact, logs, "boundary"))
                transient_result = run_case(variant, artifact, logs, "transient")
                detection_evidence(variant, "transient", transient_result[1])
                outcomes.append(transient_result)
                for run in range(1, (1 if variant == "bc" else args.repetitions) + 1):
                    crash_result = run_case(variant, artifact, logs, "crash", run)
                    detection_evidence(variant, "crash", crash_result[1])
                    outcomes.append(crash_result)
            if variant == "c" and args.suite in {"all", "transports"}:
                route_result = run_network(artifact, logs, "ocsocket")
                lookup_evidence(route_result[1], True)
                outcomes.append(route_result)
                off = run_case(variant, artifact, logs, "route", run=2, trace=False)
                lookup_evidence(off[1], False)
                outcomes.append(off)
            if variant == "bc":
                # Run both profiles against B's unchanged 30 s observation window.
                for profile, filename in (("baseline", "bc-b-basic-default.log"),
                                          ("predecessor-fast", "bc-b-basic.log")):
                    command = java_command(artifact, ["-Dlab.b.profile=" + profile]) + [
                        "de.uniba.wiai.lspi.chord.service.impl.BExperiment", "basic",
                    ]
                    basic = capture(command, logs / filename, logs, timeout=150)
                    if (f"profile={profile}" not in basic or "METRIC checks_passed=32" not in basic
                            or "RESULT PASS" not in basic):
                        raise AssertionError(f"B+C {profile} did not pass all 32 checks")
            if args.jar_dir:
                args.jar_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(artifact[0], args.jar_dir)
        write_metrics(logs, outcomes)
    print("Acceptance checks passed.", flush=True)


if __name__ == "__main__":
    main()
