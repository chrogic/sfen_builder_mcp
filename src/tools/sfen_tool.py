from enum import Enum
from typing import Any, Dict, Optional

from sfen_builder import build_sfen, parse_sfen


class ActionType(str, Enum):
    BUILD = "build"
    PARSE = "parse"


def process_tool(
    action: ActionType | str,
    board=None,
    sente_hand: Optional[Dict[str, int]] = None,
    turn: str = "sente",
    tsume: bool = True,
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
            result = build_sfen(
                board=board,
                sente_hand=sente_hand or {},
                turn=turn,
                tsume=tsume,
            )

            validation = result.get("validation", {})
            ok = validation.get("ok", False)

            if ok:
                return {
                    "status": "success",
                    "data": {
                        "sfen": result["sfen"],
                        "gote_hand": result.get("gote_hand", {}),
                        "sente_hand_used": result.get("sente_hand_used", {}),
                        "validation": validation,
                    },
                }
            else:
                return {
                    "status": "error",
                    "code": "VALIDATION_ERROR",
                    "message": "SFEN build failed due to validation errors.",
                    "data": {
                        "errors": validation.get("errors", []),
                        "warnings": validation.get("warnings", []),
                        "sente_hand_used": result.get("sente_hand_used", {}),
                    },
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
                    "data": {"errors": errors},
                }

            return {
                "status": "success",
                "data": {
                    "board": result["board"],
                    "sente_hand": result["sente_hand"],
                    "gote_hand": result["gote_hand"],
                    "turn": result["turn"],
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
