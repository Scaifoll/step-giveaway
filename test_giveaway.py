import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import db


class GiveawayTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(db, "DB_PATH", str(Path(folder.name) / "test.db")))
        await db.init_db()
        self.first = await db.create_giveaway("A", "First draw")
        self.second = await db.create_giveaway("B", "Next draw")

    async def test_duplicate_is_scoped_to_draw(self):
        for draw in (self.first, self.second):
            self.assertTrue(await db.add_entry(draw, 1, "demo", "Demo"))
            self.assertFalse(await db.add_entry(draw, 1, "new_name", "Demo"))
            self.assertEqual(await db.count_entries(draw), 1)
            self.assertEqual((await db.pick_winner(draw))["user_id"], 1)

    async def test_switch_and_close(self):
        await db.set_active(self.first)
        await db.set_active(self.second)
        self.assertFalse((await db.get_giveaway(self.first))["is_active"])
        self.assertEqual((await db.get_active_giveaway())["id"], self.second)
        await db.close_giveaway(self.second)
        self.assertIsNone(await db.get_active_giveaway())
        self.assertIsNone(await db.pick_winner(self.second))
