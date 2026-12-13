-- Шаг 2. Схемы, таблицы, ограничения и триггеры.
-- Выполняется уже в созданной базе:
--   psql -U postgres -d music_catalog -f sql/02_schema.sql

CREATE EXTENSION IF NOT EXISTS pgcrypto;   -- gen_random_uuid() есть и в ядре PostgreSQL 13+, расширение подстраховка

CREATE SCHEMA IF NOT EXISTS auth;      -- учётные записи
CREATE SCHEMA IF NOT EXISTS catalog;   -- каталог, оценки, избранное, реклама

-- ---------------------------------------------------------------------------
-- auth.accounts: учётные записи Пользователей, Операторов и Администраторов.
-- Поле is_logged_in нужно для упрощённой схемы входа через заголовок X-User-Id
-- (в ТЗ оно используется в описании методов, но в таблице не было указано).
-- ---------------------------------------------------------------------------
CREATE TABLE auth.accounts (
    id               uuid         PRIMARY KEY DEFAULT gen_random_uuid(),
    email            varchar(255) NOT NULL,
    password_hash    text         NOT NULL,
    full_name        varchar(150) NOT NULL,
    role             varchar(20)  NOT NULL,
    email_confirmed  boolean      NOT NULL DEFAULT false,
    is_logged_in     boolean      NOT NULL DEFAULT false,
    is_blocked       boolean      NOT NULL DEFAULT false,
    CONSTRAINT accounts_email_key        UNIQUE (email),
    CONSTRAINT accounts_email_lowercase  CHECK (email = lower(email)),
    CONSTRAINT accounts_full_name_filled CHECK (btrim(full_name) <> ''),
    CONSTRAINT accounts_role_check       CHECK (role IN ('USER', 'OPERATOR', 'ADMIN'))
);

-- ---------------------------------------------------------------------------
-- catalog.music_records: исполнители, альбомы и песни в одной таблице (поле type).
-- ---------------------------------------------------------------------------
CREATE TABLE catalog.music_records (
    id                uuid         PRIMARY KEY DEFAULT gen_random_uuid(),
    type              varchar(10)  NOT NULL,
    title             varchar(255) NOT NULL,
    artist_id         uuid         REFERENCES catalog.music_records (id) ON DELETE RESTRICT,
    album_id          uuid         REFERENCES catalog.music_records (id) ON DELETE RESTRICT,
    genre             varchar(100),
    release_year      integer,
    duration_seconds  integer,
    CONSTRAINT music_records_type_check  CHECK (type IN ('ARTIST', 'ALBUM', 'SONG')),
    CONSTRAINT music_records_title_filled CHECK (btrim(title) <> ''),
    CONSTRAINT music_records_year_range  CHECK (release_year IS NULL OR release_year BETWEEN 1900 AND 2100),
    -- какие поля обязательны и запрещены для каждого типа записи
    CONSTRAINT music_records_fields_by_type CHECK (
        (type = 'ARTIST' AND artist_id IS NULL AND album_id IS NULL AND genre IS NULL
                         AND release_year IS NULL AND duration_seconds IS NULL)
     OR (type = 'ALBUM'  AND artist_id IS NOT NULL AND album_id IS NULL AND genre IS NOT NULL
                         AND release_year IS NOT NULL AND duration_seconds IS NULL)
     OR (type = 'SONG'   AND artist_id IS NOT NULL AND genre IS NOT NULL AND release_year IS NOT NULL
                         AND duration_seconds IS NOT NULL AND duration_seconds > 0)
    )
);
CREATE INDEX music_records_type_idx      ON catalog.music_records (type);
CREATE INDEX music_records_artist_id_idx ON catalog.music_records (artist_id);
CREATE INDEX music_records_album_id_idx  ON catalog.music_records (album_id);

-- ---------------------------------------------------------------------------
-- catalog.ratings: оценка альбома (одна оценка одного Пользователя одному альбому).
-- ---------------------------------------------------------------------------
CREATE TABLE catalog.ratings (
    id          uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id  uuid        NOT NULL REFERENCES auth.accounts (id) ON DELETE CASCADE,
    record_id   uuid        NOT NULL REFERENCES catalog.music_records (id) ON DELETE CASCADE,
    value       varchar(10) NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ratings_value_check CHECK (value IN ('POSITIVE', 'NEGATIVE')),
    CONSTRAINT ratings_one_per_album UNIQUE (account_id, record_id)
);
CREATE INDEX ratings_record_id_idx ON catalog.ratings (record_id);

-- ---------------------------------------------------------------------------
-- catalog.favorites: избранные песни (связь M:M между учётными записями и песнями).
-- ---------------------------------------------------------------------------
CREATE TABLE catalog.favorites (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id  uuid NOT NULL REFERENCES auth.accounts (id) ON DELETE CASCADE,
    record_id   uuid NOT NULL REFERENCES catalog.music_records (id) ON DELETE CASCADE,
    CONSTRAINT favorites_one_per_song UNIQUE (account_id, record_id)
);
CREATE INDEX favorites_record_id_idx ON catalog.favorites (record_id);

-- ---------------------------------------------------------------------------
-- catalog.advertisements: платные рекламные размещения.
-- status хранит только ручное завершение (ENDED); SCHEDULED/ACTIVE/ENDED по времени
-- сервер вычисляет при чтении, чтобы значение не устаревало.
-- ---------------------------------------------------------------------------
CREATE TABLE catalog.advertisements (
    id           uuid         PRIMARY KEY DEFAULT gen_random_uuid(),
    title        varchar(255) NOT NULL,
    material_url text         NOT NULL,
    target_url   text         NOT NULL,
    start_at     timestamptz  NOT NULL,
    end_at       timestamptz  NOT NULL,
    status       varchar(20)  NOT NULL DEFAULT 'SCHEDULED',
    created_by   uuid         NOT NULL REFERENCES auth.accounts (id) ON DELETE RESTRICT,
    CONSTRAINT advertisements_status_check CHECK (status IN ('SCHEDULED', 'ACTIVE', 'ENDED')),
    CONSTRAINT advertisements_period_check CHECK (end_at > start_at),
    CONSTRAINT advertisements_title_filled CHECK (btrim(title) <> '')
);

-- ---------------------------------------------------------------------------
-- Триггеры: проверка типов связанных записей (это нельзя выразить обычным CHECK).
-- ---------------------------------------------------------------------------
CREATE FUNCTION catalog.check_music_record_refs() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.type <> OLD.type THEN
        RAISE EXCEPTION 'Тип музыкальной записи изменять нельзя' USING ERRCODE = '23514';
    END IF;
    IF NEW.artist_id IS NOT NULL AND
       (SELECT type FROM catalog.music_records WHERE id = NEW.artist_id) IS DISTINCT FROM 'ARTIST' THEN
        RAISE EXCEPTION 'artist_id должен ссылаться на запись типа ARTIST' USING ERRCODE = '23514';
    END IF;
    IF NEW.album_id IS NOT NULL AND
       (SELECT type FROM catalog.music_records WHERE id = NEW.album_id) IS DISTINCT FROM 'ALBUM' THEN
        RAISE EXCEPTION 'album_id должен ссылаться на запись типа ALBUM' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER music_records_check_refs
    BEFORE INSERT OR UPDATE ON catalog.music_records
    FOR EACH ROW EXECUTE FUNCTION catalog.check_music_record_refs();

CREATE FUNCTION catalog.check_rating_target() RETURNS trigger AS $$
BEGIN
    IF (SELECT type FROM catalog.music_records WHERE id = NEW.record_id) IS DISTINCT FROM 'ALBUM' THEN
        RAISE EXCEPTION 'Оценку можно поставить только записи типа ALBUM' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER ratings_check_target
    BEFORE INSERT OR UPDATE OF record_id ON catalog.ratings
    FOR EACH ROW EXECUTE FUNCTION catalog.check_rating_target();

CREATE FUNCTION catalog.check_favorite_target() RETURNS trigger AS $$
BEGIN
    IF (SELECT type FROM catalog.music_records WHERE id = NEW.record_id) IS DISTINCT FROM 'SONG' THEN
        RAISE EXCEPTION 'В избранное можно добавить только запись типа SONG' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER favorites_check_target
    BEFORE INSERT OR UPDATE OF record_id ON catalog.favorites
    FOR EACH ROW EXECUTE FUNCTION catalog.check_favorite_target();
