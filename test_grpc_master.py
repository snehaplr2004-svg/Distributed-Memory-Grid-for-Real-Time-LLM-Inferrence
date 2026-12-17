
from master.grpc_client import GRPCWorkerClient


workers = [
    GRPCWorkerClient("localhost:50051"),
    GRPCWorkerClient("localhost:50052")
]

for worker in workers:

    print("\nChecking:", worker.worker_address)

    try:
        health = worker.health()
        print("Health:", health)

        result = worker.generate(
            prompt="Distributed artificial intelligence is"
        )

        print("Worker:", result["worker_id"])
        print("Backend:", result["backend"])
        print("Output:", result["output"])

    except Exception as exc:
        print("Worker error:", exc)

    finally:
        worker.close()
