# Running the LLM steps on the UPM JupyterHub server

The university model (Qwen3.6-27B, GGUF, served by llama.cpp's `llama-server`) is only
reachable from inside the JupyterHub server, at `http://localhost:8080`. So the LLM steps
run **on the server**, and the results come back to the laptop as small files.
Only domain names go to the server: no IPs, MACs or device ids.

## One-time setup (server terminal)

```bash
conda activate ~/envs/tfg
cd ~
git clone https://github.com/victortab21/KASTELL.git
cd KASTELL
pip install -e .
```

## Settings

KASTELL reads them from the environment or `.env`. On the server:

```
LLM_BASE_URL=http://localhost:8080/v1
LLM_API_KEY=
LLM_MODEL=qwen3.6-27b-Q4_K_M   # llama-server ignores it; KASTELL uses it as a label
LLM_JSON_MODE=json_schema      # llama.cpp turns the schema into a grammar: always valid JSON
LLM_MAX_TOKENS=4096
LLM_BATCH_SIZE=20
LLM_TIMEOUT=600               # a 27B model on the server can be slow
```

## A. Evaluation, one row per quantisation level

On the laptop: fill in `eval/labels.csv`, commit and push. On the server, inside `tmux`:

```bash
cd ~/KASTELL && git pull
bash scripts/eval_quant_levels.sh Q8_0 Q4_K_M Q2_K
cat eval/results.md
```

Copy the new rows of `eval/results.md` back into the laptop's copy (or commit from the
server if git is configured there).

## B. Classify the synthetic dataset with the real model

```bash
llama-server -m ~/models_q/qwen3.6-27b/qwen3.6-27b-Q4_K_M.gguf -ngl 99 -c 8192 -np 1 --port 8080 &
curl http://localhost:8080/health
cp .env.example .env   # then set the values above with nano .env
kastell capture import-jsonl examples/sample_capture.jsonl
kastell classify run
kastell classify export examples/domain_labels.jsonl
```

That replaces the hand-written labels with the model's. Bring the file to the laptop and
load it with `kastell classify seed`.

Files edited on Windows may need `sed -i 's/\r$//' <file>` before running them here.
