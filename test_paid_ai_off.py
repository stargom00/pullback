"""v5.423 사용자 2026-12-13 "나 저거 셋 다 안보니까 끄자" — 돈의흐름·테마 지도·경제 캘린더 자동 Claude 호출 끔.
함수 맨 앞에서 막는지(상태 파일도 안 읽고, API도 안 부름) + 스케줄러가 꺼진 기능을 부르지 않는지 고정."""
import os

import macro_calendar
import money_flow_report
import theme_map

HERE = os.path.dirname(os.path.abspath(__file__))


def _boom(*a, **k):
    raise AssertionError("꺼진 기능이 상태 파일·API까지 갔다")


def test_flags_off():
    assert money_flow_report.ENABLED is False and theme_map.ENABLED is False and macro_calendar.ENABLED is False


def test_generators_stop_first(monkeypatch):
    monkeypatch.setattr(money_flow_report, "_load_state", _boom)
    monkeypatch.setattr(theme_map, "_load", _boom)
    monkeypatch.setattr(macro_calendar, "_load_guard", _boom)
    for m in (money_flow_report, theme_map, macro_calendar):
        monkeypatch.setattr(m.api_call_guard, "check_and_count", _boom)
    md, err = money_flow_report.generate_report({}, "kr", "2026-12-11")
    assert md is None and "꺼짐" in err
    assert "꺼짐" in theme_map.generate_theme_map("로봇", {}, "auto")["error"]
    ev, err = macro_calendar.generate_calendar("2026-12-13")
    assert ev is None and "꺼짐" in err


def test_scheduler_gated():
    src = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
    assert src.count("_maybe_refresh_macro_calendar()\n") == 1 and src.count("await _maybe_run_weekly_money_flow()\n") == 1
    i = src.index("if macro_calendar.ENABLED:\n                _maybe_refresh_macro_calendar()")
    assert src.index("if money_flow_report.ENABLED:\n                await _maybe_run_weekly_money_flow()") > i
