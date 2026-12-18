import pytest
import requests

from baseballcommand.commands import search

CURRENT = 2026
YANKEES = {'id': 147, 'name': 'New York Yankees', 'teamName': 'Yankees', 'abbreviation': 'NYY'}
RED_SOX = {'id': 111, 'name': 'Boston Red Sox', 'teamName': 'Red Sox', 'abbreviation': 'BOS'}
TEAMS = [YANKEES, RED_SOX]


def parse(text):
    return search.parse_query(text, CURRENT, TEAMS)


def conditions(query):
    return [(c.stat.key, c.op, c.value) for c in query.conditions]


def hitter(player_id, name, season, team=YANKEES, position='RF', age=30, **stat):
    stat = {'atBats': 500, 'hits': 140, 'baseOnBalls': 50, 'hitByPitch': 5, 'sacFlies': 5, 'totalBases': 250,
            'homeRuns': 25, 'strikeOuts': 120, 'age': age, **stat}
    return {'season': str(season), 'stat': stat, 'player': {'id': player_id, 'fullName': name},
            'team': {'id': team['id'], 'name': team['name']}, 'league': {'name': 'AL'},
            'position': {'abbreviation': position}}


def pitcher(player_id, name, season, **stat):
    stat = {'outs': 540, 'earnedRuns': 60, 'hits': 150, 'baseOnBalls': 50, 'strikeOuts': 200, 'gamesPitched': 30,
            'gamesStarted': 30, 'age': 28, **stat}
    return {'season': str(season), 'stat': stat, 'player': {'id': player_id, 'fullName': name},
            'team': {'id': RED_SOX['id'], 'name': RED_SOX['name']}, 'league': {'name': 'AL'},
            'position': {'abbreviation': 'P'}}


@pytest.mark.parametrize('text, expected', [
    ('players who have hit at least 20 home runs', [('homeRuns', '>=', 20)]),
    ('30+ homers and 20 or more steals', [('homeRuns', '>=', 30), ('stolenBases', '>=', 20)]),
    ('more than 100 rbi', [('rbi', '>', 100)]),
    ('hit .300', [('avg', '>=', 0.3)]),
    ('an ops above .900', [('ops', '>', 0.9)]),
    ('fewer than twenty home runs', [('homeRuns', '<', 20)]),
    ('exactly 40 doubles', [('doubles', '==', 40)]),
    ('players under 25 years old with 30 home runs', [('age', '<', 25), ('homeRuns', '>=', 30)]),
    ('hitters younger than 23', [('age', '<', 23)]),
    ('2000 hits', [('hits', '>=', 2000)]),
])
def test_parse_hitting_conditions(text, expected):
    query = parse(text)
    assert query.group == 'hitting'
    assert conditions(query) == expected


@pytest.mark.parametrize('text, expected', [
    ('pitchers with an era under 3 and at least 200 strikeouts', [('era', '<', 3), ('strikeOuts', '>=', 200)]),
    ('a whip of 1.00 or better', [('whip', '<=', 1)]),
    ('era of 2.5', [('era', '<=', 2.5)]),
    ('at least 10 k/9', [('strikeoutsPer9Inn', '>=', 10)]),
    ('40 saves', [('saves', '>=', 40)]),
    ('pitchers who allowed 30 home runs', [('homeRuns', '>=', 30)]),
    ('180 innings', [('inningsPitched', '>=', 180)]),
])
def test_parse_pitching_conditions(text, expected):
    query = parse(text)
    assert query.group == 'pitching'
    assert conditions(query) == expected


@pytest.mark.parametrize('text, seasons', [
    ('20 home runs', [2026]),
    ('20 home runs in 2023', [2023]),
    ('20 home runs during the 2019 season', [2019]),
    ('20 home runs last season', [2025]),
    ('20 home runs this year', [2026]),
    ('20 home runs in the past 5 seasons', [2022, 2023, 2024, 2025, 2026]),
    ('20 home runs over the last three years', [2024, 2025, 2026]),
    ('20 home runs since 2024', [2024, 2025, 2026]),
    ('20 home runs from 2019 to 2021', [2019, 2020, 2021]),
    ('20 home runs between 2019 and 2020', [2019, 2020]),
    ('20 home runs 2015-2017', [2015, 2016, 2017]),
])
def test_parse_seasons(text, seasons):
    query = parse(text)
    assert query.seasons == seasons
    assert conditions(query) == [('homeRuns', '>=', 20)]


@pytest.mark.parametrize('text, mode', [
    ('20 home runs in the past 5 seasons', 'each'),
    ('20 home runs combined in the past 5 seasons', 'total'),
    ('at least 100 home runs in total since 2020', 'total'),
    ('200 total bases since 2024', 'each'),
    ('most home runs in the past 5 seasons', 'total'),
    ('20 home runs in each of the past 5 seasons', 'each'),
    ('20 home runs every season since 2020', 'each'),
    ('20 home runs in all of the last 3 seasons', 'each'),
    ('40 home runs in a season since 2015', 'any'),
    ('40 home runs at least once since 2015', 'any'),
])
def test_parse_mode(text, mode):
    assert parse(text).mode == mode


@pytest.mark.parametrize('text, stat, descending, limit', [
    ('most stolen bases in 2024', 'stolenBases', True, 10),
    ('top 5 in ops', 'ops', True, 5),
    ('lowest era', 'era', False, 10),
    ('best era', 'era', False, 10),
    ('worst era', 'era', True, 10),
    ('fewest strikeouts', 'strikeOuts', False, 10),
    ('home run leaders', 'homeRuns', True, 10),
    ('who led the league in steals', 'stolenBases', True, 10),
    ('youngest players with 20 home runs', 'age', False, 10),
    ('at least 20 home runs', 'homeRuns', True, 25),
    ('era under 3', 'era', False, 25),
    ('all players with 40 home runs', 'homeRuns', True, None),
])
def test_parse_sort(text, stat, descending, limit):
    query = parse(text)
    assert (query.sort_stat.key, query.descending, query.limit) == (stat, descending, limit)


def test_parse_top_n_is_not_a_condition():
    query = parse('top 10 shortstops in ops since 2023')
    assert query.conditions == []
    assert query.positions == {'SS'}
    assert query.seasons == [2023, 2024, 2025, 2026]


def test_parse_filters():
    query = parse('yankees or red sox in the american league with 30 home runs')
    assert query.teams == [YANKEES, RED_SOX]
    assert query.league == 'AL'

    assert parse('outfielders with 20 steals').positions == {'LF', 'CF', 'RF', 'OF'}
    assert parse('relievers with 30 saves').role == 'reliever'
    assert parse('starting pitchers with 15 wins').role == 'starter'


def test_parse_rate_stats_use_qualified_players():
    assert parse('ops above .900').qualified_only
    assert not parse('30 home runs').qualified_only


@pytest.mark.parametrize('text, message', [
    ('who is the best', "Couldn't find a stat"),
    ('pitchers with 30 rbi', 'not a pitching stat'),
    ('career home runs', 'Career totals are not supported'),
])
def test_parse_errors(text, message):
    with pytest.raises(ValueError, match=message):
        parse(text)


def test_derived_stats_are_recomputed_from_totals():
    totals = search.combine([hitter(1, 'A', 2025, atBats=400, hits=120), hitter(1, 'A', 2026, atBats=600, hits=150)])
    assert search.format_value(search.STATS[('hitting', 'avg')], search.stat_value(
        search.STATS[('hitting', 'avg')], totals)) == '.270'

    ip = search.STATS[('pitching', 'inningsPitched')]
    era = search.STATS[('pitching', 'era')]
    totals = search.combine([pitcher(1, 'P', 2026, outs=562, earnedRuns=50)])
    assert search.format_value(ip, search.stat_value(ip, totals)) == '187.1'
    assert search.format_value(era, search.stat_value(era, totals)) == '2.40'


@pytest.fixture
def fake_api(monkeypatch):
    # Serves season stats keyed by (group, season) without hitting the MLB API
    data = {}
    requested_urls = []

    def fake_get(url):
        requested_urls.append(url)
        if '/teams' in url:
            return FakeResponse({'teams': TEAMS})
        group = 'pitching' if 'group=pitching' in url else 'hitting'
        season = int(url.split('season=')[1].split('&')[0])
        return FakeResponse({'stats': [{'splits': data.get((group, season), [])}]})

    monkeypatch.setattr(search.requests, 'get', fake_get)
    return data, requested_urls


class FakeResponse:
    def __init__(self, data, status_code=200):
        self.data = data
        self.status_code = status_code

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status_code != 200:
            raise requests.HTTPError(f'{self.status_code} Error')


def names(results):
    return [splits[-1]['player']['fullName'] for splits, _ in results]


def test_find_matches_modes(fake_api):
    data, _ = fake_api
    data[('hitting', 2025)] = [hitter(1, 'Steady', 2025, homeRuns=22), hitter(2, 'Streaky', 2025, homeRuns=45),
                               hitter(3, 'Low', 2025, homeRuns=5)]
    data[('hitting', 2026)] = [hitter(1, 'Steady', 2026, homeRuns=21), hitter(2, 'Streaky', 2026, homeRuns=10),
                               hitter(3, 'Low', 2026, homeRuns=6)]

    assert names(search.find_matches(parse('20 home runs in the past 2 seasons'))) == ['Steady']
    assert names(search.find_matches(parse('20 home runs combined in the past 2 seasons'))) == ['Streaky', 'Steady']
    assert names(search.find_matches(parse('20 home runs in each of the past 2 seasons'))) == ['Steady']
    assert names(search.find_matches(parse('40 home runs in a season since 2025'))) == ['Streaky']


def test_find_matches_each_requires_every_season(fake_api):
    data, _ = fake_api
    data[('hitting', 2025)] = [hitter(1, 'Rookie', 2025, homeRuns=30)]
    data[('hitting', 2026)] = [hitter(1, 'Rookie', 2026, homeRuns=30), hitter(2, 'Vet', 2026, homeRuns=30)]
    data[('hitting', 2024)] = [hitter(2, 'Vet', 2024, homeRuns=30)]

    assert names(search.find_matches(parse('20 home runs every season since 2025'))) == ['Rookie']


def test_find_matches_filters(fake_api):
    data, _ = fake_api
    data[('hitting', 2026)] = [hitter(1, 'Yank', 2026), hitter(2, 'Sock', 2026, team=RED_SOX),
                               hitter(3, 'Catcher', 2026, position='C')]

    assert names(search.find_matches(parse('red sox with 20 home runs'))) == ['Sock']
    assert names(search.find_matches(parse('catchers with 20 home runs'))) == ['Catcher']


def test_find_matches_role(fake_api):
    data, _ = fake_api
    data[('pitching', 2026)] = [pitcher(1, 'Starter', 2026),
                                pitcher(2, 'Closer', 2026, gamesPitched=65, gamesStarted=0, outs=195)]

    assert names(search.find_matches(parse('relievers with 50 strikeouts'))) == ['Closer']
    assert names(search.find_matches(parse('starters with 50 strikeouts'))) == ['Starter']


def test_find_matches_requests_qualified_pool_for_rate_stats(fake_api):
    _, urls = fake_api
    search.find_matches(parse('pitchers with an era under 3'))
    assert 'playerPool=QUALIFIED' in urls[-1]
    search.find_matches(parse('pitchers with 10 wins'))
    assert 'playerPool=ALL' in urls[-1]


def test_advanced_search_prints_table(fake_api, monkeypatch, capsys):
    data, _ = fake_api
    monkeypatch.setattr(search, 'datetime', type('FakeDatetime', (), {'now': staticmethod(
        lambda tz: type('Now', (), {'year': CURRENT})())}))
    data[('hitting', 2026)] = [hitter(1, 'Aaron Judge', 2026, homeRuns=53), hitter(2, 'Nobody', 2026, homeRuns=3)]

    search.advanced_search('players with at least 20 home runs')

    out = capsys.readouterr().out
    assert 'Searching: Hitting | HR >= 20 | 2026 | sorted by highest HR' in out
    assert 'Aaron Judge' in out
    assert 'NYY' in out
    assert '53' in out
    assert 'Nobody' not in out


def test_advanced_search_reports_unparseable_query(fake_api, capsys):
    search.advanced_search('who is the best')
    out = capsys.readouterr().out
    assert "Couldn't find a stat" in out
    assert 'base search' in out


def test_advanced_search_no_results(fake_api, capsys):
    search.advanced_search('players with 100 home runs')
    assert 'No players matched' in capsys.readouterr().out


def test_advanced_search_api_error(monkeypatch, capsys):
    monkeypatch.setattr(search.requests, 'get', lambda url: FakeResponse({}, status_code=500))
    search.advanced_search('most home runs')
    assert 'Error retrieving stats' in capsys.readouterr().out
