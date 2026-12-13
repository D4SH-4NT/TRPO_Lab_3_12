"""Автоматические тесты сервера «Музыкальный каталог». Запускаются на настоящей PostgreSQL.

Перед запуском нужна запущенная PostgreSQL и пользователь с правом создавать базы данных.
Адреса по умолчанию: postgresql://postgres:postgres@127.0.0.1:5432  (можно задать TEST_PG_URL).
Каждый тест начинается с чистой базы music_catalog_test, заполненной скриптом sql/03_seed.sql.

    python -m unittest -v tests.test_api
"""
import os
import re
import unittest
from datetime import datetime, timedelta, timezone

import psycopg
import yaml

import config
from app import create_app
from middleware import ACCESS, reset_rate_limiter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PG = os.environ.get("TEST_PG_URL", "postgresql://postgres:postgres@127.0.0.1:5432")
TEST_DB = "music_catalog_test"
TEST_URL = f"{PG}/{TEST_DB}"

ADMIN = "11111111-1111-4111-8111-111111111101"
OPER = "22222222-2222-4222-8222-222222222201"
OPER_BLOCKED = "22222222-2222-4222-8222-222222222202"
IVANOV = "44444444-4444-4444-8444-444444444403"
ANNA = "44444444-4444-4444-8444-444444444404"
PAVEL = "44444444-4444-4444-8444-444444444405"
NEWUSER = "44444444-4444-4444-8444-444444444406"
ARTIST1 = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa01"
ARTIST2 = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa02"
ALBUM1 = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb01"
ALBUM2 = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbb02"
SONG1 = "cccccccc-cccc-4ccc-8ccc-cccccccccc01"
SONG2 = "cccccccc-cccc-4ccc-8ccc-cccccccccc02"
SONG3 = "cccccccc-cccc-4ccc-8ccc-cccccccccc03"
SONG4 = "cccccccc-cccc-4ccc-8ccc-cccccccccc04"
AD_ACTIVE = "dddddddd-dddd-4ddd-8ddd-dddddddddd01"
AD_SCHEDULED = "dddddddd-dddd-4ddd-8ddd-dddddddddd02"
AD_ENDED = "dddddddd-dddd-4ddd-8ddd-dddddddddd03"
MISSING = "99999999-9999-4999-8999-999999999999"


def read_sql(name):
    with open(os.path.join(ROOT, "sql", name), encoding="utf-8") as file:
        return file.read()


def setUpModule():
    with psycopg.connect(f"{PG}/postgres", autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {TEST_DB} WITH ENCODING 'UTF8'")
    with psycopg.connect(TEST_URL, autocommit=True) as conn:
        conn.execute(read_sql("02_schema.sql"))


def reseed():
    with psycopg.connect(TEST_URL, autocommit=True) as conn:
        conn.execute("TRUNCATE auth.accounts, catalog.music_records, catalog.ratings, "
                     "catalog.favorites, catalog.advertisements CASCADE")
        conn.execute(read_sql("03_seed.sql"))


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        reseed()
        reset_rate_limiter()
        self.app = create_app({"DATABASE_URL": TEST_URL, "RATE_LIMIT_PER_MINUTE": 100000, "TESTING": False})
        self.client = self.app.test_client()

    def call(self, method, path, user=None, json=None, headers=None, **kwargs):
        all_headers = dict(headers or {})
        if user:
            all_headers["X-User-Id"] = user
        response = self.client.open(path, method=method, json=json, headers=all_headers, **kwargs)
        return response

    def ok(self, response, status=200):
        self.assertEqual(response.status_code, status, response.get_data(as_text=True))
        return response.get_json()["data"]

    def err(self, response, status, code):
        self.assertEqual(response.status_code, status, response.get_data(as_text=True))
        error = response.get_json()["error"]
        self.assertEqual(error["code"], code, response.get_data(as_text=True))
        return error

    def sign_in(self, *account_ids):
        with psycopg.connect(TEST_URL, autocommit=True) as conn:
            for account_id in account_ids:
                conn.execute("UPDATE auth.accounts SET is_logged_in = true WHERE id = %s", (account_id,))

    def fields(self, response):
        return [d["field"] for d in response.get_json()["error"]["details"]]


# =============================================================== авторизация
class AuthTests(ApiTestCase):
    def test_full_registration_flow(self):
        data = self.ok(self.call("POST", "/api/v1/auth/register",
                                 json={"email": "Second.User@Music.example", "password": "User12345!", "fullName": "Орлова Елена"}), 201)
        self.assertEqual(data["email"], "second.user@music.example")
        login = {"email": "second.user@music.example", "password": "User12345!"}
        self.err(self.call("POST", "/api/v1/auth/login", json=login), 403, "EMAIL_NOT_CONFIRMED")
        self.assertTrue(self.ok(self.call("POST", "/api/v1/auth/confirm-email", json={"email": login["email"]}))["emailConfirmed"])
        self.err(self.call("POST", "/api/v1/auth/confirm-email", json={"email": login["email"]}), 409, "EMAIL_ALREADY_CONFIRMED")
        me = self.ok(self.call("POST", "/api/v1/auth/login", json=login))
        self.assertEqual(me["role"], "USER")
        self.assertEqual(self.ok(self.call("GET", "/api/v1/account", user=me["id"]))["email"], login["email"])

    def test_register_duplicate_email_any_case(self):
        self.err(self.call("POST", "/api/v1/auth/register",
                            json={"email": "IVANOV@music.example", "password": "User12345!", "fullName": "Дубль"}), 409, "EMAIL_ALREADY_EXISTS")

    def test_register_validation(self):
        cases = [
            ({"email": "bad", "password": "User12345!", "fullName": "A"}, ["email"]),
            ({"email": "a@b.co", "password": "short1", "fullName": "A"}, ["password"]),
            ({"email": "a@b.co", "password": "onlyletters", "fullName": "A"}, ["password"]),
            ({"email": "a@b.co", "password": "12345678", "fullName": "A"}, ["password"]),
            ({"email": "a@b.co", "password": "User12345!", "fullName": "   "}, ["fullName"]),
            ({"email": "a@b.co", "password": "User12345!", "fullName": "x" * 151}, ["fullName"]),
            ({}, ["email", "password", "fullName"]),
        ]
        for body, fields in cases:
            with self.subTest(body=body):
                response = self.call("POST", "/api/v1/auth/register", json=body)
                self.err(response, 400, "VALIDATION_ERROR")
                self.assertEqual(self.fields(response), fields)

    def test_register_body_is_not_json(self):
        for data in ("привет", "[1]", ""):
            with self.subTest(data=data):
                self.err(self.call("POST", "/api/v1/auth/register", data=data, content_type="application/json"), 400, "VALIDATION_ERROR")

    def test_login_errors(self):
        self.err(self.call("POST", "/api/v1/auth/login", json={"email": "ivanov@music.example", "password": "Wrong12345"}), 401, "INVALID_CREDENTIALS")
        self.err(self.call("POST", "/api/v1/auth/login", json={"email": "nobody@music.example", "password": "User12345!"}), 401, "INVALID_CREDENTIALS")
        self.err(self.call("POST", "/api/v1/auth/login", json={"email": "new.user@music.example", "password": "User12345!"}), 403, "EMAIL_NOT_CONFIRMED")
        self.err(self.call("POST", "/api/v1/auth/login", json={"email": "operator2@music.example", "password": "Operator123!"}), 403, "ACCOUNT_BLOCKED")
        self.err(self.call("POST", "/api/v1/auth/login", json={"email": "ivanov@music.example"}), 400, "VALIDATION_ERROR")

    def test_login_roles(self):
        for email, password, role in [("admin@music.example", "Admin12345!", "ADMIN"),
                                      ("operator@music.example", "Operator123!", "OPERATOR"),
                                      ("anna@music.example", "User12345!", "USER")]:
            with self.subTest(email=email):
                self.assertEqual(self.ok(self.call("POST", "/api/v1/auth/login", json={"email": email, "password": password}))["role"], role)

    def test_guest_only_methods_reject_logged_in_account(self):
        for path, body in [("/api/v1/auth/register", {"email": "z@z.co", "password": "User12345!", "fullName": "Z"}),
                           ("/api/v1/auth/login", {"email": "anna@music.example", "password": "User12345!"}),
                           ("/api/v1/auth/confirm-email", {"email": "new.user@music.example"}),
                           ("/api/v1/auth/password-reset", {"email": "anna@music.example", "newPassword": "User98765!"})]:
            with self.subTest(path=path):
                self.err(self.call("POST", path, user=IVANOV, json=body), 403, "ALREADY_AUTHENTICATED")

    def test_logout_ends_session(self):
        self.ok(self.call("GET", "/api/v1/account", user=IVANOV))
        self.assertTrue(self.ok(self.call("POST", "/api/v1/auth/logout", user=IVANOV))["loggedOut"])
        self.err(self.call("GET", "/api/v1/account", user=IVANOV), 401, "UNAUTHORIZED")
        self.err(self.call("POST", "/api/v1/auth/logout", user=IVANOV), 401, "UNAUTHORIZED")
        self.err(self.call("POST", "/api/v1/auth/logout"), 401, "UNAUTHORIZED")

    def test_password_reset(self):
        self.assertTrue(self.ok(self.call("POST", "/api/v1/auth/password-reset",
                                          json={"email": "anna@music.example", "newPassword": "NewPass123"}))["passwordChanged"])
        self.err(self.call("POST", "/api/v1/auth/login", json={"email": "anna@music.example", "password": "User12345!"}), 401, "INVALID_CREDENTIALS")
        self.ok(self.call("POST", "/api/v1/auth/login", json={"email": "anna@music.example", "password": "NewPass123"}))
        self.err(self.call("POST", "/api/v1/auth/password-reset", json={"email": "nobody@music.example", "newPassword": "NewPass123"}), 404, "ACCOUNT_NOT_FOUND")
        self.err(self.call("POST", "/api/v1/auth/password-reset", json={"email": "new.user@music.example", "newPassword": "NewPass123"}), 403, "EMAIL_NOT_CONFIRMED")
        self.err(self.call("POST", "/api/v1/auth/password-reset", json={"email": "anna@music.example", "newPassword": "weak"}), 400, "VALIDATION_ERROR")

    def test_password_reset_drops_login(self):
        self.ok(self.call("POST", "/api/v1/auth/password-reset", json={"email": "ivanov@music.example", "newPassword": "NewPass123"}))
        self.err(self.call("GET", "/api/v1/account", user=IVANOV), 401, "UNAUTHORIZED")

    def test_bad_header_is_unauthorized_on_protected_and_ignored_on_public(self):
        for value in ("", "not-a-uuid", MISSING, ANNA):   # ANNA есть, но не вошла в систему
            with self.subTest(value=value):
                self.err(self.call("GET", "/api/v1/account", headers={"X-User-Id": value}), 401, "UNAUTHORIZED")
                self.ok(self.call("GET", "/api/v1/music-records", headers={"X-User-Id": value}))


# =============================================================== учётные записи
class AccountTests(ApiTestCase):
    def test_get_and_patch_own_account(self):
        self.assertEqual(self.ok(self.call("GET", "/api/v1/account", user=IVANOV))["fullName"], "Иванов Иван")
        data = self.ok(self.call("PATCH", "/api/v1/account", user=IVANOV, json={"fullName": "Иванов Иван Иванович"}))
        self.assertEqual(data["fullName"], "Иванов Иван Иванович")
        self.assertEqual(self.ok(self.call("PATCH", "/api/v1/account", user=OPER, json={"fullName": "Новое имя"}))["role"], "OPERATOR")
        self.err(self.call("PATCH", "/api/v1/account", user=IVANOV, json={"fullName": ""}), 400, "VALIDATION_ERROR")
        self.err(self.call("PATCH", "/api/v1/account", user=IVANOV, json={}), 400, "VALIDATION_ERROR")

    def test_users_list_for_operator_and_admin(self):
        for viewer in (OPER, ADMIN):
            users = self.ok(self.call("GET", "/api/v1/operator/accounts", user=viewer))
            self.assertEqual({u["role"] for u in users}, {"USER"})
            self.assertEqual(len(users), 4)
        found = self.ok(self.call("GET", "/api/v1/operator/accounts?search=анна", user=OPER))
        self.assertEqual([u["email"] for u in found], ["anna@music.example"])
        self.assertEqual(self.ok(self.call("GET", "/api/v1/operator/accounts?search=%25", user=OPER)), [])
        self.err(self.call("GET", "/api/v1/operator/accounts", user=IVANOV), 403, "FORBIDDEN")

    def test_operator_edits_user_name(self):
        data = self.ok(self.call("PATCH", f"/api/v1/operator/accounts/{ANNA}", user=OPER, json={"fullName": "Анна Петрова"}))
        self.assertEqual(data["fullName"], "Анна Петрова")
        self.err(self.call("PATCH", f"/api/v1/operator/accounts/{OPER}", user=OPER, json={"fullName": "X"}), 404, "NOT_FOUND")
        self.err(self.call("PATCH", f"/api/v1/operator/accounts/{MISSING}", user=OPER, json={"fullName": "X"}), 404, "NOT_FOUND")
        self.err(self.call("PATCH", "/api/v1/operator/accounts/bad", user=OPER, json={"fullName": "X"}), 400, "VALIDATION_ERROR")
        self.err(self.call("PATCH", f"/api/v1/operator/accounts/{ANNA}", user=OPER, json={}), 400, "VALIDATION_ERROR")

    def test_admin_manages_operators(self):
        operators = self.ok(self.call("GET", "/api/v1/admin/operators", user=ADMIN))
        self.assertEqual({o["email"] for o in operators}, {"operator@music.example", "operator2@music.example"})
        created = self.ok(self.call("POST", "/api/v1/admin/operators", user=ADMIN,
                                    json={"email": "operator3@music.example", "password": "Operator123!", "fullName": "Орлов Олег"}), 201)
        self.assertEqual(created["role"], "OPERATOR")
        self.ok(self.call("POST", "/api/v1/auth/login", json={"email": "operator3@music.example", "password": "Operator123!"}))
        self.err(self.call("POST", "/api/v1/admin/operators", user=ADMIN,
                            json={"email": "operator3@music.example", "password": "Operator123!", "fullName": "Дубль"}), 409, "EMAIL_ALREADY_EXISTS")
        self.err(self.call("POST", "/api/v1/admin/operators", user=ADMIN, json={"email": "x", "password": "1"}), 400, "VALIDATION_ERROR")
        renamed = self.ok(self.call("PATCH", f"/api/v1/admin/operators/{created['id']}", user=ADMIN, json={"fullName": "Орлов О."}))
        self.assertEqual(renamed["fullName"], "Орлов О.")
        self.err(self.call("PATCH", f"/api/v1/admin/operators/{IVANOV}", user=ADMIN, json={"fullName": "X"}), 404, "NOT_FOUND")

    def test_blocking_operator_removes_access(self):
        self.ok(self.call("GET", "/api/v1/advertisements", user=OPER))
        data = self.ok(self.call("PATCH", f"/api/v1/admin/operators/{OPER}/block", user=ADMIN, json={"isBlocked": True}))
        self.assertTrue(data["isBlocked"])
        self.err(self.call("GET", "/api/v1/advertisements", user=OPER), 401, "UNAUTHORIZED")
        self.err(self.call("POST", "/api/v1/auth/login", json={"email": "operator@music.example", "password": "Operator123!"}), 403, "ACCOUNT_BLOCKED")
        self.ok(self.call("PATCH", f"/api/v1/admin/operators/{OPER}/block", user=ADMIN, json={"isBlocked": False}))
        self.ok(self.call("POST", "/api/v1/auth/login", json={"email": "operator@music.example", "password": "Operator123!"}))
        self.err(self.call("PATCH", f"/api/v1/admin/operators/{OPER}/block", user=ADMIN, json={"isBlocked": "yes"}), 400, "VALIDATION_ERROR")
        self.err(self.call("PATCH", f"/api/v1/admin/operators/{ANNA}/block", user=ADMIN, json={"isBlocked": True}), 404, "NOT_FOUND")

    def test_operator_cannot_manage_operators(self):
        self.err(self.call("GET", "/api/v1/admin/operators", user=OPER), 403, "FORBIDDEN")
        self.err(self.call("POST", "/api/v1/admin/operators", user=OPER, json={}), 403, "FORBIDDEN")


# =============================================================== музыкальные записи
class RecordTests(ApiTestCase):
    def titles(self, response):
        return [r["title"] for r in self.ok(response)]

    def test_list_filters(self):
        self.assertEqual(len(self.ok(self.call("GET", "/api/v1/music-records"))), 8)
        self.assertEqual(self.titles(self.call("GET", "/api/v1/music-records?type=ARTIST")), ["Анна Лесная", "Группа Север"])
        self.assertEqual(self.titles(self.call("GET", f"/api/v1/music-records?type=SONG&albumId={ALBUM1}")), ["Окна", "Рассвет"])
        self.assertEqual(self.titles(self.call("GET", f"/api/v1/music-records?type=ALBUM&artistId={ARTIST2}")), ["Дальше"])

    def test_search_by_title_artist_and_album(self):
        self.assertEqual(self.titles(self.call("GET", "/api/v1/music-records?search=рассв")), ["Рассвет"])
        by_artist = self.titles(self.call("GET", "/api/v1/music-records?search=СЕВЕР"))
        self.assertEqual(sorted(by_artist), ["Группа Север", "Окна", "Рассвет", "Тихий берег"])
        by_album = self.titles(self.call("GET", "/api/v1/music-records?type=SONG&search=берег"))
        self.assertEqual(sorted(by_album), ["Окна", "Рассвет"])
        self.assertEqual(self.ok(self.call("GET", "/api/v1/music-records?search=%25")), [])
        self.assertEqual(self.ok(self.call("GET", "/api/v1/music-records?search=_")), [])

    def test_list_validation(self):
        for query in ("type=SINGLE", "artistId=bad", "albumId=bad", "sort=year", "sort=rating", "sort=rating&type=SONG", "search=" + "x" * 101):
            with self.subTest(query=query):
                self.err(self.call("GET", "/api/v1/music-records?" + query), 400, "VALIDATION_ERROR")

    def test_albums_sorted_by_rating(self):
        albums = self.ok(self.call("GET", "/api/v1/music-records?type=ALBUM&sort=rating"))
        self.assertEqual([(a["title"], a["positivePercent"], a["voteCount"]) for a in albums],
                         [("Тихий берег", 66.67, 3), ("Дальше", 0, 1)])
        self.sign_in(ANNA)
        self.ok(self.call("PUT", f"/api/v1/music-records/{ALBUM2}/rating", user=IVANOV, json={"value": "POSITIVE"}))
        self.ok(self.call("PUT", f"/api/v1/music-records/{ALBUM2}/rating", user=ANNA, json={"value": "POSITIVE"}))
        albums = self.ok(self.call("GET", "/api/v1/music-records?type=ALBUM&sort=rating"))
        self.assertEqual(albums[0]["title"], "Дальше")   # теперь 2 из 2 положительные

    def test_get_one_record(self):
        artist = self.ok(self.call("GET", f"/api/v1/music-records/{ARTIST1}"))
        self.assertEqual([a["title"] for a in artist["albums"]], ["Тихий берег"])
        self.assertEqual(sorted(s["title"] for s in artist["songs"]), ["Окна", "Рассвет"])
        album = self.ok(self.call("GET", f"/api/v1/music-records/{ALBUM1}"))
        self.assertEqual(sorted(s["title"] for s in album["songs"]), ["Окна", "Рассвет"])
        song = self.ok(self.call("GET", f"/api/v1/music-records/{SONG1}"))
        self.assertEqual((song["type"], song["durationSeconds"], song["albumId"]), ("SONG", 215, ALBUM1))
        self.assertNotIn("songs", song)
        self.err(self.call("GET", f"/api/v1/music-records/{MISSING}"), 404, "NOT_FOUND")
        self.err(self.call("GET", "/api/v1/music-records/not-a-uuid"), 400, "VALIDATION_ERROR")

    def test_create_each_type(self):
        artist = self.ok(self.call("POST", "/api/v1/music-records", user=OPER, json={"type": "ARTIST", "title": "Новая группа"}), 201)
        self.assertEqual((artist["type"], artist["artistId"], artist["genre"]), ("ARTIST", None, None))
        album = self.ok(self.call("POST", "/api/v1/music-records", user=ADMIN,
                                  json={"type": "ALBUM", "title": "Первый альбом", "artistId": artist["id"], "genre": "Джаз", "releaseYear": 2026}), 201)
        self.assertEqual(album["artistId"], artist["id"])
        song = self.ok(self.call("POST", "/api/v1/music-records", user=OPER,
                                 json={"type": "SONG", "title": "Первая", "artistId": artist["id"], "albumId": album["id"],
                                       "genre": "Джаз", "releaseYear": 2026, "durationSeconds": 200}), 201)
        self.assertEqual(song["albumId"], album["id"])
        single = self.ok(self.call("POST", "/api/v1/music-records", user=OPER,
                                   json={"type": "SONG", "title": "Сингл", "artistId": artist["id"], "genre": "Джаз",
                                         "releaseYear": 2026, "durationSeconds": 180}), 201)
        self.assertIsNone(single["albumId"])

    def test_create_validation(self):
        valid_song = {"type": "SONG", "title": "T", "artistId": ARTIST1, "genre": "Рок", "releaseYear": 2020, "durationSeconds": 100}
        cases = [
            ({}, ["type"]),
            ({"type": "BOOK", "title": "T"}, ["type"]),
            ({"type": "ARTIST"}, ["title"]),
            ({"type": "ARTIST", "title": "T", "genre": "Рок"}, ["genre"]),
            ({"type": "ALBUM", "title": "T", "artistId": ARTIST1, "genre": "Рок", "releaseYear": 2020, "durationSeconds": 5}, ["durationSeconds"]),
            ({"type": "ALBUM", "title": "T", "genre": "Рок", "releaseYear": 2020}, ["artistId"]),
            ({"type": "ALBUM", "title": "T", "artistId": "bad", "genre": "Рок", "releaseYear": 2020}, ["artistId"]),
            ({"type": "SONG", "title": "T", "artistId": ARTIST1, "genre": "Рок", "releaseYear": 2020}, ["durationSeconds"]),
            ({**valid_song, "releaseYear": 1800}, ["releaseYear"]),
            ({**valid_song, "releaseYear": "2020"}, ["releaseYear"]),
            ({**valid_song, "durationSeconds": 0}, ["durationSeconds"]),
            ({**valid_song, "title": "x" * 256}, ["title"]),
            ({**valid_song, "albumId": "bad"}, ["albumId"]),
        ]
        for body, fields in cases:
            with self.subTest(body=body):
                response = self.call("POST", "/api/v1/music-records", user=OPER, json=body)
                self.err(response, 400, "VALIDATION_ERROR")
                self.assertEqual(self.fields(response), fields)

    def test_create_reference_errors(self):
        album = {"type": "ALBUM", "title": "T", "genre": "Рок", "releaseYear": 2020}
        self.err(self.call("POST", "/api/v1/music-records", user=OPER, json={**album, "artistId": MISSING}), 404, "NOT_FOUND")
        self.err(self.call("POST", "/api/v1/music-records", user=OPER, json={**album, "artistId": ALBUM1}), 409, "INVALID_REFERENCE_TYPE")
        song = {"type": "SONG", "title": "T", "artistId": ARTIST1, "genre": "Рок", "releaseYear": 2020, "durationSeconds": 100}
        self.err(self.call("POST", "/api/v1/music-records", user=OPER, json={**song, "albumId": ARTIST1}), 409, "INVALID_REFERENCE_TYPE")
        self.err(self.call("POST", "/api/v1/music-records", user=OPER, json={**song, "albumId": MISSING}), 404, "NOT_FOUND")

    def test_create_requires_staff(self):
        body = {"type": "ARTIST", "title": "T"}
        self.err(self.call("POST", "/api/v1/music-records", json=body), 401, "UNAUTHORIZED")
        self.err(self.call("POST", "/api/v1/music-records", user=IVANOV, json=body), 403, "FORBIDDEN")

    def test_patch_record(self):
        self.assertEqual(self.ok(self.call("PATCH", f"/api/v1/music-records/{SONG1}", user=OPER, json={"title": "Рассвет (ремастер)"}))["title"], "Рассвет (ремастер)")
        self.assertIsNone(self.ok(self.call("PATCH", f"/api/v1/music-records/{SONG1}", user=OPER, json={"albumId": None}))["albumId"])
        self.assertEqual(self.ok(self.call("PATCH", f"/api/v1/music-records/{SONG1}", user=OPER, json={"albumId": ALBUM2, "durationSeconds": 222}))["durationSeconds"], 222)
        self.assertEqual(self.ok(self.call("PATCH", f"/api/v1/music-records/{ALBUM1}", user=ADMIN, json={"genre": "Фолк", "releaseYear": 2023}))["genre"], "Фолк")
        self.assertEqual(self.ok(self.call("PATCH", f"/api/v1/music-records/{ARTIST1}", user=ADMIN, json={"title": "Север"}))["title"], "Север")

    def test_patch_validation_and_errors(self):
        self.err(self.call("PATCH", f"/api/v1/music-records/{SONG1}", user=OPER, json={}), 400, "VALIDATION_ERROR")
        self.err(self.call("PATCH", f"/api/v1/music-records/{SONG1}", user=OPER, json={"type": "ALBUM"}), 400, "VALIDATION_ERROR")
        self.err(self.call("PATCH", f"/api/v1/music-records/{ARTIST1}", user=OPER, json={"genre": "Рок"}), 400, "VALIDATION_ERROR")
        self.err(self.call("PATCH", f"/api/v1/music-records/{ALBUM1}", user=OPER, json={"durationSeconds": 10}), 400, "VALIDATION_ERROR")
        self.err(self.call("PATCH", f"/api/v1/music-records/{SONG1}", user=OPER, json={"artistId": None}), 400, "VALIDATION_ERROR")
        self.err(self.call("PATCH", f"/api/v1/music-records/{SONG1}", user=OPER, json={"title": ""}), 400, "VALIDATION_ERROR")
        self.err(self.call("PATCH", f"/api/v1/music-records/{MISSING}", user=OPER, json={"title": "T"}), 404, "NOT_FOUND")
        self.err(self.call("PATCH", f"/api/v1/music-records/{SONG1}", user=OPER, json={"albumId": ARTIST1}), 409, "INVALID_REFERENCE_TYPE")
        self.err(self.call("PATCH", f"/api/v1/music-records/{SONG1}", user=IVANOV, json={"title": "T"}), 403, "FORBIDDEN")

    def test_delete_rules(self):
        self.err(self.call("DELETE", f"/api/v1/music-records/{ARTIST1}", user=OPER), 409, "ARTIST_HAS_ALBUMS")
        self.err(self.call("DELETE", f"/api/v1/music-records/{ALBUM1}", user=OPER), 409, "ALBUM_HAS_SONGS")
        # исполнитель без альбомов, но с песней
        artist = self.ok(self.call("POST", "/api/v1/music-records", user=OPER, json={"type": "ARTIST", "title": "Соло"}), 201)
        song = self.ok(self.call("POST", "/api/v1/music-records", user=OPER, json={
            "type": "SONG", "title": "Одна", "artistId": artist["id"], "genre": "Рок", "releaseYear": 2020, "durationSeconds": 90}), 201)
        self.err(self.call("DELETE", f"/api/v1/music-records/{artist['id']}", user=OPER), 409, "RECORD_HAS_DEPENDENCIES")
        self.assertTrue(self.ok(self.call("DELETE", f"/api/v1/music-records/{song['id']}", user=OPER))["deleted"])
        self.assertTrue(self.ok(self.call("DELETE", f"/api/v1/music-records/{artist['id']}", user=ADMIN))["deleted"])
        self.err(self.call("GET", f"/api/v1/music-records/{artist['id']}"), 404, "NOT_FOUND")
        self.err(self.call("DELETE", f"/api/v1/music-records/{MISSING}", user=OPER), 404, "NOT_FOUND")
        self.err(self.call("DELETE", f"/api/v1/music-records/{SONG1}", user=IVANOV), 403, "FORBIDDEN")

    def test_deleting_song_and_album_removes_favorites_and_ratings(self):
        self.assertEqual(len(self.ok(self.call("GET", "/api/v1/favorites", user=IVANOV))), 2)
        self.ok(self.call("DELETE", f"/api/v1/music-records/{SONG1}", user=OPER))
        self.assertEqual([f["id"] for f in self.ok(self.call("GET", "/api/v1/favorites", user=IVANOV))], [SONG2])
        self.ok(self.call("DELETE", f"/api/v1/music-records/{SONG3}", user=OPER))
        self.ok(self.call("DELETE", f"/api/v1/music-records/{ALBUM2}", user=OPER))     # у альбома есть оценка
        self.err(self.call("GET", f"/api/v1/music-records/{ALBUM2}/rating"), 404, "NOT_FOUND")


# =============================================================== оценки
class RatingTests(ApiTestCase):
    def test_guest_sees_rating(self):
        data = self.ok(self.call("GET", f"/api/v1/music-records/{ALBUM1}/rating"))
        self.assertEqual((data["positivePercent"], data["voteCount"]), (66.67, 3))
        self.err(self.call("GET", f"/api/v1/music-records/{SONG1}/rating"), 409, "NOT_AN_ALBUM")
        self.err(self.call("GET", f"/api/v1/music-records/{MISSING}/rating"), 404, "NOT_FOUND")

    def test_one_vote_per_user_can_be_changed(self):
        self.assertEqual(self.ok(self.call("PUT", f"/api/v1/music-records/{ALBUM1}/rating", user=IVANOV, json={"value": "NEGATIVE"}))["value"], "NEGATIVE")
        data = self.ok(self.call("GET", f"/api/v1/music-records/{ALBUM1}/rating"))
        self.assertEqual((data["positivePercent"], data["voteCount"]), (33.33, 3))   # голос изменён, не добавлен

    def test_new_vote_and_delete(self):
        album = self.ok(self.call("POST", "/api/v1/music-records", user=OPER, json={
            "type": "ALBUM", "title": "Без оценок", "artistId": ARTIST1, "genre": "Рок", "releaseYear": 2026}), 201)
        path = f"/api/v1/music-records/{album['id']}/rating"
        self.assertEqual(self.ok(self.call("GET", path))["voteCount"], 0)
        self.ok(self.call("PUT", path, user=IVANOV, json={"value": "POSITIVE"}))
        self.assertEqual(self.ok(self.call("GET", path))["positivePercent"], 100)
        self.assertTrue(self.ok(self.call("DELETE", path, user=IVANOV))["deleted"])
        self.err(self.call("DELETE", path, user=IVANOV), 404, "RATING_NOT_FOUND")
        self.assertEqual(self.ok(self.call("GET", path))["voteCount"], 0)

    def test_rating_errors(self):
        path = f"/api/v1/music-records/{ALBUM1}/rating"
        self.err(self.call("PUT", path, user=IVANOV, json={"value": "GOOD"}), 400, "VALIDATION_ERROR")
        self.err(self.call("PUT", path, user=IVANOV, json={}), 400, "VALIDATION_ERROR")
        self.err(self.call("PUT", f"/api/v1/music-records/{SONG1}/rating", user=IVANOV, json={"value": "POSITIVE"}), 409, "NOT_AN_ALBUM")
        self.err(self.call("PUT", f"/api/v1/music-records/{MISSING}/rating", user=IVANOV, json={"value": "POSITIVE"}), 404, "NOT_FOUND")
        self.err(self.call("PUT", path, json={"value": "POSITIVE"}), 401, "UNAUTHORIZED")
        self.err(self.call("PUT", path, user=OPER, json={"value": "POSITIVE"}), 403, "FORBIDDEN")
        self.err(self.call("DELETE", path, user=ADMIN), 403, "FORBIDDEN")


# =============================================================== избранное
class FavoriteTests(ApiTestCase):
    def test_each_user_has_own_list(self):
        self.sign_in(ANNA, PAVEL)
        self.assertEqual(sorted(f["title"] for f in self.ok(self.call("GET", "/api/v1/favorites", user=IVANOV))), ["Окна", "Рассвет"])
        self.assertEqual([f["title"] for f in self.ok(self.call("GET", "/api/v1/favorites", user=ANNA))], ["Рассвет"])
        self.assertEqual(self.ok(self.call("GET", "/api/v1/favorites", user=PAVEL)), [])

    def test_add_and_delete(self):
        self.assertTrue(self.ok(self.call("POST", "/api/v1/favorites", user=IVANOV, json={"recordId": SONG4}), 201)["created"])
        self.err(self.call("POST", "/api/v1/favorites", user=IVANOV, json={"recordId": SONG4}), 409, "ALREADY_IN_FAVORITES")
        favorites = self.ok(self.call("GET", "/api/v1/favorites", user=IVANOV))
        self.assertIn(SONG4, [f["id"] for f in favorites])
        self.assertIsNone([f for f in favorites if f["id"] == SONG4][0]["albumId"])
        self.assertTrue(self.ok(self.call("DELETE", f"/api/v1/favorites/{SONG4}", user=IVANOV))["deleted"])
        self.err(self.call("DELETE", f"/api/v1/favorites/{SONG4}", user=IVANOV), 404, "FAVORITE_NOT_FOUND")

    def test_errors(self):
        self.err(self.call("POST", "/api/v1/favorites", user=IVANOV, json={"recordId": ALBUM1}), 409, "NOT_A_SONG")
        self.err(self.call("POST", "/api/v1/favorites", user=IVANOV, json={"recordId": MISSING}), 404, "NOT_FOUND")
        self.err(self.call("POST", "/api/v1/favorites", user=IVANOV, json={"recordId": "bad"}), 400, "VALIDATION_ERROR")
        self.err(self.call("POST", "/api/v1/favorites", user=IVANOV, json={}), 400, "VALIDATION_ERROR")
        self.err(self.call("DELETE", "/api/v1/favorites/bad", user=IVANOV), 400, "VALIDATION_ERROR")
        self.err(self.call("GET", "/api/v1/favorites"), 401, "UNAUTHORIZED")
        self.err(self.call("GET", "/api/v1/favorites", user=OPER), 403, "FORBIDDEN")
        self.err(self.call("DELETE", f"/api/v1/favorites/{SONG1}", user=ADMIN), 403, "FORBIDDEN")


# =============================================================== реклама
def when(days):
    return (datetime.now(timezone.utc) + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


class AdTests(ApiTestCase):
    new_ad = staticmethod(lambda **extra: {"title": "Новая реклама", "materialUrl": "https://example.com/a.png",
                                           "targetUrl": "https://example.com/go", "startAt": when(-1), "endAt": when(10), **extra})

    def test_active_list_is_public(self):
        ads = self.ok(self.call("GET", "/api/v1/advertisements/active"))
        self.assertEqual([a["id"] for a in ads], [AD_ACTIVE])
        self.assertNotIn("status", ads[0])

    def test_staff_sees_all_with_computed_status(self):
        ads = {a["id"]: a["status"] for a in self.ok(self.call("GET", "/api/v1/advertisements", user=OPER))}
        self.assertEqual(ads, {AD_ACTIVE: "ACTIVE", AD_SCHEDULED: "SCHEDULED", AD_ENDED: "ENDED"})
        self.err(self.call("GET", "/api/v1/advertisements", user=IVANOV), 403, "FORBIDDEN")
        self.err(self.call("GET", "/api/v1/advertisements"), 401, "UNAUTHORIZED")

    def test_create_statuses(self):
        active = self.ok(self.call("POST", "/api/v1/advertisements", user=OPER, json=self.new_ad()), 201)
        self.assertEqual(active["status"], "ACTIVE")
        future = self.ok(self.call("POST", "/api/v1/advertisements", user=ADMIN, json=self.new_ad(startAt=when(5), endAt=when(9))), 201)
        self.assertEqual(future["status"], "SCHEDULED")
        self.assertIn(active["id"], [a["id"] for a in self.ok(self.call("GET", "/api/v1/advertisements/active"))])
        self.assertNotIn(future["id"], [a["id"] for a in self.ok(self.call("GET", "/api/v1/advertisements/active"))])

    def test_create_validation(self):
        cases = [
            ({}, ["title", "materialUrl", "targetUrl", "startAt", "endAt"]),
            (self.new_ad(endAt=when(-5)), ["endAt"]),
            (self.new_ad(materialUrl="ftp://x"), ["materialUrl"]),
            (self.new_ad(targetUrl="не ссылка"), ["targetUrl"]),
            (self.new_ad(startAt="вчера"), ["startAt"]),
            (self.new_ad(title="  "), ["title"]),
        ]
        for body, fields in cases:
            with self.subTest(fields=fields):
                response = self.call("POST", "/api/v1/advertisements", user=OPER, json=body)
                self.err(response, 400, "VALIDATION_ERROR")
                self.assertEqual(self.fields(response), fields)

    def test_patch_ad(self):
        data = self.ok(self.call("PATCH", f"/api/v1/advertisements/{AD_SCHEDULED}", user=OPER, json={"title": "Другое название"}))
        self.assertEqual((data["title"], data["status"]), ("Другое название", "SCHEDULED"))
        moved = self.ok(self.call("PATCH", f"/api/v1/advertisements/{AD_SCHEDULED}", user=OPER, json={"startAt": when(-1), "endAt": when(3)}))
        self.assertEqual(moved["status"], "ACTIVE")
        self.err(self.call("PATCH", f"/api/v1/advertisements/{AD_SCHEDULED}", user=OPER, json={"endAt": when(-100)}), 400, "VALIDATION_ERROR")
        self.err(self.call("PATCH", f"/api/v1/advertisements/{AD_SCHEDULED}", user=OPER, json={}), 400, "VALIDATION_ERROR")
        self.err(self.call("PATCH", f"/api/v1/advertisements/{AD_SCHEDULED}", user=OPER, json={"status": "ENDED"}), 400, "VALIDATION_ERROR")
        self.err(self.call("PATCH", f"/api/v1/advertisements/{MISSING}", user=OPER, json={"title": "T"}), 404, "NOT_FOUND")
        self.err(self.call("PATCH", f"/api/v1/advertisements/{AD_ACTIVE}", user=IVANOV, json={"title": "T"}), 403, "FORBIDDEN")

    def test_end_ad(self):
        self.assertTrue(self.ok(self.call("DELETE", f"/api/v1/advertisements/{AD_ACTIVE}", user=OPER))["ended"])
        self.assertEqual(self.ok(self.call("GET", "/api/v1/advertisements/active")), [])
        status = {a["id"]: a["status"] for a in self.ok(self.call("GET", "/api/v1/advertisements", user=OPER))}
        self.assertEqual(status[AD_ACTIVE], "ENDED")   # запись осталась в базе
        # завершённое вручную размещение не «оживает» при изменении периода
        again = self.ok(self.call("PATCH", f"/api/v1/advertisements/{AD_ACTIVE}", user=OPER, json={"endAt": when(500)}))
        self.assertEqual(again["status"], "ENDED")
        self.err(self.call("DELETE", f"/api/v1/advertisements/{MISSING}", user=OPER), 404, "NOT_FOUND")
        self.err(self.call("DELETE", f"/api/v1/advertisements/{AD_SCHEDULED}", user=IVANOV), 403, "FORBIDDEN")


# =============================================================== middleware
class MiddlewareTests(ApiTestCase):
    def test_every_route_has_access_rule(self):
        for rule in self.app.url_map.iter_rules():
            if rule.endpoint != "static":
                self.assertIn(rule.endpoint, ACCESS, f"нет правила доступа для {rule.endpoint}")

    def test_access_matrix(self):
        """403: каждый защищённый метод закрыт для ролей, которых нет в его правиле; 401 без входа."""
        users = {"USER": IVANOV, "OPERATOR": OPER, "ADMIN": ADMIN}
        sample = {"record_id": SONG1, "account_id": ANNA, "ad_id": AD_SCHEDULED}
        checked = 0
        for rule in self.app.url_map.iter_rules():
            policy = ACCESS.get(rule.endpoint)
            if rule.endpoint == "static" or policy in ("public", "guest"):
                continue
            path = re.sub(r"<(\w+)>", lambda m: sample[m.group(1)], rule.rule)
            method = sorted(rule.methods - {"HEAD", "OPTIONS"})[0]
            self.err(self.call(method, path, json={}), 401, "UNAUTHORIZED")
            allowed = users if policy == "any_auth" else {r: u for r, u in users.items() if r in policy}
            for role, user in users.items():
                if role not in allowed:
                    with self.subTest(endpoint=rule.endpoint, role=role):
                        self.err(self.call(method, path, user=user, json={}), 403, "FORBIDDEN")
                        checked += 1
        self.assertGreater(checked, 20)

    def test_too_many_requests(self):
        limited = create_app({"DATABASE_URL": TEST_URL, "RATE_LIMIT_PER_MINUTE": 3}).test_client()
        reset_rate_limiter()
        for _ in range(3):
            self.assertEqual(limited.get("/api/v1/music-records").status_code, 200)
        response = limited.get("/api/v1/music-records")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.get_json()["error"]["code"], "TOO_MANY_REQUESTS")
        self.assertGreaterEqual(int(response.headers["Retry-After"]), 1)
        # лимит действует на все методы, в том числе на защищённые и на ошибочные запросы
        self.assertEqual(limited.get("/api/v1/account").status_code, 429)
        reset_rate_limiter()
        self.assertEqual(limited.get("/api/v1/music-records").status_code, 200)

    def test_unknown_url_and_method(self):
        self.err(self.call("GET", "/api/v1/unknown"), 404, "NOT_FOUND")
        self.err(self.call("PUT", "/api/v1/music-records"), 405, "METHOD_NOT_ALLOWED")

    def test_database_failure_gives_internal_error(self):
        broken = create_app({"DATABASE_URL": f"{PG}/no_such_database"}).test_client()
        response = broken.get("/api/v1/music-records")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.get_json()["error"]["code"], "INTERNAL_ERROR")


# =============================================================== задача ЛР №3
class DatesTests(ApiTestCase):
    def test_days_between(self):
        for first, second, days in [("01.01.2024", "15.03.2024", 74), ("15.03.2024", "01.01.2024", 74),
                                    ("28.02.2024", "01.03.2024", 2), ("28.02.2023", "01.03.2023", 1), ("01.01.2024", "01.01.2024", 0)]:
            with self.subTest(first=first, second=second):
                data = self.ok(self.call("POST", "/api/v1/dates/days-between", json={"firstDate": first, "secondDate": second}))
                self.assertEqual(data["days"], days)

    def test_invalid_dates(self):
        response = self.call("POST", "/api/v1/dates/days-between", json={"firstDate": "29.02.2023", "secondDate": "abc"})
        self.err(response, 400, "VALIDATION_ERROR")
        self.assertEqual(self.fields(response), ["firstDate", "secondDate"])


# =============================================================== база данных
class DatabaseConstraintTests(ApiTestCase):
    def run_sql(self, sql):
        with psycopg.connect(TEST_URL) as conn:
            conn.execute(sql)

    def test_constraints_and_triggers(self):
        bad = [
            f"INSERT INTO catalog.ratings (account_id, record_id, value) VALUES ('{IVANOV}', '{SONG1}', 'POSITIVE')",
            f"INSERT INTO catalog.ratings (account_id, record_id, value) VALUES ('{ANNA}', '{ALBUM2}', 'MAYBE')",
            f"INSERT INTO catalog.ratings (account_id, record_id, value) VALUES ('{ANNA}', '{ALBUM2}', 'POSITIVE')",       # вторая оценка
            f"INSERT INTO catalog.favorites (account_id, record_id) VALUES ('{IVANOV}', '{ALBUM1}')",
            f"INSERT INTO catalog.favorites (account_id, record_id) VALUES ('{IVANOV}', '{SONG1}')",                       # повтор
            f"UPDATE catalog.music_records SET type = 'ALBUM' WHERE id = '{SONG1}'",
            f"UPDATE catalog.music_records SET artist_id = '{ALBUM1}' WHERE id = '{SONG1}'",
            f"UPDATE catalog.music_records SET album_id = '{ARTIST1}' WHERE id = '{SONG1}'",
            "INSERT INTO catalog.music_records (type, title) VALUES ('SONG', 'Без полей')",
            "INSERT INTO catalog.music_records (type, title, genre) VALUES ('ARTIST', 'Лишнее поле', 'Рок')",
            f"DELETE FROM catalog.music_records WHERE id = '{ARTIST1}'",
            "INSERT INTO auth.accounts (email, password_hash, full_name, role) VALUES ('Big@Case.co', 'x', 'N', 'USER')",
            "INSERT INTO auth.accounts (email, password_hash, full_name, role) VALUES ('a@a.co', 'x', 'N', 'BOSS')",
            "INSERT INTO auth.accounts (email, password_hash, full_name, role) VALUES ('ivanov@music.example', 'x', 'N', 'USER')",
            f"INSERT INTO catalog.advertisements (title, material_url, target_url, start_at, end_at, created_by) "
            f"VALUES ('T', 'u', 'u', now(), now() - interval '1 day', '{OPER}')",
        ]
        for sql in bad:
            with self.subTest(sql=sql[:90]):
                with self.assertRaises(psycopg.errors.Error):
                    self.run_sql(sql)


# =============================================================== документация
class OpenApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "openapi.yaml"), encoding="utf-8") as file:
            cls.spec = yaml.safe_load(file)

    def test_valid_openapi_document(self):
        try:
            from openapi_spec_validator import validate
        except ImportError:
            self.skipTest("openapi-spec-validator не установлен")
        validate(self.spec)

    def test_documented_operations_match_routes(self):
        app = create_app({"DATABASE_URL": TEST_URL})
        routes = set()
        for rule in app.url_map.iter_rules():
            if rule.endpoint in ("static", "docs.openapi_yaml", "docs.swagger_ui"):
                continue
            path = re.sub(r"<(\w+)>", r"{\1}", rule.rule)
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                routes.add((method.lower(), path))
        documented = {(method, path) for path, ops in self.spec["paths"].items() for method in ops
                      if method in ("get", "post", "put", "patch", "delete")}
        self.assertEqual(routes - documented, set(), "не описаны в openapi.yaml")
        self.assertEqual(documented - routes, set(), "описаны, но не реализованы")

    def test_each_operation_is_described(self):
        for path, ops in self.spec["paths"].items():
            for method, op in ops.items():
                with self.subTest(op=f"{method} {path}"):
                    self.assertTrue(op.get("summary") and op.get("description"))
                    self.assertTrue(any(code.startswith("2") for code in op["responses"]))
                    self.assertIn("tags", op)


if __name__ == "__main__":
    unittest.main()
