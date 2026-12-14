 except Exception as exc:
            context.set_code(grpc.StatusCode.INTERNAL)
            context.set_details(str(exc))
            return inference_pb2.GenerateResponse()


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
