"""Models the app calls (docs/model_settings.md).

- ``router``: the «Cài đặt model» settings, the model per task and ``ModelFailed``.
- ``client``: ``RoutedClient`` (the client the call sites use), the advanced options on a request, the checks on a
  reply and «Kiểm tra kết nối».
- ``routes``: that page's API.
- ``llm``: chat-completion clients (``make_client``), ``MODEL_SOURCE=env`` endpoints for tests and evals.
- ``ollama``: the built-in Ollama default: install, start, pull.

Import the module you need; this package re-exports nothing.
"""
