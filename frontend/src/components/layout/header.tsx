"use client";
import Link from "next/link";
import { Aperture, Settings2 } from "lucide-react";
import { Button } from "@/components/ui/button";

export function Header({ active, settings }: { active: "library" | "world" | "lab" | "experiments" | "settings"; settings?: () => void }) {
  return (
    <header className="topbar">
      <Link className="brand" href="/" aria-label="EvolutionX world library">
        <span className="brand-mark"><Aperture size={21} strokeWidth={1.8} /></span>
        <span>EVOLUTION<span className="accent">X</span></span>
      </Link>
      <nav className="top-nav" aria-label="Main navigation">
        <Link href="/" aria-current={active === "library" ? "page" : undefined}><span className="nav-wide">World Library</span><span className="nav-short">Library</span></Link>
        <Link href="/world" aria-current={active === "world" ? "page" : undefined}><span className="nav-wide">Living World</span><span className="nav-short">World</span></Link>
        <Link href="/lab" aria-current={active === "lab" ? "page" : undefined}><span className="nav-wide">Training Lab</span><span className="nav-short">Lab</span></Link>
        <Link href="/experiments" aria-current={active === "experiments" ? "page" : undefined}><span className="nav-wide">Experiments</span><span className="nav-short">Studies</span></Link>
      </nav>
      <div className="header-right">
        {settings && <Button variant="ghost" size="icon" aria-label="Settings" title="Settings" onClick={settings}><Settings2 size={19} /></Button>}
      </div>
    </header>
  );
}
