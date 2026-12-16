"""Course-code imports keep the same callable after relocation."""

from app.core.codes import normalize_code
from app.core.codes import normalize_code as core_normalize_code
from mcp_servers.services.study_profile.private_graph import normalize_code as graph_normalize_code


def test_code_normalization_compatibility():
    assert normalize_code is core_normalize_code
    assert normalize_code is graph_normalize_code
    assert normalize_code(" it-1110 ") == "IT1110"
