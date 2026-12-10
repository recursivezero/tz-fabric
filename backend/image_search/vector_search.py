from typing import Any, List, Optional, Tuple

from PIL import Image

from image_search.color_rank import dominant_color, rank_color_matches


def _display_image_path(image_uri: Optional[str]) -> Optional[str]:
    if not image_uri:
        return None

    full_path = str(image_uri).replace("\\", "/")

    # Do not strip CDN URLs. The browser can display these directly.
    if full_path.startswith(("http://", "https://")):
        return full_path

    parts = full_path.split("/")
    for root in ("product", "fabric", "stock", "design", "single", "group"):
        if root in parts:
            idx = parts.index(root)
            return "/".join(parts[idx:])

    return "/".join(parts[-2:])


def run_vector_search(
    table, search_query: Any, limit: int = 6, category: Optional[List[str]] = None
) -> Tuple[List[Any], List[str]]:
    """Embed the query with the model recorded in the searched index."""
    embedding = table.embedding_functions["vector"].function
    vector = embedding.compute_query_embeddings(search_query)[0]
    query = table.search(vector, vector_column_name="vector", query_type="vector")
    query = query.distance_type("cosine")

    if category:
        where_clause = " OR ".join(f"tag == '{c}'" for c in category)
        query = query.where(where_clause, prefilter=True)

    color = (
        dominant_color(search_query) if isinstance(search_query, Image.Image) else None
    )
    columns = ["image_uri"] if color is None else ["image_uri", "vector"]
    candidate_limit = limit if color is None else min(3 * limit, 100)
    rows = query.select(columns).limit(candidate_limit).to_list()
    if color is not None:
        rows = rank_color_matches(table, rows, color)

    image_uris = []
    image_paths = []
    for row in rows:
        uri = row["image_uri"]
        display_path = _display_image_path(uri)
        if display_path:
            image_uris.append(uri)
            image_paths.append(display_path)
            if len(image_paths) >= limit:
                break
    return image_uris, image_paths
