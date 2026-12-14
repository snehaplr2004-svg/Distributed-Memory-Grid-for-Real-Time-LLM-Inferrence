from concurrent import futures
import os
import grpc

from proto import inference_pb2
from proto import inference_pb2_grpc
from worker.model_runner import runner


WORKER_ID = os.getenv("WORKER_ID", "Worker")


class InferenceService(inference_pb2_grpc.InferenceServiceServicer):

    def Health(self, request, context):
        return inference_pb2.HealthResponse(
            status="ok",
            worker_id=WORKER_ID,
            backend=runner.backend
        )

    def Generate(self, request, context):
        try:
            print(f"\n{WORKER_ID} received a gRPC request")
            print("Prompt:", request.prompt)

            result = runner.generate(
                request.prompt,
                request.max_new_tokens,
                request.temperature
            )

            return inference_pb2.GenerateResponse(
                output=result["output"],
                backend=result["backend"],
                worker_id=WORKER_ID
            )