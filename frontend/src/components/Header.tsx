'use client';

import { Brain, Zap, Shield, AlertTriangle } from 'lucide-react';

export function Header() {
  return (
    <header className="border-b border-border bg-card/50 backdrop-blur-sm sticky top-0 z-40">
      <div className="max-w-full mx-auto px-4 md:px-6 lg:px-8">
        <div className="flex h-16 items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2">
              <Brain className="h-6 w-6 text-accent" />
              <span className="text-xl font-bold tracking-tight">Probabilitz</span>
            </div>
            <div className="hidden md:flex items-center gap-4 text-sm text-muted-foreground">
              <span className="flex items-center gap-1 px-2 py-1 rounded bg-accent">
                <Zap className="h-3 w-3" />
                Live
              </span>
              <span className="flex items-center gap-1 px-2 py-1 rounded bg-green-500/20 text-green-400">
                <Shield className="h-3 w-3" />
                Paper Mode
              </span>
            </div>
          </div>
          <div className="flex items-center gap-4 text-sm text-muted-foreground">
            <span className="font-mono" id="clock"></span>
          </div>
        </div>
      </div>
    </header>
  );
}