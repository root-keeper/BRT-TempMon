# Changelog

## Linux 2.1.0 — Storage & Telemetry Update

### Storage

- Expand Statistics separately for each drive. Inspect session bytes, kernel
  counters, minimum, time-weighted average and maximum rates, busy time,
  coverage and gaps. Reset a session without touching kernel counters.
- Read SMART on demand from UDisks2. Inspect source age, available NVMe
  warning and endurance information, temperature limits, ATA status and
  attribute rows. Reopening uses the in-memory copy. No automatic SMART
  refresh or self-test is scheduled.
- Use passive block counters, cached temperatures and mount metadata.
  Skip direct drive sensor probes and partition usage scans. A missing
  reading can leave a gap. Standby behavior depends on the system.
- Optionally flag elevated writes over 30 seconds or eight of ten minutes.
  Choose card display or notifications, adjust sensitivity and override
  thresholds per drive in memory. Detection starts disabled. Slow writes
  and gaps can escape detection. A warning identifies neither a process
  nor a hardware fault.
- Preview a JSON snapshot for one or all drives from the tray. Direct
  identifiers are omitted. Review remaining details before sharing.
  New files require hard links. Symbolic links are rejected.

### Telemetry and reliability

- Check each GPU temperature independently and show the hottest available
  GPU in the tray. Mark connection loss and show the age of cached values.
- Limit Xe detail collection to expanded cards. Skip extra client scans and
  fan requests when hidden. Fan lookup errors leave temperature checks active.
- Validate optional I/O samples and device generations. Discard incomplete
  Protobuf replies before missing fields can appear as zero. Handle a failed
  Magpie relaunch through the normal telemetry error and retry path.
- Keep existing Linux preferences and the bundled Magpie 1.2.0 upstream pin.
  The local storage patch extends the protocol with optional fields.
  Windows remains at 2.0.0.

## Linux 2.0.1

- Switch between English, Russian and the system language in Settings.
  The selection persists across sessions and takes effect immediately.
- Keep disk details and the SMART button visible across refreshes.
  Identify the last SMART self-test and show interpreted ATA values with their units.
- Handle temporarily unavailable Intel Xe sensors and non-finite readings.
  Resume display on the next valid sample.
- Close failed IPC connections and stop the private Magpie process before quitting.
  Closing the window now exits when minimizing to the tray is disabled.
- Use the installed launcher for Debian autostart. Removing source integration
  no longer terminates processes by command-line pattern.
- Support both NNG 1 and 2 and derive Debian library requirements from the target binary.

The experimental Windows version remains at 2.0.0.
