import pytest

from kastell.evaluate import accuracy, load_labels, tracker_detection

GOLD = {
    "a.com": "ads_tracking",
    "b.com": "ads_tracking",
    "c.com": "video_streaming",
    "d.com": "social_media",
}


def test_load_labels_skips_empty_rows(tmp_path):
    f = tmp_path / "labels.csv"
    f.write_text("domain,category,notes\nA.com,ads_tracking,\nb.com,,\n", encoding="utf-8")
    assert load_labels(f) == {"a.com": "ads_tracking"}


def test_load_labels_rejects_unknown_category(tmp_path):
    f = tmp_path / "labels.csv"
    f.write_text("domain,category,notes\na.com,cooking,\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_labels(f)


def test_accuracy_counts_missing_as_wrong():
    predicted = {"a.com": "ads_tracking", "c.com": "video_streaming", "d.com": "messaging"}
    assert accuracy(predicted, GOLD) == 0.5  # a and c right, b missing, d wrong


def test_tracker_detection():
    # flags a (right), c (wrong); misses b
    det = tracker_detection({"a.com", "c.com", "unlabelled.com"}, GOLD)
    assert det.precision == 0.5
    assert det.recall == 0.5
    assert det.f1 == 0.5


def test_tracker_detection_with_no_flags():
    det = tracker_detection(set(), GOLD)
    assert (det.precision, det.recall, det.f1) == (0.0, 0.0, 0.0)
