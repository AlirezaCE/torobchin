from core.llm.guard import passes_number_guard

FACTS = {"avgFps": 130, "totalToman": 74800000}


def test_allows_numbers_that_appear_in_the_facts():
    assert passes_number_guard("حدود ۱۳۰ فریم", FACTS) is True


def test_rejects_invented_numbers():
    assert passes_number_guard("حدود ۱۵۰ فریم", FACTS) is False


def test_allows_millions_derived_from_big_fact_values():
    assert passes_number_guard("۷۴٫۸ میلیون", FACTS) is True


def test_allows_the_fixed_constants():
    assert passes_number_guard("بین ۲ تا ۳ روز", FACTS) is True
