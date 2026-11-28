import { fa } from "@/lib/fa";

/** Home page heading: small brand wordmark, the product statement as h1 and a
 *  tagline that covers all three uses (gaming / work software / daily). */
export default function HomeHero() {
  return (
    <div className="text-center mt-10 md:mt-14">
      <p className="text-sm font-bold text-brand">{fa.brand}</p>
      <h1 className="text-2xl md:text-[32px] font-bold text-ink leading-[1.4] mt-1 text-balance">{fa.home.heroTitle}</h1>
      <p className="text-sm md:text-base text-muted mt-2 leading-6 text-balance">{fa.home.tagline}</p>
    </div>
  );
}
