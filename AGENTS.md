# LM STUDIO LOCAL ENSEMBLE — AGENTS.md

## Task Protocol

1. Read AGENTS.md and SKILL.md for context
2. Form plan with timeline
3. Report after each step → wait for approval

## Running

```bash
python scripts/run_ensemble.py "task description"
```

## Arbiter Priority

1. minimax-m3:cloud (Ollama)
2. qwen3-coder:480b-cloud (Ollama)
3. nemotron-3-ultra-free (OpenCode Zen)

## Project Structure

```
F:/LM-STUDIO-LOCAL-ENSEMBLE/
├── scripts/
│   ├── run_ensemble.py       # Main ensemble runner
│   ├── test_lm.py            # Single model test
│   └── test_lm_v2.py         # Updated test script
├── test_results/             # Metrics from first tests
├── test_results_v2/          # Metrics from retests
├── references/
│   └── super_max_run.py      # SUPER-MAX reference
├── SKILL.md
├── README.md
├── ARCHITECTURE.md
├── TEST_REPORT.md
├── DEVELOPMENT_LOG.md
├── AGENTS.md
├── LICENSE
└── .gitignore
```
