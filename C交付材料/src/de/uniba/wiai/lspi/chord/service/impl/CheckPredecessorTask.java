/***************************************************************************
 *                                                                         *
 *                          CheckPredecessorTask.java                      *
 *                            -------------------                          *
 *   date                 : 16.08.2004                                     *
 *   copyright            : (C) 2004-2008 Distributed and                  *
 *                              Mobile Systems Group                       *
 *                              Lehrstuhl fuer Praktische Informatik       *
 *                              Universitaet Bamberg                       *
 *                              http://www.uni-bamberg.de/pi/              *
 *   email                : sven.kaffille@uni-bamberg.de                   *
 *   			    		karsten.loesing@uni-bamberg.de                 *
 *                                                                         *
 *                                                                         *
 ***************************************************************************/

/***************************************************************************
 *                                                                         *
 *   This program is free software; you can redistribute it and/or modify  *
 *   it under the terms of the GNU General Public License as published by  *
 *   the Free Software Foundation; either version 2 of the License, or     *
 *   (at your option) any later version.                                   *
 *                                                                         *
 *   A copy of the license can be found in the license.txt file supplied   *
 *   with this software or at: http://www.gnu.org/copyleft/gpl.html        *
 *                                                                         *
 ***************************************************************************/
package de.uniba.wiai.lspi.chord.service.impl;

import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;

import de.uniba.wiai.lspi.chord.com.CommunicationException;
import de.uniba.wiai.lspi.chord.com.LookupTrace;
import de.uniba.wiai.lspi.chord.com.Node;
import de.uniba.wiai.lspi.util.logging.Logger;

/**
 * Checks if the predecessor of the local node is still alive.
 * 
 * @author Karsten Loesing
 * @version 1.0.5
 */
final class CheckPredecessorTask implements Runnable {

	/**
	 * Object logger.
	 */
	private static final Logger logger = Logger
			.getLogger(CheckPredecessorTask.class);

	/**
	 * Reference on routing table.
	 */
	private final References references;

	private static final int FAILURE_THRESHOLD = 3;
	private static final int RETRY_SECONDS = 3;
	private static final boolean TRACE = Boolean.getBoolean("openchord.predecessor.trace");

	// A scheduled instance probes one node and its executions do not overlap.
	private long observedGeneration = -1;
	private int consecutiveFailures;

	/**
	 * Creates a new instance, but without starting a thread running it.
	 * 
	 * @param references
	 *            Reference on routing table.
	 * @throws NullPointerException
	 *             If parameter value is <code>null</code>.
	 */
	CheckPredecessorTask(References references) {

		if (references == null) {
			throw new NullPointerException(
					"Parameter references may not be null!");
		}

		this.references = references;
	}

	// Schedule only after the previous probe finishes. A slow ping cannot
	// overlap a retry, and a healthy node keeps the configured fixed delay.
	void schedule(final ScheduledExecutorService scheduler, int startSeconds,
			final int intervalSeconds) {
		if (intervalSeconds <= 0) {
			throw new IllegalArgumentException("Predecessor interval must be positive");
		}
		scheduler.schedule(new Runnable() {
			public void run() {
				if (scheduler.isShutdown()) {
					return;
				}
				CheckPredecessorTask.this.run();
				int delay = consecutiveFailures == 0 ? intervalSeconds
						: Math.min(intervalSeconds, RETRY_SECONDS);
				try {
					scheduler.schedule(this, delay, TimeUnit.SECONDS);
				} catch (RejectedExecutionException e) {
					// The node may have left while the ping was in flight.
					if (!scheduler.isShutdown()) {
						throw e;
					}
				}
			}
		}, startSeconds, TimeUnit.SECONDS);
	}

	public void run() {
		try {
			Node predecessor;
			long generation;
			synchronized (this.references) {
				predecessor = this.references.getPredecessor();
				generation = this.references.getPredecessorGeneration();
			}
			if (generation != this.observedGeneration) {
				this.observedGeneration = generation;
				this.consecutiveFailures = 0;
			}
			if (predecessor == null) {
				logger.info("Nothing to check, as predecessor is null");
				return;
			}

			// Keep a slow ping outside the monitor used by routing and stabilization.
			boolean reached = false;
			try {
				predecessor.ping();
				reached = true;
			} catch (CommunicationException e) {
				logger.debug("Predecessor probe failed", e);
			}

			String action;
			int streak;
			synchronized (this.references) {
				if (generation != this.references.getPredecessorGeneration()) {
					action = "discard_stale_probe";
					streak = this.consecutiveFailures;
					this.consecutiveFailures = 0;
				} else if (reached) {
					streak = this.consecutiveFailures;
					this.consecutiveFailures = 0;
					action = "reset";
				} else {
					streak = ++this.consecutiveFailures;
					if (streak >= FAILURE_THRESHOLD) {
						this.references.removeReference(predecessor);
						this.consecutiveFailures = 0;
						action = "remove";
					} else {
						action = "keep";
					}
				}
			}

			if (TRACE) {
				System.err.println("[C-PRED] observer=" + this.references.getLocalURL()
						+ " predecessor=" + LookupTrace.node(predecessor)
						+ " generation=" + generation + " ping=" + (reached ? "ok" : "failed")
						+ " action=" + action + " streak=" + streak
						+ " threshold=" + FAILURE_THRESHOLD);
			}
		} catch (Exception e) {
			logger.warn("Unexpected exception in CheckPredecessorTask", e);
		}
	}
}