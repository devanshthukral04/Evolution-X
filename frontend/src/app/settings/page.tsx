"use client";

import Link from "next/link";
import { Settings2 } from "lucide-react";
import { Header } from "@/components/layout/header";
import { PreferencesFields } from "@/components/layout/preferences";

export default function SettingsPage() {
  return <>
    <Header active="settings" />
    <main className="library-shell settings-page">
      <div className="section-heading"><div><p className="eyebrow"><Settings2 size={15} /> Workspace preferences</p><h1>Settings</h1></div></div>
      <section className="research-panel" aria-label="Display and persistence preferences"><PreferencesFields /></section>
      <Link className="back-link" href="/">Return to World Library</Link>
    </main>
  </>;
}
