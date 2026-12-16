# Distributed Memory Grid for Real-Time LLM Inference

A clean, beginner-friendly prototype of a distributed LLM inference platform. A FastAPI master coordinates worker nodes, monitors their health, and routes generation requests. The included dashboard gives the project a professional control-panel interface.

## What this prototype demonstrates

- Master/worker architecture using HTTP APIs
- Worker registration through configured URLs and health checks
- Round-robin request routing
- Generation requests through a dashboard or REST API
- Worker health and request statistics in the dashboard
- Mock inference for reliable local testing
- Optional Hugging Face model inference on CPU

> Scope note: this is a working orchestration prototype, not production-grade distributed tensor parallelism. It does not implement NCCL, multi-GPU tensor sharding, continuous batching, paged KV cache, or production fault-tolerant scheduling.

## Requirements

- Windows 10/11, macOS, or Linux
- Python 3.10 or newer
- PyCharm or VS Code
- Internet connection for installing Python packages