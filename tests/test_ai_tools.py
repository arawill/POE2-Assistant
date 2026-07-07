from poe2_assistant.ai.provider import MockAIProvider
from poe2_assistant.ai.tools import ClankerTools
from poe2_assistant.core.game_state import GameStateStore
from poe2_assistant.mod_database import ModDatabase


def test_mock_provider_works_without_api_key() -> None:
    provider = MockAIProvider()

    response = provider.generate("", "que currencies tengo?", {"currencies": {"chaos_orb": 3}})

    assert "chaos_orb" in response


def test_tools_return_structured_state() -> None:
    state = GameStateStore()
    state.update_currencies({"chaos_orb": 3})
    tools = ClankerTools(state, ModDatabase([]), settings={})

    assert tools.get_current_currencies() == {
        "exalted_orb": None,
        "chaos_orb": 3,
        "divine_orb": None,
        "mirror_of_kalandra": None,
    }
