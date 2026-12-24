# Changelog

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
