
from master.grpc_client import GrpcWorkerClient

workers = [
    GrpcWorkerClient("localhost:50051"),
    GrpcWorkerClient("localhost:50052")
]

for worker in workers:
    print("\nChecking:", worker.address)

    print("Health:", worker.health())

    result = worker.generate(
        prompt="Distributed artificial intelligence is",
        max_new_tokens=30,
        temperature=0.7
    )

    print("Worker:", result["worker_id"])
    print("Backend:", result["backend"])
    print("Output:", result["output"])
