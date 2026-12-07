import importlib.util
import os

import pytest

import Main


class FakeAnalyzer:
    """Stands in for the VADER analyzer so the thresholds can be tested exactly."""

    def __init__(self, compound):
        self.compound = compound

    def polarity_scores(self, sentence):
        return {"neg": 0.1, "neu": 0.6, "pos": 0.3, "compound": self.compound}


# sentiment_scores

def test_scores_are_returned_as_percentages():
    result = Main.sentiment_scores("I love this, it works great")
    assert set(result) == {
        "negative_score",
        "positive_score",
        "neutral_score",
        "overall_decision",
    }
    total = result["negative_score"] + result["positive_score"] + result["neutral_score"]
    assert total == pytest.approx(100, abs=0.5)


def test_clearly_positive_text():
    assert Main.sentiment_scores("Great product, fast shipping!")["overall_decision"] == "Positive"


def test_clearly_negative_text():
    assert Main.sentiment_scores("Terrible, it broke after a day")["overall_decision"] == "Negative"


def test_neutral_text():
    assert Main.sentiment_scores("The box arrived on Tuesday")["overall_decision"] == "Neutral"


@pytest.mark.parametrize(
    "compound, expected",
    [
        (0.05, "Positive"),
        (0.049, "Neutral"),
        (0.0, "Neutral"),
        (-0.049, "Neutral"),
        (-0.05, "Negative"),
    ],
)
def test_decision_thresholds(monkeypatch, compound, expected):
    monkeypatch.setattr(Main, "sid_obj", FakeAnalyzer(compound))
    assert Main.sentiment_scores("anything")["overall_decision"] == expected


def test_scores_use_vader_values_times_100(monkeypatch):
    monkeypatch.setattr(Main, "sid_obj", FakeAnalyzer(0.5))
    result = Main.sentiment_scores("anything")
    assert result["negative_score"] == pytest.approx(10)
    assert result["neutral_score"] == pytest.approx(60)
    assert result["positive_score"] == pytest.approx(30)


# /do endpoint

def test_get_is_rejected(make_client):
    client, _ = make_client([])
    response = client.get("/do")
    assert response.status_code == 405
    assert "error" in response.get_json()


def test_missing_offer_id_is_rejected(make_client):
    client, fake = make_client([])
    response = client.post("/do", data={})
    assert response.status_code == 400
    assert "offer_id" in response.get_json()["error"]
    assert fake.reviewsData.queries == []


def test_empty_offer_id_is_rejected(make_client):
    client, _ = make_client([])
    response = client.post("/do", data={"offer_id": ""})
    assert response.status_code == 400


def test_returns_sentiment_for_each_review_in_order(make_client):
    docs = [
        {"rev_id": 1, "text": "Great product, fast shipping!"},
        {"rev_id": 2, "text": "Terrible, it broke after a day"},
    ]
    client, fake = make_client(docs)

    response = client.post("/do", data={"offer_id": "offer-42"})

    assert response.status_code == 200
    body = response.get_json()
    assert [item["review"] for item in body] == [d["text"] for d in docs]
    assert body[0]["sentiment_object"]["overall_decision"] == "Positive"
    assert body[1]["sentiment_object"]["overall_decision"] == "Negative"
    assert fake.reviewsData.queries == [{"offer_id": "offer-42"}]


def test_offer_without_reviews_returns_empty_list(make_client):
    client, _ = make_client([])
    response = client.post("/do", data={"offer_id": "nothing-here"})
    assert response.status_code == 200
    assert response.get_json() == []


@pytest.mark.parametrize(
    "bad_doc",
    [
        {"rev_id": 2},
        {"rev_id": 2, "text": None},
        {"rev_id": 2, "text": 5},
        {"rev_id": 2, "text": ["not", "a", "string"]},
    ],
)
def test_reviews_without_usable_text_are_skipped(make_client, bad_doc):
    good = {"rev_id": 1, "text": "Great product!"}
    client, _ = make_client([good, bad_doc, {"rev_id": 3, "text": "Awful"}])

    response = client.post("/do", data={"offer_id": "o1"})

    assert response.status_code == 200
    assert [item["review"] for item in response.get_json()] == ["Great product!", "Awful"]


def test_empty_string_review_is_kept_as_neutral(make_client):
    client, _ = make_client([{"rev_id": 1, "text": ""}])
    body = client.post("/do", data={"offer_id": "o1"}).get_json()
    assert len(body) == 1
    assert body[0]["sentiment_object"]["overall_decision"] == "Neutral"


# startup

def test_import_fails_without_mongo_uri(monkeypatch):
    monkeypatch.delenv("MONGO_URI", raising=False)
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Main.py")
    spec = importlib.util.spec_from_file_location("main_without_uri", path)
    module = importlib.util.module_from_spec(spec)
    with pytest.raises(RuntimeError, match="MONGO_URI"):
        spec.loader.exec_module(module)
