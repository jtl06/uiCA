#!/usr/bin/env python3
"""pp.py MODEL_DIR PATCH.json|- OUT.json [JOBS [HEX.json]]: ZEN3 predictions of one model tree for the round-12 probes (hex.json of pb.py build, default pb1/hex.json), each at its pad. PATCH: {"config": {attribute: value}}."""
import contextlib, io, json, os, sys
from multiprocessing import Pool
G = {}
def init(model, patch):
    sys.path.insert(0, model); os.chdir(model)
    import xed, uiCA
    from microArchConfigs import MicroArchConfigs
    cfg = MicroArchConfigs["ZEN3"]
    for k, v in patch.get("config", {}).items():
        assert hasattr(cfg, k), k
        setattr(cfg, k, v)
    G.update(xed=xed, uiCA=uiCA, cfg=cfg)
def one(job):
    n, h = job
    try:
        d = G["xed"].disasHex(h["hex"].upper(), chip=G["cfg"].XEDName)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return n, float("%.2f" % G["uiCA"].runSimulation(d, G["cfg"], h["pad"] % 64, "diff", False, False, False, 10, 500))
    except BaseException as e:
        return n, None
if __name__ == "__main__":
    model, patchf, out = sys.argv[1:4]
    patch = json.load(open(patchf)) if patchf != "-" else {}
    H = json.load(open("" + (sys.argv[5] if len(sys.argv) > 5 else "pb1/hex.json") + ""))
    with Pool(int(sys.argv[4]) if len(sys.argv) > 4 else 14, initializer=init, initargs=(os.path.abspath(model), patch)) as p:
        res = dict(p.imap_unordered(one, sorted(H.items(), key=lambda t: -len(t[1]["hex"])), chunksize=4))
    json.dump(res, open(out, "w")); print(len(res), "probes,", sum(v is None for v in res.values()), "failed ->", out)
