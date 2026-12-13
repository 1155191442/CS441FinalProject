"""Control: logistic regression on log word count alone. Should sit near AUROC 0.5 on matched data."""
import pickle

import numpy as np
from sklearn.linear_model import LogisticRegression

from .base import BaseModel


def _feat(texts):
    return np.log1p([len(str(t).split()) for t in texts]).reshape(-1, 1)


class LengthModel(BaseModel):
    name = "length"

    def fit(self, texts, labels, val_texts=None, val_labels=None):
        self.clf = LogisticRegression().fit(_feat(texts), labels)
        return self

    def predict_proba(self, texts):
        return self.clf.predict_proba(_feat(texts))[:, 1]

    def _save(self, d):
        pickle.dump(self.clf, open(d / "model.pkl", "wb"))

    def _load(self, d):
        self.clf = pickle.load(open(d / "model.pkl", "rb"))
