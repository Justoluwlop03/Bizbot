import type { Metadata, Viewport } from "next";
import "@fontsource-variable/inter";
import "@fontsource-variable/playfair-display";
import Providers from "@/components/Providers";
import "./globals.css";


export const metadata: Metadata = {
  title: { default: "Gold Seller AI", template: "%s · Gold Seller AI" },
  description: "Admin dashboard for the Gold Seller AI sales assistant",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = { themeColor: "#07060a", width: "device-width", initialScale: 1, viewportFit: "cover" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
