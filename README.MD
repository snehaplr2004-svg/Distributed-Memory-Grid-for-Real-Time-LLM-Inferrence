## 1. Open the project

Extract the ZIP. In PyCharm, open the folder named `distributed-llm-grid`.

Open the PyCharm Terminal in that folder. Confirm that `dir` (Windows) or `ls` (macOS/Linux) shows `requirements.txt`, `master`, `worker`, and `dashboard`.

## 2. Create a virtual environment

Windows:
```powershell
python -m venv .venv
.venv\Scripts\activate
```

macOS/Linux:
```bash
python3 -m venv .venv
source .venv/bin/activate
```