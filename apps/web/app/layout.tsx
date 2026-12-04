import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Shoption Complaint Portal",
  description: "Voice complaint intake and resolution tracking for Shoption operations.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen font-sans antialiased">{children}</body>
    </html>
  );
}
