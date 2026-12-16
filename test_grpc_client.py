import grpc

from proto import inference_pb2
from proto import inference_pb2_grpc


def test_worker(address):
    print(f"\nConnecting to {address}...")

    try:
        with grpc.insecure_channel(address) as channel:
            stub = inference_pb2_grpc.InferenceServiceStub(channel)

            # Check worker health
            health = stub.Health(
                inference_pb2.HealthRequest(),
                timeout=10
            )

            print("Health:", health.status)
            print("Worker ID:", health.worker_id)
            print("Backend:", health.backend)

            # Send a generation request
            response = stub.Generate(
                inference_pb2.GenerateRequest(
                    prompt="Artificial intelligence is",
                    max_new_tokens=30,
                    temperature=0.7
                ),
                timeout=120
            )

            print("Generated output:", response.output)
            print("Response backend:", response.backend)
            print("Response worker:", response.worker_id)

    except grpc.RpcError as error:
        print("gRPC error:", error.code())
        print("Details:", error.details())


if __name__ == "__main__":
    test_worker("localhost:50051")
    test_worker("localhost:50052")

