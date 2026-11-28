import Hero from "../components/HeroSection";
import HomeListings from "@/components/HomeListings";
import BrowseByVibe from "@/components/BrowseByVibe";
import HowItWorks from "../components/HowItWorks";
import HostYourEvent from "../components/HostYourEvent";
export default function HomePage() {
  return (
    <>
      <Hero />
      <HomeListings title="Events &" category="events" href="/events" showLocationNotice />
      <BrowseByVibe/>
      <HomeListings title="Trending" href="/search" />
      <HomeListings title="Dine nearby" category="bites" href="/bites" />
      <HowItWorks />
      <HostYourEvent />
    </>
  );
}