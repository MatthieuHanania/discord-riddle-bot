"""Modern Discord UI components: Interactive Buttons and Modals for RiddleBot."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import discord

from src.utils.riddle import (
    RIDDLE_TYPE_CLASSIC,
    RIDDLE_TYPE_DOUBLE_DEF,
    format_riddle_display,
)

if TYPE_CHECKING:
    from src.bot import RiddleBot

logger = logging.getLogger("riddlebot.ui")


class RiddleConfigModal(discord.ui.Modal):
    """Modal popup for creating (/riddle_set) or editing (/riddle_edit) a riddle."""

    def __init__(
        self,
        bot: RiddleBot,
        guild_data: dict[str, Any] | None = None,
        is_edit: bool = False,
        riddle_type: str = RIDDLE_TYPE_CLASSIC,
    ) -> None:
        if riddle_type == RIDDLE_TYPE_DOUBLE_DEF:
            title = "✏️ Modifier (Double déf.)" if is_edit else "🧩 Nouvelle énigme (Double déf.)"
            riddle_placeholder = "Ex: Petit bateau, palindrome"
            answer_placeholder = "Ex: kayak (nombre de lettres affiché auto)"
        else:
            title = "✏️ Modifier l'énigme" if is_edit else "🧩 Nouvelle énigme"
            riddle_placeholder = "Ex: 12 - 55 + n = 9-12"
            answer_placeholder = "Le mot ou la phrase secrète qui valide l'énigme"

        super().__init__(title=title)
        self.bot = bot
        self.is_edit = is_edit
        self.riddle_type = riddle_type

        self.riddle_text_input = discord.ui.TextInput(
            label="Énoncé de l'énigme (Riddle)",
            placeholder=riddle_placeholder,
            style=discord.TextStyle.short,
            required=True,
            max_length=500,
            default=str(guild_data.get("riddle_text", ""))[:500] if guild_data else None,
        )
        self.answer_input = discord.ui.TextInput(
            label="Réponse secrète (Answer)",
            placeholder=answer_placeholder,
            style=discord.TextStyle.short,
            required=True,
            max_length=120,
            default=str(guild_data.get("riddle_answer", ""))[:120] if guild_data else None,
        )
        self.add_item(self.riddle_text_input)
        self.add_item(self.answer_input)

        if riddle_type == RIDDLE_TYPE_DOUBLE_DEF:
            self.definition_input = discord.ui.TextInput(
                label="Définition 1",
                placeholder="Ex: Petit bateau (Optionnel)",
                style=discord.TextStyle.short,
                required=False,
                max_length=300,
                default=str(guild_data.get("definition", ""))[:300] if guild_data else None,
            )
            self.definition_2_input: discord.ui.TextInput | None = discord.ui.TextInput(
                label="Définition 2",
                placeholder="Ex: palindrome (Optionnel)",
                style=discord.TextStyle.short,
                required=False,
                max_length=300,
                default=str(guild_data.get("definition_2", ""))[:300] if guild_data else None,
            )
            self.indicators_input: discord.ui.TextInput | None = None
            self.fodder_input: discord.ui.TextInput | None = None
            self.add_item(self.definition_input)
            self.add_item(self.definition_2_input)
        else:
            self.definition_input = discord.ui.TextInput(
                label="Définition (Definition)",
                placeholder="Ex: 9-12 (Optionnel)",
                style=discord.TextStyle.short,
                required=False,
                max_length=300,
                default=str(guild_data.get("definition", ""))[:300] if guild_data else None,
            )
            self.indicators_input = discord.ui.TextInput(
                label="Indicateurs (Indicators)",
                placeholder="Ex: - (deletion) and + (addition) (Optionnel)",
                style=discord.TextStyle.short,
                required=False,
                max_length=300,
                default=str(guild_data.get("indicators", ""))[:300] if guild_data else None,
            )
            self.fodder_input = discord.ui.TextInput(
                label="Matériau (Fodder)",
                placeholder="Ex: '12', '55', and 'n'. (substitute) (Optionnel)",
                style=discord.TextStyle.short,
                required=False,
                max_length=300,
                default=str(guild_data.get("fodder", ""))[:300] if guild_data else None,
            )
            self.definition_2_input = None
            self.add_item(self.definition_input)
            self.add_item(self.indicators_input)
            self.add_item(self.fodder_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if not interaction.guild_id:
            await interaction.response.send_message(
                "❌ Cette action doit être effectuée au sein d'un serveur Discord.",
                ephemeral=True,
            )
            return

        texte = self.riddle_text_input.value.strip()
        reponse = self.answer_input.value.strip()
        definition = self.definition_input.value.strip()
        definition_2 = self.definition_2_input.value.strip() if self.definition_2_input else ""
        indicateurs = self.indicators_input.value.strip() if self.indicators_input else ""
        fodder = self.fodder_input.value.strip() if self.fodder_input else ""

        await self.bot.storage.set_riddle(
            interaction.guild_id,
            text=texte,
            answer=reponse,
            definition=definition,
            indicators=indicateurs,
            fodder=fodder,
            riddle_type=self.riddle_type,
            definition_2=definition_2,
        )

        refreshed = False
        riddle_cog = self.bot.get_cog("Énigme")
        if riddle_cog and hasattr(riddle_cog, "refresh_active_message"):
            refreshed = await riddle_cog.refresh_active_message(interaction.guild_id)

        refresh_note = (
            "\n*(La carte de l'énigme affichée et ses boutons ont été actualisés en direct !)*"
            if refreshed
            else ""
        )

        embed_title = "✏️ Énigme mise à jour !" if self.is_edit else "✅ Nouvelle énigme enregistrée !"
        embed_color = discord.Color.teal() if self.is_edit else discord.Color.green()

        if self.riddle_type == RIDDLE_TYPE_DOUBLE_DEF:
            mode_label = "Double définition"
            clues_summary = (
                f"📖 **Définition 1 :** {definition or '*(Aucune)*'}\n"
                f"📘 **Définition 2 :** {definition_2 or '*(Aucune)*'}\n"
            )
        else:
            mode_label = "Classique"
            clues_summary = (
                f"📖 **Définition :** {definition or '*(Aucune)*'}\n"
                f"🔍 **Indicateurs :** {indicateurs or '*(Aucun)*'}\n"
                f"🧩 **Fodder :** {fodder or '*(Aucun)*'}\n"
            )

        embed = discord.Embed(
            title=embed_title,
            description=(
                f"**Mode :** {mode_label}\n"
                f"**Énoncé :**\n>>> {format_riddle_display(texte, reponse)}\n\n"
                f"🤫 **Réponse secrète :** ||`{reponse}`||\n"
                f"{clues_summary}"
                f"{refresh_note}\n\n"
                f"*(Visible uniquement par vous)*"
            ),
            color=embed_color,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)


class RiddleAnswerModal(discord.ui.Modal, title="🧩 Proposer une réponse"):
    """Modal popup allowing users to privately submit their riddle guess."""

    answer_input = discord.ui.TextInput(
        label="Votre réponse :",
        placeholder="Entrez votre mot ou phrase de réponse...",
        min_length=1,
        max_length=120,
        style=discord.TextStyle.short,
        required=True,
    )

    def __init__(self, bot: RiddleBot) -> None:
        super().__init__()
        self.bot = bot

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if not interaction.guild_id:
            await interaction.response.send_message(
                "❌ Cette action doit être effectuée au sein d'un serveur Discord.",
                ephemeral=True,
            )
            return

        guild_id = interaction.guild_id
        user_id = interaction.user.id
        raw_answer = self.answer_input.value

        guild_data = await self.bot.storage.get_guild_data(guild_id)
        if not str(guild_data.get("riddle_text", "")).strip() or not str(guild_data.get("riddle_answer", "")).strip():
            await interaction.response.send_message(
                "⚠️ **Aucune énigme n'est active actuellement sur ce serveur.**",
                ephemeral=True,
            )
            return

        targets = await self.bot.storage.get_targets(guild_id)
        if user_id not in targets:
            await interaction.response.send_message(
                "⚠️ **Vous ne faites pas partie des joueurs ciblés par cette énigme !**\n"
                "Demandez à un administrateur ou utilisez `/spy add @vous` pour être ciblé.",
                ephemeral=True,
            )
            return

        is_correct, remaining_count, _ = await self.bot.storage.check_answer(
            guild_id, user_id, raw_answer
        )

        if is_correct:
            # Send private confirmation first
            await interaction.response.send_message(
                "🎉 **Excellente déduction !** Votre réponse a été validée avec succès.",
                ephemeral=True,
            )

            # Announce publicly in the channel
            if remaining_count > 0:
                remaining_targets = await self.bot.storage.get_targets(guild_id)
                mentions = " ".join(f"<@{uid}>" for uid in remaining_targets)
                embed = discord.Embed(
                    title="🎉 Énigme résolue !",
                    description=(
                        f"👏 {interaction.user.mention} a trouvé la bonne réponse !\n\n"
                        f"👥 **Joueurs restants à devoir trouver ({remaining_count}) :**\n{mentions}"
                    ),
                    color=discord.Color.green(),
                )
            else:
                embed = discord.Embed(
                    title="🏆 Victoire collective !",
                    description=(
                        f"👏 {interaction.user.mention} a trouvé la bonne réponse !\n\n"
                        "🎊 **Tous les joueurs ciblés ont désormais résolu l'énigme !**"
                    ),
                    color=discord.Color.gold(),
                )

            if interaction.channel and hasattr(interaction.channel, "send"):
                await interaction.channel.send(embed=embed)

        else:
            # Ephemeral response to avoid leaking guesses or spamming chat
            await interaction.response.send_message(
                f"❌ **Raté !** `{raw_answer}` n'est pas la bonne réponse. Cherche encore !",
                ephemeral=True,
            )


class RiddleView(discord.ui.View):
    """Persistent view with interactive buttons for the riddle card."""

    def __init__(
        self,
        bot: RiddleBot,
        has_definition: bool = True,
        has_indicators: bool = True,
        has_fodder: bool = True,
        riddle_type: str = RIDDLE_TYPE_CLASSIC,
        has_definition_2: bool = True,
    ) -> None:
        super().__init__(timeout=None)
        self.bot = bot
        self.riddle_type = riddle_type

        if riddle_type == RIDDLE_TYPE_DOUBLE_DEF:
            self.definition_1_button = discord.ui.Button(
                label="Définition 1",
                style=discord.ButtonStyle.primary if has_definition else discord.ButtonStyle.secondary,
                emoji="📖",
                custom_id="riddle:definition_1_button",
                row=1,
                disabled=not has_definition,
            )
            self.definition_1_button.callback = self._definition_1_callback  # type: ignore[method-assign]

            self.definition_2_button = discord.ui.Button(
                label="Définition 2",
                style=discord.ButtonStyle.primary if has_definition_2 else discord.ButtonStyle.secondary,
                emoji="📘",
                custom_id="riddle:definition_2_button",
                row=1,
                disabled=not has_definition_2,
            )
            self.definition_2_button.callback = self._definition_2_callback  # type: ignore[method-assign]

            self.add_item(self.definition_1_button)
            self.add_item(self.definition_2_button)
        else:
            self.definition_button = discord.ui.Button(
                label="Définition",
                style=discord.ButtonStyle.primary if has_definition else discord.ButtonStyle.secondary,
                emoji="📖",
                custom_id="riddle:definition_button",
                row=1,
                disabled=not has_definition,
            )
            self.definition_button.callback = self._definition_callback  # type: ignore[method-assign]

            self.indicators_button = discord.ui.Button(
                label="Indicateurs",
                style=discord.ButtonStyle.primary if has_indicators else discord.ButtonStyle.secondary,
                emoji="🔍",
                custom_id="riddle:indicators_button",
                row=1,
                disabled=not has_indicators,
            )
            self.indicators_button.callback = self._indicators_callback  # type: ignore[method-assign]

            self.fodder_button = discord.ui.Button(
                label="Fodder",
                style=discord.ButtonStyle.primary if has_fodder else discord.ButtonStyle.secondary,
                emoji="🧩",
                custom_id="riddle:fodder_button",
                row=1,
                disabled=not has_fodder,
            )
            self.fodder_button.callback = self._fodder_callback  # type: ignore[method-assign]

            self.add_item(self.definition_button)
            self.add_item(self.indicators_button)
            self.add_item(self.fodder_button)

    @classmethod
    def create_for_guild(cls, bot: RiddleBot, guild_data: dict[str, Any]) -> RiddleView:
        """Factory method creating a view with button states matching guild mode and clues."""
        riddle_type = str(guild_data.get("riddle_type", RIDDLE_TYPE_CLASSIC))
        has_def = bool(str(guild_data.get("definition", "")).strip())
        has_def_2 = bool(str(guild_data.get("definition_2", "")).strip())
        has_ind = bool(str(guild_data.get("indicators", "")).strip())
        has_fod = bool(str(guild_data.get("fodder", "")).strip())
        return cls(
            bot=bot,
            has_definition=has_def,
            has_indicators=has_ind,
            has_fodder=has_fod,
            riddle_type=riddle_type,
            has_definition_2=has_def_2,
        )

    async def _send_clue_embed(
        self,
        interaction: discord.Interaction,
        field_key: str,
        title: str,
        empty_message: str,
        color: discord.Color,
    ) -> None:
        """Sends a spoiler-free ephemeral clue embed for the given guild data key."""
        if not interaction.guild_id:
            await interaction.response.send_message(
                "❌ Cette action doit être effectuée au sein d'un serveur Discord.",
                ephemeral=True,
            )
            return

        guild_data = await self.bot.storage.get_guild_data(interaction.guild_id)
        clue = str(guild_data.get(field_key, "")).strip()

        if not clue:
            await interaction.response.send_message(empty_message, ephemeral=True)
            return

        embed = discord.Embed(
            title=title,
            description=f">>> {clue}",
            color=color,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def _definition_callback(self, interaction: discord.Interaction) -> None:
        await self._send_clue_embed(
            interaction,
            field_key="definition",
            title="📖 Indice : Définition",
            empty_message="ℹ️ Aucune définition n'a été configurée pour cette énigme.",
            color=discord.Color.blue(),
        )

    async def _definition_1_callback(self, interaction: discord.Interaction) -> None:
        await self._send_clue_embed(
            interaction,
            field_key="definition",
            title="📖 Indice : Définition 1",
            empty_message="ℹ️ Aucune définition 1 n'a été configurée pour cette énigme.",
            color=discord.Color.blue(),
        )

    async def _definition_2_callback(self, interaction: discord.Interaction) -> None:
        await self._send_clue_embed(
            interaction,
            field_key="definition_2",
            title="📘 Indice : Définition 2",
            empty_message="ℹ️ Aucune définition 2 n'a été configurée pour cette énigme.",
            color=discord.Color.teal(),
        )

    async def _indicators_callback(self, interaction: discord.Interaction) -> None:
        await self._send_clue_embed(
            interaction,
            field_key="indicators",
            title="🔍 Indice : Indicateurs",
            empty_message="ℹ️ Aucun indicateur n'a été configuré pour cette énigme.",
            color=discord.Color.purple(),
        )

    async def _fodder_callback(self, interaction: discord.Interaction) -> None:
        await self._send_clue_embed(
            interaction,
            field_key="fodder",
            title="🧩 Indice : Fodder",
            empty_message="ℹ️ Aucun fodder n'a été configuré pour cette énigme.",
            color=discord.Color.teal(),
        )

    @discord.ui.button(
        label="Proposer une réponse",
        style=discord.ButtonStyle.success,
        emoji="🔑",
        custom_id="riddle:submit_answer_button",
        row=0,
    )
    async def submit_answer_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        """Opens the answer modal for the interacting user."""
        if interaction.guild_id:
            guild_data = await self.bot.storage.get_guild_data(interaction.guild_id)
            if not str(guild_data.get("riddle_text", "")).strip() or not str(guild_data.get("riddle_answer", "")).strip():
                await interaction.response.send_message(
                    "⚠️ Aucune énigme n'est active actuellement sur ce serveur.",
                    ephemeral=True,
                )
                return

        modal = RiddleAnswerModal(self.bot)
        await interaction.response.send_modal(modal)

    @discord.ui.button(
        label="Règles & Aide",
        style=discord.ButtonStyle.secondary,
        emoji="ℹ️",
        custom_id="riddle:rules_button",
        row=0,
    )
    async def rules_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        """Shows private instructions on how the riddle game works."""
        embed = discord.Embed(
            title="📖 Comment jouer à l'énigme ?",
            description=(
                "1. **Indices :** Cliquez sur les boutons d'indices — **Définition / Indicateurs / Fodder** (mode classique) ou **Définition 1 / Définition 2** (mode double définition) — pour révéler des indices sans spoiler.\n"
                "2. **Ciblage :** Seuls les joueurs ajoutés à la liste cible (`/spy add @Joueur`) doivent répondre.\n"
                "3. **Répondre discrètement :** Cliquez sur le bouton vert **🔑 Proposer une réponse**.\n"
                "4. **Anti-Triche :** Votre proposition s'ouvre dans une fenêtre privée pop-up : personne d'autre ne voit vos essais.\n"
                "5. **Longueur de la réponse :** Le nombre entre parenthèses après l'énoncé — ex. `(5)` ou `(5, 3)` — indique le nombre de lettres de chaque mot.\n"
                "6. **Victoire :** Dès que vous trouvez le mot juste, vous êtes retiré de la liste cible et le serveur est notifié !"
            ),
            color=discord.Color.blue(),
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)
