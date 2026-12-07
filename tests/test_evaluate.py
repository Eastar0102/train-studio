from server.workers.evaluate import cer, norm


def test_cer_ignores_spacing_and_punctuation():
    assert cer("창문을 열어 두면 시원해요.", "창문을 열어두면 시원해요") == 0.0


def test_cer_counts_edits():
    assert abs(cer("가나다라", "가나라") - 0.25) < 1e-9
    assert cer("가나다", "") == 1.0
    assert cer("", "무엇이든") == 0.0


def test_norm_is_case_insensitive():
    assert norm("Hello, World!") == "helloworld"
