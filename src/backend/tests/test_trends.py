"""Tests for Stage B: sources parsing + aggregation with k-author threshold."""

import httpx
import pytest

from services.sources import reddit, youtube
from services.sources.base import Post, SourceUnavailable, extract_hashtags, hash_author
from services.trends import aggregate, contains_identity


# ---------- source parsing (offline) ----------

def test_reddit_parse():
    data = {"data": {"children": [
        {"data": {"title": "Pune food scene", "selftext": "love #punefoodie", "author": "u1",
                  "created_utc": 1.0}},
        {"data": {"title": "", "selftext": "", "author": "u2"}},  # empty -> skipped
    ]}}
    posts = reddit.parse(data)
    assert len(posts) == 1
    assert posts[0].source == "reddit" and "#punefoodie" in posts[0].hashtags


def test_youtube_parse():
    data = {"items": [
        {"snippet": {"title": "Loni Kalbhor vlog", "description": "#pune college fest",
                     "channelId": "c1"}},
    ]}
    posts = youtube.parse(data)
    assert posts[0].source == "youtube" and "#pune" in posts[0].hashtags


def test_reddit_unavailable_without_keys(monkeypatch):
    monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
    monkeypatch.delenv("REDDIT_CLIENT_SECRET", raising=False)
    with pytest.raises(SourceUnavailable):
        reddit.search("pune", client=httpx.Client(transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={}))))


def test_youtube_unavailable_without_key(monkeypatch):
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    with pytest.raises(SourceUnavailable):
        youtube.search("pune", client=httpx.Client(transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={}))))


def test_extract_hashtags():
    assert extract_hashtags("fun at #Pune with #LoniKalbhor!") == ["#pune", "#lonikalbhor"]


# ---------- aggregation + privacy threshold ----------

def make_posts(term_authors: dict[str, int], source="reddit"):
    """Build posts where `term` was used by N distinct authors."""
    posts = []
    n = 0
    for term, authors in term_authors.items():
        for _ in range(authors):
            n += 1
            posts.append(Post(source=source, text=f"I love {term} today",
                              author_ref=hash_author(source, f"user{n}")))
    return posts


def test_topic_below_threshold_is_dropped():
    posts = make_posts({"cricket": 25, "obscure": 5})
    out = aggregate("Pune", posts, ["reddit"], min_authors=20)
    terms = [t.term for t in out.topics]
    assert "cricket" in terms
    assert "obscure" not in terms            # only 5 authors -> dropped


def test_same_author_repeating_does_not_pass_threshold():
    # One author posting 30 times must NOT make a topic appear.
    posts = [Post("reddit", "spam cricket cricket", hash_author("reddit", "same")) for _ in range(30)]
    out = aggregate("Pune", posts, ["reddit"], min_authors=20)
    assert out.topics == []                  # distinct authors = 1


def test_output_contains_no_author_refs():
    posts = make_posts({"cricket": 25})
    refs = {p.author_ref for p in posts}
    out = aggregate("Pune", posts, ["reddit"], min_authors=20).to_dict()
    assert not contains_identity(out, refs)  # privacy: no identities leak


def test_hashtags_thresholded():
    posts = [Post("reddit", "x", hash_author("reddit", f"u{i}"), hashtags=["#pune"])
             for i in range(22)]
    posts += [Post("reddit", "y", hash_author("reddit", f"v{i}"), hashtags=["#rare"])
              for i in range(3)]
    out = aggregate("Pune", posts, ["reddit"], min_authors=20)
    tags = [t.term for t in out.hashtags]
    assert "#pune" in tags and "#rare" not in tags


def test_note_when_nothing_passes():
    out = aggregate("Pune", make_posts({"x": 3}), ["reddit"], min_authors=20)
    assert "privacy" in out.note.lower()


def test_sentiment_mood():
    pos = [Post("reddit", "great amazing love", hash_author("reddit", f"u{i}")) for i in range(5)]
    out = aggregate("Pune", pos, ["reddit"], min_authors=1)
    assert out.sentiment["mood"] == "mostly positive"


def test_source_post_references_are_private_and_namespaced():
    item_id = "item-42"
    reddit_post = reddit.parse({"data": {"children": [
        {"data": {"id": item_id, "title": "Pune", "author": "a"}}
    ]}})[0]
    video = youtube.parse({"items": [
        {"id": {"videoId": item_id}, "snippet": {"title": "Pune", "channelId": "b"}}
    ]})[0]
    assert reddit_post.post_ref and video.post_ref
    assert reddit_post.post_ref != video.post_ref
    assert item_id not in reddit_post.post_ref
    assert video.post_ref not in repr(video)


def test_overlapping_keyword_results_count_once_per_post():
    a = Post("reddit", "love cricket", "ref-a", ["#pune"], post_ref="item-a")
    b = Post("reddit", "love cricket", "ref-a", ["#pune"], post_ref="item-b")
    c = Post("youtube", "love cricket", "ref-c", ["#pune"], post_ref="item-c")
    result = aggregate("Pune", [a, a, b, c, c], ["reddit", "youtube"], min_authors=2)
    assert result.total_posts == 3
    assert result.sentiment["positive"] == 3
    assert result.hashtags[0].mentions == 3
    cricket = next(t for t in result.topics if t.term == "cricket")
    assert (cricket.distinct_authors, cricket.mentions) == (2, 3)
    assert "item-a" not in str(result.to_dict())
    assert not aggregate("Pune", [a] * 40, ["reddit"]).topics


@pytest.mark.parametrize("response", [httpx.Response(200, text="not JSON"), httpx.Response(200, json={})])
def test_reddit_auth_invalid_response_is_a_skippable_source(monkeypatch, response):
    monkeypatch.setenv("REDDIT_CLIENT_ID", "test")
    monkeypatch.setenv("REDDIT_CLIENT_SECRET", "test")
    with httpx.Client(transport=httpx.MockTransport(lambda r: response)) as client:
        with pytest.raises(SourceUnavailable, match="Reddit auth"):
            reddit.search("pune", client=client)


@pytest.mark.parametrize("response", [httpx.Response(200, text="not JSON"), httpx.Response(200, json={})])
def test_youtube_invalid_response_is_a_skippable_source(monkeypatch, response):
    monkeypatch.setenv("YOUTUBE_API_KEY", "test")
    with httpx.Client(transport=httpx.MockTransport(lambda r: response)) as client:
        with pytest.raises(SourceUnavailable, match="YouTube search"):
            youtube.search("pune", client=client)


def test_sentiment_requires_distinct_author_threshold():
    posts = [Post("reddit", "love cricket", "same-account", post_ref=str(i)) for i in range(30)]
    result = aggregate("Pune", posts, ["reddit"])
    assert result.sentiment == {"positive": 0, "negative": 0, "mood": "insufficient data"}
