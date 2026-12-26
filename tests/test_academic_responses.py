"""Direct catalog searches must distinguish a failed response from a real empty page."""

from __future__ import annotations

import httpx
import pytest

from scout.routes import RouteUnavailable
from scout.tools import academic, research
from scout.tools.registry import Reader


@pytest.fixture(params=["openalex", "crossref"])
def source(request):
    return request.param


def page(source, rows):
    return {"results": rows} if source == "openalex" else {"message": {"items": rows}}


def search(source, response, **kwargs):
    with httpx.Client(transport=httpx.MockTransport(lambda request: response)) as client:
        return academic.search_papers(client, "private-query", source, **kwargs)


def test_real_zero_hits(source):
    body = dict(page(source, []), status="ok", errors=[], meta={"count": 0})
    assert search(source, httpx.Response(200, json=body)) == []


@pytest.mark.parametrize("body", [
    b"private-body", b"[]", b"null", b"{}", b'{"error":"private-body"}',
    b'{"message":null}', b'{"message":{}}', b'{"message":"private-body"}',
])
def test_bad_catalog_response_is_safe(source, body):
    with pytest.raises(ValueError) as exc:
        search(source, httpx.Response(200, content=body))
    message = str(exc.value).lower()
    assert source in message and "try another source" in message
    assert "private" not in message


@pytest.mark.parametrize("failure", [
    {"error": "private-body"}, {"error": {}}, {"errors": ["private-body"]}, {"status": "failed"}, {"status": "ERROR"},
    {"status": 429}, {"success": False}, {"ok": False},
])
def test_reported_error_overrides_empty_page(source, failure):
    with pytest.raises(ValueError, match="reported an error") as exc:
        search(source, httpx.Response(200, json={**page(source, []), **failure}))
    assert "private" not in str(exc.value)


@pytest.mark.parametrize("body", [
    {"message-type": "validation-failure", "message": {"items": []}},
    {"message": {"error": "private-body", "items": []}},
])
def test_crossref_failure_with_items(body):
    with pytest.raises(ValueError, match="Crossref"):
        search("crossref", httpx.Response(200, json=body))


@pytest.mark.parametrize("rows", [None, {}, "", [None], [{}, "private-body"]])
def test_requires_an_array_of_objects(source, rows):
    with pytest.raises(ValueError, match="array") as exc:
        search(source, httpx.Response(200, json=page(source, rows)))
    assert "private" not in str(exc.value)


@pytest.mark.parametrize(("requested", "limit"), [(0, 1), (2, 2), (80, 50)])
def test_page_must_fit_the_limit_sent(source, requested, limit):
    param = "per-page" if source == "openalex" else "rows"
    row = {"title": "Title"} if source == "openalex" else {"title": ["Title"]}
    full = httpx.Response(200, json=page(source, [row] * limit))
    assert len(search(source, full, max_results=requested)) == limit
    assert full.request.url.params[param] == str(limit)
    oversized = httpx.Response(200, json=page(source, [row] * (limit + 1)))
    with pytest.raises(ValueError, match=f"up to {limit} objects"):
        search(source, oversized, max_results=requested)


@pytest.mark.parametrize("row", [{}, {"year": 2024}, {"error": "fixture"}])
def test_unidentifiable_or_error_rows_are_not_papers(source, row):
    with pytest.raises(ValueError, match="search failed"):
        search(source, httpx.Response(200, json=page(source, [row])))


def test_url_only_record_is_real_evidence(source):
    from scout import sufficiency

    url = "https://example.org/work/123"
    row = {"id": url} if source == "openalex" else {"URL": url}
    paper, = search(source, httpx.Response(200, json=page(source, [row])))
    entry = sufficiency.log_search({}, "search_papers", "test", "counter", {"results": [paper.to_dict()]})
    assert entry["results"] == entry["new"] == 1


@pytest.mark.parametrize("provider, body", [
    ("openalex", {"meta": {"count": 1}, "results": []}),
    ("crossref", {"message": {"total-results": 1, "items": []}}),
    ("semantic_scholar", {"total": 1, "data": []}),
    ("pubmed", {"esearchresult": {"count": "1", "idlist": []}}),
])
def test_empty_first_page_must_agree_with_the_total(provider, body):
    with pytest.raises(ValueError, match="search failed"):
        search(provider, httpx.Response(200, json=body))


@pytest.mark.parametrize("status", [204, 206])
def test_only_http_200_can_supply_a_page(source, status):
    with pytest.raises(ValueError, match=str(status)):
        search(source, httpx.Response(status, json=page(source, [])))


@pytest.mark.parametrize("status", [302, 429])
def test_preserves_http_error_response(source, status):
    response = httpx.Response(status, headers={"Retry-After": "30"}, json=page(source, []))
    with pytest.raises(httpx.HTTPStatusError) as exc:
        search(source, response)
    assert exc.value.response is response


def test_route_outage_stops_tool_fallback(source):
    def offline(request):
        raise RouteUnavailable("route down")

    with httpx.Client(transport=httpx.MockTransport(offline)) as client, pytest.raises(RouteUnavailable):
        research.search_papers(Reader(client.get), {"query": "test", "source": source})


@pytest.mark.parametrize(("first", "reason"), [
    ({"error": "private-body", "results": []}, "openalex: ValueError"),
    ({"results": []}, "openalex: no results"),
])
def test_tool_fallback_reports_why_it_switched(first, reason):
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        if request.url.host == "api.openalex.org":
            return httpx.Response(200, json=first)
        return httpx.Response(200, json=page("crossref", [{"title": ["Found"]}]))

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = research.search_papers(Reader(client.get), {"query": "private-query"}, existing=lambda **kw: False)
    assert hosts == ["api.openalex.org", "api.crossref.org"]
    assert result["source"] == "crossref" and result["results"][0]["title"] == "Found"
    assert reason in result["fallback"] and "private" not in result["fallback"]
    assert "error" not in result and "incomplete" not in result


@pytest.mark.parametrize("first, second, complete", [
    ({}, {}, False),
    ({"results": []}, {"message": {}}, False),
    ({"error": "bad", "results": []}, {"message": {"items": []}}, False),
    ({"results": []}, {"message": {"items": []}}, True),
])
def test_only_completed_searches_count_towards_thoroughness(monkeypatch, first, second, complete):
    from scout import agent, sufficiency
    from scout.task import TaskRecord
    from test_phase1 import FakeLLM

    monkeypatch.setattr(agent, "PAPER_FALLBACK", ("openalex", "crossref"))
    rec = TaskRecord.new("Check the literature", tor=False)
    rec.state["rigor"] = "thorough"
    scout = agent.Scout(rec, llm=FakeLLM([]))

    def handler(request):
        body = first if request.url.host == "api.openalex.org" else second
        return httpx.Response(200, json=body)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        for query in ("criticism", "replications"):
            result = scout.call(client, "search_papers", {"query": query, "purpose": "counter"})
            assert result["count"] == 0
            assert result.get("incomplete", False) == (not complete)
            assert ("error" in result) == (not complete)
    misses = sufficiency.process_misses(rec.state, sites=5)
    assert [m.split(":")[0] for m in misses] == ([] if complete else ["Disagreement", "Saturation"])


EMPTY_ATOM = """<feed xmlns="http://www.w3.org/2005/Atom" xmlns:o="http://a9.com/-/spec/opensearch/1.1/">
  <o:totalResults>0</o:totalResults>
</feed>"""


@pytest.mark.parametrize("semantic, atom, complete", [
    ({"data": []}, EMPTY_ATOM, True),
    ({"total": 0, "offset": 0}, EMPTY_ATOM, True),
    ({"total": False}, EMPTY_ATOM, False),
    ({"total": 0, "error": "offline"}, EMPTY_ATOM, False),
    ({"total": 0, "data": None}, EMPTY_ATOM, False),
    ({"error": "offline"}, EMPTY_ATOM, False),
    ({"data": [{"title": " "}]}, EMPTY_ATOM, False),
    ({"data": []}, "<error>offline</error>", False),
    ({"data": []}, '<feed xmlns="http://www.w3.org/2005/Atom"/>', False),
    ({"data": []}, '<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>error</id></entry></feed>', False),
])
def test_empty_search_checks_the_entire_default_fallback_chain(semantic, atom, complete):
    replies = {
        "api.openalex.org": httpx.Response(200, json={"results": []}),
        "api.crossref.org": httpx.Response(200, json={"message": {"items": []}}),
        "api.semanticscholar.org": httpx.Response(200, json=semantic),
        "export.arxiv.org": httpx.Response(200, text=atom),
    }

    with httpx.Client(transport=httpx.MockTransport(lambda req: replies.pop(req.url.host))) as client:
        result = research.search_papers(Reader(client.get), {"query": "test"})
    assert not replies and result["count"] == 0
    assert result.get("incomplete", False) == (not complete)
    assert ("error" in result) == (not complete)


def test_arxiv_year_filter_can_legitimately_exclude_every_result():
    from test_phase1 import ARXIV_ATOM
    assert search("arxiv", httpx.Response(200, text=ARXIV_ATOM), year_from=2030) == []


@pytest.mark.parametrize("body", [{}, {"esearchresult": {}}, {"esearchresult": {"idlist": [None]}}])
def test_bad_pubmed_search_cannot_request_summaries(body):
    def handler(request):
        assert request.url.path.endswith("esearch.fcgi")
        return httpx.Response(200, json=body)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client, pytest.raises(ValueError, match="PubMed"):
        academic.search_papers(client, "test", "pubmed")


@pytest.mark.parametrize("body", [
    {}, {"result": {}}, {"result": {"12": {}}}, {"result": {"12": {"uid": "13"}}},
    {"result": {"uids": ["12"], "12": {"uid": "12", "error": "offline"}}},
])
def test_pubmed_ids_without_usable_summaries_are_incomplete(body):
    def handler(request):
        if request.url.path.endswith("esearch.fcgi"):
            return httpx.Response(200, json={"esearchresult": {"idlist": ["12"]}})
        return httpx.Response(200, json=body)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client, pytest.raises(ValueError, match="PubMed"):
        academic.search_papers(client, "test", "pubmed")


@pytest.mark.parametrize("row", [{"uid": "12"}, {"articleids": [{"idtype": "pubmed", "value": "12"}]}])
def test_pubmed_summary_can_identify_a_paper_by_pmid_alone(row):
    def handler(request):
        if request.url.path.endswith("esearch.fcgi"):
            return httpx.Response(200, json={"esearchresult": {"idlist": ["12"]}})
        return httpx.Response(200, json={"result": {"uids": ["12"], "12": row}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        paper, = academic.search_papers(client, "test", "pubmed")
    assert paper.url == "https://pubmed.ncbi.nlm.nih.gov/12/"
