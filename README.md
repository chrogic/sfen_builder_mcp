# sfen_builder_mcp

Current version: **2.0.0**

## Features

- SFEN生成（`build`）: 駒配置・持ち駒・手番を渡すと SFEN 文字列を返す
- SFEN解析（`parse`）: SFEN 文字列を board / hand / turn の構造化データに分解
- バリデーション結果（エラー・警告）を JSON で返す
- バリデーションエラー時は `isError: true` でレスポンス
- JSON-RPC 2.0 over stdio による MCP プロトコル準拠
- 外部バイナリ依存なし・Python 標準ライブラリのみ

## Platform

動作確認は **Windows** のみで行っています。macOS / Linux での動作は未確認です。

## Requirements

- Python 3.10+
- sfen_builder パッケージ (https://github.com/chrogic/sfen_builder)
```
***/
├── sfen_builder/       
└── sfen_builder_mcp/   ← 本プロジェクト
```

## Usage

### MCP サーバーとして起動

```bash
python -m src.main
```

### Claude Desktop への登録例

```json
{
  "mcpServers": {
    "sfen_builder": {
      "command": "python",
      "args": ["-m", "src.main"],
      "cwd": "/path/to/sfen_builder_mcp"
    }
  }
}
```

### Codex Desktop への登録例

`run_server.bat` の絶対パスを Codex の `config.toml` に登録します。

```toml
[mcp_servers.sfen_builder]
command = 'cmd.exe'
args = ['/c', 'C:\path\to\sfen_builder_mcp\run_server.bat']
```

#### 開発者環境での動作確認

2026-08-04 に、以下の環境で Codex に公開されたネイティブ MCP ツールとして登録・実行できることを確認しました。シェルからの JSON-RPC 呼び出しではなく、Codex のツール呼び出し機能を使用しています。

- OS: Windows
- Codex Desktop: 26.727.6591.0
- sfen_builder_mcp: v2.0.0
- sfen_builder: v2.0.0
- Codex 上のツール識別名: `mcp__sfen_builder__sfen_builder`

確認結果:

- `build` に `preset: "initial"` と `move_number: 42` を渡し、`status: "success"` を確認
- 生成された SFEN: `lnsgkgsnl/1r5b1/ppppppppp/9/9/9/PPPPPPPPP/1B5R1/LNSGKGSNL b - 42`
- 生成した SFEN の `parse` が成功し、盤上40枚、両者の持ち駒なし、先手番、手数42、`board[].pos` が `[file, rank]` 配列であることを確認
- `parse` の戻り値を `tsume: false` で再度 `build` し、元の SFEN と完全一致することを確認
- 上記確認における警告・エラーなし

## Tool: `sfen_builder`

### action: `build`

盤面データから SFEN 文字列を生成します。後手の持ち駒は自動計算されます。

```json
{
  "action": "build",
  "board": [
    {"piece": "玉", "pos": "５一", "side": "gote"},
    {"piece": "飛", "pos": "５二", "side": "sente", "promoted": true},
    {"piece": "金", "pos": "４一", "side": "gote"},
    {"piece": "金", "pos": "６一", "side": "gote"}
  ],
  "sente_hand": {"G": 1},
  "turn": "sente",
  "tsume": true
}
```

| パラメータ | 型 | 必須 | 説明 |
|---|---|---|---|
| `board` | array | ※ | 駒配置の配列。`parse` が返す正規化形式をそのまま利用可能 |
| `preset` | `"initial"` | ※ | 初期配置を生成する場合に `board` の代わりに指定 |
| `sente_hand` | object | - | 先手の持ち駒。`{"P": 2, "G": 1}` 形式 |
| `turn` | `"sente"` \| `"gote"` | - | 手番。デフォルト `"sente"` |
| `tsume` | boolean | - | 詰将棋モード（先手玉不在を許容）。デフォルト `true` |
| `move_number` | integer | - | SFENの手数。1以上、デフォルト `1` |

※ `build` では `board` または `preset` のどちらか一方が必須です。

`board` 配列の各エントリ（`piece` / `pos` / `side` は必須）:

| フィールド | 受け付ける形式 |
|---|---|
| `piece` | `K`/`R`/`B`/`G`/`S`/`N`/`L`/`P` |
| `pos` | `[file, rank]` 配列（file/rank は 1〜9） |
| `side` | `"sente"` または `"gote"` |
| `promoted` | boolean（省略可、デフォルト `false`） |

MCPスキーマはクライアント間の互換性を優先して上記の正規化形式に限定しています。従来の英語名・日本語名・文字列座標や `board: "initial"` も実行時の後方互換として引き続き受け付けます。

初期配置は次のように生成できます。

```json
{
  "action": "build",
  "preset": "initial"
}
```

成功レスポンス:
```json
{
  "status": "success",
  "sfen": "3gkg3/9/9/9/4+R4/9/9/9/9 b G2r1b3g2s4n4l18p 1",
  "gote_hand": {},
  "sente_hand_used": {"G": 1},
  "validation": {
    "ok": true,
    "errors": [],
    "warnings": [],
    "warning_count": 0,
    "warnings_truncated": false
  }
}
```

`board` がJSONエンコード済み文字列として渡された場合は、互換処理として配列へデコードし、`validation.warnings` で通知します。不正な型は1件の簡潔な `INVALID_ARGUMENT` として返します。バリデーションエラーと警告はそれぞれ先頭10件までを返し、総数と省略有無を `error_count` / `errors_truncated`、`warning_count` / `warnings_truncated` で示します。

`parse` した局面を再構築する場合は、返された `move_number` も `build` へそのまま渡してください。

### action: `parse`

SFEN 文字列を構造化データに分解します。

```json
{
  "action": "parse",
  "sfen": "5k3/7n1/9/6B2/9/9/9/9/9 b 2SN2rb4g2s2n4l18p 1"
}
```

成功レスポンス:
```json
{
  "status": "success",
  "board": [
    {"piece": "K", "pos": [4, 1], "side": "gote", "promoted": false},
    {"piece": "N", "pos": [2, 2], "side": "gote", "promoted": false},
    {"piece": "B", "pos": [3, 4], "side": "sente", "promoted": false}
  ],
  "sente_hand": {"S": 2, "N": 1},
  "gote_hand": {"R": 2, "B": 1, "G": 4, "S": 2, "N": 2, "L": 4, "P": 18},
  "turn": "sente",
  "move_number": 1
}
```

解析エラー時も、安全に解析できた `board`、両者の持駒、`turn`、`move_number` をエラー情報とともに返します。不正な手数の場合は `move_number: 0` です。

## Project Structure

```
sfen_builder_mcp/
├── sfen_builder_mcp/
│   ├── __init__.py      # パッケージ公開API
│   └── _version.py      # バージョンの唯一の定義元
├── src/
│   ├── main.py          # エントリーポイント (MCPサーバー本体)
│   └── tools/
│       └── sfen_tool.py # MCPツールアクション定義
├── tests/
│   └── test_mcp_server.py
├── pyproject.toml
└── README.md
```

## License

MIT License — see [LICENSE](LICENSE) for details.
