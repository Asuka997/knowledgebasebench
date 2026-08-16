"""kb-bench: a reproducible benchmark for self-hosted AI knowledge base platforms.

Every platform is deployed from its own official compose file, pointed at the
same embedding model, fed the same documents, and asked the same questions.
Scoring is deterministic: parsing fidelity is checked against facts planted in
the source documents, and retrieval is checked against ground truth taken from
those documents rather than from a model's opinion.
"""

__version__ = "0.1.0"
