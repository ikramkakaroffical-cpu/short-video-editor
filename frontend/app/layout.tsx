import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Short Video Editor",
  description: "Edit short videos by chatting with AI.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
