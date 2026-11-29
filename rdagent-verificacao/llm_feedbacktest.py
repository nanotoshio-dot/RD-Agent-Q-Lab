"""Like the RD-Agent coder loop: run the model's code and send back only what RD-Agent could see.

RD-Agent has no ground truth for a new factor, so it can report crashes and output-format problems,
but not wrong values. A script with the right format and wrong values would be accepted.
"""

import json
import re
import sys
import time

sys.path.insert(0, "/tmp/mm_verify")
import llm_codetest as base  # noqa: E402  (loads the data and the truth once)

MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen2.5-coder:3b-8k"
RUNS, MAX_ROUNDS = 3, 4


def chat(messages):
    body = {"model": MODEL, "stream": False, "options": {"num_predict": 700}, "messages": messages}
    req = base.urllib.request.Request("http://localhost:11434/api/chat", data=json.dumps(body).encode(),
                                      headers={"Content-Type": "application/json"})
    return json.load(base.urllib.request.urlopen(req, timeout=1200))["message"]["content"]


for run in range(1, RUNS + 1):
    messages = [{"role": "system", "content": base.SYSTEM}, {"role": "user", "content": base.USER}]
    start, history = time.time(), []
    final = "nao corrigiu em 4 tentativas"
    for round_ in range(1, MAX_ROUNDS + 1):
        text = chat(messages)
        blocks = re.findall(r"```(?:python)?\n(.*?)```", text, flags=re.S)
        code = blocks[0] if blocks else text
        verdict = base.check(code)
        history.append(verdict)
        if verdict == "CORRETO":
            final = "CORRETO"
            break
        if verdict.startswith("valores errados"):
            final = "aceito pelo RD-Agent, mas com valores errados"
            break
        messages += [
            {"role": "assistant", "content": text},
            {"role": "user", "content": f"Your script was executed and checked. {base.check.feedback} Reply with the full corrected script."},
        ]
    print(json.dumps({"run": run, "rounds": len(history), "seconds": round(time.time() - start),
                      "final": final, "history": history}, ensure_ascii=False), flush=True)
