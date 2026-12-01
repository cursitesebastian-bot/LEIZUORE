import Hero from "../components/HeroSection";
import HomeListings from "@/components/HomeListings";
import BrowseByVibe from "@/components/BrowseByVibe";
import HowItWorks from "../components/HowItWorks";
import HostYourEvent from "../components/HostYourEvent";
export default function HomePage() {
  return (
    <>
      <Hero />
      <HomeListings variant="events" />
      <BrowseByVibe/>
      <HomeListings variant="trending" />
      <HomeListings variant="dining" />
      <HowItWorks />
      <HostYourEvent />
    </>
  );
}