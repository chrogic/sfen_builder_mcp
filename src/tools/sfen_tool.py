import json
from enum import Enum
from typing import Any, Dict, Optional

from sfen_builder import build_sfen, parse_sfen


class ActionType(str, Enum):
    BUILD = "build"
    PARSE = "parse"


MAX_RESPONSE_MESSAGES = 10


def _invalid_argument(message: str, suggestion: Optional[str] = None) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "status": "error",
        "code": "INVALID_ARGUMENT",
        "message": message,
    }
    if suggestion:
        result["suggestion"] = suggestion
    return result


def _normalize_board_argument(board):
    """Normalize MCP compatibility inputs before calling sfen_builder."""
    if isinstance(board, list) or board == "initial":
        return board, [], None

    if isinstance(board, str):
        try:
            decoded = json.loads(board)
        except json.JSONDecodeError:
            decoded = None

        if isinstance(decoded, list) or decoded == "initial":
            warning = (
                "board was received as a JSON-encoded string and decoded for compatibility. "
                "Pass the array or preset directly on future calls."
            )
            return decoded, [warning], None

        message = (
            "board must be an array of piece objects, "
            f"got str (length {len(board)})."
        )
        suggestion = "Pass a JSON array directly, not a JSON-encoded string."
        return None, [], _invalid_argument(message, suggestion)

    return None, [], _invalid_argument(
        f"board must be an array of piece objects, got {type(board).__name__!r}.",
        "Pass the canonical board array returned by action='parse'.",
    )


def _limit_messages(messages):
    normalized = list(messages or [])
    return (
        normalized[:MAX_RESPONSE_MESSAGES],
        len(normalized),
        len(normalized) > MAX_RESPONSE_MESSAGES,
    )


def _limited_validation_data(errors, warnings, extra=None):
    limited_errors, error_count, errors_truncated = _limit_messages(errors)
    limited_warnings, warning_count, warnings_truncated = _limit_messages(warnings)
    data = dict(extra or {})
    data.update(
        {
            "errors": limited_errors,
            "error_count": error_count,
            "errors_truncated": errors_truncated,
            "warnings": limited_warnings,
            "warning_count": warning_count,
            "warnings_truncated": warnings_truncated,
        }
    )
    return data


def process_tool(
    action: ActionType | str,
    board=None,
    sente_hand: Optional[Dict[str, int]] = None,
    turn: str = "sente",
    tsume: bool = True,
    move_number: int = 1,
    sfen: Optional[str] = None,
) -> Dict[str, Any]:
    """
    action: Action to perform.
      'build' — generate an SFEN string from board/hand/turn data.
      'parse' — decompose an SFEN string into structured board data.

    build parameters:
      board:       List of piece-entry dicts, or the string "initial".
                   Each entry: {"piece": str, "pos": str|[file,rank], "side": str, "promoted": bool}
      sente_hand:  Dict of pieces sente holds in hand. e.g. {"P": 2, "G": 1}.
                   Gote's hand is auto-computed from piece totals.
      turn:        "sente" or "gote" (aliases accepted).
      tsume:       True = tsume mode (sente king absence suppressed). Default True.
      move_number: SFEN move number, integer >= 1. Default 1.

    parse parameters:
      sfen:        SFEN string to decompose.
    """
    if isinstance(action, str):
        try:
            action = ActionType(action)
        except ValueError:
            pass

    try:
        if action == ActionType.BUILD:
            board, input_warnings, argument_error = _normalize_board_argument(board)
            if argument_error:
                return argument_error

            if sente_hand is not None and not isinstance(sente_hand, dict):
                return _invalid_argument(
                    f"sente_hand must be an object, got {type(sente_hand).__name__!r}.",
                    "Pass an object whose keys are R/B/G/S/N/L/P and values are positive integers.",
                )

            result = build_sfen(
                board=board,
                sente_hand=sente_hand or {},
                turn=turn,
                tsume=tsume,
                move_number=move_number,
            )

            validation = result.get("validation", {})
            ok = validation.get("ok", False)
            warnings = input_warnings + list(validation.get("warnings", []))

            if ok:
                limited_warnings, warning_count, warnings_truncated = _limit_messages(warnings)
                response_validation = dict(validation)
                response_validation["warnings"] = limited_warnings
                response_validation["warning_count"] = warning_count
                response_validation["warnings_truncated"] = warnings_truncated
                return {
                    "status": "success",
                    "data": {
                        "sfen": result["sfen"],
                        "gote_hand": result.get("gote_hand", {}),
                        "sente_hand_used": result.get("sente_hand_used", {}),
                        "validation": response_validation,
                    },
                }
            else:
                return {
                    "status": "error",
                    "code": "VALIDATION_ERROR",
                    "message": "SFEN build failed due to validation errors.",
                    "data": _limited_validation_data(
                        validation.get("errors", []),
                        warnings,
                        {"sente_hand_used": result.get("sente_hand_used", {})},
                    ),
                }

        if action == ActionType.PARSE:
            if not sfen:
                raise ValueError("'sfen' argument is required for 'parse' action.")

            result = parse_sfen(sfen)
            errors = result.get("errors", [])

            if errors:
                return {
                    "status": "error",
                    "code": "PARSE_ERROR",
                    "message": "SFEN parse failed.",
                    "data": _limited_validation_data(
                        errors,
                        [],
                        {
                            "board": result.get("board", []),
                            "sente_hand": result.get("sente_hand", {}),
                            "gote_hand": result.get("gote_hand", {}),
                            "turn": result.get("turn", ""),
                            "move_number": result.get("move_number", 0),
                        },
                    ),
                }

            return {
                "status": "success",
                "data": {
                    "board": result["board"],
                    "sente_hand": result["sente_hand"],
                    "gote_hand": result["gote_hand"],
                    "turn": result["turn"],
                    "move_number": result["move_number"],
                },
            }

        raise ValueError(f"Unknown action: {action}")

    except Exception as e:
        return {
            "status": "error",
            "code": "EXECUTION_ERROR",
            "message": str(e),
            "suggestion": "Check the arguments. For 'build', verify piece names, positions, and side values. For 'parse', verify the SFEN string format.",
        }
