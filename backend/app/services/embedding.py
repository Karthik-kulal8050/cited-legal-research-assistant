
from fastembed import TextEmbedding

# Load the embedding model
MODEL_NAME = "BAAI/bge-small-en-v1.5"

embedding_model = TextEmbedding(model_name=MODEL_NAME)


def generate_embeddings(texts: list[str]) -> list[list[float]]:
    """
    Convert a list of text passages into numerical vectors.
    """
    embeddings = embedding_model.embed(texts)

    return [embedding.tolist() for embedding in embeddings]


def generate_embedding(text: str) -> list[float]:
    """
    Convert a single text into a numerical vector.
    """
    return generate_embeddings([text])[0]
