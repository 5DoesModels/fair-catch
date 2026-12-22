def test_fails_on_purpose_to_prove_a_failure_blocks_release():
    assert False, "deliberate: this commit is undone next and must never reach main"
