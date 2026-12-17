import { TextScale } from "@/features/shell/TextScale";
import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "North Crest Desk",
  description: "Operating desk for a home-services company",
};

// The iPhone app keeps the page clear of the notch and home bar itself (contentInset in apps/mobile/capacitor.config.ts).
export const viewport: Viewport = { themeColor: "#111111" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <head>
        <script
          // biome-ignore lint/security/noDangerouslySetInnerHtml: static theme bootstrap, no user input
          dangerouslySetInnerHTML={{
            __html: "try{if(localStorage.getItem('nc-theme')==='light')document.documentElement.classList.remove('dark')}catch(e){}",
          }}
        />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link
          href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,560;9..144,640&family=Outfit:wght@380;520;640&display=swap"
          rel="stylesheet"
        />
      </head>
      <body>
        <TextScale />
        {children}
      </body>
    </html>
  );
}
