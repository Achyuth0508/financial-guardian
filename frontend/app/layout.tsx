import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Financial Guardian",
  description: "AI-assisted financial compliance and risk intelligence (synthetic demo data)",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
