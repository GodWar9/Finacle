from app.rate_limit import RateLimitMiddleware


def test_rate_limiter_documents_its_window():
    assert RateLimitMiddleware.__doc__.startswith("Fixed-window")
    assert "token-bucket" not in RateLimitMiddleware.__doc__
