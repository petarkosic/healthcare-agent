from evals.scoring import Counts, aggregate


def _result(case_id, split, tags, **metrics):
    return {"case_id": case_id, "split": split, "tags": list(tags), "metrics": metrics}


def test_counts_add():
    assert Counts(1, 2) + Counts(3, 3) == Counts(4, 5)


def test_counts_score_none_when_den_zero():
    assert Counts(0, 0).score is None
    assert Counts(1, 4).score == 0.25


def test_aggregate_micro_averages():
    results = [
        _result("a", "dev", ["allergy"], faithfulness=Counts(1, 2)),
        _result("b", "dev", ["allergy"], faithfulness=Counts(3, 3)),
    ]

    leaf = aggregate(results)["all"]["faithfulness"]

    assert leaf == {"num": 4, "den": 5, "score": 0.8}  # not the 0.75 mean of 0.5 and 1.0


def test_aggregate_groups_by_split_and_tag():
    results = [
        _result("a", "dev", ["allergy", "clean"], m=Counts(1, 1)),
        _result("b", "test", ["allergy"], m=Counts(0, 1)),
    ]

    out = aggregate(results)

    assert out["by_split"]["dev"]["m"] == {"num": 1, "den": 1, "score": 1.0}
    assert out["by_split"]["test"]["m"] == {"num": 0, "den": 1, "score": 0.0}
    assert out["by_tag"]["allergy"]["m"] == {"num": 1, "den": 2, "score": 0.5}
    assert out["by_tag"]["clean"]["m"] == {"num": 1, "den": 1, "score": 1.0}


def test_aggregate_metric_missing_from_some_cases():
    results = [
        _result("a", "dev", ["t"], x=Counts(1, 1), y=Counts(1, 2)),
        _result("b", "dev", ["t"], x=Counts(0, 1)),
    ]

    leaf = aggregate(results)["all"]

    assert leaf["x"] == {"num": 1, "den": 2, "score": 0.5}
    assert leaf["y"] == {"num": 1, "den": 2, "score": 0.5}


def test_aggregate_zero_den_gives_none_score():
    out = aggregate([_result("a", "dev", ["t"], m=Counts(0, 0))])

    assert out["all"]["m"] == {"num": 0, "den": 0, "score": None}


def test_counts_equality_ignores_notes():
    assert Counts(1, 2, notes=("absent: x",)) == Counts(1, 2)


def test_counts_add_keeps_numbers_and_drops_notes():
    total = Counts(1, 2, notes=("a",)) + Counts(3, 3, notes=("b",))

    assert total == Counts(4, 5)
    assert total.notes == ()
