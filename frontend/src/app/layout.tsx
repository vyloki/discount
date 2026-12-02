import type { Metadata } from "next";
import "./layers.css";
import "./globals.css";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "DiscountHunter — Real-Time Grocery Deal & Price Tracker",
  description:
    "Track 50%+ live verified discounts and compare grocery prices across BigBasket, Amazon, Flipkart Minutes, Zepto, Blinkit, and Swiggy Instamart.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" data-theme="dark" suppressHydrationWarning>
      <body className="bg-body text-primary antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
