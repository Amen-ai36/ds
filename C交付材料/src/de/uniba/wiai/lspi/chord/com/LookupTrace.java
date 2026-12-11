/* SPDX-License-Identifier: GPL-2.0-or-later */
package de.uniba.wiai.lspi.chord.com;

import java.util.UUID;

import de.uniba.wiai.lspi.chord.data.ID;

/** Correlates the routing messages of one retrieve operation. */
public final class LookupTrace {

	private static final boolean ENABLED = Boolean.getBoolean("openchord.lookup.trace");

	private final UUID queryId;
	private final int attempt;
	private final int hop;

	private LookupTrace(UUID queryId, int attempt, int hop) {
		this.queryId = queryId;
		this.attempt = attempt;
		this.hop = hop;
	}

	public static LookupTrace start() {
		return ENABLED ? new LookupTrace(UUID.randomUUID(), 0, 0) : null;
	}

	public static LookupTrace received(UUID queryId, int attempt, int hop) {
		return ENABLED && queryId != null && attempt > 0 && hop > 0
				? new LookupTrace(queryId, attempt, hop) : null;
	}

	public LookupTrace atAttempt(int number) {
		return new LookupTrace(this.queryId, number, 0);
	}

	public LookupTrace nextHop() {
		return new LookupTrace(this.queryId, this.attempt, this.hop + 1);
	}

	public UUID getQueryId() {
		return this.queryId;
	}

	public int getAttempt() {
		return this.attempt;
	}

	public int getHop() {
		return this.hop;
	}

	public void log(String event, String detail) {
		// The interactive console redirects stdout to an internal buffer.
		System.err.println("[C-LOOKUP] query=" + this.queryId
				+ " attempt=" + this.attempt + " hop=" + this.hop
				+ " event=" + event + " " + detail);
	}

	public static String hash(ID id) {
		return id.toHexString().replace(" ", "");
	}

	public static String node(Node node) {
		return node == null ? "-" : node.getNodeURL() + "@" + hash(node.getNodeID());
	}

	public static String describeKey(Object key) {
		// Custom service keys may have no usable text representation.
		String text;
		try {
			text = String.valueOf(key);
		} catch (RuntimeException e) {
			text = "<" + key.getClass().getName() + ">";
		}
		if (text == null) {
			text = "<" + key.getClass().getName() + ">";
		}
		if (text.length() > 120) {
			text = text.substring(0, 120) + "...";
		}
		return "\"" + text.replace("\\", "\\\\").replace("\"", "\\\"")
				.replaceAll("[\\p{Cntrl}\\u0085\\u2028\\u2029]", "?") + "\"";
	}
}
