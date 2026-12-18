import operator
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from .players import BASE_URL

HITTING = 'hitting'
PITCHING = 'pitching'

EXAMPLES = [
    'players who have hit at least 20 home runs in each of the past 5 seasons',
    'most stolen bases in 2024',
    'pitchers with an era under 3 and at least 200 strikeouts last season',
    'top 10 shortstops in ops since 2023',
    'yankees with 30+ homers and 100 rbi from 2019 to 2024',
]


@dataclass(frozen=True)
class Stat:
    group: str
    key: str
    label: str
    decimals: int | None = None  # Set for rate stats, which are recomputed from counting stats
    lower_is_better: bool = False

    @property
    def is_rate(self):
        return self.decimals is not None


STATS = {(stat.group, stat.key): stat for stat in [
    Stat(HITTING, 'gamesPlayed', 'G'), Stat(HITTING, 'atBats', 'AB'), Stat(HITTING, 'plateAppearances', 'PA'),
    Stat(HITTING, 'runs', 'R'), Stat(HITTING, 'hits', 'H'), Stat(HITTING, 'doubles', '2B'),
    Stat(HITTING, 'triples', '3B'), Stat(HITTING, 'homeRuns', 'HR'), Stat(HITTING, 'rbi', 'RBI'),
    Stat(HITTING, 'stolenBases', 'SB'), Stat(HITTING, 'caughtStealing', 'CS'), Stat(HITTING, 'baseOnBalls', 'BB'),
    Stat(HITTING, 'intentionalWalks', 'IBB'), Stat(HITTING, 'strikeOuts', 'SO'), Stat(HITTING, 'hitByPitch', 'HBP'),
    Stat(HITTING, 'totalBases', 'TB'), Stat(HITTING, 'groundIntoDoublePlay', 'GIDP'),
    Stat(HITTING, 'avg', 'AVG', 3), Stat(HITTING, 'obp', 'OBP', 3), Stat(HITTING, 'slg', 'SLG', 3),
    Stat(HITTING, 'ops', 'OPS', 3), Stat(HITTING, 'babip', 'BABIP', 3), Stat(HITTING, 'age', 'Age'),
    Stat(PITCHING, 'gamesPitched', 'G'), Stat(PITCHING, 'gamesStarted', 'GS'), Stat(PITCHING, 'wins', 'W'),
    Stat(PITCHING, 'losses', 'L'), Stat(PITCHING, 'saves', 'SV'), Stat(PITCHING, 'holds', 'HLD'),
    Stat(PITCHING, 'blownSaves', 'BS'), Stat(PITCHING, 'completeGames', 'CG'), Stat(PITCHING, 'shutouts', 'SHO'),
    Stat(PITCHING, 'inningsPitched', 'IP'), Stat(PITCHING, 'hits', 'H'), Stat(PITCHING, 'runs', 'R'),
    Stat(PITCHING, 'earnedRuns', 'ER'), Stat(PITCHING, 'homeRuns', 'HR'), Stat(PITCHING, 'baseOnBalls', 'BB'),
    Stat(PITCHING, 'intentionalWalks', 'IBB'), Stat(PITCHING, 'strikeOuts', 'SO'),
    Stat(PITCHING, 'hitBatsmen', 'HBP'), Stat(PITCHING, 'wildPitches', 'WP'),
    Stat(PITCHING, 'era', 'ERA', 2, True), Stat(PITCHING, 'whip', 'WHIP', 2, True),
    Stat(PITCHING, 'strikeoutsPer9Inn', 'K/9', 2), Stat(PITCHING, 'walksPer9Inn', 'BB/9', 2, True),
    Stat(PITCHING, 'homeRunsPer9', 'HR/9', 2, True), Stat(PITCHING, 'strikeoutWalkRatio', 'K/BB', 2),
    Stat(PITCHING, 'winPercentage', 'W%', 3), Stat(PITCHING, 'age', 'Age'),
]}

# Alias -> (hitting stat key, pitching stat key)
STAT_ALIASES = {}
for _aliases, _keys in [
    ('home runs|home run|homeruns|homers|homer|hr|hrs|dingers|dinger|taters|long balls', ('homeRuns', 'homeRuns')),
    ('home runs allowed|homers allowed', (None, 'homeRuns')),
    ('runs batted in|rbi|rbis', ('rbi', None)),
    ('runs|runs scored', ('runs', 'runs')),
    ('earned runs', (None, 'earnedRuns')),
    ('hits', ('hits', 'hits')),
    ('hits allowed', (None, 'hits')),
    ('doubles|2b', ('doubles', None)),
    ('triples|3b', ('triples', None)),
    ('stolen bases|stolen base|steals|sb|swipes|bags', ('stolenBases', None)),
    ('caught stealing', ('caughtStealing', None)),
    ('walks|walk|bb|base on balls', ('baseOnBalls', 'baseOnBalls')),
    ('intentional walks|ibb', ('intentionalWalks', 'intentionalWalks')),
    ('strikeouts|strikeout|ks|k|punchouts|strike outs', ('strikeOuts', 'strikeOuts')),
    ('hit by pitch|hbp', ('hitByPitch', 'hitBatsmen')),
    ('total bases|tb', ('totalBases', None)),
    ('plate appearances|pa', ('plateAppearances', None)),
    ('at bats|ab', ('atBats', None)),
    ('grounded into double plays|gidp', ('groundIntoDoublePlay', None)),
    ('games|games played|appearances', ('gamesPlayed', 'gamesPitched')),
    ('batting average|average|avg|ba|hit|hitting|batted|batting', ('avg', None)),
    ('on base percentage|obp', ('obp', None)),
    ('slugging percentage|slugging|slg', ('slg', None)),
    ('ops|on base plus slugging', ('ops', None)),
    ('babip', ('babip', None)),
    ('wins|win|victories', (None, 'wins')),
    ('losses|loss', (None, 'losses')),
    ('saves|save|sv', (None, 'saves')),
    ('holds|hld', (None, 'holds')),
    ('blown saves', (None, 'blownSaves')),
    ('complete games|cg', (None, 'completeGames')),
    ('shutouts|sho', (None, 'shutouts')),
    ('starts|games started|gs', (None, 'gamesStarted')),
    ('innings pitched|innings|inning|ip', (None, 'inningsPitched')),
    ('era|earned run average', (None, 'era')),
    ('whip', (None, 'whip')),
    ('strikeouts per nine|strikeouts per 9|k/9|k per 9|k9', (None, 'strikeoutsPer9Inn')),
    ('walks per nine|walks per 9|bb/9', (None, 'walksPer9Inn')),
    ('home runs per nine|home runs per 9|hr/9', (None, 'homeRunsPer9')),
    ('strikeout to walk ratio|k/bb', (None, 'strikeoutWalkRatio')),
    ('win percentage|winning percentage', (None, 'winPercentage')),
    ('wild pitches|wp', (None, 'wildPitches')),
    ('age|years old|year old', ('age', 'age')),
]:
    for _alias in _aliases.split('|'):
        STAT_ALIASES[_alias] = _keys


def _phrase_pattern(phrases):
    # Longest first so "home runs allowed" wins over "home runs", which wins over "runs"
    return '|'.join(re.escape(p).replace(r'\ ', r'\s+') for p in sorted(phrases, key=len, reverse=True))


STAT_RE = re.compile(rf'(?<![\w./])({_phrase_pattern(STAT_ALIASES)})(?![\w/])')
NUMBER_RE = re.compile(r'(?<![\w./])(\d+(?:\.\d+)?|\.\d+)(?!\w|\.\d)')

COMPARATORS_BEFORE = [
    ('>=', 'at least|a minimum of|minimum of|minimum|min|no fewer than|no less than|not less than'),
    ('<=', 'at most|no more than|a maximum of|maximum of|maximum|max|not more than'),
    ('>', 'more than|over|above|greater than|higher than|exceeding|older than'),
    ('<', 'fewer than|less than|under|below|lower than|younger than'),
    ('==', 'exactly'),
]
COMPARATORS_AFTER = [
    ('best', 'or better'),
    ('>=', r'\+|or more|or higher|or greater|or above|or over|or older|plus'),
    ('<=', 'or fewer|or less|or lower|or under|or below|or younger'),
]
OPERATORS = {'>=': operator.ge, '>': operator.gt, '<=': operator.le, '<': operator.lt, '==': operator.eq}

NUMBER_WORDS = {
    'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
    'eleven': 11, 'twelve': 12, 'fifteen': 15, 'twenty': 20, 'thirty': 30, 'forty': 40, 'fifty': 50, 'sixty': 60,
}

POSITIONS = {
    r'catchers?': {'C'}, r'first basem[ae]n': {'1B'}, r'second basem[ae]n': {'2B'}, r'third basem[ae]n': {'3B'},
    r'shortstops?': {'SS'}, r'left fielders?': {'LF'}, r'center fielders?': {'CF'}, r'right fielders?': {'RF'},
    r'outfielders?': {'LF', 'CF', 'RF', 'OF'}, r'infielders?': {'1B', '2B', '3B', 'SS'},
    r'designated hitters?|dhs?': {'DH'},
}
STARTER_RE = r'\b(?:starting pitchers?|starters?)\b'
RELIEVER_RE = r'\b(?:relief pitchers?|relievers?|closers?|bullpen arms?)\b'
PITCHER_RE = r'\b(?:pitchers?|starters?|relievers?|closers?|bullpen|pitched|allowed|gave up|surrendered)\b'
HITTER_RE = r'\b(?:hitters?|batters?|position players?|sluggers?)\b|' + '|'.join(rf'\b(?:{p})\b' for p in POSITIONS)

DEFAULT_COLUMNS = {
    HITTING: ['gamesPlayed', 'homeRuns', 'rbi', 'stolenBases', 'avg', 'ops'],
    PITCHING: ['gamesPitched', 'inningsPitched', 'wins', 'saves', 'strikeOuts', 'era', 'whip'],
}
DEFAULT_LIMIT = 25
LEADERBOARD_LIMIT = 10


@dataclass
class Condition:
    stat: Stat
    op: str
    value: float


@dataclass
class Query:
    group: str
    seasons: list
    conditions: list = field(default_factory=list)
    mode: str = 'total'  # total: combined across seasons, each: every season, any: at least one season
    sort_stat: Stat | None = None
    descending: bool = True
    limit: int | None = DEFAULT_LIMIT
    teams: list = field(default_factory=list)
    league: str | None = None
    positions: set = field(default_factory=set)
    role: str | None = None  # 'starter' or 'reliever'

    @property
    def qualified_only(self):
        # Rate stat leaderboards are meaningless without a playing time minimum, so use the API's qualifiers
        return any(stat.is_rate for stat in [c.stat for c in self.conditions] + [self.sort_stat] if stat)


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def _ops(t):
    obp, slg = DERIVED[(HITTING, 'obp')](t), DERIVED[(HITTING, 'slg')](t)
    return None if obp is None or slg is None else obp + slg


DERIVED = {
    (HITTING, 'avg'): lambda t: _ratio(t['hits'], t['atBats']),
    (HITTING, 'obp'): lambda t: _ratio(t['hits'] + t['baseOnBalls'] + t['hitByPitch'],
                                       t['atBats'] + t['baseOnBalls'] + t['hitByPitch'] + t['sacFlies']),
    (HITTING, 'slg'): lambda t: _ratio(t['totalBases'], t['atBats']),
    (HITTING, 'ops'): _ops,
    (HITTING, 'babip'): lambda t: _ratio(t['hits'] - t['homeRuns'],
                                         t['atBats'] - t['strikeOuts'] - t['homeRuns'] + t['sacFlies']),
    (PITCHING, 'inningsPitched'): lambda t: t['outs'] / 3,
    (PITCHING, 'era'): lambda t: _ratio(27 * t['earnedRuns'], t['outs']),
    (PITCHING, 'whip'): lambda t: _ratio(3 * (t['baseOnBalls'] + t['hits']), t['outs']),
    (PITCHING, 'strikeoutsPer9Inn'): lambda t: _ratio(27 * t['strikeOuts'], t['outs']),
    (PITCHING, 'walksPer9Inn'): lambda t: _ratio(27 * t['baseOnBalls'], t['outs']),
    (PITCHING, 'homeRunsPer9'): lambda t: _ratio(27 * t['homeRuns'], t['outs']),
    (PITCHING, 'strikeoutWalkRatio'): lambda t: _ratio(t['strikeOuts'], t['baseOnBalls']),
    (PITCHING, 'winPercentage'): lambda t: _ratio(t['wins'], t['wins'] + t['losses']),
}


def stat_value(stat, totals):
    derived = DERIVED.get((stat.group, stat.key))
    return derived(totals) if derived else totals.get(stat.key)


def format_value(stat, value):
    if value is None:
        return '-'
    if stat.key == 'inningsPitched':
        outs = round(value * 3)
        return f'{outs // 3}.{outs % 3}'
    if stat.is_rate:
        text = f'{value:.{stat.decimals}f}'
        return text[1:] if text.startswith('0.') else text
    return str(int(value)) if value == int(value) else str(value)


def _blank(text, match):
    # Replace a parsed phrase with spaces so later steps skip it but positions stay the same
    return text[:match.start()] + ' ' * (match.end() - match.start()) + text[match.end():]


def normalize_query(text):
    text = text.lower().replace('’', "'")
    text = re.sub(r'(?<=[a-z])-(?=[a-z])', ' ', text)  # on-base -> on base
    text = re.sub(r'(?<=\d),(?=\d{3})', '', text)  # 3,000 -> 3000
    return re.sub(rf'\b({"|".join(NUMBER_WORDS)})\b', lambda m: str(NUMBER_WORDS[m[1]]), text)


def parse_mode(text):
    each = re.search(r'\b(?:each|every|consecutive|straight)\b|\ball\b(?=\s+(?:of\s+)?(?:the\s+|those\s+)?'
                     r'(?:(?:past|last|previous)\s+)?(?:\d+\s+)?(?:seasons|years))', text)
    if each:
        return 'each', _blank(text, each)
    any_season = re.search(r'\b(?:any|at least once|(?:in\s+)?(?:a|1)\s+(?:single\s+)?season)\b', text)
    if any_season:
        return 'any', _blank(text, any_season)
    total = re.search(r'\b(?:combined|in total|total(?!\s+bases)|altogether|cumulative)\b', text)
    if total:
        return 'total', _blank(text, total)
    return None, text


def parse_seasons(text, current):
    prefix = r'(?:\b(?:in|over|during|across|for|of|from)\s+)?(?:the\s+)?'
    ranges = [
        (r'\b(?:from|between)\s+(\d{4})\s+(?:to|and|through|thru|until)\s+(\d{4})\b',
         lambda m: (int(m[1]), int(m[2]))),
        (prefix + r'\b(\d{4})\s*-\s*(\d{4})\b', lambda m: (int(m[1]), int(m[2]))),
        (r'\bsince\s+(\d{4})\b', lambda m: (int(m[1]), current)),
        (prefix + r'\b(?:past|last|previous)\s+(\d+)\s+(?:full\s+)?(?:seasons|years)\b',
         lambda m: (current - int(m[1]) + 1, current)),
        (prefix + r'\b(?:last|previous)\s+(?:season|year)\b', lambda m: (current - 1, current - 1)),
        (prefix + r'\b(?:this|current)\s+(?:season|year)\b', lambda m: (current, current)),
    ]
    seasons = set()
    for pattern, bounds in ranges:
        for match in re.finditer(pattern, text):
            start, end = bounds(match)
            seasons.update(range(start, min(end, current) + 1))
            text = _blank(text, match)

    # A bare year counts as a season unless it is a stat total, e.g. "2000 hits"
    for match in re.finditer(r'(\b(?:in|during|for)\s+)?(?:the\s+)?\b(18[7-9]\d|19\d\d|20\d\d)\b(\s+season)?', text):
        if int(match[2]) > current:
            continue
        stat_follows = re.match(rf'\s*(?:\+|or more|plus)?\s*{STAT_RE.pattern}', text[match.end():])
        if match[1] or match[3] or not stat_follows:
            seasons.add(int(match[2]))
            text = _blank(text, match)

    if 'career' in text:
        raise ValueError('Career totals are not supported yet. Try a range instead, e.g. "since 2010".')
    return sorted(seasons) or [current], text


def parse_group(text):
    if re.search(PITCHER_RE, text):
        return PITCHING
    if re.search(HITTER_RE, text):
        return HITTING
    if any(STAT_ALIASES[_alias_key(m[1])][0] is None for m in STAT_RE.finditer(text)):
        return PITCHING
    return HITTING


def parse_teams(text, teams):
    names = {}
    for team in teams:
        for name in {team['name'], team.get('teamName', '')}:
            if name:
                names[name.lower()] = team
        if 'Athletics' in team['name']:
            names["a's"] = team
    found = []
    for name in sorted(names, key=len, reverse=True):
        match = re.search(rf"(?<![\w']){re.escape(name)}(?![\w'])", text)
        if match:
            if names[name] not in found:
                found.append(names[name])
            text = _blank(text, match)
    return found, text


def parse_filters(query, text, teams):
    query.teams, text = parse_teams(text, teams)

    for pattern, league in [(r'\b(?:american league|al)\b', 'AL'), (r'\b(?:national league|nl)\b', 'NL')]:
        match = re.search(pattern, text)
        if match:
            query.league = league
            text = _blank(text, match)

    if query.group == HITTING:
        for pattern, positions in POSITIONS.items():
            match = re.search(rf'\b(?:{pattern})\b', text)
            if match:
                query.positions |= positions
                text = _blank(text, match)
    else:
        for pattern, role in [(STARTER_RE, 'starter'), (RELIEVER_RE, 'reliever')]:
            match = re.search(pattern, text)
            if match:
                query.role = role
                text = _blank(text, match)
    return text


def _alias_key(alias):
    return ' '.join(alias.split())


def resolve_stat(alias, group):
    key = STAT_ALIASES[_alias_key(alias)][0 if group == HITTING else 1]
    if key is None:
        raise ValueError(f'"{_alias_key(alias)}" is not a {group} stat.')
    return STATS[(group, key)]


def parse_sort(query, text, stat_matches):
    match = re.search(r'\b(?:top(?:\s+(\d+))?|most|highest|best|leaders?|led|leading|fewest|lowest|(?<!at )least|worst|'
                      r'youngest|oldest)\b', text)
    if not match:
        return text
    word = match[0].split()[0]
    query.limit = int(match[1]) if match[1] else LEADERBOARD_LIMIT

    if word in ('youngest', 'oldest'):
        query.sort_stat = STATS[(query.group, 'age')]
        query.descending = word == 'oldest'
        return _blank(text, match)

    # The stat usually follows ("most home runs", "top 10 in ops"), but "home run leaders" puts it first
    after = [m for m in stat_matches if m.start() >= match.end()
             and len(text[match.end():m.start()].split()) <= 3 and not re.search(r'\d', text[match.end():m.start()])]
    before = [m for m in stat_matches if m.end() <= match.start() and word in ('leader', 'leaders', 'leading')
              and len(text[m.end():match.start()].split()) <= 1]
    stat_match = (after or before[-1:] or [None])[0]
    if stat_match:
        query.sort_stat = resolve_stat(stat_match[1], query.group)

    if word in ('fewest', 'lowest', 'least'):
        query.descending = False
    elif word == 'worst':
        query.descending = bool(query.sort_stat and query.sort_stat.lower_is_better)
    elif word in ('top', 'best', 'leader', 'leaders', 'led', 'leading'):
        query.descending = not (query.sort_stat and query.sort_stat.lower_is_better)
    return _blank(text, match)


def _comparator(text, comparators, anchor):
    for op, phrases in comparators:
        if re.search(anchor.format(phrases), text):
            return op
    return None


def parse_conditions(query, text, stat_matches):
    for number in NUMBER_RE.finditer(text):
        if any(m.start() <= number.start() < m.end() for m in stat_matches):
            continue  # The 9 in "k/9"
        before, after = text[:number.start()], text[number.end():]
        op = _comparator(after, COMPARATORS_AFTER, r'^\s*(?:{})(?!\w)')
        after_cmp = re.match(r'^\s*(?:' + '|'.join(p for _, p in COMPARATORS_AFTER) + r')(?!\w)', after)
        stat_start = number.end() + (after_cmp.end() if after_cmp else 0)

        # "20 home runs" / "20 or more home runs" / ".300 batting average"
        stat_match = next((m for m in stat_matches if m.start() >= stat_start and
                           re.fullmatch(r'\s*(?:[a-z]+\s+){0,2}?', text[stat_start:m.start()])), None)
        if stat_match:
            op = op or _comparator(before, COMPARATORS_BEFORE, r'(?<!\w)(?:{})\s+(?:an?\s+)?$')
        else:
            # "an era under 3" / "ops above .900"
            stat_match = next((m for m in reversed(stat_matches) if m.end() <= number.start()), None)
            gap = text[stat_match.end():number.start()] if stat_match else ''
            if stat_match and (len(gap.split()) > 3 or re.search(r'\d', gap)):
                stat_match = None
            op = op or _comparator(gap if stat_match else before, COMPARATORS_BEFORE,
                                   r'(?<!\w)(?:{})\s+(?:an?\s+)?$' if not stat_match else r'(?<!\w)(?:{})(?!\w)')

        if stat_match:
            stat = resolve_stat(stat_match[1], query.group)
        elif re.search(r'(?:younger|older) than\s+$', before) or re.match(r'\s*or (?:younger|older)\b', after):
            stat = STATS[(query.group, 'age')]
        else:
            continue

        if op == 'best':
            op = '<=' if stat.lower_is_better else '>='
        elif op is None:
            op = '==' if stat.key == 'age' else '<=' if stat.lower_is_better else '>='
        query.conditions.append(Condition(stat, op, float(number[1])))


def parse_query(text, current_season, teams=()):
    text = normalize_query(text)
    mode, text = parse_mode(text)
    seasons, text = parse_seasons(text, current_season)
    query = Query(group=parse_group(text), seasons=seasons)
    text = parse_filters(query, text, teams)

    stat_matches = list(STAT_RE.finditer(text))
    text = parse_sort(query, text, stat_matches)
    parse_conditions(query, text, stat_matches)

    # "20 home runs in the past 5 seasons" means 20 in every season; a plain leaderboard combines the seasons
    query.mode = mode or ('each' if query.conditions else 'total')

    if re.search(r'\ball\b', text):
        query.limit = None
    if not query.conditions and not query.sort_stat:
        raise ValueError("Couldn't find a stat to search on.")
    if not query.sort_stat:
        # "players under 25 with 30 home runs" should rank by home runs, not age
        first = next((c for c in query.conditions if c.stat.key != 'age'), query.conditions[0])
        query.sort_stat = first.stat
        query.descending = first.op not in ('<', '<=')
    return query


def describe(query):
    parts = [query.group.capitalize()]
    if query.role:
        parts.append(f'{query.role}s')
    if query.positions:
        parts.append('/'.join(sorted(query.positions)))
    if query.teams:
        parts.append(' or '.join(team['name'] for team in query.teams))
    if query.league:
        parts.append(query.league)
    parts += [f'{c.stat.label} {c.op} {format_value(c.stat, c.value)}' for c in query.conditions]

    seasons = query.seasons
    span = str(seasons[0]) if len(seasons) == 1 else f'{seasons[0]}-{seasons[-1]}'
    if len(seasons) > 1:
        span += {'total': ' combined', 'each': ' (every season)', 'any': ' (at least one season)'}[query.mode]
    parts.append(span)
    if query.qualified_only:
        parts.append('qualified players')
    direction = 'highest' if query.descending else 'lowest'
    parts.append(f'sorted by {direction} {query.sort_stat.label}')
    return ' | '.join(parts)


def get_teams():
    response = requests.get(f'{BASE_URL}/teams?sportId=1')
    response.raise_for_status()
    return response.json().get('teams', [])


def get_season_splits(group, season, qualified_only):
    pool = 'QUALIFIED' if qualified_only else 'ALL'
    response = requests.get(f'{BASE_URL}/stats?stats=season&group={group}&season={season}'
                            f'&playerPool={pool}&limit=5000')
    response.raise_for_status()
    stats = response.json().get('stats', [])
    return stats[0].get('splits', []) if stats else []


def combine(splits):
    totals = Counter()
    for split in splits:
        totals.update({key: value for key, value in split['stat'].items()
                       if isinstance(value, int) and key != 'age'})
    totals['age'] = splits[-1]['stat'].get('age')
    return totals


def meets_conditions(query, totals):
    for condition in query.conditions:
        value = stat_value(condition.stat, totals)
        if value is None:
            return False
        if condition.stat.is_rate:
            value = round(value, condition.stat.decimals)  # Compare what is displayed, so .2996 counts as .300
        if not OPERATORS[condition.op](value, condition.value):
            return False
    return True


def matches_filters(query, split, totals):
    if query.teams and split.get('team', {}).get('id') not in {team['id'] for team in query.teams}:
        return False
    if query.league and split.get('league', {}).get('name') != query.league:
        return False
    if query.positions and split.get('position', {}).get('abbreviation') not in query.positions:
        return False
    if query.role:
        is_starter = totals['gamesStarted'] * 2 >= totals['gamesPitched']
        return is_starter == (query.role == 'starter')
    return True


def find_matches(query):
    splits_by_player = {}
    for season in query.seasons:
        for split in get_season_splits(query.group, season, query.qualified_only):
            if matches_filters(query, split, combine([split])):
                splits_by_player.setdefault(split['player']['id'], []).append(split)

    results = []
    for splits in splits_by_player.values():
        if query.mode == 'each':
            if len(splits) < len(query.seasons) or not all(meets_conditions(query, combine([s])) for s in splits):
                continue
        elif query.mode == 'any':
            splits = [split for split in splits if meets_conditions(query, combine([split]))]
            if not splits:
                continue
        elif not meets_conditions(query, combine(splits)):
            continue
        results.append((splits, combine(splits)))

    def sort_key(result):
        splits, totals = result
        value = stat_value(query.sort_stat, totals)
        rank = (value is None, 0 if value is None else -value if query.descending else value)
        return (-len(splits), *rank) if query.mode == 'any' else rank

    return sorted(results, key=sort_key)


def print_table(headers, rows):
    widths = [max(len(str(cell)) for cell in column) for column in zip(headers, *rows)]

    def line(cells):
        return ' | '.join(str(cell).ljust(width) if i == 1 else str(cell).rjust(width)
                          for i, (cell, width) in enumerate(zip(cells, widths)))

    print(line(headers))
    print('-+-'.join('-' * width for width in widths))
    for row in rows:
        print(line(row))


def print_results(query, results, teams):
    abbreviations = {team['id']: team.get('abbreviation', team['name']) for team in teams}
    columns = []
    for stat in [c.stat for c in query.conditions] + [query.sort_stat] + \
            [STATS[(query.group, key)] for key in DEFAULT_COLUMNS[query.group]]:
        if stat not in columns:
            columns.append(stat)

    multi_season = len(query.seasons) > 1
    headers = ['#', 'Player', 'Team', 'Pos'] + (['Seasons'] if multi_season else []) + [s.label for s in columns]
    rows = []
    for rank, (splits, totals) in enumerate(results[:query.limit], start=1):
        latest = splits[-1]
        team = latest.get('team', {})
        rows.append([rank, latest['player']['fullName'], abbreviations.get(team.get('id'), team.get('name', '-')),
                     latest.get('position', {}).get('abbreviation', '-')]
                    + ([len(splits)] if multi_season else [])
                    + [format_value(stat, stat_value(stat, totals)) for stat in columns])
    print_table(headers, rows)

    if query.limit is not None and len(results) > query.limit:
        print(f'\n...and {len(results) - query.limit} more. Add "all" or "top N" to see more.')


def advanced_search(text):
    season = datetime.now(ZoneInfo('America/New_York')).year
    try:
        teams = get_teams()
        query = parse_query(text, season, teams)
        print(f'Searching: {describe(query)}\n')
        results = find_matches(query)
    except ValueError as e:
        print(f'{e}\nTry something like:')
        for example in EXAMPLES:
            print(f'  base search "{example}"')
        return
    except requests.RequestException as e:
        print(f'Error retrieving stats: {e}')
        return

    if not results:
        print('No players matched that search.')
        return
    print_results(query, results, teams)
