"""Owner's rule, 2026-12-09: no subject repeats within seven days."""
import topics


def test_the_same_subject_written_differently_maps_to_one_group():
    a = topics.subject_tokens("Tired Day Coffee Trap Coffee to fix tiredness can wreck sleep")
    b = topics.subject_tokens("Caffeine Timing vs Recovery Caffeine disrupts sleep")
    assert a & b


def test_a_different_subject_shares_nothing():
    assert not (topics.subject_tokens("Creatine and rep ranges") &
                topics.subject_tokens("Caffeine Timing vs Recovery"))


def test_an_empty_topic_touches_no_subject():
    assert topics.subject_tokens("") == set()
