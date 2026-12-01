// Shared strings: shell (brand, nav, footer, theme), categories, errors, loading,
// time, small common words. Small on purpose: any client component may import it.

export const faBrand = "ترب‌چین";

export const faNav = { build: "اسمبل سیستم", upgrade: "ارتقای سیستم", parts: "قطعات", about: "چطور کار می‌کند", saved: "ذخیره‌شده‌ها", savedCount: (n: string) => `${n} سیستم ذخیره‌شده`, menu: "منو", skip: "پرش به محتوا", breadcrumb: "مسیر صفحه" };

export const faTheme = { toggle: "تغییر حالت روشن یا تیره" };

export const faFooter = {
  disclaimer: "ترب‌چین یک پروژه مستقل است که برای چالش «AI Product Engineer» ترب ساخته شده و هیچ وابستگی رسمی به ترب ندارد. قیمت‌ها از جست‌وجوی عمومی ترب خوانده می‌شوند و ممکن است تغییر کرده باشند؛ قبل از خرید در سایت فروشگاه بررسی کنید.",
};

export const faCategories = {
  gpu: "کارت گرافیک", cpu: "پردازنده", motherboard: "مادربرد", ram: "رم",
  psu: "منبع تغذیه (پاور)", case: "کیس", ssd: "حافظه SSD", cooler: "خنک‌کننده پردازنده",
} as Record<string, string>;

export const faLimiter = {
  gpu: "گلوگاه: کارت گرافیک",
  cpu: "گلوگاه: پردازنده",
  balanced: "پردازنده و گرافیک متعادل",
  balancedPart: "پردازنده و گرافیک",
} as Record<string, string>;

export const faErrors = {
  title: "مشکلی پیش آمد",
  body: "ارتباط با سرور برقرار نشد یا خطای غیرمنتظره‌ای رخ داد. چند لحظه بعد دوباره تلاش کن.",
  retry: "تلاش دوباره",
  notFoundTitle: "صفحه پیدا نشد",
  notFoundBody: "صفحه‌ای که دنبالش بودی وجود ندارد یا جابه‌جا شده است.",
};

export const faLoading = {
  build: "در حال پیدا کردن بهترین ترکیب قطعات…",
  parts: "در حال بارگذاری قطعات…",
};

export const faTime = {
  justNow: "همین الان",
  minutesAgo: (n: string) => `${n} دقیقه پیش`,
  hoursAgo: (n: string) => `${n} ساعت پیش`,
  daysAgo: (n: string) => `${n} روز پیش`,
};

export const faCommon = { million: "میلیون", toman: "تومان", watt: "وات", mm: "میلی‌متر", gb: "گیگابایت", loading: "در حال بارگذاری…", error: "خطایی رخ داد. دوباره تلاش کن." };
