package de.uniba.wiai.lspi.chord.service.impl;

/** Member B's parameter-only experiment. No routing/failure algorithm changes. */
final class BParameters {
    private BParameters() { }

    static int value(String suffix) {
        String profile = System.getProperty("lab.b.profile", "baseline");
        int original = Integer.parseInt(System.getProperty(ChordImpl.class.getName() + "." + suffix));
        // Each experiment changes exactly one source parameter. Original properties remain intact.
        if ("stabilize-fast".equals(profile) && "StabilizeTask.interval".equals(suffix)) return 3;
        if ("predecessor-fast".equals(profile) && "CheckPredecessorTask.interval".equals(suffix)) return 3;
        if ("successors-3".equals(profile) && "successors".equals(suffix)) return 3;
        return original;
    }
}
