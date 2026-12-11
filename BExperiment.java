package de.uniba.wiai.lspi.chord.service.impl;

import de.uniba.wiai.lspi.chord.com.Node;
import de.uniba.wiai.lspi.chord.com.local.InvocationListener;
import de.uniba.wiai.lspi.chord.com.local.Registry;
import de.uniba.wiai.lspi.chord.com.local.ThreadEndpoint;
import de.uniba.wiai.lspi.chord.data.ID;
import de.uniba.wiai.lspi.chord.data.URL;
import de.uniba.wiai.lspi.chord.service.Key;
import de.uniba.wiai.lspi.chord.service.PropertiesLoader;
import java.io.Serializable;
import java.lang.reflect.Field;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.atomic.AtomicLongArray;

/** Reproducible B-only operation/parameter experiment using OpenChord's local protocol. */
public final class BExperiment {
    private static final ChordImpl[] nodes = new ChordImpl[5];
    private static final URL[] urls = new URL[5];
    private static final AtomicLongArray calls = new AtomicLongArray(10);
    private static final Map<String, String> data = new LinkedHashMap<String, String>();
    private static int crashed = -1;
    private static int checks = 0;
    private static final long started = System.nanoTime();

    private static final class TextKey implements Key {
        private final String text;
        TextKey(String text) { this.text = text; }
        public byte[] getBytes() { return text.getBytes(StandardCharsets.UTF_8); }
    }
    private static void log(String message) {
        System.out.printf(Locale.ROOT, "[%8.3fs] %s%n", (System.nanoTime()-started)/1e9, message);
    }
    private static void metric(String name, Object value) { System.out.println("METRIC " + name + "=" + value); }
    private static void check(boolean result, String message) {
        log((result ? "PASS " : "FAIL ") + message);
        if (!result) throw new AssertionError(message);
        checks++;
    }
    private static ID id(int index) {
        byte[] value = new byte[20]; value[0] = (byte)(16 + index*48); return new ID(value);
    }
    private static Object field(ChordImpl node, String name) throws Exception {
        Field field = ChordImpl.class.getDeclaredField(name); field.setAccessible(true); return field.get(node);
    }
    private static References refs(int i) throws Exception { return (References)field(nodes[i], "references"); }
    private static Entries entries(int i) throws Exception { return (Entries)field(nodes[i], "entries"); }
    private static void listen(int index) {
        Registry.getRegistryInstance().lookup(urls[index]).register(new InvocationListener() {
            public void notifyInvocationOf(int method) { calls.incrementAndGet(method); }
            public void notifyInvocationOfFinished(int method) { }
        });
    }
    private static void create(int i) throws Exception {
        urls[i] = new URL("oclocal://bnode" + i + "/"); nodes[i] = new ChordImpl();
        if (i == 0) nodes[i].create(urls[i], id(i)); else nodes[i].join(urls[i], id(i), urls[0]);
        listen(i); log((i==0 ? "CREATE " : "JOIN ") + urls[i] + " ID=" + nodes[i].getID().toHexString());
    }
    private static void snapshot(String title) throws Exception {
        log("SNAPSHOT " + title);
        for(int i=0;i<5;i++) if(nodes[i]!=null && i!=crashed) {
            System.out.println("NODE " + i + " " + nodes[i].getID().toHexString());
            System.out.println(nodes[i].printPredecessor());
            System.out.println(nodes[i].printSuccessorList());
            System.out.println(nodes[i].printFingerTable());
            System.out.println(nodes[i].printEntries());
        }
    }
    private static void verifyAll(String stage) throws Exception {
        int success = 0, total = 0;
        for(int i=0;i<5;i++) if(nodes[i]!=null && i!=crashed) {
            for(Map.Entry<String,String> item:data.entrySet()) {
                total++;
                Set<Serializable> found = nodes[i].retrieve(new TextKey(item.getKey()));
                if(found.contains(item.getValue())) success++;
                else log("MISSING " + stage + " entry="+i+" key="+item.getKey()+" found="+found);
            }
        }
        metric(stage+"_reads", total); metric(stage+"_success", success);
        check(success==total, stage+" cross-node reads " + success+"/"+total);
    }
    private static void insertData() throws Exception {
        for(int i=0;i<100;i++) {
            String k=String.format(Locale.ROOT,"book:%03d",i), v="value:"+i;
            nodes[i%5].insert(new TextKey(k),v); data.put(k,v);
            log("INSERT entry="+(i%5)+" key="+k+" value="+v);
        }
    }
    private static boolean noDeadPredecessor() throws Exception {
        Node predecessor=refs(0).getPredecessor();
        return predecessor==null || !predecessor.getNodeID().equals(id(4));
    }
    private static boolean noDeadSuccessor() throws Exception {
        Node successor=refs(3).getSuccessor();
        return successor==null || !successor.getNodeID().equals(id(4));
    }
    private static void faultAndMeasure() throws Exception {
        check(refs(0).getPredecessor()!=null && refs(0).getPredecessor().getNodeID().equals(id(4)), "node4 is node0 predecessor before fault");
        check(refs(3).getSuccessor()!=null && refs(3).getSuccessor().getNodeID().equals(id(4)), "node4 is node3 successor before fault");
        ThreadEndpoint endpoint=Registry.getRegistryInstance().lookup(urls[4]);
        log("CRASH node4 using original ThreadEndpoint.crash (no graceful leave)");
        long fault=System.nanoTime(); endpoint.crash(); crashed=4;
        check(Registry.getRegistryInstance().lookup(urls[4])==null,"faulted endpoint removed from registry");
        long predecessor=-1, successor=-1;
        // Pure local reference observation: no foreground lookup/ping that would accelerate cleanup.
        while((System.nanoTime()-fault)<30_000_000_000L && (predecessor<0 || successor<0)) {
            long elapsed=(System.nanoTime()-fault)/1_000_000;
            if(predecessor<0 && noDeadPredecessor()) predecessor=elapsed;
            if(successor<0 && noDeadSuccessor()) successor=elapsed;
            Thread.sleep(50);
        }
        metric("predecessor_clear_ms",predecessor); metric("successor_clear_ms",successor);
        check(predecessor>=0,"dead predecessor reference cleared within 30s");
        check(successor>=0,"dead direct successor reference cleared within 30s");
        log("WAIT 3s for background replica/reference propagation before post-fault reads"); Thread.sleep(3000);
        verifyAll("post_fault"); snapshot("after_crash");
    }
    private static void experiment() throws Exception {
        insertData(); verifyAll("before_fault");
        log("WAIT 3s for asynchronous replica writes"); Thread.sleep(3000);
        int physical=0;
        for(int i=0;i<5;i++) {
            int count=entries(i).getNumberOfStoredEntries();physical+=count;
            metric("node"+i+"_stored_entries",count);metric("node"+i+"_successor_count",refs(i).getSuccessors().size());
        }
        metric("physical_entries",physical);
        snapshot("stable_100_keys");
        long notify0=calls.get(InvocationListener.NOTIFY), ping0=calls.get(InvocationListener.PING);
        long start=System.nanoTime(); log("IDLE_WINDOW begin: 24s without foreground requests");Thread.sleep(24000);
        metric("idle_window_ms",(System.nanoTime()-start)/1_000_000);
        metric("idle_notify_calls",calls.get(InvocationListener.NOTIFY)-notify0);
        metric("idle_ping_calls",calls.get(InvocationListener.PING)-ping0);
        log("IDLE_WINDOW end");Thread.sleep(1000);faultAndMeasure();
    }
    private static void basic() throws Exception {
        insertData();verifyAll("insert");
        nodes[0].insert(new TextKey("multi:key"),"red");nodes[2].insert(new TextKey("multi:key"),"blue");
        Set<Serializable> values=nodes[4].retrieve(new TextKey("multi:key"));
        check(values.contains("red")&&values.contains("blue")&&values.size()==2,"one key maps to multiple distinct values");
        nodes[1].remove(new TextKey("multi:key"),"red");
        values=nodes[3].retrieve(new TextKey("multi:key"));
        check(values.size()==1&&values.contains("blue"),"remove(key,value) preserves the other value");
        for(int i=0;i<20;i++) {
            String k=String.format(Locale.ROOT,"book:%03d",i);nodes[3].remove(new TextKey(k),data.remove(k));
            check(nodes[1].retrieve(new TextKey(k)).isEmpty(),"deleted key absent: "+k);
        }
        check(nodes[2].retrieve(new TextKey("missing:key")).isEmpty(),"missing key returns empty set");
        snapshot("after_insert_query_delete");
        log("LEAVE node2 normally via ChordImpl.leave");nodes[2].leave();nodes[2]=null;
        Thread.sleep(24000);verifyAll("normal_leave");
        log("REJOIN node2 using same URL and ID");create(2);Thread.sleep(24000);verifyAll("rejoin");
        faultAndMeasure();
    }
    public static void main(String[] args) {
        Thread watchdog=new Thread(new Runnable(){ public void run(){
            try{Thread.sleep(175000);}catch(InterruptedException ignored){return;}
            System.err.println("FAIL process watchdog expired after 175s");System.exit(2);
        }},"B-process-deadline");watchdog.setDaemon(true);watchdog.start();
        int status=0;
        try {
            PropertiesLoader.loadPropertyFile();
            log("ENV java="+System.getProperty("java.version")+" profile="+System.getProperty("lab.b.profile","baseline"));
            log("TRANSPORT oclocal: five logical nodes inside one JVM; not a multi-host network benchmark");
            log("FIXED node IDs=10,40,70,A0,D0 (first byte of 160-bit ID); keys=book:000..099");
            for(int i=0;i<5;i++)create(i);
            log("WAIT 36s for original maintenance tasks to stabilize all five nodes");Thread.sleep(36000);
            if(args.length>0&&"basic".equals(args[0]))basic();else experiment();
            metric("checks_passed",checks);log("RESULT PASS");
        } catch(Throwable failure) {status=1;failure.printStackTrace();log("RESULT FAIL");}
        finally {
            for(int i=0;i<5;i++) if(nodes[i]!=null&&i!=crashed) try{nodes[i].leave();}catch(Exception error){error.printStackTrace();}
        }
        System.exit(status);
    }
}
