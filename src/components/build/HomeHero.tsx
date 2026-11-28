import { faHome } from "@/lib/fa/home";

/** Home page heading: the product statement as h1 and a tagline that covers
 *  all three uses (gaming / work software / daily). The logo in the header
 *  already says the name, so there is no wordmark here. */
export default function HomeHero() {
  return (
    <div className="text-center mt-10 md:mt-14">
      <h1 className="text-2xl md:text-[32px] font-bold text-ink leading-[1.4] text-balance">{faHome.heroTitle}</h1>
      <p className="text-sm md:text-base text-muted mt-2 leading-6 text-balance">{faHome.tagline}</p>
    </div>
  );
}
