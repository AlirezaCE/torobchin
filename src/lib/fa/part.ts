// Single part page (/part/[id]). Rendered by server components only.

export const faPart = {
  sellers: "فروشنده‌ها",
  metaDescription: (name: string, price: string | null, shops: string) =>
    price
      ? `${name}؛ ارزان‌ترین قیمت امروز ${price} در ${shops} فروشگاه، با تاریخچه قیمت و مشخصات در ترب‌چین.`
      : `${name}؛ قیمت فروشنده‌ها، تاریخچه قیمت و مشخصات در ترب‌چین.`,
  cheapest: "ارزان‌ترین",
  soldBy: (shop: string, city: string) => (city ? `${shop} • ${city}` : shop),
  gameCol: "بازی",
  fpsLegend: "نوار رنگی: کمتر از ۳۰ فریم قرمز، ۳۰ تا ۵۹ زرد، ۶۰ به بالا سبز.",
  historyMin: (v: string) => `کمترین ۳۰ روز اخیر: ${v}`,
  historyMax: (v: string) => `بیشترین ۳۰ روز اخیر: ${v}`,
  historyPoint: (date: string, price: string) => `${date}: ${price}`,
  historyMillion: (v: string) => `${v} م`,
  badge: {
    vram: (n: string) => `حافظه ${n} گیگ`,
    watt: (n: string) => `${n} وات`,
    length: (n: string) => `طول ${n} میلی‌متر`,
    capacity: (n: string) => `${n} گیگ`,
    caseGpu: (n: string) => `کارت تا ${n} میلی‌متر`,
    height: (n: string) => `ارتفاع ${n} میلی‌متر`,
  },
  buyFrom: (shop: string) => `خرید از ${shop}`,
  history: "تغییرات قیمت",
  historyAxis: "کمترین قیمت (میلیون تومان)",
  historyAria: (days: string, min: string, max: string) =>
    `نمودار کمترین قیمت در ${days} روز اخیر، بین ${min} و ${max}.`,
  noHistory: "هنوز سابقه قیمت کافی برای این کالا ثبت نشده است.",
  specs: "مشخصات",
  fpsTitle: "فریم تخمینی در بازی‌ها",
  fpsCaption: "فریم با فرض اینکه پردازنده گلوگاه نباشد.",
  cpuFpsCaption: "سقف فریم این پردازنده با فرض اینکه کارت گرافیک گلوگاه نباشد.",
  spec: {
    chip: "چیپ گرافیک", vram: "حافظه گرافیک", power: "توان مصرفی", length: "طول کارت", socket: "سوکت",
    memoryType: "نوع رم", packaging: "بسته‌بندی", cooler: "خنک‌کننده داخل جعبه", chipset: "چیپ‌ست",
    formFactor: "فرم فاکتور", capacity: "ظرفیت", speed: "سرعت", watt: "توان", rating: "استاندارد",
    maxGpu: "بیشترین طول کارت گرافیک", maxCooler: "بیشترین ارتفاع خنک‌کننده", iface: "رابط", height: "ارتفاع",
    yes: "دارد", no: "ندارد", box: "باکس", tray: "تری (بدون جعبه)",
  } as Record<string, string>,
};
