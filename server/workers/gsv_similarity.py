"""Helper run with GPT-SoVITS's own python (cwd = its folder): voice similarity scores.

python gsv_similarity.py <job.json>
job.json: {"refs": [wav, ...], "items": [wav, ...]}
Prints one line: @@{"type": "result", "data": {"<wav>": cosine similarity to the reference voice, ...}}

Uses the speaker-verification model GPT-SoVITS v2Pro ships (ERes2NetV2), so no extra download.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.getcwd(), "GPT_SoVITS"))

import librosa  # noqa: E402
import torch  # noqa: E402
from sv import SV  # noqa: E402


def main(job_path):
    job = json.load(open(job_path, encoding="utf-8"))
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    sv = SV(dev, dev == "cuda")

    def emb(path):
        y, _ = librosa.load(path, sr=16000)
        e = sv.compute_embedding3(torch.from_numpy(y).unsqueeze(0).to(dev)).float()
        return torch.nn.functional.normalize(e, dim=-1)[0]

    ref = torch.nn.functional.normalize(torch.stack([emb(p) for p in job["refs"]]).mean(0), dim=-1)
    out = {}
    for p in job["items"]:
        try:
            out[p] = round(float((emb(p) * ref).sum()), 4)
        except Exception as e:  # one bad file must not sink the rest
            print(f"skip {p}: {e}", flush=True)
    print("@@" + json.dumps({"type": "result", "data": out}), flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
