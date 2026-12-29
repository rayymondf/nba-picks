-- SQLite. Times are UTC text in one fixed format, so they sort in time order.
-- A row is one price and how long it stood. A new row is added only when
-- something changes, so the table is a full price history without repeats.
CREATE TABLE IF NOT EXISTS odds_quotes (
    id            INTEGER PRIMARY KEY,
    source        text        NOT NULL,
    event_id      text        NOT NULL,
    commence_time text NOT NULL,
    home_team     text        NOT NULL,
    away_team     text        NOT NULL,
    book          text        NOT NULL,
    region        text        NOT NULL,
    market        text        NOT NULL,
    side          text        NOT NULL,
    player        text        NOT NULL,
    player_id     text,
    line          real,
    american      integer     NOT NULL,
    suspended     integer     NOT NULL,
    seen_at       text NOT NULL,  -- when the feed last saw this price
    first_polled  text NOT NULL,
    last_polled   text NOT NULL,
    is_current    integer NOT NULL DEFAULT 1
);
CREATE UNIQUE INDEX IF NOT EXISTS odds_quotes_current
    ON odds_quotes (source, region, event_id, book, market, side, player)
    WHERE is_current;
CREATE INDEX IF NOT EXISTS odds_quotes_event ON odds_quotes (event_id, market, player);
CREATE INDEX IF NOT EXISTS odds_quotes_start ON odds_quotes (commence_time) WHERE is_current;

-- Every other line a book offers: moved up or down, or "20 or more". There are about
-- 20,000 of them and they change all day, so only the last price of each is kept.
CREATE TABLE IF NOT EXISTS extra_lines (
    source        text    NOT NULL,
    region        text    NOT NULL,
    event_id      text    NOT NULL,
    commence_time text    NOT NULL,
    home_team     text    NOT NULL,
    away_team     text    NOT NULL,
    book          text    NOT NULL,
    market        text    NOT NULL,
    side          text    NOT NULL,
    player        text    NOT NULL,
    line          real    NOT NULL,
    american      integer NOT NULL,
    seen_at       text    NOT NULL,
    last_polled   text    NOT NULL,
    since         text,              -- when this price was first seen
    PRIMARY KEY (source, region, event_id, book, market, side, player, line)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS injury_history (
    id              INTEGER PRIMARY KEY,
    player          text        NOT NULL,
    player_id       text,
    team            text        NOT NULL,
    status          text        NOT NULL,  -- "cleared" once off the report
    official_status text,
    detail          text,
    status_since    text,
    first_polled    text NOT NULL,
    last_polled     text NOT NULL,
    is_current      integer NOT NULL DEFAULT 1
);
CREATE UNIQUE INDEX IF NOT EXISTS injury_current
    ON injury_history (player, team) WHERE is_current;

CREATE TABLE IF NOT EXISTS lineup_history (
    id           INTEGER PRIMARY KEY,
    event_id     text,
    game_date    text        NOT NULL,
    team         text        NOT NULL,
    player       text        NOT NULL,
    player_id    text,
    role         text        NOT NULL,  -- "dropped" once out of the lineup
    status       text        NOT NULL,
    first_polled text NOT NULL,
    last_polled  text NOT NULL,
    is_current   integer NOT NULL DEFAULT 1
);
CREATE UNIQUE INDEX IF NOT EXISTS lineup_current
    ON lineup_history (game_date, team, player) WHERE is_current;

CREATE TABLE IF NOT EXISTS poll_log (
    id        INTEGER PRIMARY KEY,
    job       text        NOT NULL,
    polled_at text NOT NULL,
    rows      integer     NOT NULL,
    error     text
);

-- Paper trading. A pick is written once, when it is first recommended, and its terms are
-- never changed. Only the columns after graded_at are filled in later.
CREATE TABLE IF NOT EXISTS picks (
    id            INTEGER PRIMARY KEY,
    version       text    NOT NULL,  -- of the model and the rules
    made_at       text    NOT NULL,
    day           text    NOT NULL,
    commence_time text    NOT NULL,
    recommended   integer NOT NULL,  -- 0: followed, but not a pick
    book          text    NOT NULL,
    label         text    NOT NULL,
    game_id       integer NOT NULL,
    market        text    NOT NULL,
    side          text    NOT NULL,
    line          real,
    player_id     integer,
    price         real    NOT NULL,
    chance        real    NOT NULL,
    push          real    NOT NULL,
    cautious      real    NOT NULL,
    expected      real    NOT NULL,
    market_chance real,
    score         integer NOT NULL,
    grade         text    NOT NULL,
    value         real    NOT NULL,
    factors       text    NOT NULL,  -- JSON
    source        text    NOT NULL,  -- these four find the price again at tip-off
    region        text    NOT NULL,
    event_id      text    NOT NULL,
    feed_player   text    NOT NULL,
    graded_at     text,
    result        text,              -- won, lost, tie, or void if the player sat out
    actual        real,
    closing_line  real,
    closing_price real,
    closing_chance real               -- without the book's margin, at the closing line
);
-- After an update the new version makes its own picks, so versions are never mixed.
DROP INDEX IF EXISTS picks_once;
CREATE UNIQUE INDEX IF NOT EXISTS picks_once_per_version
    ON picks (version, day, book, game_id, market, coalesce(player_id, 0));

-- What a person really bet, typed in by hand. It is no part of any test.
CREATE TABLE IF NOT EXISTS placed_bets (
    id            INTEGER PRIMARY KEY,
    placed_at     text    NOT NULL,
    day           text    NOT NULL,
    commence_time text    NOT NULL,
    book          text    NOT NULL,
    label         text    NOT NULL,
    game_id       integer NOT NULL,
    market        text    NOT NULL,
    side          text    NOT NULL,
    line          real,
    player_id     integer,
    price         real    NOT NULL,
    stake         real    NOT NULL,
    event_id      text,              -- finds the result on the same night
    result        text,              -- won, lost, tie, or void if the player sat out
    actual        real
);

-- The over at one sportsbook and the under at another that together pay more than they cost.
-- Written once, when it is first seen. The prices are read again a few minutes later, because
-- that is about when the second bet would really be placed.
CREATE TABLE IF NOT EXISTS pairs (
    id            INTEGER PRIMARY KEY,
    found_at      text    NOT NULL,
    day           text    NOT NULL,
    commence_time text    NOT NULL,
    event_id      text    NOT NULL,
    game_id       integer NOT NULL,
    market        text    NOT NULL,
    player_id     integer NOT NULL,
    player        text    NOT NULL,
    feed_player   text    NOT NULL,
    over_book     text    NOT NULL,
    over_line     real    NOT NULL,
    over_price    real    NOT NULL,
    over_main     integer NOT NULL,  -- 0: from a list such as "20 or more"
    under_book    text    NOT NULL,
    under_line    real    NOT NULL,
    under_price   real    NOT NULL,
    profit        real    NOT NULL,  -- per dollar, if both bets are placed at once
    checked_at    text,              -- empty if nobody looked in time
    over_later    real,              -- empty if that bet was gone by then
    under_later   real,
    graded_at     text,
    actual        real               -- empty if the player sat out
);
CREATE UNIQUE INDEX IF NOT EXISTS pairs_once
    ON pairs (game_id, player_id, market, over_book, over_line, under_book, under_line);

-- Our forecast of every player line on the board, recommended or not, to compare with the
-- result the next morning. The row is refreshed until tip-off, so it ends as the last word.
CREATE TABLE IF NOT EXISTS forecasts (
    day           text    NOT NULL,
    game_id       integer NOT NULL,
    player_id     integer NOT NULL,
    market        text    NOT NULL,
    player        text    NOT NULL,
    version       text    NOT NULL,
    made_at       text    NOT NULL,
    commence_time text    NOT NULL,
    line          real    NOT NULL,
    chance        real    NOT NULL,  -- of going over, if it does not end in a tie
    market_chance real,              -- the same, from the books' prices without their margin
    expected      real    NOT NULL,
    actual        real,              -- empty if the player sat out
    graded_at     text,
    PRIMARY KEY (day, game_id, player_id, market)
);
