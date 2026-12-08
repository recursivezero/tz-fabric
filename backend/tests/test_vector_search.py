import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
from fastapi import HTTPException
from PIL import Image

from image_search.color_rank import COLORS, dominant_color
from image_search.vector_search import run_vector_search
from routes.search import _search_index


class VectorSearchTests(unittest.TestCase):
    def setUp(self):
        self.image = Image.new("RGB", (96, 96), "yellow")
        self.table = Mock()
        self.model = Mock()
        self.table.embedding_functions = {
            "vector": SimpleNamespace(function=self.model)
        }
        self.vector = np.ones(len(COLORS))
        self.model.compute_query_embeddings.return_value = [self.vector]
        self.query = self.table.search.return_value
        for method in ("distance_type", "where", "select", "limit"):
            getattr(self.query, method).return_value = self.query

    @staticmethod
    def row(color):
        return {
            "image_uri": f"stock/{color}.jpg",
            "vector": np.eye(len(COLORS))[COLORS.index(color)].tolist(),
        }

    @patch("image_search.color_rank._color_vectors")
    def test_rejects_red_neighbors_for_a_yellow_query(self, color_vectors):
        color_vectors.return_value = np.eye(len(COLORS))
        self.query.to_list.return_value = [self.row("red"), self.row("yellow")]

        _, paths = run_vector_search(self.table, self.image, category=["stock"])

        self.model.compute_query_embeddings.assert_called_once_with(self.image)
        self.table.search.assert_called_once_with(
            self.vector, vector_column_name="vector", query_type="vector"
        )
        self.query.where.assert_called_once_with("tag == 'stock'", prefilter=True)
        self.assertEqual(paths, ["stock/yellow.jpg"])

        self.query.to_list.return_value = [self.row("red")]
        self.assertEqual(run_vector_search(self.table, self.image)[1], [])

    def test_preserves_embedding_order_for_multicolored_queries(self):
        self.image.paste("blue", (0, 0, 48, 96))
        self.assertIsNone(dominant_color(self.image))
        self.query.to_list.return_value = [self.row("red"), self.row("yellow")]

        _, paths = run_vector_search(self.table, self.image)

        self.query.select.assert_called_once_with(["image_uri"])
        self.assertEqual(paths, ["stock/red.jpg", "stock/yellow.jpg"])

    @patch("routes.search.get_table", return_value=None)
    def test_missing_index_is_reported_as_unavailable(self, _get_table):
        with self.assertRaises(HTTPException) as raised:
            _search_index("fabric", 10, [])

        self.assertEqual(raised.exception.status_code, 503)
