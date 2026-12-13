"""Proposed approach: DistilBERT + classification head, fine-tuned end to end.

Plain torch loop (no Trainer) so it behaves the same on CUDA, Apple MPS and CPU. Early stopping on
validation AUROC, evaluated `evals_per_epoch` times per epoch; the best weights are kept.
"""
import numpy as np
import torch
from torch.utils.data import DataLoader, Dataset
from tqdm.auto import tqdm
from transformers import AutoConfig, AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

from ..metrics import auroc
from .base import BaseModel


def pick_device():
    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


class _DS(Dataset):
    def __init__(self, enc, labels=None):
        self.enc, self.labels = enc, labels

    def __len__(self):
        return len(self.enc["input_ids"])

    def __getitem__(self, i):
        item = {k: torch.tensor(v[i]) for k, v in self.enc.items()}
        if self.labels is not None:
            item["labels"] = torch.tensor(int(self.labels[i]))
        return item


class BertModel(BaseModel):
    name = "bert"

    def __init__(self, pretrained="distilbert-base-uncased", max_len=256, batch_size=16, lr=2e-5,
                 epochs=3, warmup=0.1, weight_decay=0.01, dropout=0.1, evals_per_epoch=2,
                 patience=3, seed=0, max_steps=None, **kw):
        super().__init__(pretrained=pretrained, max_len=max_len, batch_size=batch_size, lr=lr,
                         epochs=epochs, warmup=warmup, weight_decay=weight_decay, dropout=dropout,
                         evals_per_epoch=evals_per_epoch, patience=patience, seed=seed, max_steps=max_steps)
        self.device = pick_device()
        self.tok = AutoTokenizer.from_pretrained(pretrained)
        self.model = None
        self.history = []

    def _encode(self, texts):
        return self.tok([str(t) for t in texts], truncation=True, max_length=self.params["max_len"],
                        padding="max_length")

    def _new_model(self):
        p = self.params
        cfg = AutoConfig.from_pretrained(p["pretrained"], num_labels=2)
        for key in ("seq_classif_dropout", "classifier_dropout", "hidden_dropout_prob"):
            if hasattr(cfg, key):
                setattr(cfg, key, p["dropout"])
        m = AutoModelForSequenceClassification.from_pretrained(p["pretrained"], config=cfg)
        return m.to(self.device)

    def fit(self, texts, labels, val_texts=None, val_labels=None):
        p = self.params
        torch.manual_seed(p["seed"]); np.random.seed(p["seed"])
        self.model = self._new_model()
        if self.device.type == "cuda":
            torch.cuda.reset_peak_memory_stats()
        train_dl = DataLoader(_DS(self._encode(texts), np.asarray(labels)), batch_size=p["batch_size"], shuffle=True)
        total = p["max_steps"] or len(train_dl) * p["epochs"]
        opt = torch.optim.AdamW(self.model.parameters(), lr=p["lr"], weight_decay=p["weight_decay"])
        sched = get_linear_schedule_with_warmup(opt, int(p["warmup"] * total), total)
        eval_every = max(1, len(train_dl) // p["evals_per_epoch"])
        best, best_state, bad, step = -1.0, None, 0, 0
        self.history = []
        self.model.train()
        for epoch in range(p["epochs"]):
            for batch in tqdm(train_dl, desc=f"epoch {epoch + 1}/{p['epochs']}", leave=False):
                batch = {k: v.to(self.device) for k, v in batch.items()}
                loss = self.model(**batch).loss
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.model.parameters(), 1.0)
                opt.step(); sched.step(); opt.zero_grad()
                step += 1
                if val_texts is not None and (step % eval_every == 0 or step == total):
                    va = auroc(val_labels, self.predict_proba(val_texts))
                    self.history.append({"step": step, "epoch": step / len(train_dl), "loss": float(loss), "val_auroc": va})
                    print(f"  step {step:>5}  epoch {step / len(train_dl):.2f}  loss {float(loss):.3f}  val AUROC {va:.4f}")
                    if va > best:
                        best, bad = va, 0
                        best_state = {k: v.detach().cpu().clone() for k, v in self.model.state_dict().items()}
                    else:
                        bad += 1
                    self.model.train()
                    if bad >= p["patience"]:
                        print("  early stop"); break
                if step >= total:
                    break
            if bad >= p["patience"] or step >= total:
                break
        if best_state is not None:
            self.model.load_state_dict(best_state)
        self.best_val_auroc = best
        on_gpu = self.device.type == "cuda"
        self.compute = {"device": torch.cuda.get_device_name(0) if on_gpu else self.device.type,
                        "peak_gpu_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2) if on_gpu else None}
        return self

    @torch.no_grad()
    def predict_proba(self, texts):
        self.model.eval()
        dl = DataLoader(_DS(self._encode(texts)), batch_size=self.params["batch_size"] * 4)
        out = []
        for batch in dl:
            batch = {k: v.to(self.device) for k, v in batch.items()}
            out.append(torch.softmax(self.model(**batch).logits, -1)[:, 1].float().cpu().numpy())
        return np.concatenate(out)

    def _save(self, d):
        self.model.save_pretrained(d / "hf")
        self.tok.save_pretrained(d / "hf")

    def _load(self, d):
        self.model = AutoModelForSequenceClassification.from_pretrained(d / "hf").to(self.device)
        self.tok = AutoTokenizer.from_pretrained(d / "hf")
