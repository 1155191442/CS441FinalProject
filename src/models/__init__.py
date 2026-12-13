from .length import LengthModel
from .tfidf import TfidfModel

MODELS = {"length": LengthModel, "tfidf": TfidfModel}


def get_model(name, **kwargs):
    """Return a model by name. DistilBERT is imported lazily so sklearn runs do not need torch."""
    if name == "bert":
        from .bert import BertModel
        return BertModel(**kwargs)
    if name not in MODELS:
        raise ValueError(f"unknown model {name!r}; choose from {sorted(MODELS) + ['bert']}")
    return MODELS[name](**kwargs)
