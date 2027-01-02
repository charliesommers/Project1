"""
Game Scores Fetcher
Fetches historical game scores for performance tracking
"""
import requests
from typing import Dict, List, Optional
from datetime import datetime, timedelta
import time
from functools import lru_cache


class ScoresFetcher:
    """Fetches game scores from sports APIs."""

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize scores fetcher.

        Args:
            api_key: API key for The Odds API or ESPN API
        """
        self.api_key = api_key
        self.base_url = "https://api.the-odds-api.com/v4"
        self.espn_base = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball"
        self.sr_base = "https://www.sports-reference.com/cbb"

    def fetch_schedule_from_espn(self, date: datetime) -> List[Dict]:
        """
        Fetch game schedule from ESPN API (includes upcoming games with times).

        Args:
            date: Date to fetch schedule for

        Returns:
            List of all games (completed and upcoming) with times
        """
        date_str = date.strftime('%Y%m%d')
        endpoint = f"{self.espn_base}/scoreboard"

        params = {
            'dates': date_str,
            'limit': 1000
        }

        try:
            response = requests.get(endpoint, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            games = []
            events = data.get('events', [])

            for event in events:
                game = self._parse_espn_schedule_event(event)
                if game:
                    games.append(game)

            return games

        except requests.exceptions.RequestException as e:
            print(f"Error fetching schedule from ESPN: {e}")
            return []

    def fetch_schedule_from_sportsref(self, date: datetime) -> List[Dict]:
        """
        Fetch game schedule from Sports-Reference (comprehensive D1 coverage).

        Args:
            date: Date to fetch schedule for

        Returns:
            List of all games with times from Sports-Reference
        """
        from bs4 import BeautifulSoup

        # Sports-Reference URL format
        url = f"{self.sr_base}/boxscores/index.cgi?month={date.month}&day={date.day}&year={date.year}"

        print(f"    Fetching from URL: {url}")

        try:
            response = requests.get(url, timeout=15)
            response.raise_for_status()

            print(f"    Response status: {response.status_code}")

            soup = BeautifulSoup(response.content, 'html.parser')
            games = []

            # Find all game divs - Sports-Reference uses div.game_summary for each game
            game_divs = soup.find_all('div', class_='game_summary')
            print(f"    Found {len(game_divs)} game divs on page")

            if len(game_divs) == 0:
                # Try finding the main schedule table instead
                print("    No game_summary divs found, trying table#games")
                table = soup.find('table', {'id': 'games'})
                if table:
                    rows = table.find_all('tr')[1:]  # Skip header
                    print(f"    Found {len(rows)} rows in games table")

                    for idx, row in enumerate(rows):
                        try:
                            cells = row.find_all(['td', 'th'])
                            if len(cells) < 3:
                                continue

                            # Extract visitor and home team (columns vary, look for team links)
                            visitor_link = None
                            home_link = None
                            time_cell = None

                            for cell in cells:
                                team_link = cell.find('a', href=lambda x: x and '/cbb/schools/' in x)
                                if team_link:
                                    if not visitor_link:
                                        visitor_link = team_link
                                    else:
                                        home_link = team_link

                                # Look for time (typically in right-aligned cell)
                                if 'right' in cell.get('class', []) and ':' in cell.text:
                                    time_cell = cell

                            if visitor_link and home_link:
                                away_team = visitor_link.text.strip()
                                home_team = home_link.text.strip()

                                if time_cell:
                                    time_text = time_cell.text.strip()
                                    print(f"    Game {idx}: {away_team} @ {home_team} - Time: {time_text}")
                                    game_time = self._parse_sportsref_time(date, time_text)

                                    if game_time:
                                        games.append({
                                            'date': game_time,
                                            'home_team': home_team,
                                            'away_team': away_team,
                                            'matchup': f"{away_team} @ {home_team}",
                                            'commence_time': game_time.isoformat(),
                                            'status': 'scheduled'
                                        })
                        except Exception as e:
                            print(f"    Error parsing table row {idx}: {e}")
                            continue
                else:
                    print("    No games table found either")
                    return []

            for idx, game_div in enumerate(game_divs):
                try:
                    # Get the table inside the game_summary div
                    table = game_div.find('table')
                    if not table:
                        print(f"    Game {idx}: No table found in game_summary")
                        continue

                    # Get team rows (tbody > tr)
                    teams = table.find_all('tr')
                    if len(teams) < 2:
                        print(f"    Game {idx}: Not enough team rows ({len(teams)})")
                        continue

                    # First row is visitor (away), second is home
                    away_team_elem = teams[0].find('a')
                    home_team_elem = teams[1].find('a')

                    if not away_team_elem or not home_team_elem:
                        print(f"    Game {idx}: Missing team links")
                        continue

                    away_team = away_team_elem.text.strip()
                    home_team = home_team_elem.text.strip()

                    # Get game time - look in the table for the time cell
                    time_elem = game_div.find('td', class_='right')
                    if not time_elem:
                        # Try looking for any td with time-like text (contains ':')
                        for td in game_div.find_all('td'):
                            if ':' in td.text and ('am' in td.text.lower() or 'pm' in td.text.lower()):
                                time_elem = td
                                break

                    if time_elem:
                        time_text = time_elem.text.strip()
                        print(f"    Game {idx}: {away_team} @ {home_team} - Time: {time_text}")
                        # Parse time like "7:00 pm" or "12:00 pm"
                        game_time = self._parse_sportsref_time(date, time_text)

                        if game_time:
                            games.append({
                                'date': game_time,
                                'home_team': home_team,
                                'away_team': away_team,
                                'matchup': f"{away_team} @ {home_team}",
                                'commence_time': game_time.isoformat(),
                                'status': 'scheduled'
                            })
                        else:
                            print(f"    Game {idx}: Could not parse time: {time_text}")
                    else:
                        print(f"    Game {idx}: {away_team} @ {home_team} - No time element found")

                except Exception as e:
                    print(f"    Error parsing Sports-Reference game {idx}: {e}")
                    continue

            print(f"    Successfully parsed {len(games)} games with valid times")
            return games

        except requests.exceptions.RequestException as e:
            print(f"    Error fetching schedule from Sports-Reference: {e}")
            return []

    def _parse_sportsref_time(self, date: datetime, time_str: str) -> Optional[datetime]:
        """Parse Sports-Reference time string to datetime."""
        try:
            import pytz
            from datetime import time as dt_time

            # Remove any extra whitespace
            time_str = time_str.strip().lower()

            # Parse time like "7:00 pm" or "12:30 pm"
            if 'pm' in time_str or 'am' in time_str:
                time_part = time_str.replace('pm', '').replace('am', '').strip()
                hour, minute = map(int, time_part.split(':'))

                if 'pm' in time_str and hour != 12:
                    hour += 12
                elif 'am' in time_str and hour == 12:
                    hour = 0

                # Combine date with parsed time (assume Eastern Time for Sports-Reference)
                eastern = pytz.timezone('US/Eastern')
                game_time = eastern.localize(datetime(date.year, date.month, date.day, hour, minute))

                # Convert to UTC
                utc_time = game_time.astimezone(pytz.UTC)
                return utc_time

            return None

        except Exception as e:
            print(f"Error parsing time '{time_str}': {e}")
            return None

    def fetch_scores_from_espn(self, date: datetime) -> List[Dict]:
        """
        Fetch scores from ESPN API (free, no key required).

        Args:
            date: Date to fetch scores for

        Returns:
            List of completed games with scores
        """
        date_str = date.strftime('%Y%m%d')
        endpoint = f"{self.espn_base}/scoreboard"

        params = {
            'dates': date_str,
            'limit': 1000
        }

        try:
            response = requests.get(endpoint, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            games = []
            events = data.get('events', [])

            for event in events:
                game = self._parse_espn_game(event)
                if game:
                    games.append(game)

            return games

        except requests.exceptions.RequestException as e:
            print(f"Error fetching scores from ESPN: {e}")
            return []

    def _parse_espn_schedule_event(self, event: Dict) -> Optional[Dict]:
        """Parse ESPN schedule event (upcoming or completed games)."""
        try:
            status = event.get('status', {})
            status_type = status.get('type', {}).get('name', '')

            competitions = event.get('competitions', [])
            if not competitions:
                return None

            competition = competitions[0]
            competitors = competition.get('competitors', [])

            if len(competitors) != 2:
                return None

            # Get teams
            home_team = None
            away_team = None

            for competitor in competitors:
                team_name = competitor.get('team', {}).get('displayName', '')
                if competitor.get('homeAway') == 'home':
                    home_team = team_name
                else:
                    away_team = team_name

            if not home_team or not away_team:
                return None

            # Get game date/time
            game_date = event.get('date', '')
            if game_date:
                game_date = datetime.fromisoformat(game_date.replace('Z', '+00:00'))
            else:
                return None

            return {
                'date': game_date,
                'home_team': home_team,
                'away_team': away_team,
                'matchup': f"{away_team} @ {home_team}",
                'commence_time': game_date.isoformat(),
                'status': status_type
            }

        except Exception as e:
            print(f"Error parsing ESPN schedule event: {e}")
            return None

    def _parse_espn_game(self, event: Dict) -> Optional[Dict]:
        """Parse ESPN game data."""
        try:
            # Check if game is completed
            status = event.get('status', {})
            if status.get('type', {}).get('name') != 'STATUS_FINAL':
                return None

            competitions = event.get('competitions', [])
            if not competitions:
                return None

            competition = competitions[0]
            competitors = competition.get('competitors', [])

            if len(competitors) != 2:
                return None

            # Get teams and scores
            home_team = None
            away_team = None
            home_score = None
            away_score = None

            for competitor in competitors:
                team_name = competitor.get('team', {}).get('displayName', '')
                score = int(competitor.get('score', 0))

                if competitor.get('homeAway') == 'home':
                    home_team = team_name
                    home_score = score
                else:
                    away_team = team_name
                    away_score = score

            if not all([home_team, away_team, home_score is not None, away_score is not None]):
                return None

            # Calculate total
            total_score = home_score + away_score

            # Determine winner and margin
            if home_score > away_score:
                winner = home_team
                margin = home_score - away_score
            else:
                winner = away_team
                margin = away_score - home_score

            game_date = event.get('date', '')
            if game_date:
                game_date = datetime.fromisoformat(game_date.replace('Z', '+00:00'))

            return {
                'date': game_date,
                'home_team': home_team,
                'away_team': away_team,
                'home_score': home_score,
                'away_score': away_score,
                'total_score': total_score,
                'winner': winner,
                'margin': margin,
                'matchup': f"{away_team} @ {home_team}",
                'final_score': f"{away_team} {away_score}, {home_team} {home_score}"
            }

        except Exception as e:
            print(f"Error parsing ESPN game: {e}")
            return None

    def match_game(self, gregs_game: Dict, scored_games: List[Dict]) -> Optional[Dict]:
        """
        Match Greg's game to a completed game with scores.

        Args:
            gregs_game: Game from Greg's parser
            scored_games: List of games with scores

        Returns:
            Matched game with scores or None
        """
        # Validate inputs
        if not gregs_game or not scored_games:
            return None

        if 'favorite' not in gregs_game or 'underdog' not in gregs_game:
            return None

        if not gregs_game['favorite'] or not gregs_game['underdog']:
            return None

        gregs_fav = str(gregs_game['favorite']).lower().strip()
        gregs_dog = str(gregs_game['underdog']).lower().strip()

        for scored_game in scored_games:
            if not scored_game or 'home_team' not in scored_game or 'away_team' not in scored_game:
                continue

            home = str(scored_game.get('home_team', '')).lower().strip()
            away = str(scored_game.get('away_team', '')).lower().strip()

            if not home or not away:
                continue

            # Check if teams match (in either order)
            fav_matches_home = self._teams_match(gregs_fav, home)
            fav_matches_away = self._teams_match(gregs_fav, away)
            dog_matches_home = self._teams_match(gregs_dog, home)
            dog_matches_away = self._teams_match(gregs_dog, away)

            if (fav_matches_home and dog_matches_away) or (fav_matches_away and dog_matches_home):
                return scored_game

        return None

    @staticmethod
    @lru_cache(maxsize=4096)
    def _school_key(name: str):
        """Return the normalized school name and whether it is an explicit identity."""
        # Explicit school identities cover Greg's abbreviations and typos.
        # Never infer a different school from a shared substring.
        import re
        import unicodedata
        aliases = {
            'ge mason': 'george mason', 'george mason': 'george mason',
            'kansas city': 'umkc', 'umkc': 'umkc',
            'cs bakersfield': 'cal state bakersfield', 'cal state bakersfield': 'cal state bakersfield',
            'west illinois': 'western illinois', 'western illinois': 'western illinois',
            'west michigan': 'western michigan', 'western michigan': 'western michigan',
            'fort wayne': 'purdue fort wayne', 'purdue fort wayne': 'purdue fort wayne',
            'south illionis': 'southern illinois', 'so illinois': 'southern illinois',
            'south illinois': 'southern illinois', 'southern illinois': 'southern illinois',
            'mercyhust': 'mercyhurst', 'mercyhurst': 'mercyhurst',
            'cen connecticut': 'central connecticut', 'cent connecticut': 'central connecticut',
            'central connecticut': 'central connecticut',
            'central connecticut state': 'central connecticut', 'ccsu': 'central connecticut',
            'loyola md': 'loyola maryland', 'loyola maryland': 'loyola maryland',
            'loyola il': 'loyola chicago', 'loyola chicago': 'loyola chicago',
            'loyola chi': 'loyola chicago',
            'iowa': 'iowa', 'iowa state': 'iowa state',
            'md east shore': 'maryland eastern shore', 'maryland eastern shore': 'maryland eastern shore',
            'n hampshire': 'new hampshire', 'new hampshire': 'new hampshire',
            'dartmouth': 'dartmouth', 'dartmouth big green': 'dartmouth',
            'furman': 'furman', 'furman paladins': 'furman',
            'oklahoma': 'oklahoma', 'oklahoma state': 'oklahoma state',
            'n carolina a and t': 'north carolina a and t',
            'no carolina a and t': 'north carolina a and t',
            'north carolina a and t': 'north carolina a and t',
            'so indiana': 'southern indiana', 'south indiana': 'southern indiana',
            'southern indiana': 'southern indiana',
            'iu indy': 'iu indianapolis', 'iu indianapolis': 'iu indianapolis', 'iupui': 'iu indianapolis',
            'so dakota state': 'south dakota state', 'south dakota state': 'south dakota state',
            's dakota state': 'south dakota state',  # December 29 report
            'nevada': 'nevada', 'nevada wolf pack': 'nevada',
            'unlv': 'unlv', 'nevada las vegas': 'unlv',
            'fair dickinson': 'fairleigh dickinson', 'fairleigh dickinson': 'fairleigh dickinson',
            'massachuestts': 'massachusetts', 'massachusetts': 'massachusetts', 'umass': 'massachusetts',
            'cal baptist': 'california baptist', 'california baptist': 'california baptist',
            'boston u': 'boston university',
            'boston univ': 'boston university', 'boston university': 'boston university',
            'albany': 'ualbany', 'ualbany': 'ualbany',
            'florida': 'florida', 'florida state': 'florida state',
            'usc': 'southern california', 'southern california': 'southern california',
            'california': 'california',
            'san jose state': 'san jose state',
            'st josephs': 'saint josephs', 'saint josephs': 'saint josephs',
            'st peters': 'saint peters', 'saint peters': 'saint peters',
            'ut san antonio': 'utsa', 'utsa': 'utsa',
        }
        aliases.update({'ge washington': 'george washington', 'george washington': 'george washington', 'northern az': 'northern arizona', 'northern arizona': 'northern arizona', 'tennessee': 'tennessee', 'tennessee state': 'tennessee state', 'arkansas': 'arkansas', 'cen arkansas': 'central arkansas', 'central arkansas': 'central arkansas', 'mid tennessee': 'middle tennessee', 'middle tennessee': 'middle tennessee', 'se missouri state': 'southeast missouri state', 'southeast missouri state': 'southeast missouri state', 'siu edwardsville': 'siu edwardsville', 'siue': 'siu edwardsville', 'no dakota state': 'north dakota state', 'north dakota state': 'north dakota state', 'smu': 'southern methodist', 'southern methodist': 'southern methodist', 'state marys': 'saint marys', 'saint marys': 'saint marys', 'mount state marys': 'mount saint marys', 'mount saint marys': 'mount saint marys', 'il chicago': 'illinois chicago', 'illinois chicago': 'illinois chicago', 'uic': 'illinois chicago', 'ark pine bluff': 'arkansas pine bluff', 'arkansas pine bluff': 'arkansas pine bluff', 'fl international': 'florida international', 'florida international': 'florida international', 'fiu': 'florida international', 'fl gulf coast': 'florida gulf coast', 'florida gulf coast': 'florida gulf coast', 'fgcu': 'florida gulf coast', 'long island': 'liu', 'liu': 'liu', 'liu brooklyn': 'liu', 'ms valley state': 'mississippi valley state', 'mississippi valley state': 'mississippi valley state', 'texas a and m cc': 'texas a and m corpus christi', 'texas a and m corpus christi': 'texas a and m corpus christi', 'state josephs': 'saint josephs', 'state peters': 'saint peters'})
        aliases.update({'mt state marys': 'mount saint marys', 'mvsu': 'mississippi valley state'})
        extra_mascots = ['screaming eagles', 'golden griffins', 'revolutionaries', 'scarlet knights', 'thundering herd', 'fighting hawks', 'fighting irish', 'golden gophers', 'black knights', 'golden eagles', 'nittany lions', 'chanticleers', 'crimson tide', 'golden bears', 'horned frogs', 'leathernecks', 'mountaineers', 'ragin cajuns', 'blue devils', 'great danes', 'hilltoppers', 'jackrabbits', 'lumberjacks', 'red raiders', 'river hawks', 'roadrunners', 'buccaneers', 'greyhounds', 'hurricanes', 'musketeers', 'razorbacks', 'red wolves', 'retrievers', 'sun devils', 'volunteers', 'wolverines', 'antelopes', 'cardinals', 'crusaders', 'governors', 'grizzlies', 'islanders', 'mastodons', 'minutemen', 'orangemen', 'red flash', 'red hawks', 'red storm', 'seminoles', 'tar heels', 'terrapins', 'antelope', 'bearcats', 'buckeyes', 'bulldogs', 'cyclones', 'hawkeyes', 'jayhawks', 'mustangs', 'panthers', 'patriots', 'peacocks', 'ramblers', 'redhawks', 'skyhawks', 'spartans', 'terriers', 'wildcats', 'wolfpack', 'badgers', 'beavers', 'bengals', 'bobcats', 'broncos', 'buffalo', 'cougars', 'cowboys', 'falcons', 'hornets', 'huskies', 'jaguars', 'knights', 'lancers', 'pirates', 'salukis', 'sooners', 'trojans', 'aggies', 'aztecs', 'bruins', 'demons', 'eagles', 'gators', 'hokies', 'lakers', 'miners', 'rebels', 'sharks', 'tigers', 'titans', 'bears', 'ducks', 'dukes', 'hawks', 'lions', 'lobos', 'owls', 'rams', 'roos', 'utes']
        aliases.update({
            'gw': 'george washington',
            'george wash': 'george washington',  # December 30 report
            'csu northridge': 'cal state northridge',
            'tenn martin': 'tennessee martin',
            'delaware': 'delaware', 'delaware state': 'delaware state',
            'uw green bay': 'green bay', 'green bay': 'green bay',
            'uw milwaukee': 'milwaukee', 'milwaukee': 'milwaukee',
            'cs northridge': 'cal state northridge', 'cal state northridge': 'cal state northridge',
            'csun': 'cal state northridge', 'csu bakersfield': 'cal state bakersfield',
            'cen michigan': 'central michigan', 'central michigan': 'central michigan',
            'coast carolina': 'coastal carolina', 'coastal carolina': 'coastal carolina',
            'state joesphs': 'saint josephs', 'st joesphs': 'saint josephs',
            'west kentucky': 'western kentucky', 'western kentucky': 'western kentucky',
            'west illionis': 'western illinois',
            'east illionis': 'eastern illinois', 'east illinois': 'eastern illinois',
            'eastern illinois': 'eastern illinois',
            'east kentucky': 'eastern kentucky', 'eastern kentucky': 'eastern kentucky',
            'so carolina state': 'south carolina state', 'south carolina state': 'south carolina state',
            'state louis': 'saint louis', 'saint louis': 'saint louis',
            'steph f austin': 'stephen f austin', 'stephen f austin': 'stephen f austin',
            'sfa': 'stephen f austin',
            'nc state': 'north carolina state', 'north carolina state': 'north carolina state',
            'georgia': 'georgia', 'georgia tech': 'georgia tech', 'georgia state': 'georgia state',
            'illinois': 'illinois', 'northwestern': 'northwestern', 'northwestern state': 'northwestern state',
            'uab': 'alabama birmingham', 'alabama birmingham': 'alabama birmingham',
            'ut martin': 'tennessee martin', 'tennessee martin': 'tennessee martin',
            'ut arlington': 'texas arlington', 'texas arlington': 'texas arlington',
            'miss valley state': 'mississippi valley state',
        })
        extra_mascots += ['blue hens', 'phoenix', 'blazers', 'yellow jackets', 'billikens',
                          'purple eagles', 'fighting illini', 'leathernecks', 'racers',
                          'roos', 'kangaroos', 'matadors', 'chippewas', 'colonels',
                          'redbirds', 'mavericks', 'demons', 'lumberjacks']
        aliases.update({
            'east michigan': 'eastern michigan',
            'eastern michigan': 'eastern michigan',
            'florida intl': 'florida international',
            'florida international': 'florida international',
            'north kentucky': 'northern kentucky',
            'northern kentucky': 'northern kentucky',
            'louisiaan tech': 'louisiana tech',
            'louisiana tech': 'louisiana tech',
            'fresnos state': 'fresno state',
            'fresno state': 'fresno state',
            'south floida': 'south florida',
            'south floirda': 'south florida',
            'jacksonville dolphins': 'jacksonville',
            'jacksonville state gamecocks': 'jacksonville state',
            'south florida': 'south florida',
            'georgia so': 'georgia southern',
            'georgia south': 'georgia southern',
            'georgia southern': 'georgia southern',
            'usc upstate': 'south carolina upstate',
            'south carolina upstate': 'south carolina upstate',
            'prebysterian': 'presbyterian',
            'prebyterian': 'presbyterian',
            'presbyterian': 'presbyterian',
            # December 22: distinguish schools with overlapping state names.
            'cent florida': 'central florida',
            'cen florida': 'central florida',
            'central florida': 'central florida',
            'ucf': 'central florida',
            'ole miss': 'mississippi',
            'mississippi': 'mississippi',
            'southern miss': 'southern mississippi',
            'southern mississippi': 'southern mississippi',
            'mississippi state': 'mississippi state',
            'lsu': 'louisiana state',
            'louisiana state': 'louisiana state',
            'louisiana': 'louisiana',
            'louisiana lafayette': 'louisiana',
            'ul lafayette': 'louisiana',
            'ull': 'louisiana',
            'louisiana monroe': 'louisiana monroe',
            'ul monroe': 'louisiana monroe',
            'ulm': 'louisiana monroe',
            # January 2: exact logged misspellings and distinct school identities.
            'hamtpon': 'hampton', 'hampton': 'hampton',
            'hampton university': 'hampton',
            'drexel': 'drexel', 'drexel dragons': 'drexel',
            'drexel university': 'drexel',
            'louisiville': 'louisville', 'louisville': 'louisville',
            'stanford': 'stanford', 'stanford cardinal': 'stanford',
            'stanford university': 'stanford',
            'southern': 'southern university', 'southern university': 'southern university',
            'texas southern': 'texas southern', 'texas southern university': 'texas southern',
            'east tx a and m': 'east texas a and m',
            'nicholls': 'nicholls state', 'nicholls state': 'nicholls state',
            # Exact identities from the December 21 CBB slate.
            'north iowa': 'northern iowa',
            'northern iowa': 'northern iowa',
            'cal bapist': 'california baptist',
            'east tex a and m': 'east texas a and m',
            'east texas a and m': 'east texas a and m',
            'texas a and m commerce': 'east texas a and m',
            'texas a and m': 'texas a and m',
            # Exact aliases from the December 19 CBB slate.
            'tenn tech': 'tennessee tech',
            'tennessee tech': 'tennessee tech',
            'can arkanasas': 'central arkansas',
            # Exact names from the December 18 CBB slate and odds feed.
            'southern indy': 'southern indiana',
            'william and mary': 'william and mary',
            'wiill and mary': 'william and mary',
            'will and mary': 'william and mary',  # December 31 report
            'nc wilimgton': 'unc wilmington',
            'unc wilmington': 'unc wilmington',
            'nc wilmington': 'unc wilmington',
            'nc wilmington seahawks': 'unc wilmington',
            'north carolina wilmington': 'unc wilmington',
            'north carolina wilmington seahawks': 'unc wilmington',
            'unc wilmington seahawks': 'unc wilmington',
            'se missouri': 'southeast missouri state',
            'william and mary tribe': 'william and mary',
            'richmond': 'richmond',
            'richmond spiders': 'richmond',
            'vanderbilt': 'vanderbilt',
            'vanderbilt commodores': 'vanderbilt',
            # Exact names from the December 16 CBB slate and odds feed.
            'syrcause': 'syracuse',
            'syracuse': 'syracuse',
            'syracuse orange': 'syracuse',
            'syracuse university': 'syracuse',
            'queens': 'queens university',
            'queens university of charlotte': 'queens university',
            'nc asheville': 'unc asheville',
            'unc asheville': 'unc asheville',
            'north carolina asheville': 'unc asheville',
            'queens nc': 'queens university',
            'queens university': 'queens university',
            'hou christian': 'houston christian',
            'houston christian': 'houston christian',
            'west florida': 'west florida',
            'oakland': 'oakland',
            'buffalo': 'buffalo',
        })
        extra_mascots += ['catamounts', 'keydets', 'thunderbirds', 'buffaloes', 'coyotes', 'vandals']
        # Exact identities for mismatches observed in past CBB reports.
        aliases.update({
            'west carolina': 'western carolina',
            'western carolina': 'western carolina',
            'the citadel': 'citadel',
            'citadel': 'citadel',
            'east tennessee': 'east tennessee state',
            'east tennessee state': 'east tennessee state',
            'new mexico': 'new mexico',
            'new mexico state': 'new mexico state',
            'michgan state': 'michigan state',
            'michigan state': 'michigan state',
            'michigan': 'michigan',
            'idaho': 'idaho', 'idaho state': 'idaho state',
            'ohio': 'ohio', 'miami oh': 'miami ohio', 'miami ohio': 'miami ohio',
            'cent michigan': 'central michigan',
            'san antionio': 'utsa',
            'san antonio': 'utsa',
            'north colorado': 'northern colorado',
            'n colorado': 'northern colorado',
            'northern colorado': 'northern colorado',
            'east washington': 'eastern washington',
            'eastern washington': 'eastern washington',
            'ab christian': 'abilene christian',
            'abilene christian': 'abilene christian',
            'cs fullerton': 'cal state fullerton',
            'csu fullerton': 'cal state fullerton',
            'cal state fullerton': 'cal state fullerton',
            'north arizona': 'northern arizona',
            'arizona': 'arizona',
            'montana': 'montana',
            'montana state': 'montana state',
            'south utah': 'southern utah',
            'southern utah': 'southern utah',
            'colorado': 'colorado',
            'colorado state': 'colorado state',
            'se lousiana': 'southeastern louisiana',  # December 23 report
            'se louisiana': 'southeastern louisiana',
            'southeastern louisiana': 'southeastern louisiana',
            'incarante word': 'incarnate word',
            'incarnate word': 'incarnate word',
            'no carolian a and t': 'north carolina a and t',
            'loyola mary': 'loyola marymount',
            'loyola marymount': 'loyola marymount',
            'hawaii rainbow warriors': 'hawaii',
            'hawaii': 'hawaii',
            'north illinois': 'northern illinois',
            'northern illinois': 'northern illinois',
            'south daktoa': 'south dakota',
            'south dakota': 'south dakota',
            'charleston so': 'charleston southern',
            'charleston southern': 'charleston southern',
            's carolina state': 'south carolina state',
            'beth cookman': 'bethune cookman',
            'bethune cookman': 'bethune cookman',
        })
        extra_mascots += ['bulls', 'norse', 'argonauts', 'blue hose', 'royals', 'golden grizzlies', 'warhawks']
        name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
        name = name.replace("&", " and ").replace("-", " ")
        name = re.sub(r"[^a-z0-9 ]", "", name)
        name = " ".join(name.split())
        for mascot in sorted(extra_mascots + ["blue raiders", "golden lions", "delta devils", "gaels", "flames", "bison", "colonials", "golden panthers"], key=len, reverse=True):
            if name.endswith(" " + mascot):
                name = name[:-len(mascot)].strip()
                break
        name = re.sub(r"\bst\b", "state", name)
        key = aliases.get(name, name)
        return key, key in aliases.values()

    def _teams_match(self, team1: str, team2: str) -> bool:
        """Check if two team names match using the established rules."""
        team1 = team1.lower().strip()
        team2 = team2.lower().strip()
        key1, known1 = self._school_key(team1)
        key2, known2 = self._school_key(team2)
        if key1 == key2 and key1:
            return True
        if known1 or known2:
            return False

        # Remove common mascots/nicknames from sportsbook names
        mascots = [
            'aggies', 'aztecs', 'badgers', 'bears', 'bearcats', 'beavers', 'bengals',
            'blue devils', 'bobcats', 'broncos', 'bruins', 'buccaneers', 'buckeyes',
            'buffalo', 'bulldogs', 'cardinals', 'chanticleers', 'cougars', 'cowboys',
            'crimson tide', 'crusaders', 'cyclones', 'demons', 'ducks', 'eagles',
            'falcons', 'fighting irish', 'gators', 'golden eagles', 'golden gophers',
            'grizzlies', 'hawkeyes', 'hilltoppers', 'hokies', 'hornets', 'huskies',
            'hurricanes', 'jayhawks', 'knights', 'lancers', 'lions', 'lobos',
            'miners', 'mountaineers', 'musketeers', 'nittany lions', 'orangemen',
            'owls', 'panthers', 'pirates', 'ragin cajuns', 'ramblers', 'rams',
            'razorbacks', 'red flash', 'red raiders', 'red storm', 'rebels',
            'river hawks', 'salukis', 'seminoles', 'sharks', 'skyhawks', 'sooners',
            'spartans', 'sun devils', 'tar heels', 'terrapins', 'tigers', 'titans',
            'trojans', 'utes', 'volunteers', 'wildcats', 'wolverines', 'wolfpack'
        ]

        # Remove mascots only if there's a university name before it
        # This prevents "Buffalo" (university) from becoming ""
        for mascot in mascots:
            # Only remove if the mascot isn't the entire team name
            if team1 != mascot and mascot in team1:
                team1 = team1.replace(mascot, '').strip()
            if team2 != mascot and mascot in team2:
                team2 = team2.replace(mascot, '').strip()

        # The University of Florida is distinct from Florida State,
        # Central Florida, South Florida and other schools containing Florida.
        if team1 == "florida" or team2 == "florida":
            return team1 == team2

        # Direct match
        if team1 == team2:
            return True

        # Contains match (require minimum 4 characters to prevent false positives)
        if len(team1) >= 4 and len(team2) >= 4:
            if team1 in team2 or team2 in team1:
                return True

        # Common abbreviations and variations
        replacements = {
            'st.': 'state', 'st ': 'state ', ' st': ' state',
            'fl ': 'florida ', 'fl.': 'florida',
            'nc ': 'north carolina ', 'nc.': 'north carolina',
            'uconn': 'connecticut',
            'coast carolina': 'coastal carolina',
            'southern miss': 'southern mississippi',
            'new mexico st': 'new mexico state',
            'florida international': 'fl international',
            'fiu': 'florida international',
            'ucf': 'central florida',
            'lsu': 'louisiana state',
            'ole miss': 'mississippi',
            'miami fl': 'miami',
            'miami oh': 'miami (ohio)',  # Use parentheses to prevent substring match with "ohio"
            'miami (oh)': 'miami (ohio)',
            'vcu': 'virginia commonwealth',
            'usc': 'southern california',
            'unc': 'north carolina',
            'unlv': 'nevada las vegas',
        }

        # Apply replacements to both teams
        t1_normalized = team1
        t2_normalized = team2

        for abbrev, full in replacements.items():
            t1_normalized = t1_normalized.replace(abbrev, full)
            t2_normalized = t2_normalized.replace(abbrev, full)

        # Check normalized versions
        if t1_normalized == t2_normalized:
            return True

        # Substring match on normalized (require minimum 4 characters)
        if len(t1_normalized) >= 4 and len(t2_normalized) >= 4:
            if t1_normalized in t2_normalized or t2_normalized in t1_normalized:
                return True

        return False

    def fetch_scores_range(self, start_date: datetime, end_date: datetime) -> List[Dict]:
        """
        Fetch scores for a date range.

        Args:
            start_date: Start date
            end_date: End date

        Returns:
            List of all games in date range
        """
        all_games = []
        current_date = start_date

        while current_date <= end_date:
            print(f"Fetching scores for {current_date.strftime('%m/%d/%Y')}...")
            games = self.fetch_scores_from_espn(current_date)
            all_games.extend(games)

            # Rate limiting - be nice to ESPN
            time.sleep(0.5)

            current_date += timedelta(days=1)

        return all_games

