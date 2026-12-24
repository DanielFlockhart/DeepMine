"""Optional agent helpers, independent of any ML framework."""

import json
import sys
from pathlib import Path


def metric(**values):
    print("DM_METRIC " + json.dumps(values, allow_nan=False), flush=True)


def freeze(data: bytes):
    temp = Path("/output/model.tmp")
    temp.write_bytes(data)
    temp.replace("/output/model")


def serve(policy):
    print("READY", flush=True)
    for line in sys.stdin:
        observation = json.loads(line)
        action = policy(observation)
        print(json.dumps(action, allow_nan=False), flush=True)


def _from_struct(value):
    # All numeric fields on a v2 screen are integers. Struct represents them
    # as doubles, which otherwise makes hotbar and cursor indexing fail.
    if isinstance(value, dict):
        return {key: _from_struct(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_from_struct(item) for item in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


class Practice:
    def __init__(self):
        import grpc
        from google.protobuf.struct_pb2 import Struct

        self.channel = grpc.insecure_channel(
            "unix:/practice/game.sock", options=[("grpc.max_receive_message_length", 32 << 20)]
        )
        self.call = self.channel.unary_unary(
            "/deepmine.Practice/Play",
            request_serializer=Struct.SerializeToString,
            response_deserializer=Struct.FromString,
        )

    def request(self, **fields):
        from google.protobuf.json_format import MessageToDict
        from google.protobuf.struct_pb2 import Struct

        x = Struct()
        x.update(fields)
        return _from_struct(MessageToDict(self.call(x, timeout=360)))

    def reset(self, scenario=0):
        return self.request(reset=scenario)

    def step(self, action):
        return self.request(action=action)
