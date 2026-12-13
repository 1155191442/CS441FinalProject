"""Common interface. Every model: fit(texts, labels, val_texts, val_labels) -> self,
predict_proba(texts) -> np.ndarray of P(label=1), save(dir), load(dir)."""
import json
from pathlib import Path


class BaseModel:
    name = "base"

    def __init__(self, **params):
        self.params = params

    def fit(self, texts, labels, val_texts=None, val_labels=None):
        raise NotImplementedError

    def predict_proba(self, texts):
        raise NotImplementedError

    def save(self, out_dir):
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "params.json").write_text(json.dumps({"model": self.name, **self.params}, indent=2))
        self._save(out_dir)

    @classmethod
    def load(cls, out_dir):
        out_dir = Path(out_dir)
        params = json.loads((out_dir / "params.json").read_text())
        params.pop("model", None)
        m = cls(**params)
        m._load(out_dir)
        return m

    def _save(self, out_dir):
        raise NotImplementedError

    def _load(self, out_dir):
        raise NotImplementedError
