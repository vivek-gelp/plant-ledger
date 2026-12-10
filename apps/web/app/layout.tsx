import "./globals.css";
import type { ReactNode } from "react";

export const metadata = { title: "Plant Ledger", description: "Rupees lost each day at a solar plant, split by cause." };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (<html lang="en"><body><main>{children}</main></body></html>);
}
