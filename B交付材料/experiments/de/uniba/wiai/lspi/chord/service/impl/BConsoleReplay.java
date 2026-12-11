package de.uniba.wiai.lspi.chord.service.impl;

import java.io.PipedInputStream;
import java.io.PipedOutputStream;

/** Uses the unmodified console's built-in command-line macro support. */
public final class BConsoleReplay {
    public static void main(String[] args) throws Throwable {
        // Keep the interactive reader blocked; feeding EOF makes this old console spin.
        PipedInputStream input = new PipedInputStream();
        PipedOutputStream keepOpen = new PipedOutputStream(input);
        System.setIn(input);
        System.out.println("B replay: real OpenChord console Main.main(args); command list follows.");
        for (String command : args) System.out.println("COMMAND " + command);
        try {
            de.uniba.wiai.lspi.chord.console.Main.main(args);
            System.out.println("B_CONSOLE_REPLAY_COMPLETE");
            // The original crash emulator leaves an async executor alive. This wrapper owns the JVM.
            keepOpen.close();
            System.exit(0);
        } catch (Throwable failure) {
            failure.printStackTrace();
            System.exit(1);
        }
    }
}
