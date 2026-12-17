from worker.model_runner import runner
class InferenceService(
    inference_pb2_grpc.InferenceServiceServicer
):

    def Generate(self, request, context):

        # Validate prompt
        if not request.prompt or not request.prompt.strip():
            context.set_code(grpc.StatusCode.INVALID_ARGUMENT)
            context.set_details("Prompt cannot be empty")
            return inference_pb2.GenerateResponse()

        try:
            # Existing model inference
            result = runner.generate(request.prompt)

            return inference_pb2.GenerateResponse(
                output=result["output"],
                backend=result["backend"],
                worker_id=WORKER_ID
            )

        except Exception as exc:
            context.set_code(grpc.StatusCode.INTERNAL)
            context.set_details("Inference failed")
            return inference_pb2.GenerateResponse()

    def Health(self, request, context):

        return inference_pb2.HealthResponse(
            status="online",
            worker_id=WORKER_ID
        )


def serve():
    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=10)
    )

    inference_pb2_grpc.add_InferenceServiceServicer_to_server(
        InferenceService(),
        server
    )

    port = int(os.getenv("GRPC_PORT", "50051"))
    server.add_insecure_port(f"[::]:{port}")

    server.start()
    print(f"{WORKER_ID} gRPC server running on port {port}")

    server.wait_for_termination()


if __name__ == "__main__":
    serve()