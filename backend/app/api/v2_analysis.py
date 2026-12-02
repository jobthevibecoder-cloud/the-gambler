# V2 Analysis API Endpoints
"""
API endpoints for V2 analysis flow:
- Match list with pre-match analysis
- Team pre-match analysis
- Initial percentage split
- 70-minute live analysis
- Final prediction
- Result recording
"""

from fastapi import APIRouter, HTTPException, Query, Depends
from typing import List, Optional
from datetime import datetime
import asyncio

from app.normalization.v2_schemas import (
    MatchAssessment, MatchListItem, DashboardMatchDetail,
    MatchStatus, TeamSide, TeamAnalysis, TeamLiveAnalysis,
)
from app.services.v2_analysis import create_v2_analysis_service, V2AnalysisService

router = APIRouter(prefix="/api/v2/analysis", tags=["V2 Analysis"])


# Dependency
def get_v2_service() -> V2AnalysisService:
    return create_v2_analysis_service()


@router.get("/matches", response_model=List[MatchListItem])
async def list_matches(
    status: Optional[MatchStatus] = Query(None, description="Filter by match status"),
    competition: Optional[str] = Query(None, description="Filter by competition"),
    date_from: Optional[datetime] = Query(None, description="Filter from date"),
    date_to: Optional[datetime] = Query(None, description="Filter to date"),
    limit: int = Query(50, ge=1, le=200),
    service: V2AnalysisService = Depends(get_v2_service),
):
    """List matches available for analysis."""
    provider = service.provider
    matches = await provider.get_live_fixtures()
    
    # Filter
    if status:
        matches = [m for m in matches if m.status == status]
    if competition:
        matches = [m for m in matches if m.competition_name == competition]
    if date_from:
        matches = [m for m in matches if m.scheduled_at >= date_from]
    if date_to:
        matches = [m for m in matches if m.scheduled_at <= date_to]
    
    # Limit
    matches = matches[:limit]
    
    # Convert to list items
    items = []
    for m in matches:
        items.append(MatchListItem(
            fixture_id=m.fixture_id,
            competition=m.competition_name,
            home_team=m.home_team_name,
            away_team=m.away_team_name,
            match_date=m.scheduled_at,
            status=m.status,
            current_minute=m.match_minute or 0,
            score_home=m.score_home or 0,
            score_away=m.score_away or 0,
            home_initial_pct=0,  # Will be populated after pre-match analysis
            away_initial_pct=0,
        ))
    
    return items


@router.get("/matches/{fixture_id}/pre-match", response_model=dict)
async def get_pre_match_analysis(
    fixture_id: str,
    service: V2AnalysisService = Depends(get_v2_service),
):
    """Get complete pre-match analysis for both teams."""
    fixture = await service._get_fixture(fixture_id)
    if not fixture:
        raise HTTPException(status_code=404, detail="Fixture not found")
    
    # Analyze both teams
    home_analysis = await service.analyze_team_pre_match(
        fixture_id, fixture.home_team_id, TeamSide.HOME
    )
    away_analysis = await service.analyze_team_pre_match(
        fixture_id, fixture.away_team_id, TeamSide.AWAY
    )
    
    # Initial percentages
    home_pct, away_pct = service.calculate_initial_percentages(home_analysis, away_analysis)
    
    return {
        "fixture_id": fixture_id,
        "home_team": {
            "name": home_analysis.name,
            "form": home_analysis.form.model_dump() if home_analysis.form else None,
            "players": [p.model_dump() for p in home_analysis.players],
            "starters": [p.model_dump() for p in home_analysis.starters],
            "bench": [p.model_dump() for p in home_analysis.bench],
            "goalkeepers": [p.model_dump() for p in home_analysis.goalkeepers],
            "defenders": [p.model_dump() for p in home_analysis.defenders],
            "midfielders": [p.model_dump() for p in home_analysis.midfielders],
            "attackers": [p.model_dump() for p in home_analysis.attackers],
            "formation": home_analysis.formation,
            "tactical_style": home_analysis.tactical_style,
            "team_strengths": home_analysis.team_strengths,
            "team_weaknesses": home_analysis.team_weaknesses,
            "overall_rating": home_analysis.overall_rating,
            "attack_rating": home_analysis.attack_rating,
            "defence_rating": home_analysis.defence_rating,
            "midfield_rating": home_analysis.midfield_rating,
            "bench_quality": home_analysis.bench_quality,
        },
        "away_team": {
            "name": away_analysis.name,
            "form": away_analysis.form.model_dump() if away_analysis.form else None,
            "players": [p.model_dump() for p in away_analysis.players],
            "starters": [p.model_dump() for p in away_analysis.starters],
            "bench": [p.model_dump() for p in away_analysis.bench],
            "goalkeepers": [p.model_dump() for p in away_analysis.goalkeepers],
            "defenders": [p.model_dump() for p in away_analysis.defenders],
            "midfielders": [p.model_dump() for p in away_analysis.midfielders],
            "attackers": [p.model_dump() for p in away_analysis.attackers],
            "formation": away_analysis.formation,
            "tactical_style": away_analysis.tactical_style,
            "team_strengths": away_analysis.team_strengths,
            "team_weaknesses": away_analysis.team_weaknesses,
            "overall_rating": away_analysis.overall_rating,
            "attack_rating": away_analysis.attack_rating,
            "defence_rating": away_analysis.defence_rating,
            "midfield_rating": away_analysis.midfield_rating,
            "bench_quality": away_analysis.bench_quality,
        },
        "initial_percentage_split": {
            "home_team_pct": home_pct,
            "away_team_pct": away_pct,
            "total": home_pct + away_pct,
        },
        "pre_match_complete": True,
    }


@router.get("/matches/{fixture_id}/live-70min", response_model=dict)
async def get_live_70min_analysis(
    fixture_id: str,
    service: V2AnalysisService = Depends(get_v2_service),
):
    """Get 70-minute live analysis for both teams."""
    fixture = await service._get_fixture(fixture_id)
    if not fixture:
        raise HTTPException(status_code=404, detail="Fixture not found")
    
    if not fixture.match_minute or fixture.match_minute < 70:
        raise HTTPException(
            status_code=400, 
            detail=f"Match at minute {fixture.match_minute}, 70-minute analysis not yet available"
        )
    
    # Run live analysis for both teams
    home_live = await service.analyze_team_live_70min(
        fixture_id, fixture.home_team_id, TeamSide.HOME
    )
    away_live = await service.analyze_team_live_70min(
        fixture_id, fixture.away_team_id, TeamSide.AWAY
    )
    
    return {
        "fixture_id": fixture_id,
        "minute": 70,
        "score": f"{fixture.score_home}-{fixture.score_away}",
        "home_team": {
            "name": home_live.name,
            "stats": home_live.stats.model_dump(),
            "players": [p.model_dump() for p in home_live.players],
            "starters_performance": [p.model_dump() for p in home_live.starters_performance],
            "bench_impact": [p.model_dump() for p in home_live.bench_impact],
            "is_attacking": home_live.is_attacking,
            "defence_performing": home_live.defence_performing,
            "possession_interpretation": home_live.possession_interpretation,
            "goals_scored": home_live.goals_scored,
            "creating_chances": home_live.creating_chances,
            "attackers_effective": home_live.attackers_effective,
            "players_performing_as_expected": home_live.players_performing_as_expected,
            "score_reason": home_live.score_reason,
            "draw_breakout_likelihood": home_live.draw_breakout_likelihood,
            "draw_breakout_reason": home_live.draw_breakout_reason,
            "vs_expectations": home_live.vs_expectations,
            "live_rating": home_live.live_rating,
            "attack_live_rating": home_live.attack_live_rating,
            "defence_live_rating": home_live.defence_live_rating,
        },
        "away_team": {
            "name": away_live.name,
            "stats": away_live.stats.model_dump(),
            "players": [p.model_dump() for p in away_live.players],
            "starters_performance": [p.model_dump() for p in away_live.starters_performance],
            "bench_impact": [p.model_dump() for p in away_live.bench_impact],
            "is_attacking": away_live.is_attacking,
            "defence_performing": away_live.defence_performing,
            "possession_interpretation": away_live.possession_interpretation,
            "goals_scored": away_live.goals_scored,
            "creating_chances": away_live.creating_chances,
            "attackers_effective": away_live.attackers_effective,
            "players_performing_as_expected": away_live.players_performing_as_expected,
            "score_reason": away_live.score_reason,
            "draw_breakout_likelihood": away_live.draw_breakout_likelihood,
            "draw_breakout_reason": away_live.draw_breakout_reason,
            "vs_expectations": away_live.vs_expectations,
            "live_rating": away_live.live_rating,
            "attack_live_rating": away_live.attack_live_rating,
            "defence_live_rating": away_live.defence_live_rating,
        },
        "live_analysis_complete": True,
    }


@router.get("/matches/{fixture_id}/prediction", response_model=dict)
async def get_prediction(
    fixture_id: str,
    service: V2AnalysisService = Depends(get_v2_service),
):
    """Get final prediction using V2 logic (50/50 = Draw, 51%+ = Select team)."""
    # Run full analysis
    assessment = await service.run_full_analysis(fixture_id)
    
    if not assessment.prediction:
        raise HTTPException(status_code=400, detail="Prediction not available yet")
    
    return {
        "fixture_id": fixture_id,
        "home_team": assessment.home_team,
        "away_team": assessment.away_team,
        "score": f"{assessment.score_home}-{assessment.score_away}",
        "minute": assessment.current_minute,
        "home_initial_pct": assessment.home_initial_pct,
        "away_initial_pct": assessment.away_initial_pct,
        "home_final_pct": assessment.home_final_pct,
        "away_final_pct": assessment.away_final_pct,
        "prediction": assessment.prediction,
        "prediction_reason": assessment.prediction_reason,
        "prediction_timestamp": assessment.prediction_timestamp,
        "prediction_logic": {
            "rule": "50/50 = Draw, 51%+ = Select team",
            "home_pct": assessment.home_final_pct,
            "away_pct": assessment.away_final_pct,
            "decision": assessment.prediction,
        },
    }


@router.post("/matches/{fixture_id}/record-result", response_model=dict)
async def record_result(
    fixture_id: str,
    actual_result: str,  # "home", "away", "draw"
    final_score_home: int,
    final_score_away: int,
    service: V2AnalysisService = Depends(get_v2_service),
):
    """Record actual result and compare with prediction."""
    if actual_result not in ["home", "away", "draw"]:
        raise HTTPException(status_code=400, detail="actual_result must be 'home', 'away', or 'draw'")
    
    assessment = await service.run_full_analysis(fixture_id)
    
    if not assessment.prediction:
        raise HTTPException(status_code=400, detail="No prediction recorded for this fixture")
    
    # Record result
    actual = actual_result
    prediction = assessment.prediction
    correct = (prediction == actual)
    
    # Store in database (would persist to SettledOutcome table)
    # For now return the comparison
    
    return {
        "fixture_id": fixture_id,
        "prediction": prediction,
        "actual_result": actual,
        "correct": correct,
        "final_score": f"{final_score_home}-{final_score_away}",
        "prediction_details": {
            "home_final_pct": assessment.home_final_pct,
            "away_final_pct": assessment.away_final_pct,
            "reason": assessment.prediction_reason,
        },
        "result_details": {
            "final_score_home": final_score_home,
            "final_score_away": final_score_away,
            "actual_result": actual,
        },
        "outcome": "CORRECT" if correct else "INCORRECT",
    }


@router.get("/matches/{fixture_id}/full", response_model=DashboardMatchDetail)
async def get_full_match_detail(
    fixture_id: str,
    service: V2AnalysisService = Depends(get_v2_service),
):
    """Get complete match detail for dashboard."""
    assessment = await service.run_full_analysis(fixture_id)
    
    # Determine current view
    if not assessment.pre_match_complete:
        current_view = "pre_match"
    elif not assessment.live_analysis_complete:
        current_view = "waiting"
    elif assessment.prediction and not assessment.actual_result:
        current_view = "prediction"
    elif assessment.actual_result:
        current_view = "result"
    else:
        current_view = "live_70min"
    
    minutes_until_70 = None
    if assessment.current_minute and assessment.current_minute < 70:
        minutes_until_70 = 70 - assessment.current_minute
    
    return DashboardMatchDetail(
        assessment=assessment,
        current_view=current_view,
        minutes_until_70=minutes_until_70,
    )


@router.get("/dashboard/summary")
async def get_dashboard_summary(
    status: Optional[MatchStatus] = Query(None),
    service: V2AnalysisService = Depends(get_v2_service),
):
    """Get dashboard summary of all matches."""
    provider = service.provider
    matches = await provider.get_live_fixtures()
    
    if status:
        matches = [m for m in matches if m.status == status]
    
    summary = []
    for m in matches[:50]:
        # Quick pre-match analysis for each
        try:
            home_analysis = await service.analyze_team_pre_match(
                m.fixture_id, m.home_team_id, TeamSide.HOME
            )
            away_analysis = await service.analyze_team_pre_match(
                m.fixture_id, m.away_team_id, TeamSide.AWAY
            )
            home_pct, away_pct = service.calculate_initial_percentages(home_analysis, away_analysis)
            
            summary.append({
                "fixture_id": m.fixture_id,
                "competition": m.competition_name,
                "home_team": m.home_team_name,
                "away_team": m.away_team_name,
                "match_date": m.scheduled_at,
                "status": m.status.value,
                "minute": m.match_minute or 0,
                "score": f"{m.score_home or 0}-{m.score_away or 0}",
                "home_initial_pct": home_pct,
                "away_initial_pct": away_pct,
                "home_rating": round(home_analysis.overall_rating, 1),
                "away_rating": round(away_analysis.overall_rating, 1),
            })
        except Exception as e:
            # Skip matches with errors
            continue
    
    return {"matches": summary, "total": len(summary)}


# Register router in main app
def register_v2_routes(app):
    app.include_router(router)