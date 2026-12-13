import unittest,struct
from unittest.mock import Mock
from host.bench_client import BenchClient,ProtocolError
class TestFeedback(unittest.TestCase):
 def setUp(self):
  self.b=BenchClient();self.b._request_payload=Mock(return_value=struct.pack('<BHHHH',1,512,511,2048,64))
 def test_target(self):
  self.assertEqual(self.b.regulate(3,2500),(1,512,511,2048,64));self.b._request_payload.assert_called_once_with(64,bytes.fromhex('03 c4 09 88 13 40 00'))
 def test_stop(self):
  self.b.regulator_stop(4);self.b._request_payload.assert_called_once_with(64,b'\x04')
 def test_status(self):
  self.b.regulator_status(3);self.b._request_payload.assert_called_once_with(65,b'\x03')
 def test_limits(self):
  for args in [(2,5),(3,5001),(4,-1),(4,500,2800),(4,500,5000,0),(3,500,5000,513)]:
   with self.assertRaises(ValueError):self.b.regulate(*args)
  self.b._request_payload.assert_not_called()
 def test_length(self):
  self.b._request_payload.return_value=b''
  with self.assertRaises(ProtocolError):self.b.regulator_status(3)
