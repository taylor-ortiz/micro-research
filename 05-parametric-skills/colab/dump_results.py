from pathlib import Path

p = Path("/content/05-parametric-skills/data/colab_qwen3_8b_results.json")
print("EXISTS:", p.exists(), "SIZE:", p.stat().st_size if p.exists() else 0)
if p.exists():
    print("<<<JSON_START>>>")
    print(p.read_text(encoding="utf-8"))
    print("<<<JSON_END>>>")
