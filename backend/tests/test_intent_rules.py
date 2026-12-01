from core.intent.rules import parse_intent_rules


def test_parses_budget_games_and_2k_resolution():
    r = parse_intent_rules("یه سیستم برای وارزون و فیفا تا ۸۰ تومن، مانیتورم 2K")
    assert r["budgetToman"] == 80000000
    assert r["games"] == ["warzone", "eafc"]
    assert r["resolution"] == "1440p"
    assert r["mode"] == "build"


def test_detects_upgrade_mode():
    r = parse_intent_rules("میخوام سیستمم رو ارتقا بدم با ۳۰ میلیون")
    assert r["mode"] == "upgrade"
    assert r["budgetToman"] == 30000000


def test_does_not_invent_a_budget():
    r = parse_intent_rules("یه سیستم خوب برای کانتر می‌خوام")
    assert r["budgetToman"] is None
    assert r["games"] == ["cs2"]


def test_does_not_treat_monitor_size_or_fps_as_budget():
    r = parse_intent_rules("سیستم ۱۴۴ فریم با مانیتور ۲۴ اینچ و ۳۲ گیگ رم")
    assert r["budgetToman"] is None
    assert r["ram32"] is True


def test_matches_curated_tiered_games():
    r = parse_intent_rules("برای پابجی ۶۰ میلیون")
    assert r["games"] == ["pubg"]
    assert r["budgetToman"] == 60_000_000

    r = parse_intent_rules("سیستم برای والورانت و دوتا")
    assert r["games"] == ["valorant", "dota2"]


def test_specific_game_beats_generic_tier_keyword():
    # fortnite is a known record; «شوتر» alone would match tier-online
    r = parse_intent_rules("برای فورتنایت شوتر ۹۰ تومن")
    assert r["games"] == ["fortnite"]


def test_tier_keyword_when_no_game_matched():
    r = parse_intent_rules("یه سیستم برای بازی سنگین ۱۵۰ میلیون")
    assert r["games"] == ["tier-aaa-heavy"]
    assert r["budgetToman"] == 150_000_000


# --- apps (phase 2) ---

def test_matches_app_keywords_and_generic_phrases():
    r = parse_intent_rules("برای تدوین با پریمیر ۱۰۰ تومن")
    assert r["apps"] == ["video-edit"]
    assert r["games"] == []

    r = parse_intent_rules("سیستم برای رندر ۱۵۰ میلیون")
    assert r["apps"] == ["render-cpu"]  # product decision: bare «رندر» -> CPU render

    r = parse_intent_rules("برای فتوشاپ و موشن گرافیک ۹۰ میلیون")
    assert r["apps"] == ["design", "motion"]


def test_named_gpu_render_software_beats_generic():
    r = parse_intent_rules("رندر بلندر ۲۰۰ میلیون")
    assert r["apps"] == ["render-gpu"]


def test_gpu_card_is_a_part_not_a_workload():
    r = parse_intent_rules("کارت گرافیک ۴۰۶۰ برای وارزون ۹۰ تومن")
    assert r["games"] == ["warzone"]
    assert r["apps"] == []


def test_mixed_games_and_apps():
    r = parse_intent_rules("برای وارزون و فتوشاپ ۱۰۰ میلیون")
    assert r["games"] == ["warzone"]
    assert r["apps"] == ["design"]
