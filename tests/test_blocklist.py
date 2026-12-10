from kastell.classify.blocklist import is_listed, load_blocklist, parse_hosts


def test_parse_hosts_ignores_comments_and_localhost():
    text = "# comment\n127.0.0.1 localhost\n0.0.0.0 ads.example.com # inline\n\n"
    assert parse_hosts(text) == {"ads.example.com"}


def test_parent_domain_match():
    bl = {"doubleclick.net"}
    assert is_listed("googleads.g.doubleclick.net", bl)
    assert is_listed("doubleclick.net", bl)
    assert not is_listed("notdoubleclick.net", bl)
    assert not is_listed("net", bl)


def test_bundled_sample_covers_synthetic_trackers():
    bl = load_blocklist("examples/blocklist_sample.txt")
    assert is_listed("www.google-analytics.com", bl)
    assert not is_listed("www.netflix.com", bl)
