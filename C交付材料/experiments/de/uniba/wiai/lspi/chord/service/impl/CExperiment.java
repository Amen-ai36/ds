package de.uniba.wiai.lspi.chord.service.impl;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.lang.reflect.Field;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.Locale;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

import de.uniba.wiai.lspi.chord.com.Endpoint;
import de.uniba.wiai.lspi.chord.com.Node;
import de.uniba.wiai.lspi.chord.com.local.InvocationListener;
import de.uniba.wiai.lspi.chord.com.local.ThreadEndpoint;
import de.uniba.wiai.lspi.chord.com.local.ThreadProxy;
import de.uniba.wiai.lspi.chord.console.command.entry.Key;
import de.uniba.wiai.lspi.chord.data.ID;
import de.uniba.wiai.lspi.chord.data.URL;
import de.uniba.wiai.lspi.chord.service.PropertiesLoader;

/** Exercises the same production entry points in the original, C, and B+C builds. */
public final class CExperiment {

    private static final String BOOK = "book:7";
    private static final String VALUE = "distributed";
    private static final int[] IDS = { 0x20, 0x60, 0xA0, 0xE0 };
    private static final long START = System.nanoTime();

    private static void log(String message) {
        System.err.println(String.format(Locale.ROOT, "[%7.3fs] %s", (System.nanoTime() - START) / 1e9, message));
    }

    private static void check(boolean condition, String message) {
        if (!condition) {
            throw new AssertionError(message);
        }
        log("PASS " + message);
    }

    private static ID id(int firstByte) {
        byte[] bytes = new byte[20];
        bytes[0] = (byte) firstByte;
        return new ID(bytes);
    }

    private static Object field(Object object, String name) throws ReflectiveOperationException {
        Field field = object.getClass().getDeclaredField(name);
        field.setAccessible(true);
        return field.get(object);
    }

    private static References references(ChordImpl node) throws ReflectiveOperationException {
        return (References) field(node, "references");
    }

    // Keep all maintenance under experimental control. A separate case uses the scheduler.
    private static void configure(boolean scheduled) {
        PropertiesLoader.loadPropertyFile();
        String prefix = ChordImpl.class.getName() + ".";
        System.setProperty(prefix + "StabilizeTask.start", "3600");
        System.setProperty(prefix + "FixFingerTask.start", "3600");
        System.setProperty(prefix + "CheckPredecessorTask.start", scheduled ? "1" : "3600");
        System.setProperty(prefix + "CheckPredecessorTask.interval", "1");
    }

    private static ChordImpl start(URL url, ID id, ChordImpl bootstrap) throws Exception {
        ChordImpl node = new ChordImpl();
        if (bootstrap == null) {
            node.create(url, id);
        } else {
            node.join(url, id, bootstrap.getURL());
        }
        log("NODE url=" + url + " id=" + id.toHexString().replace(" ", ""));
        return node;
    }

    private static URL local(String name) throws Exception {
        return new URL("oclocal://" + name + "/");
    }

    private static ThreadEndpoint endpoint(ChordImpl node) {
        return (ThreadEndpoint) Endpoint.getEndpoint(node.getURL());
    }

    private static void stabilize(ChordImpl node) throws Exception {
        NodeImpl local = (NodeImpl) Endpoint.getEndpoint(node.getURL()).getNode();
        new StabilizeTask(local, references(node), (Entries) field(node, "entries")).run();
    }

    private static void stabilize(ChordImpl[] nodes, int count) throws Exception {
        for (int pass = 0; pass < 4; pass++) {
            for (int i = 0; i < count; i++) {
                stabilize(nodes[i]);
            }
        }
    }

    private static void route(boolean verifySingleNodeWrite) throws Exception {
        ChordImpl[] nodes = new ChordImpl[IDS.length];
        try {
            for (int i = 0; i < nodes.length; i++) {
                URL url = local("trace-" + (char) ('a' + i));
                nodes[i] = start(url, id(IDS[i]), nodes[0]);
                stabilize(nodes, i + 1);
                if (i == 0) {
                    Key key = new Key("single-missing");
                    check(nodes[0].retrieve(key).isEmpty(), "single node lookup");
                    if (verifySingleNodeWrite) {
                        nodes[0].insert(key, VALUE);
                        check(nodes[0].retrieve(key).equals(Collections.singleton(VALUE)),
                                "single node can store and retrieve without a predecessor");
                        nodes[0].remove(key, VALUE);
                        check(nodes[0].retrieve(key).isEmpty(), "single node can delete the stored value");
                    }
                }
            }
            checkRing(nodes);
            nodes[0].insert(new Key(BOOK), VALUE);
            log("INPUT retrieve key=" + BOOK + " from=" + nodes[0].getURL()
                    + " expected_owner=" + nodes[3].getURL());
            check(nodes[0].retrieve(new Key(BOOK)).equals(Collections.singleton(VALUE)),
                    "cross-node lookup returned [" + VALUE + "]");

            Key wrap = new Key("route");
            nodes[1].insert(wrap, "wrap");
            check(nodes[2].retrieve(wrap).equals(Collections.singleton("wrap")), "wrap-around lookup");
            nodes[2].remove(wrap, "wrap");
            check(nodes[1].retrieve(wrap).isEmpty(), "deleted key lookup");

            log("EVENT crash routing peer " + nodes[2].getURL());
            endpoint(nodes[2]).crash();
            nodes[2] = null;
            check(nodes[0].retrieve(new Key(BOOK)).equals(Collections.singleton(VALUE)),
                    "lookup retried after routing peer crash");
            log("RESULT case=route status=PASS");
        } finally {
            for (int i = nodes.length - 1; i >= 0; i--) {
                if (nodes[i] != null) {
                    nodes[i].leave();
                }
            }
        }
    }

    private static void networkNode(int index, URL url, URL bootstrap) throws Exception {
        ChordImpl node = new ChordImpl();
        if (bootstrap == null) {
            node.create(url, id(IDS[index]));
        } else {
            node.join(url, id(IDS[index]), bootstrap);
        }
        log("READY " + url + " id=" + node.getID().toHexString().replace(" ", ""));
        BufferedReader commands = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        String command;
        while ((command = commands.readLine()) != null && !command.equals("stop")) {
            String[] parts = command.split(" ");
            if (parts[0].equals("stabilize")) {
                stabilize(node);
            } else if (parts[0].equals("successor")) {
                ID expected = id(IDS[Integer.parseInt(parts[1])]);
                Node successor = references(node).getSuccessor();
                check(successor != null && successor.getNodeID().equals(expected), "network ring successor");
            } else if (parts[0].equals("book")) {
                node.insert(new Key(BOOK), VALUE);
                check(node.retrieve(new Key(BOOK)).equals(Collections.singleton(VALUE)),
                        "cross-JVM lookup returned [" + VALUE + "]");
                log("RESULT case=route status=PASS");
            } else {
                throw new IllegalArgumentException(command);
            }
            log("DONE " + command);
        }
        log("STOP fixture JVM");
    }

    private static void checkRing(ChordImpl[] nodes) throws Exception {
        for (int i = 0; i < nodes.length; i++) {
            Node successor = references(nodes[i]).getSuccessor();
            int next = (i + 1) % nodes.length;
            check(successor != null && successor.getNodeID().equals(nodes[next].getID()),
                    "ring successor " + nodes[i].getURL() + " -> " + nodes[next].getURL());
        }
    }

    // Set a node's ID to the real hash of a key so the inclusive endpoint is exercised.
    private static void exactOwner(boolean original) throws Exception {
        Key key = new Key("exact-owner");
        ID ownerId = HashFunction.getHashFunction().getHashKey(key);
        ChordImpl[] nodes = new ChordImpl[2];
        try {
            nodes[0] = start(local("boundary-a"), id(0x20), null);
            nodes[1] = start(local("boundary-owner"), ownerId, nodes[0]);
            stabilize(nodes, 2);
            checkRing(nodes);
            check(nodes[0].findSuccessor(ownerId).getNodeID().equals(ownerId),
                    "routing selects the node whose ID equals the key hash");
            try {
                nodes[0].insert(key, VALUE);
            } catch (StackOverflowError failure) {
                // Only the unmodified release loops at this specific boundary.
                if (!original) {
                    throw failure;
                }
                int frames = 0;
                for (StackTraceElement frame : failure.getStackTrace()) {
                    if (frame.getClassName().equals(NodeImpl.class.getName())
                            && frame.getMethodName().equals("insertEntry")) {
                        if (++frames <= 2) {
                            log(failure + " at " + frame);
                        }
                    }
                }
                if (frames < 2) {
                    throw failure;
                }
                log("RESULT case=exact_owner status=STACK_OVERFLOW");
                return;
            }
            check(nodes[0].retrieve(key).equals(Collections.singleton(VALUE)),
                    "remote read at inclusive upper bound");
            check(nodes[1].retrieve(key).equals(Collections.singleton(VALUE)),
                    "owner reads its own ID");
            nodes[0].remove(key, VALUE);
            check(nodes[1].retrieve(key).isEmpty(), "delete at inclusive upper bound");
            log("RESULT case=exact_owner status=PASS");
        } finally {
            for (int i = 1; i >= 0; i--) {
                if (nodes[i] != null) {
                    nodes[i].leave();
                }
            }
        }
    }

    private static void transientLoss(int threshold) throws Exception {
        ChordImpl peer = start(local("live-peer"), id(0xE0), null);
        try {
            URL observer = local("probe-observer");
            References refs = new References(id(0x20), observer, 2, new Entries());
            CheckPredecessorTask task = new CheckPredecessorTask(refs);
            installLivePredecessor(refs, observer, peer);

            for (int tick = 1; tick <= 3; tick++) {
                task.run();
                check(refs.getPredecessor() != null, "healthy tick=" + tick + " predecessor=kept");
            }
            log("RESULT case=healthy ticks=3 evictions=0 reattachments=0");

            // Toggle only this proxy's validity. The target endpoint stays online.
            int[] failures = { 1, 1, 0, 1, 1, 0 };
            int evictions = 0;
            int reattachments = 0;
            for (int i = 0; i < failures.length; i++) {
                boolean failed = failures[i] == 1;
                if (!failed && refs.getPredecessor() == null) {
                    installLivePredecessor(refs, observer, peer);
                    reattachments++;
                    log("EVENT reattach live peer before recovery tick=" + (i + 1));
                }
                ThreadProxy before = (ThreadProxy) refs.getPredecessor();
                if (before != null) {
                    setReachable(before, !failed);
                }
                task.run();
                boolean present = refs.getPredecessor() != null;
                if (before != null && !present) {
                    evictions++;
                }
                log("PROBE transient tick=" + (i + 1) + " input=" + (failed ? "FAIL" : "OK")
                        + " attempted=" + (before != null) + " predecessor=" + (present ? "kept" : "absent"));
                check(present == (!failed || threshold == 3), "expected transient outcome tick=" + (i + 1));
            }
            check(Endpoint.getEndpoint(peer.getURL()) != null, "target stayed online throughout transient test");
            log("RESULT case=transient ticks=6 evictions=" + evictions + " reattachments=" + reattachments);

            if (threshold == 3) {
                replaceDuringProbe(refs, task, peer);
            }
        } finally {
            peer.leave();
        }
    }

    private static void replaceDuringProbe(References refs, CheckPredecessorTask task, ChordImpl peer)
            throws Exception {
        ThreadProxy predecessor = (ThreadProxy) refs.getPredecessor();
        setReachable(predecessor, false);
        task.run();
        task.run();
        setReachable(predecessor, true);

        CountDownLatch entered = new CountDownLatch(1);
        CountDownLatch resume = new CountDownLatch(1);
        endpoint(peer).register(new InvocationListener() {
            public void notifyInvocationOf(int method) {
                if (method != InvocationListener.PING) {
                    return;
                }
                entered.countDown();
                try {
                    if (!resume.await(5, TimeUnit.SECONDS)) {
                        throw new AssertionError("Ping blocked the predecessor update");
                    }
                } catch (InterruptedException e) {
                    throw new AssertionError(e);
                }
            }

            public void notifyInvocationOfFinished(int method) { }
        });
        Thread worker = new Thread(task, "in-flight-predecessor-probe");
        worker.start();
        try {
            check(entered.await(3, TimeUnit.SECONDS), "probe is in flight");
            refs.removeReference(predecessor);
            refs.setPredecessor(predecessor);
        } finally {
            resume.countDown();
            worker.join(6000);
        }
        check(!worker.isAlive(), "in-flight probe completed");
        setReachable(predecessor, false);
        task.run();
        check(refs.getPredecessor() == predecessor, "reinstalled predecessor starts a fresh streak");
        setReachable(predecessor, true);
        task.run();
        log("RESULT case=new_generation status=PASS");
    }

    private static void setReachable(ThreadProxy proxy, boolean reachable) throws Exception {
        Field validity = ThreadProxy.class.getDeclaredField("isValid");
        validity.setAccessible(true);
        validity.setBoolean(proxy, reachable);
    }

    private static void installLivePredecessor(References refs, URL observer, ChordImpl peer)
            throws Exception {
        refs.setPredecessor(new ThreadProxy(observer, peer.getURL()));
    }

    private static CountDownLatch listenForPing(ChordImpl node) {
        CountDownLatch ping = new CountDownLatch(1);
        endpoint(node).register(new InvocationListener() {
            public void notifyInvocationOf(int method) { }

            public void notifyInvocationOfFinished(int method) {
                if (method == InvocationListener.PING) {
                    ping.countDown();
                }
            }
        });
        return ping;
    }

    private static void scheduledCrash(int threshold) throws Exception {
        ChordImpl observer = start(local("crash-observer"), id(0x20), null);
        ChordImpl target = null;
        try {
            URL peerUrl = local("crash-peer");
            ID peerId = id(0xE0);
            target = start(peerUrl, peerId, observer);
            References refs = references(observer);
            check(refs.getPredecessor() != null && refs.getPredecessor().getNodeID().equals(peerId),
                    "observer predecessor is the crash target");
            check(listenForPing(target).await(5, TimeUnit.SECONDS), "scheduled healthy ping reached peer");

            log("EVENT crash peer=" + peerUrl + " via ThreadEndpoint.crash");
            long started = System.nanoTime();
            endpoint(target).crash();
            target = null;
            while (refs.getPredecessor() != null && System.nanoTime() - started < 12_000_000_000L) {
                Thread.sleep(10);
            }
            long elapsed = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - started);
            check(refs.getPredecessor() == null, "scheduled detector removed crashed predecessor");
            check(elapsed >= (threshold - 1) * 1000 - 100, "removal respects threshold lower bound");
            check(!refs.getSuccessors().stream().anyMatch(node -> node.getNodeID().equals(peerId)),
                    "dead peer removed from successor list");
            log("RESULT case=crash threshold=" + threshold + " elapsed_ms=" + elapsed);

            target = start(peerUrl, peerId, observer);
            check(listenForPing(target).await(5, TimeUnit.SECONDS), "scheduled ping reached rejoined peer");
            check(refs.getPredecessor() != null && refs.getPredecessor().getNodeID().equals(peerId),
                    "same URL and ID restored as predecessor");
            observer.insert(new Key(BOOK), "after-rejoin");
            check(observer.retrieve(new Key(BOOK)).equals(Collections.singleton("after-rejoin")),
                    "lookup returned [after-rejoin]");
            log("RESULT case=rejoin status=PASS");
        } finally {
            if (target != null) {
                target.leave();
            }
            observer.leave();
        }
    }

    public static void main(String[] args) {
        try {
            log("RUN case=" + args[0] + " variant=" + args[1]);
            int threshold = args[1].equals("original") ? 1 : 3;
            configure(args[0].equals("crash"));
            switch (args[0]) {
            case "route":
                Field capacity = ChordImpl.class.getDeclaredField("NUMBER_OF_SUCCESSORS");
                capacity.setAccessible(true);
                log("CONFIG successor_capacity=" + capacity.getInt(null)
                        + " profile=" + System.getProperty("lab.b.profile", "baseline"));
                route(threshold == 3);
                break;
            case "network":
                networkNode(Integer.parseInt(args[2]), new URL(args[3]),
                        args.length > 4 ? new URL(args[4]) : null);
                break;
            case "transient":
                transientLoss(threshold);
                break;
            case "boundary":
                exactOwner(args[1].equals("original"));
                break;
            case "crash":
                scheduledCrash(threshold);
                break;
            default:
                throw new IllegalArgumentException(args[0]);
            }
            System.exit(0);
        } catch (Throwable error) {
            error.printStackTrace();
            System.exit(1);
        }
    }
}
