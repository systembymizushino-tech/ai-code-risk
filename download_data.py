"""Downloads the EvalPlus problems and the published AI solutions into data/ (about 180 MB)."""
import urllib.request
from pathlib import Path
from risk.dataset import MODELS

Path("data").mkdir(exist_ok=True)
BASE = "https://github.com/evalplus/"
files = {"HumanEvalPlus.jsonl.gz": BASE + "humanevalplus_release/releases/download/v0.1.10/HumanEvalPlus.jsonl.gz"}
files |= {f"{m}_temp_0.8.zip": BASE + f"evalplus/releases/download/v0.1.0/{m}_temp_0.8.zip" for m in MODELS}
for name, url in files.items():
    path = Path("data", name)
    if not path.exists():
        print("Downloading", name)
        urllib.request.urlretrieve(url, path.with_suffix(".part"))
        path.with_suffix(".part").rename(path)
