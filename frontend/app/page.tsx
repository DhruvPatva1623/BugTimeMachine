import { Nav } from "@/components/nav";
import { Hero } from "@/components/hero";
import { StackStrip } from "@/components/stack-strip";
import { Features } from "@/components/features";
import { HowItWorks } from "@/components/how-it-works";
import { Privacy } from "@/components/privacy";
import { Faq } from "@/components/faq";
import { FinalCta } from "@/components/final-cta";
import { Footer } from "@/components/footer";

export default function Page() {
  return (
    <main className="relative">
      <Nav />
      <Hero />
      <StackStrip />
      <Features />
      <HowItWorks />
      <Privacy />
      <Faq />
      <FinalCta />
      <Footer />
    </main>
  );
}
