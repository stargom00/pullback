"""같은 주소·같은 방식의 라우트가 두 번 등록되면 먼저 것만 답한다 — v5.543이 /api/sectors를 다시 써서 섹터 표가 이틀 가까이 안 열렸다(v5.547)."""
from collections import Counter

import app


def test_no_duplicate_routes():
    c = Counter((r.path, m) for r in app.app.routes for m in (getattr(r, "methods", None) or []))
    assert [k for k, n in c.items() if n > 1] == []
