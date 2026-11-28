import "./globals.css";
import LogoAnimation from "@/components/logo-animation";
import Navbar from "@/components/Navbar";
import Footer from "@/components/Footer";
import { LocationProvider } from "@/components/LocationContext";
import { LocationDialog } from "@/components/LocationPicker";
import { AuthProvider } from "@/components/auth/AuthProvider";
import { SavedProvider } from "@/components/listing/SavedProvider";
import { Space_Grotesk } from "next/font/google";

const spaceGrotesk = Space_Grotesk({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-space-grotesk",
});

export const metadata = {
  title: {
    default: "ZOURE",
    template: "%s · ZOURE",
  },
  description:
    "Events, activities, fitness, shows and places to eat across Nepal, starting in the Kathmandu Valley.",
};

export const viewport = {
  themeColor: "#000000",
  colorScheme: "dark",
};

// Provider order matters: Saved reads Auth, and both modals (login, location) live inside their providers.
export default function RootLayout({ children }) {
  return (
    <html lang="en" data-scroll-behavior="smooth">
      <body className={spaceGrotesk.variable}>
        <LocationProvider>
          <AuthProvider>
            <SavedProvider>
              <a className="z-skip-link" href="#main">
                Skip to content
              </a>
              <LogoAnimation>
                <Navbar />
              </LogoAnimation>
              <main id="main" tabIndex={-1}>
                {children}
              </main>
              <Footer />
              <LocationDialog />
            </SavedProvider>
          </AuthProvider>
        </LocationProvider>
      </body>
    </html>
  );
}
