"""Offline WeRead selection and privacy checks."""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import update_reading as reading


def book(book_id, **fields):
    return {"bookId": book_id, "title": f"书 {book_id}", "author": "作者", "category": "文学", "secret": 0,
            "cover": f"https://cdn.weread.qq.com/t6_{book_id}.jpg", "deepLink": "https://weread.qq.com/book-detail",
            "readUpdateTime": 1704038400, **fields}


class TestReading(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.object(reading, "ROOT", self.root))
        self.original = {"year": 2025, "current": [{"title": "旧书", "cover": "/assets/reading/8.jpg"}]}
        (self.root / "_data").mkdir()
        reading.save(self.original)
        self.shelf = {"books": [book(1), book(2, readUpdateTime=0), book(3, secret="1"),
                                book(4, category="少儿文学"), book(5, category="教育学习"),
                                book(6, secret=None), book("../7"), book(8, category="童书-漫画")]}
        self.annual = {"totalReadTime": 7200,
                       "readStat": [{"stat": "读过", "counts": "10本"}, {"stat": "读完", "counts": "2本"},
                                    {"stat": "阅读", "counts": "4天"}],
                       "readLongest": [{"book": book(3, secret=1), "readTime": 3000},
                                       {"album": {"albumId": "1"}, "readTime": 600},
                                       {"book": book("2"), "readTime": 5010}]}
        self.responses = {"/shelf/sync": self.shelf, "/readdata/detail": self.annual,
                          "/book/readinfo": {"readingTime": 8160},
                          "/review/list": {"deepVRecommendValue": 911, "deepVUniqueCount": 1157,
                                           "reviews": [{"content": "raw text"}]}}
        self.api = self.enterContext(mock.patch.object(
            reading, "call", side_effect=lambda key, name, **params: self.responses[name]))
        self.fetch = self.enterContext(mock.patch.object(reading.urllib.request, "urlopen",
                                                         side_effect=AssertionError("unexpected download")))

    def test_stats_only_never_fetches_or_changes_shelf(self):
        reading.refresh("test")
        self.api.assert_called_once_with("test", "/readdata/detail", mode="annually")
        saved = reading.snapshot()
        self.assertEqual(saved["current"], self.original["current"])
        self.assertEqual((saved["read"], saved["finished"], saved["days"], saved["hours"]), ("10本", "2本", "4天", 2))
        self.assertNotIn("readLongest", saved)

    def test_invalid_stats_leave_file_unchanged(self):
        for field in ("totalReadTime", "readStat"):
            with mock.patch.dict(self.annual, {field: None}), self.assertRaises(reading.ReadingError):
                reading.refresh("test")
            self.assertEqual(reading.snapshot(), self.original)

    def test_sync_reuses_only_saved_annual_fields_and_refreshes_public_books(self):
        saved = {"year": 2025, "updated": "2025-12-31", "read": "12本", "finished": "3本",
                 "days": "60天", "hours": 42}
        reading.save({**self.original, **saved, "private": "not for publication"})
        self.shelf["books"] = [book(8)]
        self.fetch.side_effect = [io.BytesIO(b"\xff\xd8\xff\xd9")]
        self.annual["readStat"] = [{"stat": "读过", "counts": "1本"}]
        with mock.patch.object(sys, "argv", ["update_reading.py", "sync"]), \
             mock.patch.object(reading, "api_key", return_value="test"), \
             mock.patch("sys.stderr", new_callable=io.StringIO) as warning, \
             mock.patch("sys.stdout", new_callable=io.StringIO):
            reading.main()
        data = reading.snapshot()
        self.assertEqual(data.pop("current")[0]["reading_time"], "2 小时 16 分钟")
        self.assertEqual(data, saved)
        self.assertIn("2025-12-31", warning.getvalue())

    def test_sync_fallback_does_not_bypass_visibility_or_api_errors(self):
        saved = {**self.original, "updated": "2025-12-31", "read": "1本", "finished": "0本",
                 "days": "", "hours": 0}
        reading.save(saved)
        self.annual["readStat"] = []
        self.shelf["books"] = [book(8, secret=1)]
        with self.assertRaisesRegex(reading.ReadingError, "不在可展示列表"):
            reading.select("test", ["8"], sync=True, allow_saved_annual=True)
        self.api.assert_called_once_with("test", "/shelf/sync")
        self.shelf["books"] = [book(8)]
        with mock.patch.object(reading, "annual", side_effect=reading.ReadingError("offline")):
            with self.assertRaisesRegex(reading.ReadingError, "offline"):
                reading.select("test", ["8"], sync=True, allow_saved_annual=True)
        with self.assertRaisesRegex(reading.ReadingError, "年度统计不完整"):
            reading.select("test", ["8"], sync=True)  # Manual selection remains strict.
        self.assertEqual(reading.snapshot(), saved)
        self.fetch.assert_not_called()

    def test_sync_requires_valid_dated_snapshot_if_totals_are_missing(self):
        self.shelf["books"] = [book(8)]
        self.annual["totalReadTime"] = None
        saved = {**self.original, "updated": "2025-12-31", "read": "1本", "finished": "0本",
                 "days": "", "hours": 0}
        for bad in (self.original, {**saved, "year": 2024}, {**saved, "updated": "invalid"},
                    {**saved, "finished": None}, {**saved, "hours": -1}):
            with self.subTest(snapshot=bad):
                reading.save(bad)
                with self.assertRaisesRegex(reading.ReadingError, "年度统计不完整"):
                    reading.select("test", ["8"], sync=True, allow_saved_annual=True)
                self.assertEqual(reading.snapshot(), bad)

    def test_candidates_are_private_ranked_and_not_limited_to_recent(self):
        stats, rows = reading.candidates("test")
        self.assertEqual([row["id"] for row in rows], ["2", "1"])
        self.assertEqual(reading.duration(rows[0]["annual"]), "1 小时 23 分钟")
        self.assertEqual(reading.duration(rows[1]["annual"]), "—")
        self.assertEqual(rows[1]["last_read"], "2024-01-01")
        self.assertNotIn("readLongest", stats)
        self.assertEqual(reading.snapshot(), self.original)
        self.assertFalse((self.root / "assets").exists())

    def test_single_book_total_is_not_annual_or_missing_zero(self):
        self.responses["/book/readinfo"] = {"readDetail": {"totalReadingTime": 8000}}
        self.assertEqual(reading.book_time("test", "2"), 8000)
        self.api.assert_called_once_with("test", "/book/readinfo", bookId="2")
        self.responses["/book/readinfo"] = {}
        self.assertIsNone(reading.book_time("test", "1"))
        self.responses["/book/readinfo"] = {"readingTime": 0}
        self.assertEqual(reading.book_time("test", "1"), 0)

    def test_select_rechecks_visibility_and_rejects_invalid_choices(self):
        for ids in ([], ["1", "1"], ["1", "3"], ["4"], ["6"], ["../7"], ["9"]):
            with self.subTest(ids=ids), self.assertRaises(reading.ReadingError):
                reading.select("test", ids)
        self.assertEqual(reading.snapshot(), self.original)

    def test_only_selected_public_fields_and_covers_are_written_in_order(self):
        self.fetch.side_effect = [io.BytesIO(b"\xff\xd8\xff\xd9"), io.BytesIO(b"\xff\xd8\xff\xd9")]
        reading.select("test", ["2", "1"])
        published = reading.snapshot()["current"]
        self.assertEqual([entry["title"] for entry in published], ["书 2", "书 1"])
        self.assertEqual(set(published[0]), {"id", "title", "author", "cover", "link", "finished",
                                             "reading_time", "recommend_percent", "reviewers"})
        self.assertEqual(published[0]["reading_time"], "2 小时 16 分钟")
        self.assertEqual(published[0]["recommend_percent"], "91.1%")
        self.assertEqual(published[0]["reviewers"], 1157)
        self.assertEqual(self.fetch.call_count, 2)
        self.assertEqual(sorted(path.name for path in (self.root / "assets/reading").iterdir()), ["1.jpg", "2.jpg"])
        reading.refresh("test")
        self.assertEqual(reading.snapshot()["current"], published)

    def test_large_shelf_keeps_notes_with_book_not_position(self):
        ids = [str(number) for number in range(1, 9)]
        self.shelf["books"] = [book(book_id, finishReading=1) for book_id in ids]
        self.fetch.side_effect = [io.BytesIO(b"\xff\xd8\xff\xd9") for _ in ids]
        notes = {"8": {"review": "  书评\n第二段 ", "recommendation": "推荐给朋友", "last_read": "private"}}
        reading.select("test", ids, notes=notes)
        self.assertEqual(len(reading.snapshot()["current"]), 8)
        self.api.reset_mock()
        reading.select("test", ids[::-1])
        self.assertEqual(self.api.call_count, 2)
        published = reading.snapshot()["current"]
        self.assertEqual([entry["id"] for entry in published], ids[::-1])
        self.assertEqual(published[0]["review"], "书评\n第二段")
        self.assertEqual(published[0]["recommendation"], "推荐给朋友")
        self.assertTrue(published[0]["finished"])
        self.assertNotIn("last_read", published[0])
        self.assertNotIn("review", published[-1])
        reading.select("test", ["8"], notes={"8": {"recommendation": "", "review": ""}})
        saved = reading.snapshot()["current"]
        self.assertEqual(len(saved), 1)
        self.assertNotIn("review", saved[0])
        self.assertNotIn("recommendation", saved[0])

    def test_sync_legacy_entry_preserves_editorial_content_but_not_raw_api_data(self):
        self.original["current"][0].update(review="个人书评", reader_summary="摘要", last_read="private")
        reading.save(self.original)
        self.shelf["books"] = [book(8)]
        self.fetch.side_effect = [io.BytesIO(b"\xff\xd8\xff\xd9")]
        reading.select("test", ["8"], sync=True)
        self.responses["/book/readinfo"]["readingTime"] = 9600
        self.responses["/review/list"]["deepVRecommendValue"] = 815
        reading.select("test", ["8"], sync=True)
        entry = reading.snapshot()["current"][0]
        self.assertEqual(entry["id"], "8")
        self.assertEqual(entry["reading_time"], "2 小时 40 分钟")
        self.assertEqual(entry["recommend_percent"], "81.5%")
        self.assertEqual(entry["review"], "个人书评")
        self.assertEqual(entry["reader_summary"], "摘要")
        self.assertNotIn("last_read", entry)

    def test_missing_time_or_invalid_score_is_not_a_zero_or_recommendation(self):
        self.responses["/book/readinfo"] = {}
        for rating in ({}, {"deepVRecommendValue": 811, "deepVUniqueCount": 0},
                       {"deepVRecommendValue": 1200, "deepVUniqueCount": 12}):
            self.responses["/review/list"] = rating
            self.assertEqual(reading.book_details("test", "1"), {})

    def test_failed_details_do_not_overwrite_existing_notes_or_download_to_site(self):
        self.fetch.side_effect = [io.BytesIO(b"\xff\xd8\xff\xd9")]
        with mock.patch.object(reading, "book_details", side_effect=reading.ReadingError("offline")):
            with self.assertRaises(reading.ReadingError):
                reading.select("test", ["1"], sync=True)
        self.assertEqual(reading.snapshot(), self.original)
        self.assertFalse((self.root / "assets").exists())

    def test_failed_second_cover_does_not_leave_partial_selection(self):
        self.fetch.side_effect = [io.BytesIO(b"\xff\xd8\xff\xd9"), OSError(), io.BytesIO(b"<html>")]
        with self.assertRaises(reading.ReadingError):
            reading.select("test", ["1", "2"])
        self.assertEqual(reading.snapshot(), self.original)
        self.assertFalse((self.root / "assets").exists())


class TestLocalKey(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (root / "tools").mkdir()
        self.enterContext(mock.patch.object(reading, "ROOT", root))
        self.enterContext(mock.patch.dict(reading.os.environ, {"WEREAD_API_KEY": ""}))

    def test_environment_takes_priority_over_local_file(self):
        self.assertEqual(reading.api_key(), "")
        reading.local_key_path().write_bytes(b"not a usable key")
        reading.os.environ["WEREAD_API_KEY"] = " temporary "
        self.assertEqual(reading.api_key(), "temporary")

    @unittest.skipUnless(sys.platform == "win32", "Windows DPAPI only")
    def test_windows_key_round_trip_and_replacement(self):
        for value in ("wrk-offline-example", "wrk-offline-replacement"):
            reading.configure_key(value)
            self.assertNotIn(value.encode(), reading.local_key_path().read_bytes())
            self.assertEqual(reading.api_key(), value)
        with self.assertRaises(reading.ReadingError):
            reading.configure_key("")
        self.assertEqual(reading.api_key(), "wrk-offline-replacement")


class TestGateway(unittest.TestCase):
    def test_key_is_not_sent_in_body_and_missing_key_does_not_call_api(self):
        with mock.patch.object(reading.urllib.request, "urlopen", return_value=io.BytesIO(b'{"books":[]}')) as send:
            with self.assertRaises(reading.ReadingError):
                reading.call("", "/shelf/sync")
            send.assert_not_called()
            reading.call("test", "/shelf/sync")
            request = send.call_args.args[0]
            self.assertEqual(request.full_url, reading.API)
            self.assertEqual(request.get_header("Authorization"), "Bearer test")
            self.assertEqual(json.loads(request.data), {"api_name": "/shelf/sync", "skill_version": reading.SKILL_VERSION})
