"""The embedding run survives a passing server error, and still stops at once for a wrong key or model."""
import asyncio
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from graphrag.config.load_config import load_config
from graphrag_llm.retry import create_retry

from scripts.embed_existing_index import retry_transient


class ServiceUnavailableError(Exception):
    pass


class NotFoundError(Exception):
    pass


class RetryTests(unittest.TestCase):
    def attempts(self, error):
        config = load_config(Path(__file__).resolve().parents[2])
        model = config.get_embedding_model_config(config.embed_text.embedding_model_id)
        retry_transient(model)
        self.assertIs(config.get_embedding_model_config(config.embed_text.embedding_model_id).retry, model.retry)
        call = AsyncMock(side_effect=[error, "vectors"])
        with patch("graphrag_llm.retry.exponential_retry.asyncio.sleep", new=AsyncMock()):
            try:
                result = asyncio.run(create_retry(model.retry).retry_async(func=call, input_args={}))
            except type(error):
                result = None
        return call.await_count, result

    def test_a_restarting_service_is_tried_again(self):
        self.assertEqual(self.attempts(ServiceUnavailableError()), (2, "vectors"))

    def test_a_missing_model_is_not(self):
        self.assertEqual(self.attempts(NotFoundError()), (1, None))


if __name__ == "__main__":
    unittest.main()
