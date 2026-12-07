import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";

// Manrope (SIL Open Font License, see fonts/OFL.txt), shipped with the app so
// the page looks the same everywhere and building never needs the internet.
const manrope = localFont({
  src: "./fonts/Manrope-Variable.ttf",
  variable: "--font-ui",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Short Video Editor",
  description: "Edit short videos by chatting with AI.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={manrope.variable}>
      <body>{children}</body>
    </html>
  );
}
