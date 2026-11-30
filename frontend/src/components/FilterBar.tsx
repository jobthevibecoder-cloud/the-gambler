'use client';

import { useState } from 'react';
import { Filter, X, ChevronDown } from 'lucide-react';
import { FilterState } from '@/lib/types';

interface FilterBarProps {
  onFiltersChange: (filters: Partial<FilterState>) => void;
  currentFilters: FilterState;
}

export function FilterBar({ onFiltersChange, currentFilters }: FilterBarProps) {
  const [isExpanded, setIsExpanded] = useState(false);
  const [localFilters, setLocalFilters] = useState(currentFilters);

  const handleChange = (key: keyof FilterState, value: any) => {
    const newFilters = { ...localFilters, [key]: value };
    setLocalFilters(newFilters);
  };

  const applyFilters = () => {
    onFiltersChange(localFilters);
  };

  const resetFilters = () => {
    const defaults: FilterState = {
      minute_min: 0,
      minute_max: 120,
      signal_status: null,
      competition: null,
      score_state: null,
      min_gap: 0,
    };
    setLocalFilters(defaults);
    onFiltersChange(defaults);
  };

  const hasActiveFilters = () => {
    return (
      localFilters.minute_min > 0 ||
      localFilters.minute_max < 120 ||
      localFilters.signal_status ||
      localFilters.competition ||
      localFilters.score_state ||
      localFilters.min_gap > 0
    );
  };

  return (
    <div className="mb-4">
      <div className="flex flex-wrap items-center gap-3">
        <button
          onClick={() => setIsExpanded(!isExpanded)}
          className="flex items-center gap-2 px-3 py-2 bg-card border border-border rounded-lg hover:bg-accent transition-colors"
        >
          <Filter className="h-4 w-4" />
          <span className="text-sm font-medium">Filters</span>
          {hasActiveFilters() && (
            <span className="px-2 py-0.5 text-xs bg-accent rounded-full">
              {Object.values(localFilters).filter(v => v !== null && v !== 0 && v !== '').length}
            </span>
          )}
          <ChevronDown 
            className={`h-4 w-4 transition-transform ${isExpanded ? 'rotate-180' : ''}`} 
          />
        </button>

        {hasActiveFilters() && (
          <button
            onClick={resetFilters}
            className="flex items-center gap-1 px-3 py-2 text-sm text-muted-foreground hover:text-foreground bg-card border border-border rounded-lg transition-colors"
          >
            <X className="h-4 w-4" />
            Clear
          </button>
        )}

        <div className="flex-1" />
        
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <span>Minute</span>
          <input
            type="number"
            min="0"
            max="120"
            value={localFilters.minute_min}
            onChange={(e) => handleChange('minute_min', parseInt(e.target.value) || 0)}
            className="w-16 px-2 py-1 bg-input border border-border rounded text-foreground"
          />
          <span>–</span>
          <input
            type="number"
            min="0"
            max="120"
            value={localFilters.minute_max}
            onChange={(e) => handleChange('minute_max', parseInt(e.target.value) || 120)}
            className="w-16 px-2 py-1 bg-input border border-border rounded text-foreground"
          />
        </div>

        <select
          value={localFilters.signal_status || ''}
          onChange={(e) => handleChange('signal_status', e.target.value || null)}
          className="px-3 py-2 bg-input border border-border rounded text-foreground text-sm"
        >
          <option value="">All Signals</option>
          <option value="REVIEW">REVIEW</option>
          <option value="WATCH">WATCH</option>
          <option value="NO_SIGNAL">NO SIGNAL</option>
        </select>

        <input
          type="number"
          min="0"
          max="1"
          step="0.01"
          placeholder="Min gap"
          value={localFilters.min_gap || ''}
          onChange={(e) => handleChange('min_gap', parseFloat(e.target.value) || 0)}
          className="w-24 px-2 py-1 bg-input border border-border rounded text-foreground text-sm"
        />
      </div>

      {isExpanded && (
        <div className="mt-3 flex flex-wrap gap-3 p-3 bg-card border border-border rounded-lg">
          <div className="flex items-center gap-2">
            <label className="text-sm text-muted-foreground">Competition</label>
            <input
              type="text"
              placeholder="Filter by competition..."
              value={localFilters.competition || ''}
              onChange={(e) => handleChange('competition', e.target.value || null)}
              className="px-2 py-1 bg-input border border-border rounded text-foreground text-sm w-48"
            />
          </div>

          <div className="flex items-center gap-2">
            <label className="text-sm text-muted-foreground">Score State</label>
            <select
              value={localFilters.score_state || ''}
              onChange={(e) => handleChange('score_state', e.target.value || null)}
              className="px-2 py-1 bg-input border border-border rounded text-foreground text-sm"
            >
              <option value="">All</option>
              <option value="level">Level</option>
              <option value="home_lead_1">Home +1</option>
              <option value="away_lead_1">Away +1</option>
              <option value="home_lead_2+">Home +2+</option>
              <option value="away_lead_2+">Away +2+</option>
            </select>
          </div>

          <button
            onClick={applyFilters}
            className="ml-auto px-4 py-2 bg-accent text-accent-foreground rounded hover:bg-accent/80 text-sm font-medium"
          >
            Apply Filters
          </button>
        </div>
      )}
    </div>
  );
}