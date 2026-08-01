import os
import sys
import json
import logging
import traceback
from typing import Any, Dict, Optional

from sfen_builder_mcp import __version__

# Add the sibling sfen_builder package to sys.path before importing tool
_SFEN_BUILDER_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "sfen_builder")
)
if _SFEN_BUILDER_DIR not in sys.path:
    sys.path.insert(0, _SFEN_BUILDER_DIR)

from src.tools.sfen_tool import process_tool

# Logging goes to stderr so it does not pollute MCP stdout
logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("mcp_server")


class MCPServer:
    def __init__(self):
        self.method_registry = {
            "initialize": self._handle_initialize,
            "notifications/initialized": self._handle_initialized,
            "tools/list": self._handle_tools_list,
            "tools/call": self._handle_tools_call,
        }

    def _handle_initialize(self, request: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "protocolVersion": "2024-11-05",
            "serverInfo": {
                "name": "sfen-builder-mcp-server",
                "version": __version__,
            },
            "capabilities": {"tools": {}},
        }

    def _handle_initialized(self, request: Dict[str, Any]) -> None:
        return None

    def _handle_tools_list(self, request: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "tools": [
                {
                    "name": "sfen_builder",
                    "description": (
                        "Build or parse Shogi SFEN strings. "
                        "Use action='build' to generate a valid SFEN from board/hand/turn data "
                        "(gote's hand is auto-computed from remaining pieces). "
                        "Use action='parse' to decompose an SFEN string into structured board data."
                    ),
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "action": {
                                "type": "string",
                                "enum": ["build", "parse"],
                                "description": (
                                    "Action to perform: "
                                    "'build' to generate an SFEN string from board/hand/turn data, "
                                    "'parse' to decompose an SFEN string into structured data."
                                ),
                            },
                            "board": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "piece": {
                                            "type": "string",
                                            "enum": ["K", "R", "B", "G", "S", "N", "L", "P"],
                                            "description": "Canonical piece name.",
                                        },
                                        "pos": {
                                            "type": "array",
                                            "items": {
                                                "type": "integer",
                                                "minimum": 1,
                                                "maximum": 9,
                                            },
                                            "minItems": 2,
                                            "maxItems": 2,
                                            "description": "Position as [file, rank], both in the range 1-9.",
                                        },
                                        "side": {
                                            "type": "string",
                                            "enum": ["sente", "gote"],
                                            "description": "Piece owner.",
                                        },
                                        "promoted": {
                                            "type": "boolean",
                                            "description": "Whether the piece is promoted. Default false.",
                                            "default": False,
                                        },
                                    },
                                    "required": ["piece", "pos", "side"],
                                    "additionalProperties": False,
                                },
                                "description": (
                                    "Board position for action='build'. Use the canonical array returned by "
                                    "action='parse'. To build the standard starting position, omit board and "
                                    "set preset='initial'."
                                ),
                            },
                            "preset": {
                                "type": "string",
                                "enum": ["initial"],
                                "description": (
                                    "Build preset. For action='build', use preset='initial' instead of board "
                                    "to generate the standard starting position."
                                ),
                            },
                            "sente_hand": {
                                "type": "object",
                                "properties": {
                                    "R": {"type": "integer", "minimum": 1, "maximum": 2},
                                    "B": {"type": "integer", "minimum": 1, "maximum": 2},
                                    "G": {"type": "integer", "minimum": 1, "maximum": 4},
                                    "S": {"type": "integer", "minimum": 1, "maximum": 4},
                                    "N": {"type": "integer", "minimum": 1, "maximum": 4},
                                    "L": {"type": "integer", "minimum": 1, "maximum": 4},
                                    "P": {"type": "integer", "minimum": 1, "maximum": 18},
                                },
                                "additionalProperties": False,
                                "description": (
                                    "Pieces sente holds in hand. Keys are canonical piece names (R/B/G/S/N/L/P), "
                                    "values are counts. Gote's hand is computed automatically. "
                                    "Optional for action='build'."
                                ),
                            },
                            "turn": {
                                "type": "string",
                                "enum": ["sente", "gote"],
                                "description": "Whose turn it is. Required for action='build'. Default 'sente'.",
                                "default": "sente",
                            },
                            "tsume": {
                                "type": "boolean",
                                "description": (
                                    "Tsume mode: when true, absence of sente's king is not an error. "
                                    "Set false for dual-king positions. Default true."
                                ),
                                "default": True,
                            },
                            "move_number": {
                                "type": "integer",
                                "minimum": 1,
                                "description": (
                                    "SFEN move number for action='build'. Default 1. "
                                    "Pass through the value returned by action='parse' when rebuilding."
                                ),
                                "default": 1,
                            },
                            "sfen": {
                                "type": "string",
                                "description": "SFEN string to parse. Required for action='parse'.",
                            },
                        },
                        "required": ["action"],
                    },
                }
            ]
        }

    def _handle_tools_call(self, request: Dict[str, Any]) -> Dict[str, Any]:
        params = request.get("params", {})
        tool_name = params.get("name")
        args = params.get("arguments", {})

        if tool_name == "sfen_builder":
            action = args.get("action")
            if not action:
                raise ValueError("Missing required parameter: 'action'")

            board = args.get("board")
            preset = args.get("preset")
            sente_hand = args.get("sente_hand")
            turn = args.get("turn", "sente")
            tsume = args.get("tsume", True)
            move_number = args.get("move_number", 1)
            sfen = args.get("sfen")

            if action == "build" and board is None and preset is None:
                raise ValueError(
                    "Missing required parameter: provide 'board' or preset='initial' for 'build' action"
                )
            if action == "build" and board is not None and preset is not None:
                raise ValueError("Provide only one of 'board' or 'preset' for 'build' action")
            if preset is not None:
                if action != "build" or preset != "initial":
                    raise ValueError("'preset' is only supported as preset='initial' for 'build' action")
                board = preset
            if action == "parse" and not sfen:
                raise ValueError("Missing required parameter: 'sfen' for 'parse' action")

            try:
                tool_result = process_tool(
                    action=action,
                    board=board,
                    sente_hand=sente_hand,
                    turn=turn,
                    tsume=tsume,
                    move_number=move_number,
                    sfen=sfen,
                )
            except (ValueError, TypeError) as e:
                raise ValueError(f"Invalid parameters for {tool_name}: {str(e)}")
            except Exception as e:
                logger.error(f"Error in process_tool: {e}\n{traceback.format_exc()}")
                raise RuntimeError(f"Internal error during tool execution: {str(e)}")

            status = tool_result.get("status")

            if status == "success":
                data = tool_result.get("data", {})
                response_obj = {"status": "success", **data}
            else:
                response_obj = {
                    "status": "error",
                    "code": tool_result.get("code", "UNKNOWN_ERROR"),
                    "message": tool_result.get("message", "An unknown error occurred."),
                }
                if "suggestion" in tool_result:
                    response_obj["suggestion"] = tool_result["suggestion"]
                if "data" in tool_result:
                    response_obj.update(tool_result["data"])

            content_text = json.dumps(response_obj, ensure_ascii=False, indent=2)
            is_error = status != "success"
            return {
                "content": [{"type": "text", "text": content_text}],
                "isError": is_error,
            }
        else:
            raise KeyError(f"Tool not found: {tool_name}")

    def handle_request(self, request: Dict[str, Any]) -> Optional[str]:
        req_id = request.get("id")
        method = request.get("method")
        version = request.get("jsonrpc")

        response: Dict[str, Any] = {"jsonrpc": "2.0", "id": req_id}

        if version != "2.0":
            logger.warning(f"Invalid JSON-RPC version: {version}")
            response["error"] = {
                "code": -32600,
                "message": "Invalid Request: jsonrpc version must be '2.0'",
            }
            return json.dumps(response, ensure_ascii=False)

        if not isinstance(method, str):
            logger.warning(f"Invalid method type: {type(method)}")
            response["error"] = {
                "code": -32600,
                "message": "Invalid Request: method must be a string",
            }
            return json.dumps(response, ensure_ascii=False)

        if method in self.method_registry:
            try:
                result = self.method_registry[method](request)
                if result is None and method.startswith("notifications/"):
                    return None
                response["result"] = result
            except (KeyError, ValueError) as e:
                code = -32601 if isinstance(e, KeyError) else -32602
                logger.warning(f"Protocol error {code} for {method}: {e}")
                response["error"] = {"code": code, "message": str(e)}
            except Exception as e:
                logger.error(f"Internal error handling {method}: {e}\n{traceback.format_exc()}")
                response["error"] = {"code": -32603, "message": f"Internal error: {str(e)}"}
        else:
            logger.warning(f"Method not found: {method}")
            response["error"] = {"code": -32601, "message": f"Method not found: {method}"}

        return json.dumps(response, ensure_ascii=False)


def main():
    logger.info("Starting SFEN Builder MCP Server over stdio...")

    server = MCPServer()

    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    decoder = json.JSONDecoder()
    accumulated_string = ""

    while True:
        try:
            line = sys.stdin.readline()
            if not line:
                break

            if not accumulated_string and line.startswith("\ufeff"):
                line = line[1:]

            accumulated_string += line

            while accumulated_string:
                accumulated_string = accumulated_string.lstrip()
                if not accumulated_string:
                    break

                try:
                    obj, idx = decoder.raw_decode(accumulated_string)
                    accumulated_string = accumulated_string[idx:]

                    response_json = server.handle_request(obj)
                    if response_json:
                        print(response_json)
                        sys.stdout.flush()
                except json.JSONDecodeError as e:
                    if "}" in accumulated_string:
                        logger.error(
                            f"Parse error: {e.msg} at pos {e.pos}. "
                            f"Buffer: {accumulated_string[:50]}..."
                        )
                        parse_error_resp = {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {"code": -32700, "message": f"Parse error: {e.msg}"},
                        }
                        print(json.dumps(parse_error_resp, ensure_ascii=False))
                        sys.stdout.flush()
                        next_obj_start = accumulated_string.find("{", e.pos + 1)
                        if next_obj_start != -1:
                            accumulated_string = accumulated_string[next_obj_start:]
                        else:
                            accumulated_string = ""
                    break

        except KeyboardInterrupt:
            break
        except Exception:
            logger.error(f"Fatal Error: {traceback.format_exc()}")
            break

    logger.info("Server exiting.")


if __name__ == "__main__":
    main()
