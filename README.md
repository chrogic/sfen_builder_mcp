# sfen_builder_mcp

将棋SFEN文字列の生成・解析ツール `sfen_builder` を、LLM エージェントから直接呼べる MCP サーバーとして公開するブリッジプロジェクトです。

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
| `board` | array \| `"initial"` | ✓ | 駒配置の配列、または `"initial"`（初期配置） |
| `sente_hand` | object | - | 先手の持ち駒。`{"P": 2, "G": 1}` 形式 |
| `turn` | `"sente"` \| `"gote"` | - | 手番。デフォルト `"sente"` |
| `tsume` | boolean | - | 詰将棋モード（先手玉不在を許容）。デフォルト `true` |

`board` 配列の各エントリ（`piece` / `pos` / `side` は必須）:

| フィールド | 受け付ける形式 |
|---|---|
| `piece` | `K`/`R`/`B`/`G`/`S`/`N`/`L`/`P`、英語名（king など）、日本語名（玉 など）。成駒は `+R` や `竜` など |
| `pos` | `"5a"`、`"５一"`、または `[file, rank]` 配列（file/rank は 1〜9） |
| `side` | `"sente"`/`"b"`/`"先手"` または `"gote"`/`"w"`/`"後手"` |
| `promoted` | boolean（省略可、デフォルト `false`） |

成功レスポンス:
```json
{
  "status": "success",
  "sfen": "3gkg3/9/9/9/4+R4/9/9/9/9 b G2r1b3g2s4n4l18p 1",
  "gote_hand": {},
  "sente_hand_used": {"G": 1},
  "validation": {"ok": true, "errors": [], "warnings": []}
}
```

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
  "turn": "sente"
}
```

## Project Structure

```
sfen_builder_mcp/
├── src/
│   ├── main.py          # エントリーポイント (MCPサーバー本体)
│   └── tools/
│       └── sfen_tool.py # MCPツールアクション定義
└── README.md
```

## License

MIT License — see [LICENSE](LICENSE) for details.
