"""Real iterator with incoming fake UART bytes; no physical port."""
import struct
import unittest
from host.bench_client import BenchClient,Frame,encode_frame

class IncomingTransport:
    is_open=True
    def __init__(self, data):self.data=bytearray(data)
    def read(self,n=1):
        value=bytes(self.data[:n]);del self.data[:n];return value
    def write(self,_):raise AssertionError('Iterator must not send ADC requests')
    def close(self):self.is_open=False

class StreamIteratorTests(unittest.TestCase):
    def test_buffered_read_preserves_following_frames_after_invalid_one(self):
        class Buffered(IncomingTransport):
            @property
            def in_waiting(self):
                return len(self.data)
        wire = bytes([1, 0]) + b''.join(
            encode_frame(Frame(3, 0, 0xa0, struct.pack('<BBIIhB', 5, ch, idx, 123, 42, 0)))
            for idx, ch in enumerate((6, 7)))
        transport = Buffered(wire)
        with BenchClient(transport=transport, boot_wait=0) as client:
            samples = client.iter_events(count=2, duration=0.1)
            self.assertEqual(next(samples).channel, 6)
            self.assertFalse(transport.data)
            self.assertEqual(next(samples).channel, 7)
            self.assertEqual(client.bad_frames, 1)

    def test_count_only_blocks_for_uart_instead_of_nonblocking_spin(self):
        data=b''.join(encode_frame(Frame(3,0,0xa0,struct.pack('<BBIIhB',5,channel,index,1000*index,123,0))) for index,channel in enumerate((6,7),1))
        with BenchClient(transport=IncomingTransport(data),boot_wait=0) as client:
            original=client.get_event
            def checked_wait(timeout=None):
                self.assertIsNotNone(timeout,'Count-only iteration must read UART with a finite wait')
                self.assertGreater(timeout,0)
                return original(timeout)
            client.get_event=checked_wait
            values=list(client.iter_events(count=2))
            self.assertEqual([s.channel for s in values],[6,7])
            self.assertEqual([s.sample_number for s in values],[1,2])

if __name__=='__main__':unittest.main()
