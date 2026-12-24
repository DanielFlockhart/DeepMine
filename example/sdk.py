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
        print(json.dumps({**action, "tick": observation["tick"]}, allow_nan=False), flush=True)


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
        return MessageToDict(self.call(x, timeout=360))

    def reset(self, scenario=0, seed=1):
        return self.request(reset=scenario, seed=seed)

    def step(self, left, right):
        return self.request(actions=[left, right])
