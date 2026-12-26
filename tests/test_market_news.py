from barstore import market_news as N

T = "2026-12-28T12:00:00+00:00"


def _a(title, source="CNBC", at=T, link=None):
    return {"title": title, "source": source, "at": at, "link": link or f"https://x/{hash((title, source))}"}


def test_parse_reads_items_and_drops_unsafe_links():
    body = b"""<rss><channel>
      <item><title>Fed &amp;amp; rates</title><link>https://a/1</link><pubDate>Mon, 28 Dec 2026 07:00:00 -0500</pubDate></item>
      <item><title>Bad</title><link>javascript:alert(1)</link><pubDate>Mon, 28 Dec 2026 07:00:00 GMT</pubDate></item>
      <item><title>No date</title><link>https://a/2</link></item></channel></rss>"""
    assert N.parse("CNBC", body) == [{"source": "CNBC", "title": "Fed & rates", "link": "https://a/1", "at": T}]


def test_topics_and_noise():
    assert N.topic("ECB raises rates again")[0] == "Fed and rates"
    assert N.topic("Core inflation accelerated to a three-year high")[0] == "Inflation and economy"
    assert N.topic("US and China agree to extend trade truce")[0] == "Trade and tariffs"
    assert N.topic("Tanker attacks in Hormuz continue")[0] == "Oil and energy"
    for noise in ("The Premium Card War Is Coming With a Steep Price Tag", "Is the stock market open on Christmas?",
                  "My daughter earns $115,000 in this economy", "Business is booming in the Christmas town"):
        assert N.topic(noise) is None, noise


def test_one_story_from_three_outlets_is_one_line_and_ranks_first():
    s = N.pick([_a("Oil jumps as Hormuz tanker attacks continue", "CNBC"), _a("Oil jumps after new Hormuz tanker attacks", "WSJ"),
                _a("Hormuz tanker attacks: oil jumps", "BBC"), _a("Fed holds interest rates")], since="2026-12-27")
    assert len(s) == 2 and s[0]["sources"] == ["BBC", "CNBC", "WSJ"] and s[0]["topic"] == "Oil and energy"


def test_old_stories_are_left_out_and_a_topic_cannot_fill_the_list():
    s = N.pick([_a("Fed raises rates", at="2026-12-20T00:00:00+00:00")] +
               [_a(f"Oil {w}") for w in ("alpha", "beta", "gamma", "delta", "epsilon", "zeta")], since="2026-12-27")
    assert len(s) == 4 and all(x["topic"] == "Oil and energy" for x in s)


def test_fetch_counts_the_feeds_that_answered():
    arts, n = N.fetch(get=lambda f: None if f[0] == "CNBC" else [_a("x")])
    assert n == sum(f[0] != "CNBC" for f in N.FEEDS) == len(arts)


def test_parse_reads_the_older_feed_format():
    body = b"""<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/">
      <item><title>ECB holds rates</title><link>https://dw/1</link><dc:date>2026-12-28T12:00:00Z</dc:date></item></rdf:RDF>"""
    assert N.parse("DW", body) == [{"source": "DW", "title": "ECB holds rates", "link": "https://dw/1", "at": T}]
