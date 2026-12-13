-- Шаг 3. Тестовые данные.
--   psql -U postgres -d music_catalog -f sql/03_seed.sql
-- Идентификаторы и email совпадают с примерами из описания методов в ТЗ, поэтому примеры работают «как есть».
--
-- Учётные записи для проверки (пароли открытым текстом нужны только для учебных проверок):
--   ADMIN     admin@music.example      Admin12345!
--   OPERATOR  operator@music.example   Operator123!
--   USER      ivanov@music.example     User12345!

INSERT INTO auth.accounts (id, email, password_hash, full_name, role, email_confirmed, is_logged_in, is_blocked) VALUES
('11111111-1111-4111-8111-111111111101', 'admin@music.example',     'pbkdf2:sha256:260000$Iqsfh8KthR5I7wyb$fd1e97a825374f3d029fa1e7fd14c15530822102fdb57ddc1826954b91301c16',    'Администратор Системы', 'ADMIN',    true,  true,  false),
('22222222-2222-4222-8222-222222222201', 'operator@music.example',  'pbkdf2:sha256:260000$If4tTwZOWavIZO6M$15d2034ac308a0a79e7957170238b6ea8faed8126d33f6a73b94e74dcdb36c9f', 'Петров Пётр',           'OPERATOR', true,  true,  false),
('22222222-2222-4222-8222-222222222202', 'operator2@music.example', 'pbkdf2:sha256:260000$If4tTwZOWavIZO6M$15d2034ac308a0a79e7957170238b6ea8faed8126d33f6a73b94e74dcdb36c9f', 'Смирнова Мария',        'OPERATOR', true,  false, true),
('44444444-4444-4444-8444-444444444403', 'ivanov@music.example',    'pbkdf2:sha256:260000$nc7GNL0J5PijYefb$331f378a28ac419be2e9e22275765c0d69f27386bb6eddd947711354a7cbbdd8',     'Иванов Иван',           'USER',     true,  true,  false),
('44444444-4444-4444-8444-444444444404', 'anna@music.example',      'pbkdf2:sha256:260000$nc7GNL0J5PijYefb$331f378a28ac419be2e9e22275765c0d69f27386bb6eddd947711354a7cbbdd8',     'Анна Иванова',          'USER',     true,  false, false),
('44444444-4444-4444-8444-444444444405', 'pavel@music.example',     'pbkdf2:sha256:260000$nc7GNL0J5PijYefb$331f378a28ac419be2e9e22275765c0d69f27386bb6eddd947711354a7cbbdd8',     'Павел Смирнов',         'USER',     true,  false, false),
('44444444-4444-4444-8444-444444444406', 'new.user@music.example',  'pbkdf2:sha256:260000$nc7GNL0J5PijYefb$331f378a28ac419be2e9e22275765c0d69f27386bb6eddd947711354a7cbbdd8',     'Новиков Павел',         'USER',     false, false, false);

-- Исполнители
INSERT INTO catalog.music_records (id, type, title, artist_id, album_id, genre, release_year, duration_seconds) VALUES
('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa01', 'ARTIST', 'Группа Север', NULL, NULL, NULL, NULL, NULL),
('aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa02', 'ARTIST', 'Анна Лесная',  NULL, NULL, NULL, NULL, NULL);

-- Альбомы
INSERT INTO catalog.music_records (id, type, title, artist_id, album_id, genre, release_year, duration_seconds) VALUES
('bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb01', 'ALBUM', 'Тихий берег', 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa01', NULL, 'Рок', 2024, NULL),
('bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb02', 'ALBUM', 'Дальше',      'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa02', NULL, 'Поп', 2025, NULL);

-- Песни (последняя — сингл вне альбома)
INSERT INTO catalog.music_records (id, type, title, artist_id, album_id, genre, release_year, duration_seconds) VALUES
('cccccccc-cccc-4ccc-8ccc-cccccccccc01', 'SONG', 'Рассвет', 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa01', 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb01', 'Рок', 2024, 215),
('cccccccc-cccc-4ccc-8ccc-cccccccccc02', 'SONG', 'Окна',    'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa01', 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb01', 'Рок', 2024, 198),
('cccccccc-cccc-4ccc-8ccc-cccccccccc03', 'SONG', 'Эхо',     'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa02', 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb02', 'Поп', 2025, 187),
('cccccccc-cccc-4ccc-8ccc-cccccccccc04', 'SONG', 'Тишина',  'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa02', NULL,                                   'Поп', 2025, 203);

-- Оценки альбомов
INSERT INTO catalog.ratings (id, account_id, record_id, value, created_at) VALUES
('eeeeeeee-eeee-4eee-8eee-eeeeeeeeee01', '44444444-4444-4444-8444-444444444403', 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb01', 'POSITIVE', '2026-11-10 12:30:00+00'),
('eeeeeeee-eeee-4eee-8eee-eeeeeeeeee02', '44444444-4444-4444-8444-444444444404', 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb01', 'POSITIVE', '2026-11-10 13:00:00+00'),
('eeeeeeee-eeee-4eee-8eee-eeeeeeeeee03', '44444444-4444-4444-8444-444444444405', 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb01', 'NEGATIVE', '2026-11-10 14:00:00+00'),
('eeeeeeee-eeee-4eee-8eee-eeeeeeeeee04', '44444444-4444-4444-8444-444444444404', 'bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb02', 'NEGATIVE', '2026-11-11 09:15:00+00');

-- Избранное
INSERT INTO catalog.favorites (id, account_id, record_id) VALUES
('ffffffff-ffff-4fff-8fff-ffffffffff01', '44444444-4444-4444-8444-444444444403', 'cccccccc-cccc-4ccc-8ccc-cccccccccc01'),
('ffffffff-ffff-4fff-8fff-ffffffffff02', '44444444-4444-4444-8444-444444444403', 'cccccccc-cccc-4ccc-8ccc-cccccccccc02'),
('ffffffff-ffff-4fff-8fff-ffffffffff03', '44444444-4444-4444-8444-444444444404', 'cccccccc-cccc-4ccc-8ccc-cccccccccc01');

-- Реклама: активная, запланированная и завершённая (даты считаются от текущего момента)
INSERT INTO catalog.advertisements (id, title, material_url, target_url, start_at, end_at, status, created_by) VALUES
('dddddddd-dddd-4ddd-8ddd-dddddddddd01', 'Новый музыкальный релиз', 'https://example.com/banner.png', 'https://example.com/release',
    now() - interval '1 day',   now() + interval '365 days', 'ACTIVE',    '22222222-2222-4222-8222-222222222201'),
('dddddddd-dddd-4ddd-8ddd-dddddddddd02', 'Весенний фестиваль',      'https://example.com/fest.png',   'https://example.com/festival',
    now() + interval '30 days', now() + interval '60 days',  'SCHEDULED', '22222222-2222-4222-8222-222222222201'),
('dddddddd-dddd-4ddd-8ddd-dddddddddd03', 'Осенняя распродажа',      'https://example.com/sale.png',   'https://example.com/sale',
    now() - interval '60 days', now() - interval '30 days',  'ENDED',     '22222222-2222-4222-8222-222222222201');
