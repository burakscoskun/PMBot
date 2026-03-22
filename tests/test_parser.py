from src.normalization.parser import RuleParser


def test_rule_parser_extracts_thresholds_dates_and_special_conditions() -> None:
    parser = RuleParser()
    result = parser.parse(
        title="Will US CPI be above 3.0% for July 2026?",
        description="Resolves YES if the first BLS CPI print exceeds 3.0%.",
        raw_rules="Uses the initial official CPI release only by August 12, 2026 8:30 AM ET. Void if unavailable.",
    )

    assert result.metric == "inflation" or result.metric == "cpi"
    assert result.operator == ">"
    assert result.threshold == "3.0"
    assert result.timezone == "ET"
    assert result.event_date is not None
    assert "first_release" in result.special_conditions
    assert "void_clause" in result.special_conditions
