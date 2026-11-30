'use client';

import { 
  TrendingUp, TrendingDown, Minus, 
  AlertTriangle, Eye, XCircle, CheckCircle,
  Clock, Target, BookOpen
} from 'lucide-react';
import { MatchCardData } from '@/lib/types';
import { cn, formatProbability, formatOdds, formatFeedAge, getSignalConfig } from '@/lib/utils';

interface MatchCardProps {
  match: MatchCardData;
}

function getGapIcon(gap: number) {
  if (gap > 0.02) return <TrendingUp className="h-3 w-3 text-green-400" />;
  if (gap < -0.02) return <TrendingDown className="h-3 w-3 text-red-400" />;
  return <Minus className="h-3 w-3 text-muted-foreground" />;
}

function getSignalIcon(signal: string) {
  switch (signal) {
    case 'REVIEW':
      return <CheckCircle className="h-3 w-3" />;
    case 'WATCH':
      return <Eye className="h-3 w-3" />;
    case 'CLOSED':
      return <XCircle className="h-3 w-3" />;
    default:
      return <Minus className="h-3 w-3" />;
  }
}

export function MatchCard({ match }: MatchCardProps) {
  const signal = getSignalConfig(match.signal_status);
  const homeGap = match.home_gap ?? 0;
  const drawGap = match.draw_gap ?? 0;
  const awayGap = match.away_gap ?? 0;

  // Determine best outcome
  const gaps = { home: homeGap, draw: drawGap, away: awayGap };
  const bestOutcome = Object.entries(gaps).reduce((a, b) => Math.abs(a[1]) > Math.abs(b[1]) ? a : b)[0];
  const bestGap = gaps[bestOutcome as keyof typeof gaps];

  return (
    <div className={cn(
      'bg-card border border-border rounded-lg p-4 transition-all',
      'hover:border-accent/50 hover:shadow-lg'
    )}>
      {/* Header */}
      <div className="flex items-start justify-between gap-2 mb-3">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 text-xs text-muted-foreground mb-1">
            <span className="font-medium">{match.competition_name}</span>
            {match.match_minute && (
              <>
                <span className="flex items-center gap-1">
                  <Clock className="h-3 w-3" />
                  {match.match_minute}'
                </span>
              </>
            )}
          </div>
          <div className="flex items-center gap-3 font-medium">
            <span className="truncate">{match.home_team_name}</span>
            <span className="text-foreground/60">vs</span>
            <span className="truncate">{match.away_team_name}</span>
          </div>
        </div>
        <span className={cn(
          'px-2 py-1 text-xs font-medium rounded border whitespace-nowrap flex items-center gap-1',
          signal.className
        )}>
          {getSignalIcon(match.signal_status)}
          {signal.label}
        </span>
      </div>

      {/* Score & Minute */}
      <div className="flex items-center justify-between mb-3 p-3 bg-muted/50 rounded">
        <div className="flex items-center gap-4">
          <span className="text-2xl font-mono font-bold tabular-nums">
            {match.score_home ?? 0} - {match.score_away ?? 0}
          </span>
          {match.match_minute && match.status === 'halftime' && (
            <span className="text-xs text-muted-foreground">HT</span>
          )}
        </div>
        <div className="text-right">
          <div className="text-xs text-muted-foreground">Feed Age</div>
          <div className="font-mono text-sm">{formatFeedAge(match.feed_age_seconds)}</div>
        </div>
      </div>

      {/* Model vs Market Probabilities */}
      <div className="space-y-2 mb-3">
        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span className="w-20">Outcome</span>
          <span className="w-24 text-center">Model</span>
          <span className="w-24 text-center">Market</span>
          <span className="w-20 text-center">Gap</span>
        </div>
        
        {[
          { label: 'Home', model: match.model_home_win, market: match.market_home_fair, gap: homeGap },
          { label: 'Draw', model: match.model_draw, market: match.market_draw_fair, gap: drawGap },
          { label: 'Away', model: match.model_away_win, market: match.market_away_fair, gap: awayGap },
        ].map(({ label, model, market, gap }) => (
          <div key={label} className="flex items-center justify-between text-sm">
            <span className="w-20 font-medium">{label}</span>
            <span className="w-24 text-center font-mono tabular-nums">
              {formatProbability(model)}
            </span>
            <span className="w-24 text-center font-mono tabular-nums text-muted-foreground">
              {formatProbability(market)}
            </span>
            <span className={cn(
              'w-20 text-center font-mono tabular-nums font-medium',
              gap > 0.02 ? 'text-green-400' : gap < -0.02 ? 'text-red-400' : 'text-muted-foreground'
            )}>
              {gap > 0 ? '+' : ''}{(gap * 100).toFixed(1)}%
            </span>
          </div>
        ))}
      </div>

      {/* Best Odds & Bookmaker */}
      {(match.best_bookmaker || match.best_odds_home) && (
        <div className="border-t border-border pt-3 mb-3">
          <div className="flex items-center justify-between text-xs text-muted-foreground mb-1">
            <span>Best Odds</span>
            <span className="font-medium">{match.best_bookmaker}</span>
          </div>
          <div className="flex justify-between text-sm font-mono tabular-nums">
            <span>{formatOdds(match.best_odds_home)}</span>
            <span>{formatOdds(match.best_odds_draw)}</span>
            <span>{formatOdds(match.best_odds_away)}</span>
          </div>
        </div>
      )}

      {/* Signal Reasons & Data Quality */}
      <div className="space-y-1 text-xs text-muted-foreground">
        {match.signal_reasons.length > 0 && (
          <div className="flex items-start gap-1 p-2 bg-muted/30 rounded">
            <AlertTriangle className="h-3 w-3 flex-shrink-0 mt-0.5" />
            <span>{match.signal_reasons[0]}</span>
          </div>
        )}
        
        <div className="flex items-center gap-4">
          <span className="flex items-center gap-1">
            <Target className="h-3 w-3" />
            Uncertainty: {match.model_uncertainty ? (match.model_uncertainty * 100).toFixed(1) : '—'}%
          </span>
          <span className="flex items-center gap-1">
            <BookOpen className="h-3 w-3" />
            Team: {(match.team_data_coverage * 100).toFixed(0)}%
          </span>
          <span className="flex items-center gap-1">
            <BookOpen className="h-3 w-3" />
            Player: {(match.player_data_coverage * 100).toFixed(0)}%
          </span>
        </div>
      </div>

      {/* Best Edge Indicator */}
      {Math.abs(bestGap) > 0.02 && (
        <div className={cn(
          'mt-3 p-2 rounded text-xs font-medium text-center',
          bestGap > 0 ? 'bg-green-500/10 text-green-400' : 'bg-red-500/10 text-red-400'
        )}>
          {getGapIcon(bestGap)}
          {bestOutcome.charAt(0).toUpperCase() + bestOutcome.slice(1)} edge: {bestGap > 0 ? '+' : ''}{(bestGap * 100).toFixed(1)}%
        </div>
      )}
    </div>
  );
}