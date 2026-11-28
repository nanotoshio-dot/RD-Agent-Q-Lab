# Docker run diagnosis, 2026-11-28

`rdagent fin_quant` on China (CSI300) with `MODEL_CoSTEER_ENV_TYPE=docker`, a local `qwen2.5-coder:7b-8k`,
CPU only. All results are backtests; nothing was traded.

## Findings

1. `StopIteration` in `rdagent/utils/env.py`: `get_model_env()` in `model_coder/conf.py` replaced the default
   Docker volumes with `{}` when no extra volumes were given. Fix: `extra_volumes: Optional[dict] = None` and
   update only when volumes are given. The default `~/.qlib -> /root/.qlib` mount is kept.
2. Run of 2026-11-27 (log `2026-11-27_19-33-48`): loop 0 reached the Qlib backtest and failed after 14 s. The
   image `local_qlib:latest` has MLflow 3.18.0 (the Dockerfile does not pin it), which refuses the file store:
   `MlflowException ... set MLFLOW_ALLOW_FILE_STORE=true`. The loop recorded the exception, the feedback was
   written without an LLM call and the decision was False. That loop has no experimental result.
3. A run started at 14:37 was cut during its first coding call, before any backtest.

## Fix without a code or image change

```bash
export QLIB_DOCKER_ENV_DICT='{"MLFLOW_ALLOW_FILE_STORE":"true"}'
```

Checked: `QlibDockerConf().env_dict` returns it, and a throwaway container of the image creates an MLflow
experiment when `MLFLOW_ALLOW_FILE_STORE=true`.

## Timing (CPU, 7B model)

Hypothesis about 8 min, experiment about 7 min, coding about 11 min (3 calls): about 27 min per loop before
the backtest starts.

## Open points

- The result of a full loop with the variable set is pending.
- `QlibDockerConf.running_timeout_period` is 600 s; a CPU backtest may exceed it. Not changed.
- Alternative to the variable: pin MLflow in the Dockerfile (needs an image rebuild).
- The `conf.py` fix above was applied on the local machine and is not part of this commit.
