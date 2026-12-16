import "./globals.css";
import { Lato } from "next/font/google";
import Nav from "../components/Nav";
import Footer from "../components/Footer";
import { AuthProvider } from "../components/AuthProvider";

const lato = Lato({ subsets: ["latin"], weight: ["400", "700", "900"], variable: "--font-lato" });

export const metadata = {
  title: "ValueLens — worldwide value investing research",
  description: "Estimated fair value versus the current price for stocks across major world exchanges.",
};

export const dynamic = "force-dynamic";

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body className={lato.variable}>
        <AuthProvider>
          <Nav />
          <main>{children}</main>
          <Footer />
        </AuthProvider>
      </body>
    </html>
  );
}
