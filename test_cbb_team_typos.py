"""Regression tests for the CBB report's school-name matcher (offline)."""
import unittest
from datetime import datetime

from daily_picks_generator import DailyPicksGenerator
from email_picks_gsheets import format_tipoff, spread_comparison_line


DAY = datetime(2026, 12, 5)
TIP = "2026-12-06T01:00:00Z"


def greg(favorite, underdog, date=DAY):
    return dict(favorite=favorite, underdog=underdog, date=date, spread=-4.5)


def line(away, home, *, tip=TIP, total=149.5, bookmaker="fanduel"):
    return dict(away_team=away, home_team=home, commence_time=tip, total=total,
                spread=6.5, source_bookmaker=bookmaker)


class ReportTeamTypoTests(unittest.TestCase):
    def setUp(self):
        self.generator = DailyPicksGenerator()
        self.event = line("Northern Colorado Bears", "Idaho Vandals")

    def match(self, sheet, books=None, market="total"):
        return self.generator._match_game(sheet, [self.event] if books is None else books, market)

    def test_january_2_pending_totals_and_orientation(self):
        # Historical matchup labels and tipoffs; market values are synthetic.
        day = datetime(2027, 1, 2)
        cases = [
            ("Drexel", "Hamtpon", "Drexel Dragons", "Hampton Pirates",
             "19:00:00", "1:00 PM CT", False, ["Drexel Hill College"], ["Hampton Sydney Tigers", "Hofstra Pride"]),
            ("Louisiville", "Stanford", "Stanford Cardinal", "Louisville Cardinals",
             "23:00:00", "5:00 PM CT", True, ["Samford Bulldogs"], ["Louisiana Ragin Cajuns", "Louisiana Tech Bulldogs"]),
            ("Texas Southern", "Southern", "Southern Jaguars", "Texas Southern Tigers",
             "22:00:00", "4:00 PM CT", True, ["Southern Illinois Salukis", "Southern Miss Golden Eagles", "Georgia Southern Eagles"], ["Texas State Bobcats", "Texas Longhorns"]),
            ("East TX A&M", "Nicholls", "Nicholls St Colonels", "East Texas A&M Lions",
             "23:00:00", "5:00 PM CT", True, ["Northwestern St Demons"], ["Texas A&M Aggies", "Texas A&M Corpus Christi Islanders"]),
        ]
        for first, second, away, home, tip, central, first_home, away_decoys, home_decoys in cases:
            for favorite, underdog, side in [(first, second, first_home), (second, first, not first_home)]:
                with self.subTest(favorite=favorite, underdog=underdog):
                    game = dict(greg(favorite, underdog, day), matchup=f"{first} vs {second}", total=145.0)
                    event = dict(line(away, home, tip=f"2027-01-02T{tip}Z"), bookmaker_title="FanDuel")
                    picks = self.generator.generate_picks([game], [dict(event, spread=None)])
                    self.assertEqual([(p["away_team"], p["home_team"], p["sportsbook_total"],
                                       format_tipoff(p["game_time"])) for p in picks],
                                     [(away, home, 149.5, central)])
                    spread = self.match(game, [event], market="spread")
                    self.assertIsNotNone(spread)
                    self.assertIs(self.generator.sportsbook_favorite_is_home(game, spread), side)
                    sign = "+6.5" if side else "-6.5"
                    self.assertIn(f"FanDuel {sign}", spread_comparison_line(game, spread))
                    self.assertIsNone(self.match(game, [dict(event, spread=None)], market="spread"))
                    self.assertIsNone(self.match(game, [dict(event, total=None)], market="total"))
                    dk = dict(event, source_bookmaker="draftkings")
                    fd = dict(event, total=None)
                    self.assertEqual(self.match(game, [dk, fd])["source_bookmaker"], "draftkings")
                    self.assertEqual(self.match(game, [dk, fd], market="spread")["source_bookmaker"], "fanduel")
                    self.assertIsNone(self.match(game, [dict(event, commence_time="2027-01-03T06:00:00Z")]))
                    self.assertIsNone(self.match(game, [event, dict(event, commence_time="2027-01-03T01:00:00Z")]))
                    for team_key, decoys in [("away_team", away_decoys), ("home_team", home_decoys)]:
                        for school in decoys:
                            decoy = dict(event, **{team_key: school})
                            self.assertIsNone(self.match(game, [decoy]))
                            self.assertIs(self.match(game, [decoy, event]), event)

    def test_january_2_school_identities_preserve_existing_aliases(self):
        from scores_fetcher import ScoresFetcher
        matcher = ScoresFetcher()
        groups = [
            (["Hampton", "Hamtpon", "Hampton University"], "Hampton Pirates"),
            (["Drexel", "Drexel University"], "Drexel Dragons"),
            (["Louisville", "Louisiville"], "Louisville Cardinals"),
            (["Stanford", "Stanford University"], "Stanford Cardinal"),
            (["Southern", "Southern University"], "Southern Jaguars"),
            (["Texas Southern", "Texas Southern University"], "Texas Southern Tigers"),
            (["Nicholls", "Nicholls State", "Nicholls St"], "Nicholls St Colonels"),
            (["East TX A&M", "East Tex A&M", "East Texas A&M", "Texas A&M Commerce"], "East Texas A&M Lions"),
        ]
        for aliases, canonical in groups:
            for alias in aliases:
                with self.subTest(alias=alias):
                    self.assertTrue(matcher._teams_match(alias, canonical))
                    self.assertTrue(matcher._teams_match(canonical, alias))
                    for _, other in groups:
                        if other != canonical:
                            self.assertFalse(matcher._teams_match(alias, other))
                            self.assertFalse(matcher._teams_match(other, alias))
        for decoy in ["Texas A&M Aggies", "Texas A&M Corpus Christi Islanders"]:
            self.assertFalse(matcher._teams_match("East TX A&M", decoy))

    def test_west_georgia_unconfirmed_morning_feed(self):
        # Synthetic labels/time: the production log did not identify this event.
        day = datetime(2027, 1, 2)
        event = line("West Georgia Wolves", "Bellarmine Knights", tip="2027-01-02T23:00:00Z")
        game = greg("Bellarmine", "West Georgia", day)
        self.assertIsNone(self.match(game, []))
        self.assertIs(self.match(game, [event]), event)
        self.assertIs(self.match(greg("West Georgia", "Bellarmine", day), [event]), event)

    def test_december_31_pending_totals_and_orientation(self):
        # Historical matchup labels and tipoffs; market values are synthetic.
        day = datetime(2026, 12, 31)
        cases = [
            ("Will & Mary", "Drexel", "Drexel Dragons", "William & Mary Tribe",
             "19:00:00", "1:00 PM CT", True, [], ["Saint Mary's Gaels", "Mount St Mary's Mountaineers"]),
            ("NC Wilimgton", "Campbell", "Campbell Fighting Camels", "UNC Wilmington Seahawks",
             "19:00:00", "1:00 PM CT", True, [], ["UNC Asheville Bulldogs", "North Carolina Tar Heels", "UNC Greensboro Spartans"]),
            ("SE Missouri", "East Illinois", "SE Missouri St Redhawks", "Eastern Illinois Panthers",
             "21:30:00", "3:30 PM CT", False, ["Missouri Tigers", "Missouri St Bears"], ["Western Illinois Leathernecks"]),
        ]
        for first, second, away, home, tip, central, first_home, away_decoys, home_decoys in cases:
            for favorite, underdog, side in [(first, second, first_home), (second, first, not first_home)]:
                with self.subTest(favorite=favorite, underdog=underdog):
                    game = dict(greg(favorite, underdog, day), matchup=f"{first} vs {second}", total=145.0)
                    event = dict(line(away, home, tip=f"2026-12-31T{tip}Z"), bookmaker_title="FanDuel")
                    picks = self.generator.generate_picks([game], [dict(event, spread=None)])
                    self.assertEqual([(p["away_team"], p["home_team"], p["sportsbook_total"],
                                       format_tipoff(p["game_time"])) for p in picks],
                                     [(away, home, 149.5, central)])
                    spread = self.match(game, [event], market="spread")
                    self.assertIsNotNone(spread)
                    self.assertIs(self.generator.sportsbook_favorite_is_home(game, spread), side)
                    sign = "+6.5" if side else "-6.5"
                    self.assertIn(f"FanDuel {sign}", spread_comparison_line(game, spread))
                    self.assertIsNone(self.match(game, [dict(event, spread=None)], market="spread"))
                    self.assertIsNone(self.match(game, [dict(event, total=None)], market="total"))
                    dk = dict(event, source_bookmaker="draftkings")
                    fd = dict(event, total=None)
                    self.assertEqual(self.match(game, [dk, fd])["source_bookmaker"], "draftkings")
                    self.assertEqual(self.match(game, [dk, fd], market="spread")["source_bookmaker"], "fanduel")
                    self.assertIsNone(self.match(game, [dict(event, commence_time="2027-01-01T06:00:00Z")]))
                    self.assertIsNone(self.match(game, [event, dict(event, commence_time="2027-01-01T01:00:00Z")]))
                    for team_key, decoys in [("away_team", away_decoys), ("home_team", home_decoys)]:
                        for school in decoys:
                            decoy = dict(event, **{team_key: school})
                            self.assertIsNone(self.match(game, [decoy]))
                            self.assertIs(self.match(game, [decoy, event]), event)

    def test_unc_wilmington_existing_aliases_stay_compatible(self):
        from scores_fetcher import ScoresFetcher
        matcher = ScoresFetcher()
        for alias in ["NC Wilmington", "UNC Wilmington", "North Carolina Wilmington", "NC Wilimgton"]:
            for feed in ["UNC Wilmington Seahawks", "NC Wilmington Seahawks", "North Carolina Wilmington Seahawks"]:
                with self.subTest(alias=alias, feed=feed):
                    self.assertTrue(matcher._teams_match(alias, feed))
                    self.assertTrue(matcher._teams_match(feed, alias))
            for decoy in ["UNC Asheville Bulldogs", "North Carolina Tar Heels", "UNC Greensboro Spartans"]:
                self.assertFalse(matcher._teams_match(alias, decoy))

    def test_december_30_pending_total_previous_central_date(self):
        # Historical matchup and tipoff; market values are synthetic.
        day = datetime(2026, 12, 30)
        event = dict(line("GW Revolutionaries", "Loyola (Chi) Ramblers",
                          tip="2026-12-31T01:00:00Z"), bookmaker_title="FanDuel")
        for favorite, underdog, home, sign in [
            ("George Wash", "Loyola IL", False, "-6.5"),
            ("Loyola IL", "George Wash", True, "+6.5"),
        ]:
            with self.subTest(favorite=favorite):
                game = dict(greg(favorite, underdog, day), matchup="George Wash vs Loyola IL", total=145.0)
                picks = self.generator.generate_picks([game], [dict(event, spread=None)])
                self.assertEqual([(p["away_team"], p["home_team"], p["sportsbook_total"],
                                   format_tipoff(p["game_time"])) for p in picks],
                                 [("GW Revolutionaries", "Loyola (Chi) Ramblers", 149.5, "7:00 PM CT")])
                spread = self.match(game, [event], market="spread")
                self.assertIsNotNone(spread)
                self.assertIs(self.generator.sportsbook_favorite_is_home(game, spread), home)
                self.assertIn(f"FanDuel {sign}", spread_comparison_line(game, spread))
                self.assertIsNone(self.match(game, [dict(event, spread=None)], market="spread"))
                self.assertIsNone(self.match(game, [dict(event, total=None)], market="total"))
                dk = dict(event, source_bookmaker="draftkings")
                fd = dict(event, total=None)
                self.assertEqual(self.match(game, [dk, fd])["source_bookmaker"], "draftkings")
                self.assertEqual(self.match(game, [dk, fd], market="spread")["source_bookmaker"], "fanduel")
                self.assertIsNone(self.match(dict(game, date=datetime(2026, 12, 31)), [event]))
                for school in ["George Mason Patriots", "Georgetown Hoyas"]:
                    decoy = dict(event, away_team=school)
                    self.assertIsNone(self.match(game, [decoy]))
                    self.assertIs(self.match(game, [decoy, event]), event)
                for school in ["Loyola Maryland Greyhounds", "Loyola Marymount Lions"]:
                    decoy = dict(event, home_team=school)
                    self.assertIsNone(self.match(game, [decoy]))
                    self.assertIs(self.match(game, [decoy, event]), event)

    def test_december_29_pending_total_previous_central_date(self):
        # Actual matchup and tipoff from the report; market values are synthetic.
        day = datetime(2026, 12, 29)
        event = dict(line("South Dakota St Jackrabbits", "Nevada Wolf Pack",
                          tip="2026-12-30T03:00:00Z"), bookmaker_title="FanDuel")
        for favorite, underdog, home, sign in [
            ("Nevada", "S Dakota St", True, "+6.5"),
            ("S Dakota St", "Nevada", False, "-6.5"),
        ]:
            with self.subTest(favorite=favorite):
                game = dict(greg(favorite, underdog, day), matchup="Nevada vs S Dakota St", total=145.0)
                picks = self.generator.generate_picks([game], [dict(event, spread=None)])
                self.assertEqual([(p["away_team"], p["home_team"], p["sportsbook_total"],
                                   format_tipoff(p["game_time"])) for p in picks],
                                 [("South Dakota St Jackrabbits", "Nevada Wolf Pack", 149.5, "9:00 PM CT")])
                spread = self.match(game, [event], market="spread")
                self.assertIsNotNone(spread)
                self.assertIs(self.generator.sportsbook_favorite_is_home(game, spread), home)
                self.assertIn(f"FanDuel {sign}", spread_comparison_line(game, spread))
                self.assertIsNone(self.match(game, [dict(event, spread=None)], market="spread"))
                self.assertIsNone(self.match(game, [dict(event, total=None)], market="total"))
                dk = dict(event, source_bookmaker="draftkings")
                fd = dict(event, total=None)
                self.assertEqual(self.match(game, [dk, fd])["source_bookmaker"], "draftkings")
                self.assertEqual(self.match(game, [dk, fd], market="spread")["source_bookmaker"], "fanduel")
                self.assertIsNone(self.match(dict(game, date=datetime(2026, 12, 30)), [event]))
                for school in ["South Dakota Coyotes", "North Dakota St Bison", "North Dakota Fighting Hawks"]:
                    self.assertIsNone(self.match(game, [dict(event, away_team=school)]))
                for school in ["UNLV Rebels", "Nevada Las Vegas Rebels"]:
                    decoy = dict(event, home_team=school)
                    self.assertIsNone(self.match(game, [decoy]))
                    self.assertIs(self.match(game, [decoy, event]), event)

    def test_nevada_and_unlv_are_distinct_identities(self):
        from scores_fetcher import ScoresFetcher
        matcher = ScoresFetcher()
        for a, b, expected in [
            ("Nevada", "Nevada Wolf Pack", True),
            ("Nevada", "Nevada Wolfpack", True),
            ("UNLV", "Nevada Las Vegas Rebels", True),
            ("Nevada", "UNLV Rebels", False),
            ("Nevada", "Nevada Las Vegas Rebels", False),
            ("S Dakota St", "South Dakota Coyotes", False),
            ("S Dakota St", "North Dakota St Bison", False),
        ]:
            with self.subTest(a=a, b=b):
                self.assertIs(matcher._teams_match(a, b), expected)
                self.assertIs(matcher._teams_match(b, a), expected)

    def test_december_23_pending_total_previous_central_date(self):
        day = datetime(2026, 12, 23)
        event = dict(line("SE Louisiana Lions", "Dayton Flyers",
                          tip="2026-12-24T00:00:00Z"), bookmaker_title="FanDuel")
        for favorite, underdog, home, sign in [
            ("Dayton", "SE Lousiana", True, "+6.5"),
            ("SE Lousiana", "Dayton", False, "-6.5"),
        ]:
            with self.subTest(favorite=favorite):
                game = dict(greg(favorite, underdog, day), matchup="Dayton vs SE Lousiana", total=145.0)
                picks = self.generator.generate_picks([game], [dict(event, spread=None)])
                self.assertEqual([(p["away_team"], p["home_team"], p["sportsbook_total"],
                                   format_tipoff(p["game_time"])) for p in picks],
                                 [("SE Louisiana Lions", "Dayton Flyers", 149.5, "6:00 PM CT")])
                spread = self.match(game, [event], market="spread")
                self.assertIsNotNone(spread)
                self.assertIs(self.generator.sportsbook_favorite_is_home(game, spread), home)
                self.assertIn(f"FanDuel {sign}", spread_comparison_line(game, spread))
                self.assertIsNone(self.match(game, [dict(event, spread=None)], market="spread"))
                self.assertIsNone(self.match(game, [dict(event, total=None)], market="total"))
                dk = dict(event, source_bookmaker="draftkings")
                fd = dict(event, total=None)
                self.assertEqual(self.match(game, [dk, fd])["source_bookmaker"], "draftkings")
                self.assertEqual(self.match(game, [dk, fd], market="spread")["source_bookmaker"], "fanduel")
                self.assertIsNone(self.match(dict(game, date=datetime(2026, 12, 24)), [event]))
                for school in ["Louisiana Ragin' Cajuns", "LSU Tigers", "UL Monroe Warhawks",
                               "Louisiana Tech Bulldogs", "Southern Jaguars"]:
                    self.assertIsNone(self.match(game, [dict(event, away_team=school)]))

    def test_december_22_pending_totals_and_orientation(self):
        day = datetime(2026, 12, 22)
        cases = [
            ("Cent Florida", "Towson", "Towson Tigers", "UCF Knights",
             "18:00:00", "12:00 PM CT"),
            ("Ole Miss", "Southern Miss", "Southern Miss Golden Eagles", "Ole Miss Rebels",
             "21:00:00", "3:00 PM CT"),
            ("LSU", "Louisiana", "Louisiana Ragin' Cajuns", "LSU Tigers",
             "23:00:00", "5:00 PM CT"),
        ]
        for favorite, underdog, away, home, tip, central in cases:
            for f, d, side in [(favorite, underdog, True), (underdog, favorite, False)]:
                with self.subTest(favorite=f, underdog=d):
                    sheet = dict(greg(f, d, day), matchup=f"{home} vs {away}", total=145.0)
                    event = dict(line(away, home, tip=f"2026-12-22T{tip}Z"), bookmaker_title="FanDuel")
                    picks = self.generator.generate_picks([sheet], [dict(event, spread=None)])
                    self.assertEqual([(p["away_team"], p["home_team"], p["sportsbook_total"],
                                       format_tipoff(p["game_time"])) for p in picks],
                                     [(away, home, 149.5, central)])
                    self.assertIsNone(self.match(sheet, [dict(event, spread=None)], market="spread"))
                    self.assertIsNone(self.match(sheet, [dict(event, total=None)], market="total"))
                    book = self.match(sheet, [event], market="spread")
                    self.assertIsNotNone(book)
                    self.assertIs(self.generator.sportsbook_favorite_is_home(sheet, book), side)
                    sign = "+6.5" if side else "-6.5"
                    self.assertIn(f"FanDuel {sign}", spread_comparison_line(sheet, book))
                    dk = dict(event, source_bookmaker="draftkings")
                    fd_no_total = dict(event, total=None)
                    self.assertEqual(self.match(sheet, [dk, fd_no_total])["source_bookmaker"], "draftkings")
                    self.assertEqual(self.match(sheet, [dk, fd_no_total], market="spread")["source_bookmaker"], "fanduel")
                    self.assertIsNone(self.match(sheet, [dict(event, commence_time="2026-12-23T06:00:00Z")]))

    def test_december_22_school_identities(self):
        from scores_fetcher import ScoresFetcher
        matcher = ScoresFetcher()
        for alias, name in [
            ("Cent Florida", "UCF Knights"), ("Central Florida", "UCF Knights"),
            ("Mississippi", "Ole Miss Rebels"),
            ("Southern Mississippi", "Southern Miss Golden Eagles"),
            ("Louisiana State", "LSU Tigers"),
            ("Louisiana Lafayette", "Louisiana Ragin' Cajuns"),
            ("UL Lafayette", "Louisiana Ragin' Cajuns"),
            ("ULM", "Louisiana Monroe Warhawks"),
        ]:
            with self.subTest(alias=alias, name=name):
                self.assertTrue(matcher._teams_match(alias, name))
                self.assertTrue(matcher._teams_match(name, alias))
        for alias, decoy in [
            ("Cent Florida", "Florida Gators"), ("UCF", "South Florida Bulls"),
            ("Central Florida", "Florida State Seminoles"),
            ("Ole Miss", "Southern Miss Golden Eagles"),
            ("Mississippi", "Mississippi State Bulldogs"),
            ("Southern Mississippi", "Mississippi Valley State Delta Devils"),
            ("Louisiana", "LSU Tigers"), ("Louisiana", "Louisiana Tech Bulldogs"),
            ("Louisiana", "UL Monroe Warhawks"), ("Louisiana", "Southeastern Louisiana Lions"),
            ("UL Lafayette", "Louisiana Monroe Warhawks"),
        ]:
            with self.subTest(alias=alias, decoy=decoy):
                self.assertFalse(matcher._teams_match(alias, decoy))
                self.assertFalse(matcher._teams_match(decoy, alias))

    def test_december_21_known_spelling_rows(self):
        date = datetime(2026, 12, 21)
        tip = "2026-12-22T00:00:00Z"
        cases = [
            ("Bradley", "North Iowa", "Bradley Braves", "Northern Iowa Panthers"),
            ("Cal Bapist", "Purdue", "California Baptist Lancers", "Purdue Boilermakers"),
            ("McNeese", "East Tex A&M", "McNeese Cowboys", "East Texas A&M Lions"),
        ]
        for favorite, underdog, away, home in cases:
            with self.subTest(sheet=(favorite, underdog)):
                sheet = greg(favorite, underdog, date)
                event = line(away, home, tip=tip)
                result = self.match(sheet, [event])
                self.assertIsNotNone(result)
                self.assertEqual(result["home_team"], home)
                self.assertFalse(self.generator.sportsbook_favorite_is_home(sheet, result))

    def test_december_21_does_not_cross_school_identities(self):
        date = datetime(2026, 12, 21)
        tip = "2026-12-22T00:00:00Z"
        for alias, opponent, away, decoy in [
            ("North Iowa", "Bradley", "Bradley Braves", "Iowa Hawkeyes"),
            ("North Iowa", "Bradley", "Bradley Braves", "Iowa State Cyclones"),
            ("East Tex A&M", "McNeese", "McNeese Cowboys", "Texas A&M Aggies"),
            ("East Tex A&M", "McNeese", "McNeese Cowboys", "Texas A&M Corpus Christi Islanders"),
        ]:
            with self.subTest(decoy=decoy):
                self.assertIsNone(self.match(greg(opponent, alias, date), [line(away, decoy, tip=tip)]))

    def test_december_21_neutral_site_orientation_and_missing_market(self):
        date = datetime(2026, 12, 21)
        tip = "2026-12-22T00:00:00Z"
        for favorite, underdog, away, home in [
            ("Howard", "Omaha", "Omaha Mavericks", "Howard Bison"),
            ("Kent St", "UTEP", "UTEP Miners", "Kent State Golden Flashes"),
        ]:
            with self.subTest(sheet=(favorite, underdog)):
                sheet = greg(favorite, underdog, date)
                fanduel = line(away, home, tip=tip, total=None)
                alternate = line(away, home, tip=tip, bookmaker="draftkings")
                self.assertIsNone(self.match(sheet, []))
                self.assertIsNone(self.match(sheet, [fanduel]))
                total = self.match(sheet, [fanduel, alternate])
                self.assertEqual(total["source_bookmaker"], "draftkings")
                spread = self.match(sheet, [fanduel, alternate], market="spread")
                self.assertEqual(spread["source_bookmaker"], "fanduel")
                self.assertTrue(self.generator.sportsbook_favorite_is_home(sheet, spread))

    def test_new_single_letter_errors(self):
        for typo in ("Northrn Colorado", "Northern Coloradoo", "Northern Colprado", "Northern Colroado"):
            with self.subTest(typo=typo):
                result = self.match(greg(typo, "Idaho"))
                self.assertEqual(result["total"], 149.5)
                self.assertFalse(self.generator.sportsbook_favorite_is_home(greg(typo, "Idaho"), result))
        self.assertNotIn("_greg_favorite_is_home", self.event)

    def test_home_away_spread_uses_same_orientation(self):
        home = self.match(greg("Idaho", "Northern Colroado"), market="spread")
        self.assertTrue(self.generator.sportsbook_favorite_is_home(greg("Idaho", "Northern Colroado"), home))
        away_sheet = greg("Northern Colroado", "Idaho")
        away = self.match(away_sheet, market="spread")
        self.assertEqual(away["spread"], 6.5)
        self.assertIn("FanDuel +6.5", spread_comparison_line(greg("Idaho", "Northern Colroado"), {**home, "bookmaker_title": "FanDuel"}))
        self.assertIn("FanDuel -6.5", spread_comparison_line(away_sheet, {**away, "bookmaker_title": "FanDuel"}))
        self.assertFalse(self.generator.sportsbook_favorite_is_home(away_sheet, away))

    def test_do_not_guess(self):
        for sheet, events in [
            (greg("Northrn Colorado", "Idhaoo"), [self.event]),
            (greg("Northrn Colorado", "Idaho", datetime(2026, 12, 6)), [self.event]),
            (greg("Northrn Colorado", "Idaho", None), [self.event]),
            (greg("Colorado", "Idaho"), [self.event]),
            (greg("Colorado State", "Idaho"), [line("Colorado Buffaloes", "Idaho Vandals")]),
            (greg("Ohio", "Idaho"), [line("Miami (OH) RedHawks", "Idaho Vandals")]),
            (greg("Northrn Colorado", "Idaho"), [line("Northern Colorado Bears", "Idaho Vandals", tip=None)]),
            (greg("Northrn Colorado", "Idaho"), [self.event, line("Northern Colorado Bears", "Idaho Vandals", tip="2026-12-06T02:00:00Z")]),
            (greg("Northrn Colorado", "Idaho"), [self.event, line("Northrn Colorado Bears", "Ohio Bobcats", total=None)]),
        ]:
            with self.subTest(sheet=sheet, events=events):
                self.assertIsNone(self.match(sheet, events))

    def test_exact_identity_with_missing_total_blocks_fuzzy(self):
        no_total = line("Northrn Colorado Bears", "Idaho Vandals", total=None)
        self.assertIsNone(self.match(greg("Northrn Colorado", "Idaho"), [self.event, no_total]))

    def test_prefer_fanduel_then_fallback_same_event(self):
        dk = line("Northern Colorado Bears", "Idaho Vandals", bookmaker="draftkings")
        sheet = greg("Northrn Colorado", "Idaho")
        self.assertEqual(self.match(sheet, [dk, self.event])["source_bookmaker"], "fanduel")
        fd_no_total = {**self.event, "total": None}
        self.assertEqual(self.match(sheet, [dk, fd_no_total])["source_bookmaker"], "draftkings")

    def test_december_8_pending_games_through_generator(self):
        cases = [
            ("Saint Joseph's", "Boston U", "Boston Univ. Terriers", "Saint Joseph's Hawks", "00:00"),
            ("East Tennessee", "Prebysterian", "Presbyterian Blue Hose", "East Tennessee St Buccaneers", "00:00"),
            ("SMU", "San Antionio", "UTSA Roadrunners", "SMU Mustangs", "01:00"),
        ]
        for favorite, underdog, away, home, tip in cases:
            with self.subTest(underdog=underdog):
                sheet = dict(greg(favorite, underdog, datetime(2026, 12, 8)),
                             matchup=underdog + " at " + favorite, total=145.0)
                books = [line(away, home, tip=f"2026-12-09T{tip}:00Z")]
                picks = self.generator.generate_picks([sheet], books)
                self.assertEqual([(p["away_team"], p["home_team"], p["sportsbook_total"])
                                  for p in picks], [(away, home, 149.5)])

    def test_december_8_aliases_do_not_match_distinct_schools(self):
        cases = [
            ("Boston U", "Saint Joseph's", "Boston College Eagles", "Saint Joseph's Hawks"),
            ("Prebysterian", "East Tennessee", "Tennessee St Tigers", "East Tennessee St Buccaneers"),
            ("San Antionio", "SMU", "UT Arlington Mavericks", "SMU Mustangs"),
            ("San Antionio", "SMU", "Texas State Bobcats", "SMU Mustangs"),
        ]
        for name, opponent, away, home in cases:
            with self.subTest(name=name, away=away):
                sheet = greg(opponent, name, datetime(2026, 12, 8))
                self.assertIsNone(self.match(sheet, [line(away, home, tip="2026-12-09T00:00:00Z")]))

    def test_december_9_pending_games_through_generator(self):
        cases = [
            ("Georgia South", "Wofford", "Georgia Southern Eagles", "Wofford Terriers",
             "2026-12-09T23:00:00Z", False),
            ("South Floirda", "Jacksonville", "Jacksonville Dolphins", "South Florida Bulls",
             "2026-12-10T00:00:00Z", True),
        ]
        for favorite, underdog, away, home, tip, favorite_is_home in cases:
            with self.subTest(favorite=favorite):
                sheet = dict(greg(favorite, underdog, datetime(2026, 12, 9)),
                             matchup=f"{away} at {home}", total=145.0)
                event = line(away, home, tip=tip)
                picks = self.generator.generate_picks([sheet], [event])
                self.assertEqual([(p["away_team"], p["home_team"], p["sportsbook_total"])
                                  for p in picks], [(away, home, 149.5)])
                spread = self.match(sheet, [event], market="spread")
                self.assertEqual(spread["spread"], 6.5)
                self.assertIs(self.generator.sportsbook_favorite_is_home(sheet, spread),
                              favorite_is_home)

    def test_december_9_aliases_reject_other_schools(self):
        cases = [
            ("Georgia South", "Wofford", "Georgia State Panthers", "Wofford Terriers"),
            ("South Floirda", "Jacksonville", "Jacksonville State Gamecocks", "South Florida Bulls"),
            ("South Floirda", "Jacksonville", "Jacksonville Dolphins", "Florida Gators"),
        ]
        for favorite, underdog, away, home in cases:
            with self.subTest(away=away, home=home):
                sheet = greg(favorite, underdog, datetime(2026, 12, 9))
                self.assertIsNone(self.match(sheet, [line(away, home, tip="2026-12-10T00:00:00Z")]))

    def test_december_10_pending_games_through_generator(self):
        cases = [
            ("Iowa", "Iowa St", "Iowa State Cyclones", "Iowa Hawkeyes",
             "2026-12-11T00:00:00Z", "6:00 PM CT", "+6.5"),
            ("Loyola IL", "Howard", "Loyola (Chi) Ramblers", "Howard Bison",
             "2026-12-11T01:00:00Z", "7:00 PM CT", "-6.5"),
        ]
        for favorite, underdog, away, home, tip, central, expected in cases:
            with self.subTest(favorite=favorite):
                sheet = dict(greg(favorite, underdog, datetime(2026, 12, 10)),
                             matchup=f"{away} at {home}", total=145.0)
                event = dict(line(away, home, tip=tip), bookmaker_title="FanDuel")
                picks = self.generator.generate_picks([sheet], [event])
                self.assertEqual([(p["away_team"], p["home_team"], p["sportsbook_total"],
                                   format_tipoff(p["game_time"])) for p in picks],
                                 [(away, home, 149.5, central)])
                spread = self.match(sheet, [event], market="spread")
                self.assertIsNotNone(spread)
                self.assertIn(f"FanDuel {expected}", spread_comparison_line(sheet, spread))
                reversed_sheet = dict(sheet, favorite=underdog, underdog=favorite)
                expected_reversed = f"{-float(expected):+.1f}"
                self.assertIn(f"FanDuel {expected_reversed}",
                              spread_comparison_line(reversed_sheet, spread))

    def test_december_10_similar_school_names_stay_distinct(self):
        from scores_fetcher import ScoresFetcher
        matcher = ScoresFetcher()
        for left, right in [
            ("Iowa", "Iowa State Cyclones"), ("Iowa", "Northern Iowa Panthers"),
            ("Loyola (Chi) Ramblers", "Loyola Maryland Greyhounds"),
            ("Loyola (Chi) Ramblers", "Loyola Marymount Lions"),
        ]:
            with self.subTest(left=left, right=right):
                self.assertFalse(matcher._teams_match(left, right))

    def test_december_12_pending_games_through_generator(self):
        cases = [
            ("N Hampshire", "Dartmouth", "Dartmouth Big Green", "New Hampshire Wildcats",
             "18:00:00", "12:00 PM CT", "+6.5"),
            ("Furman", "N Carolina A&T", "North Carolina A&T Aggies", "Furman Paladins",
             "21:00:00", "3:00 PM CT", "+6.5"),
            ("Oklahoma St", "Oklahoma", "Oklahoma St Cowboys", "Oklahoma Sooners",
             "19:30:18", "1:30 PM CT", "-6.5"),
        ]
        for favorite, underdog, away, home, tip, central, expected in cases:
            with self.subTest(favorite=favorite):
                sheet = dict(greg(favorite, underdog, datetime(2026, 12, 12)),
                             matchup=f"{away} at {home}", total=145.0)
                event = dict(line(away, home, tip=f"2026-12-12T{tip}Z"), bookmaker_title="FanDuel")
                picks = self.generator.generate_picks([sheet], [event])
                self.assertEqual([(p["away_team"], p["home_team"], p["sportsbook_total"],
                                   format_tipoff(p["game_time"])) for p in picks],
                                 [(away, home, 149.5, central)])
                for s, sign in [(sheet, expected),
                                (dict(sheet, favorite=underdog, underdog=favorite),
                                 f"{-float(expected):+.1f}")]:
                    spread = self.match(s, [event], market="spread")
                    self.assertIsNotNone(spread)
                    self.assertIn(f"FanDuel {sign}", spread_comparison_line(s, spread))
                    self.assertIsNone(self.match(s, [{**event, "spread": None}], market="spread"))

    def test_december_12_similar_school_names_stay_distinct(self):
        from scores_fetcher import ScoresFetcher
        matcher = ScoresFetcher()
        for left, right in [
            ("Oklahoma", "Oklahoma St Cowboys"),
            ("Oklahoma St", "Oklahoma Sooners"),
            ("New Hampshire", "Southern New Hampshire Penmen"),
            ("Dartmouth", "UMass Dartmouth Corsairs"),
            ("N Carolina A&T", "North Carolina Tar Heels"),
            ("N Carolina A&T", "North Carolina Central Eagles"),
        ]:
            with self.subTest(left=left, right=right):
                self.assertFalse(matcher._teams_match(left, right))

    def test_december_16_pending_totals_through_generator(self):
        tip = "2026-12-17T00:00:00Z"
        day = datetime(2026, 12, 16)
        for favorite, underdog, away, home in [
            ("Syrcause", "Canisius", "Canisius Golden Griffins", "Syracuse Orange"),
            ("Queens", "NC Asheville", "UNC Asheville Bulldogs", "Queens University Royals"),
        ]:
            with self.subTest(favorite=favorite):
                sheet = dict(greg(favorite, underdog, day),
                             matchup=f"{away} at {home}", total=145.0)
                event = dict(line(away, home, tip=tip), bookmaker_title="FanDuel")
                total_only = dict(event, spread=None)
                picks = self.generator.generate_picks([sheet], [total_only])
                self.assertEqual([(p["away_team"], p["home_team"], p["sportsbook_total"],
                                   format_tipoff(p["game_time"])) for p in picks],
                                 [(away, home, 149.5, "6:00 PM CT")])
                self.assertIsNone(self.match(sheet, [total_only], market="spread"))
                self.assertIsNone(self.match(sheet, [dict(event, total=None)], market="total"))
                for row, sign in [(sheet, "+6.5"),
                                  (dict(sheet, favorite=underdog, underdog=favorite), "-6.5")]:
                    spread = self.match(row, [event], market="spread")
                    self.assertIsNotNone(spread)
                    self.assertIn(f"FanDuel {sign}", spread_comparison_line(row, spread))
                next_day = dict(event, commence_time="2026-12-17T06:00:00Z")
                self.assertIsNone(self.match(sheet, [next_day]))
                duplicate = dict(event, commence_time="2026-12-17T01:00:00Z")
                self.assertIsNone(self.match(sheet, [event, duplicate]))

    def test_december_16_aliases_preserve_distinct_schools(self):
        from scores_fetcher import ScoresFetcher
        matcher = ScoresFetcher()
        for left, right in [
            ("Queens", "Queens College Knights"),
            ("Queens", "Queens University of Charlotte Royals"),
            ("NC Asheville", "North Carolina Asheville Bulldogs"),
            ("NC Asheville", "UNC Greensboro Spartans"),
            ("NC Asheville", "UNC Wilmington Seahawks"),
            ("NC Asheville", "North Carolina Tar Heels"),
            ("NC Asheville", "NC State Wolfpack"),
            ("Syrcause", "Syracuse University"),
            ("Syrcause", "Syracuse Orangemen"),
        ]:
            with self.subTest(left=left, right=right):
                expected = right in ("Queens University of Charlotte Royals",
                                     "North Carolina Asheville Bulldogs", "Syracuse University",
                                     "Syracuse Orangemen")
                self.assertIs(matcher._teams_match(left, right), expected)

    def test_december_18_pending_totals_through_generator(self):
        day = datetime(2026, 12, 18)
        cases = [
            ("Vanderbilt", "Southern Indy", "Southern Indiana Screaming Eagles",
             "Vanderbilt Commodores", "2026-12-18T22:00:00Z", "4:00 PM CT"),
            ("Richmond", "Wiill & Mary", "William & Mary Tribe",
             "Richmond Spiders", "2026-12-19T00:00:00Z", "6:00 PM CT"),
        ]
        for favorite, underdog, away, home, tip, central in cases:
            with self.subTest(favorite=favorite):
                sheet = dict(greg(favorite, underdog, day),
                             matchup=f"{away} at {home}", total=145.0)
                event = dict(line(away, home, tip=tip), bookmaker_title="FanDuel")
                total_only = dict(event, spread=None)
                picks = self.generator.generate_picks([sheet], [total_only])
                self.assertEqual([(p["away_team"], p["home_team"], p["sportsbook_total"],
                                   format_tipoff(p["game_time"])) for p in picks],
                                 [(away, home, 149.5, central)])
                self.assertIsNone(self.match(sheet, [total_only], market="spread"))
                spread = self.match(sheet, [event], market="spread")
                self.assertIsNotNone(spread)
                self.assertTrue(self.generator.sportsbook_favorite_is_home(sheet, spread))
                self.assertIn("FanDuel +6.5", spread_comparison_line(sheet, spread))
                reversed_sheet = dict(sheet, favorite=underdog, underdog=favorite)
                reverse_spread = self.match(reversed_sheet, [event], market="spread")
                self.assertIsNotNone(reverse_spread)
                self.assertIn("FanDuel -6.5", spread_comparison_line(reversed_sheet, reverse_spread))
                self.assertIsNone(self.match(sheet, [dict(event, commence_time="2026-12-19T06:00:00Z")]))
                self.assertIsNone(self.match(sheet, [event, dict(event, commence_time="2026-12-19T01:00:00Z")]))

    def test_december_18_aliases_preserve_distinct_schools(self):
        from scores_fetcher import ScoresFetcher
        matcher = ScoresFetcher()
        for left, right in [
            ("Southern Indy", "Indiana Hoosiers"),
            ("Southern Indy", "Indiana St Sycamores"),
            ("Wiill & Mary", "Mount St. Mary's Mountaineers"),
            ("Wiill & Mary", "William Penn Statesmen"),
            ("Richmond", "Richmond Community College"),
        ]:
            with self.subTest(left=left, right=right):
                self.assertFalse(matcher._teams_match(left, right))

    def test_december_19_pending_totals(self):
        day = datetime(2026, 12, 19)
        for favorite, underdog, away, home, utc, ct in [
            ("Tenn Tech", "Citadel", "Tennessee Tech Golden Eagles", "The Citadel Bulldogs",
             "2026-12-19T18:00:00Z", "12:00 PM CT"),
            ("Can Arkanasas", "Oral Roberts", "Central Arkansas Bears", "Oral Roberts Golden Eagles",
             "2026-12-20T01:00:00Z", "7:00 PM CT"),
        ]:
            with self.subTest(favorite=favorite):
                game = dict(greg(favorite, underdog, day), matchup=f"{away} at {home}", total=145.0)
                book = dict(line(away, home, tip=utc), bookmaker_title="FanDuel")
                picks = self.generator.generate_picks([game], [dict(book, spread=None)])
                self.assertEqual([(p["away_team"], p["home_team"], p["sportsbook_total"],
                                   format_tipoff(p["game_time"])) for p in picks],
                                 [(away, home, 149.5, ct)])
                self.assertIsNone(self.match(game, [dict(book, spread=None)], market="spread"))
                spread = self.match(game, [book], market="spread")
                self.assertIsNotNone(spread)
                self.assertIn("FanDuel -6.5", spread_comparison_line(game, spread))
                self.assertIsNone(self.match(game, [dict(book, commence_time="2026-12-20T06:00:00Z")]))

    def test_december_19_aliases_preserve_distinct_schools(self):
        from scores_fetcher import ScoresFetcher
        matcher = ScoresFetcher()
        for left, right in [
            ("Tenn Tech", "Tennessee Volunteers"), ("Tenn Tech", "Tennessee State Tigers"),
            ("Can Arkanasas", "Arkansas Razorbacks"), ("Can Arkanasas", "Arkansas State Red Wolves"),
        ]:
            self.assertFalse(matcher._teams_match(left, right))

    def test_suspect_full_game_total_keeps_spread_and_tipoff_in_report(self):
        import io
        from contextlib import redirect_stdout
        from unittest.mock import patch
        from email_picks_gsheets import get_picks_text
        day = datetime(2026, 12, 19)
        bad = dict(greg("VCU", "Mississippi State", day), matchup="VCU vs Mississippi State", total=15.5)
        good = dict(greg("Iowa", "Drake", day), matchup="Iowa vs Drake", total=151.0)
        book = line("VCU", "Mississippi State", tip="2026-12-19T20:01:00Z", total=144.5)
        good_book = line("Iowa", "Drake", tip="2026-12-19T21:00:00Z", total=149.5)
        with (patch("email_picks_gsheets.download_gregs_sheet", return_value="offline.xlsx"),
              patch("email_picks_gsheets.GregsCBBParser") as parser,
              patch("email_picks_gsheets.OddsFetcher") as fetcher,
              redirect_stdout(io.StringIO()) as log):
            parser.return_value.parse_all_sheets.return_value = [bad, good]
            fetcher.return_value.fetch_ncaab_odds_all_bookmakers.return_value = [book, good_book]
            report = get_picks_text("2026-12-19")
        totals = report.split("TOP 20 TOTAL GAPS", 1)[1].split("TOP 20 SPREAD GAPS", 1)[0]
        self.assertNotIn("VCU", totals)
        self.assertIn("Iowa", totals)
        self.assertIn("Greg's total flagged for review", report)
        self.assertIn("VCU @ Mississippi State • 2:01 PM CT", report)
        self.assertIn("Spread (VCU): Greg -4.5 | fanduel -6.5", report)
        self.assertIn("15.5", log.getvalue())
        self.assertNotIn("15.5", report)

    def test_logged_report_regressions(self):
        for day, favorite, underdog, events, expected in HISTORICAL:
            with self.subTest(day=day, favorite=favorite, underdog=underdog):
                books = [line(away, home, tip=tip) for away, home, tip in events]
                result = self.match(greg(favorite, underdog, datetime(2026, 12, day)), books)
                self.assertIs(result, books[expected] if expected >= 0 else None)


# Dec. 3–6, 2026 GitHub Actions logs: unrelated candidates retained as decoys.
HISTORICAL = [
    (6, "Indiana St", "South Indiana", [["Southern Indiana Screaming Eagles","Indiana St Sycamores","2026-12-06T18:00:00Z"]], 0),
    (6, "Brown", "Cen Connecticut", [["Brown Bears","Central Connecticut St Blue Devils","2026-12-06T20:30:00Z"]], 0),
    (5, "West Carolina", "Citadel", [["The Citadel Bulldogs","Western Carolina Catamounts","2026-12-05T18:00:00Z"]], 0),
    (5, "East Tennessee", "VMI", [["East Tennessee St Buccaneers","VMI Keydets","2026-12-05T18:00:00Z"]], 0),
    (5, "New Mexico", "New Mexico St", [["New Mexico St Aggies","New Mexico Lobos","2026-12-05T19:15:00Z"]], 0),
    (5, "Michgan St", "Drake", [["Drake Bulldogs","Michigan St Spartans","2026-12-05T19:30:00Z"]], 0),
    (5, "Cent Michigan", "Ohio", [["Louisville Cardinals","Michigan Wolverines","2026-12-05T17:00:00Z"],["Miami (OH) RedHawks","Buffalo Bulls","2026-12-05T22:00:00Z"],["Ohio Bobcats","Central Michigan Chippewas","2026-12-05T20:00:00Z"]], 2),
    (5, "South Alabama", "San Antonio", [["UTSA Roadrunners","South Alabama Jaguars","2026-12-05T20:00:00Z"]], 0),
    (5, "North Colorado", "East Washington", [["Washington Huskies","Utah Utes","2026-12-05T20:00:00Z"],["Eastern Washington Eagles","N Colorado Bears","2026-12-05T21:00:00Z"]], 1),
    (5, "So Dakota St", "Ab Christian", [["South Dakota St Jackrabbits","Abilene Christian Wildcats","2026-12-06T00:00:00Z"]], 0),
    (5, "CS Fullerton", "Long Beach St", [["Long Beach St 49ers","CSU Fullerton Titans","2026-12-06T00:00:00Z"]], 0),
    (5, "Montana St", "North Arizona", [["Arizona Wildcats","St. John's Red Storm","2026-12-05T17:00:00Z"],["Montana Grizzlies","Utah State Aggies","2026-12-05T23:30:00Z"],["Montana St Bobcats","Northern Arizona Lumberjacks","2026-12-06T01:00:00Z"]], 2),
    (5, "South Utah", "Weber St", [["Washington Huskies","Utah Utes","2026-12-05T20:00:00Z"],["Weber State Wildcats","Southern Utah Thunderbirds","2026-12-06T01:30:00Z"]], 1),
    (5, "Colorado St", "Colorado", [["Colorado St Rams","Colorado Buffaloes","2026-12-06T03:00:00Z"],["Eastern Washington Eagles","N Colorado Bears","2026-12-05T21:00:00Z"]], 0),
    (5, "SE Louisiana", "Incarante Word", [["Incarnate Word Cardinals","SE Louisiana Lions","2026-12-05T19:00:00Z"]], 0),
    (5, "No Carolian A&T", "MD East Shore", [["North Carolina A&T Aggies","Maryland-Eastern Shore Hawks","2026-12-05T19:00:00Z"]], 0),
    (5, "Boston U", "N Hampshire", [], -1),
    (5, "Charleston So", "S Carolina St", [["Charleston Southern Buccaneers","South Carolina St Bulldogs","2026-12-06T00:00:00Z"]], 0),
    (5, "Marshall", "Beth Cookman", [["Bethune-Cookman Wildcats","Marshall Thundering Herd","2026-12-06T00:00:00Z"]], 0),
    (4, "Loyola Mary", "Hawaii", [["Hawai'i Rainbow Warriors","Loyola Marymount Lions","2026-12-05T03:00:00Z"]], 0),
    (3, "UW Green Bay", "North Illinois", [["Northern Illinois Huskies","Green Bay Phoenix","2026-12-04T00:30:00Z"]], 0),
    (3, "Montana", "North Arizona", [["Montana Grizzlies","Northern Arizona Lumberjacks","2026-12-04T01:00:00Z"]], 0),
    (3, "North Colorado", "Idaho", [["Idaho State Bengals","Southern Utah Thunderbirds","2026-12-04T01:30:00Z"],["Idaho Vandals","N Colorado Bears","2026-12-04T01:00:00Z"]], 1),
    (3, "CS Fullerton", "Sacramento St", [["Sacramento St Hornets","CSU Fullerton Titans","2026-12-04T03:00:00Z"]], 0),
    (3, "Portland St", "East Washington", [["Eastern Washington Eagles","Portland St Vikings","2026-12-04T03:00:00Z"]], 0),
    (3, "North Florida", "South Daktoa", [["South Dakota Coyotes","North Florida Ospreys","2026-12-04T00:00:00Z"]], 0),
]


if __name__ == "__main__":
    unittest.main()
