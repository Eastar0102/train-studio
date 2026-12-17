"""Helper run with GPT-SoVITS's own python: build a SoVITS starting point for continued training.

python gsv_start_weights.py <base_full_s2G.pth> <trained_weights.pth> <out.pth>

GPT-SoVITS saves finished SoVITS weights without the posterior encoder (enc_q), which only
training needs, and with a 2-byte version tag in place of the zip "PK" header. Starting a new
run from such a file would leave enc_q random and wreck the voice, so take enc_q (and anything
else missing) from the full base model and everything else from the trained weights.
Files are unpickled with an allowlist (tensors, OrderedDict, GPT-SoVITS's plain settings
object), never arbitrary code: GPT-SoVITS's runtime torch (2.0) cannot allowlist classes for
weights_only, and imported weights from elsewhere can reach this path too.
"""
import io
import pickle
import sys
import types

import torch

SAFE = {("collections", "OrderedDict"), ("torch._utils", "_rebuild_tensor_v2"), ("torch._utils", "_rebuild_tensor"),
        ("torch._utils", "_rebuild_parameter"), ("torch", "Size"), ("torch", "float16"), ("torch", "float32"),
        ("torch", "bfloat16"), ("builtins", "set"), ("builtins", "frozenset")}


class _Settings:
    """Stand-in for GPT-SoVITS's HParams (a plain attribute bag): keeps the data, runs nothing."""

    def __init__(self, *a, **k):
        pass

    def __setstate__(self, state):
        if isinstance(state, dict):
            self.__dict__.update(state)


class _Unpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if (module, name) in SAFE:
            return super().find_class(module, name)
        if name == "HParams":
            return _Settings
        raise pickle.UnpicklingError(f"허용하지 않는 항목이 들어 있습니다: {module}.{name}")


_safe_pickle = types.SimpleNamespace(Unpickler=_Unpickler, load=lambda f, **kw: _Unpickler(f, **kw).load(),
                                     __name__="safe_pickle")


def load(path):
    raw = open(path, "rb").read()
    if raw[:2] != b"PK":
        raw = b"PK" + raw[2:]
    return torch.load(io.BytesIO(raw), map_location="cpu", pickle_module=_safe_pickle)


def main(base_path, trained_path, out_path):
    base = load(base_path)["weight"]
    trained = load(trained_path)["weight"]
    merged, taken = {}, 0
    for k, v in base.items():
        t = trained.get(k)
        if t is not None and t.shape == v.shape:
            merged[k] = t.to(v.dtype)
            taken += 1
        else:
            merged[k] = v
    torch.save({"weight": merged}, out_path)
    print(f"start weights: {taken} from the trained model, {len(base) - taken} from the base model", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
