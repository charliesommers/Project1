"""
Daily Picks Generator
Generates betting recommendations based on Greg's totals vs sportsbook totals
FOCUS: Totals only (Over/Under), no spread betting
"""
import math
import pandas as pd
from typing import Dict, List, Optional
from datetime import datetime
from team_conferences import get_conference


def valid_full_game_total(value):
    """Reject obvious non-totals without imposing a typical scoring range."""
    try:
        number = float(value)
        return math.isfinite(number) and number >= 50
    except (TypeError, ValueError, OverflowError):
        return False


class DailyPicksGenerator:
    """
    Generates daily betting picks based on totals strategy.

    Strategy:
    - Bet UNDER when Greg's total is ≥5 points below sportsbook total
    - Bet OVER when Greg's total is ≥3 points above sportsbook total
    """

    def __init__(
        self,
        under_threshold: float = 5.0,
        over_threshold: float = 3.0
    ):
        """
        Initialize picks generator.

        Args:
            under_threshold: Points below sportsbook to bet under (default: 5)
            over_threshold: Points above sportsbook to bet over (default: 3)
        """
        self.under_threshold = under_threshold
        self.over_threshold = over_threshold

    def generate_spread_picks(
        self,
        gregs_games: List[Dict],
        sportsbook_data: List[Dict],
        conferences: List[str] = None
    ) -> List[Dict]:
        """
        Generate spread picks for specific conferences.

        Args:
            gregs_games: List of games from Greg's parser
            sportsbook_data: List of games with sportsbook odds
            conferences: List of conferences to filter (e.g., ['ACC', 'SEC', 'Big Ten'])

        Returns:
            List of spread picks with edges
        """
        spread_picks = []

        for gregs_game in gregs_games:
            # Find matching sportsbook game
            sportsbook_game = self._match_game(gregs_game, sportsbook_data, required_market='spread')

            if not sportsbook_game:
                continue

            # Get spreads
            gregs_spread = gregs_game.get('spread')  # Always favorite's spread (negative)
            sportsbook_home_spread = sportsbook_game.get('spread')  # Home team's spread

            if gregs_spread is None or sportsbook_home_spread is None:
                continue

            # Get teams
            favorite = gregs_game['favorite']
            underdog = gregs_game['underdog']
            home_team = sportsbook_game.get('home_team', '')
            away_team = sportsbook_game.get('away_team', '')

            # Normalize sportsbook spread to favorite's perspective
            # If favorite is home, use home spread directly
            # If favorite is away, flip the spread sign
            favorite_home = self.sportsbook_favorite_is_home(gregs_game, sportsbook_game)
            if favorite_home is not None:
                sportsbook_spread = sportsbook_home_spread if favorite_home else -sportsbook_home_spread
            else:
                # Can't determine which team is favorite in sportsbook data
                # This happens when team names don't match
                print(f"⚠️  Team matching failed: {favorite} vs {underdog}")
                print(f"   Sportsbook: {away_team} @ {home_team}")
                print(f"   Skipping spread pick for this game")
                continue

            # Now both spreads are from favorite's perspective (both should be negative)
            # Calculate edge
            edge = abs(gregs_spread - sportsbook_spread)
            if edge == 0:
                continue

            # Determine pick recommendation
            # Logic explanation with examples:
            #
            # Example 1: Greg -2, Vegas -5 (underdog perspective: Greg +2, Vegas +5)
            #   - Greg thinks favorite by 2, Vegas thinks favorite by 5
            #   - Greg's spread (-2) > Vegas spread (-5) [less negative]
            #   - Greg thinks favorite will win by LESS than Vegas thinks
            #   - Bet UNDERDOG at Vegas +5 (goes to else branch)
            #
            # Example 2: Greg -3, Vegas -1 (underdog perspective: Greg +3, Vegas +1)
            #   - Greg thinks favorite by 3, Vegas thinks favorite by 1
            #   - Greg's spread (-3) < Vegas spread (-1) [more negative]
            #   - Greg thinks favorite will win by MORE than Vegas thinks
            #   - Bet FAVORITE at Vegas -1 (goes to if branch)
            #
            if gregs_spread < sportsbook_spread:
                # Greg's spread is MORE negative → Bet FAVORITE
                recommended_team = favorite
                recommended_spread = sportsbook_spread
            else:
                # Greg's spread is LESS negative → Bet UNDERDOG
                recommended_team = underdog
                recommended_spread = -sportsbook_spread  # Flip to underdog's perspective

            # Validation: Check for data quality issues
            if edge > 10:
                print(f"⚠️  Large edge detected ({edge:.1f}): {favorite} vs {underdog}")
                print(f"   Greg's spread: {gregs_spread:+.1f} (favorite's perspective)")
                print(f"   Vegas spread: {sportsbook_spread:+.1f} (favorite's perspective)")
                print(f"   Recommendation: {recommended_team} {recommended_spread:+.1f}")
                print(f"   Favorite is: {'home' if favorite_is_home else 'away'}")
                print(f"   Original sportsbook home spread: {sportsbook_home_spread:+.1f}")

            # Additional validation: Check spread signs make sense
            if gregs_spread > 0:
                print(f"⚠️  Warning: Greg's spread is positive ({gregs_spread:+.1f}) for {favorite}")
                print(f"   Expected favorite's spread to be negative")
                print(f"   Game: {favorite} vs {underdog}")

            if abs(sportsbook_spread) > 50:
                print(f"⚠️  Warning: Sportsbook spread is unusually large ({sportsbook_spread:+.1f})")
                print(f"   Game: {away_team} @ {home_team}")
                print(f"   This may indicate a normalization error")

            # Get conference
            conference = get_conference(favorite)
            if conference == 'Other':
                conference = get_conference(underdog)

            # Filter by conference if specified
            if conferences and conference not in conferences:
                continue

            spread_picks.append({
                'date': gregs_game['date'],
                'matchup': gregs_game['matchup'],
                'favorite': favorite,
                'underdog': underdog,
                'gregs_spread': gregs_spread,
                'sportsbook_spread': sportsbook_spread,
                'sportsbook_home_spread': sportsbook_home_spread,  # Original for reference
                'edge': edge,
                'recommended_team': recommended_team,
                'recommended_spread': recommended_spread,
                'conference': conference,
                'game_time': sportsbook_game.get('commence_time', ''),
                'bookmaker': sportsbook_game.get('source_bookmaker', ''),
                'bookmaker_title': sportsbook_game.get('bookmaker_title', sportsbook_game.get('source_bookmaker', 'Unknown')),
                'away_team': away_team,
                'home_team': home_team
            })

        # Sort by edge (biggest edges first)
        spread_picks.sort(key=lambda x: x['edge'], reverse=True)

        return spread_picks

    def generate_picks(
        self,
        gregs_games: List[Dict],
        sportsbook_data: List[Dict]
    ) -> List[Dict]:
        """
        Generate picks by comparing Greg's totals to sportsbook totals.

        Args:
            gregs_games: List of games from Greg's parser
            sportsbook_data: List of games with sportsbook totals

        Returns:
            List of recommended picks
        """
        picks = []

        for gregs_game in gregs_games:
            # Find matching sportsbook game
            sportsbook_game = self._match_game(gregs_game, sportsbook_data, required_market='total')

            if not sportsbook_game:
                continue

            # Get totals
            gregs_total = gregs_game.get('total')
            if not valid_full_game_total(gregs_total):
                continue
            gregs_total = float(gregs_total)
            sportsbook_total = sportsbook_game.get('total')

            if not sportsbook_total:
                continue

            # Calculate edge
            edge = gregs_total - sportsbook_total

            # Always determine a pick based on Greg vs sportsbook
            # (regardless of threshold)
            if edge < 0:
                # Greg's line is LOWER - bet UNDER
                pick = 'UNDER'
            else:
                # Greg's line is HIGHER or EQUAL - bet OVER
                pick = 'OVER'

            triggered = abs(edge) >= (self.under_threshold if pick == 'UNDER' else self.over_threshold)

            # Determine confidence
            confidence = 'medium'
            if pick == 'UNDER':
                if abs(edge) >= 7:
                    confidence = 'high'
                elif abs(edge) >= 6:
                    confidence = 'medium-high'
            elif pick == 'OVER':
                if edge >= 5:
                    confidence = 'high'
                elif edge >= 4:
                    confidence = 'medium-high'

            # Get conference (try both teams, prefer favorite)
            conference = get_conference(gregs_game['favorite'])
            if conference == 'Other':
                conference = get_conference(gregs_game['underdog'])

            # Get away/home teams for Bet365-style display
            away_team = sportsbook_game.get('away_team', '')
            home_team = sportsbook_game.get('home_team', '')

            picks.append({
                'date': gregs_game['date'],
                'matchup': gregs_game['matchup'],
                'favorite': gregs_game['favorite'],
                'underdog': gregs_game['underdog'],
                'pick': pick,
                'gregs_total': gregs_total,
                'sportsbook_total': sportsbook_total,
                'edge': edge,
                'triggered': triggered,
                'confidence': confidence,
                'reasoning': self._get_reasoning(pick, edge),
                'game_time': sportsbook_game.get('commence_time', ''),
                'bookmaker': sportsbook_game.get('source_bookmaker', ''),
                'bookmaker_title': sportsbook_game.get('bookmaker_title', sportsbook_game.get('source_bookmaker', 'Unknown')),
                'conference': conference,
                'away_team': away_team,
                'home_team': home_team
            })

        # Sort by absolute edge (biggest edges first)
        picks.sort(key=lambda x: abs(x['edge']), reverse=True)

        return picks

    @staticmethod
    def _one_letter_typo(source: str, target: str) -> bool:
        """Allow one edit in one long word, not a changed/omitted school qualifier."""
        a, b = source.split(), target.split()
        changes = [(x, y) for x, y in zip(a, b) if x != y]
        if len(a) != len(b) or len(changes) != 1:
            return False
        x, y = changes[0]
        if min(len(x), len(y)) < 6 or not (x.isalpha() and y.isalpha()):
            return False
        if abs(len(x) - len(y)) > 1:
            return False
        if len(x) == len(y):
            diff = [i for i, (l, r) in enumerate(zip(x, y)) if l != r]
            return len(diff) == 1 or (
                len(diff) == 2 and diff[1] == diff[0] + 1
                and x[diff[0]] == y[diff[1]] and x[diff[1]] == y[diff[0]]
            )
        short, long = sorted((x, y), key=len)
        return any(long[:i] + long[i + 1:] == short for i in range(len(long)))

    @staticmethod
    def sportsbook_favorite_is_home(gregs_game: Dict, sportsbook_game: Dict) -> Optional[bool]:
        """Use the orientation from the selected event, including any typo correction."""
        if "_greg_favorite_is_home" in sportsbook_game:
            return sportsbook_game["_greg_favorite_is_home"]
        from scores_fetcher import ScoresFetcher
        matcher = ScoresFetcher()
        favorite = gregs_game["favorite"]
        home = matcher._teams_match(favorite, sportsbook_game.get("home_team", ""))
        away = matcher._teams_match(favorite, sportsbook_game.get("away_team", ""))
        return home if home != away else None

    def _match_game(self, gregs_game: Dict, sportsbook_games: List[Dict],
                    required_market: Optional[str] = None) -> Optional[Dict]:
        """Prefer established matches; try one safe typo only on a dated slate."""
        from scores_fetcher import ScoresFetcher
        from zoneinfo import ZoneInfo

        matcher = ScoresFetcher()
        priority = ['fanduel', 'draftkings', 'betmgm', 'betrivers',
                    'betonlineag', 'lowvig', 'bovada', 'betus', 'mybookieag']
        chicago = ZoneInfo("America/Chicago")
        day = gregs_game.get("date")
        favorite, underdog = gregs_game["favorite"], gregs_game["underdog"]
        strict, dated = [], []
        for book in sportsbook_games:
            when = book.get("commence_time")
            if when and day:
                try:
                    kickoff = datetime.fromisoformat(when.replace("Z", "+00:00"))
                    if kickoff.tzinfo is None or kickoff.astimezone(chicago).date() != day.date():
                        continue
                except (ValueError, TypeError):
                    continue
                dated.append(book)

            home, away = book.get("home_team", ""), book.get("away_team", "")
            fh, fa = matcher._teams_match(favorite, home), matcher._teams_match(favorite, away)
            dh, da = matcher._teams_match(underdog, home), matcher._teams_match(underdog, away)
            if (fh and da and not fa and not dh) or (fa and dh and not fh and not da):
                strict.append((book, fh))

        def event_id(book):
            return book.get("home_team"), book.get("away_team"), book.get("commence_time")

        def select(candidates):
            if len({event_id(book) for book, _ in candidates}) != 1:
                return None
            market = [(book, side) for book, side in candidates
                      if not required_market or book.get(required_market) is not None]
            if not market:
                return None
            return min(market, key=lambda item: (
                priority.index(item[0].get("source_bookmaker"))
                if item[0].get("source_bookmaker") in priority else len(priority),
                item[0].get("source_bookmaker", "")
            ))

        if strict:
            result = select([(book, side) for book, side in strict
                             if not required_market or book.get(required_market) is not None])
            return result[0] if result else None

        def key(name):
            return matcher._school_key(name.lower().strip())

        f, f_known = key(favorite)
        d, d_known = key(underdog)
        if not f or not d or f == d:
            return None

        normalized = [(book, key(book.get("home_team", ""))[0], key(book.get("away_team", ""))[0])
                      for book in dated]
        identities = {name for _, home, away in normalized for name in (home, away)}

        def fits(first, second):
            return (
                (f == first and not d_known and d not in identities and self._one_letter_typo(d, second))
                or (d == second and not f_known and f not in identities and self._one_letter_typo(f, first))
            )

        fuzzy = []
        for book, home, away in normalized:
            if not home or not away or home == away:
                continue
            home_match, away_match = fits(home, away), fits(away, home)
            if home_match != away_match:
                fuzzy.append((book, home_match))
        result = select(fuzzy)
        if result is None:
            return None
        book, favorite_home = result
        return {**book, "_greg_favorite_is_home": favorite_home}

    def _get_reasoning(self, pick: str, edge: float) -> str:
        """Generate reasoning text for the pick."""
        edge_abs = abs(edge)

        if pick == 'UNDER':
            return f"Greg's total is {edge_abs:.1f} points lower than sportsbook (edge ≥{self.under_threshold})"
        elif pick == 'OVER':
            return f"Greg's total is {edge_abs:.1f} points higher than sportsbook (edge ≥{self.over_threshold})"

        return ""

    def get_picks_dataframe(self, picks: List[Dict]) -> pd.DataFrame:
        """Convert picks to DataFrame."""
        if not picks:
            return pd.DataFrame()

        df = pd.DataFrame(picks)

        # Reorder columns
        column_order = [
            'matchup', 'pick', 'edge', 'confidence',
            'gregs_total', 'sportsbook_total', 'reasoning'
        ]

        return df[[col for col in column_order if col in df.columns]]

    def get_picks_summary(self, picks: List[Dict]) -> Dict:
        """Get summary of picks."""
        if not picks:
            return {'total_picks': 0}

        over_picks = [p for p in picks if p['pick'] == 'OVER']
        under_picks = [p for p in picks if p['pick'] == 'UNDER']

        high_conf = [p for p in picks if p['confidence'] == 'high']

        return {
            'total_picks': len(picks),
            'over_picks': len(over_picks),
            'under_picks': len(under_picks),
            'high_confidence_picks': len(high_conf),
            'avg_edge': sum(abs(p['edge']) for p in picks) / len(picks),
            'max_edge': max(abs(p['edge']) for p in picks),
            'confidence_breakdown': self._get_confidence_breakdown(picks)
        }

    def _get_confidence_breakdown(self, picks: List[Dict]) -> Dict:
        """Get breakdown of picks by confidence level."""
        breakdown = {}
        for pick in picks:
            conf = pick['confidence']
            breakdown[conf] = breakdown.get(conf, 0) + 1
        return breakdown

    def filter_picks(
        self,
        picks: List[Dict],
        min_edge: Optional[float] = None,
        confidence_level: Optional[str] = None,
        pick_type: Optional[str] = None
    ) -> List[Dict]:
        """
        Filter picks based on criteria.

        Args:
            picks: List of picks
            min_edge: Minimum absolute edge
            confidence_level: Filter by confidence (high, medium-high, medium)
            pick_type: Filter by pick type (OVER, UNDER)

        Returns:
            Filtered list of picks
        """
        filtered = picks

        if min_edge:
            filtered = [p for p in filtered if abs(p['edge']) >= min_edge]

        if confidence_level:
            filtered = [p for p in filtered if p['confidence'] == confidence_level]

        if pick_type:
            filtered = [p for p in filtered if p['pick'] == pick_type.upper()]

        return filtered
