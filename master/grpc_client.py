
import os
import grpc

from proto import inference_pb2
from proto import inference_pb2_grpc


class GRPCWorkerClient:

    def __init__(self, worker_address):

        self.worker_address = worker_address

        self.channel = grpc.insecure_channel(
            worker_address
        )

        self.stub = inference_pb2_grpc.InferenceServiceStub(
            self.channel
        )

    def generate(self, prompt, timeout=None):

        if timeout is None:
            timeout = float(
                os.getenv("GRPC_TIMEOUT", "30")
            )

        request = inference_pb2.GenerateRequest(
            prompt=prompt
        )

        response = self.stub.Generate(
            request,
            timeout=timeout
        )

        return {
            "output": response.output,
            "backend": response.backend,
            "worker_id": response.worker_id
        }

    def health(self, timeout=5):

        request = inference_pb2.HealthRequest()

        response = self.stub.Health(
            request,
            timeout=timeout
        )

        return {
            "status": response.status,
            "worker_id": response.worker_id
        }

    def close(self):
        self.channel.close()
