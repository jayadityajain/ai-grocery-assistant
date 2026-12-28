import type { Metadata, Viewport } from "next";
import { Archivo } from "next/font/google";
import { LarderProvider } from "@/components/store";
import { TimerAlarm } from "@/components/timers";
import { Toast } from "@/components/toast";
import "./globals.css";

const archivo = Archivo({ variable: "--font-archivo", subsets: ["latin", "latin-ext"], axes: ["wdth"] });

export const metadata: Metadata = {
  title: "Larder",
  description: "Plan dinner from what is at home, and shop for the rest.",
};
export const viewport: Viewport = { themeColor: "#eef2f7" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={archivo.variable}>
      <body>
        <LarderProvider>
          {children}
          <Toast />
          <TimerAlarm />
        </LarderProvider>
      </body>
    </html>
  );
}
