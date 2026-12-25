"""Decode both directions with independent proto2 descriptor pools."""
import unittest

from google.protobuf import descriptor_pb2, descriptor_pool, message_factory
from tempmon.proto import common_pb2, disks_pb2


class DiskWire(unittest.TestCase):
    def test_legacy_and_current(self):
        old = descriptor_pb2.FileDescriptorProto.FromString(disks_pb2.DESCRIPTOR.serialized_pb)
        for msg in list(old.message_type):
            if msg.name == "IoSample":
                old.message_type.remove(msg)
            elif msg.name == "Disk":
                msg.field.remove(next(f for f in msg.field if f.number == 21))
            elif msg.name == "DisksResponse":
                listing = next(m for m in msg.nested_type if m.name == "DiskList")
                del listing.field[1:]
        pool = descriptor_pool.DescriptorPool()
        pool.AddSerializedFile(common_pb2.DESCRIPTOR.serialized_pb)
        pool.Add(old)
        desc = pool.FindMessageTypeByName("magpie.disks.DisksResponse")
        legacy = (message_factory.GetMessageClass(desc) if hasattr(message_factory, "GetMessageClass")
                  else message_factory.MessageFactory(pool).GetPrototype(desc))
        new = disks_pb2.DisksResponse()
        new.disks.complete = True
        disk = new.disks.disks.add(id="sda", rx_bytes_total=2**60+1)
        for name in disk.FindInitializationErrors():
            setattr(disk, name, disk.DESCRIPTOR.fields_by_name[name].default_value)
        disk.io_sample.valid = True
        disk.io_sample.io_ticks_ms = 0
        decoded = legacy.FromString(new.SerializeToString())
        self.assertTrue(decoded.IsInitialized())
        self.assertEqual(decoded.disks.disks[0].rx_bytes_total, 2**60+1)
        decoded.DiscardUnknownFields()
        back = disks_pb2.DisksResponse.FromString(decoded.SerializeToString())
        self.assertTrue(back.IsInitialized())
        self.assertFalse(back.disks.HasField("complete"))
        self.assertFalse(back.disks.disks[0].HasField("io_sample"))
        self.assertEqual(back.disks.disks[0].id, "sda")
