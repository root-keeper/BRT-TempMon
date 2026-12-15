#!/usr/bin/env python3
"""Gate 1 verification script for standalone Magpie build & NNG/Protobuf IPC."""

from __future__ import annotations

import os
import signal
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from google.protobuf.json_format import MessageToDict  # noqa: E402
from tempmon.magpie_client import MagpieClient  # noqa: E402


def dump_msg(msg) -> dict:
    return MessageToDict(msg, preserving_proto_field_name=True)


def main() -> int:
    client = MagpieClient(minimal_warmup=True)
    try:
        client.start(timeout_s=8.0)
        print(f"[OK] Magpie started: pid={client.pid} url={client.socket_url}")

        # Let async GPU warmup settle and sample 3 ticks (1s apart)
        for tick in range(1, 4):
            time.sleep(1.0)
            cpu = client.get_cpu()
            gpus = client.get_gpus()
            mem = client.get_memory()
            disks = client.get_disks()
            fans = client.get_fans()

            print(f"\n=== TICK {tick} ===")
            print("CPU:", dump_msg(cpu))
            print(f"GPUs ({len(gpus)}):")
            for gid, gpu in gpus.items():
                print(f"  [{gid}]:", dump_msg(gpu))
            print("MEMORY:", {
                "mem_total": mem.mem_total,
                "mem_free": mem.mem_free,
                "mem_available": mem.mem_available,
                "buffers": mem.buffers,
                "cached": mem.cached,
                "swap_total": mem.swap_total,
                "swap_free": mem.swap_free,
                "zswap": mem.zswap,
                "zswapped": mem.zswapped,
                "zram_orig_size": mem.zram_orig_size,
                "zram_compr_size": mem.zram_compr_size,
                "zram_mem_used": mem.zram_mem_used,
            })
            print(f"DISKS ({len(disks)}):")
            for d in disks:
                print(f"  [{d.id}]:", dump_msg(d))
            print(f"FANS ({len(fans)}):")
            for f in fans:
                print(" ", dump_msg(f))

        # Test SMART on NVMe only (safe, non-rotational)
        for d in client.get_disks():
            if d.id.startswith("nvme"):
                smart = client.get_disk_smart(d.id)
                print(f"\nNVMe SMART [{d.id}]:", dump_msg(smart) if smart else None)

        # Test crash recovery (SIGKILL Magpie and verify automatic restart)
        old_pid = client.pid
        assert old_pid is not None
        print(f"\n[TEST] Killing Magpie pid={old_pid} with SIGKILL...")
        os.kill(old_pid, signal.SIGKILL)
        time.sleep(0.2)
        cpu_after = client.get_cpu()
        new_pid = client.pid
        assert new_pid is not None and new_pid != old_pid
        assert client.restart_count >= 1
        print(
            f"[OK] Crash recovery verified: old_pid={old_pid} -> new_pid={new_pid}, "
            f"restarts={client.restart_count}, cpu_usage={cpu_after.total_usage_percent:.1f}%"
        )

        # Test second simultaneous independent Magpie instance (no socket conflict)
        client2 = MagpieClient(minimal_warmup=True)
        try:
            client2.start(timeout_s=8.0)
            assert client2.pid != client.pid
            assert client2.socket_url != client.socket_url
            mem2 = client2.get_memory()
            assert mem2.mem_total > 0
            print(
                f"[OK] Simultaneous second Magpie instance verified: "
                f"pid2={client2.pid} url2={client2.socket_url}"
            )
        finally:
            client2.stop()

    finally:
        client.stop()
        print("\n[OK] Magpie stopped cleanly.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
