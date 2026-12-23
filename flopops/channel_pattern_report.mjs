#!/usr/bin/env node
/*
 * Read-only report over state/base44/channel-pattern.jsonl.
 * Prints the sanitized summary and the hypothesis evaluation as JSON.
 */
import { PATTERN_PATH, readPatternRecords, summarize } from "./channel_pattern.mjs";

const filePath = process.argv[2] ?? PATTERN_PATH;
const records = await readPatternRecords(filePath);
process.stdout.write(`${JSON.stringify(summarize(records), null, 2)}\n`);
