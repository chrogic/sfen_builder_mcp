import json
import unittest

from sfen_builder_mcp import __version__
from src.main import MCPServer
from src.tools.sfen_tool import MAX_RESPONSE_MESSAGES, process_tool


class TestToolSchema(unittest.TestCase):
    def setUp(self):
        self.server = MCPServer()
        tool = self.server._handle_tools_list({})["tools"][0]
        self.schema = tool["inputSchema"]

    def test_package_and_server_versions_match_release(self):
        initialize = self.server._handle_initialize({})

        self.assertEqual(__version__, "2.0.0")
        self.assertEqual(initialize["serverInfo"]["version"], __version__)

    def test_board_uses_a_plain_array_schema(self):
        board = self.schema["properties"]["board"]

        self.assertEqual(board["type"], "array")
        self.assertNotIn("oneOf", board)
        self.assertEqual(board["items"]["type"], "object")
        self.assertEqual(board["items"]["properties"]["pos"]["type"], "array")

    def test_hand_uses_explicit_piece_properties(self):
        hand = self.schema["properties"]["sente_hand"]

        self.assertEqual(set(hand["properties"]), {"R", "B", "G", "S", "N", "L", "P"})
        self.assertFalse(hand["additionalProperties"])

    def test_initial_preset_has_a_simple_schema(self):
        preset = self.schema["properties"]["preset"]

        self.assertEqual(preset, {
            "type": "string",
            "enum": ["initial"],
            "description": (
                "Build preset. For action='build', use preset='initial' instead of board "
                "to generate the standard starting position."
            ),
        })

    def test_move_number_has_a_bounded_integer_schema(self):
        move_number = self.schema["properties"]["move_number"]

        self.assertEqual(move_number["type"], "integer")
        self.assertEqual(move_number["minimum"], 1)
        self.assertEqual(move_number["default"], 1)


class TestBuildBoundary(unittest.TestCase):
    def test_board_array_builds_successfully(self):
        result = process_tool(
            action="build",
            board=[{"piece": "K", "pos": [5, 1], "side": "gote"}],
            sente_hand={},
            turn="sente",
            tsume=False,
        )

        self.assertEqual(result["status"], "success")
        self.assertTrue(result["data"]["sfen"].startswith("4k4/"))

    def test_json_encoded_board_is_decoded_with_a_warning(self):
        board = [{"piece": "K", "pos": [5, 1], "side": "gote"}]

        result = process_tool(
            action="build",
            board=json.dumps(board),
            sente_hand={},
            turn="sente",
            tsume=False,
        )

        self.assertEqual(result["status"], "success")
        warnings = result["data"]["validation"]["warnings"]
        self.assertTrue(any("JSON-encoded string" in warning for warning in warnings))

    def test_json_encoded_legacy_initial_value_is_decoded(self):
        result = process_tool(action="build", board=json.dumps("initial"))

        self.assertEqual(result["status"], "success")
        self.assertIn("lnsgkgsnl", result["data"]["sfen"])
        self.assertTrue(
            any(
                "JSON-encoded string" in warning
                for warning in result["data"]["validation"]["warnings"]
            )
        )

    def test_non_json_string_returns_one_compact_error(self):
        board = "not a board"

        result = process_tool(action="build", board=board)

        self.assertEqual(result["status"], "error")
        self.assertEqual(result["code"], "INVALID_ARGUMENT")
        self.assertEqual(
            result["message"],
            f"board must be an array of piece objects, got str (length {len(board)}).",
        )
        self.assertIn("not a JSON-encoded string", result["suggestion"])
        self.assertNotIn("errors", result)

    def test_validation_errors_are_limited_and_counted(self):
        board = ["invalid"] * (MAX_RESPONSE_MESSAGES + 5)

        result = process_tool(action="build", board=board)
        data = result["data"]

        self.assertEqual(result["code"], "VALIDATION_ERROR")
        self.assertEqual(len(data["errors"]), MAX_RESPONSE_MESSAGES)
        self.assertEqual(data["error_count"], MAX_RESPONSE_MESSAGES + 5)
        self.assertTrue(data["errors_truncated"])

    def test_non_object_hand_returns_a_compact_error(self):
        result = process_tool(action="build", board=[], sente_hand="{}")

        self.assertEqual(result["code"], "INVALID_ARGUMENT")
        self.assertIn("sente_hand must be an object", result["message"])

    def test_move_number_is_forwarded_to_builder(self):
        result = process_tool(action="build", board="initial", move_number=42)

        self.assertEqual(result["status"], "success")
        self.assertTrue(result["data"]["sfen"].endswith(" 42"))

    def test_invalid_move_number_is_returned_as_validation_error(self):
        result = process_tool(action="build", board=[], move_number=0)

        self.assertEqual(result["code"], "VALIDATION_ERROR")
        self.assertEqual(result["data"]["error_count"], 1)
        self.assertIn("move_number", result["data"]["errors"][0])

    def test_king_in_hand_is_returned_as_validation_error(self):
        result = process_tool(action="build", board=[], sente_hand={"K": 1})

        self.assertEqual(result["code"], "VALIDATION_ERROR")
        self.assertEqual(result["data"]["error_count"], 1)
        self.assertIn("cannot be in hand", result["data"]["errors"][0])
        self.assertNotIn("K", result["data"]["sente_hand_used"])

    def test_non_boolean_promoted_is_returned_as_validation_error(self):
        result = process_tool(
            action="build",
            board=[
                {
                    "piece": "P",
                    "pos": [5, 5],
                    "side": "sente",
                    "promoted": "false",
                }
            ],
        )

        self.assertEqual(result["code"], "VALIDATION_ERROR")
        self.assertIn("promoted", result["data"]["errors"][0])

    def test_non_boolean_tsume_is_returned_as_validation_error(self):
        result = process_tool(action="build", board=[], tsume="false")

        self.assertEqual(result["code"], "VALIDATION_ERROR")
        self.assertIn("tsume", result["data"]["errors"][0])


class TestMCPCall(unittest.TestCase):
    def setUp(self):
        self.server = MCPServer()

    def call(self, arguments):
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "sfen_builder", "arguments": arguments},
        }
        response = json.loads(self.server.handle_request(request))
        return response, json.loads(response["result"]["content"][0]["text"])

    def test_initial_preset_builds_standard_position(self):
        response, payload = self.call({"action": "build", "preset": "initial"})

        self.assertFalse(response["result"]["isError"])
        self.assertEqual(
            payload["sfen"],
            "lnsgkgsnl/1r5b1/ppppppppp/9/9/9/PPPPPPPPP/1B5R1/LNSGKGSNL b - 1",
        )

    def test_board_and_preset_are_mutually_exclusive(self):
        response = json.loads(
            self.server.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "sfen_builder",
                        "arguments": {"action": "build", "board": [], "preset": "initial"},
                    },
                }
            )
        )

        self.assertEqual(response["error"]["code"], -32602)
        self.assertIn("only one", response["error"]["message"])

    def test_parse_still_returns_canonical_board(self):
        _, payload = self.call(
            {"action": "parse", "sfen": "4k4/9/9/9/9/9/9/9/9 b - 42"}
        )

        self.assertEqual(payload["status"], "success")
        self.assertEqual(
            payload["board"],
            [{"piece": "K", "pos": [5, 1], "side": "gote", "promoted": False}],
        )
        self.assertEqual(payload["move_number"], 42)

    def test_parse_error_preserves_safe_partial_result(self):
        response, payload = self.call(
            {"action": "parse", "sfen": "4k4/9/9/9/9/9/9/9/9 b - invalid"}
        )

        self.assertTrue(response["result"]["isError"])
        self.assertEqual(payload["code"], "PARSE_ERROR")
        self.assertEqual(
            payload["board"],
            [{"piece": "K", "pos": [5, 1], "side": "gote", "promoted": False}],
        )
        self.assertEqual(payload["turn"], "sente")
        self.assertEqual(payload["move_number"], 0)

    def test_parse_then_build_preserves_move_number(self):
        _, parsed = self.call(
            {"action": "parse", "sfen": "4k4/9/9/9/9/9/9/9/9 b - 42"}
        )
        _, rebuilt = self.call(
            {
                "action": "build",
                "board": parsed["board"],
                "sente_hand": parsed["sente_hand"],
                "turn": parsed["turn"],
                "move_number": parsed["move_number"],
                "tsume": False,
            }
        )

        self.assertEqual(rebuilt["status"], "success")
        self.assertTrue(rebuilt["sfen"].endswith(" 42"))


if __name__ == "__main__":
    unittest.main()
