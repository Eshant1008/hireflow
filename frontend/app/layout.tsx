import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "HireFlow — AI Candidate Screening & Interview Intelligence",
  description: "Evidence-grounded recruitment intelligence platform for human recruiters.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className={`${inter.className} min-h-screen bg-slate-50 text-slate-900 flex flex-col`}>
        <header className="border-b border-slate-200 bg-white shadow-xs">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
            <div className="flex items-center space-x-3">
              <div className="w-8 h-8 rounded-lg bg-indigo-600 flex items-center justify-center text-white font-bold text-lg">
                H
              </div>
              <span className="font-semibold text-xl tracking-tight text-slate-900">
                HireFlow
              </span>
              <span className="text-xs px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 font-medium border border-indigo-100">
                v1.0
              </span>
            </div>
            <div className="hidden sm:flex items-center space-x-3 text-xs font-medium text-slate-500">
              <span>Evidence, not guesswork</span>
              <span aria-hidden="true">•</span>
              <span className="text-slate-700 font-semibold">Human-in-the-Loop</span>
            </div>
          </div>
        </header>

        <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8">
          {children}
        </main>

        <footer className="border-t border-slate-200 bg-white py-4 px-4 text-center text-xs text-slate-500">
          HireFlow Candidate Screening &amp; Interview Intelligence • Submitted material may be processed by the configured AI provider (Google Gemini) • Recruiter retains final hiring decision
        </footer>
      </body>
    </html>
  );
}
