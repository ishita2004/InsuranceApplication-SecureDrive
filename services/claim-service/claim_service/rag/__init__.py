"""Retrieval for the adjuster copilot (skill.md §13).

Modules: chunking (parse + split), embeddings (port + local embedder), passage (retrieved chunk), store (knowledge
index, separate from claim.db), retriever, ingest (operator CLI). Import the modules directly; this package stays
empty so the AI agent layer can import `passage` and `embeddings` without pulling in SQLAlchemy.
"""
