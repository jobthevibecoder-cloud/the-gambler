'use client';

import { useEffect, useState } from 'react';
import { MatchCard } from '@/components/MatchCard';
import { FilterBar } from '@/components/FilterBar';
import { Header } from '@/components/Header';
import { useDashboardStore } from '@/lib/store';

export default function Dashboard() {
  const { matches, isLoading, error, fetchMatches, setFilters } = useDashboardStore();

  useEffect(() => {
    fetchMatches();
    const interval = setInterval(fetchMatches, 15000); // Poll every 15 seconds
    return () => clearInterval(interval);
  }, [fetchMatches]);

  return (
    <div className="min-h-screen bg-background">
      <Header />
      <main className="p-4 md:p-6 lg:p-8">
        <FilterBar onFiltersChange={setFilters} />
        
        {isLoading && (
          <div className="flex justify-center py-12">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-accent"></div>
          </div>
        )}
        
        {error && (
          <div className="text-center py-8 text-destructive">
            Error loading matches: {error}
            <button 
              onClick={fetchMatches}
              className="ml-4 px-4 py-2 bg-accent rounded hover:bg-accent/80"
            >
              Retry
            </button>
          </div>
        )}
        
        {!isLoading && !error && (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5">
            {matches.map((match) => (
              <MatchCard key={match.fixture_id} match={match} />
            ))}
          </div>
        )}
        
        {!isLoading && !error && matches.length === 0 && (
          <div className="text-center py-12 text-muted-foreground">
            No live matches found. Try adjusting filters.
          </div>
        )}
      </main>
    </div>
  );
}