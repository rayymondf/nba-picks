-- A row is one price and how long it stood. A new row is added only when
-- something changes, so the table is a full price history without repeats.
CREATE TABLE IF NOT EXISTS odds_quotes (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source        text        NOT NULL,
    event_id      text        NOT NULL,
    commence_time timestamptz NOT NULL,
    home_team     text        NOT NULL,
    away_team     text        NOT NULL,
    book          text        NOT NULL,
    region        text        NOT NULL,
    market        text        NOT NULL,
    side          text        NOT NULL,
    player        text        NOT NULL,
    player_id     text,
    line          double precision,
    american      integer     NOT NULL,
    suspended     boolean     NOT NULL,
    seen_at       timestamptz NOT NULL,  -- when the feed last saw this price
    first_polled  timestamptz NOT NULL,
    last_polled   timestamptz NOT NULL,
    is_current    boolean     NOT NULL DEFAULT true
);
CREATE UNIQUE INDEX IF NOT EXISTS odds_quotes_current
    ON odds_quotes (source, region, event_id, book, market, side, player)
    WHERE is_current;
CREATE INDEX IF NOT EXISTS odds_quotes_event ON odds_quotes (event_id, market, player);

CREATE TABLE IF NOT EXISTS injury_history (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    player          text        NOT NULL,
    player_id       text,
    team            text        NOT NULL,
    status          text        NOT NULL,  -- "cleared" once off the report
    official_status text,
    detail          text,
    status_since    timestamptz,
    first_polled    timestamptz NOT NULL,
    last_polled     timestamptz NOT NULL,
    is_current      boolean     NOT NULL DEFAULT true
);
CREATE UNIQUE INDEX IF NOT EXISTS injury_current
    ON injury_history (player, team) WHERE is_current;

CREATE TABLE IF NOT EXISTS lineup_history (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id     text,
    game_date    date        NOT NULL,
    team         text        NOT NULL,
    player       text        NOT NULL,
    player_id    text,
    role         text        NOT NULL,  -- "dropped" once out of the lineup
    status       text        NOT NULL,
    first_polled timestamptz NOT NULL,
    last_polled  timestamptz NOT NULL,
    is_current   boolean     NOT NULL DEFAULT true
);
CREATE UNIQUE INDEX IF NOT EXISTS lineup_current
    ON lineup_history (game_date, team, player) WHERE is_current;

CREATE TABLE IF NOT EXISTS poll_log (
    id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job       text        NOT NULL,
    polled_at timestamptz NOT NULL,
    rows      integer     NOT NULL,
    error     text
);
