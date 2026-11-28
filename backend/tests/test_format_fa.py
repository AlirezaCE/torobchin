from core.format_fa import format_millions, format_number_fa, format_toman, to_fa_digits


def test_format_toman_groups_thousands_with_arabic_decimal_separator():
    assert format_toman(84290000) == "۸۴٫۲۹۰٫۰۰۰ تومان"


def test_format_number_fa():
    assert format_number_fa(84290000) == "۸۴٫۲۹۰٫۰۰۰"


def test_format_millions():
    assert format_millions(80000000) == "۸۰ میلیون"
    assert format_millions(74800000) == "۷۴٫۸ میلیون"


def test_to_fa_digits_keeps_non_digits():
    assert to_fa_digits("RTX 4060") == "RTX ۴۰۶۰"
