"""Port of src/lib/domain/explainTemplate.ts."""
from core.fa import fa
from core.format_fa import format_decimal_fa, format_millions_toman, js_round, js_to_fixed, to_fa_digits

Facts = dict

UPGRADE_MAX_GAIN_LABEL = "بیشترین افزایش فریم"
UPGRADE_KIND_LABELS = fa["upgrade"]["kind"]


def limiter_sentence(limiter: str) -> str:
    if limiter == "gpu":
        return "گلوگاه این سیستم کارت گرافیک است؛ پردازنده توان بیشتری از نیاز این بازی‌ها دارد."
    if limiter == "cpu":
        return "گلوگاه این سیستم پردازنده است؛ کارت گرافیک با تمام توان کار نمی‌کند."
    return "پردازنده و کارت گرافیک با هم متعادل‌اند و پولی هدر نمی‌رود."


def build_facts(args: dict) -> Facts:
    out = {
        "cardId": args["cardId"],
        "cardTitle": args["cardTitle"],
        "budgetToman": args["budgetToman"],
        "totalToman": args["totalToman"],
        "remainingToman": args["budgetToman"] - args["totalToman"],
        "gpu": args["gpu"],
        "cpu": args["cpu"],
        "games": args["games"],
        "avgFps": js_round(args["avgFps"]),
        "fpsPerMillion": float(js_to_fixed(args["fpsPerMillion"], 2)),
        "limiter": args["limiter"],
        "stretchExtraToman": args["stretchExtraToman"],
        "stretchGainPct": args["stretchGainPct"],
        "targetFps": args["targetFps"],
    }
    if args.get("apps") is not None:
        # index mode: per-app «x برابر سیستم مرجع» + level for the LLM
        out["apps"] = args["apps"]
    return out


def limiter_sentence_work(limiter: str) -> str:
    if limiter == "gpu":
        return "برای این کارها گلوگاه کارت گرافیک است؛ پردازنده توان بیشتری از نیازش دارد."
    if limiter == "cpu":
        return "برای این کارها گلوگاه پردازنده است؛ کارت گرافیک با تمام توان کار نمی‌کند."
    return "پردازنده و کارت گرافیک با هم متعادل‌اند و پولی هدر نمی‌رود."


def _app_perf(args: dict) -> str:
    return (
        f"برای {args['appNames']} حدود {format_decimal_fa(args['x'], 1)} برابر سیستم مرجع عمل می‌کند"
        f" (سطح {args['levelNameFa']})"
    )


def value_template_index(args: dict) -> str:
    return (
        f"این سیستم با {format_millions_toman(args['totalToman'])}، {_app_perf(args)}؛ "
        f"یعنی {format_decimal_fa(args['fpsPerMillion'], 2)} امتیاز به ازای هر میلیون تومان که بهترین نسبت بین گزینه‌هاست. "
        f"{limiter_sentence_work(args['limiter'])}"
    )


def best_template_index(args: dict) -> str:
    return (
        f"اگر فقط عملکرد بیشتر برایت مهم است، این قوی‌ترین سیستمی است که در بودجه {format_millions_toman(args['budgetToman'])} جا می‌شود و {_app_perf(args)}. "
        f"{limiter_sentence_work(args['limiter'])}"
    )


def stretch_template_index(args: dict) -> str:
    return (
        f"با {format_millions_toman(args['extraToman'])} بیشتر از بودجه، حدود {to_fa_digits(js_round(args['gainPct']))}٪ امتیاز بیشتری برای کارهای انتخابی‌ات می‌گیری. "
        f"{limiter_sentence_work(args['limiter'])}"
    )


def _game_names(games: list) -> str:
    return "، ".join(g["nameFa"] for g in games)


def value_template(args: dict) -> str:
    return (
        f"این سیستم با {format_millions_toman(args['totalToman'])}، در {_game_names(args['games'])} به‌طور میانگین حدود {to_fa_digits(js_round(args['avgFps']))} فریم می‌دهد؛ "
        f"یعنی {format_decimal_fa(args['fpsPerMillion'], 2)} فریم به ازای هر میلیون تومان که بهترین نسبت بین گزینه‌هاست. "
        f"{limiter_sentence(args['limiter'])}"
    )


def best_template(args: dict) -> str:
    return (
        f"اگر فقط فریم بیشتر برایت مهم است، این قوی‌ترین سیستمی است که در بودجه {format_millions_toman(args['budgetToman'])} جا می‌شود و حدود {to_fa_digits(js_round(args['avgFps']))} فریم می‌دهد. "
        f"{limiter_sentence(args['limiter'])}"
    )


def stretch_template(args: dict) -> str:
    return (
        f"با {format_millions_toman(args['extraToman'])} بیشتر از بودجه، حدود {to_fa_digits(js_round(args['gainPct']))}٪ فریم بیشتر می‌گیری. "
        f"{limiter_sentence(args['limiter'])}"
    )


def target_template(args: dict) -> str:
    return (
        f"ارزان‌ترین سیستمی که در همه بازی‌های انتخابی‌ات به {to_fa_digits(args['targetFps'])} فریم می‌رسد. "
        f"{limiter_sentence(args['limiter'])}"
    )


def upgrade_template(args: dict) -> str:
    if args.get("appNames"):
        text = (
            f"با {format_millions_toman(args['costToman'])}، امتیاز کارهای انتخابی‌ات ({args['appNames']}) حدود {to_fa_digits(js_round(args['gainPct']))}٪ بیشتر می‌شود "
            f"(از {to_fa_digits(js_round(args['oldAvgFps']))} به {to_fa_digits(js_round(args['newAvgFps']))} امتیاز)."
        )
    else:
        text = (
            f"با {format_millions_toman(args['costToman'])}، فریم تو در {_game_names(args['games'])} حدود {to_fa_digits(js_round(args['gainPct']))}٪ بیشتر می‌شود "
            f"(از {to_fa_digits(js_round(args['oldAvgFps']))} به {to_fa_digits(js_round(args['newAvgFps']))} فریم)."
        )
    if args["oldLimiter"] == "gpu" and args["kind"] == "gpu":
        text += " چون الان کارت گرافیک گلوگاه است، عوض کردن همین قطعه بیشترین اثر را دارد."
    elif args["oldLimiter"] == "cpu" and args["kind"] in ("cpu", "platform"):
        text += " چون الان پردازنده گلوگاه است، عوض کردن پردازنده بیشترین اثر را دارد."
    return text


def upgrade_facts(args: dict) -> Facts:
    out = {
        "kind": args["kind"],
        "costToman": args["costToman"],
        "gpu": args.get("gpu") if args.get("gpu") is not None else None,
        "cpu": args.get("cpu") if args.get("cpu") is not None else None,
        "games": args["games"],
        "oldAvgFps": js_round(args["oldAvgFps"]),
        "newAvgFps": js_round(args["newAvgFps"]),
        "gainPct": js_round(args["gainPct"]),
        "gainPerMillion": float(js_to_fixed(args["gainPerMillion"], 2)),
        "oldLimiter": args["oldLimiter"],
    }
    if args.get("apps") is not None:
        out["apps"] = args["apps"]
    return out


# ---------------------------------------------------------------------------
# "Daily jobs" mode — no graphics card, no FPS, no bottleneck. The score is
# the daily-use index (0.6 × single + 0.4 × multi, i5-12400F = 100).
# ---------------------------------------------------------------------------

DAILY_IGPU_SENTENCE = "تصویر را گرافیک داخلی پردازنده تأمین می‌کند و برای وب‌گردی، کارهای اداری، فیلم و تماس تصویری کافی است."


def _daily_perf(args: dict) -> str:
    return f"پردازنده‌اش ({args['cpu']}) حدود {format_decimal_fa(args['x'], 1)} برابر سیستم مرجع در کارهای روزمره سرعت دارد"


def value_template_daily(args: dict) -> str:
    return (
        f"این سیستم بدون کارت گرافیک با {format_millions_toman(args['totalToman'])}، {_daily_perf(args)}؛ "
        f"یعنی {format_decimal_fa(args['scorePerMillion'], 2)} امتیاز به ازای هر میلیون تومان که بهترین نسبت بین گزینه‌هاست. "
        f"{DAILY_IGPU_SENTENCE}"
    )


def best_template_daily(args: dict) -> str:
    return (
        f"اگر سرعت بیشتر برایت مهم است، این سریع‌ترین سیستم بدون کارت گرافیکی است که در بودجه {format_millions_toman(args['budgetToman'])} جا می‌شود و {_daily_perf(args)}. "
        f"{DAILY_IGPU_SENTENCE}"
    )


def stretch_template_daily(args: dict) -> str:
    return (
        f"با {format_millions_toman(args['extraToman'])} بیشتر از بودجه، پردازنده‌ای حدود {to_fa_digits(js_round(args['gainPct']))}٪ سریع‌تر برای کارهای روزمره می‌گیری. "
        f"{DAILY_IGPU_SENTENCE}"
    )


def build_facts_daily(args: dict) -> Facts:
    """AI facts for a daily card: no gpu, no games, no limiter."""
    return {
        "mode": "daily",
        "cardId": args["cardId"],
        "cardTitle": args["cardTitle"],
        "budgetToman": args["budgetToman"],
        "totalToman": args["totalToman"],
        "remainingToman": args["budgetToman"] - args["totalToman"],
        "cpu": args["cpu"],
        "gpu": "ندارد (گرافیک داخلی پردازنده)",
        "ramGb": args["ramGb"],
        "ssdGb": args["ssdGb"],
        "dailyScore": js_round(args["score"]),
        "x": round(args["score"] / 100.0, 2),
        "scorePerMillion": float(js_to_fixed(args["scorePerMillion"], 2)),
        "stretchExtraToman": args["stretchExtraToman"],
        "stretchGainPct": args["stretchGainPct"],
    }


# ---------------------------------------------------------------------------
# «سیستم شخصی‌سازی‌شده» — a recommended build with parts the user swapped
# (POST /api/build/custom). Not a ranking claim, just what the build does.
# ---------------------------------------------------------------------------

def _custom_budget_sentence(total: int, budget: int) -> str:
    if total > budget:
        return f"{format_millions_toman(total - budget)} بیشتر از بودجه‌ات است."
    if total < budget:
        return f"{format_millions_toman(budget - total)} از بودجه‌ات باقی می‌ماند."
    return "دقیقاً به اندازه بودجه‌ات است."


def custom_template(args: dict) -> str:
    return (
        f"این سیستم را خودت شخصی‌سازی کرده‌ای: با {format_millions_toman(args['totalToman'])} حدود "
        f"{to_fa_digits(js_round(args['avgFps']))} فریم می‌دهد و "
        f"{_custom_budget_sentence(args['totalToman'], args['budgetToman'])} "
        f"{limiter_sentence(args['limiter'])}"
    )


def custom_template_index(args: dict) -> str:
    return (
        f"این سیستم را خودت شخصی‌سازی کرده‌ای: با {format_millions_toman(args['totalToman'])}، {_app_perf(args)} و "
        f"{_custom_budget_sentence(args['totalToman'], args['budgetToman'])} "
        f"{limiter_sentence_work(args['limiter'])}"
    )


def custom_template_daily(args: dict) -> str:
    return (
        f"این سیستم را خودت شخصی‌سازی کرده‌ای: با {format_millions_toman(args['totalToman'])}، {_daily_perf(args)} و "
        f"{_custom_budget_sentence(args['totalToman'], args['budgetToman'])} "
        f"{DAILY_IGPU_SENTENCE}"
    )
