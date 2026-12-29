"""Unit tests for RiddleBot riddle setup, storage, and UI view."""

from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import discord

from src.cogs.riddle import RiddleCog
from src.services.storage import StorageService
from src.ui.riddle_views import RiddleConfigModal, RiddleView
from src.utils.riddle import (
    RIDDLE_TYPE_CLASSIC,
    RIDDLE_TYPE_DOUBLE_DEF,
    format_answer_enumeration,
    format_riddle_display,
)


class TestRiddleStorage(unittest.IsolatedAsyncioTestCase):
    """Tests for StorageService handling riddles, clues, and targets."""

    async def asyncSetUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage = StorageService(guilds_dir=Path(self.temp_dir.name))

    async def asyncTearDown(self) -> None:
        self.temp_dir.cleanup()

    async def test_default_guild_data(self) -> None:
        guild_id = 12345
        data = await self.storage.get_guild_data(guild_id)
        self.assertEqual(data.get("riddle_type"), RIDDLE_TYPE_CLASSIC)
        self.assertEqual(data.get("definition"), "")
        self.assertEqual(data.get("definition_2"), "")
        self.assertEqual(data.get("indicators"), "")
        self.assertEqual(data.get("fodder"), "")
        self.assertNotIn("par", data)

    async def test_legacy_guild_json_backward_compatibility(self) -> None:
        guild_id = 54321
        legacy_path = Path(self.temp_dir.name) / f"{guild_id}.json"
        legacy_path.write_text(
            json.dumps(
                {
                    "riddle_text": "Old riddle",
                    "riddle_answer": "old",
                    "definition": "Old def",
                    "indicators": "Old ind",
                    "fodder": "Old fod",
                    "par": 3,
                }
            ),
            encoding="utf-8",
        )

        data = await self.storage.get_guild_data(guild_id)
        self.assertEqual(data["riddle_type"], RIDDLE_TYPE_CLASSIC)
        self.assertEqual(data["definition_2"], "")
        self.assertEqual(data["definition"], "Old def")
        self.assertNotIn("par", data)

    async def test_set_riddle_double_definition_and_mode_switching(self) -> None:
        guild_id = 88888
        await self.storage.set_riddle(
            guild_id=guild_id,
            text="Old classic",
            answer="tween",
            definition="9-12",
            indicators="- and +",
            fodder="12, 55, n",
            riddle_type=RIDDLE_TYPE_CLASSIC,
        )

        await self.storage.set_riddle(
            guild_id=guild_id,
            text="Petit bateau, palindrome",
            answer="kayak",
            definition="Petit bateau",
            definition_2="palindrome",
            indicators="should be cleared",
            fodder="should be cleared",
            riddle_type=RIDDLE_TYPE_DOUBLE_DEF,
        )
        data = await self.storage.get_guild_data(guild_id)
        self.assertEqual(data["riddle_type"], RIDDLE_TYPE_DOUBLE_DEF)
        self.assertEqual(data["definition"], "Petit bateau")
        self.assertEqual(data["definition_2"], "palindrome")
        self.assertEqual(data["indicators"], "")
        self.assertEqual(data["fodder"], "")

        await self.storage.set_riddle(
            guild_id=guild_id,
            text="Back to classic",
            answer="sol",
            definition="Def",
            indicators="Ind",
            fodder="Fod",
            definition_2="should be cleared",
            riddle_type=RIDDLE_TYPE_CLASSIC,
        )
        data = await self.storage.get_guild_data(guild_id)
        self.assertEqual(data["riddle_type"], RIDDLE_TYPE_CLASSIC)
        self.assertEqual(data["definition_2"], "")
        self.assertEqual(data["indicators"], "Ind")
        self.assertEqual(data["fodder"], "Fod")

        with self.assertRaises(ValueError):
            await self.storage.set_riddle(
                guild_id=guild_id,
                text="Invalid",
                answer="bad",
                riddle_type="unknown_mode",
            )

    async def test_set_riddle_with_clues(self) -> None:
        guild_id = 99999
        await self.storage.set_riddle(
            guild_id=guild_id,
            text="12 - 55 + n = 9-12 (5)",
            answer="tween",
            definition="9-12",
            indicators="- (deletion) and + (addition)",
            fodder="'12', '55', and 'n'. (substitute)",
        )

        data = await self.storage.get_guild_data(guild_id)
        self.assertEqual(data["riddle_text"], "12 - 55 + n = 9-12 (5)")
        self.assertEqual(data["riddle_answer"], "tween")
        self.assertEqual(data["definition"], "9-12")
        self.assertEqual(data["indicators"], "- (deletion) and + (addition)")
        self.assertEqual(data["fodder"], "'12', '55', and 'n'. (substitute)")

    async def test_set_last_riddle_message(self) -> None:
        guild_id = 77777
        await self.storage.set_last_riddle_message(guild_id, 1001, 2002)
        data = await self.storage.get_guild_data(guild_id)
        self.assertEqual(data["last_channel_id"], 1001)
        self.assertEqual(data["last_message_id"], 2002)

    async def test_check_answer_removes_target(self) -> None:
        guild_id = 11111
        user_id = 42
        await self.storage.clear_targets(guild_id)
        await self.storage.set_riddle(guild_id, "clue", "sol")
        await self.storage.add_target(guild_id, user_id)

        # Wrong answer
        is_correct, count, _ = await self.storage.check_answer(guild_id, user_id, "wrong")
        self.assertFalse(is_correct)
        self.assertEqual(count, 1)

        # Correct answer
        is_correct, count, _ = await self.storage.check_answer(guild_id, user_id, "sol")
        self.assertTrue(is_correct)
        self.assertEqual(count, 0)


class TestRiddleView(unittest.IsolatedAsyncioTestCase):
    """Tests for RiddleView buttons and interactive behavior."""

    def test_view_buttons_presence(self) -> None:
        mock_bot = MagicMock()
        view = RiddleView(mock_bot)

        custom_ids = [child.custom_id for child in view.children if hasattr(child, "custom_id")]
        self.assertIn("riddle:submit_answer_button", custom_ids)
        self.assertIn("riddle:rules_button", custom_ids)
        self.assertIn("riddle:definition_button", custom_ids)
        self.assertIn("riddle:indicators_button", custom_ids)
        self.assertIn("riddle:fodder_button", custom_ids)

        self.assertIsNone(view.timeout)

    def test_create_for_guild_dynamic_button_disabling(self) -> None:
        mock_bot = MagicMock()

        # Case 1: All clues present
        guild_data_full = {
            "definition": "Some definition",
            "indicators": "+ and -",
            "fodder": "letters",
        }
        view_full = RiddleView.create_for_guild(mock_bot, guild_data_full)
        self.assertFalse(view_full.definition_button.disabled)
        self.assertFalse(view_full.indicators_button.disabled)
        self.assertFalse(view_full.fodder_button.disabled)

        # Case 2: Only definition is set, indicators & fodder empty
        guild_data_partial = {
            "definition": "Only def",
            "indicators": "",
            "fodder": "   ",
        }
        view_partial = RiddleView.create_for_guild(mock_bot, guild_data_partial)
        self.assertFalse(view_partial.definition_button.disabled)
        self.assertTrue(view_partial.indicators_button.disabled)
        self.assertTrue(view_partial.fodder_button.disabled)

    async def test_clue_buttons_response(self) -> None:
        mock_bot = MagicMock()
        mock_bot.storage = AsyncMock()
        mock_bot.storage.get_guild_data.return_value = {
            "definition": "9-12",
            "indicators": "- and +",
            "fodder": "12, 55, n",
        }

        view = RiddleView(mock_bot)

        # Test definition button
        interaction = AsyncMock(spec=discord.Interaction)
        interaction.guild_id = 12345
        interaction.response = AsyncMock()

        await view.definition_button.callback(interaction)
        interaction.response.send_message.assert_called_once()
        _, kwargs = interaction.response.send_message.call_args
        self.assertTrue(kwargs.get("ephemeral"))
        self.assertIn("9-12", kwargs["embed"].description)

        # Test indicators button
        interaction.response.reset_mock()
        await view.indicators_button.callback(interaction)
        interaction.response.send_message.assert_called_once()
        _, kwargs = interaction.response.send_message.call_args
        self.assertTrue(kwargs.get("ephemeral"))
        self.assertIn("- and +", kwargs["embed"].description)

        # Test fodder button
        interaction.response.reset_mock()
        await view.fodder_button.callback(interaction)
        interaction.response.send_message.assert_called_once()
        _, kwargs = interaction.response.send_message.call_args
        self.assertTrue(kwargs.get("ephemeral"))
        self.assertIn("12, 55, n", kwargs["embed"].description)

    async def test_config_modal_prefill_and_submit(self) -> None:
        mock_bot = MagicMock()
        mock_bot.storage = AsyncMock()
        mock_cog = MagicMock()
        mock_cog.refresh_active_message = AsyncMock(return_value=True)
        mock_bot.get_cog.return_value = mock_cog

        # 1. Test /riddle_set modal (empty defaults)
        set_modal = RiddleConfigModal(mock_bot, is_edit=False)
        self.assertEqual(set_modal.title, "🧩 Nouvelle énigme")
        self.assertIsNone(set_modal.riddle_text_input.default)

        # 2. Test /riddle_edit modal (pre-filled defaults)
        guild_data = {
            "riddle_text": "12 - 55 + n = 9-12",
            "riddle_answer": "tween",
            "definition": "9-12",
            "indicators": "- and +",
            "fodder": "12, 55, n",
        }
        edit_modal = RiddleConfigModal(mock_bot, guild_data=guild_data, is_edit=True)
        self.assertEqual(edit_modal.title, "✏️ Modifier l'énigme")
        self.assertEqual(edit_modal.riddle_text_input.default, "12 - 55 + n = 9-12")
        self.assertEqual(edit_modal.answer_input.default, "tween")
        self.assertEqual(edit_modal.definition_input.default, "9-12")
        self.assertEqual(edit_modal.indicators_input.default, "- and +")
        self.assertEqual(edit_modal.fodder_input.default, "12, 55, n")

        # 3. Test classic modal submit
        submit_interaction = AsyncMock(spec=discord.Interaction)
        submit_interaction.guild_id = 12345
        submit_interaction.response = AsyncMock()
        edit_modal.riddle_text_input._value = "12 - 55 + n = 9-12"
        edit_modal.answer_input._value = "tween"
        edit_modal.definition_input._value = "9-12"
        edit_modal.indicators_input._value = "- and +"
        edit_modal.fodder_input._value = "12, 55, n"

        await edit_modal.on_submit(submit_interaction)
        mock_bot.storage.set_riddle.assert_awaited_once_with(
            12345,
            text="12 - 55 + n = 9-12",
            answer="tween",
            definition="9-12",
            indicators="- and +",
            fodder="12, 55, n",
            riddle_type=RIDDLE_TYPE_CLASSIC,
            definition_2="",
        )
        mock_cog.refresh_active_message.assert_awaited_once_with(12345)
        submit_interaction.response.send_message.assert_awaited_once()
        _, kwargs = submit_interaction.response.send_message.call_args
        self.assertTrue(kwargs.get("ephemeral"))
        self.assertIn('"12 - 55 + n = 9-12" (5)', kwargs["embed"].description)

    def test_double_def_view_buttons_and_persistence(self) -> None:
        mock_bot = MagicMock()
        view = RiddleView(mock_bot, riddle_type=RIDDLE_TYPE_DOUBLE_DEF)

        custom_ids = [child.custom_id for child in view.children if hasattr(child, "custom_id")]
        self.assertIn("riddle:submit_answer_button", custom_ids)
        self.assertIn("riddle:rules_button", custom_ids)
        self.assertIn("riddle:definition_1_button", custom_ids)
        self.assertIn("riddle:definition_2_button", custom_ids)
        self.assertNotIn("riddle:definition_button", custom_ids)
        self.assertNotIn("riddle:indicators_button", custom_ids)
        self.assertNotIn("riddle:fodder_button", custom_ids)
        self.assertTrue(view.is_persistent())

        # Partial disabling via create_for_guild
        partial_view = RiddleView.create_for_guild(
            mock_bot,
            {
                "riddle_type": RIDDLE_TYPE_DOUBLE_DEF,
                "definition": "Petit bateau",
                "definition_2": "   ",
            },
        )
        self.assertFalse(partial_view.definition_1_button.disabled)
        self.assertTrue(partial_view.definition_2_button.disabled)
        self.assertTrue(partial_view.is_persistent())

    async def test_double_def_clue_buttons_response(self) -> None:
        mock_bot = MagicMock()
        mock_bot.storage = AsyncMock()
        mock_bot.storage.get_guild_data.return_value = {
            "riddle_type": RIDDLE_TYPE_DOUBLE_DEF,
            "definition": "Petit bateau",
            "definition_2": "Palindrome",
        }

        view = RiddleView(mock_bot, riddle_type=RIDDLE_TYPE_DOUBLE_DEF)
        interaction = AsyncMock(spec=discord.Interaction)
        interaction.guild_id = 12345
        interaction.response = AsyncMock()

        await view.definition_1_button.callback(interaction)
        interaction.response.send_message.assert_awaited_once()
        _, kwargs = interaction.response.send_message.call_args
        self.assertTrue(kwargs.get("ephemeral"))
        self.assertEqual(kwargs["embed"].title, "📖 Indice : Définition 1")
        self.assertIn("Petit bateau", kwargs["embed"].description)

        interaction.response.reset_mock()
        await view.definition_2_button.callback(interaction)
        interaction.response.send_message.assert_awaited_once()
        _, kwargs = interaction.response.send_message.call_args
        self.assertTrue(kwargs.get("ephemeral"))
        self.assertEqual(kwargs["embed"].title, "📘 Indice : Définition 2")
        self.assertIn("Palindrome", kwargs["embed"].description)

        # Missing clue handled cleanly
        mock_bot.storage.get_guild_data.return_value = {
            "riddle_type": RIDDLE_TYPE_DOUBLE_DEF,
            "definition": "",
            "definition_2": "",
        }
        interaction.response.reset_mock()
        await view.definition_1_button.callback(interaction)
        interaction.response.send_message.assert_awaited_once()
        args, kwargs = interaction.response.send_message.call_args
        self.assertTrue(kwargs.get("ephemeral"))
        self.assertIn("Aucune définition 1", args[0])

    async def test_double_def_config_modal_prefill_and_submit(self) -> None:
        mock_bot = MagicMock()
        mock_bot.storage = AsyncMock()
        mock_cog = MagicMock()
        mock_cog.refresh_active_message = AsyncMock(return_value=True)
        mock_bot.get_cog.return_value = mock_cog

        # Create modal
        set_modal = RiddleConfigModal(
            mock_bot,
            is_edit=False,
            riddle_type=RIDDLE_TYPE_DOUBLE_DEF,
        )
        self.assertEqual(set_modal.title, "🧩 Nouvelle énigme (Double déf.)")
        self.assertEqual(len(set_modal.children), 4)
        self.assertIsNone(set_modal.riddle_text_input.default)
        self.assertIsNone(set_modal.indicators_input)
        self.assertIsNone(set_modal.fodder_input)

        # Edit modal pre-filled
        guild_data = {
            "riddle_type": RIDDLE_TYPE_DOUBLE_DEF,
            "riddle_text": "Petit bateau, palindrome",
            "riddle_answer": "kayak",
            "definition": "Petit bateau",
            "definition_2": "Palindrome",
        }
        edit_modal = RiddleConfigModal(
            mock_bot,
            guild_data=guild_data,
            is_edit=True,
            riddle_type=RIDDLE_TYPE_DOUBLE_DEF,
        )
        self.assertEqual(edit_modal.title, "✏️ Modifier (Double déf.)")
        self.assertEqual(len(edit_modal.children), 4)
        self.assertEqual(edit_modal.riddle_text_input.default, "Petit bateau, palindrome")
        self.assertEqual(edit_modal.answer_input.default, "kayak")
        self.assertEqual(edit_modal.definition_input.default, "Petit bateau")
        self.assertEqual(edit_modal.definition_2_input.default, "Palindrome")

        # Submit
        interaction = AsyncMock(spec=discord.Interaction)
        interaction.guild_id = 67890
        interaction.response = AsyncMock()
        edit_modal.riddle_text_input._value = "Petit bateau, palindrome"
        edit_modal.answer_input._value = "kayak"
        edit_modal.definition_input._value = "Petit bateau"
        edit_modal.definition_2_input._value = "Palindrome"

        await edit_modal.on_submit(interaction)
        mock_bot.storage.set_riddle.assert_awaited_once_with(
            67890,
            text="Petit bateau, palindrome",
            answer="kayak",
            definition="Petit bateau",
            indicators="",
            fodder="",
            riddle_type=RIDDLE_TYPE_DOUBLE_DEF,
            definition_2="Palindrome",
        )
        mock_cog.refresh_active_message.assert_awaited_once_with(67890)
        interaction.response.send_message.assert_awaited_once()
        _, kwargs = interaction.response.send_message.call_args
        self.assertTrue(kwargs.get("ephemeral"))
        self.assertIn("Double définition", kwargs["embed"].description)
        self.assertIn('"Petit bateau, palindrome" (5)', kwargs["embed"].description)


class TestRiddleFormatting(unittest.TestCase):
    """Tests for answer enumeration and riddle display formatting."""

    def test_format_answer_enumeration(self) -> None:
        self.assertEqual(format_answer_enumeration("kayak"), "(5)")
        self.assertEqual(format_answer_enumeration("petit ami"), "(5, 3)")
        self.assertEqual(format_answer_enumeration("le petit prince"), "(2, 5, 6)")
        self.assertEqual(format_answer_enumeration("  petit   ami  "), "(5, 3)")
        self.assertEqual(format_answer_enumeration("été"), "(3)")
        self.assertEqual(format_answer_enumeration("l'eau"), "(4)")
        self.assertEqual(format_answer_enumeration("arc-en-ciel"), "(3-2-4)")
        self.assertEqual(format_answer_enumeration(""), "")
        self.assertEqual(format_answer_enumeration("   "), "")
        self.assertEqual(format_answer_enumeration("..."), "")

    def test_format_riddle_display(self) -> None:
        self.assertEqual(
            format_riddle_display("Petit bateau, palindrome", "kayak"),
            '"Petit bateau, palindrome" (5)',
        )
        self.assertEqual(
            format_riddle_display("Indice multi-mots", "petit ami"),
            '"Indice multi-mots" (5, 3)',
        )
        self.assertEqual(
            format_riddle_display("Sans réponse", ""),
            '"Sans réponse"',
        )

    def test_build_riddle_embed_includes_enumeration(self) -> None:
        cog = RiddleCog(MagicMock())

        embed_single = cog.build_riddle_embed(
            {
                "riddle_text": "Petit bateau, palindrome",
                "riddle_answer": "kayak",
                "target_user_ids": [],
            }
        )
        self.assertEqual(
            embed_single.description,
            '>>> ### "Petit bateau, palindrome" (5)',
        )

        embed_multi = cog.build_riddle_embed(
            {
                "riddle_text": "Indice multi-mots",
                "riddle_answer": "petit ami",
                "target_user_ids": [],
            }
        )
        self.assertEqual(
            embed_multi.description,
            '>>> ### "Indice multi-mots" (5, 3)',
        )


if __name__ == "__main__":
    unittest.main()
