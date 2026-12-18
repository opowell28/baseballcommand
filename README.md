# BaseballCommand
## Installation
`pip install baseballcommand`

## Usage
- `base schedule`: today's games
- `base leagues`: MLB leagues
- `base player <first> <last>`: a player's stats for the current season
- `base search <question>`: search stats in plain English. Examples:
  - `base search "players who have hit at least 20 home runs in each of the past 5 seasons"`
  - `base search "most stolen bases in 2024"`
  - `base search "pitchers with an era under 3 and at least 200 strikeouts last season"`
  - `base search "top 10 shortstops in ops since 2023"`
  - `base search "relievers with 40 saves in a season since 2015"`

  Over several seasons, conditions must be met in every season by default. Say "combined"/"in total" to add the seasons together, or "in a season"/"at least once" for any one season. Leaderboards with no conditions ("most home runs since 2020") combine the seasons. The first line of output shows how the question was read.

## Development
Run the following command in the terminal to install Poetry:
`curl -sSL https://install.python-poetry.org | python3 -`
>There may be an SSL error, if so, run this command in the terminal: 
> 
>`pip install pip-system-certs`

Then, to activate the Poetry virtual environment, run:

`eval $(poetry env activate)`

To install any dependencies, run:

`poetry install`

To install the CLI for testing, in the virtual environment, run

`pip install --editable .`