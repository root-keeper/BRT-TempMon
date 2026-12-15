"""Supplemental telemetry collectors strictly for metrics absent from Magpie."""

from tempmon.collectors.cpu_extra import CpuExtraCollector, CpuExtraData
from tempmon.collectors.disk_extra import DiskExtraCollector, DiskExtraData
from tempmon.collectors.gpu_xe_extra import GpuExtraCollector, GpuExtraData

__all__ = [
    "CpuExtraCollector",
    "CpuExtraData",
    "DiskExtraCollector",
    "DiskExtraData",
    "GpuExtraCollector",
    "GpuExtraData",
]
