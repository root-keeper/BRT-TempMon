# Linux storage diagnostics · schema 1

[Example with two simulated drives](storage-example.json) · [Instructions](../README.md#de-identified-diagnostic-export-linux-development-branch)

## Reading a file

A single UTF-8 JSON object uses English keys regardless of UI language.
Check `schema_version` independently of `tempmon_version`. Readers should
ignore additional fields within a supported schema version. The example is
indented for readability and tested against the encoder.

* Integer fields use JSON integers up to 9007199254740991 inclusive.
  Larger magnitudes use decimal strings. Parse those directly as arbitrary
  precision integers, e.g. Python `int` or JavaScript `BigInt`. Cumulative
  byte counters never pass through floating point.
* Zero and false are readings. A null scalar has no usable or exportable
  value, including non-finite numbers, invalid sentinels and withheld text.
  Inapplicable branches and fields of absent snapshots are omitted.
* Units follow field names. Times use UTC ISO 8601 or Unix seconds.
  Durations use seconds, milliseconds, nanoseconds or minutes. Rates use
  bytes/s or MiB/s (1 MiB = 1,048,576 bytes). Temperatures use °C or kelvin.
  Percentages use percent units, factors are dimensionless and counts refer
  to individual events, intervals or attributes.

| Scope | Meaning |
| --- | --- |
| Root | `generated_utc` marks selection time. `poll_interval_ms` is the configured period. `telemetry_age_s` measures monotonic time since the last successful system poll began. It excludes suspend and cannot date each sensor. |
| `disks` | Array in snapshot order. Empty with no drives. Each `id` like `disk_1` is scoped to this file. `reported_kind` is the backend classification, possibly heuristic. `smart_interface` denotes a reported SMART protocol. Neither proves physical transport, media or SMART availability. Capacity is in bytes. |
| `block_io` | Linux block counters for a verified device session. `read` and `write` each contain session bytes, kernel totals since registration/reset, and min, time-weighted average and max interval rates. |
| `smart` | Latest manual UDisks2 reading for the matching generation. Includes update and receipt times and ages, independent of system poll age. |
| `write_detector` | Passive session assessment for this drive. No sample history or process attribution. |

## Validity

Read each object's `state` separately. `valid` means the snapshot is usable
within that scope. Individual fields can still be null or partial.
`missing` means no SMART snapshot has been obtained. `unavailable` means
no usable source, failed request without a retained reading, unverified
identity, empty SMART cache or observation incompatible with current limits.
`stale` retains historical readings. A disconnected backend, unknown poll
age or age over three periods marks the snapshot stale. A repeated or
incomplete drive list also marks affected rows stale. Block statistics
can independently be stale after an interruption.

Elapsed time includes gaps and sleep. Rate coverage and busy coverage are
separate valid durations. Session bytes can include confirmed differences
across gaps. Rates exclude gaps and include measured idle intervals.
`gaps` counts interruptions and busy counter discontinuities.
`busy_clipped_intervals` counts busy durations clamped to interval length.
Busy is an estimate. Avoid adding totals across devices or namespaces.

## SMART

`partial` records source incompleteness (null if unknown), `truncated` the
source/cache limits. `cache_stale` records a failed refresh or loss of
continuity. Source change, cache staleness or either age reaching one hour
also marks SMART stale. Missing or future timestamps give null ages and
`unknown` freshness unless already stale or unavailable. A changed source
invalidates update time. Treat an empty cache as unavailable even if it
contains default values. Power-on duration is in seconds. Test status is
a known protocol enum or null. Remaining progress is a percentage.

* NVMe includes spare and threshold, endurance used (can exceed 100%),
  media errors, unsafe shutdowns, power cycles, error log count, controller
  busy minutes, host byte totals, composite temperature, warning and
  critical thresholds and minutes in those ranges. Up to eight sensor
  positions are meaningful only with `sensors_indexed` true. Warning codes
  are limited to 32 known-category or `unknown` entries. An empty warning
  list means none reported. Null means no report.
* ATA includes support, enablement, failing status, bad sectors and current
  and past failing attribute counts. Check `attributes_available` before
  interpreting an empty list. Up to 256 rows carry only numeric attribute
  ID, flags, normalized value, worst and threshold. Vendor meanings vary.
  Names, pretty values and raw data are excluded.

SMART Host Writes may span several namespaces over a controller lifetime.
Block counters and host totals cannot quantify physical NAND writes.
No field predicts remaining life or supplies an overall health score.

## Write detector

Modes are `off`, `card` and `alerts`. Off yields `disabled`. Sensitivity
is the selected low, normal or high profile. Absolute minima and multipliers
include overrides. The threshold is the greater of the minimum and the
multiplier times the baseline, fixed during an episode. Only the minimum
applies while learning. The baseline uses 15–60 eligible minutes.

The burst window covers 30 seconds. The sustained test needs eight elevated
minutes out of ten complete minutes. Check both coverage fields before using
rates. `uncertain` indicates an incomplete burst observation or incomplete
confirmation of an ongoing sustained signal. A valid burst can precede
full sustained coverage. Reasons can include `burst` and `sustained`.
Episodes are `idle`, `active` or `recovering`. An elevated rate alone
cannot identify the writer or establish whether the writes were useful.

## Privacy and saving

The encoder selects numeric fields, booleans and known categories. Only
a small allowlist of complete commercial model formats passes. Other models
are null, including free text with appended identifiers. No serial-derived
hashes, host or device names, network details, paths, process data, logs,
exception text, raw SMART responses or internal generation keys are emitted.
Hardware combinations, time and workload can still identify a system.

Only an explicit save writes diagnostics. A private temporary file in the
chosen directory is flushed and synced. New files require hard-link support
for atomic publication without overwriting a competing file. Confirmed
replacement uses atomic rename after rechecking the destination. Symlinks
and special files are rejected. Use a trusted directory. Atomic publication
does not guarantee survival of power loss. Qt can remember visited folders
in its standard file dialog settings. TempMon keeps no export history.
