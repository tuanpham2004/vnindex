"""Numerical regression gate: services must reproduce the thesis artifacts."""
import verify


def test_replay_matches_saved_predictions():
    assert verify.check_models() <= verify.REPLAY_ATOL


def test_var_backtest_matches_saved_results():
    verify.check_risk()


def test_data_contract():
    verify.check_data()


def test_offline_assistant():
    verify.check_assistant()
