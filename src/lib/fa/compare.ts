// Public /compare page (shareable comparison of 2–3 builds).

export const faCompare = {
  pageTitle: "مقایسه سیستم‌ها",
  crumb: "مقایسه",
  tableTitle: "سیستم‌ها کنار هم",
  intro: "مقایسهٔ سیستم‌هایی که از یک لینک آمده‌اند؛ قیمت‌ها همین حالا دوباره حساب شده‌اند.",
  column: (n: string) => `سیستم ${n}`,
  invalidTitle: "این لینک مقایسه کامل نیست",
  invalidBody: "برای مقایسه دست‌کم دو سیستم لازم است. مقایسه را از صفحهٔ «ذخیره‌شده‌ها» بساز و لینکش را کپی کن.",
  invalidCta: "ذخیره‌شده‌ها",
  colInvalidLink: "لینک این سیستم نامعتبر است.",
  colGone: (category: string) => `قطعهٔ ${category} دیگر قیمت ندارد.`,
  colIncompatible: "قطعه‌های این سیستم دیگر با هم سازگار نیستند.",
  colFailed: "محاسبهٔ این سیستم ناموفق بود؛ بعداً دوباره امتحان کن.",
  open: "باز کردن",
  openAria: (name: string) => `باز کردن «${name}»`,
  rebuild: "ساخت دوباره بدون قطعه‌های ثابت",
};
