"""
The same idea in a real vector database (Chroma, running inside this script).

A vector database does the index for you and adds the ordinary database jobs:
it stores the vectors on disk, keeps other details with each one, filters by
those details, and accepts new items later.

Run it:   pip install chromadb     then     python real_database.py
"""
import chromadb

from library import embedder, load

books, vectors = load()
books, vectors = books[:5000], vectors[:5000]          # a small shelf is enough to show the API

client = chromadb.PersistentClient(path="chroma_data")  # saved to disk in this folder
try:
    client.delete_collection("library")
except Exception:
    pass
shelf = client.create_collection("library", metadata={"hnsw:space": "cosine"})

# Store each vector with its text and some extra details (metadata).
shelf.add(ids=[str(i) for i in range(len(books))],
          embeddings=vectors.tolist(),
          documents=books,
          metadatas=[{"illustrated": "illustrated" in title, "words": len(title.split())} for title in books])

model = embedder()
question = "how can I get better at growing tomatoes"
query = model.encode([question], normalize_embeddings=True).tolist()

print(f"{shelf.count():,} books stored. Question: {question!r}\n")
found = shelf.query(query_embeddings=query, n_results=3)
print("nearest three:")
for title, distance in zip(found["documents"][0], found["distances"][0]):
    print(f"  {1 - distance:.3f}  {title}")

found = shelf.query(query_embeddings=query, n_results=3, where={"illustrated": True})
print("\nnearest three, illustrated editions only (a metadata filter):")
for title, distance in zip(found["documents"][0], found["distances"][0]):
    print(f"  {1 - distance:.3f}  {title}")

# A new book arrives. No rebuilding by hand.
new = "Growing tomatoes in buckets on a fire escape"
shelf.add(ids=["new-1"], embeddings=model.encode([new], normalize_embeddings=True).tolist(),
          documents=[new], metadatas=[{"illustrated": False, "words": len(new.split())}])
found = shelf.query(query_embeddings=query, n_results=1)
print(f"\nafter adding one new book, {shelf.count():,} stored. Nearest now:\n  {1 - found['distances'][0][0]:.3f}  {found['documents'][0][0]}")
