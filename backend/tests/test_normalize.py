from core.normalize import normalize_text, slug


def test_normalizes_arabic_variants_and_persian_digits():
    assert normalize_text("كارت‌گرافيك ۴۰۶۰") == "کارت گرافیک 4060"


def test_keeps_dot_dash_plus_and_slugifies():
    assert slug("Nitro+ OC") == "nitro-oc"
