"""Baseline: TF-IDF (1-2 grams) + logistic regression."""
import pickle

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from .base import BaseModel


class TfidfModel(BaseModel):
    name = "tfidf"

    def __init__(self, C=1.0, ngram_max=2, min_df=2, max_features=200_000, **kw):
        super().__init__(C=C, ngram_max=ngram_max, min_df=min_df, max_features=max_features)

    def fit(self, texts, labels, val_texts=None, val_labels=None):
        p = self.params
        self.pipe = Pipeline([
            ("tfidf", TfidfVectorizer(ngram_range=(1, p["ngram_max"]), min_df=p["min_df"],
                                      max_features=p["max_features"], sublinear_tf=True)),
            ("lr", LogisticRegression(C=p["C"], max_iter=2000)),
        ]).fit(texts, labels)
        return self

    def predict_proba(self, texts):
        return self.pipe.predict_proba(texts)[:, 1]

    def top_features(self, k=40):
        names = self.pipe["tfidf"].get_feature_names_out()
        w = self.pipe["lr"].coef_[0]
        order = w.argsort()
        return {"positive": [(names[i], float(w[i])) for i in order[::-1][:k]],
                "negative": [(names[i], float(w[i])) for i in order[:k]]}

    def _save(self, d):
        pickle.dump(self.pipe, open(d / "model.pkl", "wb"))

    def _load(self, d):
        self.pipe = pickle.load(open(d / "model.pkl", "rb"))
