
import json, math, os, pathlib, re, sys
exp = json.load(open(os.environ.get("NP_EXPECTED", "/tests/expected.json")))
art = pathlib.Path(os.environ.get("NP_ARTIFACTS", "/logs/artifacts"))
cands = [art / "answer.json", *art.rglob("answer.json"), pathlib.Path(os.environ.get("NP_APP_ANSWER", "/app/answer.json"))]
got, reward = None, 0.0
for p in cands:
    if p.is_file():
        try:
            got = json.loads(p.read_text())["answer"]; break
        except Exception as e:
            print("unreadable answer file", p, e)
t, a = exp["answer_type"], exp["answer"]
def num(x):
    if isinstance(x, (int, float)): return float(x)
    m = re.search(r"-?\d+(?:\.\d+)?", str(x).replace(",", ""))
    return float(m.group()) if m else None
if got is None:
    reward = 0.0
elif t == "abstain":
    s = str(got).lower()
    reward = 1.0 if ("cannot" in s or "can't" in s or "not determin" in s or "unknown" in s) else 0.0
elif t in ("number", "int"):
    g = num(got)
    reward = 1.0 if g is not None and abs(g - float(a)) <= float(exp["tolerance"]) + 1e-9 else 0.0
elif t == "yesno":
    reward = 1.0 if str(got).strip().lower().startswith(str(a)) else 0.0
else:
    reward = 1.0 if str(got).strip().upper() == str(a).upper() else 0.0
out = pathlib.Path(os.environ.get("NP_REWARD", "/logs/verifier/reward.txt"))
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(str(reward))
print("expected", a, "got", got, "reward", reward)
