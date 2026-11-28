"""Persian strings the BACKEND itself emits (explanation templates, compat
checklist, upgrade warnings, part specs, relative times, units).

This used to be a wholesale copy of the frontend's src/lib/fa.ts; keys that no
backend code reads were removed (the UI strings live in the frontend copy)."""

fa = {
    "build": {
        "cardTitles": {"value": "به‌صرفه‌ترین", "best": "بیشترین فریم", "stretch": "با کمی بیشتر", "target": "ارزان‌ترین برای هدف فریم", "custom": "سیستم شخصی‌سازی‌شده"},
        "cardTitlesDaily": {"value": "به‌صرفه‌ترین", "best": "بیشترین عملکرد", "stretch": "با کمی بیشتر", "custom": "سیستم شخصی‌سازی‌شده"},
        "diminishing": lambda price: f"از حدود {price} میلیون تومان به بعد، هر ۱۰ میلیون تومان بیشتر کمتر از ۳ فریم اضافه می‌کند.",
    },
    "compat": {
        "socket": lambda s: f"سوکت پردازنده با مادربرد سازگار است ({s})",
        "memory": lambda m: f"نوع رم با مادربرد سازگار است ({m})",
        "psu": lambda have, need: f"منبع تغذیه کافی است ({have} وات، نیاز: {need} وات)",
        "gpuFits": lambda length, max: f"کارت گرافیک در کیس جا می‌شود ({length} از {max} میلی‌متر)",
        "moboFits": lambda ff: f"مادربرد در کیس جا می‌شود ({ff})",
        "coolerFits": lambda h, max: f"خنک‌کننده در کیس جا می‌شود ({h} از {max} میلی‌متر)",
        "stockCooler": "پردازنده خنک‌کننده داخل جعبه دارد",
        "lengthEstimated": "طول کارت گرافیک تخمینی است",
    },
    "upgrade": {
        "kind": {"gpu": "فقط کارت گرافیک", "cpu": "فقط پردازنده", "platform": "پردازنده + مادربرد", "both": "کارت گرافیک + پردازنده"},
        "warn": {
            "psuAdded": lambda w: f"پاور فعلی کافی نیست؛ یک پاور {w} واتی هم به سبد اضافه شد.",
            "psuAssumed": "وات پاور را وارد نکردی؛ ۴۵۰ وات فرض شد.",
            "caseUnknown": lambda length: f"طول این کارت {length} میلی‌متر است؛ مطمئن شو در کیست جا می‌شود.",
            "bios": "برای مادربردهای قدیمی AM4 ممکن است قبل از نصب پردازنده جدید به‌روزرسانی BIOS لازم باشد.",
            "cooler": "این پردازنده توان بالایی دارد؛ شاید خنک‌کننده فعلی کافی نباشد.",
            "ramReplaced": "رم فعلی با مادربرد جدید سازگار نیست؛ رم جدید هم به سبد اضافه شد.",
            "ramLow": lambda have, app, need: f"رم فعلی ({have} گیگابایت) برای {app} کم است؛ دست‌کم {need} گیگابایت رم لازم است. ارتقای رم را هم در نظر بگیر.",
        },
    },
    "part": {
        "spec": {
            "chip": "چیپ گرافیک", "vram": "حافظه گرافیک", "power": "توان مصرفی", "length": "طول کارت", "socket": "سوکت",
            "memoryType": "نوع رم", "packaging": "بسته‌بندی", "cooler": "خنک‌کننده داخل جعبه", "chipset": "چیپ‌ست",
            "formFactor": "فرم فاکتور", "capacity": "ظرفیت", "speed": "سرعت", "watt": "توان", "rating": "استاندارد",
            "maxGpu": "بیشترین طول کارت گرافیک", "maxCooler": "بیشترین ارتفاع خنک‌کننده", "iface": "رابط", "height": "ارتفاع",
            "yes": "دارد", "no": "ندارد", "box": "باکس", "tray": "تری (بدون جعبه)",
        },
    },
    "time": {
        "justNow": "همین الان",
        "minutesAgo": lambda n: f"{n} دقیقه پیش",
        "hoursAgo": lambda n: f"{n} ساعت پیش",
        "daysAgo": lambda n: f"{n} روز پیش",
    },
    "common": {"watt": "وات", "mm": "میلی‌متر", "gb": "گیگابایت"},
}
