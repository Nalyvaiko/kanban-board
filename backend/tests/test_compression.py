from __future__ import annotations

import gzip


def test_large_responses_are_gzipped_for_clients_that_accept_it(client):
    # The OpenAPI schema is a conveniently large, always-present response.
    response = client.get("/openapi.json", headers={"Accept-Encoding": "gzip"})
    assert response.status_code == 200
    assert response.headers["Content-Encoding"] == "gzip"
    assert int(response.headers["Content-Length"]) < len(response.content)  # decoded by the client
    assert response.json()["info"]["title"]


def test_clients_without_gzip_get_plain_responses(client):
    response = client.get("/openapi.json", headers={"Accept-Encoding": "identity"})
    assert response.status_code == 200
    assert "Content-Encoding" not in response.headers


def test_small_responses_are_not_compressed(client):
    response = client.get("/api/health", headers={"Accept-Encoding": "gzip"})
    assert "Content-Encoding" not in response.headers


def test_compressed_body_is_valid_gzip(client):
    with client.stream("GET", "/openapi.json", headers={"Accept-Encoding": "gzip"}) as response:
        raw = b"".join(response.iter_raw())
    assert gzip.decompress(raw).startswith(b"{")
