from __future__ import annotations

from app.core.logging.config import (
    CorrelationFilter,
    StructuredFormatter,
    get_correlation_id,
    set_correlation_id,
    setup_logging,
)


class TestCorrelationId:
    def test_get_creates_default(self) -> None:
        set_correlation_id("")
        cid = get_correlation_id()
        assert len(cid) == 12

    def test_set_and_get(self) -> None:
        set_correlation_id("test-id-123")
        assert get_correlation_id() == "test-id-123"

    def test_set_empty_creates_new(self) -> None:
        set_correlation_id("")
        cid = get_correlation_id()
        assert cid != ""


class TestStructuredFormatter:
    def test_format_includes_correlation(self) -> None:
        formatter = StructuredFormatter(include_correlation=True)
        import logging
        record = logging.LogRecord(
            name="test", level=logging.INFO, pathname="", lineno=0,
            msg="test message", args=(), exc_info=None,
        )
        record.correlation_id = "abc123"
        output = formatter.format(record)
        assert "abc123" in output

    def test_format_without_correlation(self) -> None:
        formatter = StructuredFormatter(include_correlation=False)
        import logging
        record = logging.LogRecord(
            name="test", level=logging.INFO, pathname="", lineno=0,
            msg="test message", args=(), exc_info=None,
        )
        output = formatter.format(record)
        assert "test message" in output


class TestCorrelationFilter:
    def test_adds_correlation_id(self) -> None:
        set_correlation_id("filter-test")
        filt = CorrelationFilter()
        import logging
        record = logging.LogRecord(
            name="test", level=logging.INFO, pathname="", lineno=0,
            msg="test", args=(), exc_info=None,
        )
        result = filt.filter(record)
        assert result is True
        assert record.correlation_id == "filter-test"


class TestSetupLogging:
    def test_setup_console(self) -> None:
        setup_logging(level="debug", console=True)
        import logging
        root = logging.getLogger()
        assert len(root.handlers) >= 1

    def test_setup_with_level(self) -> None:
        setup_logging(level="warning")
        import logging
        root = logging.getLogger()
        assert root.level == logging.WARNING
