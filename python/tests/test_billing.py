"""Billing codes (EBM, GOÄ, UV-GOÄ) under client.coding.billing: paths, bodies and answers."""

from __future__ import annotations

import json

from .support import json_answer, mock_api, mock_async_api

SPOKEN = "Patientin klagt seit drei Wochen über Rückenschmerzen"

ENTRY = {
    "system": "goae",
    "version": "2023-07-19",
    "kv": None,
    "code": "1",
    "title": "Beratung - auch mittels Fernsprecher",
    "short_title": None,
    "long_text": None,
    "chapter": "B",
    "chapter_title": "Grundleistungen und allgemeine Leistungen",
    "points": 80,
    "euro": 4.66,
    "required_items": [],
    "optional_items": [],
    "notes": [],
    "minutes": None,
    "check_minutes": None,
    "time_profile": None,
    "billing_note": None,
}

SUGGESTION = {
    "system": "ebm",
    "catalogue": {"system": "ebm", "version": "2027Q1", "kv": "52", "manifest": "sha256:abc"},
    "suggestions": [
        {
            "suggestion_id": "bs_4f1c2a9e0b7d3c18",
            "system": "ebm",
            "code": "03230",
            "title": "Problemorientiertes ärztliches Gespräch",
            "quantity": 1,
            "amount_eur": 15.71,
            "amount_basis": "ebm_orientation_value",
            "status": "ready",
            "evidence": ["e1"],
            "requirements": [{"item": "Gespräch von mindestens 10 Minuten Dauer", "met": True, "evidence": ["e1"]}],
            "checks": [],
            "alternatives": [],
        }
    ],
    "hints": [],
    "services": [],
    "evidence": [{"id": "e1", "kind": "transcript_span", "source": "conversation", "quote": SPOKEN, "start": 0, "end": 52}],
    "warnings": [],
}


def test_search_posts_the_words_in_the_body_never_in_the_url() -> None:
    client, calls, _ = mock_api([json_answer(200, {"system": "ebm", "version": "2027Q1", "kv": None, "results": []})])
    res = client.coding.billing.search(system="ebm", q=SPOKEN, kv="52", limit=5)
    assert res.version == "2027Q1"
    assert calls[0].method == "POST"
    assert str(calls[0].url) == "https://api.example.test/v1/coding/billing/search"
    assert json.loads(calls[0].content) == {"system": "ebm", "q": SPOKEN, "kv": "52", "limit": 5}


def test_get_puts_system_and_code_in_the_path() -> None:
    answer = {"system": "goae", "version": "2023-07-19", "kv": None, "entry": ENTRY, "rules": []}
    client, calls, _ = mock_api([json_answer(200, answer)])
    res = client.coding.billing.get("goae", "1", kv="52")
    assert res.entry.code == "1"
    assert calls[0].method == "GET"
    assert str(calls[0].url) == "https://api.example.test/v1/coding/billing/goae/1?kv=52"


def test_base_fees_specialties_and_catalogues_are_gets() -> None:
    client, calls, _ = mock_api(
        [
            json_answer(200, {"system": "ebm", "version": "2027Q1", "kv": "52", "results": []}),
            json_answer(200, {"results": [{"code": "010", "name": "Allgemeinmedizin", "obsolete": False}]}),
            json_answer(200, {"catalogues": []}),
        ]
    )
    client.coding.billing.base_fees(kv="52", specialty="010", age_years=54)
    groups = client.coding.billing.specialties(include_obsolete=True)
    client.coding.billing.catalogues()
    assert groups.results[0].name == "Allgemeinmedizin"
    assert [str(c.url) for c in calls] == [
        "https://api.example.test/v1/coding/billing/base-fees?kv=52&specialty=010&age_years=54",
        "https://api.example.test/v1/coding/billing/specialties?include_obsolete=true",
        "https://api.example.test/v1/coding/billing/catalogues",
    ]


def test_check_sends_the_history_window() -> None:
    answer = {
        "system": "ebm",
        "version": "2027Q1",
        "kv": "52",
        "manifest": "sha256:abc",
        "items": [
            {"code": "03230", "status": "check_in_pvs", "quantity": 1, "factor": None, "amount_eur": 15.71, "entry": {}, "checks": []}
        ],
        "warnings": [],
    }
    client, calls, _ = mock_api([json_answer(200, answer)])
    res = client.coding.billing.check(
        system="ebm",
        kv="52",
        items=[{"code": "03230", "minutes": 12}],
        history=[{"code": "03000", "date": "2027-01-02"}],
        history_from="2027-01-01",
        history_to="2027-01-14",
    )
    assert res.items[0].status == "check_in_pvs"
    body = json.loads(calls[0].content)
    assert (body["history_from"], body["history_to"]) == ("2027-01-01", "2027-01-14")


def test_suggest_returns_codes_with_evidence() -> None:
    client, calls, _ = mock_api([json_answer(200, SUGGESTION)])
    res = client.coding.billing.suggest(payer="gkv", kv="52", transcript=SPOKEN, session_id="s_1")
    first = res.suggestions[0]
    assert first.status == "ready"
    assert first.amount_basis == "ebm_orientation_value"
    assert next(e for e in res.evidence if e.id == first.evidence[0]).kind == "transcript_span"
    assert str(calls[0].url) == "https://api.example.test/v1/coding/billing/suggest"
    assert json.loads(calls[0].content) == {"payer": "gkv", "kv": "52", "transcript": SPOKEN, "session_id": "s_1"}


async def test_async_suggest() -> None:
    client, calls, _ = mock_async_api([json_answer(200, SUGGESTION)])
    res = await client.coding.billing.suggest(transcript=SPOKEN)
    assert res.suggestions[0].code == "03230"
    assert calls[0].method == "POST"


CODED = {
    "results": [
        {
            "mention_id": "m1",
            "status": "accepted",
            "code": "03330",
            "title": "Spirographische Untersuchung",
            "score": 0.95,
            "quantity": 1,
            "factor": None,
            "points": 53,
            "amount_eur": 6.9,
            "amount_basis": "ebm_orientation_value",
            "rule_status": "ok",
            "checks": [],
            "reason": None,
            "other_mention_id": None,
            "alternatives": [],
        },
        {
            "mention_id": "m2",
            "status": "rejected",
            "code": None,
            "title": None,
            "score": None,
            "quantity": None,
            "factor": None,
            "points": None,
            "amount_eur": None,
            "amount_basis": None,
            "rule_status": None,
            "checks": [],
            "reason": "included_in_base_fee",
            "other_mention_id": None,
            "alternatives": [],
        },
        {
            "mention_id": "m3",
            "status": "rejected",
            "code": None,
            "title": None,
            "score": None,
            "quantity": None,
            "factor": None,
            "points": None,
            "amount_eur": None,
            "amount_basis": None,
            "rule_status": None,
            "checks": [],
            "reason": "same_code_as",
            "other_mention_id": "m1",
            "alternatives": [],
        },
    ],
    "added": [
        {
            "mention_id": None,
            "basis": "base_fee",
            "status": "suggested",
            "code": "03004",
            "title": "ab Beginn des 55. bis zum vollendeten 75. Lebensjahr",
            "score": 0.8,
            "quantity": 1,
            "factor": None,
            "points": 148,
            "amount_eur": 19.27,
            "amount_basis": "ebm_orientation_value",
            "rule_status": "check_in_pvs",
            "checks": [],
        }
    ],
    "check": {"status": "check_in_pvs", "conflicts": [], "missing_context": [], "check_in_pvs": []},
    "catalogue": {"system": "ebm", "version": "2027Q1", "kv": "52", "manifest": "sha256:abc"},
    "took_ms": 412.6,
}


def test_code_posts_the_mentions_and_reads_a_result_per_mention() -> None:
    client, calls, _ = mock_api([json_answer(200, CODED)])
    mentions = [
        {"id": "m1", "text": "Spirometrie", "kind": "spirometry"},
        {"id": "m2", "text": "Ruhe-EKG", "kind": "ecg"},
    ]
    res = client.coding.billing.code(
        system="ebm", kv="52", specialty="010", contact={"mode": "in_person", "time": "10:30"}, mentions=mentions
    )
    assert res.results[0].status == "accepted"
    assert res.results[1].reason == "included_in_base_fee"
    assert (res.results[2].reason, res.results[2].other_mention_id) == ("same_code_as", "m1")
    assert res.added[0].basis == "base_fee"
    assert res.check.status == "check_in_pvs"
    assert calls[0].method == "POST"
    assert str(calls[0].url) == "https://api.example.test/v1/coding/billing/code"
    assert json.loads(calls[0].content) == {
        "system": "ebm",
        "kv": "52",
        "specialty": "010",
        "contact": {"mode": "in_person", "time": "10:30"},
        "mentions": mentions,
    }
    assert calls[0].headers.get("idempotency-key")


async def test_async_code() -> None:
    client, calls, _ = mock_async_api([json_answer(200, CODED)])
    res = await client.coding.billing.code(system="goae", mentions=[{"id": "m1", "text": "Hausbesuch", "kind": "home_visit"}])
    assert res.results[0].code == "03330"
    assert calls[0].method == "POST"
