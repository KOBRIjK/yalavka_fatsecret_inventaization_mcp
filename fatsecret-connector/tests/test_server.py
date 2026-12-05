import unittest
from pathlib import Path
from unittest.mock import Mock

from mcp.server.fastmcp.exceptions import ToolError

from fatsecret_connector.client import FatSecretClient
from fatsecret_connector.config import Settings, WeightDefaults
from fatsecret_connector.server import create_server


class ServerTests(unittest.IsolatedAsyncioTestCase):
    async def test_tool_annotations_and_schemas(self):
        server = create_server(Mock(spec=FatSecretClient))
        tools = {tool.name: tool for tool in await server.list_tools()}
        self.assertEqual(set(tools), {'search_foods', 'get_food', 'get_diary', 'add_food',
                                     'delete_food', 'get_weights', 'update_weight'})
        for name in ('search_foods', 'get_food', 'get_diary', 'get_weights'):
            self.assertTrue(tools[name].annotations.readOnlyHint)
        self.assertFalse(tools['add_food'].annotations.readOnlyHint)
        self.assertFalse(tools['add_food'].annotations.idempotentHint)
        self.assertEqual(set(tools['add_food'].inputSchema['required']),
                         {'date', 'meal', 'food_id', 'serving_id', 'number_of_units', 'name'})
        self.assertFalse(tools['delete_food'].annotations.readOnlyHint)
        self.assertTrue(tools['delete_food'].annotations.destructiveHint)
        self.assertFalse(tools['delete_food'].annotations.idempotentHint)
        self.assertEqual(set(tools['delete_food'].inputSchema['required']),
                         {'date', 'food_entry_id'})
        self.assertFalse(tools['update_weight'].annotations.readOnlyHint)
        self.assertTrue(tools['update_weight'].annotations.destructiveHint)
        self.assertFalse(tools['update_weight'].annotations.idempotentHint)
        self.assertTrue(tools['update_weight'].annotations.openWorldHint)
        self.assertEqual(set(tools['update_weight'].inputSchema['required']),
                         {'date', 'current_weight_kg'})
        self.assertEqual(set(tools['get_weights'].inputSchema['required']), {'date'})
        for tool in tools.values():
            self.assertNotIn('self', tool.inputSchema['properties'])
            self.assertNotIn('client', tool.inputSchema['properties'])
        self.assertEqual(server.settings.host, '127.0.0.1')

    async def test_weight_tools_call_injected_client(self):
        client = Mock(spec=FatSecretClient)
        client.api.return_value = {'success': {'value': '1'}}
        server = create_server(client)
        await server.call_tool('update_weight', {'date': '1970-01-02', 'current_weight_kg': 75.5})
        client.api.assert_called_once_with(
            'weight/v1', {'date': 1, 'current_weight_kg': '75.5'}, write=True)
        client.api.reset_mock()
        client.api.return_value = {'month': {'day': []}}
        await server.call_tool('get_weights', {'date': '1970-01-02'})
        client.api.assert_called_once_with('weight/month/v2', {'date': 1})

    async def test_weight_validation_at_mcp_boundary_prevents_writes(self):
        client = Mock(spec=FatSecretClient)
        server = create_server(client)
        for field in ('current_weight_kg', 'goal_weight_kg', 'current_height_cm'):
            for value in (True, '75.5', 0, -1, float('nan'), float('inf')):
                with self.subTest(field=field, value=value), self.assertRaises(ToolError):
                    await server.call_tool('update_weight', {
                        'date': '2026-12-04', 'current_weight_kg': 75.5, field: value,
                    })
        for args in ({'current_weight_kg': 75.5}, {'date': '2026-12-04'},
                     {'date': '20261204', 'current_weight_kg': 75.5}):
            with self.subTest(args=args), self.assertRaises(ToolError):
                await server.call_tool('update_weight', args)
        client.api.assert_not_called()

    async def test_server_passes_configured_defaults_to_weight_tool(self):
        client = Mock(spec=FatSecretClient)
        client.api.return_value = {'success': {'value': '1'}}
        settings = Settings('test-key', 'test-secret', Path('unused'),
                            WeightDefaults(goal_weight_kg=72, current_height_cm=172))
        server = create_server(client, settings=settings)
        await server.call_tool('update_weight', {'date': '1970-01-02', 'current_weight_kg': 75.5})
        client.api.assert_called_once_with('weight/v1', {
            'date': 1, 'current_weight_kg': '75.5',
            'goal_weight_kg': '72.0', 'current_height_cm': '172.0',
        }, write=True)
        client.api.reset_mock()
        await server.call_tool('update_weight', {
            'date': '1970-01-02', 'current_weight_kg': 75.5, 'goal_weight_kg': 68,
        })
        client.api.assert_called_once_with('weight/v1', {
            'date': 1, 'current_weight_kg': '75.5',
            'goal_weight_kg': '68.0', 'current_height_cm': '172.0',
        }, write=True)

    async def test_servers_use_their_own_clients(self):
        first = Mock(spec=FatSecretClient)
        second = Mock(spec=FatSecretClient)
        first.api.return_value = {'foods': []}
        second.api.return_value = {'foods': []}
        one = create_server(first)
        two = create_server(second)
        await one.call_tool('search_foods', {'query': 'milk'})
        first.api.assert_called_once()
        second.api.assert_not_called()
        await two.call_tool('search_foods', {'query': 'bread'})
        second.api.assert_called_once_with(
            'foods/search/v1', {'search_expression': 'bread', 'page_number': 0, 'max_results': 20})
