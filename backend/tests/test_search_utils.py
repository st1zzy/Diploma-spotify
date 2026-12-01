from app.api.search import (
    normalize_for_search,
    query_variants,
    lexical_match_score,
)


def test_normalize_for_search_kazakh_letters():
    assert normalize_for_search("Ән Ғашық Құс") == "ан гашык кус"


def test_query_variants_include_latin_translit():
    variants = query_variants("ән")
    assert "ан" in variants
    assert "an" in variants


def test_lexical_match_score_translit_match():
    score = lexical_match_score("ан", "Ән туралы")
    assert score > 0
