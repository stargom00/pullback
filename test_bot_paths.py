"""v5.484 얼마냐봇(별도 레포)이 폴링하는 스캐너 GET 경로가 전부 봇 읽기 목록에 있는지.
2026-12-22: /api/scalp를 빠뜨려 스캘핑 실시간 알림이 첫날 한 통도 안 갔다(봇 로그 "로그인 필요"). 봇에 새 경로를 붙일 때 여기에도 넣을 것 —
목록 만들기: 봇 레포에서 grep -ohE "/api/[a-z0-9_/-]+" *.py."""
import app

BOT_GETS = """/api/close-auction /api/coin-journal /api/fib-pullback /api/held-list /api/jongga/candidates /api/journal /api/leaders /api/january
/api/lowpoint/held-floors /api/lynch /api/ma-cross /api/ma120-break /api/market/gate /api/one-pick /api/opening-surge /api/positions /api/quiet-burst
/api/quiet-surge /api/rs-drawdown /api/scalp /api/screen-daily /api/sector-flow /api/stock-flow /api/theme-baskets /api/theme-money
/api/track-lines /api/track-lines/breakout-vol /api/turnover-rank /api/user-events/added /api/user-events/due /api/watch-list
/api/watch/pending /api/watch/positions""".split()


def test_bot_polled_paths_are_readable():
    routes = {getattr(r, "path", None) for r in app.app.routes}
    for p in BOT_GETS:
        assert p in routes, f"라우트 없음: {p}"
        assert p in app._BOT_READ_EXACT_PATHS, f"봇 읽기 목록에 없음: {p}"
